#!/usr/bin/env python3
"""Dispatch tripwire: counts inline ops in the main session and curbs drift.

Two tiers, branched on the payload's hook_event_name:
  - PostToolUse (advisory): after an op lands, injects a STOP nag at threshold.
    This is the original behavior, unchanged.
  - PreToolUse (deny): before an op lands, and ONLY in orchestration-flagged
    sessions, DENIES the call when inline ops since the last dispatch reach the
    hard limit, when the op edits production target code inline, or when an
    atlas:* dispatch is malformed -- no code-nav TOOLS block, missing the
    bounding dispatch spec from subagent-kit.md (GOAL, DELIVERABLE, SUCCESS
    CRITERIA, OUT OF SCOPE, STOP CONDITIONS), or bundling several GOALs into a
    single subagent. The last two are what keep a dispatch small and bounded
    instead of one agent running for an hour.

One knob sets both inline-op tiers: ATLAS_TRIPWIRE_THRESHOLD (default 4) is the nudge, and the
hard deny is that value + 2 (default 6), so raising the knob raises the deny with it.

Fail-open: any error exits 0. Logs to the atlas observability DB.
Disable drift tiers with ATLAS_TRIPWIRE=off; ATLAS_TRIPWIRE_HARD=off disables
denies. In docs/ projects, native Grep/Glob are denied toward ctx_search/ctx_glob
only when lean-ctx is plausibly reachable -- the binary on PATH AND a lean-ctx MCP
server configured for the project (.mcp.json, project/`~` Claude settings) --
otherwise a one-time allow-nudge, so no session is stranded without a working
search. Read/Bash receive one allow-nudge per session.
"""

import contextlib
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import atlas_env  # noqa: E402
from pathlib import Path  # noqa: E402

from docs_drift import find_root  # noqa: E402


def __getattr__(name):
    # PEP 562: shutil, tempfile and atlas_hook_guard cost ~10ms of import on every
    # tool call and are needed only on rare branches, so they load on first use.
    # Module-attribute access (tests patch dt.shutil.which) still works.
    if name in ("shutil", "tempfile", "atlas_hook_guard"):
        import importlib

        mod = importlib.import_module(name)
        globals()[name] = mod
        return mod
    if name == "READ_ONLY_ROLES":
        # completion_gate_core costs 7-14 ms of import on every tool call; only the role checks need it.
        from completion_gate_core import READ_ONLY_ROLES

        globals()[name] = READ_ONLY_ROLES
        return READ_ONLY_ROLES
    raise AttributeError(name)


INLINE_TOOLS = {"Read", "Grep", "Glob", "Edit", "Write", "Bash"}
DISPATCH_TOOLS = {"Agent", "Task"}
# Codex app-server collaboration tool; bare spawn_agent is normalized upstream by atlas_harness.
CODEX_DISPATCH_TOOL = "collaboration.spawn_agent"
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
# PreToolUse deny tier: the Nth UNSANCTIONED inline op with no intervening dispatch
# is denied. 6 prior ops means this call is the 7th -> deny. Sanctioned writes (the
# orchestrator's own docs/ and .atlas/ edits, which the completion gate requires at
# closeout) are excluded from the count, which is what makes a tighter limit safe.
# One knob drives both tiers: the nudge fires at ATLAS_TRIPWIRE_THRESHOLD (default 4) and the deny
# at that value + DENY_MARGIN (default 6). DENY_THRESHOLD is the default-knob value only; the live
# limit is _deny_threshold().
DENY_MARGIN = 2
DENY_THRESHOLD = 4 + DENY_MARGIN
# The dispatch spec every atlas:* prompt must carry (subagent-kit.md, "The
# dispatch spec (use this shape, nothing extra)"). These six blocks are what
# bound a subagent's scope and runtime, and they are exactly what went missing
# on the dispatches that sprawled into 30-60 minute sessions: without
# DELIVERABLE/SUCCESS CRITERIA there is no finish line, without OUT OF SCOPE it
# wanders into neighbouring code, without STOP CONDITIONS it pushes through a
# blocker instead of reporting back. The sixth, REPORT, is the fixed result
# container from contracts/worker-protocol.json. The skill has said this for
# versions; only a deny makes it true.
REQUIRED_SPEC_BLOCKS = (
    ("GOAL:",),
    ("DELIVERABLE:", "DELIVERABLES:", "DELIVERABLE(S):"),
    ("SUCCESS CRITERIA:", "SUCCESS CRITERION:"),
    ("OUT OF SCOPE:",),
    ("STOP CONDITIONS:", "STOP CONDITION:"),
    ("REPORT:",),
)
# Skills whose invocation means the session IS an atlas orchestration run.
# Deliberately excludes advisory/config skills (atlas-setup)
# and narrow single-purpose skills (atlas-prompt, atlas-readme,
# atlas-handoff)
# so casual sessions never trip the completion gate.
ORCH_SKILLS = {
    "atlas-orchestrate",
    "atlas-audit",
    "atlas-ux-test",
    "atlas-debug",
    "atlas-refactor",
    "atlas-harden",
    "atlas-frontend",
}


FINDINGS_RELPATH = (".atlas", ".run", "findings.json")
VERIFIER_WATCH_RELPATH = (".atlas", ".run", "verifier_watch.json")


def _norm_agent(value):
    # stripped; `atlas:` prefix and role lower-cased (ATLAS:Implementer -> atlas:implementer)
    agent = str(value or "").strip()
    if agent.lower().startswith("atlas:"):
        return "atlas:" + agent[len("atlas:") :].strip().lower()
    return agent


def _is_verifier(subagent_type):
    return "verifier" in str(subagent_type or "").lower()


def _findings_count(root):
    """Number of entries in findings.json. -1 when the count is unknowable, which
    suppresses the check rather than warning on a guess."""
    if root is None:
        return -1
    try:
        data = json.loads(root.joinpath(*FINDINGS_RELPATH).read_text(encoding="utf-8"))
    except Exception:
        return 0  # missing/corrupt reads as empty: a verdict written now still counts
    items = data if isinstance(data, list) else data.get("findings", [])
    return len(items) if isinstance(items, list) else 0


def _watch_path(root):
    return root.joinpath(*VERIFIER_WATCH_RELPATH)


def _verifier_slot(tinput):
    """The watch slot for one verifier dispatch: subagent type + sibling name
    (the named-dispatch identity). Parallel verifiers in one session each get
    their own slot instead of sharing a baseline (friction F5)."""
    return "{}|{}".format(
        _norm_agent(tinput.get("subagent_type")),
        str(tinput.get("name") or tinput.get("description") or ""),
    )


def _stash_findings_count(root, session, slot):
    """PreToolUse side of the verifier-verdict check: remember how many findings
    existed before THIS verifier ran, in its own slot, so N verifiers dispatched
    in parallel keep separate baselines. Slots are merged across concurrent
    stashes; a different session's state is discarded."""
    if root is None:
        return
    try:
        path = _watch_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        state = {}
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("session_id") == session:
                state = loaded
        except Exception:
            state = {}
        counts = state.get("counts")
        if not isinstance(counts, dict):
            counts = {}
        counts[slot] = _findings_count(root)
        path.write_text(
            json.dumps({"session_id": session, "counts": counts}),
            encoding="utf-8",
        )
    except Exception as exc:  # fail open (no baseline: verdict check stays silent) but leave a trace
        _record_fault(exc, hook="dispatch_tripwire.verifier_baseline")


def _verdict_missing(root, session, slot):
    """PostToolUse side: True when a verifier returned and findings.json did not grow."""
    if root is None:
        return False
    try:
        state = json.loads(_watch_path(root).read_text(encoding="utf-8"))
    except Exception:
        return False  # no baseline -> cannot judge -> stay silent
    if not isinstance(state, dict) or state.get("session_id") != session:
        return False
    counts = state.get("counts")
    if not isinstance(counts, dict):
        # Legacy single-slot shape: treat it as this verifier's baseline.
        counts = {"": state.get("count")}
    before = counts.get(slot)
    if not isinstance(before, int):
        return False
    return _findings_count(root) <= before


def _in_subagent(payload):
    """True when this hook is firing inside a dispatched subagent.

    Claude Code stamps `agent_id` on every hook fired inside a subagent and
    documents it as THE marker (absent on the main thread). Builds that still
    hand a subagent the parent's transcript_path would otherwise read as the
    lead, so `agent_id` is checked first; the `/subagents/` transcript path
    is kept for builds that predate the field.
    """
    if payload.get("agent_id"):
        return True
    return "/subagents/" in str(payload.get("transcript_path") or "").replace("\\", "/")


def _record_analytics(key: str) -> None:
    """Anonymous counter (validated by atlas_analytics): counts only, never prompt text, paths or names.
    Same pattern as the completion gate's gate.<letter>.block; a broken client never changes a verdict."""
    try:
        import atlas_analytics

        atlas_analytics.record(key)
    except Exception as exc:
        _record_fault(exc, hook="dispatch_tripwire.analytics")


def _deny_nested_dispatch(tool):
    """A subagent that dispatches its own subagent forks the work out of the
    orchestrator's view: the nested agent's dispatch is never counted, its
    verdict never reaches findings.json, and its context is invisible to the
    session that owns the task. Subagents execute; only the orchestrator
    delegates. Unconditional -- not gated on the run being flagged
    orchestrating, because a subagent session never is."""
    _record_analytics("dispatch.deny." + "nested")
    _deny(
        "DENY - a subagent must never dispatch another subagent. You are running "
        "inside a dispatched agent; nesting hides the work from the orchestrator "
        "that owns this task (its dispatch is uncounted, its verdict never reaches "
        "findings.json, its context is unreachable). Do the work yourself with the "
        "tools you have. If it genuinely needs another role, stop and say so in your "
        "final report -- name the role and the exact task -- and let the orchestrator "
        f"dispatch it. ({tool})"
    )


def _threshold():
    try:
        return int(os.environ.get("ATLAS_TRIPWIRE_THRESHOLD", "4"))
    except ValueError:
        return 4


def _deny_threshold():
    """Hard-deny limit: the nudge threshold plus DENY_MARGIN, so ATLAS_TRIPWIRE_THRESHOLD moves both tiers."""
    return _threshold() + DENY_MARGIN


def _is_uri_path(path):
    """URI-scheme path (`agent://`, `xd://`, ...): one shared definition lives in
    atlas_db.is_uri_path, which the inline-op counter and completion gate also use."""
    from atlas_db import is_uri_path

    return is_uri_path(path)


def _is_orchestration_path(path, cwd=None):
    """True when `path` is not target code: unknown, a URI, docs/.atlas/.md, scratch, or
    outside the project root. One definition, atlas_scope.is_target_code, shared with the
    completion gate's (m) predicate and delegation_prewarn."""
    if not path:
        return True  # unknown path -> do not punish
    # IRC messages and xd:// device calls arrive as a Write whose "path" is a
    # URI. That is a message, not a file: never target code, never an inline edit.
    if _is_uri_path(path):
        return True
    # A leading ~ / $HOME is the home dir, never a cwd-relative directory.
    path = re.sub(
        r"^\$\{?HOME\}?(?=$|[\\/])",
        lambda _m: os.path.expanduser("~"),
        os.path.expanduser(path),
    )
    import atlas_scope

    return not atlas_scope.is_target_code(path, cwd)


def _is_brief_or_scratch(path):
    """A dispatch brief under .atlas/.run/briefs/ or a session scratchpad file."""
    norm = str(path).replace("\\", "/")
    return (
        norm.startswith(".atlas/.run/briefs/")
        or "/.atlas/.run/briefs/" in norm
        or _is_scratch_path(norm)
    )


def _is_sanctioned_write_path(path):
    """docs/, .atlas/ or a URI: exactly what atlas_db.unsanctioned_inline_ops_since_last_dispatch
    excludes from the count. Deliberately narrower than _is_orchestration_path (which also
    passes .md files and out-of-root paths that ARE counted), so the deny matches the count."""
    norm = str(path).replace("\\", "/")
    return (
        _is_uri_path(norm)
        or norm.startswith(("docs/", ".atlas/"))
        or "/docs/" in norm
        or "/.atlas/" in norm
    )


def _is_scratch_path(path):
    """Session scratch space (the Claude Code scratchpad, /tmp, TMPDIR) is not target code;
    denying or counting writes there wastes turns. Shared: atlas_scope.is_scratch_path."""
    import atlas_scope

    return atlas_scope.is_scratch_path(path)


def _deny(reason):
    # Documented PreToolUse blocking form (code.claude.com/docs/en/hooks.md):
    # exit 0 with hookSpecificOutput.permissionDecision "deny" plus a reason.
    out = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
    print(json.dumps(out))


# A block label starts a clause: at the beginning of a line (tolerating markdown decoration: `- `, `> `, `# `,
# `**GOAL:**`) or right after a sentence break (`. `, `; `) - leads write whole specs on one line. Mentions inside
# prose or parentheses ("(goal: ...)", "fix it, goal: x") and SUBGOAL: are not blocks.
_CLAUSE_START = r"(?:^[ \t]*(?:[>#*_-]+[ \t]*)*|(?<=[.;!?])[ \t]+)"
_LABEL_SUFFIX = r"[ \t]*[*_]*[ \t]*:[*_]*"
# A block ENDS at the next LINE-start label only: an ALL-CAPS token inside the
# block's own text (`xd://MCP__LEAN_CTX_...`, `HTTP:`, a quoted `NOTE:`) must
# not truncate it. The START label stays clause-anchored above.
from atlas_lazyre import lre  # noqa: E402
_NEXT_LABEL_LINE_RE = lre(
    r"(?m)^[ \t]*(?:[>#*_-]+[ \t]*)*"
    + r"[A-Z][A-Z &/-]{2,}(?:\(S\))?"  # (S): CLAUDE.md spells DELIVERABLE(S):
    + _LABEL_SUFFIX
)


def _block_body(prompt, labels):
    """Text of the first block labelled with any of `labels` (case-insensitive,
    clause-anchored): everything after its label up to the next ALL-CAPS label.
    None when no such block exists."""
    for label in labels:
        m = re.search(
            _CLAUSE_START + re.escape(label.rstrip(":")) + _LABEL_SUFFIX,
            prompt,
            re.I | re.M,
        )
        if not m:
            continue
        rest = prompt[m.end() :]
        nxt = _NEXT_LABEL_LINE_RE.search(rest)
        return rest[: nxt.start()] if nxt else rest
    return None


_SPEC_HINTS = {
    "GOAL:": "<one measurable sentence>",
    "DELIVERABLE:": "<the exact artifact>",
    "SUCCESS CRITERIA:": "<independently checkable, each with its evidence>",
    "OUT OF SCOPE:": "<what not to touch>",
    "STOP CONDITIONS:": "<deliberate blockers only: a file marked off-limits, withheld access, a safety guardrail, a decision the lead must make. Diagnose and retry ordinary errors.>",
    "REPORT:": "STATUS, STEPS, FILES_CHANGED, EVIDENCE, DELIVERABLE, NEXT",
}


def _spec_skeleton(missing):
    """Paste-ready lines for exactly the labels `missing` (entries may end ' (empty)')."""
    labels = [m.replace(" (empty)", "") for m in missing]
    return "\n".join(f"{label} {_SPEC_HINTS[label]}" for label in labels)


SPEC_DENIES_RELPATH = (".atlas", ".run", "spec_denies")


