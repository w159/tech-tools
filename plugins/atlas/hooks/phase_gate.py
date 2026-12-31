#!/usr/bin/env python3
"""Phase gate event routing (spec docs/plans/2026-12-21_phase-gates.md sections 4, 5, 6; stage S2).

One hook module, four events, run in-process by event_dispatch.py:
  PreToolUse          -> phase_gate_pre.handle(data) (S4 writes it; a missing module allows)
  PostToolUse         -> read counting, and the green capture of the named check
  PostToolUseFailure  -> the red capture (a failing Bash call fires this event, never PostToolUse)
  UserPromptSubmit    -> on_user_prompt(): ledger creation, owner approvals and waivers

Every path fails open: any exception is logged through atlas_hook_guard.fault and the call is
allowed. Skipped (allow, no write) when ATLAS_PHASE_GATE is off, the session is a worker, the
payload comes from a subagent (agent_id / agent_type), or no ledger exists.

Under omp the same code runs: omp/phase-bridge.ts sends the payloads in Claude Code's shape, UserPromptSubmit
comes here directly (main), and `session_file` (omp's own session file) stands in for the transcript.

Only the lead's own run is captured (live, or from its own transcript): a seat's run lives in its own session. A bad-signature
ledger is never re-signed or extended. Stdlib only.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(os.path.dirname(HERE), "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import atlas_env  # noqa: E402
atlas_env.apply_store_env()
import atlas_hook_guard  # noqa: E402

NAME = "phase_gate"
_PHASES = "research|theory|test|validate|implement|verify|docs"
_APPROVE = re.compile(r"^\s*validate:\s*approve\b(.*)$", re.I)
_WAIVE = re.compile(r"^\s*atlas waive (%s):\s*(\S.{9,})$" % _PHASES, re.I)
# A plain go-ahead in the owner's own words ("yes", "proceed", "please fix it") is a grant.
_GO_WORDS = ("(?:yes|y|ok|okay|go ahead|go|proceed|continue|do it|approved|approve|sounds good|ship it|"
             "implement|fix it|make it so|lgtm)")
_GO_START = re.compile(_GO_WORDS + r"(?![\w'-])", re.I)
_GO_ONLY = re.compile(_GO_WORDS + r"(?:[\s,]+(?:please|thanks))?", re.I)
# A later sentence that opens by taking a bare "yes" back. "don't push" only limits it (see refused_verbs, read by owner_answer.py).
_TAKEBACK = re.compile(r"(?:^|[.!?;\n])\s*(?:(?:but|actually|no,?)\s+)?(?:(?:don'?t|do not|wait|stop|hold|not yet)\b"
                       r"(?!\s+(?:commit|push|open|create|merge)\b)"
                       r"|(?:no|never ?mind|scratch (?:that|this)|cancel(?: (?:that|this|it))?|forget (?:that|it))"
                       r"(?=\s*(?:[.!?;,\n]|$)))", re.I)
_REFUSAL = re.compile(r"\b(?:no|not|never|don'?t|do not|without|hold off on)\b([^.!?;:\n]*)", re.I)
_REFUSABLE = re.compile(r"\b(commit|push|pr\b|pull request)", re.I)
_GO_INSTRUCTION = re.compile(r"(?:[,.;:!]\s*|\b(?:please|then|and|now|just|so|you (?:can|may|should))\s+)"
                             r"(?:proceed|go ahead|implement|fix)\b", re.I)
_NEGATION = re.compile(r"\b(?:no|not|never|don'?t|can'?t|cannot|won'?t|stop|wait|hold)\b", re.I)
# A prompt that asks for information, even when it opens with "ok" or "go": never a go-ahead.
_ASKING = re.compile(r"\b(?:explain\w*|describe|tell (?:me|us)|show (?:me|us)|nothing)\b|\bgo (?:through|over)\b"
                     r"|^(?:yes|ok|okay)\W+(?:so\s+)?(?:what|why|how|which|who|where|when)\b", re.I)
_READ_TOOLS = re.compile(r"Read|Grep|Glob|mcp__.*(?:ctx_read|ctx_search|ctx_compose|ctx_glob)")
_PASS_WORD = re.compile(r"\b(?:passed|ok|OK)\b")
_CD = re.compile(r"^cd\s+([\w./~@+-]+)\s*&&\s*")
_ENV = re.compile(r"^(?:[A-Za-z_]\w*=[\w./:,@%+=-]*\s+)+")
# `atlas_phase.py name-check --cmd '<check>'` and `record-plan --check` name the check, they do not run it.
_NAMING = re.compile(r"""(atlas_phase\.py[^;&|\n]*?)\s--(?:cmd|check)[= ]+(?:'[^']*'|"[^"]*")""")
_UNRUN = re.compile(r"command not found|No module named|Missing script|Permission denied", re.I)
# Output of a run that started no test (counted runs never reach this): bad option, missing path or node.
_USAGE = re.compile(r"^ERROR: |^usage: |unrecognized arguments|no tests ran|No tests found", re.M)
# Env assignments that cannot change what a runner runs; any other one makes it a different command.
_HARMLESS_ENV = frozenset("CI NO_COLOR FORCE_COLOR PY_COLORS TERM COLUMNS LINES LANG LC_ALL TZ "
                          "PYTHONUNBUFFERED PYTHONDONTWRITEBYTECODE".split())
