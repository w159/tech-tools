"""Stop-gate evidence and findings checks: run evidence, test-command canonicalisation,
verifier backing and the gate fault log.

Split out of completion_gate_core.py with no behavior change. Names that live in
other gate modules are read through `core`, a late-bound proxy for
completion_gate_core, so a test that patches completion_gate_core reaches every caller.
"""

from __future__ import annotations

import os
import contextlib
import json
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from atlas_lazyre import lre  # noqa: E402

from gate_core_ref import core


def _check_evidence(root: Path, started: float | None = None) -> bool:
    """(a) At least one file under .atlas/evidence/ produced during THIS RUN.

    When `started` (this run's start epoch, from `_run_started_at`) is known, a
    file only counts if its mtime is at or after it -- evidence left over from
    an earlier session must not satisfy today's gate; that gap is what made (a)
    spoofable by any stale file already on disk. When `started` is None (run
    timing unavailable), falls back to "any file exists": fail-open by design,
    since the gate must never block on its own inability to prove staleness.
    """
    evidence = root / ".atlas" / "evidence"
    try:
        if not evidence.is_dir():
            return False
        # Recursive: evidence is often written under per-run subdirectories
        # (evidence/run-1/proof.txt); a one-level scan missed those.
        if started is None:
            return any(p.is_file() for p in evidence.rglob("*"))
        return any(
            p.is_file() and p.stat().st_mtime >= started for p in evidence.rglob("*")
        )
    except OSError:
        return True  # can't read -> fail open  # can't read -> fail open


_FINDINGS_WHY = {
    "text": ""
}  # why (b) rejected a verified row this Stop; read by the (b) block text


_EVIDENCE_TEST_RE = lre(
    r"(?:^|[\s;&|(])(?:python3?\s+-m\s+)?(?:pytest|py\.test|unittest|vitest|bun\s+test|go\s+test|"
    r"cargo\s+test|swift\s+test|npm\s+(?:run\s+)?test|yarn\s+test)\b"
    r"|(?:^|[\s;&|(])(?:\S*/)?python(?:3(?:\.\d+)?)?\s+(?:-[A-Za-z]+\s+)*(?:\S*/)?test_\w+\.py\b",
    re.I,
)


_NOT_INDEPENDENT = {"", "?", "lead"}


def _norm_cmd(text: str) -> str:
    return " ".join(str(text).replace("`", " ").split())


_VERIFIER_ROLES = frozenset({"verifier", "completeness-critic"})


_CMD_PREFIX_RE = lre(
    r"^(?:cd\s+\S+\s*&&\s*|env\s+(?:-u\s+\S+\s+|[A-Za-z_]\w*=\S*\s+)*|[A-Za-z_]\w*=\S*\s+)+"
)


def _canon_cmd(cmd: str) -> str:
    """Whitespace-collapsed command with leading `cd X &&`, `env [-u V] [K=V]` and `K=V` prefixes dropped,
    so a reproduction compares equal to the command that ran (never a superset of it)."""
    cmd = _norm_cmd(cmd).lstrip("$ ")
    return _CMD_PREFIX_RE.sub("", cmd, count=1).strip()


# a trailing redirect, or a trailing pipe into an output filter (quoted args may hold `|`)
_SHAPING_RE = lre(
    r"\s*(?:\|&?\s*(?:tail|head|grep|wc|cat|tee|sed\s+-n)\b(?:'[^']*'|\"[^\"]*\"|[^|'\"])*"
    r"|\d?>&\d|(?:\d|&)?>>?\s*(?:'[^']*'|\"[^\"]*\"|[^\s|<>&'\"]+))\s*$"
)


def _unshape(seg: str) -> str:
    """A segment without surrounding subshell parentheses and trailing output shaping."""
    prev = None
    while seg != prev:
        prev = seg
        seg = _SHAPING_RE.sub("", seg.strip().lstrip("( "))
        if seg.endswith(")") and seg.count(")") > seg.count("("):
            seg = seg[:-1]
    return seg