def _spec_advisory_claimed(root, session):
    """Claim the one-shot advisory for this session's FIRST spec-requirement
    offense: True means "advisory now, deny from the second offense". The
    marker lives under the project root; without one there is nowhere to
    record the offense, so the dispatch keeps the old deny."""
    if root is None:
        return False
    import hashlib

    try:
        marker = (
            root.joinpath(*SPEC_DENIES_RELPATH)
            / hashlib.sha256(str(session or "").encode()).hexdigest()
        )
        marker.parent.mkdir(parents=True, exist_ok=True)
        with marker.open("x"):
            pass
        return True
    except FileExistsError:
        return False
    except Exception:
        return False  # unrecordable -> the deny stays


def _advisory(msg):
    """PreToolUse 200 + additionalContext: the call proceeds, the model is told."""
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": msg,
                }
            }
        )
    )


_SCOPE_LINE = lre(r"^SCOPE:\s*([\w-]+)/(\w+)\s*$", re.M)


# Absolute paths of THIS plugin's scripts: ${CLAUDE_PLUGIN_ROOT} is expanded only by the hook runner,
# never in the lead's Bash, where it ran the repo's scripts instead of the installed ones (live-230).
def _user_facing_scripts_dir():
    """Scripts dir as the user's CLAUDE_PLUGIN_ROOT spells it (the same value SessionStart
    prints), NOT symlink-resolved: the cache path is often a symlink and a resolved realpath
    in deny text reads as a different plugin. realpath stays for internal comparisons only."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "").strip()
    base = Path(root) if root else Path(os.path.abspath(__file__)).parents[1]
    return base / "scripts"


_OWN_SCRIPTS = _user_facing_scripts_dir()
RESOLVE_CMD = (
    f'python3 "{_OWN_SCRIPTS / "atlas_resolve.py"}" <class> <effort> --paths a,b'
)
SPAWN_TEAM_CMD = (
    f'python3 "{_OWN_SCRIPTS / "atlas_mux.py"}" spawn-team --class C --effort E '
    '--paths a,b --task "..."'
)
# Measured over 7 days: resolver invoked 0 times, SCOPE on 8 of 166 dispatches. Advice did not move it; a deny does.
# ATLAS_BURST_SECS=0 silences the burst advisory (test suites that fire many dispatches back to back).
# 30 s: a parallel fan-out of several explorers is emitted over several seconds of model time; 10 s split it.
BURST_SECS = 30


def _scope_matrix():
    """(resolve, {class: [efforts]}, roles seen anywhere in the matrix, (class aliases, effort aliases))
    from scripts/atlas_resolve.py and contracts/scope-matrix.json."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import atlas_resolve

    matrix = json.loads(atlas_resolve.MATRIX.read_text())
    classes = matrix["classes"]
    roles = {
        t["role"] for c in classes.values() for cell in c.values() for t in cell["team"]
    }
    aliases = (matrix.get("class_aliases", {}), matrix.get("effort_aliases", {}))
    return atlas_resolve.resolve, {k: sorted(v) for k, v in classes.items()}, roles, aliases


_ROLE_CLASS = {
    "implementer": "implement",
    "verifier": "verify",
    "explorer": "audit",
    "docs-curator": "docs",
    "ui-runtime-tester": "ui-test",
    "db-prober": "db",
    "test-engineer": "test",
}


def _scope_suggestion(agent):
    """Paste-ready SCOPE line whose team holds `agent`'s role; "" when the role is not a matrix role."""
    cls = _ROLE_CLASS.get(agent.split(":", 1)[-1])
    return f"\nFor {agent} use: SCOPE: {cls}/medium" if cls else ""


def _scope_problem(tinput):
    """Deny text for an atlas:* dispatch with no SCOPE line, no resolvable one, or none whose team holds
    this role; "" otherwise. Roles the matrix never names (runner, docs-auditor...) only need a line.
    Every SCOPE line counts (a batch context's line plus the task's own); aliases like med/explore normalize."""
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return ""
    try:
        resolve, classes, known, (class_alias, effort_alias) = _scope_matrix()
    except Exception as exc:  # a broken resolver is a plugin fault, not the lead's: fail open, observably
        _record_fault(exc)
        return ""
    found = _SCOPE_LINE.findall(str(tinput.get("prompt") or ""))
    if not found:
        efforts = sorted({e for v in classes.values() for e in v})
        return (
            f"DENY - this dispatch to {agent} has no `SCOPE: <class>/<effort>` line. Classify the task, "
            f"then resolve its team:\n  {RESOLVE_CMD}\nclasses: {', '.join(classes)}; efforts: "
            f"{', '.join(efforts)}{_scope_suggestion(agent)}\nAdd `SCOPE: <class>/<effort>` "
            f"to the prompt and re-dispatch. 2+ workers: run them as tmux panes with\n  {SPAWN_TEAM_CMD}"
        )
    if len({(c.lower(), e.lower()) for c, e in found}) > 1:
        return (
            f"DENY - this dispatch to {agent} carries {len(found)} SCOPE lines; one dispatch carries "
            f"one SCOPE line. Keep the single `SCOPE: <class>/<effort>` that fits and re-dispatch:\n  {RESOLVE_CMD}"
        )
    role = agent.split(":", 1)[1]
    errors, off_team = [], []
    roles: list[str] = []
    for cls, effort in found:
        cls = class_alias.get(cls.lower(), cls)
        effort = effort_alias.get(effort.lower(), effort)
        try:
            roles = [t["role"] for t in resolve(cls, effort)["team"]]
        except ValueError as exc:
            errors.append(f"SCOPE {cls}/{effort} does not resolve: {exc}")
            continue
        if role in roles or role not in known:
            return ""
        off_team.append(
            f"SCOPE {cls}/{effort} resolves to team {roles}; '{role}' is not on it"
        )
    detail = "; ".join(off_team or errors)
    fix = (
        f"Dispatch one of {roles}, or re-classify"
        if off_team and len(found) == 1
        else "Re-classify"
    )
    return f"DENY - {detail}. {fix}:\n  {RESOLVE_CMD}{_scope_suggestion(agent)}"


# A read-only role whose own pinned model (`model:` in agents/<role>.md) is haiku/sonnet-class is cheap
# exploration: it may run in parallel (never edits, so it cannot collide with a teammate). The dispatch's
# `model` param is not read (the docs say never to pass one); an opus or unpinned role is handled normally.
_CHEAP_MODEL = lre(r"(?i)(?<![a-z])(?:haiku|sonnet)(?![a-z])")


def _cheap_exploration(tinput):
    """True for a READ_ONLY_ROLES dispatch whose role pins a haiku or sonnet model (`model:` in agents/<role>.md).
    The pin decides, not the dispatch's `model` param: the docs tell the lead never to pass one."""
    agent = _norm_agent(tinput.get("subagent_type"))
    if not _is_read_only_role(agent):
        return False
    role = agent.split(":", 1)[-1] if agent.startswith("atlas:") else agent[len("atlas-") :]
    return bool(_CHEAP_MODEL.search(_frontmatter_model(role) or ""))


def _burst_note(root, session, exempt=False, tool_use_id=None):
    """(concurrent, text) for an atlas:* dispatch inside BURST_SECS of an earlier one: that is a team, and
    teams run as tmux panes. `concurrent` is True when an earlier in-process dispatch has no PostToolUse yet
    (a foreground Agent call posts when it returns, so a sequential dispatch finds the list empty).
    `exempt` (cheap read-only exploration): never denied and never holds a slot (its PostToolUse finds no owner and is a no-op).
    The slot is recorded under the dispatch's tool_use_id (`owners`) so its PostToolUse closes THAT slot, not the oldest.
    The state rides in the per-session autoname store (already flock-serialised for parallel batches)."""
    import time

    tuid = str(tool_use_id or _PAYLOAD_TUID[0] or "")

    try:
        window = float(os.environ.get("ATLAS_BURST_SECS", BURST_SECS))
    except ValueError:
        window = BURST_SECS
    if window != window or window in (float("inf"), float("-inf")):
        window = BURST_SECS  # nan silently disabled the gate; inf never expired a lost slot
    if window <= 0:
        return False, ""
    now = time.time()
    try:
        with _name_state(root, session) as st:
            last, st["last_dispatch"] = st.get("last_dispatch", 0), now
            live = [t for t in st.get("open", []) if now - float(t) < window]
            concurrent = bool(live) and not _omp_harness() and not exempt
            # a denied dispatch never ran: it must not hold the slot; an exempt explorer never
            # opens one, or a critic/planner/verifier right behind it would read as concurrent
            holds = not concurrent and not exempt
            st["open"] = live + [now] if holds else live
            st["slot"] = now if holds else None
            if tuid and holds:
                owners = dict(st.get("owners") or {})
                owners[tuid] = now
                st["owners"] = dict(list(owners.items())[-64:])  # bounded: expired slots keep their owner entry
            if exempt:
                return False, ""
    except Exception as exc:
        _record_fault(exc)
        return False, ""
    if concurrent:
        mux_off = atlas_env.knob_off("ATLAS_MUX")
        head = (
            "[atlas] ADVISORY (ATLAS_MUX=off)" if mux_off else "DENY"
        ) + f" - another in-process atlas:* dispatch of this session is still running. "
        return not mux_off, (
            head + "Two or more workers are a team and run as tmux panes, one distinct task per member "
            "(--task-file with `## member: <role>` sections):\n"
            f"  {SPAWN_TEAM_CMD}\nthen `atlas_mux.py wait --team T`, read the board, `atlas_mux.py reap --team T`. "
            "One bounded worker may stay in-process: re-dispatch this one after the running worker returns."
        )
    if now - float(last or 0) >= window:
        return False, ""
    return False, (
        f"[atlas] ADVISORY - 2nd atlas dispatch within {window:g} s: this is a team. Run it as tmux panes "
        "with `atlas_mux.py spawn-team` (full command: the SessionStart team flow), then `wait` and `reap` "
        "(omp: the atlas_team tool)."
    )


# Closing roles run after the work and stay in-process; every other atlas role is a working role.
# completion_gate_core._is_working_role mirrors this set.
CLOSING_ROLES = frozenset(
    {"planner", "verifier", "completeness-critic", "docs-curator", "docs-auditor"}
)


# D11: roles whose agent definition disallows Write/Edit (agents/explorer.md, agents/db-prober.md). They
# are "working" for the delegation mandate (completion_gate_core counts them as delegated work) but not for
# the team deny: the deny exists so editing subagents run as a tmux team with isolated files, and a
# read-only role cannot edit, cannot conflict with a teammate, and is the cheapest lookup there is. Denying
# a lone `SCOPE: audit/*` explorer forced a tmux team for a grep. verifier is already in CLOSING_ROLES.
# READ_ONLY_ROLES (one definition, shared with the Stop gate) is imported lazily: see __getattr__.


def _is_read_only_role(subagent_type):
    from completion_gate_core import READ_ONLY_ROLES

    agent = _norm_agent(subagent_type)
    for prefix in ("atlas:", "atlas-"):
        if agent.startswith(prefix):
            return agent[len(prefix) :] in READ_ONLY_ROLES
    return False


def _is_working_role(subagent_type):
    """True for an atlas: (or atlas-) role that is not a closing role."""
    agent = str(subagent_type or "")
    for prefix in ("atlas:", "atlas-"):
        if agent.startswith(prefix):
            role = agent[len(prefix) :]
            return bool(role) and role not in CLOSING_ROLES
    return False


def _working_seats(tinput, root, session):
    """(class, effort, working seats) for this dispatch: the SCOPE line whose team holds the role (else the
    first that resolves), else prompt_optimizer_core.resolved_scope for the session. None when unknown."""
    role = _norm_agent(tinput.get("subagent_type")).split(":", 1)[-1]
    try:
        resolve, _classes, _known, (class_alias, effort_alias) = _scope_matrix()
        first = None
        for cls, effort in _SCOPE_LINE.findall(str(tinput.get("prompt") or "")):
            cls = class_alias.get(cls.lower(), cls)
            effort = effort_alias.get(effort.lower(), effort)
            try:
                team = resolve(cls, effort)["team"]
            except ValueError:
                continue
            seats = sum(
                int(t.get("count", 1)) for t in team if t["role"] not in CLOSING_ROLES
            )
            if role in [t["role"] for t in team]:
                return cls, effort, seats
            first = first or (cls, effort, seats)
        if first:
            return first
    except Exception as exc:
        _record_fault(exc)
    try:
        import prompt_optimizer_core

        got = prompt_optimizer_core.resolved_scope(session, str(root) if root else None)
        if got:
            return str(got["task_class"]), str(got["effort"]), int(got["working_seats"])
    except Exception:  # route's resolver absent or unreadable: fail open
        pass
    return None


def _run_key(conn, run_id):
    """Identity of the current run: DB file, run id and the user prompt that opened it."""
    db, prompt = "", 0
    with contextlib.suppress(Exception):
        db = str(conn.execute("PRAGMA database_list").fetchone()[2])
    with contextlib.suppress(Exception):
        import atlas_db

        prompt = conn.execute(
            "SELECT COALESCE(MAX(id),0) FROM events WHERE run_id=? AND tool=?",
            (run_id, atlas_db.PROMPT_BOUNDARY_TOOL),
        ).fetchone()[0]
    return f"{db}|{run_id}|{prompt}"


_PATHS_LINE = lre(r"^[ \t]*PATHS[ \t]*:[ \t]*(\S.*?)[ \t]*$", re.M)


def _dispatch_paths(tinput):
    """Comma-joined paths the dispatch names (a `paths` argument or a line-start `PATHS:` line), else ""."""
    got = tinput.get("paths")
    if isinstance(got, (list, tuple)):
        items = [str(p) for p in got]
    elif isinstance(got, str) and got.strip():
        items = re.split(r"[,\s]+", got)
    else:
        m = _PATHS_LINE.search(str(tinput.get("prompt") or ""))
        items = re.split(r"[,\s]+", m.group(1)) if m else []
    return ",".join(p for p in items if p)


