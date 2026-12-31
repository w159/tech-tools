#!/usr/bin/env python3
"""PreToolUse phase gate (spec docs/plans/2026-12-21_phase-gates.md section 4A-4E, ruling 11.5/11.6).

handle(data) -> hook output dict (tripwire_common._deny form) or None (allow). hooks/phase_gate.py routes
PreToolUse here inside its own fail-open guard; main() is the same check as a stdin/stdout hook for tests
and direct use.

Denies, in order: A tamper with the ledger or key, B a dispatch with an empty board, C/D a seat spawn
whose phase is not open yet (edit seats, verifier), E a main-thread product edit before `implement`.

Fail-open everywhere: a worker seat, a subagent's own call, no ledger, the off switch
(ATLAS_PHASE_GATE=off) and any exception all allow. The gate never reads the ledger of another session.
"""

import contextlib
import fnmatch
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
_HOOK_ONLY = re.compile(r"atlas_phase\.py.*\bhook_(?:init|note_read|capture_red|capture_green|grant|waive|note_code|widen)\b")
_NAMES_LEDGER = re.compile(r"\.atlas/\.run/phase(?![\w.-])|phase\.key|phase-seen")
_KEY_OR_MARKER = ("phase.key", "phase-seen")  # names still refused when the session has no ledger
_PATTERN_FIRST = ("grep", "rg")  # their first operand is the search pattern, not a file
_MENTION_ONLY = ("echo", "ls", "test", "stat")  # never print a file's content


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
            or dispatch_tripwire_core._is_worker())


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
            if not home:  # unset here but maybe set for the shell that runs it: only the bare home counts
                return arg.rstrip("/") == "$ATLAS_HOME"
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