def _canon_segments(cmd: str) -> list:
    """`_canon_cmd` of each newline, `;`, `&&`, `||` segment outside quotes, minus subshell parentheses and
    output shaping, so `(cd X && env K=V bun test a 2>&1 | tail -5)` compares equal to a row naming `bun test a`.
    Heredoc bodies and comments are dropped: they never ran.
    Known limit: pass or fail status is that of the whole command, not of one segment (a pipe's exit status is
    the filter's, and an untaken `if` branch still yields segments)."""
    cmd = re.sub(
        r"(?<!<)<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)(?:\n.*?(?:^[ \t]*\2[ \t]*$|\Z))",
        r"\3",
        cmd,
        flags=re.S | re.M,
    )
    cmd = re.sub(r"\\\n|(?<=\|)[ \t]*\n", " ", cmd)  # line and pipe continuations
    segs, cur, quote, i = [], [], "", 0
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or cmd[i - 1].isspace()):
            end = cmd.find("\n", i)
            i = len(cmd) if end < 0 else end
            continue
        elif ch in ";\n" or cmd[i : i + 2] in ("&&", "||"):
            segs.append("".join(cur))
            cur = []
            i += 1 if ch in ";\n" else 2
            continue
        cur.append(ch)
        i += 1
    segs.append("".join(cur))
    return [c for c in (_canon_cmd(_unshape(s)) for s in segs) if c]


def _log_gate_fail_open(why: str) -> None:
    print(f"completion_gate (b): {why}; crediting the row fail-open", file=sys.stderr)


# Faults of this evaluation (an unreadable surface the gate failed open on). Cleared per `evaluate`; main()
# shows them, so "no open items" is never claimed for a board the gate could not read.
_GATE_FAULTS: list = []


def _record_gate_fault(where: str, exc: BaseException, session_id: str = "") -> None:
    msg = f"{where}: {type(exc).__name__}: {exc}"
    if msg not in _GATE_FAULTS:
        _GATE_FAULTS.append(msg)
    print(f"completion_gate: fault, failing open: {msg}", file=sys.stderr)
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        atlas_db.record_friction(
            conn, session_id, "gate_fault", weight=1.0, snippet=msg[:300]
        )
    except Exception as rec_exc:  # the fault itself went unrecorded: say so in the gate's own output
        note = (
            f"gate fault not recorded in the friction log "
            f"({type(rec_exc).__name__}: {rec_exc})"
        )
        if note not in _GATE_FAULTS:
            _GATE_FAULTS.append(note)
        print(f"completion_gate: {note}", file=sys.stderr)
    finally:
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.close()


def _faults_notice() -> str:
    if not _GATE_FAULTS:
        return ""
    return (
        "completion gate could not read: "
        + "; ".join(_GATE_FAULTS)
        + ". Open-item counts from that surface are unknown, not zero."
    )


def _load_board_strict(root: Path) -> dict:
    """The todo board, raising when it exists but is unreadable: `atlas_todo.load` reads a corrupt board as
    empty, which would turn a fault into 'no open items'."""
    import atlas_todo

    read_state = getattr(atlas_todo, "_read_state", None)
    if read_state is None:
        return atlas_todo.load(str(root))
    board, corrupt = read_state(str(root))
    if corrupt:
        raise ValueError(f"{atlas_todo.board_path(str(root))} exists but is unreadable")
    return board


def parse_status_header(text, contract: dict | None = None):
    """The one status-header parser (gate (n)/(r), reply-blocked, shared corpus test): first non-empty
    line of the full reply, stripped, matched against `headerFirstLinePattern`. Match (group 1 = phase) or None."""
    if not isinstance(text, str):
        return None
    # Split on \n only and strip ASCII whitespace only, so U+2028, NEL, FS and NBSP never move the header line
    # (the same rule as the mod parser).
    ws = " \t\r\v\f"
    first = next((ln for ln in text.split("\n") if ln.strip(ws)), "").strip(ws)
    if not first:
        return None
    doc = contract if contract is not None else core._contract_doc()
    if doc is None:
        return None
    return re.match(doc["headerFirstLinePattern"], first)


_STAMP_IDENTITY = ".atlas/.run/stamp-identity.jsonl"
_STAMP_WINDOW = 120.0