def _route_brief(base, tinput):
    """Write the denied dispatch's prompt to <base>/.atlas/.run/briefs/<name-or-role>-<hash>.md and return the
    path: the routed dispatch must not lose its brief, the team launcher reads it with --task-file. None on
    failure (fail-open: the ROUTE text then carries a placeholder)."""
    import hashlib

    try:
        prompt = str(tinput.get("prompt") or "")
        role = _norm_agent(tinput.get("subagent_type")).split(":", 1)[-1]
        stem = re.sub(r"[^A-Za-z0-9._-]+", "-", str(tinput.get("name") or "").strip() or role)
        stem = stem.strip(".-")[:60] or "brief"
        digest = hashlib.sha1(prompt.encode("utf-8", "replace")).hexdigest()[:8]
        path = Path(base).joinpath(".atlas", ".run", "briefs", f"{stem}-{digest}.md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(prompt, encoding="utf-8")
        return path
    except Exception as exc:
        _record_fault(exc)
        return None


def _team_blocks(tinput):
    """True when _team_note would deny (route) this dispatch: a working, non-read-only atlas: role with tmux
    on PATH, outside omp and with ATLAS_TEAM_GATE on. Pure: touches no state, so the early checks in
    _pre_tool_use can ask it without counting the dispatch toward the advisory."""
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return False
    if not _is_working_role(agent) or _is_read_only_role(agent):
        return False
    import atlas_hook_guard  # lazy module: see the PEP 562 note at the top

    return atlas_hook_guard.team_gate_routes()


def _team_route(deny, tinput, root, session, run_key, cwd=None):
    """Run the team check now when it would route this dispatch; True when it denied. Used ahead of the
    paths that return before _scope_gate (unarmed session, one-time spec advisory), so the FIRST working
    dispatch of a session is routed like every later one instead of running in-process."""
    if not _team_blocks(tinput):
        return False
    blocked, text = _team_note(root, session, tinput, run_key, cwd)
    if blocked:
        deny("team", text)
    return blocked


def _team_note(root, session, tinput, run_key, cwd=None):
    """(deny, text) for a working-role atlas: dispatch. With tmux on PATH every in-process working dispatch is
    denied (the first one and a one-seat scope too): working subagents run as a tmux team or crew. Without tmux,
    under omp or with ATLAS_TEAM_GATE=off the 2nd in-process working dispatch of a run whose resolved team has
    2+ working seats gets an advisory. Closing roles and read-only roles (READ_ONLY_ROLES) are never counted or denied. Fail-open."""
    import shutil

    if not run_key or not _is_working_role(tinput.get("subagent_type")):
        return False, ""
    if _is_read_only_role(tinput.get("subagent_type")):
        return False, ""  # D11: neither denied nor counted toward the advisory
    off = atlas_env.knob_off("ATLAS_TEAM_GATE")
    omp = _omp_harness()
    tmux = bool(shutil.which("tmux"))
    blocked = tmux and not off and not omp
    prior = 0
    try:
        with _name_state(root, session) as st:
            team = st.get("team") or {}
            if team.get("run") != run_key:
                team = {"run": run_key, "working": 0}
            prior = int(team.get("working", 0))
            if team.get("launched"):
                prior = 0  # this run already ran a tmux team or crew: no in-process advisory count
            if blocked:
                slot = st.get("slot")
                if slot is not None and st.get("open") and st["open"][-1] == slot:
                    st["open"].pop()  # a denied dispatch never ran: free the burst slot it took
                    st["owners"] = {k: v for k, v in (st.get("owners") or {}).items() if v != slot}
                st["slot"] = None
            else:
                team["working"] = prior + 1
            st["team"] = team
    except Exception as exc:
        _record_fault(exc)
        if not blocked:
            return False, ""
    scope = _working_seats(tinput, root, session) if (blocked or prior) else None
    cmds = (
        "Run a team (scripts under ${CLAUDE_PLUGIN_ROOT}/scripts/):\n"
        "  atlas_mux.py spawn-team --class {cls} --effort {effort} --paths a,b --task-file T\n"
        'or a crew:\n  atlas_crew.py run --spec S --files G --goal "..."\n'
    )
    if blocked:
        import shlex

        role = _norm_agent(tinput.get("subagent_type"))
        if scope:
            cls, effort = scope[0], scope[1]
        else:  # no SCOPE line and no resolved scope: the matrix class whose team holds this role
            cls, effort = _ROLE_CLASS.get(role.split(":", 1)[-1], "implement"), "medium"
        # The routed case is an instruction, not an error: the brief is saved where the launcher reads it and
        # the command is complete, so the lead pastes it as is.
        brief = _route_brief(root or (Path(cwd) if cwd else Path(os.getcwd())), tinput)
        paths = _dispatch_paths(tinput)
        cmd = (
            f'python3 "${{CLAUDE_PLUGIN_ROOT}}/scripts/atlas_mux.py" spawn-team --class {cls} --effort {effort}'
            + (f" --paths {shlex.quote(paths)}" if paths else "")
            + f" --task-file {shlex.quote(str(brief)) if brief else 'T'}"
        )
        return True, (
            "ROUTE - this work goes to a tmux team: run the command below\n"
            f"  {cmd}\n"
            f"The task file holds this {role} dispatch's prompt. With tmux on PATH working subagents run as a "
            'tmux team or crew (atlas_crew.py run --spec S --files G --goal "..."), never in-process. '
            "Closing roles (planner, verifier, completeness-critic, docs-curator, docs-auditor) stay in-process."
        )
    if not (scope and scope[2] >= 2):
        return False, ""
    cls, effort, seats = scope
    if off:
        head = "[atlas] ADVISORY (ATLAS_TEAM_GATE=off)"
    else:
        head = "[atlas] ADVISORY (omp)" if omp else "[atlas] ADVISORY (no tmux)"
    return False, (
        f"{head} - 2nd in-process working dispatch this run; SCOPE {cls}/{effort} = {seats} working seats. "
        + cmds.replace("{cls}", cls).replace("{effort}", effort)
        + "Ways out: run that team or crew command."
    )


def _simple_task(conn, root, session, run_id):
    """True when this session's current task is simple, so the lead does it inline with no deny and no STOP
    nudge: the resolved scope has exactly one working seat or effort `low`, and no team or crew was launched
    in this run. No resolved scope, a launched team, ATLAS_INLINE_SIMPLE=off or any error: False (today's
    gates apply)."""
    if atlas_env.knob_off("ATLAS_INLINE_SIMPLE"):
        return False
    try:
        scope = _working_seats({}, root, session)  # empty input: the session's resolved scope only
        if not scope:
            return False
        _cls, effort, seats = scope
        if not (int(seats) == 1 or str(effort).lower() == "low"):
            return False
        # A launch is logged as this marker row (see _run): once the run went to a team it is not simple.
        launched = conn.execute(
            "SELECT 1 FROM events WHERE run_id=? AND tool=? LIMIT 1",
            (run_id, "atlas_mux:spawn-team"),
        ).fetchone()
        return launched is None
    except Exception as exc:
        _record_fault(exc)
        return False


def _not_simple_note(conn, root, session, run_id):
    """Why this session is not classed as simple, naming only the reasons that apply (the inverse of
    _simple_task) and, for an unresolved scope, how a scope really gets resolved: atlas_resolve.py only
    looks a team up and stores nothing, the session scope is set when the user's prompt is routed."""
    reasons = []
    if atlas_env.knob_off("ATLAS_INLINE_SIMPLE"):
        reasons.append("ATLAS_INLINE_SIMPLE is off")
    scope = None
    try:
        scope = _working_seats({}, root, session)
    except Exception as exc:
        _record_fault(exc)
    fix = ""
    if not scope:
        reasons.append("no scope is resolved")
        fix = (
            " atlas_resolve.py does not classify the run (it only looks a team up). The scope is set when "
            "your prompt is routed: if this is one file, name the file in the next prompt and it is classed "
            "as one seat; otherwise route the edit as above."
        )
    else:
        cls, effort, seats = scope
        if not (int(seats) == 1 or str(effort).lower() == "low"):
            reasons.append(f"the resolved scope {cls}/{effort} has {seats} working seats")
    try:
        launched = conn.execute(
            "SELECT 1 FROM events WHERE run_id=? AND tool=? LIMIT 1",
            (run_id, "atlas_mux:spawn-team"),
        ).fetchone()
        if launched is not None:
            reasons.append("a team or crew was launched in this run")
    except Exception as exc:
        _record_fault(exc)
    why = "; ".join(reasons) or "its scope could not be read"
    return f"(Simple tasks (one seat or effort low) are exempt; this session is not classed as simple: {why}.{fix})"


def _mark_team_launched(root, session, run_key):
    """Record that this run launched a tmux team or crew, so _team_note stops counting. Fail-open."""
    if not run_key:
        return
    try:
        with _name_state(root, session) as st:
            team = st.get("team") or {}
            if team.get("run") != run_key:
                team = {"run": run_key, "working": 0}
            team["launched"] = True
            st["team"] = team
    except Exception as exc:
        _record_fault(exc)


def _omp_harness():
    return (
        os.environ.get("ATLAS_HARNESS") == "omp"
        or os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp"
    )


def _close_dispatch(payload):
    """PostToolUse:Agent: an open in-process dispatch of the session has returned; close ITS slot (found by
    tool_use_id), or the oldest when the payload carries no id we recorded. Fail-open."""
    try:
        tin = payload.get("tool_input")
        # A background Agent posts at launch while its worker keeps running: keep its slot so the
        # window (not the PostToolUse) bounds it and a 2nd background dispatch is still denied.
        if isinstance(tin, dict) and tin.get("run_in_background") is True:
            return
        cwd = payload.get("cwd")
        root = find_root(Path(cwd if isinstance(cwd, str) and cwd else os.getcwd()))
        with _name_state(root, payload.get("session_id")) as st:
            owners = dict(st.get("owners") or {})
            tuid = str(payload.get("tool_use_id") or "")
            if tuid in owners:
                slot = owners.pop(tuid)
                if slot in st.get("open", []):
                    st["open"].remove(slot)  # its own slot; already expired by the window: nothing to free
                st["owners"] = owners
            elif not tuid and st.get("open"):
                st["open"].pop(0)  # no id at all (non-Claude harness): oldest slot
            # an id nobody recorded belongs to a denied dispatch: it must not free a running worker's slot
    except Exception as exc:
        _record_fault(exc)


def _scope_gate(deny, tinput, root, session, run_key=None, cwd=None):
    """Last dispatch check: SCOPE deny (ATLAS_SCOPE_GATE=off downgrades it to advisory), then the concurrent
    in-process deny / burst advisory (ATLAS_MUX=off downgrades the deny to advisory)."""
    problem = _scope_problem(tinput)
    if problem and not atlas_env.knob_off("ATLAS_SCOPE_GATE"):
        deny("scope", problem)
        return
    notes = (
        [problem.replace("DENY - ", "[atlas] ADVISORY (ATLAS_SCOPE_GATE=off) - ", 1)]
        if problem
        else []
    )
    if _norm_agent(tinput.get("subagent_type")).startswith("atlas:"):
        blocked, text = _burst_note(root, session, _cheap_exploration(tinput))
        if blocked:
            deny("mux", text)
            return
        notes.append(text)
        blocked, text = _team_note(root, session, tinput, run_key, cwd)
        if blocked:
            deny("team", text)
            return
        notes.append(text)
    note = "\n".join(n for n in notes if n)
    if note:
        _advisory(note)


def _lean_ctx_reachable(root=None):
    """True when the lean-ctx tools can actually be loaded: the binary is on PATH AND an MCP server
    for it is configured for this project (the detection the native-tool policy uses). The omp
    bridge always has its bash tool commands. Demanding a tool that is not installed only denies the
    dispatch for something nobody can comply with."""
    if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp":
        return True
    import shutil

    try:
        if not shutil.which("lean-ctx"):
            return False
        base = Path(root) if root else None
        if base is None:
            cwd = Path(_PAYLOAD_CWD[0] or os.getcwd())
            base = find_root(cwd) or cwd
        return _lean_ctx_loadable(base)
    except Exception as exc:  # fail open (nothing demanded) but leave a trace
        _record_fault(exc, hook="dispatch_tripwire.lean_ctx_probe")
    return False


def _lean_ctx_loadable_keys(base) -> list:
    """Server keys that look like lean-ctx, DEFINED (an mcpServers entry) and not disabled for this project,
    in the documented precedence: <project>/.mcp.json; <project>/.claude/settings*.json; ~/.claude.json
    (top-level, then projects[<root>]); ~/.claude/settings.json. An enabledMcpjsonServers name only approves
    a server some .mcp.json defines; a name with no definition, or one in a disabled list, can never load,
    so it is not a key. The hook sees only these files: a server a plugin provides or an --mcp-config file
    adds is invisible here (so it counts as not loadable, which fails toward allowing native tools).
    Raises on unreadable config: the callers decide how to fail."""
    home = Path.home()
    defined: list = []
    disabled: set = set()
    mcp = _read_json(base / ".mcp.json") or {}
    defined += _lean_hits(mcp.get("mcpServers"))
    project_settings = sorted((base / ".claude").glob("settings*.json"))
    for path in project_settings + [home / ".claude" / "settings.json"]:
        data = _read_json(path) or {}
        if isinstance(data.get("disabledMcpjsonServers"), list):
            disabled.update(str(n) for n in data["disabledMcpjsonServers"])
    for path in project_settings:
        defined += _lean_hits((_read_json(path) or {}).get("mcpServers"))
    claude_json = _read_json(home / ".claude.json") or {}
    defined += _lean_hits(claude_json.get("mcpServers"))
    projects = claude_json.get("projects")
    project = projects.get(str(base)) if isinstance(projects, dict) else None
    if isinstance(project, dict):
        defined += _lean_hits(project.get("mcpServers"))
        if isinstance(project.get("disabledMcpServers"), list):
            disabled.update(str(n) for n in project["disabledMcpServers"])
    defined += _lean_hits((_read_json(home / ".claude" / "settings.json") or {}).get("mcpServers"))
    return [key for key in defined if key not in disabled]


def _lean_ctx_loadable(base) -> bool:
    """True when a lean-ctx server is defined and not disabled for this project. The one decision both the
    native Grep/Glob/Bash deny policy (_lean_ctx_server_key) and the toolkit gate use, so a session is never
    denied native search while lean-ctx cannot load. Raises on unreadable config."""
    return bool(_lean_ctx_loadable_keys(base))


def _plugin_enabled(fragment):
    """True when ~/.claude/settings.json enabledPlugins has a truthy entry whose key contains `fragment`."""
    with contextlib.suppress(Exception):
        data = _read_json(Path.home() / ".claude" / "settings.json") or {}
        plugins = data.get("enabledPlugins")
        if isinstance(plugins, dict):
            return any(fragment in str(k) and v for k, v in plugins.items())
    return False


def _toolkit_gap(tinput, root=None):
    """An atlas:* dispatch whose prompt never orders real code-nav tools.

    Measured: 3 of 12 recorded subagent runs got no TOOLS block and made 0 MCP calls,
    reading the repo through Bash grep/cat instead. Requiring ToolSearch alone was not
    enough when the batch omitted lean-ctx; require both the load step and a
    named code-nav tool (lean-ctx, ctx_search, ctx_read, ctx_compose) so agents cannot
    "ToolSearch" a decoy and still grep.
    """
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return None  # forks inherit the parent's loaded tools; non-atlas agents opt out
    if not _lean_ctx_reachable(root):
        return None  # lean-ctx is not installed/configured: nothing to demand
    # Docs-only roles still benefit from lean-ctx; keep the bar for all atlas:*.
    # The tools must be named inside a line-anchored TOOLS: block: the words "ToolSearch" and "lean-ctx" in prose
    # (or in a decoy sentence) are not an instruction the subagent can follow.
    prompt = _block_body(str(tinput.get("prompt") or ""), ("TOOLS:",)) or ""
    low = prompt.lower()
    # ATLAS_TOOLKIT_LOAD=omp is set only by the omp hook bridge: omp has no ToolSearch (tools are bash tool commands),
    # so the load step cannot be asked of it. The named-navigation-tool requirement below still applies.
    has_load = (
        "ToolSearch" in prompt
        or "toolsearch" in low
        or os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp"
    )
    has_nav = (
        "lean-ctx" in low
        or "lean_ctx" in low
        # Any ctx_* tool mention or (legacy omp) xd:// device path routes the subagent to
        # real tools: the whitelist used to need a code edit per new device
        # name, and every such miss was a denied round-trip (friction F12).
        # Keep the deny only when the TOOLS block is empty.
        or "xd://" in low
        or any(tok.startswith("ctx_") for tok in re.split(r"[^a-z0-9_]+", low))
    )
    if has_load and has_nav:
        return None
    return agent


def _toolkit_gap_reason(tool, gap):
    """Deny text for a dispatch missing its code-nav TOOLS block.

    Claude wording asks for a batched ToolSearch. ATLAS_TOOLKIT_LOAD=omp (set only by the omp bridge) means the
    caller has no ToolSearch, so it is told the one-line block it can actually write instead."""
    if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp":
        return (
            f"DENY - this {tool} dispatch is missing the code-nav TOOLS block. Add one line to the task, "
            "e.g. `TOOLS: use lean-ctx via its bash tool commands (run mcp__lean_ctx_ctx_search -j '<JSON>', "
            "_ctx_read, _ctx_glob); noisy output via context-mode ctx_execute`. "
            f"Without it {gap} greps the tree."
        )
    return (
        f"DENY - this {tool} dispatch is missing the code-nav TOOLS block. "
        "Paste subagent-kit.md / tool-routing.md: one batched ToolSearch that "
        "includes lean-ctx (ctx_compose/ctx_search/ctx_read), plus "
        "context-mode for noisy output. The subagent must run that before "
        "Read/Grep/Bash, never Bash grep. Write exactly this line in the task: "
        "`TOOLS: ToolSearch lean-ctx (ctx_compose, ctx_search, ctx_read); context-mode for noisy output.` "
        "(Where lean-ctx is not loadable the gate does not ask for it; a `TOOLS: Grep, Glob, Read` line is enough.) "
        f"Without it {gap} greps the tree."
    )


def _unbounded_dispatch(tinput):
    """An atlas:* dispatch with no finish line, or several tasks crammed in one.

    Two failure modes, one check. A prompt missing the bounding blocks gets a
    subagent that runs until it wanders; a prompt carrying more than one GOAL
    is a whole wave compressed into a single context, which is the opposite of
    delegation - it is the orchestrator's own sprawl moved one level down.

    Returns (agent, missing_blocks, goal_count) or None when the spec holds.
    """
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return None  # forks inherit the parent's brief; non-atlas agents opt out
    prompt = str(tinput.get("prompt") or "")
    # Each block must be a clause-anchored label with a non-empty body: a keyword mentioned in prose, or a label
    # left empty, is not a finish line.
    missing = []
    for variants in REQUIRED_SPEC_BLOCKS:
        body = _block_body(prompt, variants)
        if body is None:
            missing.append(variants[0])
        elif not re.search(r"\w", body):
            missing.append(variants[0] + " (empty)")
    # SUBGOAL:/STRETCH GOAL: never inflate the count.
    goals = len(re.findall(r"(?im)^[ \t]*GOAL[ \t]*:", prompt))
    if not missing and goals <= 1:
        return None
    return agent, missing, goals


_PROTOCOL_FILE = (
    Path(__file__).resolve().parent.parent / "contracts" / "worker-protocol.json"
)
_PROTOCOL_CACHE = {}


def _mechanical_tier():
    """(agent, maxSteps) from contracts/worker-protocol.json; defaults on any problem."""
    if "tier" not in _PROTOCOL_CACHE:
        agent, max_steps = "runner", 7
        with contextlib.suppress(Exception):
            tier = json.loads(_PROTOCOL_FILE.read_text(encoding="utf-8")).get(
                "mechanicalTier", {}
            )
            agent = str(tier.get("agent") or agent)
            max_steps = int(tier.get("maxSteps") or max_steps)
        _PROTOCOL_CACHE["tier"] = (agent, max_steps)
    return _PROTOCOL_CACHE["tier"]


_BLOCK_LABEL_RE = lre(r"^[ \t]*[A-Z][A-Z &/-]{2,}[ \t]*:")
_NUMBERED_RE = lre(r"^[ \t]*\d+[.)][ \t]+\S")


def _runner_steps_problem(tinput):
    """Deny text when a mechanical-tier (runner) dispatch lacks a capped STEPS block."""
    agent, max_steps = _mechanical_tier()
    if _norm_agent(tinput.get("subagent_type")) != "atlas:" + agent:
        return None
    prompt = str(tinput.get("prompt") or "")
    m = re.search(r"(?im)^[ \t]*STEPS[ \t]*:", prompt)
    if not m:
        return (
            f"DENY - an atlas:{agent} dispatch must carry numbered STEPS: the runner is "
            "the mechanical tier and follows exact steps, it makes no decisions. "
            f"Add a STEPS: block with numbered lines (1. ..., 2. ...), at most {max_steps}."
        )
    count = 0
    rest = prompt[m.end() :].split("\n")[1:]  # lines after the STEPS: line
    inline = prompt[m.end() :].split("\n", 1)[0]
    if _NUMBERED_RE.match(inline):
        count += 1
    for line in rest:
        if _BLOCK_LABEL_RE.match(line):
            break
        if _NUMBERED_RE.match(line):
            count += 1
    if count == 0:
        return (
            f"DENY - the STEPS: block of this atlas:{agent} dispatch has no numbered "
            f"lines. Write each step as a numbered line (1. ..., 2. ...), at most {max_steps}."
        )
    if count > max_steps:
        return (
            f"DENY - this atlas:{agent} dispatch has {count} numbered STEPS but the cap is {max_steps}. "
            f"Split the work into several runner dispatches of at most {max_steps} steps each."
        )
    return None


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
DEFAULT_REPORT_LINE = "REPORT: STATUS: DONE|FAILED|BLOCKED as the first line, then file:line findings, then one line per file touched, then DELIVERABLE in plain full sentences that a reader who saw none of the work can act on"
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


def _role_block(agent, root=None):
    """Ready-to-paste dispatch for `agent` (an atlas:* role): the call line plus
    every block the gate checks (TOOLS, the six spec blocks, STEPS for the runner)."""
    role = agent.split(":", 1)[-1]
    if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp":
        tools = (
            "TOOLS: use lean-ctx via its bash tool commands (run mcp__lean_ctx_ctx_search -j '<JSON>', "
            "_ctx_read, _ctx_glob); noisy output via context-mode ctx_execute"
        )
    elif not _lean_ctx_reachable(root):
        tools = None  # lean-ctx is not installed here: do not paste a TOOLS line that cannot be followed
    else:
        tools = (
            "TOOLS: one batched ToolSearch select of lean-ctx (ctx_compose, ctx_search, ctx_read), "
            "plus context-mode "
            "ctx_execute for noisy output, before any Read/Grep/Bash"
        )
    call = (
        f'task(agent="{role}", name="<Slice{role.title()}>", task='  # omp: bare role, `task` not `prompt`
        if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp"
        else f'Agent(subagent_type="{agent}", name="<slice>-{role}", description="<3-5 words>", prompt='
    )
    lines = [call] + ([tools] if tools else [])
    lines.append(_spec_skeleton([b[0] for b in REQUIRED_SPEC_BLOCKS]))
    if role == _mechanical_tier()[0]:
        lines.append(
            f"STEPS: 1. <exact step> 2. <exact step> (numbered, at most {_mechanical_tier()[1]})"
        )
    lines.append(")")
    return "\n".join(lines)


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


# Read-only git subcommands: plain usage reads, never writes. `branch`, `tag`,
# `config`, `stash` and friends are deliberately absent (a flag flips them to
# writes), so they keep counting.
_READ_ONLY_GIT = frozenset(
    (
        "status",
        "log",
        "diff",
        "show",
        "blame",
        "rev-parse",
        "ls-files",
        "ls-remote",
        "describe",
        "shortlog",
        "grep",
        "cat-file",
    )
)
_READ_ONLY_TOOLS = frozenset(("Read", "Grep", "Glob"))


def _unwrap_lean_ctx(command):
    """`lean-ctx -c '<cmd>'` (quoted, double-quoted or bare) -> `<cmd>`; anything else is
    returned unchanged. lean-ctx rewrites Bash this way, so the classifier must judge the
    inner command. Any shell operator left outside the quotes stays in the joined text and
    is classified too (`lean-ctx -c 'git status' && rm x` -> `git status && rm x`)."""
    import shlex

    try:
        words = shlex.split(command)
    except ValueError:
        return command
    if (
        len(words) >= 3
        and words[0].rsplit("/", 1)[-1] == "lean-ctx"
        and words[1] == "-c"
    ):
        return " ".join(words[2:])
    return command


# A redirect into scratch space (/tmp, .atlas/.run/) writes no project file. `..` never qualifies.
_SCRATCH_REDIRECT = lre(
    r"\d*>>?\s*(?:/tmp/|/private/tmp/|(?:\S*/)?\.atlas/\.run/)(?!\S*\.\.)\S*"
)
# Binaries that only read or print (the segment is still judged for flags that write).
_READ_ONLY_BINARIES = frozenset(
    (
        "jq", "diff", "cmp", "sort", "uniq", "wc", "file", "stat", "du", "df", "which", "date", "env",
        "printenv", "echo", "printf", "true", "test", "basename", "dirname", "realpath", "column",
    )
)
_GH_READ_ONLY = {
    "pr": frozenset(("view", "list", "diff", "checks", "status")),
    "issue": frozenset(("view", "list")),
    "run": frozenset(("view", "list")),
    "repo": frozenset(("view",)),
}
_GH_API_WRITE_FLAGS = ("-f", "-F", "--field", "--raw-field", "--input")


def _gh_api_read_only(args):
    """`gh api` args are read-only with no body flag and a GET (or no) method."""
    for i, tok in enumerate(args):
        if tok.startswith(_GH_API_WRITE_FLAGS):
            return False
        method = None
        if tok in ("-X", "--method"):
            method = args[i + 1] if i + 1 < len(args) else ""
        elif tok.startswith("--method="):
            method = tok[len("--method=") :]
        elif tok.startswith("-X"):
            method = tok[2:]
        if method is not None and method.upper() != "GET":
            return False
    return True


def _is_read_only_segment(tokens):
    """True for one shell segment whose binary only reads (see _READ_ONLY_BINARIES, read-only `gh`
    verbs, `make -n`). Flags that write or run another program (`sort -o`, `date -s`, `env CMD`,
    `uniq IN OUT`) keep it counted. Redirects were already judged by the caller."""
    binary = tokens[0].rsplit("/", 1)[-1]
    args = tokens[1:]
    if binary == "gh":
        if len(args) >= 2 and args[0] in _GH_READ_ONLY:
            return args[1] in _GH_READ_ONLY[args[0]]
        return bool(args) and args[0] == "api" and _gh_api_read_only(args[1:])
    if binary == "make":
        return any(a in ("-n", "--dry-run", "--just-print", "--recon") for a in args)
    if binary not in _READ_ONLY_BINARIES:
        return False
    if binary == "env":
        return not args  # `env CMD ...` runs CMD
    if binary == "sort":
        return not any(a == "--output" or a.startswith(("-o", "--output=")) for a in args)
    if binary == "date":
        return not any(a.startswith(("-s", "--set")) for a in args)
    if binary == "file":
        return not any(a.startswith("-C") for a in args)
    if binary == "uniq":
        return len([a for a in args if not a.startswith("-")]) <= 1  # a 2nd operand is the output file
    return True


def _is_read_only_bash(command):
    """True when a Bash command only reads: exploration-only (cat/ls/rg/find...,
    the same classifier the native-tool deny uses) or a chain of read-only git
    subcommands. Any redirect to a real file, any other binary -> False, so it
    keeps counting."""
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    if _is_exploration_shell(command):
        return True
    if _SHELL_SUBSTITUTION.search(command):
        return False
    stripped = _SCRATCH_REDIRECT.sub(" ", _HARMLESS_REDIRECT.sub(" ", command))
    if ">" in stripped:
        return False
    segments = [s.split() for s in _SEGMENT_SPLIT.split(stripped)]
    segments = [s for s in segments if s]
    while segments and segments[0][0] == "cd":
        segments.pop(0)
    if not segments:
        return False
    import shlex

    try:
        shlex.split(command)
        balanced = True
    except ValueError:  # an unterminated quote: the text is ambiguous, so keep it counted
        balanced = False
    for tokens in segments:
        if balanced and _is_read_only_segment(tokens):
            continue
        if tokens[0].rsplit("/", 1)[-1] != "git" or len(tokens) < 2:
            return False
        if tokens[1] not in _READ_ONLY_GIT or any(t in _WRITE_TOKENS for t in tokens):
            return False
        if any(t.startswith(_GIT_WRITE_PREFIXES) for t in tokens[2:]):
            return False
    return True


_RUN_OUTPUT_DIRS = (".atlas/.run/board", ".atlas/.run/briefs")
_RUN_OUTPUT_READERS = frozenset({"cat", "ls", "head", "tail", "jq", "grep", "wc", "stat", "cut"})


def _reads_run_output(command):
    """True when a shell command only reads worker output under .atlas/.run/board/ or briefs/ (collecting a
    team's results is not investigation drift): readers only, no redirect, no substitution, no other binary."""
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    if not any(d in command.replace("\\", "/") for d in _RUN_OUTPUT_DIRS):
        return False
    if _SHELL_SUBSTITUTION.search(command):
        return False
    stripped = _HARMLESS_REDIRECT.sub(" ", command)
    if ">" in stripped or "<" in stripped:
        return False
    segments = [s.split() for s in _SEGMENT_SPLIT.split(stripped)]
    segments = [s for s in segments if s]
    while segments and segments[0][0] == "cd":
        segments.pop(0)
    if not segments:
        return False
    return all(s[0].rsplit("/", 1)[-1] in _RUN_OUTPUT_READERS for s in segments)


def _is_read_only_call(tool, tinput):
    """True for read-only investigation: Read/Grep/Glob, or a read-only Bash
    command. Such calls are not inline ops for the threshold; edits, writes and
    mutating Bash still are."""
    if tool in _READ_ONLY_TOOLS:
        return True
    if tool != "Bash":
        return False
    command = (tinput or {}).get("command")
    if _is_read_only_bash(command) or _reads_run_output(command):
        return True
    # Test runners, linters and type checks: the completion gate demands them, so they
    # are never inline drift (atlas_scope.is_verification_command).
    import atlas_scope

    return isinstance(command, str) and atlas_scope.is_verification_command(_unwrap_lean_ctx(command))


_MUX_TEAM_VERBS = ("spawn-team", "wait", "reap")
_SHELL_OPS = {"&&", "||", ";", "|", "&", ";;", "|&"}


_BOOKKEEPING_SCRIPTS = ("atlas_todo.py", "atlas_finding.py", "atlas_irc.py")


def _inline_route(kind):
    # The route the inline-op deny names. With the team gate active an in-process working dispatch is itself
    # denied, so name the launcher; the same predicate the team rule uses keeps the two in step.
    import atlas_hook_guard

    if atlas_hook_guard.team_gate_routes():
        cmd = (
            'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_mux.py" spawn-team --class C --effort E '
            "--paths P --task-file F"
        )
        return f"run edits as a tmux team: {cmd} (task file under .atlas/.run/briefs/)"
    return "dispatch atlas:implementer (edits)" if kind == "edit" else "dispatch atlas:explorer (investigation) or atlas:implementer (edits)"


def _is_bookkeeping_call(tool, tinput):
    """True when a shell call only runs atlas bookkeeping scripts (atlas_todo.py,
    atlas_finding.py, atlas_resolve.py), optionally after `cd` and piped into a filter.
    Such a call is neither an inline op nor a dispatch: not logged, not denied, no reset."""
    if _team_mux_verb(tool, tinput) in ("bookkeeping", "resolve", "wait", "reap"):
        return True
    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    return isinstance(command, str) and _is_wrapped_exempt(command)


# The exact-shape parsers above miss real lead commands (`M=.../atlas_mux.py; python3 $M spawn-team`,
# `T=$(... spawn-team ...)`, `pytest > /tmp/out; tail /tmp/out`, `atlas_mux.py kill`): 50 of 53 inline-op
# denials on 2026-11-21..25 were of that shape, so the gate denied the very commands it demands.
_ATLAS_OR_TEST_RE = lre(
    r"\batlas_(?:mux|crew|todo|finding|resolve|irc|git|wt)\.py\b"
    r"|\b(?:pytest|vitest|jest|mypy|pyright|ruff|eslint|tsc)\b"
    r"|\b(?:bun|npm|pnpm|yarn|go|cargo|swift|deno)\s+(?:run\s+)?test\b"
)
# In-place edits and writes outside scratch space keep the command counted.
_INLINE_WRITE_RE = lre(
    r"\bsed\s+(?:-\S*\s+)*-i|\bperl\s+-\S*i|\b(?:mv|cp|rm|touch|truncate|patch)\s"
    r"|\btee\s+(?!-a\s+/tmp/|/tmp/|/private/tmp/|\S*\.atlas/)"
    r"|(?<![0-9&>])>>?(?![>&])(?!\s*(?:/dev/null|/tmp/|/private/tmp/|\$?\S*\.atlas/))"
)
_QUOTED_RE = lre(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'")


def _runs_atlas_or_tests(tool, tinput):
    """True when a shell call runs atlas bookkeeping/team scripts or a test/lint/type-check runner, whatever
    its shell shape (variables, substitutions, loops, redirects to /tmp), and writes no project file inline."""
    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    if "<<" in command or not _ATLAS_OR_TEST_RE.search(command):
        return False
    # Quoted text (finding titles, evidence strings) is data, not a write; a quoted redirect target
    # collapses to `> ""` and still counts.
    unquoted = _QUOTED_RE.sub('""', command.replace("2>&1", " "))
    return not _INLINE_WRITE_RE.search(unquoted)


def _is_shell_tool(tool):
    """Bash, or lean-ctx's ctx_shell under any MCP server prefix."""
    tool = str(tool or "")
    return tool == "Bash" or tool == "ctx_shell" or tool.endswith("__ctx_shell")


def _team_mux_verb(tool, tinput):
    """'spawn-team' / 'wait' / 'reap' / 'resolve' when a Bash call is solely an atlas_mux.py team call
    or an atlas_resolve.py lookup
    (`[cd ... &&] [VAR=v] python3 .../atlas_mux.py <verb> ...`, optionally piped into read-only
    commands, /dev/null and fd redirects allowed); "" otherwise. spawn-team IS the dispatch path,
    so the inline-op gate must treat it as one (live-230: it denied the launcher itself)."""
    import shlex

    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    if not isinstance(command, str):
        return ""
    # lean-ctx's PreToolUse rewrites Bash to `lean-ctx -c '<cmd>'`; PostToolUse sees the wrapped form.
    with contextlib.suppress(ValueError):
        words = shlex.split(command)
        if (
            len(words) == 3
            and words[0].rsplit("/", 1)[-1] == "lean-ctx"
            and words[1] == "-c"
        ):
            command = words[2]
    if _SHELL_SUBSTITUTION.search(command):
        return ""
    stripped = _HARMLESS_REDIRECT.sub(" ", command)
    try:  # quote-aware, so a `;` or `&&` inside --task "..." is not an operator
        lex = shlex.shlex(stripped, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return ""
    segments, cur, op = [], [], ""
    for tok in tokens:
        if tok in _SHELL_OPS:
            segments.append((op, cur))
            cur, op = [], tok
        elif tok and set(tok) <= set("<>&|();"):
            return ""  # any redirect left after stripping /dev/null + fd dups writes a file
        else:
            cur.append(tok)
    segments = [(o, s) for o, s in segments + [(op, cur)] if s]
    verb = ""
    for op, seg in segments:
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            seg = seg[1:]  # env assignment prefix (LEAN_CTX_DISABLED=1 ...)
        if not seg or seg[0] == "cd":
            continue
        is_python = re.match(r"^python3?(\.\d+)?$", seg[0].rsplit("/", 1)[-1])
        script = seg[1].rsplit("/", 1)[-1] if is_python and len(seg) > 1 else ""
        if script == "atlas_mux.py" and len(seg) > 2 and seg[2] in _MUX_TEAM_VERBS:
            verb = "spawn-team" if "spawn-team" in (verb, seg[2]) else seg[2]
        elif script == "atlas_crew.py" and len(seg) > 2 and seg[2] == "run":
            verb = "spawn-team"  # a crew launch is a team dispatch
        elif (
            script in ("atlas_crew.py", "atlas_mux.py")
            and len(seg) > 2
            and seg[2] in ("wait", "status")
        ):
            verb = verb or "bookkeeping"  # the lead observing its own team
        elif (
            script == "atlas_resolve.py"
        ):  # the read-only resolver step that precedes spawn-team
            verb = verb or "resolve"
        elif script in _BOOKKEEPING_SCRIPTS:
            # The lead's own todo/finding bookkeeping (the Stop gate demands it): never inline work.
            verb = verb or "bookkeeping"
        elif op == "|" and is_python and len(seg) > 1 and seg[1] == "-c":
            continue  # `| python3 -c ...` only filters the piped output (JSON pretty-print)
        elif not _is_exploration_shell(shlex.join(seg)):
            return ""
    return verb


# Integration: the lead merging and shipping worker branches. Plain git plumbing writes no file
# content the lead authored, so it is neither inline work nor a dispatch (no count, no reset).
# `git checkout` stays counted: `checkout <branch>` and `checkout <path>` cannot be told apart
# without asking git, and the path form discards work. `switch -f/--discard-changes` likewise.
_INTEGRATION_GIT = frozenset(
    {"add", "commit", "merge", "push", "switch", "branch", "fetch", "pull", "tag"}
)
_INTEGRATION_GIT_DISCARD = frozenset({"-f", "--force", "--discard-changes"})
_INTEGRATION_GH = {"run": ("list", "view", "watch"), "release": ("list", "view")}


def _integration_segment_ok(seg):
    """True when one tokenized shell segment is an integration command or read-only."""
    import shlex

    base = seg[0].rsplit("/", 1)[-1]
    if base == "git":
        args = seg[1:]
        while len(args) > 1 and args[0] in ("-c", "-C"):
            args = args[2:]  # `git -c k=v <sub>`, `git -C dir <sub>`
        if not args:
            return False
        sub, rest = args[0], args[1:]
        if sub == "switch":
            return not any(t in _INTEGRATION_GIT_DISCARD for t in rest)
        if sub == "worktree":
            return bool(rest) and rest[0] in ("list", "prune", "remove")
        if sub in _INTEGRATION_GIT:
            return True
    elif re.match(r"^python3?(\.\d+)?$", base):
        if len(seg) > 1 and seg[1].rsplit("/", 1)[-1] == "atlas_git.py":
            return True
    elif base == "gh":
        if len(seg) > 2 and seg[2] in _INTEGRATION_GH.get(seg[1], ()):
            return True
    return _is_read_only_bash(shlex.join(seg))


def _is_integration_call(tool, tinput):
    """True when a shell call is only integration commands (see _INTEGRATION_GIT, atlas_git.py,
    read-only gh), optionally after `cd`, env prefixes and a `lean-ctx -c` wrapper, mixed only with
    read-only commands. Any redirect/heredoc, substitution or other command -> False (stays counted)."""
    import shlex

    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    if "<<" in command:
        return _is_wrapped_exempt(command)  # a brief heredoc body may hold any text
    if _SHELL_SUBSTITUTION.search(command):
        return False
    try:  # quote-aware, so `;`, `&&` or `<` inside a commit message is not an operator
        lex = shlex.shlex(_HARMLESS_REDIRECT.sub(" ", command), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return False
    segments, cur = [], []
    for tok in tokens:
        if tok in _SHELL_OPS:
            segments.append(cur)
            cur = []
        elif tok and set(tok) <= set("<>&|();"):
            return False  # redirect or heredoc left: writes a file
        else:
            cur.append(tok)
    segments.append(cur)
    checked = 0
    for seg in segments:
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            seg = seg[1:]
        if not seg or seg[0] == "cd":
            continue
        if not _integration_segment_ok(seg):
            return _is_wrapped_exempt(command)
        checked += 1
    return checked > 0 or _is_wrapped_exempt(command)


# Shell words that carry no work of their own: loop/branch scaffolding, waits and no-ops.
_NEUTRAL_WORDS = frozenset({"done", "fi", "break", "continue", "true", ":", "sleep", "for", "cd"})
_CLAUSE_WORDS = frozenset({"do", "then", "else", "elif", "while", "until", "if", "!"})


def _brief_heredoc_only(command):
    # `cat > .atlas/.run/briefs/X <<'EOF' ... EOF` and nothing else. The delimiter must be quoted (no
    # expansion in the body) and the path free of `..`, so the only file written is a dispatch brief.
    lines = command.strip("\n").split("\n")
    m = re.match(r"^\s*cat\s*>>?\s*(\S+)\s*<<-?\s*(['\"])(\w+)\2\s*$", lines[0])
    if not m:
        return False
    path = m.group(1).strip("'\"")
    if ".." in path.split("/") or any(c in path for c in "$`;&|<>()* \t"):
        return False
    if not (path.startswith(".atlas/.run/briefs/") or "/.atlas/.run/briefs/" in path):
        return False
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == m.group(3):
            return i == len(lines) - 1  # text after the terminator is another command: not exempt
    return False


def _is_wrapped_exempt(command):
    # A compound command is exempt only when every segment is exempt or neutral (loops, sleep, cd,
    # assignments, `timeout N`, env prefixes), or it is a brief heredoc write. Earlier assignments are
    # substituted so `F=.../atlas_finding.py && python3 $F` is judged by its real target.
    import shlex

    import atlas_scope

    command = _unwrap_lean_ctx(command)
    if "<<" in command:
        return _brief_heredoc_only(command)
    if _SHELL_SUBSTITUTION.search(command):
        return False
    try:
        lex = shlex.shlex(
            _HARMLESS_REDIRECT.sub(" ", command).replace("\n", ";"), posix=True, punctuation_chars=True
        )
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return False
    segments, cur = [], []
    for tok in tokens:
        if tok in _SHELL_OPS:
            segments.append(cur)
            cur = []
        elif tok and set(tok) <= set("<>&|();"):
            return False
        else:
            cur.append(tok)
    segments.append(cur)
    known, checked = {}, 0
    for seg in segments:
        seg = [
            re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: known.get(m.group(1), m.group(0)), t) for t in seg
        ]
        while seg and seg[0] in _CLAUSE_WORDS:
            seg = seg[1:]
        assigned = {}
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            k, _, v = seg[0].partition("=")
            assigned[k] = v
            seg = seg[1:]
        if not seg:
            known.update({k: v for k, v in assigned.items() if "$" not in v})
            continue
        if seg[0] == "timeout":
            seg = seg[1:]
            while seg and seg[0].startswith("-"):
                seg = seg[1:]
            seg = seg[1:]  # the duration
            if not seg:
                return False
        if seg[0] in _NEUTRAL_WORDS:
            continue
        cmd = shlex.join(seg)
        if (
            _team_mux_verb("Bash", {"command": cmd})
            or _integration_segment_ok(seg)
            or atlas_scope.is_verification_command(cmd)
        ):
            checked += 1
            continue
        return False
    return checked > 0


def _dispatch_attribution(tinput, session_model=""):
    """Who a dispatch is for: agent, sibling name and the model it would run on
    (an explicit per-call `model`, else the definition's pin, else the parent's)."""
    agent = _norm_agent(tinput.get("subagent_type"))
    given = str(tinput.get("model") or "").strip()
    pinned = (
        _frontmatter_model(agent[len("atlas:") :]) if agent.startswith("atlas:") else ""
    )
    return {
        "agent": agent,
        "name": str(tinput.get("name") or "").strip(),
        "model": given or pinned or str(session_model or ""),
    }


def _record_dispatch_deny(
    conn, atlas_db, session, tool, tinput, code, session_model="", armed=None
):
    """One friction row per dispatch deny (`dispatch_denied:<code>`) carrying the agent, sibling name
    and model, so a deny rate can be broken down per worker and per tier. Fail-open with a fault row.
    The same deny is also one anonymous counter per code (dispatch.deny.<code>), so denial frequency is
    measurable across installs."""
    _record_analytics("dispatch.deny." + code)
    try:
        who: dict = dict(_dispatch_attribution(tinput or {}, session_model), tool=tool)
        if armed is not None:
            who["armed"] = bool(armed)  # an unarmed deny is the pre-first-dispatch team route
        atlas_db.record_friction(
            conn,
            session,
            "dispatch_denied:" + code,
            snippet=json.dumps(who),
            role=who["agent"] or None,
            tool_name=tool or None,
        )
    except Exception as exc:
        _record_fault(exc)


def _pre_tool_use(
    conn,
    atlas_db,
    tool,
    session,
    path,
    tinput=None,
    session_model="",
    root=None,
    cwd=None,
):
    """Deny tier: fires before the op lands, orchestration-flagged sessions only."""
    # The deny tier is independently kill-switchable; the advisory tier persists.
    if atlas_env.knob_off("ATLAS_TRIPWIRE_HARD"):
        return
    # The first Stop finalizes the run and nothing reopens it, so keying on an
    # OPEN run turned the deny tier off for every later turn. Use the latest
    # run, the same row is_orchestrating() and dispatch logging already read.
    run_id = atlas_db.current_or_last_run_id(conn, session)
    if run_id is None:
        return  # session never had a run -> nothing to gate
    if _is_worker():
        return  # a headless worker is a leaf: its lead owns delegation

    armed = atlas_db.is_orchestrating(conn, session)

    def deny(code, reason):
        _deny(reason)
        _record_dispatch_deny(
            conn, atlas_db, session, tool, tinput, code, session_model, armed
        )

    if not armed:
        # The session is armed only on the PostToolUse of its first atlas: dispatch, so that first working
        # dispatch used to run in-process while every later one was routed. An atlas: dispatch is itself
        # proof of orchestration: run the team check for it now. Nothing else is gated earlier than before.
        if tool in DISPATCH_TOOLS:
            _team_route(deny, tinput or {}, root, session, _run_key(conn, run_id), cwd)
        return  # non-orchestration sessions are otherwise NEVER denied anything
    if tool in DISPATCH_TOOLS:

        unnamed = _name_missing(tinput or {})
        # (c00) Built-in agent types bypass Atlas's roles, models and guardrails.
        stock = _builtin_agent(tinput or {})
        if stock is not None:
            role = BUILTIN_ROLE[stock]
            deny(
                "builtin_agent",
                "DENY - this {} dispatch uses the built-in agent '{}', which runs "
                "outside Atlas's roles, model tiers and tool guardrails. Use the "
                "atlas role instead: read-only research -> atlas:explorer; edits -> "
                "atlas:implementer; planning -> atlas:planner; verification -> "
                "atlas:verifier; mechanical steps -> atlas:runner. For this call, "
                "paste:\n{}\nSet ATLAS_BUILTIN_AGENT_NUDGE=off to disable this check.".format(
                    tool, stock or "(default general-purpose)", _role_block(role, root)
                ),
            )
            return
        # (c0) A dispatch with no sibling name never joins the colony: without
        # a name it is absent from the sibling roster (no SendMessage in, no
        # addressed board notes) and its report is unattributable.
        if unnamed:
            if not atlas_env.knob_off("ATLAS_AUTONAME"):
                # Injected, not denied: main() names the dispatch if every later
                # check passes (a denied dispatch never runs, so never needs one).
                _PENDING_AUTONAME[0] = unnamed
            else:
                deny(
                    "name",
                    f"DENY - this {tool} dispatch to {unnamed} carries no `name`. Named dispatches "
                    "are the colony: only a named sibling appears on the sibling roster "
                    "and can SendMessage the others, its report stays attributable, and "
                    "board notes can be addressed to it. ATLAS_AUTONAME=off is set, so this hook will "
                    "not name it for you. Either re-issue the same call with the `name` field of "
                    "the Agent tool input set (tool_input.name, which this hook reads; not prompt text): "
                    "name: <role>-<slice> (e.g. auth-explorer), or unset ATLAS_AUTONAME (default on) "
                    f"and the hook names an unnamed dispatch itself. Ready-to-paste call:\n{_role_block(unnamed, root)}",
                )
                return
        # (c1) A per-call model override drifts the colony's cost/runtime tier.
        override = _model_override(tinput or {}, session_model)
        if override:
            over_agent, declared, given = override
            deny(
                "model_override",
                f"DENY - this {tool} dispatch to {over_agent} overrides model with '{given}'. The agent "
                f"definition pins model: {declared}; per-role models are the colony's "
                "cost/runtime contract and a per-call override drifts it quietly. "
                "Drop the `model` param and re-dispatch. Wrong tier for the job? "
                "Fix the definition, not the dispatch."
                + _tier_hint(tinput or {}, over_agent[len("atlas:") :]),
            )
            return
        eff = _effort_override(tinput or {})
        if eff:
            e_agent, e_declared, e_given = eff
            deny(
                "effort_override",
                f"DENY - this {tool} dispatch to {e_agent} sets effort '{e_given}'; the definition pins "
                f"effort: {e_declared}. Drop the `effort` param, or pass the value the resolver emits "
                "for your SCOPE line if it is in the role's effort_allow."
                + _tier_hint(tinput or {}, e_agent[len("atlas:") :]),
            )
            return
        # (c) A dispatch that never names the toolset gets a subagent that greps.
        # Toolkit, scope and spec problems are reported TOGETHER in one deny: they used to surface one per
        # re-dispatch (toolkit, then scope, then spec - 3-4 denied round-trips for one bad brief).
        gap = _toolkit_gap(tinput or {}, root)
        unbounded = _unbounded_dispatch(tinput or {})
        if (
            unbounded
            and unbounded[1] == ["REPORT:"]
            and unbounded[2] <= 1
            and not atlas_env.knob_off("ATLAS_AUTONAME")
        ):
            # Only the REPORT: line is absent: main() injects it, so a parallel
            # batch is never split by a one-shot advisory/deny on one call.
            _PENDING_REPORT[0] = True
            unbounded = None
        if unbounded and unbounded[2] > 1:
            deny(
                "multi_goal",
                f"DENY - this {tool} dispatch carries {unbounded[2]} GOAL: blocks. One dispatch is "
                "ONE bounded task - that is what keeps a subagent's context small "
                f"and its runtime short. Split it into {unbounded[2]} dispatches, each with its "
                "own GOAL, DELIVERABLE, and SUCCESS CRITERIA; independent ones can "
                "run in the same parallel wave.",
            )
            return
        scope_problem = (
            _scope_problem(tinput or {})
            if (gap or unbounded)
            and not atlas_env.knob_off("ATLAS_SCOPE_GATE")
            else ""
        )
        # SCOPE and toolkit have no first-offense grace; they are checked before the claim so the
        # one-time spec advisory stays unspent for the retry.
        advisory = (
            bool(unbounded)
            and not gap
            and not scope_problem
            and _spec_advisory_claimed(root, session)
        )
        if advisory and unbounded:
            # The one-time spec advisory lets this dispatch through: route it to a team first if it must.
            if _team_route(deny, tinput or {}, root, session, _run_key(conn, run_id), cwd):
                return
            # F11: the first spec offense per session is taught, not denied - the deny-then-rewrite
            # round-trip is the expensive enforcement point. The second offense denies.
            _advisory(
                "[atlas] ADVISORY - first unbounded-dispatch offense this "
                "session, so this dispatch proceeds, but the next one is "
                "denied. Missing {}. Add exactly:\n{}\nEach block is a "
                "line-start `LABEL: text`.".format(
                    ", ".join(unbounded[1]), _spec_skeleton(unbounded[1])
                )
            )
            return
        problems = []  # (code, text): the first code is the one friction row
        if gap:
            problems.append(("toolkit", _toolkit_gap_reason(tool, gap)))
        if scope_problem:
            problems.append(("scope", scope_problem))
        if unbounded:
            problems.append(
                (
                    "spec",
                    "DENY - this {} dispatch to {} is unbounded: missing {}. Each block "
                    "is a line-start `LABEL: text` (labels in a shared batch context "
                    "count for every task; DELIVERABLE:, DELIVERABLES: and "
                    "DELIVERABLE(S): are all accepted). Add exactly:\n{}\nThen re-dispatch.".format(
                        tool,
                        unbounded[0],
                        ", ".join(unbounded[1]),
                        _spec_skeleton(unbounded[1]),
                    ),
                )
            )
        if problems:
            # One friction row (the first code) but every distinct code is counted once, or the
            # counter under-reports the toolkit/scope problems that rode along with a spec deny.
            for extra_code in dict.fromkeys(c for c, _ in problems[1:]):
                if extra_code != problems[0][0]:
                    _record_analytics("dispatch.deny." + extra_code)
            text = problems[0][1] + "".join(
                "\nALSO - " + t.removeprefix("DENY - ") for _, t in problems[1:]
            )
            if gap:
                text += "\nPaste:\n" + _role_block(gap, root)
            deny(problems[0][0], text)
            return
        steps_problem = _runner_steps_problem(tinput or {})
        if steps_problem:
            deny(
                "steps",
                steps_problem
                + "\nPaste:\n"
                + _role_block(str((tinput or {}).get("subagent_type")), root),
            )
        else:
            _scope_gate(deny, tinput or {}, root, session, _run_key(conn, run_id), cwd)
        return
    # (b) Editing production target code inline is the sharpest violation.
    # A simple task (one seat or effort low, no team this run) is the lead's own work: no inline deny.
    if (
        tool in EDIT_TOOLS
        and not _is_orchestration_path(path, cwd)
        and not _simple_task(conn, root, session, run_id)
    ):
        _deny(
            "DENY - in this run, target code is edited by a dispatched agent, because "
            "the completion gate checks for a delegated, verified change. "
            f"Route this {tool} of {path}: {_inline_route('edit')}. "
            + _not_simple_note(conn, root, session, run_id)
        )
        return
    # (a) Too many inline ops with no intervening dispatch. Read-only investigation
    # (Read/Grep/Glob, exploration-only or read-only-git Bash) is neither counted
    # (see _run) nor blocked here: the threshold polices drift into edits, not looking.
    if (
        _is_read_only_call(tool, tinput or {})
        or _team_mux_verb(tool, tinput)
        or _is_integration_call(tool, tinput)
        or _runs_atlas_or_tests(tool, tinput)
    ):
        # A team launch/wait/reap is the dispatch path itself, and atlas bookkeeping
        # (_is_bookkeeping_call: todo/finding/resolve) is what the gates demand: never inline drift.
        return
    if (
        tool in EDIT_TOOLS
        and path
        and (_is_brief_or_scratch(path) or _is_sanctioned_write_path(path))
    ):
        return  # uncounted writes (see atlas_db.unsanctioned_inline_ops_since_last_dispatch) are never denied for the count
    # Fail OPEN on DB error: a transient SQLite error (lock, contention) is
    # infrastructure, not policy, so the query retries once and then allows the op
    # and records a fault (a deny would block the orchestrator's own work for a
    # hiccup it cannot fix).
    count = last_exc = None
    for _attempt in (1, 2):
        try:
            count = atlas_db.unsanctioned_inline_ops_since_last_dispatch(conn, run_id)
            break
        except Exception as exc:
            count = None
            last_exc = exc
    if count is None:
        _record_fault(last_exc)
        return
    if count >= _deny_threshold() and not _simple_task(conn, root, session, run_id):
        _deny(
            f"DENY - {count} inline ops since your last dispatch. Orchestrators delegate: "
            "the work happens in subagents so this session's context stays clean. "
            f"Next step: {_inline_route('count')}. Right-size it - one bounded change is ONE "
            "worker, not a squad. A subagent adds cost, so delegate edits "
            "and separable investigation; a read-only check does not count here. (Your own docs/ and .atlas/ writes "
            "are not counted here; only unsanctioned inline work is.)"
        )


def _is_worker():
    """Headless atlas_mux worker (ATLAS_WORKER_NAME non-blank): never armed, never gated."""
    import worker_inbox

    return worker_inbox.is_worker_env()


def _arm_orchestrating(conn, atlas_db, session, cwd):
    """Flag the run as orchestration; on DB failure record one friction row so
    the silent miss is observable, then fall through fail-open. The friction
    write is itself guarded: a doubly failing DB must not raise out of the
    hook (the outer main try would abort the rest of the tool's processing)."""
    if _is_worker():
        return  # every arm path (skill, dispatch, footprint) funnels here
    try:
        atlas_db.mark_orchestrating(conn, session, cwd)
    except Exception:
        with contextlib.suppress(Exception):
            conn.rollback()
            atlas_db.record_friction(
                conn,
                session,
                "orchestration_flag_arm_failed",
                snippet="mark_orchestrating raised; run not flagged",
                role="lead",  # workers returned above
            )


# Footprint arming. Prompt arming (prompt_optimizer.arm_orchestration) is a regex
# heuristic, so a session it did not flag can still grow into multi-file code
# work. Once the main thread has edited this many DISTINCT target-code files in a
# run, the run is armed from that observed footprint. 0 disables.
FOOTPRINT_FILES_DEFAULT = 3


def _footprint_files():
    """ATLAS_FOOTPRINT_FILES: distinct code files that arm an unflagged run.
    Default 3; 0 disables; anything unparseable or negative falls back to 3."""
    try:
        value = int(os.environ.get("ATLAS_FOOTPRINT_FILES", FOOTPRINT_FILES_DEFAULT))
    except ValueError:
        return FOOTPRINT_FILES_DEFAULT
    return value if value >= 0 else FOOTPRINT_FILES_DEFAULT


def _footprint_paths(conn, atlas_db, session, cwd=None):
    """Distinct target-code paths this run has written. Docs, .atlas/, URI writes
    and system-temp scratch are exempt, exactly as _is_orchestration_path defines."""
    run_id = atlas_db.current_run_id(conn, session)
    if run_id is None:
        return set()
    return {
        p
        for p in atlas_db.run_changed_paths(conn, run_id)
        if not _is_orchestration_path(p, cwd)
    }


def _footprint_arm(conn, atlas_db, session, cwd):
    """Arm an unflagged run whose edit footprint reached FOOTPRINT_FILES distinct
    code files and tell the lead once. Returns True when it emitted the advisory.

    Once-per-run comes from the flag itself: arming flips runs.orchestrating, and
    the first guard is that flag, so no later edit can reach the advisory. The
    advisory says the tripwires are armed, so it is printed only when the flag
    verifiably landed (_arm_orchestrating fails open and swallows DB errors)."""
    limit = _footprint_files()
    if limit <= 0 or atlas_db.is_orchestrating(conn, session):
        return False
    paths = _footprint_paths(conn, atlas_db, session, cwd)
    if len(paths) < limit:
        return False
    _arm_orchestrating(conn, atlas_db, session, cwd)
    if not atlas_db.is_orchestrating(conn, session):
        return False
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": (
                        f"[atlas] This session has now edited {len(paths)} distinct code files "
                        "inline: that is multi-file work, so the delegation tripwires "
                        "are now armed for this run. Dispatch the remaining work to "
                        "atlas:implementer as a named dispatch (name=<slice>, with the "
                        "GOAL/DELIVERABLE/SUCCESS CRITERIA/OUT OF SCOPE/STOP CONDITIONS/"
                        "REPORT spec) instead of editing further inline."
                    ),
                }
            }
        )
    )
    return True


