"""Agent frontmatter lookups, autonaming, and model/effort/tier pin checks for atlas:* dispatches.

Split from dispatch_tripwire_core.py with no behavior change; the core re-exports every name here.
"""

import contextlib
import json
import os
import re
import sys

_HOOKS = os.path.dirname(__file__)
_SCRIPTS = os.path.join(_HOOKS, "..", "scripts")
for _p in (_SCRIPTS, _HOOKS):  # run directly or imported alone: siblings and scripts/ must resolve
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pathlib import Path
import atlas_env
from atlas_lazyre import lre
from docs_drift import find_root
from tripwire_common import _OWN_SCRIPTS, _SCOPE_LINE, _norm_agent, _record_fault, _scope_matrix


# Colony protocol guards. The per-call dispatch fields below are what turn a
# one-off subagent into a colony member: `name` puts the sibling on the roster
# (SendMessage, board notes), and the definition's frontmatter `model:` fixes
# its cost/runtime tier. Both guards fire under the same gate as the toolkit
# and dispatch-spec checks above: armed-orchestration runs, atlas:* agents
# only, kill-switched by ATLAS_TRIPWIRE_HARD=off. The name requirement lifts
# under CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 (naming would make the dispatch
# a teammate, not a scoped subagent).
AGENTS_DIR = Path(__file__).resolve().parent.parent / "agents"


# Block texts run in a shell the model opens itself, where $CLAUDE_PLUGIN_ROOT is
# unset (Claude Code expands it only for the hook command line): name scripts by
# the absolute path resolved here.
SCRIPTS_DIR = _OWN_SCRIPTS


