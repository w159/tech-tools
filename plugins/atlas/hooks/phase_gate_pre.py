#!/usr/bin/env python3
"""PreToolUse phase gate (spec docs/plans/2026-12-21-phase-gates.md section 4A-4E, ruling 11.5/11.6).

handle(data) -> hook output dict (tripwire_common._deny form) or None (allow). hooks/phase_gate.py routes
PreToolUse here inside its own fail-open guard; main() is the same check as a stdin/stdout hook for tests
and direct use.

Denies, in order: A tamper with the ledger or key, B a dispatch with an empty board, C/D a seat spawn
whose phase is not open yet (edit seats, verifier), E a main-thread product edit before `implement`.

Fail-open everywhere: a worker seat, a subagent's own call, the omp harness, no ledger, the off switch
(ATLAS_PHASE_GATE=off) and any exception all allow. The gate never reads the ledger of another session.
"""

import contextlib
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

_EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "ctx_patch")
_SHELL_TOOLS = ("Bash", "ctx_shell")
_CODE_TOOLS = ("ctx_execute", "ctx_execute_file", "ctx_batch_execute")  # run code or commands: scanned for the key name
_VERIFIER_ROLES = ("verifier", "completeness-critic")
# Commands that only read a file: naming the ledger is fine for them.
_READ_ONLY_WORDS = frozenset({"cat", "ls", "jq", "head", "tail", "wc", "stat", "grep", "rg", "less", "file", "echo", "test"})
_HOOK_ONLY = re.compile(r"atlas_phase\.py.*\bhook_(?:init|note_read|capture_red|capture_green|grant|waive)\b")
_NAMES_LEDGER = re.compile(r"\.atlas/\.run/phase\b|phase\.key|phase-seen")
_KEY_OR_MARKER = ("phase.key", "phase-seen")  # names still refused when the session has no ledger
_WRITE_REDIRECT = re.compile(r"(?<![0-9&<])>>?\s*(?!/dev/null|&)")


def _tool(data):
    """Tool name with any MCP prefix dropped (mcp__lean-ctx__ctx_patch -> ctx_patch)."""
    name = str(data.get("tool_name") or "")
    return name.rsplit("__", 1)[-1] if name.startswith("mcp__") else name


def _deny(reason):
    prefix = "DENY (phase gate) - "
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": prefix + reason.removeprefix(prefix)}}


def _skip(data):
    import atlas_env
    import dispatch_tripwire_core

    return (atlas_env.knob_off("ATLAS_PHASE_GATE")
            or dispatch_tripwire_core._is_worker()
            or "agent_id" in data or "agent_type" in data  # a subagent's own calls are never gated
            or os.environ.get("ATLAS_HARNESS", "").strip().lower() == "omp")


def _edit_path(data):
    inp = data.get("tool_input") or {}
    return str(inp.get("file_path") or inp.get("path") or inp.get("notebook_path") or "")


def _script(name):
    import atlas_phase

    return os.path.join(os.path.dirname(os.path.abspath(atlas_phase.__file__)), name)


def _status_hint(sid):
    return f' Check the ledger with: python3 "{_script("atlas_phase.py")}" status --session {sid}.'


def _kills_home(tool, cmd):
    """A shell rm or mv with an argument that is $ATLAS_HOME itself, its phase.key or its phase-seen marker.

    Removing the home removes the ledger, key and seen-marker in one stroke, so it counts as tamper. A sibling
    that merely starts with the home path (`<home>-old`) or another subfolder (`<home>/cache/x`) is allowed.
    Read-only commands (ls, cat) are not matched: only the first word of a segment is judged."""
    if tool not in _SHELL_TOOLS:
        return False
    home = os.environ.get("ATLAS_HOME") or ""
    homes = {os.path.normpath(h) for h in (home, os.path.realpath(home)) if h}
    guarded = homes | {os.path.join(h, n) for h in homes for n in ("phase.key", "phase-seen")}

    def hit(arg):
        arg = arg.replace("${ATLAS_HOME}", "$ATLAS_HOME")
        if arg == "$ATLAS_HOME" or arg.startswith("$ATLAS_HOME/"):
            if not home:
                return True  # unset in this process but set for the shell that runs it: treat as the home
            arg = home + arg[len("$ATLAS_HOME"):]
        arg = os.path.normpath(arg)
        return any(a in guarded or a.startswith(os.path.join(h, "phase-seen") + os.sep)
                   for a in (arg, os.path.realpath(arg)) for h in homes)

    for seg in re.split(r"\|\||&&|[;|]", cmd):
        try:
            words = shlex.split(seg)
        except ValueError:
            words = seg.split()
        if words and os.path.basename(words[0]) in ("rm", "mv") and any(hit(w) for w in words[1:] if not w.startswith("-")):
            return True
    return False