_SKIP_DIRS = frozenset({"node_modules", "dist", "build", "target", "venv", "__pycache__"})
_TEST_FILE = re.compile(r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]*$|[._-](test|spec)\.\w+$|Tests?\.\w+$")


def _fault(exc, cwd=None):
    atlas_hook_guard.fault(NAME, exc, cwd)


def _skipped():
    """Environment-level skips (spec section 4). Imports are lazy: the common path stays cheap."""
    import atlas_env
    import worker_inbox

    return (
        atlas_env.knob_off("ATLAS_PHASE_GATE")
        or worker_inbox.is_worker_env()
    )


def _sid_root(data):
    sid = data.get("session_id")
    cwd = data.get("cwd")
    return (sid if isinstance(sid, str) and sid else None), (cwd if isinstance(cwd, str) and cwd else os.getcwd())


def _live_ledger(data):
    """(root, sid, doc) for a valid ledger the hook may act on, else None (stat first, so no ledger
    costs one stat; a subagent's own call or a bad signature is never acted on)."""
    if data.get("agent_id") or data.get("agent_type"):
        return None
    sid, root = _sid_root(data)
    if sid is None:
        return None
    import atlas_phase

    if not os.path.exists(atlas_phase.ledger_path(root, sid)):
        return None
    doc = atlas_phase.load(root, sid)
    if not doc or not atlas_phase.verify_sig(doc):
        return None
    return root, sid, doc


def _text(resp):
    """Output text of a tool response: Bash gives {stdout, stderr}, an MCP tool a string or a content list."""
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        parts = [resp.get(k) for k in ("stdout", "stderr", "output", "text")]
        content = resp.get("content")
        if isinstance(content, list):
            parts += [c.get("text") for c in content if isinstance(c, dict)]
        return "\n".join(p for p in parts if isinstance(p, str))
    if isinstance(resp, list):
        return "\n".join(c.get("text") for c in resp if isinstance(c, dict) and isinstance(c.get("text"), str))
    return ""


def _shell_commands(data, root):
    """gate_rerun.shell_commands, with the directory and env omp's bash takes as arguments (`cwd`, `env`) written
    in front of the command, so _canon compares the run that really happened. Claude Code's Bash has neither."""
    import gate_rerun

    inp = data.get("tool_input")
    cmds = gate_rerun.shell_commands(data.get("tool_name") or "", inp)
    if not cmds or data.get("tool_name") != "Bash":
        return cmds
    lead = ""
    where = inp.get("cwd")
    if isinstance(where, str) and where.strip():
        where = os.path.realpath(os.path.join(root, os.path.expanduser(where.strip())))
        if where != os.path.realpath(root):
            lead = "cd %s && " % where
    env = inp.get("env")
    if isinstance(env, dict):
        lead += "".join("%s=%s " % (k, v) for k, v in env.items())
    return [lead + c for c in cmds]