_SAFE_AGENT_NAME = lre(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")


def _frontmatter_model(agent):
    """The `model:` value pinned in an atlas agent definition.

    Returns None when the file cannot be read or the agent name is not a plain
    identifier -- the caller fails open on those. Returns "" when the file has
    no frontmatter `model:` (nothing pinned, accept any), and "inherit" when it
    says so (accept any by design).
    """
    if not _SAFE_AGENT_NAME.match(agent or ""):
        return None
    try:
        text = (AGENTS_DIR / (f"{agent}.md")).read_text(encoding="utf-8")
    except Exception:
        return None
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return ""  # no frontmatter -> nothing pinned
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        if stripped.startswith("model:"):
            return stripped[len("model:") :].strip().strip("'\"")
    return ""


def _name_missing(tinput):
    """An atlas:* dispatch with no non-empty `name`: the colony channel is
    unreachable for that worker, so its siblings cannot message it and the
    board cannot address notes to it. Returns the agent name or None.

    Skipped while `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`: with agent teams
    enabled, a named dispatch launched from the main conversation becomes a
    teammate (inherits the lead's effort, runs in the lead's cwd) instead of
    a scoped subagent (code.claude.com/docs/en/sub-agents, "Subagent
    names"), and an atlas worker must stay a subagent so its definition's
    effort/model tier and tool guardrails apply."""
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return None
    if os.environ.get("CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS") == "1":
        return None
    # Teammate spawning under tmux needs the lead's pane; with TMUX set but TMUX_PANE
    # empty a NAMED dispatch dies with "Could not determine current tmux pane/window".
    # Unnamed stays a plain subagent, so the requirement lifts exactly there.
    if os.environ.get("TMUX") and not os.environ.get("TMUX_PANE"):
        return None
    if str(tinput.get("name") or "").strip():
        return None
    return agent


# `name` for an unnamed atlas:* dispatch (ATLAS_AUTONAME=off restores the deny).
# _pre_tool_use records the agent here; main() injects the slug via updatedInput.
_PENDING_AUTONAME = [""]


AUTONAME_MAX = 24


AUTONAMES_RELPATH = (".atlas", ".run", "autonames")


_PENDING_REPORT = [False]


DEFAULT_REPORT_LINE = "REPORT: STATUS: DONE|PARTIAL|FAILED|BLOCKED as the first line, then file:line findings, then one line per file touched, then DELIVERABLE in plain full sentences that a reader who saw none of the work can act on"


_NAME_STOPWORDS = {
    "the",
    "a",
    "an",
    "of",
    "for",
    "to",
    "and",
    "in",
    "on",
    "with",
    "all",
}


def _name_base(role, description):
    """`<role>-<up to 3 words>` within AUTONAME_MAX, shortened at word boundaries.
    A `label: text` description whose label is one valid token (<= AUTONAME_MAX) that does
    not echo the role is named by the label itself; otherwise it uses the text;
    a leading word echoing the role (explore/explorer/implement...) is dropped."""
    desc = str(description or "")
    label, sep, tail = desc.partition(": ")
    label = label.lower()
    first = re.split(r"[-_]", label)[0]
    if (
        sep
        and re.fullmatch(r"[a-z0-9_-]+", label)
        and len(label) <= AUTONAME_MAX
        and not first.startswith(role.lower()[:4])
    ):
        return re.sub(r"[^a-z0-9]+", "-", label).strip("-")
    _, sep, tail = desc.partition(":")
    if sep and re.search(r"[a-z0-9]", tail, re.I):
        desc = tail
    words = [w for w in re.split(r"[^a-z0-9]+", desc.lower()) if w]
    while words and len(words[0]) >= 4 and words[0][:4] == role.lower()[:4]:
        words = words[1:]
    words = [w for w in words if w not in _NAME_STOPWORDS][:3]
    role = re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-") or "worker"
    while words and len(role) + 1 + len("-".join(words)) > AUTONAME_MAX:
        words.pop()
    return "-".join([role, *words])[:AUTONAME_MAX].rstrip("-")


AUTONAME_INFLIGHT_SECS = (
    10  # unspawned slug is held this long; a denied call's slug lapses
)


@contextlib.contextmanager
def _name_state(root, session):
    """Per-session `{"reserved": [name], "inflight": [[name, role, ts]]}` under the
    project `.atlas/.run/autonames` (else `<tmp>/atlas-autonames`, never a `.atlas` dir in the temp
    root), flock-serialised because
    the parallel calls of one batch run their hooks concurrently."""
    import hashlib
    import tempfile

    base = (
        root.joinpath(*AUTONAMES_RELPATH)
        if root
        else Path(tempfile.gettempdir()) / "atlas-autonames"
    )
    store = base / hashlib.sha256(str(session or "").encode()).hexdigest()
    store.parent.mkdir(parents=True, exist_ok=True)
    with open(str(store) + ".lock", "a") as lock:
        try:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        except (
            ImportError
        ):  # ponytail: no lock off POSIX, a same-ms batch race can repeat a name
            pass
        try:
            state = json.loads(store.read_text())
        except (OSError, ValueError):
            state = {}
        state.setdefault("reserved", [])
        state.setdefault("inflight", [])
        yield state
        # temp file in the same folder + os.replace: a crash mid-write must not leave truncated JSON,
        # which the reader above would take as empty and so reset burst and team state
        tmp = store.with_name(store.name + f".{os.getpid()}.tmp")
        try:
            tmp.write_text(json.dumps(state))
            os.replace(tmp, store)
        except BaseException:
            with contextlib.suppress(OSError):
                tmp.unlink()
            raise


def _autoname(root, session, agent, description):
    """`<role>-<description slug>` (<= 24 chars, [a-z0-9-]), unique per session:
    a repeat gets -2, -3... A name is only COMPUTED here against spawned
    (`reserved`) names and this batch's not-yet-spawned (`inflight`) ones; it is
    reserved by `_reserve_name` once the dispatch really spawns, so a call a later
    PreToolUse hook denies burns nothing once its in-flight hold lapses."""
    import time

    role = agent.split(":", 1)[-1]
    base = _name_base(role, description)
    now = time.time()
    with _name_state(root, session) as st:
        st["inflight"] = [
            e for e in st["inflight"] if now - e[2] < AUTONAME_INFLIGHT_SECS
        ]
        used = set(st["reserved"]) | {e[0] for e in st["inflight"]}
        name, n = base, 1
        while name in used:
            n += 1
            suffix = f"-{n}"
            name = base[: AUTONAME_MAX - len(suffix)].rstrip("-") + suffix
        st["inflight"].append([name, role, now])
    return name


def _reserve_name(payload):
    """Post-allow spawn signal: PostToolUse:Agent carries the final `name`;
    SubagentStart carries only `agent_type`, so it promotes the oldest in-flight
    slug of that role (FIFO). Fail-open."""
    try:
        cwd = payload.get("cwd")
        root = find_root(Path(cwd if isinstance(cwd, str) and cwd else os.getcwd()))
        name = str((payload.get("tool_input") or {}).get("name") or "")
        role = str(payload.get("agent_type") or "").split(":", 1)[-1].lower()
        with _name_state(root, payload.get("session_id")) as st:
            hit = next(
                (e for e in st["inflight"] if (e[0] == name if name else e[1] == role)),
                None,
            )
            if hit:
                st["inflight"].remove(hit)
            name = name or (hit[0] if hit else "")
            if name and name not in st["reserved"]:
                st["reserved"].append(name)
    except Exception as exc:
        _record_fault(exc)


def _record_agent_id(payload):
    """PostToolUse:Agent knows the dispatch name (tool_input.name) and the launch
    result's `agentId: <hex>`; SubagentStop later carries only that id. Store the
    pair on the channel member so the stop can finish it. Fail-open."""
    try:
        name = str((payload.get("tool_input") or {}).get("name") or "")
        found = re.search(
            r"agentId\W+([0-9a-f]{8,})", json.dumps(payload.get("tool_response"))
        )
        if not found:
            return
        import atlas_todo

        cwd = payload.get("cwd")
        root = atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None)
        # Real Claude PostToolUse carries the ORIGINAL tool_input (the autonamed
        # `name` was injected via PreToolUse updatedInput), so join on tool_use_id.
        name = name or atlas_todo.member_for_tool_use_id(
            root, str(payload.get("tool_use_id") or "")
        )
        if not name:
            return
        bi = re.search(
            r"BOARD ITEM:\s*(\w+)", str((payload.get("tool_input") or {}).get("prompt"))
        )
        atlas_todo.set_member_agent_id(
            root, name, found.group(1), bi.group(1) if bi else ""
        )
    except Exception as exc:
        _record_fault(exc)