def _tamper(data, sid):
    tool, cmd = _tool(data), str((data.get("tool_input") or {}).get("command") or "")
    dumped = json.dumps(data.get("tool_input") or {})
    hit = False
    if _kills_home(tool, cmd):
        hit = True
    elif tool in _SHELL_TOOLS + _CODE_TOOLS and "phase.key" in dumped:
        hit = True  # the signing key is never read from a shell or a code run, even by cat
    elif tool in _CODE_TOOLS and "phase-seen" in dumped:
        hit = True  # deleting the seen-marker would turn a lost ledger back into "absent"
        # ponytail: a path built from pieces in python is not seen here; the signature check catches the result
    elif tool in _EDIT_TOOLS:
        hit = bool(_NAMES_LEDGER.search(_edit_path(data).replace("\\", "/")))
    elif tool in _SHELL_TOOLS and (_NAMES_LEDGER.search(cmd) or _HOOK_ONLY.search(cmd)):
        hit = bool(_HOOK_ONLY.search(cmd)) or bool(_WRITE_REDIRECT.search(cmd)) or any(
            seg.split()[:1] and os.path.basename(seg.split()[0]) not in _READ_ONLY_WORDS
            for seg in re.split(r"\|\||&&|[;|]", cmd) if _NAMES_LEDGER.search(seg))
    if not hit:
        return None
    return _deny("the phase ledger and its key are written only by atlas hooks and scripts/atlas_phase.py. "
                 f'Read it with: python3 "{_script("atlas_phase.py")}" status --session {sid}. '
                 "Owner approvals and waivers come only from the owner's own message.")


def _mux_call(cmd):
    """(verb, {flag: value}) of an `atlas_mux.py spawn|spawn-team ...` shell call, else (None, {})."""
    try:
        words = shlex.split(cmd)
    except ValueError:
        return None, {}
    for i, w in enumerate(words[:-1]):
        if os.path.basename(w) == "atlas_mux.py" and words[i + 1] in ("spawn", "spawn-team"):
            flags, rest = {}, words[i + 2:]
            for j, tok in enumerate(rest):
                if tok.startswith("--"):
                    flags[tok] = rest[j + 1] if j + 1 < len(rest) and not rest[j + 1].startswith("--") else ""
            return words[i + 1], flags
    return None, {}


def _spawn_roles(data):
    """(roles, class_name) a dispatch would start; ([], None) when it is not a seat spawn."""
    tool, inp = _tool(data), data.get("tool_input") or {}
    if tool in ("Agent", "Task"):
        sub = str(inp.get("subagent_type") or "")
        return ([sub[len("atlas:"):]] if sub.startswith("atlas:") else []), None
    if tool not in _SHELL_TOOLS:
        return [], None
    verb, flags = _mux_call(str(inp.get("command") or ""))
    if verb == "spawn":
        return [r for r in (flags.get("--role") or flags.get("--agent"),) if r], None
    if verb != "spawn-team":
        return [], None
    if flags.get("--dry-run") is not None:
        return [], None  # a plan, no seat starts
    if flags.get("--role"):
        return [flags["--role"]], flags.get("--class")
    import atlas_resolve

    cls = flags.get("--class")
    roles = [t["role"] for t in atlas_resolve.resolve(cls, flags.get("--effort"))["team"]]
    # ruling 11.5: the team's own verifier is held by atlas_mux until the workers exit, so it does not
    # raise the need; a verify-only team (`--class verify`) is the direct verifier spawn of rule D.
    return [r for r in roles if r not in _VERIFIER_ROLES] or roles, cls