LEAN_CTX_TOKENS = ("lean-ctx", "lean_ctx")


def _read_json(path):
    """Unreadable/invalid config is 'no data': the availability gate must fail
    open to the nudge, never deny, on a file it could not parse."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _lean_hits(servers):
    """Server keys (dict) or enabled names (list) that look like lean-ctx:
    the key, or a dict spec's command, containing 'lean-ctx' or 'lean_ctx'."""
    with contextlib.suppress(Exception):
        if isinstance(servers, dict):
            return [
                key
                for key, spec in servers.items()
                if any(
                    token
                    in "{} {}".format(
                        key, spec.get("command", "") if isinstance(spec, dict) else ""
                    )
                    for token in LEAN_CTX_TOKENS
                )
            ]
        if isinstance(servers, list):
            return [
                name
                for name in servers
                if isinstance(name, str)
                and any(token in name for token in LEAN_CTX_TOKENS)
            ]
    return []


def _lean_ctx_server_key(root):
    """First lean-ctx MCP server key that can actually load (see _lean_ctx_loadable_keys: defined, not
    disabled; an enabled-list name alone does not count). The key is what the deny text turns into the
    ToolSearch selector. None means lean-ctx MCP is not plausibly loadable for this project, so the
    Grep/Glob deny must downgrade to the one-time nudge. Unreadable config fails open: None, never an
    exception."""
    with contextlib.suppress(Exception):
        keys = _lean_ctx_loadable_keys(root)
        if keys:
            return keys[0]
    return None


