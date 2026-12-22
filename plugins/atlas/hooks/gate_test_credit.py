"""Stop-gate test-run credit: transcript test commands, run credit and unpaired implementer dispatches.

Split out of completion_gate_core.py with no behavior change. Names that live in
other gate modules are read through `core`, a late-bound proxy for
completion_gate_core, so a test that patches completion_gate_core reaches every caller.
"""

from __future__ import annotations

import sys
import os
import json
import re
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from atlas_lazyre import lre  # noqa: E402

from gate_core_ref import core


_TEST_RUNNER_RE = lre(
    r'(?:^|[;&|]\s*|&&\s*|\|\|\s*|"(?:command|code)":\s*"|\n|\\n)'
    r"\s*(?:sudo\s+)?(?:python3?\s+-m\s+)?"
    r"(pytest|py\.test|npm (run )?test|npx (vitest|jest)|vitest|yarn test|"
    r"cargo test|go test|tox\b|nox\b|rake test|swift test|mvn test|"
    r"gradlew? test|dotnet test|unittest)\b",
    re.IGNORECASE,
)


def _runs_tests(text: str) -> bool:
    """A test-runner command in `text` that runs tests (`swift test list` only lists them)."""
    import gate_rerun

    for m in _TEST_RUNNER_RE.finditer(text):
        if m.group(1).lower() != "swift test":
            return True
        args = re.split(r'[;&|\n"]|\\n', text[m.end():], maxsplit=1)[0].split()
        if not gate_rerun.swift_runs_nothing(args):
            return True
    return False


def _result_failed(block: dict) -> bool:
    """True when a tool_result block shows a failed run: is_error, `Exit code N`, ctx_shell's
    `[exit:N]`, a pytest/unittest failure summary, or bun's `N fail` line."""
    import done_claim

    body = block.get("content")
    if isinstance(body, list):
        body = "\n".join(b.get("text", "") for b in body if isinstance(b, dict))
    body = body if isinstance(body, str) else ""
    return bool(
        block.get("is_error")
        or re.match(r"\s*Exit code [1-9]", body)
        or re.search(r"\[exit:\s*[1-9]\d*\]", body)
        or done_claim._FAIL_OUT.search(body)
        or re.search(r"^\s*[1-9]\d*\s+fail\s*$", body, re.M)
    )


def _transcript_test_commands(transcript_path: str, started: float | None) -> bool:
    """True when the RAW transcript shows a test-runner command whose result
    passed (a run with no result, or a failed one, earns nothing), independent of
    whether `tool_calls` has been ingested yet.

    `tool_calls` only gets rows from ingest_session.py, and hooks.json runs
    completion_gate.py BEFORE ingest_session.py at Stop (both fire from the
    same Stop event). A pytest run the main thread makes in the very turn that
    triggers this Stop is therefore invisible to the `tool_calls` query below:
    the honest run would get blocked once, spuriously, and only self-correct
    on the NEXT Stop cycle once ingestion has caught up. Reading the
    transcript directly - the same source ingestion itself reads, and the
    same technique `_latest_transcript_todos` already uses for (i)/(k) - closes
    that gap without waiting on the ingest hook.

    Fail-open to False on everything unreadable/malformed: this is one of two
    OR'd signals (the other being the DB query), so a transcript read failure
    only loses this specific gap-closer, not all (g) credit."""
    if not transcript_path:
        return False
    pending: set = set()  # tool_use ids of test commands still waiting for their result
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_result"' in line and pending:
                    try:
                        res = json.loads(line)
                    except (json.JSONDecodeError, ValueError):
                        continue
                    blocks = (res.get("message") or {}).get("content")
                    for b in blocks if isinstance(blocks, list) else []:
                        if (
                            isinstance(b, dict)
                            and b.get("type") == "tool_result"
                            and b.get("tool_use_id") in pending
                            and not _result_failed(b)
                        ):
                            return True
                    continue
                if '"tool_use"' not in line or (
                    '"Bash"' not in line and "ctx_" not in line
                ):
                    continue  # cheap prefilter; the JSON parse below is the real test
                try:
                    rec = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                if started is not None:
                    from datetime import datetime as _dt

                    ts = rec.get("timestamp")
                    try:
                        rec_epoch = _dt.fromisoformat(
                            str(ts).replace("Z", "+00:00")
                        ).timestamp()
                    except (TypeError, ValueError):
                        continue  # undated -> cannot be proven to belong to this run
                    if rec_epoch < started:
                        continue
                content = ((rec.get("message") or {}).get("content")) or []
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not (
                        isinstance(block, dict) and block.get("type") == "tool_use"
                    ):
                        continue
                    name = block.get("name") or ""
                    is_bash = name == "Bash"
                    is_mcp_shell = name.startswith("mcp__") and name.rsplit("__", 1)[
                        -1
                    ] in (
                        "ctx_shell",
                        "ctx_execute",
                        "ctx_batch_execute",
                        "ctx_execute_file",
                    )
                    if not (is_bash or is_mcp_shell):
                        continue
                    blob = json.dumps(block.get("input") or {}, default=str)
                    if _runs_tests(blob):
                        pending.add(block.get("id", ""))
    except (OSError, UnicodeDecodeError):
        return False
    return False