def _canon(cmd, root):
    """(directory, env, command): where the command runs (a leading `cd <dir inside root> &&`), the env
    assignments that can change the run, and the rest without redirects to files. Pipes, `||` and `;` stay,
    so they never match a plain check."""
    import gate_rerun

    where, env, cmd = os.path.realpath(root), (), cmd.strip()
    if "\n" in cmd:
        return where, env, cmd
    m = _CD.match(cmd)
    if m:
        to = os.path.realpath(os.path.join(where, os.path.expanduser(m.group(1))))
        if os.path.isdir(to) and (to == where or to.startswith(where + os.sep)):
            where, cmd = to, cmd[m.end():]
    m = _ENV.match(cmd)
    if m:
        env = tuple(a for a in m.group().split() if a.split("=")[0] not in _HARMLESS_ENV)
        cmd = cmd[m.end():]
    cmd = re.sub(gate_rerun._REDIRECTS + r"\s*$", "", cmd)
    return where, env, re.sub(r"\s+", " ", cmd).strip()


def _matches_check(data, root, check):
    """True when a shell command of this call IS the named check: the same directory, env and command after
    _canon (`|| true` and `; exit 0` still differ, section 11 ruling 4), and it normalizes to an allowlisted
    runner (an echo of the failure text cannot fake it)."""
    if not isinstance(check, dict) or not check.get("key"):
        return False
    import gate_rerun
    from pathlib import Path

    want = _canon(check.get("raw") or check.get("cmd") or "", root)
    for cmd in _shell_commands(data, root):
        got = _canon(cmd, root)
        if got == want and gate_rerun.runnable_part(got[2], Path(root), ran=True):
            return True
    return False


def _mentions_check(data, root, check):
    """True when a shell command of this call contains the named check in any shape. Much looser than
    _matches_check: it only ever drops a harvested red. Naming the check (`name-check --cmd`, `record-plan --check`) is not a run."""
    import gate_rerun

    want = re.sub(r"\s+", " ", _canon(check.get("raw") or check.get("cmd") or "", root)[2])
    return bool(want) and any(
        want in re.sub(r"\s+", " ", _NAMING.sub(r"\1", cmd))
        for cmd in gate_rerun.shell_commands(data.get("tool_name") or "", data.get("tool_input")))


# At `validate` a newer failing run replaces the older one: the reason is about the failure the lead sees now.
_RED_PHASES = ("test", "validate")


def _red(data, root, sid, doc, phases=_RED_PHASES):
    import atlas_lessons
    import atlas_phase
    import atlas_quality

    check = doc.get("check")
    # a check named at implement has no other place to fail: without this the ledger could never leave the phase
    renamed = doc.get("phase") == (check or {}).get("named_at") == "implement" and not check.get("red")
    if (doc.get("phase") not in phases and not renamed) or data.get("is_interrupt"):
        return
    err = data.get("error")
    if not isinstance(err, str) or not _matches_check(data, root, check):
        return
    tuid = data.get("tool_use_id") or ""
    if tuid and tuid == (check.get("red") or {}).get("tool_use_id"):
        return  # the same tool call is never counted twice
    m = atlas_quality._EXIT.match(err.splitlines()[0] if err.strip() else "")
    counts = atlas_quality.parse_counts(err)
    if counts is not None and not counts["failed"] and not counts["passed"]:
        counts = None  # collection or compile error: nothing was counted
    why = ""
    if "Command timed out" in err or not m or int(m.group(1)) < 1:
        why = "it did not end with the command's own `Exit code N`"
    elif int(m.group(1)) in (124, 126, 127) or (counts is None and _UNRUN.search(err)):
        why = "exit %s: the check never ran (timeout, command not found or not permitted)" % m.group(1)
    elif counts is None and (_USAGE.search(err) or (
            int(m.group(1)) in (4, 5) and "pytest" in str(check.get("cmd")))):
        why = "exit %s: it ran no test (usage error or nothing collected)" % m.group(1)
    elif counts is not None and counts["failed"] <= 0:
        why = "it exited nonzero with no failed test"
    if why:
        atlas_phase.hook_note_uncredited(root, sid, why)
        return
    atlas_phase.hook_capture_red(
        root, sid, int(m.group(1)),
        passed=counts["passed"] if counts else 0,
        failed=counts["failed"] if counts else 1,
        failures=_failures(atlas_lessons.parse_failures(err, root)),
        tool_use_id=tuid,
        tail=err,
    )


def _failures(rows):
    """What the ledger keeps of a red run: the first five in full, the rest cut short, so that any test that failed
    can be the reason and the ledger stays small."""
    return rows[:5] + [{"test": r["test"], "text": r["text"][:120]} for r in rows[5:200]]