# Built-in (non-atlas) agent types. An armed orchestrator that dispatches one of
# these runs workers on the stock Claude agent setup, outside Atlas's roles,
# models and guardrails. ATLAS_BUILTIN_AGENT_NUDGE=off disables the deny.
BUILTIN_ROLE = {
    "explore": "atlas:explorer",
    "plan": "atlas:planner",
    "general-purpose": "atlas:implementer",
    "": "atlas:implementer",
}


def _builtin_agent(tinput):
    """The built-in subagent_type (lowercased, '' when absent) of a dispatch that
    should have been an atlas:* role, else None."""
    agent = _norm_agent(tinput.get("subagent_type")).strip().lower()
    if atlas_env.knob_off("ATLAS_BUILTIN_AGENT_NUDGE"):
        return None
    return agent if agent in BUILTIN_ROLE else None


OMP_AGENTS_DIR = Path(__file__).resolve().parent.parent / "omp" / "agents"


def _omp_pinned_models(agent):
    """The omp-generated pin for an atlas agent: the `model:` list in
    omp/agents/<agent>.md (e.g. ["@atlas-worker","@smol"]), lowercased. omp
    keeps this representation of the same pin that agents/<agent>.md carries
    as `model: sonnet`, so a dispatch naming either one is not an override.
    [] when the file is absent or unreadable (the caller then relies on the
    Claude-format pin alone)."""
    if not _SAFE_AGENT_NAME.match(agent or ""):
        return []
    try:
        text = (OMP_AGENTS_DIR / (f"{agent}.md")).read_text(encoding="utf-8")
    except Exception:
        return []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        if stripped.startswith("model:"):
            value = stripped[len("model:") :].strip().strip("[]")
            return [
                v.strip().strip("'\"").lower() for v in value.split(",") if v.strip()
            ]
    return []