def record_stamp_identity(payload: dict, root: Path) -> None:
    """PreToolUse:Bash from a subagent that runs atlas_finding.py: log who really called it.
    The payload's agent_type is host-written, unlike the `--by` flag or the stamper's env, so an
    in-process verifier gets an identity the lead cannot pair with a stray dispatch row."""
    cmd = str((payload.get("tool_input") or {}).get("command") or "")
    atype = str(payload.get("agent_type") or "")
    if payload.get("tool_name") != "Bash" or not atype or "atlas_finding" not in cmd:
        return
    import time

    path = root / _STAMP_IDENTITY
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": time.time(), "session": str(payload.get("session_id") or ""), "agent_type": atype}
    if payload.get("agent_id"):
        row["agent_id"] = str(payload["agent_id"])  # host-written; tells two subagents of one role apart
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def _stamp_identity_recorded(root: Path, session_id: str) -> bool:
    """True when this session has any host-recorded stamper identity row."""
    try:
        text = (root / _STAMP_IDENTITY).read_text(encoding="utf-8")
    except OSError:
        return False
    return f'"session": {json.dumps(session_id)}' in text


def _stamp_identity_backs(root: Path, session_id: str, when: float, role: str) -> bool:
    """True when a recorded subagent of verifier `role` ran the stamper within the window before `when`."""
    try:
        lines = (root / _STAMP_IDENTITY).read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if (
            r.get("session") == session_id
            and core._role_name(r.get("agent_type")).lower() == role
            and when - _STAMP_WINDOW <= float(r.get("ts") or 0) <= when + 5.0
        ):
            return True
    return False


def _verifier_backing(root: Path, session_id: str, item: dict, started) -> bool | None:
    """(b) True when a hook- or mux-written record of THIS session backs the row's verifier identity,
    False when none does, None when the records could not be read (caller fails open, logged).

    `--by` is free text, so it never counts alone. Two records can back a row:
      1. a team/crew member record (`.atlas/.run/teams`, `.atlas/.run/crew`) of this session whose name equals
         the row's `stamped_by` (ATLAS_WORKER_NAME, pinned by the mux, not a flag) with a verifier role;
      2. a `dispatches` row of this session's run, agent_type atlas:verifier (or completeness-critic) matching
         the row's `verified_by`, whose ts is at or before the stamp (an in-process verifier stamps as "lead").
    """
    by = str(item.get("verified_by") or item.get("verifier") or "").strip().lower()
    stamper = str(item.get("stamped_by") or "").strip().lower()
    when = _parse_iso_epoch(item.get("verified_at"))
    try:
        if stamper and stamper not in _NOT_INDEPENDENT:
            for rec in core._team_records(root, session_id):
                created = rec.get("created")
                if (
                    isinstance(created, (int, float))
                    and started is not None
                    and created < started - 1
                ):
                    continue
                for name, role in (rec.get("roles") or {}).items():
                    if (
                        str(name).strip().lower() == stamper
                        and core._role_name(role).lower() in _VERIFIER_ROLES
                    ):
                        return True
        role = core._role_name(by)
        if role not in _VERIFIER_ROLES or when is None or not session_id:
            return False
        # Strict by env, or automatically once the host recorded any stamper identity this session
        # (the recorder demonstrably fires, so a missing verifier row is a lead pairing, R029).
        if (
            os.environ.get("ATLAS_STAMP_IDENTITY", "").lower() == "strict"
            or _stamp_identity_recorded(root, session_id)
        ) and not _stamp_identity_backs(root, session_id, when, role):
            return False
        import atlas_db

        conn = atlas_db.connect()
        try:
            rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
                conn, session_id
            )
            if rid is None:
                return False
            row = conn.execute(
                "SELECT 1 FROM dispatches WHERE run_id=? AND ts<=? AND lower(agent_type) IN (?,?) LIMIT 1",
                (rid, when + 1.0, "atlas:" + role, role),
            ).fetchone()
            return row is not None
        finally:
            conn.close()
    except Exception as exc:  # unreadable records cannot prove a forgery
        _log_gate_fail_open(
            f"could not read dispatch/team records ({type(exc).__name__}: {exc})"
        )
        return None


