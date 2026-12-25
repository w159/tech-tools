"""Dispatch spec checks: SCOPE/spec-block validation, team routing, burst notes, and the toolkit gap gate.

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
import atlas_loop
from atlas_lazyre import lre
from docs_drift import find_root
from tripwire_common import REQUIRED_SPEC_BLOCKS, RESOLVE_CMD, SPAWN_TEAM_CMD, _OWN_SCRIPTS, _PAYLOAD_TUID, _SCOPE_LINE, _norm_agent, _record_fault, _scope_matrix
from tripwire_agent_naming import BUILTIN_ROLE, _frontmatter_model, _name_state


# A block label starts a clause: at the beginning of a line (tolerating markdown decoration: `- `, `> `, `# `,
# `**GOAL:**`) or right after a sentence break (`. `, `; `) - leads write whole specs on one line. Mentions inside
# prose or parentheses ("(goal: ...)", "fix it, goal: x") and SUBGOAL: are not blocks.
_CLAUSE_START = r"(?:^[ \t]*(?:[>#*_-]+[ \t]*)*|(?<=[.;!?])[ \t]+)"


_LABEL_SUFFIX = r"[ \t]*[*_]*[ \t]*:[*_]*"


# A block ENDS at the next LINE-start label only: an ALL-CAPS token inside the
# block's own text (`xd://MCP__LEAN_CTX_...`, `HTTP:`, a quoted `NOTE:`) must
# not truncate it. The START label stays clause-anchored above.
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


# Measured over 7 days: resolver invoked 0 times, SCOPE on 8 of 166 dispatches. Advice did not move it; a deny does.
# ATLAS_BURST_SECS=0 silences the burst advisory (test suites that fire many dispatches back to back).
# 30 s: a parallel fan-out of several explorers is emitted over several seconds of model time; 10 s split it.
BURST_SECS = 30
# An open slot (dispatch with no PostToolUse yet) is a running worker: it keeps counting as concurrent past
# BURST_SECS until it returns. HOLD_SECS only bounds a LOST slot (a PostToolUse that never came).
HOLD_SECS = 300


_ROLE_CLASS = {
    "implementer": "implement",
    "verifier": "verify",
    "explorer": "audit",
    "docs-curator": "docs",
    "docs-auditor": "docs",
    "ui-runtime-tester": "ui-test",
    "db-prober": "db",
    "test-engineer": "test",
}


def _scope_suggestion(agent):
    """Paste-ready SCOPE line whose team holds `agent`'s role; "" when the role is not a matrix role."""
    cls = _ROLE_CLASS.get(agent.split(":", 1)[-1])
    return f"\nFor {agent} use: SCOPE: {cls}/medium" if cls else ""


def _default_scope(tinput):
    """(tinput, note): a dispatch with no SCOPE line, to a role with one matrix class, gets it at medium.
    Any line starting `SCOPE:` is left for _scope_problem to judge."""
    agent = _norm_agent(tinput.get("subagent_type"))
    cls = _ROLE_CLASS.get(agent.removeprefix("atlas:")) if agent.startswith("atlas:") else None
    prompt = str(tinput.get("prompt") or "")
    if not cls or any(line.startswith("SCOPE:") for line in prompt.splitlines()):
        return tinput, ""
    scope = f"SCOPE: {cls}/medium"
    return (
        {**tinput, "prompt": f"{scope}\n{prompt}"},
        f"[atlas] no SCOPE line in this dispatch to {agent}: used {scope}.",
    )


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
        # Main loop: the scope names the task, and a role gets here kept or with its WHY line, so it need not be a team seat
        # (a verifier after implement/low, which has no verifier seat).
        if role in roles or role not in known or not atlas_loop.team_mode():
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
            live = [t for t in st.get("open", []) if now - float(t) < max(window, HOLD_SECS)]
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


# Task classes whose route is always the full matrix team (any code change).
_FULL_TEAM_CLASSES = frozenset({"implement", "fix", "db", "test", "ui-test"})