# omp realises a role alias pin (`@atlas-worker`) by expanding the dispatch's
# `model` to the resolved provider/id (`anthropic/claude-sonnet-5`) BEFORE the
# hook sees the payload: the resolved form is harness autofill, not caller
# intent. A caller override never matches the pin, so accepting `given` when it
# expands any of the pin's own selectors is what separates autofill from
# override (findings DOCSCUR-DENY). Tier defaults mirror ATLAS_TIER_DEFAULTS in
# omp/atlas-agents.ts; @smol/@default stay literal (no atlas-owned tier).
_PIN_TIER_DEFAULTS = {
    "@atlas-worker": "sonnet",
    "@atlas-verifier": "sonnet",
    "@atlas-mechanic": "haiku",
}


def _pin_selectors(agent):
    """Every model selector the agent's pin licenses: the frontmatter value,
    the omp pin list verbatim, and each atlas role alias expanded to its tier
    default."""
    selectors = set()
    declared = _frontmatter_model(agent)
    if declared and declared.lower() != "inherit":
        selectors.add(declared.lower())
    for alias in _omp_pinned_models(agent):
        selectors.add(alias)
        tier = _PIN_TIER_DEFAULTS.get(alias)
        if tier:
            selectors.add(tier)
    return selectors


def _expands_pin(selector, declared):
    """omp expands the frontmatter alias to provider/id (`sonnet` ->
    `anthropic/claude-sonnet-5`): the alias as a dash-delimited token of the
    model id, with at most one `:<thinking>` suffix, is the same tier. A
    different family never matches. Twin of omp/index.ts expandsPin."""
    sel, *suffix = str(selector or "").split(":")
    alias = str(declared or "").strip().lower()
    if not alias or len(suffix) > 1:
        return False
    model_id = sel.split("/", 1)[1] if "/" in sel else ""
    return alias in model_id.lower().split("-")


def _inherited_selector(selector, live):
    """True when `selector` is the parent's live model `live`, either side
    optionally carrying ONE `:<thinking-level>` suffix (case-insensitive).
    omp injects the parent's selector when a dispatch passes no `model`; that
    is the inherited default, never an override. Twin of omp/atlas-agents.ts
    isInheritedSelector."""
    a = str(selector or "").strip().lower()
    b = str(live or "").strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True

    def with_level(longer, base):
        if not longer.startswith(base + ":"):
            return False
        level = longer[len(base) + 1 :]
        return bool(level) and ":" not in level and "/" not in level

    return with_level(a, b) or with_level(b, a)


def _frontmatter_list(agent, key):
    """Lowercased items of a one-line frontmatter list (`tier_allow: [haiku, sonnet]`); [] when the
    definition is unreadable or lacks the key (callers fail closed on an empty allow-list)."""
    if not _SAFE_AGENT_NAME.match(agent or ""):
        return []
    try:
        text = (AGENTS_DIR / f"{agent}.md").read_text(encoding="utf-8")
    except Exception:
        return []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        if stripped.startswith(key + ":"):
            body = stripped[len(key) + 1 :].strip().strip("[]")
            return [i.strip().strip("'\"").lower() for i in body.split(",") if i.strip()]
    return []


def _resolver_values(tinput, role, field):
    """What atlas_resolve emits for `field` ("model" or "effort") on `role`'s seats, across every
    SCOPE line in the prompt. Empty set when there is no SCOPE line, none resolves, or the
    resolver cannot be loaded: callers then accept nothing new (fail closed)."""
    try:
        resolve, _classes, _known, (class_alias, effort_alias) = _scope_matrix()
    except Exception as exc:
        _record_fault(exc)
        return set()
    out = set()
    for cls, effort in _SCOPE_LINE.findall(str(tinput.get("prompt") or "")):
        try:
            team = resolve(class_alias.get(cls.lower(), cls), effort_alias.get(effort.lower(), effort))["team"]
        except ValueError:
            continue
        out.update(str(t.get(field) or "").lower() for t in team if t["role"] == role)
    out.discard("")
    return out