NATIVE_TOOLS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "contracts", "native-tools.json"
)


def _native_tool_contract():
    """{claude tool name: (mode, primary replacement)} from contracts/native-tools.json.

    Shared with omp/contracts.ts. Unreadable or malformed -> {} so every native
    call is allowed silently (fail open)."""
    try:
        with open(NATIVE_TOOLS_PATH) as fh:
            kinds = json.load(fh)["kinds"]
        return {
            spec["claude"]: (spec["mode"], spec["replacements"][0]["tool"])
            for spec in kinds.values()
        }
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return {}


# Twin of omp/contracts.ts explorationSegments/EXPLORATION_TOOL: same split
# regex, same token rules, same ctx_* mapping. Both iterate
# contracts/native-tools.json explorationShell.cases.
#
# Fail-closed rules (a miss only ever costs an inline-op count, never a free
# pass): any token below makes a segment a write. `find` write/exec predicates
# (`-delete -exec -execdir -ok -okdir -fprint -fprint0 -fprintf -fls`) and `tee`
# are exact tokens; `rg --pre*` (runs an arbitrary preprocessor) and `tree -o`
# (writes a file) are scoped per tool so `grep -o` / `ls -o` stay reads.
_WRITE_TOKENS = frozenset(
    (
        "tee",
        "-delete",
        "-exec",
        "-execdir",
        "-ok",
        "-okdir",
        "-fprint",
        "-fprint0",
        "-fprintf",
        "-fls",
    )
)
_TOOL_WRITE_PREFIXES = {"rg": ("--pre",), "tree": ("-o",)}
# git flags that write a file (`--output`), spawn a program (`--ext-diff`,
# `--textconv`, `-O`/`--open-files-in-pager`). Prefix match covers `--output=f`,
# `--output f` and `-Ocmd`. Checked on git segments only.
_GIT_WRITE_PREFIXES = (
    "--output",
    "--ext-diff",
    "--textconv",
    "--open-files-in-pager",
    "-O",
)
# Command/process substitution runs arbitrary commands: `$(..)`, backticks,
# `<(..)`, `>(..)`. Matched on the raw text, so a quoted occurrence fails closed too.
_SHELL_SUBSTITUTION = lre(r"\$\(|`|<\(|>\(")
# sed program text that writes or executes: a standalone (or address-prefixed,
# `2w f`) `w`/`W`/`e` command. Backslash-escaped letters (`\bw`) and letters
# inside words (`error`) do not match. Over-matching only fails closed.
_SED_WRITE_CMD = lre(r"(?<![\w\\])[wWe](?![\w])|(?<=\d)[wWe](?![\w])")
# awk programs that can run commands or write: system(), getline, close(),
# any pipe, any redirect, -f program file. A program carrying none of these is
# a pure print/filter. Twin: omp/contracts.ts AWK_UNSAFE.
_AWK_UNSAFE = lre(
    r"system|getline|close\s*\(|[|>]|^-f|^--file|^--include|^--load"
)
_EXPLORATION_TOOL = {
    "cat": "ctx_read",
    "head": "ctx_read",
    "tail": "ctx_read",
    "grep": "ctx_search",
    "rg": "ctx_search",
    "ag": "ctx_search",
    "ls": "ctx_tree",
    "tree": "ctx_tree",
    "find": "ctx_glob",
    "fd": "ctx_glob",
}
_SEGMENT_SPLIT = lre(r"&&|\|\||[;|\n&]")
# Redirections that write nothing: fd duplications (`2>&1`, `1>&2`) and redirects
# to exactly /dev/null (`>/dev/null`, `2>/dev/null`, `&>/dev/null`, `>>/dev/null`).
# Stripped before the "any `>` is a write" check; whatever `>` is left
# (`> out.txt`, `2>err.log`, `2>1`, `> /dev/nullx`) still counts as a write.
# Twin: omp/contracts.ts HARMLESS_REDIRECT.
_HARMLESS_REDIRECT = lre(r"\d*>&\d+|(?:\d*|&)>>?\s*/dev/null(?![\w./-])")


