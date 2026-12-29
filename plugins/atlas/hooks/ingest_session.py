#!/usr/bin/env python3
"""Mirror this session's transcript into the atlas observability DB.

Fires on Stop, SubagentStop, SessionEnd, and PreCompact. Each call reads only
the new bytes of the transcript since the stored cursor, so it stays cheap even
mid-session. Fail-open: any error exits 0 and never blocks the session. Disable
with ATLAS_INGEST=off.

The on-disk transcript - not this hook's stdin payload - is the source of truth;
the payload only tells us which file to read (transcript_path) and the
session/cwd to attribute it to.

stop_hook_active and the session circuit breaker are checked via
atlas_hook_guard (window_seconds=None -- this hook has no throttle of its
own, only the breaker that silences a thrashing Stop chain).
"""

import io
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import atlas_env  # noqa: E402
atlas_env.apply_store_env()
import atlas_faults  # noqa: E402
import atlas_hook_guard  # noqa: E402


DETACHED_ENV = "ATLAS_INGEST_DETACHED"


def _detach_session_end():
    """SessionEnd runs inside the harness's shutdown (Codex clamps it to 3 s, Claude Code waits for it):
    hand the whole job to a detached copy of this hook and return at once. The payload is replayed on
    the child's stdin; for any other event (or a failed spawn) stdin is restored and the caller runs
    inline. ATLAS_INGEST_SYNC=1 keeps SessionEnd inline. Returns True when the child took the job."""
    try:
        raw = sys.stdin.read()
    except Exception:  # noqa: BLE001
        raw = ""
    sys.stdin = io.StringIO(raw)
    if os.environ.get(DETACHED_ENV) == "1" or os.environ.get("ATLAS_INGEST_SYNC") == "1":
        return False
    try:
        doc = json.loads(raw, strict=False)
        if not isinstance(doc, dict) or doc.get("hook_event_name") != "SessionEnd":
            return False
        args = [sys.executable] + (["-S"] if sys.flags.no_site else []) + [os.path.abspath(__file__)]
        child = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=dict(os.environ, **{DETACHED_ENV: "1"}),
            start_new_session=True,
        )
        assert child.stdin is not None  # stdin=PIPE above
        child.stdin.write(raw.encode("utf-8"))
        child.stdin.close()
        return True
    except ValueError:  # unparseable stdin: the inline path reports it the usual way
        return False
    except Exception as exc:  # noqa: BLE001 -- fall back to the inline path
        atlas_faults.record("ingest_session.detach", exc)
        sys.stdin = io.StringIO(raw)
        return False


def _leaks_to_real_db(path, atlas_db):
    """A transcript under the OS temp dir headed for the DEFAULT ~/.atlas DB is
    test/benchmark leakage (252 such sessions polluted the real DB). Anything
    that isolates state (ATLAS_DB / ATLAS_HOME) or opts in with
    ATLAS_ALLOW_TMP_INGEST=1 is a deliberate run and ingests normally. omp's
    bridge converts every session into the temp dir, so there the retained
    ATLAS_SOURCE_TRANSCRIPT decides: a real session file outside temp is no leak."""
    if os.environ.get("ATLAS_ALLOW_TMP_INGEST") == "1":
        return False
    if os.environ.get("ATLAS_DB") or os.environ.get("ATLAS_HOME"):
        return False
    source = os.environ.get("ATLAS_SOURCE_TRANSCRIPT")
    if source and os.path.exists(source):
        return atlas_db.is_tmp_path(source)
    return atlas_db.is_tmp_path(path)


def _refresh_facet(path, session_id, session_ingest):
    """Keep the facet row in step with session_logs after EVERY ingest, not only
    at Stop: SubagentStop/SessionEnd/PreCompact (and omp's shutdown) ingest more
    rows after the last Stop facet was written (62% of facets were stale)."""
    if os.environ.get("ATLAS_CHRONICLE", "on").lower() == "off":
        return
    try:
        import chronicle_facet

        sid = (
            session_id
            or session_ingest._read_session_id(path)
            or os.path.splitext(os.path.basename(path))[0]
        )
        chronicle_facet.refresh(sid)
    except Exception as exc:
        atlas_faults.record("ingest_session.facet", exc)


def _finish_lead(payload):
    """SessionEnd: mark this session's lead member finished and reap dead channels
    (what omp's session_shutdown does). Fail-open."""
    if payload.get("hook_event_name") != "SessionEnd":
        return
    try:
        import atlas_todo

        cwd = payload.get("cwd")
        root = atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None)
        atlas_todo.mark_finished(
            root, atlas_todo.lead_name(payload.get("session_id")), 0
        )
        try:
            import atlas_seats

            seat_live = atlas_seats.pane_live
        except Exception:  # seat probe is optional: fall back to pid/TTL rules
            seat_live = None
        atlas_todo.reap_channels(root, pane_live=seat_live)
    except Exception as exc:
        atlas_faults.record("ingest_session._finish_lead", exc)


def _sweep_todos(payload):
    """Stop/SessionEnd: archive stale todos so the board self-cleans without the dashboard open. Fail-open."""
    if payload.get("hook_event_name") not in ("Stop", "SessionEnd"):
        return
    try:
        import atlas_todo

        cwd = payload.get("cwd")
        atlas_todo.sweep(
            atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None)
        )
    except Exception as exc:
        atlas_faults.record("ingest_session._sweep_todos", exc)