def _tests_executed_this_run(
    conn, session_id: str, started: float, transcript_path: str = ""
) -> bool:
    """True when at least one test-runner command executed during this run's
    window, main thread or sidechain. The (g) test-run credit exists because a
    deterministic test is stronger evidence than a verifier agent -- but a
    `verified` stamp with no executed test behind it is self-attestation, not
    verification, and self-stamping zeroed real coverage (runs shipped with
    implementer dispatches, no verifier, and no test command at all).

    Shell execution in this repo is not always the builtin `Bash` tool: this
    workspace's CLAUDE.md mandates `lean-ctx`'s `ctx_shell` and
    `context-mode`'s `ctx_execute`/`ctx_batch_execute`/`ctx_execute_file` MCP
    tools for shell commands, reserving native `Bash` for mutating state and
    short fixed output. A run that ran its pytest honestly through one of
    those MCP tools lands in `tool_calls` as kind='mcp' with a
    `lean-ctx.ctx_shell` / `context-mode.ctx_execute` target, not
    tool_name='Bash' -- match both paths or those runs get no credit at all.

    Two sources, OR'd together: the ingested `tool_calls` row (covers prior
    turns and dispatched subagents once ingest has run), and a direct
    transcript scan (covers THIS turn's own main-thread calls before
    ingest_session.py has run - see `_transcript_test_commands`)."""

    if core._transcript_test_commands(transcript_path, started):
        return True
    try:
        rows = conn.execute(
            "SELECT input_summary FROM tool_calls WHERE session_id=? "
            "AND ts >= ? AND is_error = 0 AND (tool_name='Bash' OR target IN ("
            "'lean-ctx.ctx_shell','context-mode.ctx_execute',"
            "'context-mode.ctx_batch_execute','context-mode.ctx_execute_file'))",
            (session_id, started),
        ).fetchall()
    except Exception:
        return False
    for row in rows:
        summary = row[0] if not hasattr(row, "keys") else row["input_summary"]
        if summary and _runs_tests(str(summary)):
            return True
    return False


def _test_run_credit(root: Path, session_id: str, transcript_path: str = "") -> int:
    """(g) ATLAS_MODE=solo credit: 1 when a test-runner command executed
    during THIS run, regardless of a stamped findings entry -- the solo fast
    path pairs one implementer with the test it ran instead of an agent.
    Exactly one credit per run, never more; anything else (a stamp with no
    executed test behind it, no check at all) earns nothing. Fail-open to 0
    (gate keeps its strictness) on any error."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return 0
        started = atlas_db.run_started_at(conn, rid)
        if started is None:
            return 0
        return (
            1
            if core._tests_executed_this_run(conn, session_id, started, transcript_path)
            else 0
        )
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()


def _test_verified_this_run(
    root: Path, session_id: str, transcript_path: str = ""
) -> int:
    """(g) pairing credit for verification that was a TEST RUN, not a subagent.

    Law 5 used to accept only an atlas:verifier *dispatch* as proof a change was
    checked, which forced a second subagent onto every task no matter how small.
    Atlas's own doctrine is that a deterministic test beats a verifier agent: it
    cannot hallucinate and returns in seconds. So a `verified` entry written into
    findings.json DURING this run counts toward pairing exactly like a dispatch --
    but only when the run actually executed a test-runner command
    (_tests_executed_this_run). A stamp alone is self-attestation: it can be
    written by the same session it vouches for, which is exactly how real
    verifier coverage collapsed to zero while the gate stayed green.

    Scoped to the run window on purpose. A `verified` row inherited from an
    earlier session proves nothing about the code this run shipped, and counting
    it would hollow the gate out completely.

    Fail-open to 0 (no credit, gate keeps its old strictness) on any error.
    """
    findings = root / ".atlas" / ".run" / "findings.json"
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return 0
        started = atlas_db.run_started_at(conn, rid)
        if started is None:
            return 0
        if not core._tests_executed_this_run(conn, session_id, started, transcript_path):
            return 0
        data = json.loads(findings.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("findings", [])
        count = 0
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            if str(item.get("status", "")).lower() != "verified":
                continue
            when = core._parse_iso_epoch(item.get("verified_at"))
            if when is None:
                continue  # an undated entry cannot be proven to belong to this run
            if when >= started:
                count += 1
        return count
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()


def _unpaired_implementer_dispatches(session_id: str) -> int:
    """(g) Implementer dispatches this run with no verifier to check them, via
    atlas_db.unpaired_implementer_dispatches for the current-or-latest run.
    Fail-open to 0: any atlas_db import or DB error means condition (g) silently
    passes -- the gate must never crash a session over observability I/O."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return 0
        return atlas_db.unpaired_implementer_dispatches(conn, rid)
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()