# Closing roles run after the work and stay in-process; every other atlas role is a working role.
# completion_gate_core._is_working_role mirrors this set.
CLOSING_ROLES = frozenset(
    {"planner", "verifier", "completeness-critic", "docs-curator", "docs-auditor"}
)


def _is_read_only_role(subagent_type):
    from completion_gate_core import READ_ONLY_ROLES

    agent = _norm_agent(subagent_type)
    for prefix in ("atlas:", "atlas-"):
        if agent.startswith(prefix):
            return agent[len(prefix) :] in READ_ONLY_ROLES
    return False


def _is_working_role(subagent_type):
    """True for an atlas: (or atlas-) role that is not a closing role. In loop mode a role the loop calls like a
    tool (ui-runtime-tester) is not one either: it runs in-process."""
    agent = str(subagent_type or "")
    for prefix in ("atlas:", "atlas-"):
        if agent.startswith(prefix):
            role = agent[len(prefix) :]
            return bool(role) and role not in CLOSING_ROLES and (atlas_loop.team_mode() or not atlas_loop.kept(role))
    return False


def _loop_refusal(tinput):
    """Loop mode: why the main agent should do this dispatch's work itself, "" when the dispatch may go ahead.
    Covers the folded atlas roles and the types no plugin owns (_foreign_worker)."""
    if atlas_loop.team_mode():
        return ""
    agent = _norm_agent(tinput.get("subagent_type"))
    if agent.startswith("atlas:"):
        return atlas_loop.refusal(agent.split(":", 1)[1], tinput.get("prompt"))
    if not _foreign_worker(agent):
        return ""
    role = BUILTIN_ROLE.get(agent.strip().lower(), "")
    text = atlas_loop.refusal(role.split(":", 1)[-1], tinput.get("prompt"))
    return f"{text}\nUse {role}, not the built-in type." if text and role else text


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


# Types with a job of their own: never routed.
_NEVER_ROUTED = frozenset({"fork", "claude-code-guide", "statusline-setup", "web-fetch"})
# Team class read from a foreign type's name, first hit wins; no hit: implement.
_NAME_CLASS = (
    ("audit", ("review", "audit", "security", "explore", "validat", "analy")),
    ("test", ("test", "qa")),
    ("fix", ("debug",)),
    ("audit", ("plan",)),
)


def _foreign_worker(subagent_type):
    """True for a user-level or built-in agent type (no plugin namespace): no atlas guard reaches it, so the
    team gate must. ATLAS_BUILTIN_AGENT_NUDGE=off keeps exempting the built-ins."""
    agent = str(subagent_type or "").strip().lower()
    if ":" in agent or agent in _NEVER_ROUTED:
        return False
    return not (agent in BUILTIN_ROLE and atlas_env.knob_off("ATLAS_BUILTIN_AGENT_NUDGE"))


def _team_blocks(tinput):
    """True when _team_note would deny (route) this dispatch: a working, non-read-only atlas: role or a
    foreign agent type, with tmux on PATH, outside omp and with ATLAS_TEAM_GATE on. Closing and read-only
    roles run in-process (_team_route checks their one-at-a-time rule). Pure: touches no state, so the early checks in
    _pre_tool_use can ask it without counting the dispatch toward the advisory."""
    agent = _norm_agent(tinput.get("subagent_type"))
    if agent.startswith("atlas:"):
        if not _is_working_role(agent) or _is_read_only_role(agent):
            return False
    elif not _foreign_worker(agent):
        return False
    import atlas_hook_guard  # lazy module: see the PEP 562 note at the top

    return atlas_hook_guard.team_gate_routes()