def trial_outcome(root, session_id, dispatches=None):
    """(counted, clean, outcomes) for lesson trials, from signals atlas already records for the run.

    counted: the run did real work: a code file changed in some prompt (quality.json row `code`)
    or at least one dispatch row. clean: counted and no prompt had a completion-gate block
    (`blocks`, `ratchet`), no prompt ended on a failing test run (`final_red`), and the session
    has no user_correction or assumption_admission signal. outcomes: each lesson kind judged on its
    own failure signal (assumption: no assumption_admission; correction: no user_correction), so a
    lesson is not charged for another kind's miss; kinds not listed use clean."""
    import atlas_db
    import atlas_quality

    sid = atlas_quality._sid(session_id)
    rows = [r for r in atlas_quality.load(root)["runs"] if r.get("sid") == sid]
    dirty = any(r.get("blocks") or r.get("ratchet") or r.get("final_red") for r in rows)
    conn = atlas_db.connect()
    try:
        if dispatches is None:  # every run of the session: a later chat-only run must not hide earlier work
            dispatches = conn.execute(
                "SELECT COUNT(*) FROM dispatches d JOIN runs r ON r.id=d.run_id WHERE r.session_id=?",
                (session_id,),
            ).fetchone()[0]
        counted = any(r.get("code") for r in rows) or dispatches > 0
        seen = {
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT signal_type FROM signals WHERE session_id=? AND signal_type IN "
                "('user_correction','assumption_admission')",
                (session_id,),
            )
        }
    finally:
        conn.close()
    dirty = dirty or bool(seen)
    outcomes = {
        "assumption": "assumption_admission" not in seen,
        "correction": "user_correction" not in seen,
        "topic:ratchet": not any(r.get("ratchet") for r in rows),
        "topic:final_red": not any(r.get("final_red") for r in rows),
        "topic:blocks": not any(r.get("blocks") for r in rows),
    }
    return counted, counted and not dirty, outcomes


def _credit_trials(payload):
    """SessionEnd of a lead session: credit its outcome to the lesson trials it was assigned.
    Workers and subagents never credit. Fail-open."""
    if payload.get("hook_event_name") != "SessionEnd" or not payload.get("session_id"):
        return
    try:
        import atlas_trials
        import worker_inbox

        if worker_inbox.is_worker_env() or atlas_trials.disabled():
            return
        import atlas_todo

        cwd = payload.get("cwd")
        root = atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None)
        counted, clean, outcomes = trial_outcome(root, payload["session_id"])
        atlas_trials.credit(root, payload["session_id"], clean, counted=counted, outcomes=outcomes)
    except Exception as exc:
        atlas_faults.record("ingest_session._credit_trials", exc)


def _observe(payload):
    """Stop/SessionEnd of a lead session: what failed in it goes to the learning loop (scripts/atlas_learn.py). Fail-open."""
    if payload.get("hook_event_name") not in ("Stop", "SessionEnd") or not payload.get("session_id"):
        return
    try:
        import atlas_learn
        import worker_inbox

        if worker_inbox.is_worker_env() or not atlas_learn.enabled():
            return
        import atlas_paths

        cwd = payload.get("cwd")
        root = atlas_paths.project_root(cwd if isinstance(cwd, str) and cwd else os.getcwd())
        if os.path.isdir(os.path.join(root, ".atlas", ".run")):
            atlas_learn.observe(root, payload["session_id"], str(payload.get("transcript_path") or ""))
    except Exception as exc:
        atlas_faults.record("ingest_session._observe", exc)


def main():
    if os.environ.get("ATLAS_INGEST", "on").lower() == "off":
        return
    payload = atlas_hook_guard.read_payload()
    payload = payload if isinstance(payload, dict) else {}
    _finish_lead(payload)
    _sweep_todos(payload)
    _observe(payload)
    if not atlas_hook_guard.should_run(payload, "ingest_session", kind="capture"):
        return
    path = payload.get("transcript_path")
    if not path or not os.path.exists(path):
        # Pi deletes an unsaved session's transcript right after SessionEnd; Stop already ingested it.
        _credit_trials(payload)
        return  # nothing to ingest
    import atlas_db

    if _leaks_to_real_db(path, atlas_db):
        return
    import session_ingest

    session_id = payload.get("session_id")
    # An omp subagent lands like a colony member: is_sidechain=1 rows under its
    # parent's session id, no session_logs/facets row of its own. No resolvable
    # parent means skip, never a top-level row.
    is_sub, parent = session_ingest.omp_subagent_parent(
        os.environ.get("ATLAS_SOURCE_TRANSCRIPT")
    )
    if is_sub:
        if parent:
            session_ingest.ingest_transcript(path, session_id=parent, sidechain=True)
        return
    session_ingest.ingest_transcript(path, session_id=session_id)
    # omp's bridge ingests a throwaway conversion; record the retained original.
    session_ingest.adopt_source_transcript(
        session_id or session_ingest._read_session_id(path),
        os.environ.get("ATLAS_SOURCE_TRANSCRIPT"),
    )
    # stop_tail runs chronicle_facet itself right after this hook at Stop; a second refresh is waste.
    if payload.get("hook_event_name") != "Stop":
        _refresh_facet(path, session_id, session_ingest)
    # After the ingest: the correction and assumption signals of this session are in the DB now.
    _credit_trials(payload)


if __name__ == "__main__":
    try:
        if os.environ.get("ATLAS_INGEST", "on").lower() != "off" and _detach_session_end():
            sys.exit(0)
        main()
    except Exception as exc:
        atlas_faults.record("ingest_session", exc)  # best-effort; never block a session
    sys.exit(0)