def _seat_gate(data, root, sid, doc):
    roles, cls = _spawn_roles(data)
    if not roles:
        return None
    import atlas_phase

    if doc is not None and cls == "verify" and doc.get("class") == "verify":
        return None  # the session is itself a verify run
    text = atlas_phase.check_spawn(root, sid, roles)  # also judges a tampered or lost ledger
    return _deny(text + " The reply header does not move the ledger." + _status_hint(sid)) if text else None


def _is_dispatch(data):
    from todo_capture import _is_dispatch

    return _is_dispatch(data)


def _empty_board(data, root, sid):
    if not _is_dispatch(data):
        return None
    import atlas_todo  # 17 ms: only a dispatch pays for it

    if atlas_todo.counts(atlas_todo.load(root), sid)["needed"]:
        return None
    script = _script("atlas_todo.py")
    example = json.dumps([{"content": "[research] <what>", "status": "in_progress"}])
    return _deny("this dispatch has no board plan: the board has no items for this session, so the band shows 0/0. "
                 f"Supply it: python3 \"{script}\" set {shlex.quote(example)} --session {sid}. Then re-send.")


def _product_edit(data, root, sid, doc, status):
    if _tool(data) not in _EDIT_TOOLS:
        return None
    path = _edit_path(data)
    import atlas_phase
    from dispatch_tripwire_core import _is_orchestration_path, _is_sanctioned_write_path

    if not path or _is_sanctioned_write_path(path) or _is_orchestration_path(path, root):
        return None
    if status == "tampered":
        return _deny(atlas_phase.DENY_TAMPERED)
    if status == "lost":  # judged as research until the owner's next message re-creates the ledger
        doc = {"class": "implement", "path": atlas_phase._path_for("implement"), "phase": "research", "session": str(sid),
               "phases": {}, "evidence": {}, "check": None, "grants": [], "waivers": []}
    cur = doc["phase"]
    if "implement" not in doc.get("path", ()):  # a path with no `implement` phase can never edit product code
        return _deny(f"editing product code ({path}) needs an `implement` phase, but a `{doc.get('class')}` session has none "
                     f"(path: {'>'.join(doc.get('path', ()))}). Supply it: `atlas_phase.py reclass --class implement` "
                     "if the work edits code; docs/ and .atlas/ edits stay allowed." + _status_hint(sid))
    if atlas_phase.phase_index(doc, cur) >= atlas_phase.phase_index(doc, "implement"):
        return None
    # _pending names "artifact met: run atlas_phase.py advance --session <sid>" when the exit is already met
    miss = atlas_phase._pending(root, doc)
    return _deny(f"editing product code ({path}) needs ledger phase `implement`; at `{cur}`. Missing: {miss[0]}. "
                 f"Dispatch the work to a seat once the phase opens: {miss[1]}, then `atlas_phase.py advance`." + _status_hint(sid))


def _check(data):
    import atlas_phase

    root, sid = data.get("cwd") or os.getcwd(), data.get("session_id") or ""
    if not sid:
        return None
    doc, status = atlas_phase.load_checked(root, sid)
    if status == "absent":  # never gated: only the key read and the seen-marker are still refused
        dumped = json.dumps(data.get("tool_input") or {})
        hit = any(n in dumped for n in _KEY_OR_MARKER) or _kills_home(_tool(data), str((data.get("tool_input") or {}).get("command") or ""))
        return _tamper(data, sid) if hit else None
    return (_tamper(data, sid) or _empty_board(data, root, sid)
            or _seat_gate(data, root, sid, doc) or _product_edit(data, root, sid, doc, status))


def handle(data):
    try:
        if not isinstance(data, dict) or _skip(data):
            return None
        return _check(data)
    except Exception as exc:  # fail open: a gate bug must never lock the session
        with contextlib.suppress(Exception):
            import atlas_hook_guard

            atlas_hook_guard.fault("phase_gate_pre", f"{type(exc).__name__}: {exc}", (data or {}).get("cwd"))
        return None


def main():
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return
    out = handle(data)
    if out:
        print(json.dumps(out))


if __name__ == "__main__":
    main()