def _tier_accepted(tinput, role, given, field):
    """True when `given` is in the role's tier_allow/effort_allow AND is what the resolver emits for the
    prompt's SCOPE line. Both halves are required: the allow-list alone would reopen the drop-the-model hole."""
    key = "tier_allow" if field == "model" else "effort_allow"
    given = given.lower()
    allowed = _frontmatter_list(role, key)
    emitted = _resolver_values(tinput, role, field)
    if given not in allowed:
        return False
    return given in emitted or (
        field == "model" and any(_expands_pin(given, e) for e in emitted)
    )


def _tier_hint(tinput, role):
    """Deny-text tail naming the accepted values for this role and SCOPE."""
    return (
        f" For {role} (SCOPE-bound): tier_allow={_frontmatter_list(role, 'tier_allow')}, "
        f"resolver model={sorted(_resolver_values(tinput, role, 'model')) or 'none (add a SCOPE line)'}; "
        f"effort_allow={_frontmatter_list(role, 'effort_allow')}, "
        f"resolver effort={sorted(_resolver_values(tinput, role, 'effort')) or 'none'}."
    )


def _effort_override(tinput):
    """An atlas:* dispatch whose `effort` is not the definition's and not tier-accepted. Returns
    (agent, declared, given) or None (no effort arg, unreadable definition, or accepted)."""
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return None
    given = str(tinput.get("effort") or "").strip()
    role = agent[len("atlas:") :]
    declared = _frontmatter_value(role, "effort")
    if not given or declared is None:
        return None
    if given.lower() == declared.lower() or _tier_accepted(tinput, role, given, "effort"):
        return None
    return agent, declared, given


def _frontmatter_value(agent, key):
    """Raw frontmatter `key:` value; None when the definition is unreadable."""
    if not _SAFE_AGENT_NAME.match(agent or ""):
        return None
    try:
        lines = (AGENTS_DIR / f"{agent}.md").read_text(encoding="utf-8").splitlines()
    except Exception:
        return None
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        if stripped.startswith(key + ":"):
            return stripped[len(key) + 1 :].strip().strip("'\"")
    return ""


def _model_override(tinput, session_model=""):
    """An atlas:* dispatch whose per-call `model` is NOT the definition's pin.
    Per-role tiers are set once per colony; a per-call override drifts them
    silently. The pin has two representations that must both pass: the
    Claude-format frontmatter `model:` (`sonnet`) and the omp-generated role
    list (`@atlas-worker`, `@smol`). A selector equal to the parent's live
    model (`session_model`, forwarded by the omp hook bridge) is the inherited
    default, not an override. Returns (agent, declared, given), or None when
    the definition accepts any model (frontmatter missing, `inherit`), when the
    dispatch passes no `model`, when it matches a pin or the parent model, or
    when the definition cannot be read (fail open)."""
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return None
    given = str(tinput.get("model") or "").strip()
    if not given:
        return None
    declared = _frontmatter_model(agent[len("atlas:") :])
    if not declared or declared.lower() == "inherit":
        return None  # unpinned, inherit, or unreadable -> fail open
    # The pin in every representation it takes: exact selector, role alias, and
    # the role alias's resolved tier (what the omp harness autofills into the
    # payload). A caller override matches none of them.
    for sel in _pin_selectors(agent[len("atlas:") :]):
        if given.lower() == sel or _expands_pin(given, sel):
            return None
    if _inherited_selector(given, session_model):
        return None
    if _tier_accepted(tinput, agent[len("atlas:") :], given, "model"):
        return None
    return agent, declared, given