def _reason_note(root, sid):
    """Right after a failing run: the reason named with the plan does not fit it. Said here and not at the first edit,
    because a lead that has its edits ready gets every one of them refused."""
    import atlas_phase

    doc = atlas_phase.load(root, sid) or {}
    planned = ((doc.get("phases") or {}).get("validate") or {}).get("artifact") or {}
    red = (doc.get("check") or {}).get("red")
    if not red or not planned.get("reason_regex") or planned.get("regex_ok") or atlas_phase._reason_hits(red, planned["reason_regex"]):
        return ""
    return ("[atlas] phase gate: this failing run is recorded, and the reason in your plan does not match it. If it fails for "
            "the reason you meant, say so before the first edit: "
            + atlas_phase._cli("record-validate", sid) + ' --reason-regex "<text of this failure>"')


def _failed(out):
    """True when a run's output counts a failed test (an MCP shell reports no error flag for one)."""
    import atlas_quality

    return bool((atlas_quality.parse_counts(out) or {}).get("failed"))


def _newest_test_edit(root):
    newest = 0.0
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".")]
        for name in files:
            path = os.path.join(base, name)
            if _TEST_FILE.search(os.path.relpath(path, root)):
                with contextlib.suppress(OSError):
                    newest = max(newest, os.path.getmtime(path))
    return newest


def _transcript(data, sid):
    """This session's own transcript as Claude Code records, or () when the payload names none."""
    path = data.get("transcript_path")
    if isinstance(path, str) and os.path.basename(path) == sid + ".jsonl":
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"tool_use"' in line or '"tool_result"' in line:
                    with contextlib.suppress(ValueError):
                        yield json.loads(line)
        return
    path = data.get("session_file")
    if not isinstance(path, str) or not path:
        return
    import omp_transcript

    entries = omp_transcript._load_entries(path)
    if omp_transcript._session_meta(entries)[0] != sid:
        return
    for e in entries:  # omp keeps a nonzero exit in `details`; Claude Code puts it on the first line of the text
        msg = e.get("message")
        details = msg.get("details") if isinstance(msg, dict) else None
        if isinstance(details, dict) and isinstance(details.get("exitCode"), int):
            text = "Exit code %d\n%s" % (details["exitCode"], omp_transcript._flatten_text(msg.get("content")))
            msg["content"] = [{"type": "text", "text": text}]
    conv = omp_transcript._Converter(sid, None, False, None)
    conv.convert(entries)
    yield from conv.records


def _harvest(data):
    """Credit a failing run made before the check was named (or missed live): the latest recorded Bash
    tool_use/tool_result pair of the named check in this session's own transcript, never message text.
    Any later call that contains the check and is not itself a red of it (a pass, a piped or reshaped run,
    a batch) makes that red stale."""
    live = _live_ledger(data)
    if live is None:
        return
    root, sid, doc = live
    check = doc.get("check") or {}
    if doc.get("phase") not in ("theory", *_RED_PHASES) or check.get("red") or not check.get("key"):
        return
    import gate_rerun

    pending, last, stale = {}, None, False
    try:
        for rec in _transcript(data, sid):
            try:
                content = rec["message"]["content"]
            except (KeyError, TypeError):
                continue
            if rec.get("isSidechain") or not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                if rec.get("type") == "assistant" and b.get("type") == "tool_use" and b.get("name") in gate_rerun.SHELL_TOOLS:
                    call = {"tool_name": b["name"], "tool_input": b.get("input")}
                    exact = _matches_check(call, root, check)
                    if exact or _mentions_check(call, root, check):
                        pending[b.get("id")] = (call, exact)
                elif rec.get("type") == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                    call, exact = pending[b["tool_use_id"]]
                    if exact and call["tool_name"] == "Bash" and b.get("is_error"):
                        last, stale = (call, b, gate_rerun._epoch(rec.get("timestamp"))), False
                    elif not (exact and len(gate_rerun.shell_commands(call["tool_name"], call["tool_input"])) == 1
                              and _failed(gate_rerun._result_text(b))):
                        stale, last = stale or last is not None, None  # possibly green
    except OSError:
        return
    if last is None:
        if stale:
            import atlas_phase

            atlas_phase.hook_note_uncredited(root, sid, "a later run of the check may have passed; run the check again")
        return
    call, block, at = last
    if at is not None and doc.get("cycles") and at + 1 < doc.get("created_at", 0):
        return  # the last task's red run
    if at is None or at + 1 <= _newest_test_edit(root):  # transcript stamps may be whole seconds
        import atlas_phase

        atlas_phase.hook_note_uncredited(root, sid, "the last failing run is older than the last test-file edit")
        return
    err = gate_rerun._result_text(block)
    _red({**call, "error": err, "tool_use_id": block["tool_use_id"]}, root, sid, doc, ("theory", *_RED_PHASES))