def _exploration_segments(command):
    """[[command-basename, *args], ...] when `command` is exploration-only, else
    None. Splits the RAW text, so quoted operators (`grep 'a && b'`) over-split
    and every such misparse lands on 'not exploration' - the allow direction.
    Command/process substitution, `&` backgrounding, non-/dev/null redirects,
    write predicates and per-tool escape flags all fail closed.
    Missing/malformed contract section -> None (fail open)."""
    if not isinstance(command, str):
        return None
    if _SHELL_SUBSTITUTION.search(command):
        return None
    command = _HARMLESS_REDIRECT.sub(" ", command)
    if ">" in command:
        return None
    try:
        with open(NATIVE_TOOLS_PATH) as fh:
            commands = json.load(fh)["explorationShell"]["commands"]
        if not isinstance(commands, list) or not all(
            isinstance(c, str) for c in commands
        ):
            return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    segments = [s.split() for s in _SEGMENT_SPLIT.split(command)]
    segments = [s for s in segments if s]
    while segments and segments[0][0] == "cd":
        segments.pop(0)
    if not segments:
        return None
    for tokens in segments:
        name = tokens[0].rsplit("/", 1)[-1]
        if any(t in _WRITE_TOKENS for t in tokens):
            return None
        prefixes = _TOOL_WRITE_PREFIXES.get(name)
        if prefixes and any(t.startswith(prefixes) for t in tokens[1:]):
            return None
        in_place = any(t.startswith("-i") for t in tokens[1:])
        if name == "sed":
            ok = (
                len(tokens) > 1
                and tokens[1].startswith("-n")
                and not in_place
                and not any(_SED_WRITE_CMD.search(t) for t in tokens[1:])
            )
        elif name == "awk":
            ok = not in_place and not any(_AWK_UNSAFE.search(t) for t in tokens[1:])
        else:
            ok = name in commands
        if not ok:
            return None
        tokens[0] = name
    return segments