def _finding_independent(
    item: dict, session_id: str, root: Path | None = None, started=None
) -> bool | None:
    """(b) True when a recorded verifier, not the claimant, stamped the row: see `_verifier_backing`.
    A bare `verified_by` never counts; "lead", "?" and the session id are the claimant by definition.
    None means the backing records were unreadable (fail open, already logged)."""
    by = str(item.get("verified_by") or item.get("verifier") or "").strip().lower()
    stamper = str(item.get("stamped_by") or "").strip().lower()
    if root is None or not session_id:
        return False
    if (
        by in _NOT_INDEPENDENT and stamper in _NOT_INDEPENDENT
    ) or by == session_id.strip().lower():
        return False
    return _verifier_backing(root, session_id, item, started)


def _swift_no_run(cmd: str) -> bool:
    """True for a `swift test` form that runs no test (`list`, `--list-tests`, `--version`, ...)."""
    m = re.search(r"\bswift\s+test\b", cmd, re.I)
    if not m:
        return False
    import gate_rerun

    try:
        args = shlex.split(cmd[m.end():])
    except ValueError:
        args = cmd[m.end():].split()
    return gate_rerun.swift_runs_nothing(args)


def _evidence_test_commands(item: dict) -> list:
    """Test-runner commands a finding names in `reproduction` or `evidence` (text after ` -> ` dropped)."""
    raw = [item.get("reproduction")]
    ev = item.get("evidence")
    raw.extend(ev if isinstance(ev, list) else [ev])
    out = []
    for r in raw:
        if not isinstance(r, str):
            continue
        for cmd in _canon_segments(re.split(r"\s(?:->|=>|#)\s", r, maxsplit=1)[0]):
            if _EVIDENCE_TEST_RE.search(cmd) and not _swift_no_run(cmd):
                out.append(cmd)
    return out


def _passing_shell_commands(transcript_path: str, started: float | None) -> list | None:
    """Normalized shell commands of this session's transcript whose result did not fail (no is_error,
    no `Exit code N`, no failure signature in the output), or None when the transcript is unreadable.
    Reuses done_claim's failure signature; same shell tools as `_transcript_test_commands`."""
    if not transcript_path:
        return None
    try:
        import done_claim

        shell = {
            "Bash",
            "ctx_shell",
            "ctx_execute",
            "ctx_batch_execute",
            "ctx_execute_file",
        }
        calls: dict = {}
        passing: list = []
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line and '"tool_result"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                content = (rec.get("message") or {}).get("content")
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use":
                        if (
                            str(block.get("name") or "").rsplit("__", 1)[-1]
                            not in shell
                        ):
                            continue
                        if started is not None:
                            when = _parse_iso_epoch(rec.get("timestamp"))
                            if when is None or when < started:
                                continue
                        inp = block.get("input") or {}
                        parts = [inp.get("command"), inp.get("code")]
                        parts += [
                            c.get("command")
                            for c in inp.get("commands") or []
                            if isinstance(c, dict)
                        ]
                        calls[block.get("id", "")] = _canon_segments(
                            "\n".join(str(x) for x in parts if x)
                        )
                    elif block.get("type") == "tool_result":
                        cmd = calls.pop(block.get("tool_use_id", ""), None)
                        if cmd is None:
                            continue
                        body = block.get("content")
                        if isinstance(body, list):
                            body = "\n".join(
                                b.get("text", "") for b in body if isinstance(b, dict)
                            )
                        body = body if isinstance(body, str) else ""
                        if block.get("is_error") or re.match(
                            r"\s*Exit code [1-9]", body
                        ):
                            continue
                        if done_claim._FAIL_OUT.search(body):
                            continue
                        # bun's summary line; behind `| tail` the run still exits 0
                        if re.search(r"^\s*[1-9]\d*\s+fail\s*$", body, re.M):
                            continue
                        passing.extend(cmd)
        return passing
    except Exception:
        return None