def catch_up(data, root, sid, need, no_code=False):
    """Move the ledger toward `need` as far as its artifacts allow (atlas_phase.settle) and return it. A red run
    made before the plan named it is credited from this session's transcript on the way, as around an
    atlas_phase.py call. `no_code` is the Stop hook's word, see atlas_phase.settle."""
    import atlas_phase

    doc = atlas_phase.settle(root, sid, need, no_code)
    if doc and doc["phase"] in ("theory", *_RED_PHASES) and not (doc.get("check") or {}).get("red"):
        _harvest(data)
        doc = atlas_phase.settle(root, sid, need, no_code)
    return doc


_RECORDS_PLAN = re.compile(r"\b(?:record-plan|record-theory|record-stages|name-check)\b")


def reopen_for_next_task(data, root, sid):
    """Start the ledger again when this session's last task is done and the owner has asked for something since.
    Called where the new task first changes code or records its plan. True when it did."""
    import atlas_phase

    if data.get("agent_id") or data.get("agent_type") or not atlas_phase.waits_for_next_task(atlas_phase.load_checked(root, sid)[0]):
        return False
    atlas_phase.hook_reopen(root, sid)
    return True


def _runs_phase_cli(data):
    inp = data.get("tool_input")
    return isinstance(inp, dict) and "atlas_phase.py" in str(inp.get("command") or "")


def _green(data, root, sid, doc):
    import atlas_phase
    import atlas_quality

    check = doc.get("check") or {}
    red = check.get("red")
    if doc.get("phase") not in ("implement", "verify") or not red:
        return
    tuid = data.get("tool_use_id") or ""
    if tuid and tuid == (check.get("green") or {}).get("tool_use_id"):
        return
    if not _matches_check(data, root, check):
        return
    out = _text(data.get("tool_response"))
    counts = atlas_quality.parse_counts(out)
    if counts is not None:
        if counts["failed"] != 0 or counts["passed"] < 1:
            return
    elif not _PASS_WORD.search(out):
        return
    # Order is the ledger's: a red is in the doc only if it was written before this call, so no clock
    # compare (whole seconds dropped a green in the same second). The red's own call is never a green.
    if tuid and tuid == red.get("tool_use_id"):
        return
    atlas_phase.hook_capture_green(
        root, sid, 0,
        passed=counts["passed"] if counts else 0, failed=0, tool_use_id=tuid,
    )


def _verifier_finding_id(data):
    """The finding id when this PostToolUse is an atlas:verifier subagent's own successful run of
    `python3 .../atlas_finding.py ... --status verified` (optionally inside `lean-ctx -c '...'`), else None.
    agent_id and agent_type are written by the host, so the lead cannot claim them; one command of the
    line must BE the script run (an echo or a python -c that mentions it does not match). The credit counts
    only with a signed row of that id (atlas_phase._verified_finding)."""
    import shlex

    import bash_advisor
    import gate_rerun

    if not data.get("agent_id") or data.get("agent_type") != "atlas:verifier":
        return None
    segments = []
    for cmd in gate_rerun.shell_commands(data.get("tool_name") or "", data.get("tool_input")):
        try:
            argv = shlex.split(cmd)
        except ValueError:
            continue
        if len(argv) == 3 and os.path.basename(argv[0]) == "lean-ctx" and argv[1] == "-c":
            cmd = argv[2]
        segments.extend(bash_advisor._command_segments(cmd))
    for argv in segments:
        if len(argv) < 2 or not os.path.basename(argv[0]).startswith("python") or os.path.basename(argv[1]) != "atlas_finding.py":
            continue
        flags = {}
        for i, a in enumerate(argv[2:], 2):
            if a.startswith("--") and "=" in a:
                flags[a.split("=", 1)[0]] = a.split("=", 1)[1]
            elif a.startswith("--") and i + 1 < len(argv):
                flags[a] = argv[i + 1]
        if flags.get("--status") == "verified" and flags.get("--id"):
            return flags["--id"]
    return None