def _read_only_slices(tinput, root, session, role):
    """Slices of a read-only lookup: the most seats of `role` in any SCOPE line's team, or the session's open
    `[research]` board plan items, whichever is larger. Fail-open: 1. In loop mode the brief says it: a
    `WHY: parallel` lookup has two or more, any other one is a single seat."""
    if not atlas_loop.team_mode():
        return 2 if atlas_loop.reason(tinput.get("prompt")) == "parallel" else 1
    slices = 1
    try:
        resolve, _classes, _known, (class_alias, effort_alias) = _scope_matrix()
        for cls, effort in _SCOPE_LINE.findall(str(tinput.get("prompt") or "")):
            try:
                team = resolve(class_alias.get(cls.lower(), cls), effort_alias.get(effort.lower(), effort))["team"]
            except ValueError:
                continue
            slices = max([slices] + [int(t.get("count", 1)) for t in team if t["role"] == role])
        import atlas_todo

        slices = max(slices, sum(
            1
            for i in atlas_todo._for_session(atlas_todo.load(root).get("items", []), session)
            if i.get("origin") != "dispatch"
            and i.get("status") != "completed"
            and str(i.get("content") or "").startswith("[research]")
        ))
    except Exception as exc:
        _record_fault(exc)
    return slices


def _refused_for_no_board(root, session):
    """True when phase_gate_pre will deny this dispatch for an empty board: it never runs, so it takes no slot."""
    try:
        import atlas_phase
        import atlas_todo

        if atlas_phase.load_checked(str(root), str(session))[1] == "absent":
            return False
        return not atlas_todo.counts(atlas_todo.load(root), session)["needed"]
    except Exception as exc:
        _record_fault(exc)
        return False


def _in_process_note(tinput, root, session, cwd=None):
    """(deny, text) for a read-only or closing atlas: dispatch. With tmux the Agent tool carries ONE in-process
    atlas dispatch at a time, and a read-only one only for a single-slice lookup."""
    import shlex
    import time

    import atlas_hook_guard  # lazy module: see the PEP 562 note at the top

    if not atlas_hook_guard.team_gate_routes():
        return False, ""
    role = _norm_agent(tinput.get("subagent_type")).split(":", 1)[-1]
    root = root or Path(cwd or os.getcwd())
    slices = _read_only_slices(tinput, root, session, role) if _is_read_only_role("atlas:" + role) else 1
    tuid = str(_PAYLOAD_TUID[0] or "")
    busy = False
    try:
        with _name_state(root, session) as st:
            now = time.time()
            owners = dict(st.get("owners") or {})
            own = owners.get(tuid) if tuid else None
            live = [t for t in st.get("open", []) if now - float(t) < HOLD_SECS]
            # without a tool_use_id no PostToolUse can be matched to a slot, so "still open" is unknowable
            busy = bool(tuid) and not atlas_env.knob_off("ATLAS_MUX") and any(t != own for t in live)
            if busy or slices >= 2:
                live = [t for t in live if t != own]
                owners.pop(tuid, None)
            elif tuid and own is None and not _refused_for_no_board(root, session):
                live.append(now)
                owners[tuid] = now
            st["open"], st["owners"], st["slot"] = live, owners, None
    except Exception as exc:
        _record_fault(exc)
    if not busy and slices < 2:
        return False, ""
    brief = _route_brief(root, tinput)
    cmd = (
        f'python3 "{_OWN_SCRIPTS / "atlas_mux.py"}" spawn-team --role {shlex.quote(role)} --count {max(slices, 2)}'
        f" --task-file {shlex.quote(str(brief)) if brief else 'F'}"
    )
    why = (
        "another in-process atlas dispatch of this session is still running"
        if busy
        else f"this lookup has {slices} slices"
    )
    return True, (
        f"ROUTE - {why}: run the command below, with one `## member:` heading per slice in the task file\n"
        f"  {cmd}\n"
        "With tmux, one in-process atlas dispatch at a time is for a single-slice read-only lookup or a closing "
        "role (verifier, completeness-critic, docs-curator, docs-auditor)."
    )


def _runs_in_process(tinput):
    """True for a read-only or closing atlas: dispatch: the Agent tool roles _in_process_note limits."""
    agent = _norm_agent(tinput.get("subagent_type"))
    return agent.startswith("atlas:") and (_is_read_only_role(agent) or not _is_working_role(agent))