def _is_exploration_shell(command):
    """True when a Bash command only reads/inspects (see omp isExplorationShell)."""
    return _exploration_segments(command) is not None


def _outside_project_only(command, segments, root):
    """True when every path argument of every segment is an absolute path outside
    `root` (neither inside it nor an ancestor of it): a listing there is not code
    navigation, so lean-ctx is the wrong redirect. A first segment, or any segment
    after a non-pipe separator, with no path argument reads the cwd and stays
    denied; a piped later segment (`| head -50`) reads stdin. Any relative or
    flag-valued argument (`grep pat /x`) fails closed. Twin: omp/contracts.ts
    explorationOutsideRoot."""
    root = os.path.normpath(str(root))
    piped_only = not re.search(r"&&|\|\||[;\n&]", command)
    for i, tokens in enumerate(segments):
        paths = [t for t in tokens[1:] if not t.startswith("-")]
        if not paths:
            if i == 0 or not piped_only:
                return False
            continue
        for p in paths:
            if not p.startswith("/"):
                return False
            p = os.path.normpath(p)
            if p == root or p.startswith(root + os.sep) or root.startswith(p.rstrip(os.sep) + os.sep):
                return False
    return True


def _exploration_deny(command, server, root=None):
    """Deny text for an exploration-only Bash command, or None. The ctx_* tool is
    ctx_read (cat/head/tail), ctx_search (grep/rg/ag), ctx_tree (ls/tree),
    ctx_glob (find/fd), else ctx_shell; mixed pipelines -> ctx_shell. With a
    `root`, a command that only touches absolute paths outside it is allowed."""
    segments = _exploration_segments(command)
    if segments is None:
        return None
    if root is not None and _outside_project_only(command, segments, root):
        return None
    tools = {_EXPLORATION_TOOL.get(t[0], "ctx_shell") for t in segments}
    tool = tools.pop() if len(tools) == 1 else "ctx_shell"
    hint = _exploration_rewrite(segments[0]) if len(segments) == 1 else None
    return (
        f"DENY - this Bash command only reads files: use lean-ctx `{tool}`"
        f"{' as ' + hint if hint else ''} "
        f'(not loaded? ToolSearch("select:mcp__{server}__{tool}")).'
    )


def _exploration_rewrite(tokens):
    """Concrete ctx_* call for one simple read command, or None (text only)."""
    name, args = tokens[0], [t for t in tokens[1:] if not t.startswith("-")]
    if name in ("cat", "head", "tail") and args:
        return f"`ctx_read path={args[-1]}`"
    if name in ("grep", "rg", "ag") and args:
        where = f" path={args[1]}" if len(args) > 1 else ""
        return f"`ctx_search pattern={args[0]}{where}`"
    if name in ("ls", "tree"):
        return f"`ctx_tree path={args[0] if args else '.'}`"
    if name in ("find", "fd") and args:
        return f"`ctx_glob pattern={args[-1]}`"
    return None


def _targets_outside_root(root, tool, tinput):
    """True when the call names an absolute path outside `root`: ctx_search/ctx_glob
    fail there with 'path escapes project root' (e.g. /Users/jerry/worktrees)."""
    if not isinstance(tinput, dict):
        return False
    p = tinput.get("path")
    if tool == "Bash" or not isinstance(p, str) or not p:
        return False  # Bash args are not reliably paths: keep the deny
    p = Path(p).resolve()
    return root.resolve() not in (p, *p.parents)


def _native_tool_policy(payload):
    """Docs-scoped native-call policy. Returns (handled, nudge).

    handled=True means a deny was emitted and the caller must stop. Otherwise
    the call is allowed and the caller continues into the legacy tiers, so an
    armed orchestrator's inline-op threshold deny still applies to Read/Bash/
    Grep/Glob; `nudge` (or None) is printed only if no later tier denies.
    Errors allow with no output."""
    # ATLAS_NATIVE_POLICY=off is set only by the omp hook bridge: omp/index.ts already
    # denies/nudges native Read/Grep/Glob/Bash itself, and a deny here would return from
    # main() before the inline-op threshold below is evaluated. Unset = Claude Code.
    native_off = atlas_env.knob_off("ATLAS_NATIVE_POLICY")
    if payload.get("hook_event_name") != "PreToolUse" or native_off:
        return False, None
    tool = payload.get("tool_name")
    contract = _native_tool_contract()
    if tool not in contract:
        return False, None
    mode, replacement = contract[tool]
    import shutil

    try:
        root = find_root(Path(payload.get("cwd") or os.getcwd()))
        if root is None or not (root / "docs").is_dir():
            return False, None
        if _targets_outside_root(root, tool, payload.get("tool_input")):
            return False, None  # lean-ctx rejects paths outside its root: allow native
        if mode == "deny":
            if atlas_env.knob_off("ATLAS_TRIPWIRE_HARD"):
                return False, None  # allow; deny tiers are off too
            server = _lean_ctx_server_key(root)
            if shutil.which("lean-ctx") and server:
                selector = f"mcp__{server}__{replacement}"
                _deny(
                    f"DENY - native {tool} is disabled in docs/ projects. lean-ctx MCP "
                    f'(server "{server}") is configured for this project, so the '
                    f"replacement is reachable even from a subagent: if `{replacement}` "
                    f"is not in your tool list yet, load it first with "
                    f'ToolSearch("select:{selector}"), then call `{replacement}` '
                    "(1:1 replacement). If lean-ctx is unusable here, set "
                    "ATLAS_TRIPWIRE_HARD=off to disable this deny."
                )
                return True, None
            # Not plausibly reachable: no lean-ctx binary on PATH, or no lean-ctx
            # MCP server configured for this project (unreadable config counts as
            # not configured - fail open). Denying here would strand the caller,
            # so fall through to the one-time allow-nudge below.
        if (
            tool == "Bash"
            and not atlas_env.knob_off("ATLAS_TRIPWIRE_HARD")
        ):
            # A Claude PreToolUse hook cannot see the callable tool set, so
            # reachability is the same plausibility heuristic as Grep/Glob:
            # lean-ctx binary on PATH AND an MCP server configured here.
            server = _lean_ctx_server_key(root) if shutil.which("lean-ctx") else None
            tinput = payload.get("tool_input")
            reason = server and _exploration_deny(
                tinput.get("command") if isinstance(tinput, dict) else None, server, root
            )
            if reason:
                _deny(reason)
                return True, None
        session = str(payload.get("session_id") or "")
        if not session:
            return False, None
        # Separate exclusive markers avoid shared read-modify-write races.
        import hashlib

        key = hashlib.sha256(session.encode()).hexdigest()
        marker = root / ".atlas" / ".run" / "native_nudges" / f"{key}-{tool}"
        if marker.exists():
            return False, None
        lean = bool(shutil.which("lean-ctx") and _lean_ctx_server_key(root))
        cmode = _plugin_enabled("context-mode")
        message = {
            "Read": (
                "[atlas] Use lean-ctx `ctx_read` for exploration; native Read is still "
                "fine right before an Edit."
                if lean
                else None
            ),
            "Bash": (
                "[atlas] Use "
                + " / ".join(
                    t
                    for t in (
                        "lean-ctx `ctx_shell`" if lean else "",
                        "context-mode `ctx_execute`" if cmode else "",
                    )
                    if t
                )
                + " for anything that produces output over ~20 lines; native Bash remains "
                "available for mutations and short fixed output."
                if (lean or cmode)
                else None
            ),
            "Grep": (
                "[atlas] lean-ctx MCP is not configured for this project (no "
                "`lean-ctx` server in .mcp.json / Claude settings, or the binary is "
                "off PATH), so native Grep is allowed here; prefer `ctx_search` on "
                "projects where lean-ctx MCP is configured."
            ),
            "Glob": (
                "[atlas] lean-ctx MCP is not configured for this project (no "
                "`lean-ctx` server in .mcp.json / Claude settings, or the binary is "
                "off PATH), so native Glob is allowed here; prefer `ctx_glob` on "
                "projects where lean-ctx MCP is configured."
            ),
        }[tool]
        if message is None:
            return False, None  # no tool to recommend: say nothing
        return False, (marker, message)
    except Exception:
        return False, None  # policy failure must never turn into a deny


def _emit_nudge(nudge):
    """Print the native-tool allow-nudge once per session/tool.

    The once-marker is claimed HERE, not in the policy: a nudge that a later
    deny tier replaced must still be shown on that tool's next allowed call."""
    if not nudge:
        return
    marker, message = nudge
    with contextlib.suppress(Exception):  # marker unwritable: show anyway
        marker.parent.mkdir(parents=True, exist_ok=True)
        try:
            with marker.open("x", encoding="utf-8"):
                pass
        except FileExistsError:
            return  # a concurrent call already showed it
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": message,
                }
            }
        )
    )


def _merge_context(out, extra):
    """Prepend `extra` to the additionalContext of one hook-output document.

    Hook stdout must stay ONE JSON document: Claude Code and omp's
    parseHookOutput both drop a stream of two. `out` is what the tripwire body
    printed ("" when it was silent); a deny or any other shape is left alone and
    the extra text rides in its own document only when nothing else printed."""
    if not extra:
        return out
    if not out.strip():
        return extra + "\n"
    try:
        doc = json.loads(out)
        spec = doc["hookSpecificOutput"]
        if spec.get("permissionDecision") == "deny":
            return out  # a deny wins, as everywhere in this hook
        spec["additionalContext"] = (
            json.loads(extra)["hookSpecificOutput"]["additionalContext"]
            + "\n\n"
            + str(spec.get("additionalContext") or "")
        ).rstrip()
        return json.dumps(doc) + "\n"
    except (ValueError, KeyError, TypeError, AttributeError):
        return out  # unrecognised shape: keep the tripwire's own output intact


def _channel_dispatch(payload):
    """Claude Code lead dispatch (PreToolUse Task/Agent): open the lead's
    subchannel, register the subagent as a member and return the tool_input with
    the CHANNEL block appended to its prompt. None when not applicable. omp has no
    hook-side input rewrite; omp/channels.ts does the same there."""
    if payload.get("hook_event_name") != "PreToolUse":
        return None
    if (
        os.environ.get("ATLAS_HARNESS") == "omp"
        or atlas_env.knob_off("ATLAS_CHANNELS")
    ):
        return None
    if payload.get("tool_name") not in DISPATCH_TOOLS or _in_subagent(payload):
        return None
    tinput = payload.get("tool_input") or {}
    prompt = tinput.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or "CHANNEL:" in prompt:
        return None
    import atlas_todo

    cwd = payload.get("cwd")
    root = atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None)
    lead = atlas_todo.lead_name(payload.get("session_id"))
    name = atlas_todo._sanitize_owner(tinput.get("name") or "")
    if name == "anon":
        tail = str(tinput.get("subagent_type") or "worker").split(":")[-1]
        name = f"{atlas_todo._sanitize_owner(tail)}-{os.urandom(2).hex()}"
    chan = atlas_todo.open_lead_channel(
        root, lead, [name], timeout=atlas_todo.CHANNEL_LOCK_TIMEOUT_S
    )
    if payload.get("tool_use_id"):  # the join key for PostToolUse (no name there)
        atlas_todo.set_member_tool_use_id(root, name, payload["tool_use_id"])
    if _norm_agent(tinput.get("subagent_type")).startswith("atlas:"):
        goal = " ".join((_block_body(prompt, ("GOAL:",)) or "").replace("*", " ").split())
        title = goal or " ".join(prompt.split())[:80]
        board_line = ""
        with contextlib.suppress(
            Exception
        ):  # contract C4: one owned todo per atlas member; never blocks the dispatch
            res = atlas_todo.add(
                root,
                title,
                session_id=payload.get("session_id"),
                origin="dispatch",
                owner=name,
                channel=chan["name"],
                role=_norm_agent(tinput["subagent_type"]).split(":")[-1],
            )
            if res.get("ok"):
                board_line = f"\nBOARD ITEM: {res['item']['id']}"
    else:
        board_line = ""
    role = _norm_agent(tinput.get("subagent_type")).split(":")[-1]
    brief = atlas_todo.channel_brief(root, chan["name"], lead, name, role)
    return {**tinput, "prompt": f"{prompt}\n\n{brief}{board_line}"}


def _merge_updated_input(out, updated):
    """Add `updatedInput` (and the `allow` decision Claude Code requires with it)
    to the one hook-output document `out`; a deny is left alone."""
    if not out.strip():
        spec = {"hookEventName": "PreToolUse"}
        doc = {"hookSpecificOutput": spec}
    else:
        try:
            doc = json.loads(out)
            spec = doc["hookSpecificOutput"]
            if spec.get("permissionDecision") == "deny":
                return out
        except (ValueError, KeyError, TypeError, AttributeError):
            return out
    spec.setdefault("permissionDecision", "allow")
    spec["updatedInput"] = updated
    return json.dumps(doc) + "\n"