def _note_verifier(data, event):
    """A subagent's payload never reaches the lead's own capture (_live_ledger), so this reads the lead's
    session ledger directly and only ever adds a `verified` entry."""
    fid = _verifier_finding_id(data) if event == "PostToolUse" else None
    sid, root = _sid_root(data)
    if fid is None or sid is None:
        return
    import atlas_phase

    doc = atlas_phase.load(root, sid)
    if doc and atlas_phase.verify_sig(doc):
        atlas_phase.hook_note_verified(root, sid, fid, data["agent_id"], data.get("tool_use_id") or "")


def _shows_a_file(data):
    """True when a shell call prints a file that it names (`cat a.py`, also inside a loop). Text piped in is no file."""
    import bash_advisor
    import gate_rerun

    for cmd in gate_rerun.shell_commands(data.get("tool_name") or "", data.get("tool_input")):
        for argv in bash_advisor._command_segments(cmd):
            argv = argv[1:] if argv[0] == "do" else argv
            cut = next((i for i, a in enumerate(argv) if a and set(a) <= set("<>")), len(argv))
            name, args = os.path.basename(argv[0]) if argv else "", argv[1:cut]
            files = [a for a in args if not re.fullmatch(r"-.*|\+?\d+", a)]
            if name == "sed":
                if "-n" not in args or any(a.startswith(("-i", "--in-place")) for a in args):
                    continue
                files = files[1:]  # the first is sed's own script
            if files and name in ("cat", "head", "tail", "nl", "bat", "sed"):
                return True
    return False


def _post(data, event):
    _note_verifier(data, event)
    live = _live_ledger(data)
    if live is None:
        return
    root, sid, doc = live
    tool = data.get("tool_name") or ""
    if event == "PostToolUseFailure":
        before = (doc.get("check") or {}).get("red")
        _red(data, root, sid, doc)
        import atlas_phase

        if ((atlas_phase.load(root, sid) or {}).get("check") or {}).get("red") != before and (note := _reason_note(root, sid)):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}}))
        return
    import atlas_phase

    if re.fullmatch(_READ_TOOLS, tool) or _shows_a_file(data):
        atlas_phase.hook_note_read(root, sid)
    _green(data, root, sid, doc)
    if _runs_phase_cli(data):  # name-check just ran
        _harvest(data)
        now = atlas_phase.load(root, sid) or {}
        if (now.get("check") or {}).get("red") and not (doc.get("check") or {}).get("red"):
            # the call's own output was printed before this credit and still asks for a red run
            now = catch_up(data, root, sid, "implement") or now
            miss = [m for m, _ in atlas_phase.outstanding(root, now, "implement")]  # atlas's own words, no command text
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext":
                  "[atlas] phase gate: your earlier failing run of the check is credited; do not run it again. "
                  + ("Still missing before the first edit: " + "; ".join(miss) if miss else "The first edit is open.")}}))


def _pre(data):
    # Unlike capture, the gate must judge a tampered or lost ledger (deny / research), so only "absent"
    # (never gated) skips here; phase_gate_pre.handle owns the off switch, worker and crash skips, and
    # holds a subagent to the key and ledger tamper rules only.
    sid, root = _sid_root(data)
    if sid is None:
        return None
    import atlas_phase

    status = atlas_phase.load_checked(root, sid)[1]
    try:
        if status == "ok" and data.get("recall_route") is False:  # omp names its live tools: there is no claude-mem search to ask for
            atlas_phase.hook_note_no_recall(sid)
        if _runs_phase_cli(data):  # before `advance` reads the ledger
            if status == "ok" and _RECORDS_PLAN.search(str((data.get("tool_input") or {}).get("command") or "")):
                reopen_for_next_task(data, root, sid)
            _harvest(data)
    except Exception as exc:  # noqa: BLE001 -- a capture bug must not skip the gate below
        _fault(exc)
    try:
        import phase_gate_pre
    except ModuleNotFoundError as exc:
        if exc.name == "phase_gate_pre":  # S4 has not landed: allow
            return None
        raise
    if status == "absent":
        # no ledger: only a command naming the key or the seen-marker, or an rm/mv of $ATLAS_HOME, still
        # reaches the gate (its tamper check)
        cmd = str((data.get("tool_input") or {}).get("command") or "")
        if not (any(n in json.dumps(data.get("tool_input") or {}) for n in ("phase.key", "phase-seen"))
                or phase_gate_pre._kills_home(phase_gate_pre._tool(data), cmd)):
            return None
    return phase_gate_pre.handle(data)