def _team_route(deny, tinput, root, session, run_key, cwd=None):
    """Run the team check now when it would route this dispatch; True when it denied. Used ahead of the
    paths that return before _scope_gate (unarmed session, one-time spec advisory), so the FIRST working
    dispatch of a session is routed like every later one instead of running in-process."""
    if not (_runs_in_process(tinput) or _team_blocks(tinput)):
        return False
    blocked, text = _team_note(root, session, tinput, run_key, cwd)
    if blocked:
        deny("team", text)
    return blocked


def _team_note(root, session, tinput, run_key, cwd=None):
    """(deny, text) for a working-role atlas: or foreign-type dispatch. With tmux on PATH every in-process
    working dispatch is denied (the first one and a one-seat scope too): working subagents run as a tmux team,
    or as one seat of that role when the scope has one seat. Without tmux, under omp or with ATLAS_TEAM_GATE=off
    the 2nd in-process working dispatch of a run whose resolved team has 2+ working seats gets an advisory.
    Closing roles and read-only roles follow _in_process_note instead. Fail-open."""
    import shutil

    if _runs_in_process(tinput):
        return _in_process_note(tinput, root, session, cwd)

    foreign = _foreign_worker(tinput.get("subagent_type"))
    loop = not atlas_loop.team_mode()
    why = atlas_loop.reason(tinput.get("prompt")) if loop else ""
    if foreign and loop and why != "parallel":
        return False, ""  # the user's own agent type, sent with a reason: a tmux seat could not run it
    if not run_key or not (foreign or _is_working_role(tinput.get("subagent_type"))):
        return False, ""
    off = atlas_env.knob_off("ATLAS_TEAM_GATE")
    omp = _omp_harness()
    tmux = bool(shutil.which("tmux"))
    blocked = tmux and not off and not omp
    if foreign and not blocked:
        return False, ""  # route only: no in-process advisory count for foreign types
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
                # a foreign dispatch took no burst slot: the recorded one belongs to a running worker
                if not foreign and slot is not None and st.get("open") and st["open"][-1] == slot:
                    st["open"].pop()  # a denied dispatch never ran: free the burst slot it took
                    st["owners"] = {k: v for k, v in (st.get("owners") or {}).items() if v != slot}
                if not foreign:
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
        f"Run a team (scripts under {_OWN_SCRIPTS}/):\n"
        "  atlas_mux.py spawn-team --class {cls} --effort {effort} --paths a,b --task-file T\n"
        'or a crew:\n  atlas_crew.py run --spec S --files G --goal "..."\n'
    )
    if blocked:
        import shlex

        role = _norm_agent(tinput.get("subagent_type"))
        if foreign and not _SCOPE_LINE.search(str(tinput.get("prompt") or "")):
            name = role.lower()
            cls = next((c for c, keys in _NAME_CLASS if any(k in name for k in keys)), "implement")
            effort = "low"  # one seat: one in-process dispatch must become one worker, not a team of three
        elif scope:
            cls, effort = scope[0], scope[1]
        else:  # no SCOPE line and no resolved scope: the matrix class whose team holds this role
            cls, effort = _ROLE_CLASS.get(role.split(":", 1)[-1], "implement"), "medium"
        # The routed case is an instruction, not an error: the brief is saved where the launcher reads it and
        # the command is complete, so the lead pastes it as is.
        brief = _route_brief(root or (Path(cwd) if cwd else Path(os.getcwd())), tinput)
        paths = _dispatch_paths(tinput)
        # Full matrix team by default: --role is for one bounded seat of one working role (a one-seat scope
        # outside the code-change classes), never for 2+ slices or an implement/fix/db/test/ui-test class.
        one_seat = (
            role.startswith(("atlas:", "atlas-"))
            and cls not in _FULL_TEAM_CLASSES
            and not (scope and scope[2] >= 2)
        )
        count, members = 1, 0
        if loop and role.startswith(("atlas:", "atlas-")):
            # The loop plans, checks and closes: a team is only the seats that do the slices, all of one role.
            one_seat = True
            if why == "parallel":
                members = len(re.findall(r"(?m)^## member:", str(tinput.get("prompt") or "")))
                count = max(2, members)
        cmd = (
            f'python3 "{_OWN_SCRIPTS / "atlas_mux.py"}" spawn-team'
            + (f" --role {shlex.quote(role.removeprefix('atlas:').removeprefix('atlas-'))}" if one_seat else "")
            + (f" --count {count}" if count > 1 else "")
            + f" --class {cls} --effort {effort}"
            + (f" --paths {shlex.quote(paths)}" if paths else "")
            + f" --task-file {shlex.quote(str(brief)) if brief else 'T'}"
        )
        if loop:
            split = (
                "First split the task file: one `## member: <slice>` heading per independent slice with its own files, "
                "and --count set to their number.\n" if why == "parallel" and members < 2 else ""
            )
            return True, (
                "ROUTE - this work goes to a tmux team: run the command below\n"
                f"  {cmd}\n{split}"
                f"The task file holds this {role} dispatch's prompt. Then `atlas_mux.py wait --team <id>` and `reap`; "
                "you plan, check and close. The user asked for a whole team instead: the same command without --role and --count."
            )
        return True, (
            "ROUTE - this work goes to a tmux team: run the command below\n"
            f"  {cmd}\n"
            f"The task file holds this {role or 'general-purpose'} dispatch's prompt. With tmux, working subagents run as a "
            'team or crew (atlas_crew.py run --spec S --files G --goal "..."), never in-process. '
            "Independent slices go out together: a full team with a `## member:` heading per slice in the task file. "
            "One in-process atlas dispatch at a time is for a single-slice read-only lookup or a closing role."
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


_SECOND_FILE = "atlas:second-file"  # events marker: this run's simple-task exemption has ended


def _second_file_seen(conn, run_id):
    row = conn.execute("SELECT 1 FROM events WHERE run_id=? AND tool=? LIMIT 1", (run_id, _SECOND_FILE))
    return row.fetchone() is not None


def _over_one_target_file(conn, root, run_id, paths):
    """True when the run's logged edits plus `paths` (the edit now proposed) name more than one distinct
    target-code file. Records the marker, so the exemption stays ended after the edit is denied."""
    if _second_file_seen(conn, run_id):
        return True
    import atlas_scope

    logged = conn.execute(
        "SELECT path FROM events WHERE run_id=? AND is_inline_op=1 AND path IS NOT NULL "
        "AND tool IN ('Edit','Write','MultiEdit','NotebookEdit')",
        (run_id,),
    ).fetchall()
    files = {
        os.path.realpath(os.path.join(str(root), os.path.expanduser(path)))
        for path in [*(row[0] for row in logged), *paths]
        if atlas_scope.is_target_code(path, str(root))
    }
    if len(files) <= 1:
        return False
    # is_inline_op NULL: neither an op to count nor the 0 dispatch marker that resets the count.
    conn.execute(
        "INSERT INTO events(run_id,ts,tool,context) VALUES(?,strftime('%s','now'),?,'main')",
        (run_id, _SECOND_FILE),
    )
    conn.commit()
    return True


def _simple_task(conn, root, session, run_id, paths=()):
    """True when this session's current task is simple, so the lead does it inline with no deny and no STOP
    nudge: the resolved scope has exactly one working seat or effort `low`, no team or crew was launched
    in this run, and the run's edits (including `paths`) touch at most one target-code file. No resolved
    scope, a launched team, a second file, ATLAS_INLINE_SIMPLE=off or any error: False (today's gates
    apply)."""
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
        return launched is None and not _over_one_target_file(conn, root, run_id, paths)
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
        if _second_file_seen(conn, run_id):
            reasons.append("a second target file ends the exemption for the rest of this run")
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