def _check_findings(
    root: Path,
    started: float | None = None,
    transcript_path: str = "",
    session_id: str = "",
) -> bool:
    """(b) .atlas/.run/findings.json has a 'verified' entry produced during
    THIS RUN that is not a bare self-stamp.

    When `started` is known, an entry only counts if its `verified_at` stamp
    parses and falls at or after it -- a `verified` row inherited from an
    earlier session must not satisfy today's gate; that gap is what made (b)
    spoofable by any stale verdict already on disk. An undated verified entry
    earns no credit once `started` is known, same rule (g) already applies via
    `_test_verified_this_run`. When `started` is None, falls back to "any
    verified entry exists": fail-open by design.

    A fresh row counts only if (i) someone other than the stamper wrote it
    (`_finding_independent`), or (ii) it names a test-runner command (pytest,
    unittest, vitest, bun test, go test, cargo test, npm/yarn test) that ran
    with a passing result in this session's transcript. A session stamping its
    own claim with no such command is a self-stamp and earns nothing; the
    reason lands in `_FINDINGS_WHY`. An absent or unreadable transcript cannot
    prove either way, so it fails open.
    """
    _FINDINGS_WHY["text"] = ""
    findings = root / ".atlas" / ".run" / "findings.json"
    try:
        if not findings.is_file():
            return False
        data = json.loads(findings.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("findings", [])
        ran = None
        self_stamped = 0
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            if str(item.get("status", "")).lower() != "verified":
                continue
            if started is None:
                return True
            when = _parse_iso_epoch(item.get("verified_at"))
            if when is None or when < started:
                continue
            backed = _finding_independent(item, session_id, root, started)
            if backed is None or backed:
                return True
            if ran is None:
                ran = _passing_shell_commands(transcript_path, started)
                if ran is None:
                    return True  # transcript unreadable: cannot prove a self-stamp, fail open
            if set(_evidence_test_commands(item)) & set(ran):
                return True
            self_stamped += 1
        if self_stamped:
            _FINDINGS_WHY["text"] = (
                f" {self_stamped} verified row(s) this run are self-stamps: no hook-recorded verifier "
                "backs them (a verified_by value alone never counts) and no test-runner command (pytest, "
                "unittest, vitest, bun test, go test, cargo test, npm/yarn test) named by the row ran "
                "with a passing result in this session, exactly as the row names it (compound commands compare per ;, &&, || segment). Dispatch "
                "atlas:verifier, or run the test command so it shows passing, then stamp the row with "
                "that exact command as --reproduction."
            )
        return False
    except OSError:
        return True  # genuine read failure -> fail open
    except (json.JSONDecodeError, ValueError, AttributeError):
        return False  # structural malformation -> does NOT count as verified


def _check_nonempty(path: Path) -> bool:
    """A required markdown file exists and is non-empty. Fail-open on OSError."""
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return True  # can't stat -> fail open


def _parse_iso_epoch(stamp) -> float | None:
    """Parse an ISO-8601 timestamp (naive treated as UTC) to epoch seconds, or
    None if unparseable. Shared by (a)/(b) run-scoping (`_check_evidence`,
    `_check_findings`) and (g)'s pairing credit (`_test_verified_this_run`), so
    "does this timestamp belong to this run" is answered one way everywhere."""
    if not isinstance(stamp, str):
        return None
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.timestamp()


def _run_started_at(session_id: str) -> float | None:
    """Epoch seconds THIS RUN began, via atlas_db.current_run_id (falling back
    to latest_run_id) + atlas_db.run_started_at. Shared by (a)/(b)'s run-scoped
    evidence/findings checks. Fail-open to None on any error or when no run is
    on record: callers must treat None as "cannot prove staleness", not as a
    reason to block."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return None
        return atlas_db.run_started_at(conn, rid)
    except Exception:
        return None
    finally:
        if conn is not None:
            conn.close()  # can't stat -> fail open


def _docs_letters(root: Path, docs_check: bool) -> tuple[bool, bool, bool, list[str]]:
    """(c)/(d)/(e) as (ok_c, ok_d, ok_e, advisory letters): the one G4 rule for the Stop gate, the gates
    listing and the re-run path (all call evaluate). A file the project never had is advisory, not a block;
    a file that exists but is empty blocks."""
    if not docs_check:
        return True, True, True, []
    oks = {
        "c": core._check_changelog(root),
        "d": core._check_roadmap(root),
        "e": core._check_readme(root),
    }
    rels = {
        "c": Path("docs") / "CHANGELOG.md",
        "d": Path("docs") / "ROADMAP.md",
        "e": Path("README.md"),
    }
    advisory = [k for k, ok in oks.items() if not ok and not (root / rels[k]).exists()]
    return (
        oks["c"] or "c" in advisory,
        oks["d"] or "d" in advisory,
        oks["e"] or "e" in advisory,
        advisory,
    )