def _join(*parts):
    return " ".join(p for p in parts if p)
def _reset_ledger(root, sid, status):
    """Owner's next prompt after the ledger was edited, emptied, corrupted or deleted: hook_init re-creates
    it at research with a `reset` record; this adds the old file's sha256 and time to that record."""
    import atlas_phase
    path = atlas_phase.ledger_path(root, sid)
    old_sha, old_time = "", 0
    try:
        with open(path, "rb") as f:
            old_sha = hashlib.sha256(f.read()).hexdigest()
        old_time = int(os.path.getmtime(path))
    except OSError:
        pass  # lost: nothing on disk to keep
    with contextlib.suppress(OSError):  # a forged empty or short key: the owner's prompt replaces it
        if os.path.getsize(atlas_phase._key_path()) < atlas_phase.KEY_MIN_BYTES:
            os.remove(atlas_phase._key_path())
    atlas_phase.hook_init(root, sid)

    def keep(doc):
        doc["resets"][-1].update(old_sha256=old_sha, old_time=old_time)
    atlas_phase.update(root, sid, keep)
    return "[atlas] phase gate: the phase ledger was %s (old sha256 %s); it was reset to research (reset recorded)." % (
        "deleted" if status == "lost" else "edited, emptied or corrupt", old_sha[:12] or "none")
def _typed(prompt):
    """The owner's own words: code fences and quoted lines removed, apostrophes straightened."""
    text = re.sub(r"```.*?(?:```|\Z)", "", prompt, flags=re.S).strip()
    text = "\n".join(ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith(">"))
    return text.replace("\u2019", "'")  # phones and editors type a curly apostrophe in don't


def is_go_ahead(prompt):
    """True when the owner's prompt is an instruction to proceed. A first sentence that is only a go word
    grants unless a later sentence starts by taking it back. Otherwise only the first line is judged, so a
    pasted log below it cannot grant, and a question or a negation never does."""
    typed = re.sub(r"^option \d+:\s*", "", _typed(prompt), flags=re.I)  # an answer button names its option first
    if not typed or typed.endswith("?"):
        return False
    first = typed.splitlines()[0]
    head = re.split(r"[.!;:]", first, maxsplit=1)[0]
    if _GO_ONLY.fullmatch(head.strip(" ,")):
        return not _TAKEBACK.search(typed[len(head):])
    if first.endswith("?") or _NEGATION.search(first) or _ASKING.search(first):
        return False
    return bool(_GO_START.match(first) or _GO_INSTRUCTION.search(first))


def refused_verbs(prompt):
    """The git actions ("commit", "push", "pr") the owner's words say not to do."""
    return sorted({"pr" if v.lower() == "pull request" else v.lower()
                   for clause in _REFUSAL.findall(_typed(prompt)) for v in _REFUSABLE.findall(clause)})