def _is_deny(out):
    """True when hook output `out` carries a deny decision. Parsed, so spacing, key
    order or extra keys cannot hide it; a denied dispatch never opens a channel."""
    try:
        return json.loads(out)["hookSpecificOutput"].get("permissionDecision") == "deny"
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def _inject_name(payload, out):
    """Complete the atlas:* dispatch `_pre_tool_use` accepted: name an unnamed one
    and append the default REPORT: line to a prompt that lacks only that block, on
    the payload's tool_input (so the channel step sees both) and in `out` as
    updatedInput + allow. Fail-open, recorded."""
    agent, _PENDING_AUTONAME[0] = _PENDING_AUTONAME[0], ""
    report, _PENDING_REPORT[0] = _PENDING_REPORT[0], False
    if not agent and not report:
        return out
    try:
        tinput = payload.get("tool_input") or {}
        updated = dict(tinput)
        if agent:
            cwd = payload.get("cwd")
            root = find_root(Path(cwd if isinstance(cwd, str) and cwd else os.getcwd()))
            updated["name"] = _autoname(
                root, payload.get("session_id"), agent, tinput.get("description")
            )
        if report:
            updated["prompt"] = f"{tinput.get('prompt') or ''}\n\n{DEFAULT_REPORT_LINE}"
        payload["tool_input"] = updated
        return _merge_updated_input(out, updated)
    except Exception as exc:
        _record_fault(exc)
        return out



def _normalize_codex_dispatch(payload):
    """Translate Codex collaboration.spawn_agent into the existing Agent contract."""
    if payload.get("tool_name") != CODEX_DISPATCH_TOOL:
        return
    tinput = payload.get("tool_input")
    tinput = dict(tinput) if isinstance(tinput, dict) else {}
    tinput.setdefault("subagent_type", tinput.get("agent_type", ""))
    tinput.setdefault("name", tinput.get("task_name", ""))
    tinput.setdefault("prompt", tinput.get("message", ""))
    payload["tool_name"] = "Agent"
    payload["tool_input"] = tinput
    payload["_atlas_codex_dispatch"] = True


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(
            raw, strict=False
        )  # raw control chars in strings are tolerated
    except ValueError as exc:  # JSONDecodeError subclasses ValueError
        # Same fail-open path as the __main__ handler: observable, never a deny.
        sys.stderr.write(f"[atlas] dispatch_tripwire fail-open: {exc}\n")
        _record_fault(exc)
        return
    payload = payload if isinstance(payload, dict) else {}
    if "tool_input" in payload and not isinstance(payload["tool_input"], dict):
        payload["tool_input"] = {}  # a malformed tool_input is "no input", the gate still applies
    _normalize_codex_dispatch(payload)
    if isinstance(payload, dict) and isinstance(payload.get("cwd"), str):
        _PAYLOAD_CWD[0] = payload["cwd"]
    _PAYLOAD_TUID[0] = payload.get("tool_use_id") if isinstance(payload, dict) else None
    if payload.get("hook_event_name") == "SubagentStart":
        _reserve_name(payload)
        return
    if (
        payload.get("hook_event_name", "PostToolUse") == "PostToolUse"
        and payload.get("tool_name") in DISPATCH_TOOLS
    ):
        _reserve_name(payload)
        _record_agent_id(payload)
        _close_dispatch(payload)

    # Worker inbox: an atlas_mux worker's headless pane never reads its tty, so
    # dashboard messages queued for it on the board are delivered here, as
    # PostToolUse additionalContext. The same drain serves channel members (omp
    # subagents identified by payload agent_name, a lead that opened a subchannel).
    # Drained before every gate in _run (kill switch, native policy, DB) because
    # delivery must not depend on them. Fail-open.
    inbox = ""
    event = payload.get("hook_event_name", "PostToolUse")
    if event == "PostToolUse":
        try:
            import worker_inbox

            inbox = worker_inbox.context_for_post_tool_use(payload=payload)
        except Exception as exc:
            sys.stderr.write(f"[atlas] worker inbox fail-open: {exc}\n")
    dispatch = event == "PreToolUse" and payload.get("tool_name") in DISPATCH_TOOLS
    if not inbox and not dispatch:
        _run(payload)
        return
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            _run(payload)
    finally:
        out = _merge_context(buf.getvalue(), inbox)
        if dispatch and not _is_deny(out):
            out = _inject_name(payload, out)
            # An allowed dispatch opens the lead's subchannel; a denied one never ran.
            try:
                updated = _channel_dispatch(payload)
                if updated is not None:
                    out = _merge_updated_input(out, updated)
            except Exception as exc:
                _record_fault(
                    exc,
                    "dispatch_tripwire.channel_lock_timeout"
                    if type(exc).__name__ == "LockTimeout"
                    else "dispatch_tripwire",
                )  # fail open, recorded; a dispatch is never blocked
        sys.stdout.write(out)


_DEVICE_ARG_KEYS = {
    "pattern",
    "path",
    "queries",
    "query",
    "include",
    "exclude",
    "max_results",
    "mode",
    "command",
    "file_path",
    "i",
    "action",
}


def _device_args_overwrite(payload):
    """Deny a Write of a small device-arguments JSON over an EXISTING file (.json
    included): a mis-addressed xd:// device call that would clobber it. True when denied."""
    if str(payload.get("tool_name") or "").lower() != "write":
        return False
    tinput = payload.get("tool_input") or {}
    path = tinput.get("file_path") or tinput.get("path")
    content = tinput.get("content")
    if not isinstance(path, str) or not isinstance(content, str) or _is_uri_path(path):
        return False
    if len(content) > 4096 or not content.lstrip().startswith("{"):
        return False
    try:
        base = (
            payload.get("cwd") if isinstance(payload.get("cwd"), str) else os.getcwd()
        )
        if not os.path.isfile(os.path.join(base, os.path.expanduser(path))):
            return False
        obj = json.loads(content)
    except Exception:
        return False
    if not isinstance(obj, dict) or not obj or not set(obj) <= _DEVICE_ARG_KEYS:
        return False
    _deny(
        f"DENY - this looks like device arguments written over {os.path.basename(path)}; send them to the "
        "tool instead (omp: run it as a bash command, `<tool> -j '<JSON>'`)."
    )
    return True


_PAYLOAD_CWD = [None]
_PAYLOAD_TUID = [None]  # tool_use_id of the payload being handled; keys the burst slot to its dispatch


def _gates_armed(payload):
    """False in throwaway / non-project directories: no gate arms there."""
    import atlas_scope

    cwd = payload.get("cwd")
    return atlas_scope.gates_armed(cwd if isinstance(cwd, str) and cwd else os.getcwd())


def _record_fault(exc, hook="dispatch_tripwire"):
    """Persist a fail-open crash (never raises)."""
    import atlas_hook_guard

    atlas_hook_guard.fault(hook, exc, _PAYLOAD_CWD[0] or os.getcwd())


def _run(payload):
    armed = _gates_armed(payload)
    # Nesting deny comes FIRST: before the drift kill-switch and before any DB
    # work. ATLAS_TRIPWIRE=off silences inline-drift coaching, which is a matter
    # of taste; subagent nesting is a structural invariant and is not opt-out.
    # It must also precede any DB call, because a subagent's session_id has no
    # run row and everything downstream of current_run_id() returns early.
    if (
        payload.get("hook_event_name") == "PreToolUse"
        and payload.get("tool_name") in DISPATCH_TOOLS
        and _in_subagent(payload)
    ):
        _deny_nested_dispatch(payload.get("tool_name"))
        return
    if payload.get("hook_event_name") == "PreToolUse" and _device_args_overwrite(
        payload
    ):
        return
    nudge = None
    if armed:
        handled, nudge = _native_tool_policy(payload)
        if handled:
            return

    if atlas_env.knob_off("ATLAS_TRIPWIRE"):
        _emit_nudge(nudge)
        return

    import atlas_db

    # Default missing event to PostToolUse so legacy payloads keep advisory behavior.
    event = payload.get("hook_event_name", "PostToolUse")
    tool = payload.get("tool_name", "")
    tinput = payload.get("tool_input", {}) or {}
    session = payload.get("session_id", "")
    path = tinput.get("file_path") or tinput.get("path") or tinput.get("notebook_path")

    # Verifier-verdict check. Runs outside the orchestration gate on purpose: the
    # very first atlas: dispatch of a session is what FLAGS it as orchestrating,
    # so gating the baseline on that flag would always miss dispatch #1.
    if tool in DISPATCH_TOOLS and _is_verifier(tinput.get("subagent_type")):
        root = find_root(Path(payload.get("cwd") or os.getcwd()))
        if event == "PreToolUse":
            _stash_findings_count(root, session, _verifier_slot(tinput))
        elif _verdict_missing(root, session, _verifier_slot(tinput)):
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PostToolUse",
                            "additionalContext": (
                                "[atlas] verifier verdict not in findings.json - record it "
                                "yourself (do not re-dispatch):\n"
                                f'  python3 "{SCRIPTS_DIR / "atlas_finding.py"}" '
                                "--id '<stage>' --status verified "
                                "--title '<one line: what was verified>' "
                                "--evidence '<path or test id>' --reproduction '<command>'\n"
                                "(--status takes verified, rejected or needs-evidence.)"
                            ),
                        }
                    }
                )
            )
            # No early return: the dispatch still needs to reach the DB below.

    conn = None
    try:
        try:
            conn = atlas_db.connect()
            atlas_db.init(conn, backfill=False)
        except Exception:
            _emit_nudge(nudge)  # DB down: the allowed call still gets its nudge
            raise

        if event == "PreToolUse":
            # The deny tier polices the ORCHESTRATOR's own inline drift; a
            # subagent's Read/Edit/Write IS the delegated work, not drift.
            # A subagent's payload can carry the parent's session_id, so
            # is_orchestrating() alone cannot tell them apart -- transcript_path
            # (checked by _in_subagent) is the reliable marker. Nested
            # dispatches are already denied above, before this point.
            if armed and not _in_subagent(payload):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    _pre_tool_use(
                        conn,
                        atlas_db,
                        tool,
                        session,
                        path,
                        tinput,
                        str(payload.get("session_model") or ""),
                        root=find_root(Path(payload.get("cwd") or os.getcwd())),
                        cwd=payload.get("cwd"),
                    )
                if buf.getvalue():
                    sys.stdout.write(buf.getvalue())  # a deny wins; drop the nudge
                    return
            _emit_nudge(nudge)
            return

        if tool == "Skill":
            # Invoking an orchestration skill flags the run deterministically -
            # nothing else guarantees the model runs `atlas_db.py mark-orchestrating`.
            skill = str(tinput.get("skill", "")).split(":")[-1]
            if skill in ORCH_SKILLS:
                _arm_orchestrating(conn, atlas_db, session, payload.get("cwd"))
            return

        if tool in DISPATCH_TOOLS:
            # Dispatches may arrive after the run is finalized; use the fallback
            # resolver so late Agent/Task PostToolUse events are still logged.
            dispatch_run_id = atlas_db.current_or_last_run_id(conn, session)
            if dispatch_run_id is not None:
                atlas_db.log_dispatch(
                    conn,
                    dispatch_run_id,
                    atlas_db.resolve_agent_type(tinput, tool),
                    model=_dispatch_attribution(
                        tinput, payload.get("session_model") or ""
                    )["model"]
                    or None,
                    wave_id=atlas_db.next_wave_id(conn, dispatch_run_id),
                )
            agent_type = str(tinput.get("subagent_type", ""))
            if payload.get("_atlas_codex_dispatch") or agent_type.startswith(("atlas:", "atlas-")):
                # Dispatching an atlas squad agent is unambiguous orchestration.
                _arm_orchestrating(conn, atlas_db, session, payload.get("cwd"))
            if str(tinput.get("isolation", "")).strip() == "worktree":
                # An isolated writer leaves a tree behind once it has changes.
                # Recording it here is what lets the completion gate demand
                # close-out without firing on the user's own worktrees.
                atlas_db.mark_used_worktrees(conn, session)
            return

        # Latest run, open or finalized: post-Stop turns must still feed the
        # inline-op count the deny tier reads (see _pre_tool_use).
        run_id = atlas_db.current_or_last_run_id(conn, session)
        if run_id is None:
            return  # no run yet for inline ops; boot hook will create one

        verb = _team_mux_verb(tool, tinput)
        if verb == "spawn-team":
            # A team or crew launch (Bash or ctx_shell) is a dispatch: the is_inline_op=0 marker resets
            # the count even when the launcher could not attribute its own wave rows to this run.
            atlas_db.log_event(conn, run_id, "atlas_mux:spawn-team", "main", 0)
            _arm_orchestrating(conn, atlas_db, session, payload.get("cwd"))
            _mark_team_launched(
                find_root(Path(payload.get("cwd") or os.getcwd())), session, _run_key(conn, run_id)
            )
        if verb:
            # wait/reap only observe the team, and bookkeeping (_is_bookkeeping_call) only
            # records state: not inline work, not a dispatch, so no log row and no reset.
            return

        if tool not in INLINE_TOOLS and tool not in EDIT_TOOLS:
            return

        if _is_integration_call(tool, tinput):
            return  # the lead's merge/commit/push plumbing: not logged, so no count and no reset

        if _is_read_only_call(tool, tinput):
            # Read-only investigation is never logged, so it never counts toward the
            # threshold. Logging it with is_inline_op=0 would be worse: that value is
            # the dispatch marker, so it would reset the count.
            return

        if _in_subagent(payload):
            return  # subagents share the lead's session_id; their ops are not the lead's inline work
        if tool in EDIT_TOOLS and path and _is_scratch_path(path):
            return  # scratchpad writes are not inline work (docs/ and .atlas/ are excluded in the count query)
        atlas_db.log_event(conn, run_id, tool, "main", 1, path)
        # Prompt arming is a regex heuristic; an unflagged session that grows
        # into multi-file code work is armed from the footprint it left.
        if (
            tool in EDIT_TOOLS
            and not _in_subagent(payload)
            and _footprint_arm(conn, atlas_db, session, payload.get("cwd"))
        ):
            return
        if tool not in INLINE_TOOLS:
            return  # MultiEdit/NotebookEdit are logged for the footprint only
        # The same count the PreToolUse deny reads (docs/ and .atlas/ edits excluded): one rule, one number.
        count = atlas_db.unsanctioned_inline_ops_since_last_dispatch(conn, run_id)

        edit_to_target = tool in EDIT_TOOLS and not _is_orchestration_path(
            path, payload.get("cwd")
        )
        # == not >=: the note fires once as the count crosses the threshold, not on every later call
        if armed and (count == _threshold() or edit_to_target):
            if _is_worker() or not atlas_db.is_orchestrating(conn, session):
                return  # WS1: non-orchestration sessions are logged but never nagged
            if _simple_task(
                conn, find_root(Path(payload.get("cwd") or os.getcwd())), session, run_id
            ):
                return  # a simple task is the lead's own inline work: no routing-note nudge
            if edit_to_target:
                msg = f"[atlas] Routing note: route this {tool} of {path} to atlas:implementer."
            else:
                msg = (
                    f"[atlas] Routing note: {count} inline ops, no dispatch. Route the next step to "
                    "atlas:explorer / atlas:implementer."
                )
            out = {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": msg,
                }
            }
            print(json.dumps(out))
    finally:
        if conn is not None:
            conn.close()


def _cli():
    try:
        main()
    except Exception as exc:
        # fail-open: never block a session. But surface the failure on stderr
        # so a silent misfire is observable instead of invisible, matching
        # auto_skill/memory_capture, and persist it for the dashboard.
        with contextlib.suppress(Exception):
            sys.stderr.write(f"[atlas] dispatch_tripwire fail-open: {exc}\n")
        _record_fault(exc)
    sys.exit(0)
