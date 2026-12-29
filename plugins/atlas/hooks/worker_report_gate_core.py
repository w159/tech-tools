#!/usr/bin/env python3
"""SubagentStop gate: block an atlas:* subagent whose report is not the
fixed report container (contracts/worker-protocol.json) or whose container is
objectively empty or false.

The report is the subagent's final message, unless it delivered one through
the SubagentHandback tool: then `last_assistant_message` holds only closing
text and the report is that call's `tool_input.message` (Claude Code hooks
docs, SubagentStop input). A PostToolUse hook matched on SubagentHandback
runs this same entry, which stores the message per agent_id; SubagentStop
reads it first.

Guarantees, each pinned by a unit test in test_worker_report_gate.py:
- a valid report produces empty stdout and exit 0 (test_compliant_is_silent);
- stop_hook_active never triggers a second block (test_stop_hook_active_silent);
- at most one block per agent_id (test_second_time_same_agent_silent);
- the block reason is a one-line format correction followed by the container
  template (test_block_reason_is_one_line_format_correction);
- beyond the labels, cheap objective checks run (STEPS is `<done>/<total>` with
  done <= total; a DONE report carries a numbered `command -> output` EVIDENCE
  line; a DONE report from a writing agent names FILES_CHANGED paths that exist
  or show up in `git status`) - test_nonsense_done_blocks and friends;
- every error fails open and leaves an atlas_faults row (test_malformed_stdin_silent)."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import atlas_env  # noqa: E402

PROTOCOL = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "contracts",
    "worker-protocol.json",
)

# Agents that change files: their DONE report's FILES_CHANGED is checked against the tree.
WRITERS = ("atlas:implementer", "atlas:docs-curator", "atlas:runner")
# A verifier changes nothing: with one of these verdicts, a failing run in its evidence is what it was sent to find.
JUDGES = ("atlas:verifier",)
FOUND_RE = re.compile(r"\W*(?:verdict\W+(?:is\W+)?)?(?:rejected|needs-evidence)\b", re.I)

STEPS_RE = re.compile(r"\s*(\d+)\s*/\s*(\d+)\b")
NUMBERED_RE = re.compile(r"^\s*\d+[.)]\s*(.*)$")
ARROW_RE = re.compile(r"->|\u2192|=>")
ANNOTATION_RE = re.compile(r"\s*\(([^)]*)\)\s*$")
GLOB_CHARS = set("*?{}[]")
# Annotations that say the entry is intentionally not a surviving file.
# A non-zero failure count in the evidence contradicts a DONE report ("5 failed", "2 errors").
FAILING_RE = re.compile(r"(?<![\d.])[1-9]\d*\s+(?:failed|failures?|errors?)\b", re.I)
# Bare failure markers (`FAILED`, `Error: ...`); case-sensitive so prose like "errors-free" is not one.
FAILING_WORD_RE = re.compile(r"\bFAILED\b|\bError:")
# Phrases that mention failures but report them as resolved or absent.
RESOLVED_RE = re.compile(
    r"\d+\s+(?:failed|failures?|errors?)\s*\([^)]*\b0\s+remaining\b[^)]*\)"
    r"|\b(?:no|0)\s+(?:failed|failures?|errors?)\b"
    r"|\berrors?-free\b",
    re.I,
)


def has_failing(text):
    """True when evidence text reports an unresolved failure."""
    text = RESOLVED_RE.sub(" ", text)
    return bool(FAILING_RE.search(text) or FAILING_WORD_RE.search(text))


GONE_RE = re.compile(r"delet|remov|throwaway|scratch|temp|not committed", re.I)


def _gate_dir():
    return os.environ.get("ATLAS_REPORT_GATE_DIR") or os.path.join(
        tempfile.gettempdir(), "atlas-report-gate"
    )


def _handback_path(agent_id):
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(agent_id))
    return os.path.join(_gate_dir(), "handback", name)


def store_handback(p):
    """PostToolUse on SubagentHandback: keep `tool_input.message` for this
    agent's SubagentStop. A later handback by the same agent replaces it."""
    agent_id = p.get("agent_id")
    msg = (p.get("tool_input") or {}).get("message")
    if not agent_id or not isinstance(msg, str):
        return
    path = _handback_path(agent_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(msg)
    os.replace(tmp, path)


def handback_report(p):
    """The report this agent delivered through SubagentHandback, or None."""
    agent_id = p.get("agent_id")
    if not agent_id:
        return None
    try:
        with open(_handback_path(agent_id), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def drop_handback(p):
    if p.get("agent_id"):
        try:
            os.remove(_handback_path(p["agent_id"]))
        except OSError:
            pass


def marker_claimed(agent_id):
    """True when this call created the marker (first block for agent_id)."""
    d = _gate_dir()
    os.makedirs(d, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(agent_id))
    try:
        fd = os.open(os.path.join(d, name), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    os.close(fd)
    return True


def sections(lines, fields):
    """label -> text after the label, continuation lines included, up to the next label."""
    out, cur = {}, None
    for ln in lines:
        m = re.match(r"(" + "|".join(map(re.escape, fields)) + r")\s*:\s*(.*)$", ln)
        if m:
            cur = m.group(1)
            out.setdefault(cur, [])
            out[cur].append(m.group(2))
        elif cur is not None:
            out[cur].append(ln)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def evidence_ok(text):
    """True when some numbered item has a command part and an output part:
    `cmd -> output` on one line, or an item that continues on a following line."""
    items, cur = [], None
    for ln in text.splitlines():
        m = NUMBERED_RE.match(ln)
        if m:
            cur = [m.group(1)]
            items.append(cur)
        elif cur is not None and ln.strip():
            cur.append(ln.strip())
    for item in items:
        if len(item) > 1 and item[0].strip():
            return True
        parts = ARROW_RE.split(item[0], maxsplit=1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            return True
    return False


def git_changed(cwd):
    """Absolute paths `git status` reports (renames: both sides); empty when git is unavailable."""
    try:
        top = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
        raw = subprocess.run(
            ["git", "-C", cwd, "status", "--porcelain", "-z", "--untracked-files=all"],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    changed, entries, i = set(), raw.split("\0"), 0
    while i < len(entries):
        e = entries[i]
        if len(e) > 3:
            changed.add(os.path.join(top, e[3:]))
            if e[0] in "RC" or e[1] in "RC":
                i += 1
                if i < len(entries) and entries[i]:
                    changed.add(os.path.join(top, entries[i]))
        i += 1
    return changed


def missing_files(value, cwd):
    """FILES_CHANGED entries that name a plain path which neither exists nor is in git status."""
    if not cwd or not os.path.isdir(cwd) or value.strip().lower() in ("", "none"):
        return []
    missing = []
    for raw in re.split(
        r"\n|;(?![^()]*\))", value
    ):  # `;` inside an annotation does not split
        entry = raw.strip().strip("`")
        entry = re.sub(r"^[-*]\s+", "", entry)
        m = ANNOTATION_RE.search(entry)
        if m and GONE_RE.search(m.group(1)):
            continue
        entry = ANNOTATION_RE.sub("", entry).strip().strip("`")
        if not entry or entry.lower() == "none" or GLOB_CHARS & set(entry):
            continue
        if re.match(
            r"[A-Za-z][A-Za-z0-9+.-]*://", entry
        ):  # local://, agent:// are not tree paths
            continue
        path = entry if os.path.isabs(entry) else os.path.join(cwd, entry)
        if not os.path.exists(path):
            missing.append((entry, path))
    if not missing:
        return []
    changed = git_changed(cwd)
    return [e for e, p in missing if os.path.normpath(p) not in changed]


def check_report(msg, agent_type, cwd, report):
    """Problems with a final message: container shape first, then the objective checks."""
    fields = report["textFields"]
    lines = msg.splitlines()
    first = next((ln for ln in lines if ln.strip()), "")
    problems = []
    if not re.match(report["firstLinePattern"], first):
        problems.append("the first non-empty line is not `STATUS: DONE|PARTIAL|FAILED|BLOCKED`")
    missing = [
        x
        for x in fields
        if not any(re.match(re.escape(x) + r"\s*:", ln) for ln in lines)
    ]
    if missing:
        problems.append("missing labels: " + ", ".join(missing))
    if problems:
        return problems
    sec = sections(lines, fields)
    m = STEPS_RE.match(sec.get("STEPS", ""))
    if not m:
        problems.append("STEPS is not `<done>/<total>`")
    elif int(m.group(1)) > int(m.group(2)):
        problems.append("STEPS done exceeds total")
    if first.split(":", 1)[1].strip() == "DONE":
        if not evidence_ok(sec.get("EVIDENCE", "")):
            problems.append(
                "a DONE report needs at least one numbered EVIDENCE line with a command and its real output (`1. <command> -> <output>`)"
            )
        found = agent_type in JUDGES and FOUND_RE.match(sec.get("DELIVERABLE", ""))
        if not found and has_failing(last_evidence_row(sec.get("EVIDENCE", ""))):
            problems.append(
                "a DONE report's EVIDENCE shows failing results; report FAILED or fix and re-run"
            )
        if agent_type in WRITERS:
            gone = missing_files(sec.get("FILES_CHANGED", ""), cwd)
            if gone:
                problems.append(
                    "FILES_CHANGED names paths that do not exist and are not in git status: "
                    + ", ".join(gone[:3])
                )
    return problems


def last_evidence_row(text):
    """The final numbered EVIDENCE item (continuations included): the end state, not a TDD red phase."""
    rows = []
    for ln in text.splitlines():
        if NUMBERED_RE.match(ln):
            rows.append([ln])
        elif rows:
            rows[-1].append(ln)
    return "\n".join(rows[-1]) if rows else text


def _block(atlas_todo, root, pick, why):
    atlas_todo.set_status(
        root,
        pick["id"],
        "blocked",
        evidence=("worker finished without a valid report: " + why)[:300],
    )


def close_board_item(atlas_todo, root, who, msg, report):
    """Settle the member's open dispatch todo: a valid report completes it (DONE, with the first
    EVIDENCE item) or marks it blocked (PARTIAL/BLOCKED/FAILED); no valid report blocks it with the reason
    so unfinished work stays visible."""
    # The dispatch prompt's `BOARD ITEM: <id>` (recorded on the member at PostToolUse) is the
    # authoritative join: a lead-supplied CHANNEL: prompt skips the owned dispatch todo, so an
    # owner-only match missed those items. Owner match stays as the fallback.
    bid = atlas_todo.member_board_item(root, who)
    items = [
        i
        for i in atlas_todo.load(root).get("items", [])
        if i.get("status") != "completed" and not i.get("archived")
    ]
    pick = next((i for i in items if bid and i.get("id") == bid), None) or next(
        (i for i in reversed(items) if i.get("owner") == who), None
    )
    if not pick:
        return
    if not (msg and report):
        why = "no final report"
        if msg and msg.strip():
            with open(PROTOCOL, encoding="utf-8") as f:
                why = (
                    "; ".join(check_report(msg, "atlas:", None, json.load(f)["report"]))
                    or why
                )
        _block(atlas_todo, root, pick, why)
        return
    lines = msg.splitlines()
    first = next((ln for ln in lines if ln.strip()), "")
    status = first.split(":", 1)[-1].strip()
    ev = sections(lines, report["textFields"]).get("EVIDENCE", "")
    ev = next((ln.strip() for ln in ev.splitlines() if NUMBERED_RE.match(ln)), "")[:300]
    atlas_todo.set_status(
        root,
        pick["id"],
        "completed" if status == "DONE" else "blocked",
        evidence=ev,
    )


def reap_member(atlas_todo, root, who, msg=None, report=None, settle_board=True):
    """Shared by the Claude SubagentStop hook and omp's `member-finish`: settle the board
    item (report, else archived), mark the member finished, drop it from its channels."""
    if settle_board:
        close_board_item(atlas_todo, root, who, msg, report)
    atlas_todo.mark_finished(root, who, 0)
    for ch in list(atlas_todo._reg_read(root)["channels"]):
        atlas_todo.leave(root, ch, who)


def _member_from_meta(atlas_todo, worker_inbox, root, p):
    """SubagentStop carries `agent_transcript_path`; Claude Code writes `agent-<id>.meta.json`
    beside it with the dispatch's `toolUseId` (recorded on the member at PreToolUse) and `name`.
    Works when the launch result gave no agentId to map. None when absent or unknown."""
    path = p.get("agent_transcript_path")
    if not isinstance(path, str) or not path.endswith(".jsonl"):
        return None
    try:
        with open(path[: -len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
            meta = json.load(f)
        tuid, name = str(meta.get("toolUseId") or ""), str(meta.get("name") or "")
    except (OSError, ValueError, AttributeError):
        return None
    return atlas_todo.member_for_tool_use_id(root, tuid) or worker_inbox._member_for(
        atlas_todo, root, name
    )


def _first_ambiguity(atlas_todo, root, cands):
    """True once per team: flags every channel holding a candidate, so the other stops of the
    same wave (each its own hook process) record nothing more."""

    def fn(reg):
        fresh = False
        for c in reg["channels"].values():
            if any(m["name"] in cands for m in c["members"]):
                fresh = fresh or not c.get("ambiguous_stop")
                c["ambiguous_stop"] = True
        return fresh

    return atlas_todo._reg_update(root, fn, atlas_todo.CHANNEL_LOCK_TIMEOUT_S)


def finish_member(p, msg=None, report=None, settle_board=True):
    """Mark the stopping agent's channel member finished and drop it from its channel,
    so channels.json stops accumulating. Fail-open. The payload carries no member name
    for Claude Task subagents, only omp's `agent_name`; the id mapping, the transcript
    meta sidecar and agent_id are tried before the agent-type fallback.
    A valid report (`msg`, `report`) also settles the member's board item."""
    try:
        sys.path.insert(
            0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
        )
        import atlas_todo
        import worker_inbox

        cwd = p.get("cwd")
        root = atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None)
        # agent_id -> member is recorded at PostToolUse:Agent (dispatch_tripwire).
        by_id = atlas_todo.member_for_agent_id(
            root, str(p.get("agent_id") or "")
        ) or _member_from_meta(atlas_todo, worker_inbox, root, p)
        for key in ("agent_name", "agent_id"):
            who = by_id or worker_inbox._member_for(
                atlas_todo, root, str(p.get(key) or "")
            )
            if who:
                reap_member(atlas_todo, root, who, msg, report, settle_board)
                return
        # No id/name hit (async launch gave no agentId): fall back to the one unfinished,
        # unmapped member whose name is the agent type, starts "<type>-" or ends "-<type>"
        # (the "<slice>-<role>" shape, e.g. gamma-explorer). Ambiguous = no-op.
        tail = str(p.get("agent_type") or "").split(":")[-1].lower()
        if tail:
            cands = {
                m["name"]
                for c in atlas_todo._reg_read(root)["channels"].values()
                for m in c["members"]
                if "exit_code" not in m
                and not m.get("agent_id")
                and m.get("role") != "lead"
                and (
                    m["name"].lower() == tail
                    or m["name"].lower().startswith(tail + "-")
                    or m["name"].lower().endswith("-" + tail)
                )
            }
            if len(cands) == 1:
                reap_member(atlas_todo, root, cands.pop(), msg, report, settle_board)
            elif cands and _first_ambiguity(atlas_todo, root, cands):
                import atlas_faults

                atlas_faults.record(
                    "worker_report_gate.finish_member",
                    RuntimeError(f"ambiguous SubagentStop fallback: {sorted(cands)}"),
                )
    except Exception as exc:
        try:
            import atlas_faults

            atlas_faults.record("worker_report_gate.finish_member", exc)
        except Exception:
            pass


def main():
    if (
        atlas_env.knob_off("ATLAS_GATE")
        or atlas_env.knob_off("ATLAS_GATE_REPORT")
    ):
        return
    p = json.loads(sys.stdin.read(), strict=False)
    if not isinstance(p, dict):
        return
    if p.get("hook_event_name") == "PostToolUse":
        if p.get("tool_name") == "SubagentHandback":
            store_handback(p)
        return
    if p.get("hook_event_name") != "SubagentStop":
        return
    handed = handback_report(p)
    _stop(p, handed)
    # Settled or blocked, the stored report is spent: after a block the retry Stop must judge the
    # corrected message, not re-read this stale handback.
    drop_handback(p)


def _stop(p, handed):
    """The SubagentStop decision. True when it printed a block."""
    agent_type = str(p.get("agent_type") or "")
    msg = handed if handed and handed.strip() else p.get("last_assistant_message")
    if p.get("stop_hook_active"):
        # The retry stop after a block never blocks again, but it still ends the agent:
        # settle its member and dispatch row (valid report completes, else blocked).
        report = None
        if agent_type.startswith("atlas:") and isinstance(msg, str) and msg.strip():
            with open(PROTOCOL, encoding="utf-8") as f:
                report = json.load(f)["report"]
            if check_report(msg, agent_type, p.get("cwd"), report):
                report = None
        finish_member(p, msg if report else None, report)
        return False
    if (
        not agent_type.startswith("atlas:")
        or not isinstance(msg, str)
        or not msg.strip()
    ):
        # Nothing to check, but the stop still ends a known channel member (background
        # agents' real SubagentStop carries no last_assistant_message). finish_member
        # is a no-op for an agent that is not a registered member.
        finish_member(p)
        return False
    with open(PROTOCOL, encoding="utf-8") as f:
        report = json.load(f)["report"]
    problems = check_report(msg, agent_type, p.get("cwd"), report)
    if not problems:
        finish_member(p, msg, report)
        return False
    # No agent_id: key on the message so one malformed report does not exempt every later one.
    key = p.get("agent_id") or "unknown-" + hashlib.sha1(msg.encode()).hexdigest()[:12]
    if not marker_claimed(key):
        finish_member(p)  # blocked once already: this is the final report
        return False
    # A blocked background agent may never fire a second stop (the round-3 capture ended at the
    # block), so stamp the member now; the board item stays open for a valid retry to settle.
    finish_member(p, settle_board=False)
    reason = (
        "Your final message is not the atlas report container ("
        + "; ".join(problems)
        + "). Resend it as exactly this container, nothing before the first line:\n\n"
        "STATUS: DONE | PARTIAL | FAILED | BLOCKED\n"
        "STEPS: <done>/<total>\n"
        "FILES_CHANGED: <path>; <path>   (or: none)\n"
        "EVIDENCE:\n1. <command or read-back> -> <first 3 and last 3 lines of the real output>\n"
        "DELIVERABLE: <the findings or artifact your dispatch asked for; none if only files changed>\n"
        "NEXT: <the exact question for the lead if BLOCKED or FAILED; otherwise: none>\n\n"
        "Write DELIVERABLE and NEXT in plain full sentences that a reader who saw none of your tool calls can act on."
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return True


def _cli():
    try:
        main()
    except Exception as exc:
        try:
            sys.path.insert(
                0,
                os.path.join(
                    os.path.dirname(os.path.abspath(__file__)), "..", "scripts"
                ),
            )
            import atlas_faults

            atlas_faults.record("worker_report_gate", exc)
        except Exception:
            pass
    sys.exit(0)