def on_user_prompt(data, prompt):
    """UserPromptSubmit: create the ledger if absent, record an owner approval or waiver found on the
    first non-empty line of the owner's own prompt. Returns an additionalContext line or None. Never
    raises. Called from prompt_optimizer_core.main() after its harness-event return, and re-checked
    here because tests and other callers reach it directly."""
    cwd = data.get("cwd") if isinstance(data, dict) else None
    try:
        if _skipped() or not isinstance(prompt, str) or not prompt.strip():
            return None
        sid, root = _sid_root(data)
        if sid is None:
            return None
        import prompt_optimizer_core

        if prompt_optimizer_core._is_harness_event(prompt):
            return None
        import atlas_phase

        if data.get("agent_id") or data.get("agent_type"):
            return None  # a subagent's prompt is never the owner's: no ledger, grant or waiver from it
        _doc, status = atlas_phase.load_checked(root, sid)
        if status == "absent":
            import atlas_scope

            if not atlas_scope.gates_armed(root):  # scratch or no project: no gate arms here, and no .atlas/ is left
                return None
        notice = _reset_ledger(root, sid, status) if status in ("tampered", "lost") else None
        doc = atlas_phase.hook_init(root, sid)
        if doc.get("defaulted") and doc.get("effort") == "high":  # an older version's default, not a classification
            atlas_phase.update(root, sid, lambda d: d.update(effort="medium"))
        if doc.get("phase") == "done":
            atlas_phase.hook_next_prompt(root, sid)
        first = next((ln for ln in prompt.splitlines() if ln.strip()), "").rstrip()
        if first.lstrip().startswith("/") or prompt_optimizer_core.is_loop_prompt(prompt):
            return notice
        sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        explicit = _APPROVE.match(first)
        go = bool(explicit) or (not _WAIVE.match(first) and is_go_ahead(prompt))
        if go:
            doc = atlas_phase.hook_grant(root, sid, "go_ahead", "", sha)
        if explicit or (go and doc.get("phase") == "validate"):
            doc = atlas_phase.hook_grant(root, sid, "approve", "validate", sha)
            return _join(notice, "[atlas] phase gate: recorded owner approval for validate (seq %s)" % doc.get("seq"))
        m = _WAIVE.match(first)
        if m:
            phase, reason = m.group(1).lower(), m.group(2).strip()
            doc = atlas_phase.hook_waive(root, sid, phase, reason, sha)
            return _join(notice, "[atlas] phase gate: recorded owner waiver of %s (seq %s)" % (phase, doc.get("seq")))
        return notice
    except Exception as exc:  # noqa: BLE001 -- fail open
        _fault(exc, cwd)
    return None


def _omp_first_prompt(data):
    """omp runs the prompt hook before it hands over the owner's message, so on the first prompt the ledger
    on_user_prompt is about to create is not there yet: the same tuple for it, or None."""
    import atlas_phase
    import atlas_scope

    sid, root = _sid_root(data)
    if os.environ.get("ATLAS_HARNESS") != "omp" or not sid or atlas_phase.load_checked(root, sid)[1] != "absent" \
            or not atlas_scope.gates_armed(root):
        return None
    return root, sid, {"phase": "research"}


def plan_hint(data, nudge):
    """For a prompt just routed to a class that edits code: the one call that opens the first edit, so the
    lead does not learn it from a refused edit. "" when there is no ledger or the plan is recorded."""
    m = re.search(r"\bRoute ([a-z-]+)/([a-z]+)", nudge or "")
    if not m or _skipped():
        return ""
    import atlas_loop
    import atlas_phase
    import atlas_scope

    live = _live_ledger(data) or _omp_first_prompt(data)
    if live is None:
        return ""
    root, sid, doc = live
    high = ""
    if m.group(2) == "high" and "implement" in atlas_phase._path_for(m.group(1)) and not atlas_loop.team_mode():
        # In team mode the high-effort dispatch itself raises the run; the main loop has none before its edits.
        if not os.path.exists(atlas_phase.ledger_path(root, sid)):  # omp's first prompt
            atlas_phase.hook_init(root, sid)
        atlas_phase.hook_raise_high(root, sid)
        high = " This is high-effort work: show the owner the plan and get one go-ahead before the first edit."
    new_task = atlas_phase.waits_for_next_task(doc)
    if "implement" not in atlas_phase._path_for(m.group(1)) or not new_task and (
            doc.get("phase") not in ("research", "theory") or (doc.get("check") or {}).get("cmd")):
        return ""
    if doc.get("new_product", not doc.get("seq") and not atlas_scope.has_source(root)):  # no seq: omp's first prompt, no ledger yet
        return "[atlas] " + atlas_phase.BUILD_NOTE + high
    return ("[atlas] phase gate: before the first code edit or edit seat, read the code, run the failing check alone "
            "in Bash, then record the plan in one call: " + atlas_phase._plan_cmd(sid, root)
            + ". The phases then move by themselves; `advance` calls are not needed." + high)


def main():
    try:
        data = json.loads(sys.stdin.read() or "{}", strict=False)
        if not isinstance(data, dict) or _skipped():
            return 0
        event = data.get("hook_event_name")
        if event == "UserPromptSubmit":  # omp only: Claude Code reaches on_user_prompt through prompt_optimizer
            note = on_user_prompt(data, data.get("prompt"))
            if note:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}}))
        elif event == "PreToolUse":
            out = _pre(data)
            if out:
                print(json.dumps(out))
        elif event in ("PostToolUse", "PostToolUseFailure"):
            _post(data, event)
    except Exception as exc:  # noqa: BLE001 -- fail open
        _fault(exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