def _segments(cmd):
    """The command split into word lists at shell operators; quoted text stays one word."""
    out = [[]]
    for line in cmd.replace("`", " ; ").splitlines():
        lex = shlex.shlex(line, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        try:
            words = list(lex)
        except ValueError:
            words = [w for w in re.split(r"(\|\||&&|[;|&()<>])|\s+", line) if w]
        for w in words:
            if w and set(w) <= set("();&|"):
                out.append([])
            else:
                out[-1].append(w)
        out.append([])
    return [s for s in out if s]


def _reads_key(words):
    """True when a read-only command takes the key file as a file to read."""
    name = os.path.basename(words[0])
    if name in _MENTION_ONLY:
        return False
    operands, skip, explicit = [], False, False
    for w in words[1:]:
        if skip:
            skip = False
        elif w in ("-e", "-f"):
            skip, explicit = w == "-e", True
        elif not w.startswith("-") and w not in ("<", ">", ">>"):
            operands.append(w)
    if name in _PATTERN_FIRST and not explicit:
        operands = operands[1:]
    return any(os.path.basename(o) == "phase.key" for o in operands)


_SEARCH_TOOLS = ("Grep", "ctx_search", "ctx_compose")  # a search rooted at $ATLAS_HOME prints the key


def _homes():
    out = [os.path.expanduser("~/.atlas")]
    if os.environ.get("ATLAS_HOME"):
        out.append(os.environ["ATLAS_HOME"])
    return {os.path.realpath(h) for h in out}


def _tool_reads_key(tool, inp):
    """True when a file tool's path is the key, or a search tool's path is the atlas home."""
    paths = inp.get("paths")
    for p in [inp.get("file_path"), inp.get("path"), *(paths if isinstance(paths, list) else [])]:
        if not isinstance(p, str) or not p:
            continue
        real = os.path.realpath(os.path.expanduser(p))
        if os.path.basename(real) == "phase.key" or (tool in _SEARCH_TOOLS and real in _homes()):
            return True
    return False


def _globs_key(cmd):
    """True when a shell word is a glob under the atlas home that matches phase.key (cat ~/.atlas/phase.*)."""
    home = os.environ.get("ATLAS_HOME") or os.path.expanduser("~/.atlas")
    for words in _segments(cmd):
        if os.path.basename(words[0]) in _MENTION_ONLY:
            continue
        for w in words[1:]:
            path = os.path.expanduser(w.replace("${ATLAS_HOME}", home).replace("$ATLAS_HOME", home))
            if (any(c in path for c in "*?[") and fnmatch.fnmatch("phase.key", os.path.basename(path))
                    and os.path.realpath(os.path.dirname(path)) in _homes()):
                return True
    return False


def _shell_tamper(cmd):
    """The key or ledger named by a command that can change or leak it (a pure read of the ledger is fine)."""
    if _HOOK_ONLY.search(cmd):
        return True
    if not _NAMES_LEDGER.search(cmd):
        return False
    segments = _segments(cmd)
    pipes_to_xargs = any(os.path.basename(s[0]) == "xargs" for s in segments)
    for words in segments:
        for i, w in enumerate(words[:-1]):
            if ">" in w and set(w) <= set("<>&|") and _NAMES_LEDGER.search(words[i + 1]):
                return True
        if not any(_NAMES_LEDGER.search(w) for w in words):
            continue
        if os.path.basename(words[0]) not in _READ_ONLY_WORDS or pipes_to_xargs or _reads_key(words):
            return True
        if any("$(" in w and "phase.key" in w for w in words):
            return True
    return False


def _tamper(data, sid):
    tool, cmd = _tool(data), str((data.get("tool_input") or {}).get("command") or "")
    dumped = json.dumps(data.get("tool_input") or {})
    hit = False
    if _kills_home(tool, cmd):
        hit = True
    elif tool in _CODE_TOOLS and ("phase.key" in dumped or "phase-seen" in dumped):
        hit = True  # a code run naming the key or the seen-marker is never a plain read
        # ponytail: a path built from pieces in python is not seen here; the signature check catches the result
    elif tool in _EDIT_TOOLS:
        hit = bool(_NAMES_LEDGER.search(_edit_path(data).replace("\\", "/")))
    elif tool in _SHELL_TOOLS:
        hit = _shell_tamper(cmd) or _globs_key(cmd)
    else:  # read and search tools: the key is secret, the ledger may be read
        hit = _tool_reads_key(tool, data.get("tool_input") or {})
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
    try:
        team = atlas_resolve.resolve(cls or "", flags.get("--effort") or "")["team"]
    except ValueError:
        return [], None  # atlas_mux refuses the same missing or unknown class or effort: no seat starts
    roles = [t["role"] for t in team]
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
    if doc is not None:
        import phase_gate

        if atlas_phase.need_of(roles) in ("test", "implement"):
            phase_gate.reopen_for_next_task(data, root, sid)
        phase_gate.catch_up(data, root, sid, atlas_phase.need_of(roles))
    text = atlas_phase.check_spawn(root, sid, roles)  # also judges a tampered or lost ledger
    if not text:
        return None
    hint = "" if "status --session" in text else _status_hint(sid)
    return _deny(text + " The reply header does not move the ledger." + hint)


def _effort_is_high(data):
    """True when this call dispatches at high effort: an atlas agent prompt with a `SCOPE: <class>/high`
    line, or `atlas_mux.py spawn|spawn-team --effort high`."""
    tool, inp = _tool(data), data.get("tool_input") or {}
    if tool in ("Agent", "Task"):
        return str(inp.get("subagent_type") or "").startswith("atlas:") and bool(
            re.search(r"^\s*SCOPE:\s*[\w-]+/high\b", str(inp.get("prompt") or ""), re.M))
    if tool not in _SHELL_TOOLS:
        return False
    flags = _mux_call(str(inp.get("command") or ""))[1]
    return flags.get("--effort") == "high" and "--dry-run" not in flags


def _is_dispatch(data):
    from todo_capture import _is_dispatch

    return _is_dispatch(data)


def _sent_back_to_the_loop(data):
    """True when dispatch_tripwire refuses this dispatch because the main agent does that work itself. Asking for a board
    or a phase first would only be a detour to that same answer."""
    if _tool(data) not in ("Agent", "Task"):
        return False
    from dispatch_tripwire_core import _loop_refusal

    return bool(_loop_refusal(data.get("tool_input") or {}))


def _empty_board(data, root, sid):
    if not _is_dispatch(data):
        return None
    import atlas_todo  # 17 ms: only a dispatch pays for it

    # HOME, ~/Downloads and bare temp roots refuse board writes (atlas_todo._state_root_ok): `set` there is a
    # silent no-op, so asking for a board would deny every dispatch with no way to comply.
    if not atlas_todo._state_root_ok(atlas_todo._resolve_base(root)):
        return None
    if atlas_todo.counts(atlas_todo.load(root), sid)["needed"]:
        return None
    import atlas_phase

    with contextlib.suppress(Exception):  # a failed copy asks for the board as before; it must not open the gate
        if atlas_phase.mirror_plan(root, sid):  # the plan is already in the ledger: show it, do not ask for it twice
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
        return _deny(atlas_phase.deny_tampered(sid))
    if status == "lost":  # judged as research until the owner's next message re-creates the ledger
        doc = {"class": "implement", "path": atlas_phase._path_for("implement"), "phase": "research", "session": str(sid),
               "phases": {}, "evidence": {}, "check": None, "grants": [], "waivers": []}
    new_task = ""
    if status == "ok" and atlas_phase.waits_for_next_task(doc):
        import phase_gate

        if phase_gate.reopen_for_next_task(data, root, sid):
            doc = atlas_phase.load(root, sid)
            new_task = "The last task is done and this is a new one, so the ledger started again. "
    if status == "ok" and "implement" not in doc.get("path", ()):
        doc = atlas_phase.hook_widen(root, sid)  # only a session nobody classified gets the path back
    if status == "ok":
        doc = atlas_phase.open_build(root, sid, doc)
    cur = doc["phase"]
    if "implement" not in doc.get("path", ()):  # a path with no `implement` phase can never edit product code
        return _deny(f"editing product code ({path}) needs an `implement` phase, but a `{doc.get('class')}` session has none "
                     f"(path: {'>'.join(doc.get('path', ()))}). Supply it: `atlas_phase.py reclass --class implement` "
                     "if the work edits code; docs/ and .atlas/ edits stay allowed." + _status_hint(sid))
    import phase_gate

    # A failing test has to be written before it can fail, so a test file opens one step earlier than the code.
    is_test = phase_gate._TEST_FILE.search(os.path.relpath(path, root)) and "test" in doc["path"]
    need, what = ("test", "a test") if is_test else ("implement", "product code")
    if atlas_phase.phase_index(doc, cur) >= atlas_phase.phase_index(doc, need):
        return None
    if status == "ok":
        doc = phase_gate.catch_up(data, root, sid, need) or doc
        cur = doc["phase"]
        if atlas_phase.phase_index(doc, cur) >= atlas_phase.phase_index(doc, need):
            return None
    return _deny(new_task + f"editing {what} ({path}) needs ledger phase `{need}`; at `{cur}`. "
                 f"{atlas_phase.supply_text(atlas_phase.outstanding(root, doc, need))} "
                 "Then send the edit again (or the seat spawn)." + _status_hint(sid))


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
    if "agent_id" in data or "agent_type" in data:
        return _tamper(data, sid)  # a subagent is otherwise never gated
    high = status == "ok" and _effort_is_high(data)
    if high:  # recorded from the real call, allowed or denied
        atlas_phase.hook_raise_high(root, sid)
    if _sent_back_to_the_loop(data):
        return _tamper(data, sid)
    out = (_tamper(data, sid) or _empty_board(data, root, sid)
           or _seat_gate(data, root, sid, doc) or _product_edit(data, root, sid, doc, status))
    if out is None and high and atlas_phase.hook_high_needs_owner(root, sid):
        out = _deny("this high-effort dispatch comes after validate passed without the owner: ask the owner; "
                    "any plain go-ahead reply counts (or `validate: approve`). Then re-send.")
    roles = _spawn_roles(data)[0] if out is None and status == "ok" else []
    if roles:
        atlas_phase.hook_note_dispatch(root, sid, roles)
    return out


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
