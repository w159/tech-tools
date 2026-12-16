import contextlib
import io
import json
import os
import runpy
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

sys.path.insert(0, os.path.dirname(__file__))

import atlas_db


class AtlasDbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.path)
        atlas_db.init(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_init_is_idempotent(self):
        atlas_db.init(self.conn)  # second call must not raise
        names = {
            r[0]
            for r in self.conn.execute(
                "select name from sqlite_master where type='table'"
            )
        }
        self.assertTrue(
            {"projects", "runs", "events", "dispatches", "metrics", "improvements"}
            <= names
        )

    def test_register_project_is_stable_by_path(self):
        a = atlas_db.register_project(self.conn, "/repo/x", "x", "python")
        b = atlas_db.register_project(self.conn, "/repo/x")
        self.assertEqual(a, b)  # same path -> same id

    def test_inline_ops_reset_on_dispatch(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-1")
        for _ in range(3):
            atlas_db.log_event(self.conn, rid, "Read", "main", 1, "a.py")
        self.assertEqual(atlas_db.inline_ops_since_last_dispatch(self.conn, rid), 3)
        atlas_db.log_dispatch(self.conn, rid, "atlas:explorer")
        self.assertEqual(atlas_db.inline_ops_since_last_dispatch(self.conn, rid), 0)
        atlas_db.log_event(self.conn, rid, "Grep", "main", 1)
        self.assertEqual(atlas_db.inline_ops_since_last_dispatch(self.conn, rid), 1)

    def test_finalize_and_run_metrics(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-1")
        atlas_db.log_event(self.conn, rid, "Read", "main", 1)
        atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        atlas_db.finalize_run(self.conn, rid, wall_clock_s=42.0)
        m = atlas_db.run_metrics(self.conn, rid)
        self.assertEqual(m["inline_ops"], 1)
        self.assertEqual(m["dispatches"], 1)
        self.assertEqual(m["wall_clock_s"], 42.0)

    def test_record_recall_increments_and_survives_derive(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-recall")
        atlas_db.record_recall(self.conn, rid, True)
        atlas_db.record_recall(self.conn, rid, True)
        atlas_db.record_recall(self.conn, rid, False)
        m = atlas_db.run_metrics(self.conn, rid)
        self.assertEqual(m["recall_hits"], 2)
        self.assertEqual(m["recall_misses"], 1)
        # A derive refresh must NOT clobber recall (it upserts only mirror-derived
        # columns), so recall survives every Stop/SubagentStop cycle.
        atlas_db.derive_run_metrics(self.conn, rid, "sess-recall")
        m2 = atlas_db.run_metrics(self.conn, rid)
        self.assertEqual(m2["recall_hits"], 2)
        self.assertEqual(m2["recall_misses"], 1)

    def test_record_improvement_and_trends(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-1")
        atlas_db.finalize_run(self.conn, rid)
        atlas_db.record_improvement(
            self.conn, rid, "parallelism", "0 waves", ">=3 waves", "fan out the audit"
        )
        rows = self.conn.execute("select count(*) from improvements").fetchone()
        self.assertEqual(rows[0], 1)
        self.assertGreaterEqual(len(atlas_db.trends(self.conn)), 1)

    def test_derive_run_metrics_from_mirror(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-d")
        atlas_db.upsert_session_log(
            self.conn, "sess-d", project_id=pid, started_at=100.0, ended_at=160.0
        )
        # main-thread context peak = 1000 + 200; a sidechain msg must be ignored
        atlas_db.insert_message(
            self.conn,
            "sess-d",
            {
                "uuid": "m1",
                "role": "assistant",
                "is_sidechain": 0,
                "input_tokens": 1000,
                "cache_read_tokens": 200,
            },
        )
        atlas_db.insert_message(
            self.conn,
            "sess-d",
            {
                "uuid": "m2",
                "role": "assistant",
                "is_sidechain": 1,
                "input_tokens": 9999,
                "cache_read_tokens": 9999,
            },
        )
        # in_flight_peak / parallel_waves are timestamp-based off tool_calls
        # (kind='agent') - three dispatches within the 10s window.
        atlas_db.insert_tool_call(
            self.conn,
            "sess-d",
            {
                "tool_use_id": "t1",
                "kind": "agent",
                "target": "atlas:implementer",
                "ts": 100.0,
            },
        )
        atlas_db.insert_tool_call(
            self.conn,
            "sess-d",
            {
                "tool_use_id": "t2",
                "kind": "agent",
                "target": "atlas:implementer",
                "ts": 101.0,
            },
        )
        atlas_db.insert_tool_call(
            self.conn,
            "sess-d",
            {
                "tool_use_id": "t3",
                "kind": "agent",
                "target": "atlas:verifier",
                "ts": 102.0,
            },
        )
        # verifier_coverage now comes from the dispatches table (reliable agent_type),
        # not tool_calls targets: two implementer + one verifier -> coverage 0.5.
        atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        atlas_db.log_dispatch(self.conn, rid, "atlas:verifier")
        self.conn.commit()
        d = atlas_db.derive_run_metrics(self.conn, rid, "sess-d")
        self.assertEqual(d["est_context_tokens"], 1200)  # sidechain excluded
        self.assertEqual(d["verifier_coverage"], 0.5)
        self.assertEqual(d["in_flight_peak"], 3)  # all 3 within 10s
        self.assertEqual(d["parallel_waves"], 1)
        self.assertEqual(d["wall_clock_s"], 60.0)
        m = atlas_db.run_metrics(self.conn, rid)
        self.assertEqual(m["est_context_tokens"], 1200)
        self.assertIsNone(m["recall_hits"])  # never auto-derived

    def test_verifier_coverage_from_dispatches_partial(self):
        # 3 implementer + 2 verifier dispatches -> coverage 2/3, one unpaired.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-cov1")
        for _ in range(3):
            atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        for _ in range(2):
            atlas_db.log_dispatch(self.conn, rid, "atlas:verifier")
        self.conn.commit()
        d = atlas_db.derive_run_metrics(self.conn, rid, "sess-cov1")
        self.assertAlmostEqual(d["verifier_coverage"], 2 / 3)
        self.assertEqual(atlas_db.unpaired_implementer_dispatches(self.conn, rid), 1)

    def _cov_with_events(self, implementers, events, other_run_events=0):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        other = atlas_db.start_run(self.conn, pid, "sess-ev-other")
        for i in range(other_run_events):
            atlas_db.log_event(self.conn, other, atlas_db.VERIFIED_EVENT, f"O{i}", False)
        rid = atlas_db.start_run(self.conn, pid, "sess-ev")
        for _ in range(implementers):
            atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        for i in range(events):
            atlas_db.log_event(self.conn, rid, atlas_db.VERIFIED_EVENT, f"S{i}", False)
        runs = "SELECT id FROM runs WHERE session_id='sess-ev'"
        derived = atlas_db.derive_run_metrics(self.conn, rid, "sess-ev")["verifier_coverage"]
        self.assertEqual(atlas_db.verifier_coverage(self.conn, runs), derived)
        return derived

    def test_verified_events_count_as_verifications(self):
        self.assertEqual(self._cov_with_events(2, 2), 1.0)

    def test_one_verified_event_gives_half_coverage(self):
        self.assertEqual(self._cov_with_events(2, 1), 0.5)

    def test_verified_events_in_another_run_do_not_count(self):
        self.assertEqual(self._cov_with_events(2, 0, other_run_events=2), 0.0)

    def test_verified_events_without_implementer_stay_none(self):
        self.assertIsNone(self._cov_with_events(0, 2))

    def test_restamped_finding_counts_once(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-re")
        for _ in range(2):
            atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
            atlas_db.log_event(self.conn, rid, atlas_db.VERIFIED_EVENT, "S1", False)
        self.assertEqual(atlas_db.verifier_coverage(self.conn), 0.5)

    def test_verifier_coverage_capped_and_no_unpaired(self):
        # 2 implementer + 3 verifier -> coverage capped at 1.0, none unpaired.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-cov2")
        for _ in range(2):
            atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        for _ in range(3):
            atlas_db.log_dispatch(self.conn, rid, "atlas:verifier")
        self.conn.commit()
        d = atlas_db.derive_run_metrics(self.conn, rid, "sess-cov2")
        self.assertEqual(d["verifier_coverage"], 1.0)
        self.assertEqual(atlas_db.unpaired_implementer_dispatches(self.conn, rid), 0)

    def test_verifier_coverage_null_when_no_implementer(self):
        # 0 implementer dispatches -> coverage None (not applicable), 0 unpaired.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-cov3")
        atlas_db.log_dispatch(self.conn, rid, "atlas:verifier")
        atlas_db.log_dispatch(self.conn, rid, "atlas:explorer")
        self.conn.commit()
        d = atlas_db.derive_run_metrics(self.conn, rid, "sess-cov3")
        self.assertIsNone(d["verifier_coverage"])
        self.assertEqual(atlas_db.unpaired_implementer_dispatches(self.conn, rid), 0)

    def test_verifier_coverage_counts_general_purpose_shipping(self):
        # 2 general-purpose (code-shipping) + 0 verifier -> coverage gap, NOT NULL,
        # and unpaired_implementer_dispatches > 0. general-purpose ships code just
        # like atlas:implementer; classifying it as a non-implementer defeats the
        # Law 5 gate (orchestrator escapes verification by dispatching general-purpose).
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-cov-gp")
        atlas_db.log_dispatch(self.conn, rid, "general-purpose")
        atlas_db.log_dispatch(self.conn, rid, "general-purpose")
        self.conn.commit()
        d = atlas_db.derive_run_metrics(self.conn, rid, "sess-cov-gp")
        # A-001: generalists are not in the coverage denominator (NULL, not 0.0),
        # but the completion gate still counts them as unpaired shippers.
        self.assertIsNone(d["verifier_coverage"])
        self.assertGreater(atlas_db.unpaired_implementer_dispatches(self.conn, rid), 0)

    def test_finalize_defaults_wall_clock_from_started_at(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-w")
        atlas_db.finalize_run(self.conn, rid)  # no wall_clock_s passed
        m = atlas_db.run_metrics(self.conn, rid)
        self.assertIsNotNone(m["wall_clock_s"])  # was NULL on every historical run
        self.assertGreaterEqual(m["wall_clock_s"], 0.0)

    def test_latest_run_id_resolves_after_finalize(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-l")
        atlas_db.finalize_run(self.conn, rid)  # closes the run (ended_at set)
        self.assertIsNone(atlas_db.current_run_id(self.conn, "sess-l"))  # closed
        self.assertEqual(
            atlas_db.latest_run_id(self.conn, "sess-l"), rid
        )  # still found

    def test_start_run_twice_for_one_session_yields_one_open_run(self):
        # Race: omp fires `begin` from session_start and before_agent_start as
        # separate python processes. start_run must be conditional in SQL so the
        # loser returns the winner's run instead of inserting a second open run.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        first = atlas_db.start_run(self.conn, pid, "sess-race")
        second = atlas_db.start_run(self.conn, pid, "sess-race")
        self.assertEqual(first, second)  # the existing open run's id is returned
        # A second connection is the real cross-process shape (its own handle on the file).
        other = atlas_db.connect(self.path)
        try:
            third = atlas_db.start_run(other, pid, "sess-race")
        finally:
            other.close()
        self.assertEqual(first, third)
        open_rows = self.conn.execute(
            "SELECT COUNT(*) FROM runs WHERE session_id=? AND ended_at IS NULL",
            ("sess-race",),
        ).fetchone()[0]
        self.assertEqual(open_rows, 1)
        # Other sessions are unaffected, and a finalized run does not block a new one.
        self.assertNotEqual(atlas_db.start_run(self.conn, pid, "sess-other"), first)
        atlas_db.finalize_run(self.conn, first)
        reopened = atlas_db.start_run(self.conn, pid, "sess-race")
        self.assertNotEqual(reopened, first)
        self.assertEqual(atlas_db.current_run_id(self.conn, "sess-race"), reopened)

    def test_derive_does_not_clobber_finalized_wall_clock(self):
        # Regression: finalize_run sets the authoritative wall clock; a later
        # derive_run_metrics (transcript-span based, often 0) must NOT overwrite it.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-wc")
        atlas_db.finalize_run(self.conn, rid, wall_clock_s=123.0)
        atlas_db.upsert_session_log(
            self.conn, "sess-wc", project_id=pid, started_at=100.0, ended_at=100.0
        )  # zero-span transcript -> derived wall = 0.0
        self.conn.commit()
        atlas_db.derive_run_metrics(self.conn, rid, "sess-wc")
        self.assertEqual(atlas_db.run_metrics(self.conn, rid)["wall_clock_s"], 123.0)

    def test_derive_fills_wall_clock_when_unset(self):
        # The fallback still works: a backfill-only run (never finalized) gets the
        # transcript-span wall clock from derive.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-bf")
        atlas_db.upsert_session_log(
            self.conn, "sess-bf", project_id=pid, started_at=100.0, ended_at=160.0
        )
        self.conn.commit()
        atlas_db.derive_run_metrics(self.conn, rid, "sess-bf")
        self.assertEqual(atlas_db.run_metrics(self.conn, rid)["wall_clock_s"], 60.0)

    def test_trends_exposes_full_metric_set(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-t")
        atlas_db.finalize_run(self.conn, rid)
        row = atlas_db.trends(self.conn)[0]
        for col in (
            "parallel_waves",
            "in_flight_peak",
            "est_context_tokens",
            "verifier_coverage",
        ):
            self.assertIn(col, row)  # documented dimensions must be selectable

    def test_kind_column_migration_is_idempotent(self):
        # init() was called in setUp; calling it again must not raise even
        # though the kind column already exists (ALTER TABLE would conflict).
        atlas_db.init(self.conn)  # second call
        atlas_db.init(self.conn)  # third call for extra certainty
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(runs)")}
        self.assertIn("kind", cols)

    def test_agent_column_migration_from_pre_agent_db(self):
        # A DB whose session_logs predates the agent column must migrate cleanly:
        # init() adds the column and every pre-existing row reads 'claude'.
        path = os.path.join(self.tmp, "old.db")
        raw = atlas_db.connect(path)
        # old-schema session_logs: exactly the pre-agent columns, no `agent`.
        raw.executescript(
            "CREATE TABLE session_logs ("
            "  id INTEGER PRIMARY KEY, session_id TEXT UNIQUE NOT NULL,"
            "  project_id INTEGER, transcript_path TEXT, cwd TEXT, git_branch TEXT,"
            "  model TEXT, started_at REAL, ended_at REAL,"
            "  message_count INTEGER DEFAULT 0, user_prompt_count INTEGER DEFAULT 0,"
            "  tool_call_count INTEGER DEFAULT 0, error_count INTEGER DEFAULT 0,"
            "  input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0,"
            "  cache_read_tokens INTEGER DEFAULT 0, cache_creation_tokens INTEGER DEFAULT 0,"
            "  cursor_bytes INTEGER DEFAULT 0, cursor_lines INTEGER DEFAULT 0,"
            "  file_size INTEGER DEFAULT 0, file_mtime REAL, last_ingest_at REAL);"
        )
        raw.execute("INSERT INTO session_logs(session_id) VALUES('legacy-1')")
        raw.commit()
        self.assertNotIn(
            "agent",
            {r[1] for r in raw.execute("PRAGMA table_info(session_logs)")},
        )
        atlas_db.init(raw)  # must not raise; adds the column
        cols = {r[1] for r in raw.execute("PRAGMA table_info(session_logs)")}
        self.assertIn("agent", cols)
        agent = raw.execute(
            "SELECT agent FROM session_logs WHERE session_id='legacy-1'"
        ).fetchone()[0]
        self.assertEqual(agent, "claude")  # DEFAULT backfilled the old row
        atlas_db.init(raw)  # idempotent second call
        raw.close()

    def test_upsert_session_log_agent_default_and_override(self):
        # No agent passed -> column DEFAULT 'claude'. Explicit agent -> that value.
        atlas_db.upsert_session_log(self.conn, "s-default", cwd="/repo/x")
        atlas_db.upsert_session_log(self.conn, "s-codex", agent="codex", cwd="/repo/y")
        rows = dict(
            self.conn.execute("SELECT session_id, agent FROM session_logs").fetchall()
        )
        self.assertEqual(rows["s-default"], "claude")
        self.assertEqual(rows["s-codex"], "codex")

    def test_worker_run_excluded_from_trends(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        # orchestrator run: session has a non-sidechain message
        rid_orc = atlas_db.start_run(self.conn, pid, "sess-orc")
        atlas_db.finalize_run(self.conn, rid_orc)
        atlas_db.insert_message(
            self.conn,
            "sess-orc",
            {"uuid": "mo1", "role": "assistant", "is_sidechain": 0},
        )
        self.conn.commit()
        # worker run: session has only sidechain messages
        rid_wkr = atlas_db.start_run(self.conn, pid, "sess-wkr")
        atlas_db.finalize_run(self.conn, rid_wkr)
        atlas_db.insert_message(
            self.conn,
            "sess-wkr",
            {"uuid": "mw1", "role": "assistant", "is_sidechain": 1},
        )
        self.conn.commit()
        # derive classifies both runs
        atlas_db.derive_run_metrics(self.conn, rid_orc, "sess-orc")
        atlas_db.derive_run_metrics(self.conn, rid_wkr, "sess-wkr")
        ids = [r["run_id"] for r in atlas_db.trends(self.conn)]
        self.assertIn(rid_orc, ids)  # orchestrator is visible in trends
        self.assertNotIn(rid_wkr, ids)  # worker is excluded from trends

    def test_current_or_last_run_id_fallback(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-col")
        # before finalize: open run is found
        self.assertEqual(atlas_db.current_or_last_run_id(self.conn, "sess-col"), rid)
        atlas_db.finalize_run(self.conn, rid)
        # after finalize: current_run_id returns None, fallback returns the closed run
        self.assertIsNone(atlas_db.current_run_id(self.conn, "sess-col"))
        self.assertEqual(atlas_db.current_or_last_run_id(self.conn, "sess-col"), rid)
        # unknown session: returns None
        self.assertIsNone(atlas_db.current_or_last_run_id(self.conn, "sess-none"))

    def _seed_session_children(self, sid):
        """Seed one row for a session in each of the four child tables."""
        atlas_db.insert_message(
            self.conn, sid, {"uuid": f"{sid}-m", "role": "assistant"}
        )
        atlas_db.insert_tool_call(
            self.conn,
            sid,
            {"tool_use_id": f"{sid}-t", "kind": "builtin", "target": "Read"},
        )
        atlas_db.insert_user_prompt(
            self.conn,
            sid,
            {"uuid": f"{sid}-p", "text": "hi", "char_len": 2, "norm": "hi"},
        )
        atlas_db.insert_signal(
            self.conn,
            sid,
            {
                "message_uuid": f"{sid}-m",
                "signal_type": "user_correction",
                "weight": 1.5,
                "snippet": "x",
            },
        )

    def test_purge_observer_sessions(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.upsert_session_log(
            self.conn,
            "obs-1",
            project_id=pid,
            transcript_path="/home/u/.claude-mem/observer-sessions/obs-1.jsonl",
            cwd="/repo/x",
        )
        atlas_db.upsert_session_log(
            self.conn,
            "norm-1",
            project_id=pid,
            transcript_path="/home/u/.claude/projects/repo-x/norm-1.jsonl",
            cwd="/repo/x",
        )
        self._seed_session_children("obs-1")
        self._seed_session_children("norm-1")
        # A run + dispatch for the observer session must be left untouched.
        rid = atlas_db.start_run(self.conn, pid, "obs-1")
        atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        self.conn.commit()

        counts = atlas_db.purge_observer_sessions(self.conn)
        self.assertEqual(
            counts,
            {
                **{t: 0 for t in atlas_db._SESSION_CHILD_TABLES},
                "messages": 1,
                "tool_calls": 1,
                "user_prompts": 1,
                "signals": 1,
                "session_logs": 1,
            },
        )
        # observer rows and ALL their children gone
        for tbl in (
            "session_logs",
            "messages",
            "tool_calls",
            "user_prompts",
            "signals",
        ):
            self.assertEqual(
                self.conn.execute(
                    f"SELECT COUNT(*) FROM {tbl} WHERE session_id='obs-1'"  # noqa: S608  # tbl is from a literal tuple; identifiers cannot be bound
                ).fetchone()[0],
                0,
            )
        # normal rows and children retained
        for tbl in (
            "session_logs",
            "messages",
            "tool_calls",
            "user_prompts",
            "signals",
        ):
            self.assertEqual(
                self.conn.execute(
                    f"SELECT COUNT(*) FROM {tbl} WHERE session_id='norm-1'"  # noqa: S608  # tbl is from a literal tuple; identifiers cannot be bound
                ).fetchone()[0],
                1,
            )
        # runs and dispatches are NOT touched by the purge
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0], 1
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM dispatches").fetchone()[0], 1
        )

    def test_purge_tmp_sessions_dry_run_default_then_apply(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        tmp_t = os.path.join(tempfile.gettempdir(), "atlas-omp-abc", "t.jsonl")
        for sid, path in (
            ("t1", tmp_t),
            ("real", "/home/u/.claude/projects/x/real.jsonl"),
            # shares the temp dir's name as a prefix only: must NOT match
            ("sib", tempfile.gettempdir() + "-sibling/s.jsonl"),
        ):
            atlas_db.upsert_session_log(
                self.conn, sid, project_id=pid, transcript_path=path, cwd="/repo/x"
            )
            self._seed_session_children(sid)
            rid = atlas_db.start_run(self.conn, pid, sid)
            atlas_db.log_dispatch(self.conn, rid, "atlas:worker")
            atlas_db.finalize_run(self.conn, rid)
        tables = (
            "session_logs",
            "messages",
            "tool_calls",
            "runs",
            "dispatches",
            "metrics",
        )

        def count(t):
            return self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: S608  # t is from a literal tuple; identifiers cannot be bound

        before = {t: count(t) for t in tables}
        counts = atlas_db.purge_tmp_sessions(self.conn)  # dry run is the default
        self.assertEqual(
            (counts["session_logs"], counts["runs"], counts["dispatches"]), (1, 1, 1)
        )
        self.assertEqual(before, {t: count(t) for t in tables})
        atlas_db.purge_tmp_sessions(self.conn, apply=True)
        left = {r[0] for r in self.conn.execute("SELECT session_id FROM session_logs")}
        self.assertEqual(left, {"real", "sib"})
        for t in ("messages", "tool_calls", "runs"):
            self.assertEqual(
                self.conn.execute(
                    f"SELECT COUNT(*) FROM {t} WHERE session_id='t1'"  # noqa: S608  # t is from a literal tuple; identifiers cannot be bound
                ).fetchone()[0],
                0,
            )
        self.assertEqual(count("dispatches"), 2)

    def test_purge_observer_sessions_noop_when_none(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.upsert_session_log(
            self.conn,
            "norm-1",
            project_id=pid,
            transcript_path="/home/u/.claude/projects/repo-x/norm-1.jsonl",
            cwd="/repo/x",
        )
        self._seed_session_children("norm-1")
        counts = atlas_db.purge_observer_sessions(self.conn)
        self.assertEqual(
            counts,
            {**{t: 0 for t in atlas_db._SESSION_CHILD_TABLES}, "session_logs": 0},
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM session_logs").fetchone()[0], 1
        )


class OrchestratingMarkerTest(unittest.TestCase):
    def setUp(self):
        import os
        import tempfile

        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")

    def _conn(self):
        c = atlas_db.connect(self.db)
        atlas_db.init(c)
        return c

    def test_default_run_is_not_orchestrating(self):
        c = self._conn()
        pid = atlas_db.register_project(c, "/repo/x")
        atlas_db.start_run(c, pid, "sess-A")
        self.assertFalse(atlas_db.is_orchestrating(c, "sess-A"))

    def test_mark_sets_flag(self):
        c = self._conn()
        pid = atlas_db.register_project(c, "/repo/x")
        atlas_db.start_run(c, pid, "sess-B")
        atlas_db.mark_orchestrating(c, "sess-B")
        self.assertTrue(atlas_db.is_orchestrating(c, "sess-B"))

    def test_mark_creates_run_when_none(self):
        c = self._conn()
        rid = atlas_db.mark_orchestrating(c, "sess-C", cwd=self.tmp)
        self.assertIsNotNone(rid)
        self.assertTrue(atlas_db.is_orchestrating(c, "sess-C"))

    def test_unknown_session_is_not_orchestrating(self):
        c = self._conn()
        self.assertFalse(atlas_db.is_orchestrating(c, "no-such-session"))


class UncoveredPathsTest(unittest.TestCase):
    """Cover source paths in atlas_db.py not exercised by the suites above."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.path)
        atlas_db.init(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_register_project_keeps_temp_dirs_out_of_a_durable_ledger(self):
        project = os.path.join(self.tmp, "proj")
        # a throwaway ledger (this suite's) still takes throwaway projects
        self.assertIsNotNone(atlas_db.register_project(self.conn, project))
        # a ledger outside every temp root does not
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(__file__))) as d:
            durable = atlas_db.connect(os.path.join(d, "atlas.db"))
            try:
                atlas_db.init(durable)
                self.assertIsNone(atlas_db.register_project(durable, project))
                self.assertIsNotNone(atlas_db.register_project(durable, "/repo/x"))
            finally:
                durable.close()

    def test_db_path_respects_atlas_db_env(self):
        # The ATLAS_DB branch of db_path() (line 90).
        with patch.dict(os.environ, {"ATLAS_DB": "/custom/path/atlas.db"}):
            self.assertEqual(atlas_db.db_path(), "/custom/path/atlas.db")
        env_copy = {
            k: v for k, v in os.environ.items() if k not in ("ATLAS_DB", "ATLAS_HOME")
        }
        with patch.dict(os.environ, env_copy, clear=True):
            self.assertEqual(
                atlas_db.db_path(), os.path.expanduser("~/.atlas/atlas.db")
            )
        # ATLAS_HOME alone relocates the DB; ATLAS_DB still wins over it
        with patch.dict(os.environ, {**env_copy, "ATLAS_HOME": "/h/x"}, clear=True):
            self.assertEqual(atlas_db.db_path(), "/h/x/atlas.db")
        with patch.dict(
            os.environ,
            {**env_copy, "ATLAS_HOME": "/h/x", "ATLAS_DB": "/e/a.db"},
            clear=True,
        ):
            self.assertEqual(atlas_db.db_path(), "/e/a.db")

    def test_init_migrates_pre_kind_pre_orchestrating_runs(self):
        # A DB whose `runs` table predates the kind/orchestrating columns: the
        # ALTER TABLE statements in init() succeed (lines 110, 115) rather than
        # hitting the OperationalError except branch.
        raw_path = os.path.join(self.tmp, "old_runs.db")
        raw = atlas_db.connect(raw_path)
        raw.executescript(
            "CREATE TABLE runs ("
            "  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, session_id TEXT,"
            "  started_at REAL, ended_at REAL, wall_clock_s REAL,"
            "  task_summary TEXT, model TEXT);"
        )
        raw.commit()
        cols_before = {r[1] for r in raw.execute("PRAGMA table_info(runs)")}
        self.assertNotIn("kind", cols_before)
        self.assertNotIn("orchestrating", cols_before)
        atlas_db.init(raw)  # ALTER succeeds -> commit on lines 110 and 115
        cols_after = {r[1] for r in raw.execute("PRAGMA table_info(runs)")}
        self.assertIn("kind", cols_after)
        self.assertIn("orchestrating", cols_after)
        raw.close()

    def test_write_orchestration_sentinel_swallows_errors(self):
        # _write_orchestration_sentinel is best-effort: a raised OSError must
        # be swallowed (lines 233-234) and mark_orchestrating still succeed.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.start_run(self.conn, pid, "sess-sentinel")
        with patch("atlas_db.os.makedirs", side_effect=OSError("denied")):
            rid = atlas_db.mark_orchestrating(self.conn, "sess-sentinel", cwd=self.tmp)
        self.assertIsNotNone(rid)
        self.assertTrue(atlas_db.is_orchestrating(self.conn, "sess-sentinel"))

    def test_sentinel_walks_up_to_project_root(self):
        # A session cwd deep inside a repo (e.g. a plugin source checkout) must
        # never grow its own .atlas/.run tree: the sentinel belongs at the
        # project root, next to the board and findings the rest of the system
        # reads. Writing it at the raw cwd made find_root() stop there and sent
        # the durable todo board into product source (5.27.0 live-install fail).
        deep = os.path.join(self.tmp, "repo", "a", "b", "c")
        os.makedirs(deep)
        git_dir = os.path.join(self.tmp, "repo", ".git")
        os.makedirs(git_dir)
        atlas_db._write_orchestration_sentinel(deep)
        sentinel = os.path.join(
            self.tmp, "repo", ".atlas", ".run", "atlas-orchestrate.active"
        )
        self.assertTrue(os.path.exists(sentinel))
        self.assertFalse(os.path.exists(os.path.join(deep, ".atlas")))

    def test_sentinel_not_written_without_any_marker(self):
        # A plain directory is not a project: .atlas is itself a project marker, so
        # writing the sentinel there would turn it into one.
        deep = os.path.join(self.tmp, "nomarker", "x")
        os.makedirs(deep)
        atlas_db._write_orchestration_sentinel(deep)
        self.assertFalse(os.path.exists(os.path.join(deep, ".atlas")))

    def test_run_metrics_empty_for_missing_run(self):
        # No metrics row -> {} (line 337).
        self.assertEqual(atlas_db.run_metrics(self.conn, 999999), {})

    def test_is_shipping_agent_rejects_falsy(self):
        # Empty/None agent_type -> False (line 353).
        self.assertFalse(atlas_db.is_shipping_agent(""))
        self.assertFalse(atlas_db.is_shipping_agent(None))

    def test_dispatch_waves_advances_sliding_window(self):
        # Timestamps spanning beyond window_s force the j pointer forward
        # (line 491). Two clusters of two => peak 2, waves 2.
        ts = [0.0, 5.0, 20.0, 25.0]
        peak, waves = atlas_db._dispatch_waves(ts, window_s=10.0)
        self.assertEqual(peak, 2)
        self.assertEqual(waves, 2)

    def test_dispatch_waves_window_start_moves_one_dispatch_at_a_time(self):
        """After a long gap the window must start at the first dispatch inside
        it, so the pair at 20s and 21s still counts as one wave of two."""
        self.assertEqual(
            atlas_db._dispatch_waves([0.0, 20.0, 21.0], window_s=10.0), (2, 1)
        )

    def test_dispatch_waves_empty(self):
        self.assertEqual(atlas_db._dispatch_waves([], window_s=10.0), (0, 0))

    # --- asset/context audit lens --------------------------------------------

    def test_record_asset_verdicts_skips_keep_and_persists(self):
        # keep verdicts are skipped; non-keep are persisted (lines 550-572).
        pid = atlas_db.register_project(self.conn, "/repo/x")
        assets = [
            {"kind": "file", "key": "keep.py", "tags": ["src"], "verdict": "keep"},
            {
                "kind": "file",
                "key": "stale.py",
                "tags": ["src", "old"],
                "verdict": "remove",
                "est_tokens": 500,
            },
            {"kind": "file", "key": "move.py", "tags": [], "verdict": "relocate"},
        ]
        atlas_db.record_asset_verdicts(self.conn, pid, assets)
        rows = self.conn.execute(
            "SELECT kind, key, tags, verdict, est_tokens FROM asset_verdicts "
            "ORDER BY key"
        ).fetchall()
        self.assertEqual(len(rows), 2)  # keep.py skipped
        self.assertEqual(rows[0][0], "file")
        self.assertEqual({r[1] for r in rows}, {"stale.py", "move.py"})
        # est_tokens defaults to 0 when absent (move.py).
        tokens = {r[1]: r[4] for r in rows}
        self.assertEqual(tokens["stale.py"], 500)
        self.assertEqual(tokens["move.py"], 0)

    def test_record_asset_verdicts_replaces_unapplied(self):
        # A second verdict for the same (project, kind, key) with applied=0 and
        # restored=0 replaces the prior row (idempotent per the docstring).
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.record_asset_verdicts(
            self.conn, pid, [{"kind": "file", "key": "a.py", "verdict": "remove"}]
        )
        atlas_db.record_asset_verdicts(
            self.conn, pid, [{"kind": "file", "key": "a.py", "verdict": "relocate"}]
        )
        rows = self.conn.execute(
            "SELECT verdict FROM asset_verdicts WHERE key='a.py'"
        ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "relocate")

    def test_mark_asset_applied(self):
        # Lines 576-579.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.record_asset_verdicts(
            self.conn, pid, [{"kind": "file", "key": "a.py", "verdict": "remove"}]
        )
        atlas_db.mark_asset_applied(self.conn, "file", "a.py")
        applied = self.conn.execute(
            "SELECT applied FROM asset_verdicts WHERE key='a.py'"
        ).fetchone()[0]
        self.assertEqual(applied, 1)

    def test_note_asset_restore_and_suppressed(self):
        # Lines 585-596: restore flag + suppressed_assets set.
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.record_asset_verdicts(
            self.conn, pid, [{"kind": "file", "key": "a.py", "verdict": "remove"}]
        )
        atlas_db.note_asset_restore(self.conn, "file", "a.py")
        self.assertEqual(atlas_db.suppressed_assets(self.conn), {("file", "a.py")})

    def test_suppressed_assets_empty(self):
        self.assertEqual(atlas_db.suppressed_assets(self.conn), set())

    def test_asset_audit_summary_rates_false_positives(self):
        # Lines 601-608. 3 verdicts, 2 applied, 1 restored (of the applied).
        pid = atlas_db.register_project(self.conn, "/repo/x")
        for key in ("a.py", "b.py", "c.py"):
            atlas_db.record_asset_verdicts(
                self.conn, pid, [{"kind": "file", "key": key, "verdict": "remove"}]
            )
        atlas_db.mark_asset_applied(self.conn, "file", "a.py")
        atlas_db.mark_asset_applied(self.conn, "file", "b.py")
        atlas_db.note_asset_restore(self.conn, "file", "a.py")
        summary = atlas_db.asset_audit_summary(self.conn)
        self.assertEqual(summary["verdicts"], 3)
        self.assertEqual(summary["applied"], 2)
        self.assertEqual(summary["restored"], 1)
        self.assertEqual(summary["false_positive_rate"], 0.5)

    def test_asset_audit_summary_zero_applied(self):
        # No applied verdicts -> false_positive_rate 0.0 (not a div-by-zero).
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.record_asset_verdicts(
            self.conn, pid, [{"kind": "file", "key": "a.py", "verdict": "remove"}]
        )
        summary = atlas_db.asset_audit_summary(self.conn)
        self.assertEqual(summary["applied"], 0)
        self.assertEqual(summary["false_positive_rate"], 0.0)

    # --- session-log mirror write/read helpers -------------------------------

    def test_session_cursor_new_and_existing(self):
        # Lines 621-625. New session -> (0, 0); existing -> stored values.
        self.assertEqual(atlas_db.session_cursor(self.conn, "never-seen"), (0, 0))
        atlas_db.upsert_session_log(
            self.conn, "s-cur", cursor_bytes=128, file_size=4096
        )
        self.assertEqual(atlas_db.session_cursor(self.conn, "s-cur"), (128, 4096))

    def test_update_tool_result(self):
        # Line 722: join a tool_result back onto its tool_use row.
        atlas_db.insert_tool_call(
            self.conn,
            "s-utr",
            {
                "tool_use_id": "tu-1",
                "kind": "builtin",
                "target": "Read",
                "is_error": 0,
            },
        )
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 999)
        row = self.conn.execute(
            "SELECT is_error, result_bytes FROM tool_calls WHERE tool_use_id='tu-1'"
        ).fetchone()
        self.assertEqual(row[0], 1)
        self.assertEqual(row[1], 999)

    def test_refresh_session_aggregates(self):
        # Lines 763-776: recompute counts/totals from child rows.
        sid = "s-agg"
        atlas_db.upsert_session_log(self.conn, sid)
        atlas_db.insert_message(
            self.conn,
            sid,
            {
                "uuid": "m1",
                "role": "assistant",
                "input_tokens": 100,
                "output_tokens": 50,
                "cache_read_tokens": 30,
                "cache_creation_tokens": 10,
            },
        )
        atlas_db.insert_message(
            self.conn,
            sid,
            {"uuid": "m2", "role": "assistant", "input_tokens": 20},
        )
        atlas_db.insert_tool_call(
            self.conn,
            sid,
            {"tool_use_id": "t1", "kind": "builtin", "target": "Read", "is_error": 1},
        )
        atlas_db.insert_user_prompt(
            self.conn, sid, {"uuid": "p1", "text": "hi", "char_len": 2, "norm": "hi"}
        )
        atlas_db.insert_signal(
            self.conn,
            sid,
            {"message_uuid": "m1", "signal_type": "user_correction"},
        )
        atlas_db.refresh_session_aggregates(self.conn, sid)
        row = self.conn.execute(
            "SELECT message_count, user_prompt_count, tool_call_count, error_count, "
            "input_tokens, output_tokens, cache_read_tokens, cache_creation_tokens "
            "FROM session_logs WHERE session_id=?",
            (sid,),
        ).fetchone()
        self.assertEqual(row[0], 2)  # messages
        self.assertEqual(row[1], 1)  # user prompts
        self.assertEqual(row[2], 1)  # tool calls
        self.assertEqual(row[3], 1)  # errors
        self.assertEqual(row[4], 120)  # input_tokens summed
        self.assertEqual(row[5], 50)  # output_tokens
        self.assertEqual(row[6], 30)  # cache_read_tokens
        self.assertEqual(row[7], 10)  # cache_creation_tokens

    def test_reset_session_rows(self):
        # Lines 782-784: drop a session's child rows for a clean re-ingest.
        sid = "s-reset"
        atlas_db.upsert_session_log(self.conn, sid)
        for _tbl_seeder in (("m1", "t1", "p1"),):
            atlas_db.insert_message(self.conn, sid, {"uuid": "m1", "role": "assistant"})
            atlas_db.insert_tool_call(
                self.conn, sid, {"tool_use_id": "t1", "kind": "builtin", "target": "R"}
            )
            atlas_db.insert_user_prompt(
                self.conn, sid, {"uuid": "p1", "text": "x", "char_len": 1}
            )
            atlas_db.insert_signal(
                self.conn, sid, {"message_uuid": "m1", "signal_type": "x"}
            )
        atlas_db.reset_session_rows(self.conn, sid)
        for tbl in ("messages", "tool_calls", "user_prompts", "signals"):
            self.assertEqual(
                self.conn.execute(
                    f"SELECT COUNT(*) FROM {tbl} WHERE session_id=?", (sid,)  # noqa: S608  # tbl is from a literal tuple; value is bound
                ).fetchone()[0],
                0,
            )
        # session_logs row itself is retained.
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM session_logs WHERE session_id=?", (sid,)
            ).fetchone()[0],
            1,
        )

    # --- session-log read path (the sextant forensics lens) ------------------

    def _seed_read_path(self):
        """Seed two sessions across two projects for tool_usage / context health."""
        pid_a = atlas_db.register_project(self.conn, "/repo/a")
        pid_b = atlas_db.register_project(self.conn, "/repo/b")
        # Each row gets a unique tool_use_id (insert_tool_call is INSERT OR IGNORE
        # on tool_use_id, so a shared id would dedupe the second insert).
        rows = (
            ("sess-a", pid_a, None, "builtin", "Read", 0, "tu-a-read-1"),
            ("sess-a", pid_a, None, "builtin", "Read", 1, "tu-a-read-2"),
            ("sess-a", pid_a, None, "skill", "atlas-harden", 0, "tu-a-skill-1"),
            ("sess-b", pid_b, "context-mode", "mcp", "ctx_search", 0, "tu-b-ctx"),
            ("sess-b", pid_b, "claude-mem", "mcp", "mem_search", 1, "tu-b-mem"),
            ("sess-b", pid_b, "ponytail", "mcp", "ponytail", 0, "tu-b-pony"),
        )
        for sid, pid, server, kind, target, err, tuid in rows:
            atlas_db.upsert_session_log(self.conn, sid, project_id=pid)
            atlas_db.insert_tool_call(
                self.conn,
                sid,
                {
                    "tool_use_id": tuid,
                    "kind": kind,
                    "target": target,
                    "server": server,
                    "is_error": err,
                    "input_bytes": 100,
                },
            )
        # Token totals on session_logs via refresh.
        atlas_db.insert_message(
            self.conn,
            "sess-a",
            {
                "uuid": "ma1",
                "role": "assistant",
                "input_tokens": 300,
                "cache_read_tokens": 700,
                "cache_creation_tokens": 50,
                "output_tokens": 40,
            },
        )
        atlas_db.insert_message(
            self.conn,
            "sess-b",
            {"uuid": "mb1", "role": "assistant", "input_tokens": 200},
        )
        atlas_db.refresh_session_aggregates(self.conn, "sess-a")
        atlas_db.refresh_session_aggregates(self.conn, "sess-b")
        return pid_a, pid_b

    def test_tool_usage_unfiltered_and_filters(self):
        # Lines 837-838 (_rows) and 844-862 (tool_usage) with kind + project_id.
        pid_a, _pid_b = self._seed_read_path()
        all_rows = atlas_db.tool_usage(self.conn)
        # 5 distinct (kind, target, server) groups: builtin Read x1,
        # skill x1, and 3 distinct mcp servers.
        self.assertEqual(len(all_rows), 5)
        # Filter by kind builtin -> Read group with calls=2, errors=1.
        builtin = atlas_db.tool_usage(self.conn, kind="builtin")
        self.assertEqual(len(builtin), 1)
        self.assertEqual(builtin[0]["calls"], 2)
        self.assertEqual(builtin[0]["errors"], 1)
        self.assertEqual(builtin[0]["sessions"], 1)
        self.assertEqual(builtin[0]["input_bytes"], 200)
        # Filter by project_a -> only sess-a rows (builtin Read x2, skill x1).
        proj_a = atlas_db.tool_usage(self.conn, project_id=pid_a)
        self.assertEqual(len(proj_a), 2)
        self.assertEqual({r["kind"] for r in proj_a}, {"builtin", "skill"})

    def test_context_tool_health(self):
        # Lines 869-884: cache hit ratio + per-server mcp tool health.
        self._seed_read_path()
        health = atlas_db.context_tool_health(self.conn)
        # cache_read=700, fresh_input=300+200=500 -> 700/1200.
        self.assertEqual(health["cache_read_tokens"], 700)
        self.assertEqual(health["fresh_input_tokens"], 500)
        self.assertEqual(health["cache_hit_ratio"], round(700 / 1200, 3))
        self.assertEqual(health["cache_creation_tokens"], 50)
        self.assertEqual(health["output_tokens"], 40)
        ctx = health["context_tools"]
        self.assertIn("context-mode", ctx)
        self.assertIn("claude-mem", ctx)
        self.assertIn("ponytail", ctx)
        self.assertEqual(ctx["claude-mem"]["errors"], 1)
        self.assertEqual(ctx["context-mode"]["calls"], 1)

    def test_context_tool_health_zero_denominator(self):
        # No session_logs token rows -> denom 0 -> cache_hit_ratio 0.0.
        health = atlas_db.context_tool_health(self.conn)
        self.assertEqual(health["cache_hit_ratio"], 0.0)
        self.assertEqual(health["context_tools"], {})

    def test_context_tool_health_agent_filter(self):
        # Codex and claude token regimes must not blend: agent= scopes both
        # the token totals and the mcp tool rows to that harness's sessions.
        self._seed_read_path()
        atlas_db.upsert_session_log(self.conn, "sess-b", agent="codex")
        blended = atlas_db.context_tool_health(self.conn)
        codex = atlas_db.context_tool_health(self.conn, agent="codex")
        claude = atlas_db.context_tool_health(self.conn, agent="claude")
        self.assertEqual(
            codex["cache_read_tokens"] + claude["cache_read_tokens"],
            blended["cache_read_tokens"],
        )
        self.assertNotEqual(codex["cache_read_tokens"], blended["cache_read_tokens"])
        self.assertIn("context-mode", codex["context_tools"])
        self.assertEqual(claude["context_tools"], {})

    def test_signal_rollup_and_counts(self):
        # Lines 898-909 (signal_rollup) and 914 (signal_counts).
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.upsert_session_log(self.conn, "sess-s1", project_id=pid)
        atlas_db.upsert_session_log(self.conn, "sess-s2", project_id=pid)
        for sid, mu, stype, ts in (
            ("sess-s1", "m1", "user_correction", 100.0),
            ("sess-s1", "m2", "assumption_admission", 90.0),
            ("sess-s2", "m3", "user_correction", 80.0),
        ):
            atlas_db.insert_signal(
                self.conn,
                sid,
                {
                    "message_uuid": mu,
                    "signal_type": stype,
                    "ts": ts,
                    "snippet": "s-" + stype,
                },
            )
        # rollup, no filter: most-recent first.
        all_r = atlas_db.signal_rollup(self.conn)
        self.assertEqual(len(all_r), 3)
        self.assertEqual(all_r[0]["session_id"], "sess-s1")  # ts=100 highest
        self.assertEqual(all_r[0]["root_path"], "/repo/x")
        # rollup with signal_type filter.
        corr = atlas_db.signal_rollup(self.conn, signal_type="user_correction")
        self.assertEqual(len(corr), 2)
        self.assertEqual({r["signal_type"] for r in corr}, {"user_correction"})
        # counts per type with project count.
        counts = atlas_db.signal_counts(self.conn)
        by_type = {r["signal_type"]: r for r in counts}
        self.assertEqual(by_type["user_correction"]["n"], 2)
        self.assertEqual(by_type["user_correction"]["projects"], 1)
        self.assertEqual(by_type["assumption_admission"]["n"], 1)

    def test_repeated_prompts(self):
        # Line 928: normalized prompts recurring across sessions.
        long_norm = "please review the changes"  # length >= 12
        for sid in ("sess-r1", "sess-r2", "sess-r3"):
            atlas_db.insert_user_prompt(
                self.conn,
                sid,
                {
                    "uuid": f"u-{sid}",
                    "text": long_norm,
                    "char_len": len(long_norm),
                    "norm": long_norm,
                },
            )
        # Below-threshold norm (short) must NOT be returned.
        short = "ok"
        atlas_db.insert_user_prompt(
            self.conn,
            "sess-r1",
            {"uuid": "u-short", "text": short, "char_len": 2, "norm": short},
        )
        rows = atlas_db.repeated_prompts(self.conn, min_count=3)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["norm"], long_norm)
        self.assertEqual(rows[0]["n"], 3)
        self.assertEqual(rows[0]["sessions"], 3)

    def test_repeated_prompts_below_min_count(self):
        atlas_db.insert_user_prompt(
            self.conn,
            "sess-x",
            {
                "uuid": "u1",
                "text": "do the thing now",
                "char_len": 15,
                "norm": "do the thing now",
            },
        )
        self.assertEqual(atlas_db.repeated_prompts(self.conn, min_count=2), [])

    def test_idle_assets(self):
        # Lines 942-948: known keys never invoked are reported idle.
        atlas_db.insert_tool_call(
            self.conn,
            "sess-idle",
            {"tool_use_id": "t1", "kind": "skill", "target": "atlas-harden"},
        )
        atlas_db.insert_tool_call(
            self.conn,
            "sess-idle",
            {"tool_use_id": "t2", "kind": "skill", "target": "atlas-refactor"},
        )
        idle = atlas_db.idle_assets(
            self.conn,
            "skill",
            ["atlas-harden", "atlas-refactor", "atlas-wiki"],
        )
        self.assertEqual(idle, ["atlas-wiki"])


class ChronicleInsightsTest(unittest.TestCase):
    """Chronicle/insights schema: facets, friction_events, findings, and the
    additive improvements columns."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.path)
        atlas_db.init(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_fresh_db_gets_chronicle_tables(self):
        names = {
            r[0]
            for r in self.conn.execute(
                "select name from sqlite_master where type='table'"
            )
        }
        self.assertTrue({"facets", "friction_events", "findings"} <= names)

    def test_chronicle_migration_is_idempotent(self):
        atlas_db.init(self.conn)  # second call
        atlas_db.init(self.conn)  # third call
        names = {
            r[0]
            for r in self.conn.execute(
                "select name from sqlite_master where type='table'"
            )
        }
        self.assertTrue({"facets", "friction_events", "findings"} <= names)
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(improvements)")}
        self.assertIn("verdict", cols)

    def test_improvements_migration_from_old_schema_preserves_rows(self):
        # A DB whose `improvements` table predates the finding/remeasure
        # columns: init() must ALTER it additively, keeping existing rows.
        path = os.path.join(self.tmp, "old_improvements.db")
        raw = atlas_db.connect(path)
        raw.executescript(
            "CREATE TABLE improvements ("
            "  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, ts REAL,"
            "  dimension TEXT, baseline TEXT, target TEXT, note TEXT);"
        )
        raw.execute(
            "INSERT INTO improvements(run_id,ts,dimension,baseline,target,note) "
            "VALUES(1,100.0,'parallelism','0 waves','>=3 waves','fan out')"
        )
        raw.commit()
        cols_before = {r[1] for r in raw.execute("PRAGMA table_info(improvements)")}
        self.assertNotIn("verdict", cols_before)
        atlas_db.init(raw)  # must not raise; adds the columns
        cols_after = {r[1] for r in raw.execute("PRAGMA table_info(improvements)")}
        for col in atlas_db.IMPROVEMENT_REMEASURE_COLUMNS:
            self.assertIn(col, cols_after)
        row = raw.execute(
            "SELECT run_id, dimension, baseline, target, note FROM improvements"
        ).fetchone()
        self.assertEqual(row, (1, "parallelism", "0 waves", ">=3 waves", "fan out"))
        self.assertEqual(
            raw.execute("SELECT COUNT(*) FROM improvements").fetchone()[0], 1
        )
        atlas_db.init(raw)  # idempotent second call on the migrated DB
        raw.close()

    def test_upsert_facet_roundtrip_and_pending(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        atlas_db.upsert_facet(
            self.conn,
            "sess-f1",
            project_id=pid,
            message_count=10,
            tool_call_count=5,
            verifier_coverage=0.5,
        )
        row = self.conn.execute(
            "SELECT project_id, message_count, tool_call_count, verifier_coverage, "
            "enriched_at FROM facets WHERE session_id='sess-f1'"
        ).fetchone()
        self.assertEqual(row, (pid, 10, 5, 0.5, None))
        # still pending (enriched_at IS NULL)
        pending = atlas_db.pending_facets(self.conn)
        self.assertEqual([p["session_id"] for p in pending], ["sess-f1"])
        # a second upsert enriches it; absent keys keep their stored value.
        atlas_db.upsert_facet(
            self.conn,
            "sess-f1",
            enriched_at=200.0,
            underlying_goal="ship the chronicle schema",
        )
        row2 = self.conn.execute(
            "SELECT message_count, enriched_at, underlying_goal FROM facets "
            "WHERE session_id='sess-f1'"
        ).fetchone()
        self.assertEqual(row2, (10, 200.0, "ship the chronicle schema"))
        self.assertEqual(atlas_db.pending_facets(self.conn), [])

    def test_record_friction_roundtrip(self):
        fid = atlas_db.record_friction(
            self.conn, "sess-fr", "gate_block", weight=2.0, snippet="blocked at gate"
        )
        row = self.conn.execute(
            "SELECT session_id, category, weight, snippet FROM friction_events "
            "WHERE id=?",
            (fid,),
        ).fetchone()
        self.assertEqual(row, ("sess-fr", "gate_block", 2.0, "blocked at gate"))

    def test_friction_events_has_attribution_columns(self):
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(friction_events)")]
        for c in ("role", "gate_letter", "tool_name"):
            self.assertIn(c, cols)

    def test_record_friction_positional_leaves_attribution_null(self):
        fid = atlas_db.record_friction(self.conn, "s-pos", "cat", 1.5, "snip", 123.0)
        row = self.conn.execute(
            "SELECT weight, snippet, ts, role, gate_letter, tool_name "
            "FROM friction_events WHERE id=?",
            (fid,),
        ).fetchone()
        self.assertEqual(row, (1.5, "snip", 123.0, None, None, None))

    def test_record_friction_attribution_roundtrip(self):
        fid = atlas_db.record_friction(
            self.conn, "s-kw", "gate_block", role="implementer", gate_letter="m", tool_name="Edit"
        )
        row = self.conn.execute(
            "SELECT role, gate_letter, tool_name FROM friction_events WHERE id=?", (fid,)
        ).fetchone()
        self.assertEqual(row, ("implementer", "m", "Edit"))

    def test_init_adds_improvement_windows_to_db_stamped_4(self):
        # Regression: a DB stamped 4 skipped init(), so --remeasure crashed on
        # "no such column: remeasure_window_start".
        import sqlite3

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "v4.db")
            old = sqlite3.connect(path)
            old.executescript(
                "CREATE TABLE improvements (id INTEGER PRIMARY KEY, run_id INTEGER,"
                " ts REAL, dimension TEXT, baseline TEXT, target TEXT, note TEXT);"
                "PRAGMA user_version=4;"
            )
            old.commit()
            old.close()
            conn = atlas_db.connect(path)
            try:
                atlas_db.init(conn, backfill=False)
                cols = {r[1] for r in conn.execute("PRAGMA table_info(improvements)")}
                version = conn.execute("PRAGMA user_version").fetchone()[0]
            finally:
                conn.close()
        for col in ("remeasure_window_start", "remeasure_window_end", "verdict_reason"):
            self.assertIn(col, cols)
        self.assertEqual(version, atlas_db.SCHEMA_VERSION)

    def test_init_migrates_v1_friction_events_idempotently(self):
        import sqlite3
        import tempfile

        path = os.path.join(tempfile.mkdtemp(), "old.db")
        old = sqlite3.connect(path)
        old.executescript(
            "CREATE TABLE friction_events (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " session_id TEXT, category TEXT, weight REAL, snippet TEXT, ts REAL);"
            "INSERT INTO friction_events(session_id,category,weight,snippet,ts)"
            " VALUES('old','c',1.0,'s',1.0);"
            "PRAGMA user_version=1;"
        )
        old.commit()
        old.close()
        conn = atlas_db.connect(path)
        atlas_db.init(conn)
        self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], atlas_db.SCHEMA_VERSION)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(friction_events)")]
        self.assertEqual(cols[-3:], ["role", "gate_letter", "tool_name"])
        self.assertEqual(
            conn.execute(
                "SELECT role, gate_letter, tool_name FROM friction_events"
            ).fetchall(),
            [(None, None, None)],
        )
        atlas_db.init(conn)  # second run is a no-op
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM friction_events").fetchone()[0], 1)
        conn.close()

    def test_upsert_finding_fingerprint_dedupes(self):
        fid1 = atlas_db.upsert_finding(
            self.conn,
            "fp-1",
            dimension="security",
            severity="high",
            title="hardcoded secret",
            proposed_action="move to env",
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0], 1
        )
        # Re-upserting the same fingerprint updates the row, not a duplicate.
        fid2 = atlas_db.upsert_finding(
            self.conn,
            "fp-1",
            severity="critical",
        )
        self.assertEqual(fid1, fid2)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0], 1
        )
        row = self.conn.execute(
            "SELECT severity, title, status FROM findings WHERE id=?", (fid1,)
        ).fetchone()
        self.assertEqual(row, ("critical", "hardcoded secret", "open"))

    def test_upsert_finding_never_clobbers_decision_status(self):
        """A re-mine refreshes evidence but must not reset a decided finding
        back to open (upsert_finding passes status='open' by default, and the
        conflict update used to write it, silently undoing user decisions)."""
        fid = atlas_db.upsert_finding(
            self.conn, "fp-decide", dimension="perf", title="t1"
        )
        atlas_db.set_finding_status(self.conn, fid, "accepted", decided_at=42.0)
        atlas_db.upsert_finding(
            self.conn,
            "fp-decide",
            dimension="perf",
            title="t2",  # re-mine
        )
        row = self.conn.execute(
            "SELECT status, decided_at, title, created_at FROM findings WHERE id=?",
            (fid,),
        ).fetchone()
        self.assertEqual(row[0], "accepted")
        self.assertEqual(row[1], 42.0)
        self.assertEqual(row[2], "t2")  # evidence DID refresh
        created = self.conn.execute(
            "SELECT created_at FROM findings WHERE id=?", (fid,)
        ).fetchone()[0]
        atlas_db.upsert_finding(
            self.conn, "fp-decide", dimension="perf", title="t3", created_at=1.0
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT created_at FROM findings WHERE id=?", (fid,)
            ).fetchone()[0],
            created,
        )

    def test_set_finding_status(self):
        fid = atlas_db.upsert_finding(self.conn, "fp-2", dimension="perf", title="t")
        atlas_db.set_finding_status(self.conn, fid, "accepted", decided_at=50.0)
        row = self.conn.execute(
            "SELECT status, decided_at, applied_at FROM findings WHERE id=?", (fid,)
        ).fetchone()
        self.assertEqual(row, ("accepted", 50.0, None))
        atlas_db.set_finding_status(self.conn, fid, "applied", applied_at=75.0)
        row2 = self.conn.execute(
            "SELECT status, decided_at, applied_at FROM findings WHERE id=?", (fid,)
        ).fetchone()
        self.assertEqual(row2, ("applied", 50.0, 75.0))  # decided_at untouched

    def test_record_improvement_with_remeasure_fields_and_pending(self):
        pid = atlas_db.register_project(self.conn, "/repo/x")
        rid = atlas_db.start_run(self.conn, pid, "sess-imp")
        fid = atlas_db.upsert_finding(self.conn, "fp-3", dimension="parallelism")
        iid = atlas_db.record_improvement(
            self.conn,
            rid,
            "parallelism",
            "0 waves",
            ">=3 waves",
            "fan out",
            finding_id=fid,
            metric="parallel_waves",
            baseline_value=0.0,
            target_value=3.0,
            measure_after_runs=5,
        )
        row = self.conn.execute(
            "SELECT finding_id, metric, baseline_value, target_value, "
            "measure_after_runs, remeasured_at FROM improvements WHERE id=?",
            (iid,),
        ).fetchone()
        self.assertEqual(row, (fid, "parallel_waves", 0.0, 3.0, 5, None))
        pending = atlas_db.pending_remeasures(self.conn)
        self.assertEqual([p["id"] for p in pending], [iid])
        # a call with no remeasure kwargs still works (existing call sites).
        atlas_db.record_improvement(self.conn, rid, "dim", "b", "t", "n")
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM improvements").fetchone()[0], 2
        )


class MainCliTest(unittest.TestCase):
    """Cover the `if __name__ == '__main__'` CLI entry points in-process.

    Uses runpy.run_path with run_name='__main__' so the guarded block executes
    in this process (and thus under coverage), with ATLAS_DB pointed at a temp
    DB and sys.argv driven per subcommand.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self.script = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "atlas_db.py"
        )

    def _run_cli(self, argv, env_extra=None):
        env = dict(os.environ)
        env["ATLAS_DB"] = self.db
        if env_extra:
            env.update(env_extra)
        out = io.StringIO()
        with (
            patch.object(sys, "argv", argv),
            patch.dict(os.environ, env, clear=False),
            contextlib.redirect_stdout(out),
        ):
            runpy.run_path(self.script, run_name="__main__")
        return out.getvalue()

    def test_main_mark_orchestrating(self):
        # Lines 952-960: mark-orchestrating <session> <cwd>.
        out = self._run_cli(["atlas_db.py", "mark-orchestrating", "sess-cli", self.tmp])
        self.assertIn("orchestrating run", out)
        self.assertIn("sess-cli", out)
        # The run is persisted and flagged.
        c = atlas_db.connect(self.db)
        atlas_db.init(c)
        self.assertTrue(atlas_db.is_orchestrating(c, "sess-cli"))
        c.close()

    def test_main_mark_orchestrating_defaults_cwd(self):
        # No cwd arg -> os.getcwd() default branch (run from tmp so the sentinel stays out of the repo).
        old = os.getcwd()
        os.chdir(self.tmp)
        try:
            out = self._run_cli(["atlas_db.py", "mark-orchestrating", "sess-cwd"])
        finally:
            os.chdir(old)
        self.assertIn("orchestrating run", out)

    def test_main_purge_observer_sessions(self):
        # Lines 962-968: seed an observer session, then purge via CLI.
        c = atlas_db.connect(self.db)
        atlas_db.init(c)
        pid = atlas_db.register_project(c, "/repo/x")
        atlas_db.upsert_session_log(
            c,
            "obs-cli",
            project_id=pid,
            transcript_path="/home/u/.claude-mem/observer-sessions/obs-cli.jsonl",
            cwd="/repo/x",
        )
        atlas_db.insert_message(c, "obs-cli", {"uuid": "m1", "role": "assistant"})
        c.commit()
        c.close()
        out = self._run_cli(["atlas_db.py", "purge-observer-sessions"])
        import json as _json

        counts = _json.loads(out)
        self.assertEqual(counts["messages"], 1)
        self.assertEqual(counts["session_logs"], 1)

    def test_main_record_recall_hit(self):
        # Lines 970-988 happy path: record-recall <session> hit.
        c = atlas_db.connect(self.db)
        atlas_db.init(c)
        pid = atlas_db.register_project(c, "/repo/x")
        rid = atlas_db.start_run(c, pid, "sess-recall")
        c.commit()
        c.close()
        out = self._run_cli(["atlas_db.py", "record-recall", "sess-recall", "hit"])
        self.assertIn("recorded recall hit", out)
        self.assertIn(str(rid), out)
        c = atlas_db.connect(self.db)
        atlas_db.init(c)
        m = atlas_db.run_metrics(c, rid)
        self.assertEqual(m["recall_hits"], 1)
        self.assertEqual(m["recall_misses"], None)
        c.close()

    def test_main_record_recall_miss(self):
        c = atlas_db.connect(self.db)
        atlas_db.init(c)
        pid = atlas_db.register_project(c, "/repo/x")
        rid = atlas_db.start_run(c, pid, "sess-recall-m")
        c.commit()
        c.close()
        out = self._run_cli(["atlas_db.py", "record-recall", "sess-recall-m", "miss"])
        self.assertIn("recorded recall miss", out)
        c = atlas_db.connect(self.db)
        atlas_db.init(c)
        self.assertEqual(atlas_db.run_metrics(c, rid)["recall_misses"], 1)
        c.close()

    def test_main_record_recall_rejects_invalid_outcome(self):
        # Lines 973-979: an outcome word other than hit/miss is rejected.
        out = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(out):
            self._run_cli(["atlas_db.py", "record-recall", "sess-bad", "maybe"])
        self.assertEqual(cm.exception.code, 2)  # S4: a rejected outcome is a failure exit

    def test_main_record_recall_no_run(self):
        # Lines 984-985: session with no run -> recall not recorded.
        out = self._run_cli(["atlas_db.py", "record-recall", "ghost-session", "hit"])
        self.assertIn("no run for session", out)
        self.assertIn("ghost-session", out)

    def test_main_help(self):
        out = self._run_cli(["atlas_db.py", "--help"])
        self.assertIn("Usage", out)

    def test_main_unknown_command_exits_2(self):
        env = dict(os.environ)
        env["ATLAS_DB"] = self.db
        err = io.StringIO()
        with (
            patch.object(sys, "argv", ["atlas_db.py", "bogus-cmd"]),
            patch.dict(os.environ, env, clear=False),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as cm,
        ):
            runpy.run_path(self.script, run_name="__main__")
        self.assertEqual(cm.exception.code, 2)
        self.assertIn("Usage", err.getvalue())


class IngestFilesSchemaTest(unittest.TestCase):
    """`ingest_files` (per-(session, file) ingest cursors) belongs to the
    shared schema, so connect()+init(), doctor and purge all see it."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.path)
        self.addCleanup(self.conn.close)

    def _cols(self):
        return [r[1] for r in self.conn.execute("PRAGMA table_info(ingest_files)")]

    def test_fresh_init_creates_ingest_files(self):
        atlas_db.init(self.conn)
        self.assertEqual(
            self._cols(),
            ["session_id", "path", "cursor_bytes", "size", "row_keys", "updated_at"],
        )

    def test_init_adds_ingest_files_to_a_pre_existing_db(self):
        atlas_db.init(self.conn)
        self.conn.execute("DROP TABLE ingest_files")
        self.conn.execute("PRAGMA user_version=0")  # a legacy DB predates the stamp
        self.conn.commit()
        atlas_db.init(self.conn)  # legacy DB: table missing, init must add it
        self.assertIn("cursor_bytes", self._cols())

    def test_init_keeps_existing_ingest_files_rows(self):
        atlas_db.init(self.conn)
        self.conn.execute(
            "INSERT INTO ingest_files(session_id,path,cursor_bytes) VALUES('s','p',7)"
        )
        self.conn.commit()
        atlas_db.init(self.conn)
        self.assertEqual(
            self.conn.execute("SELECT cursor_bytes FROM ingest_files").fetchone()[0], 7
        )

    def test_purge_observer_sessions_clears_their_ingest_files(self):
        atlas_db.init(self.conn)
        marker = atlas_db.OBSERVER_SESSION_MARKER
        atlas_db.upsert_session_log(
            self.conn, "obs-1", transcript_path=f"/h/{marker}/x.jsonl"
        )
        self.conn.execute(
            "INSERT INTO ingest_files(session_id,path,cursor_bytes) VALUES('obs-1','p',1)"
        )
        self.conn.execute(
            "INSERT INTO ingest_files(session_id,path,cursor_bytes) VALUES('keep','q',1)"
        )
        self.conn.commit()
        atlas_db.purge_observer_sessions(self.conn)
        left = [r[0] for r in self.conn.execute("SELECT session_id FROM ingest_files")]
        self.assertEqual(left, ["keep"])


class ErrorSnippetTest(unittest.TestCase):
    def test_plain_text_is_head_capped(self):
        self.assertEqual(atlas_db.error_snippet_of("a  b\nc"), "a b c")
        self.assertEqual(atlas_db.error_snippet_of("x" * 900), "x" * 500)
        self.assertIsNone(atlas_db.error_snippet_of(""))

    def test_short_traceback_is_unchanged(self):
        text = (
            'Traceback (most recent call last):\n  File "a.py", line 1\nValueError: x'
        )
        self.assertEqual(atlas_db.error_snippet_of(text), " ".join(text.split()))

    def test_long_traceback_keeps_head_and_tail(self):
        frames = "".join(
            f'  File "m{i}.py", line {i}, in f\n    g()\n' for i in range(40)
        )
        text = "Traceback (most recent call last):\n" + frames + "KeyError: 'boom'"
        snip = atlas_db.error_snippet_of(text)
        self.assertIsNotNone(snip)
        assert snip is not None  # noqa: S101  # type narrowing for len()/startswith below
        self.assertLessEqual(len(snip), 500)
        self.assertTrue(snip.startswith("Traceback (most recent call last):"))
        self.assertIn(" ... ", snip)
        self.assertTrue(snip.endswith("KeyError: 'boom'"))
        self.assertIn('File "m39.py"', snip)


class ToolCallDeniedTest(unittest.TestCase):
    """A hook/extension-blocked call never ran. update_tool_result flags it
    `denied` from the result text so the colony miner can drop it from native
    usage; a genuine tool failure is never flagged."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)
        self.addCleanup(self.conn.close)
        atlas_db.insert_tool_call(
            self.conn, "s1", {"tool_use_id": "tu-1", "tool_name": "grep"}
        )

    def _denied(self):
        return self.conn.execute(
            "SELECT denied FROM tool_calls WHERE tool_use_id='tu-1'"
        ).fetchone()[0]

    def test_default_is_not_denied(self):
        self.assertEqual(self._denied(), 0)

    def test_omp_enforcement_deny_text_is_flagged(self):
        atlas_db.update_tool_result(
            self.conn,
            "tu-1",
            1,
            90,
            "Atlas enforcement: use lean-ctx ctx_search instead of grep",
        )
        self.assertEqual(self._denied(), 1)

    def test_recall_gate_text_is_flagged(self):
        atlas_db.update_tool_result(
            self.conn,
            "tu-1",
            1,
            90,
            "[atlas gate] REQUIRED once per session: your first tool call",
        )
        self.assertEqual(self._denied(), 1)

    def test_claude_hook_error_prefix_is_flagged(self):
        atlas_db.update_tool_result(
            self.conn,
            "tu-1",
            1,
            90,
            "PreToolUse:Grep hook error: Atlas enforcement: use ctx_search",
        )
        self.assertEqual(self._denied(), 1)

    def test_ordinary_failure_is_not_flagged(self):
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 4, "boom")
        self.assertEqual(self._denied(), 0)

    def test_textless_update_does_not_clear_an_existing_denied_flag(self):
        atlas_db.update_tool_result(
            self.conn, "tu-1", 1, 90, "Atlas enforcement: use lean-ctx ctx_search"
        )
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 90)  # no text this pass
        self.assertEqual(self._denied(), 1)

    def test_reingest_with_ordinary_text_does_not_set_the_flag(self):
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 4, "boom")
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 4, "boom")
        self.assertEqual(self._denied(), 0)

    def test_text_argument_is_optional(self):
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 999)
        self.assertEqual(self._denied(), 0)

    def test_denied_column_migrates_onto_a_legacy_table(self):
        self.conn.execute("ALTER TABLE tool_calls DROP COLUMN denied")
        self.conn.execute("PRAGMA user_version=0")  # a legacy DB predates the stamp
        self.conn.commit()
        atlas_db.init(self.conn)
        self.assertEqual(self._denied(), 0)

    def _snippet(self, tuid="tu-1"):
        return self.conn.execute(
            "SELECT error_snippet FROM tool_calls WHERE tool_use_id=?", (tuid,)
        ).fetchone()[0]

    def test_omp_dispatch_deny_text_is_flagged(self):
        """omp surfaces a gate denial of a Task dispatch as 'DENY - ...' or
        'Task execution failed: DENY - ...'; neither is a tool failure."""
        atlas_db.update_tool_result(
            self.conn, "tu-1", 1, 90, "DENY - this Task dispatch overrides model"
        )
        self.assertEqual(self._denied(), 1)
        atlas_db.update_tool_result(
            self.conn, "tu-1", 1, 90, "Task execution failed: DENY - 6 inline ops"
        )
        self.assertEqual(self._denied(), 1)

    def test_deny_prefix_must_lead_the_text(self):
        """A real failure that merely mentions DENY mid-text is not a denial."""
        atlas_db.update_tool_result(
            self.conn, "tu-1", 1, 40, "request failed: DENY - from upstream proxy"
        )
        self.assertEqual(self._denied(), 0)

    def test_error_snippet_stored_for_a_real_failure(self):
        atlas_db.update_tool_result(
            self.conn, "tu-1", 1, 30, "Exit code 1\n  grep:   no  such file"
        )
        # whitespace is collapsed so one row is one readable line
        self.assertEqual(self._snippet(), "Exit code 1 grep: no such file")

    def test_error_snippet_is_capped(self):
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 9000, "x" * 9000)
        self.assertEqual(len(self._snippet()), atlas_db.ERROR_SNIPPET_CAP)
        self.assertEqual(atlas_db.ERROR_SNIPPET_CAP, 500)

    def test_no_snippet_for_a_successful_call(self):
        atlas_db.update_tool_result(self.conn, "tu-1", 0, 12, "all good")
        self.assertIsNone(self._snippet())

    def test_denied_row_keeps_the_gate_text(self):
        atlas_db.update_tool_result(
            self.conn, "tu-1", 1, 90, "Atlas enforcement: use lean-ctx ctx_search"
        )
        self.assertEqual(self._denied(), 1)
        self.assertIn("lean-ctx ctx_search", self._snippet())

    def test_textless_update_keeps_an_existing_snippet(self):
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 4, "boom")
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 4)  # codex-style, no text
        self.assertEqual(self._snippet(), "boom")

    def test_error_snippet_column_migrates_onto_a_legacy_table(self):
        """A DB created before error_snippet existed upgrades in place, keeps
        its rows, and the new column starts NULL."""
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 4, "boom")
        self.conn.execute("ALTER TABLE tool_calls DROP COLUMN error_snippet")
        self.conn.execute("PRAGMA user_version=0")  # a legacy DB predates the stamp
        self.conn.commit()
        atlas_db.init(self.conn)
        self.assertIsNone(self._snippet())
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0], 1
        )
        atlas_db.init(self.conn)  # idempotent second run
        atlas_db.update_tool_result(self.conn, "tu-1", 1, 4, "boom")
        self.assertEqual(self._snippet(), "boom")

    def test_tool_usage_separates_denials_from_real_errors(self):
        for i, text in enumerate(
            ["Atlas enforcement: use ctx_search", "Atlas enforcement: use ctx_search"]
        ):
            atlas_db.insert_tool_call(
                self.conn,
                "s1",
                {
                    "tool_use_id": f"d{i}",
                    "tool_name": "Glob",
                    "kind": "builtin",
                    "target": "Glob",
                },
            )
            atlas_db.update_tool_result(self.conn, f"d{i}", 1, 9, text)
        atlas_db.insert_tool_call(
            self.conn,
            "s1",
            {
                "tool_use_id": "r1",
                "tool_name": "Glob",
                "kind": "builtin",
                "target": "Glob",
            },
        )
        atlas_db.update_tool_result(self.conn, "r1", 1, 9, "ENOENT")
        row = next(r for r in atlas_db.tool_usage(self.conn) if r["target"] == "Glob")
        self.assertEqual(
            (row["calls"], row["errors"], row["denied"], row["real_errors"]),
            (3, 3, 2, 1),
        )
        top = atlas_db.top_error_snippets(self.conn, "builtin", "Glob")
        self.assertEqual(top, [{"snippet": "ENOENT", "count": 1}])

    def test_deny_markers_match_what_the_enforcers_emit(self):
        """DENY_MARKERS must stay in lockstep with the deny texts the omp
        extension and the mandate contract actually emit, or real blocks are
        counted as native usage again."""
        import json

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "contracts", "mandates.json")) as f:
            gate = json.load(f)["recallGate"]
        self.assertTrue(atlas_db.is_denied_result(gate))
        with open(os.path.join(root, "omp", "index.ts")) as f:
            index_src = f.read()
        with open(os.path.join(root, "omp", "contracts.ts")) as f:
            contracts_src = f.read()
        # grep/glob deny and exploration-shell deny both open with this prefix
        self.assertIn("`Atlas enforcement: use ", index_src)
        self.assertIn(
            "`Atlas enforcement: this bash command only reads files", contracts_src
        )
        self.assertTrue(
            atlas_db.is_denied_result("Atlas enforcement: use lean-ctx ctx_search")
        )
        self.assertTrue(
            atlas_db.is_denied_result(
                "Atlas enforcement: this bash command only reads files, so use lean-ctx ctx_read"
            )
        )
        # the advisory recall line and the unreachable nudge are not denials
        self.assertFalse(atlas_db.is_denied_result("Recall first: before planning"))
        self.assertFalse(
            atlas_db.is_denied_result("Atlas nudge: for exploration, prefer")
        )


class AgentRoleSpellingTest(unittest.TestCase):
    def test_atlas_role_lands_as_one_value_and_others_are_unchanged(self):
        c = sqlite3.connect(":memory:")
        atlas_db.init(c, backfill=False)
        for role in ("atlas:implementer", "implementer", "armada:armada-security", "Code Reviewer"):
            atlas_db.log_dispatch(c, 1, role)
        self.assertEqual(
            [r[0] for r in c.execute("SELECT agent_type FROM dispatches ORDER BY id")],
            ["implementer", "implementer", "armada:armada-security", "Code Reviewer"],
        )


if __name__ == "__main__":
    unittest.main()


class UnsanctionedInlineOpsTest(unittest.TestCase):
    """The deny tier counts inline work the orchestrator should have delegated.
    It must NOT count the docs/ and .atlas/ writes the completion gate itself
    orders at closeout -- denying the remediation the gate just demanded is a
    deadlock, not a guardrail."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)
        pid = atlas_db.register_project(self.conn, "/repo")
        self.rid = atlas_db.start_run(self.conn, pid, "s1")

    def tearDown(self):
        self.conn.close()

    def _log(self, tool, path):
        atlas_db.log_event(self.conn, self.rid, tool, "main", 1, path)

    def test_sanctioned_docs_and_atlas_writes_are_not_counted(self):
        for path in (
            "docs/CHANGELOG.md",
            "/repo/docs/ROADMAP.md",
            ".atlas/.run/findings.json",
            "/repo/.atlas/evidence/run.log",
        ):
            self._log("Edit", path)
        self.assertEqual(
            atlas_db.unsanctioned_inline_ops_since_last_dispatch(self.conn, self.rid), 0
        )

    def test_target_code_edits_are_counted(self):
        self._log("Edit", "backend/app.py")
        self._log("Write", "src/x.ts")
        self.assertEqual(
            atlas_db.unsanctioned_inline_ops_since_last_dispatch(self.conn, self.rid), 2
        )

    def test_pathless_bash_is_still_counted(self):
        """'Unknown path' is the largest inline surface there is -- 378 Bash
        calls was the measured failure. Exempting it would empty the counter."""
        for _ in range(3):
            self._log("Bash", None)
        self.assertEqual(
            atlas_db.unsanctioned_inline_ops_since_last_dispatch(self.conn, self.rid), 3
        )

    def test_reads_of_docs_are_counted(self):
        """Only WRITES to docs/ are sanctioned. Reading your way through the
        task inline is exactly the drift the tier exists to stop."""
        self._log("Read", "docs/architecture/overview.md")
        self.assertEqual(
            atlas_db.unsanctioned_inline_ops_since_last_dispatch(self.conn, self.rid), 1
        )

    def test_a_dispatch_resets_the_count(self):
        self._log("Bash", None)
        atlas_db.log_dispatch(self.conn, self.rid, "atlas:implementer")
        self.assertEqual(
            atlas_db.unsanctioned_inline_ops_since_last_dispatch(self.conn, self.rid), 0
        )

    def test_uri_scheme_writes_are_not_counted(self):
        """IRC (agent://) and device (xd://) writes surface as Write calls with a
        URI path. They are messages, not file edits, so they never count toward
        the inline-op deny threshold."""
        for path in (
            "agent://ParityHarness",
            "xd://report_issue",
            "proc://job1/kill",
            "local://plan.md",
        ):
            for tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                self._log(tool, path)
        self.assertEqual(
            atlas_db.unsanctioned_inline_ops_since_last_dispatch(self.conn, self.rid), 0
        )

    def test_uri_exclusion_keeps_real_code_and_non_write_tools_counted(self):
        self._log("Write", "agent://Foo")
        self._log("Write", "src/real.py")
        self._log("Read", "agent://Foo")  # only WRITE tools are sanctioned
        self.assertEqual(
            atlas_db.unsanctioned_inline_ops_since_last_dispatch(self.conn, self.rid), 2
        )


class UriPathTest(unittest.TestCase):
    """One shared notion of 'URI path' for the tripwire, the inline-op counter
    and the completion gate."""

    def test_is_uri_path(self):
        for p in (
            "agent://Foo",
            "xd://x",
            "proc://j/kill",
            "git+ssh://h/p",
            "a1.b-c://z",
        ):
            self.assertTrue(atlas_db.is_uri_path(p), p)
        for p in (
            "",
            None,
            "src/app.py",
            "/abs/path.py",
            "C:\\repo\\a.py",  # Windows drive path: no '://'
            "1bad://x",  # scheme must start with a letter
            "src/a://b.py",  # '/' before '://' means a relative file path
        ):
            self.assertFalse(atlas_db.is_uri_path(p), p)


class RunChangedPathsUriTest(unittest.TestCase):
    """A URI is not a shipped file: it must never reach the completion gate's
    'did this run ship non-docs code' signal."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)
        pid = atlas_db.register_project(self.conn, "/repo")
        self.rid = atlas_db.start_run(self.conn, pid, "s-uri")

    def tearDown(self):
        self.conn.close()

    def test_uri_paths_from_events_and_tool_calls_are_dropped(self):
        atlas_db.log_event(self.conn, self.rid, "Write", "main", 1, "agent://Foo")
        atlas_db.log_event(self.conn, self.rid, "Write", "main", 1, "xd://report_issue")
        atlas_db.log_event(self.conn, self.rid, "Edit", "main", 1, "src/real.py")
        self.conn.execute(
            "INSERT INTO tool_calls(session_id,ts,tool_name,is_sidechain,input_summary) "
            "VALUES(?,?,?,?,?)",
            (
                "s-uri",
                time.time(),
                "Write",
                1,
                json.dumps({"file_path": "agent://Bar"}),
            ),
        )
        self.conn.execute(
            "INSERT INTO tool_calls(session_id,ts,tool_name,is_sidechain,input_summary) "
            "VALUES(?,?,?,?,?)",
            (
                "s-uri",
                time.time(),
                "Write",
                1,
                json.dumps({"file_path": "src/other.py"}),
            ),
        )
        self.conn.commit()
        self.assertEqual(
            sorted(atlas_db.run_changed_paths(self.conn, self.rid)),
            ["src/other.py", "src/real.py"],
        )

    def test_unreadable_db_reads_as_no_changed_paths(self):
        """A failing query is 'wrote nothing': an empty list, never None, so the
        completion gate's fail-open branch can iterate the result."""
        self.conn.close()
        self.assertEqual(atlas_db.run_changed_paths(self.conn, self.rid), [])


class ClassifyEnvironmentNoiseTest(unittest.TestCase):
    def test_new_messages(self):
        c = atlas_db.classify_error
        self.assertEqual(
            c("Edit", "EPERM: operation not permitted, open '/x'", False), "environment"
        )
        self.assertEqual(
            c("ctx_read", "source content withheld by the context gateway", False),
            "environment",
        )
        self.assertEqual(
            c(
                "ctx_execute",
                "Cannot combine query extraction with line selectors",
                False,
            ),
            "model_misuse",
        )

    def test_missing_script_is_environment(self):
        msg = "python3: can't open file '/nope/stale/scripts/atlas_todo.py': [Errno 2]"
        self.assertEqual(atlas_db.classify_error("Bash", msg, False), "environment")

    def test_existing_script_is_tool_fault(self):
        script = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "atlas_db.py")
        ).replace("atlas_db.py", "atlas_db.py")
        msg = f"python3: can't open file '{script}': [Errno 13]"
        # the regex needs scripts/atlas_*.py; atlas_db.py lives in scripts/
        self.assertEqual(atlas_db.classify_error("Bash", msg, False), "tool_fault")


class RegisterProjectRefusals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, "Downloads", "x"))
        env = patch.dict(os.environ, {"HOME": self.home})
        env.start()
        self.addCleanup(env.stop)

    def _rows(self):
        return self.conn.execute("SELECT root_path FROM projects").fetchall()

    def test_refuses_non_project_roots(self):
        d = os.path.join(self.home, "Downloads")
        roots = [
            self.home,
            d,
            "/tmp",  # noqa: S108  # asserts the literal /tmp prefix
            tempfile.gettempdir(),
        ]
        # /private/tmp is macOS's real path for /tmp; on Linux it is just an unrelated, nonexistent path.
        if os.path.realpath("/private/tmp") == os.path.realpath("/tmp"):
            roots.append("/private/tmp")
        for p in roots:
            self.assertIsNone(atlas_db.register_project(self.conn, p), p)
        self.assertEqual(self._rows(), [])

    def test_tool_configuration_folders_are_projects(self):
        # they carry real runs, so run-based gates must keep arming there
        for rel in (".claude", ".dotfiles", ".config/macterm"):
            p = os.path.join(self.home, rel)
            self.assertFalse(atlas_db.not_a_project_root(p), p)
            self.assertIsInstance(atlas_db.register_project(self.conn, p), int, p)

    def test_closing_unmeasurable_rows_stores_a_reason(self):
        for metric in (None, "m"):
            atlas_db.record_improvement(self.conn, 0, "d", "1", "0", None, metric=metric, ts=1)
        self.assertEqual(atlas_db.close_unmeasurable_improvements(self.conn), 2)
        got = self.conn.execute("SELECT verdict_reason FROM improvements ORDER BY id").fetchall()
        self.assertEqual(
            got, [("legacy row: no metric recorded",), ("no baseline value recorded",)]
        )

    def test_downloads_children_register(self):
        d = os.path.join(self.home, "Downloads")
        for p in (os.path.join(d, "x"), os.path.join(d, "x", "deep")):
            self.assertIsInstance(atlas_db.register_project(self.conn, p), int, p)

    def test_real_project_registers(self):
        p = os.path.join(self.home, "code", "app")
        self.assertIsInstance(atlas_db.register_project(self.conn, p), int)


class ReapStaleWorkerRunsTest(unittest.TestCase):
    def test_closes_only_idle_worker_runs_at_last_activity(self):
        import sqlite3

        c = sqlite3.connect(":memory:")
        c.executescript(atlas_db.SCHEMA)
        now = 100000.0
        for rid, kind, start in ((1, "worker", now - 9000), (2, "worker", now - 600), (3, "orchestrator", now - 9000)):
            c.execute("INSERT INTO runs(id,project_id,session_id,started_at,kind) VALUES(?,1,?,?,?)", (rid, f"s{rid}", start, kind))
        c.execute("INSERT INTO events(run_id,ts) VALUES(1,?)", (now - 8000,))
        self.assertEqual(atlas_db.reap_stale_worker_runs(c, now=now), 1)
        rows = dict(c.execute("SELECT id, ended_at FROM runs"))
        self.assertEqual(rows, {1: now - 8000, 2: None, 3: None})
        self.assertEqual(atlas_db.reap_stale_worker_runs(c, now=now), 0)

    def test_closes_orchestrator_runs_idle_past_the_longer_window(self):
        import sqlite3

        c = sqlite3.connect(":memory:")
        c.executescript(atlas_db.SCHEMA)
        now = 1000000.0
        day = atlas_db.ORCHESTRATOR_IDLE_S
        for rid, start in ((1, now - day - 500), (2, now - 9000)):
            c.execute("INSERT INTO runs(id,project_id,session_id,started_at,kind) VALUES(?,1,?,?,'orchestrator')", (rid, f"s{rid}", start))
        c.execute("INSERT INTO events(run_id,ts) VALUES(1,?)", (now - day - 100,))
        self.assertEqual(atlas_db.reap_stale_worker_runs(c, now=now), 1)
        rows = dict(c.execute("SELECT id, ended_at FROM runs"))
        self.assertEqual(rows, {1: now - day - 100, 2: None})


class PurgeSharesPruneTablesTest(unittest.TestCase):
    def test_observer_and_tmp_purge_use_the_prune_tables_list(self):
        import sqlite3

        c = sqlite3.connect(":memory:")
        atlas_db.init(c, backfill=False)
        expect = {t for t in atlas_db.PRUNE_TABLES if t not in ("events", "dispatches", "runs", "session_logs")}
        self.assertEqual(set(atlas_db._SESSION_CHILD_TABLES), expect)
        obs = atlas_db.purge_observer_sessions(c)
        self.assertEqual(set(obs), expect | {"session_logs"})
        c.execute("INSERT INTO session_logs(session_id,transcript_path) VALUES('t',?)", (os.path.join(tempfile.gettempdir(), "x.jsonl"),))
        c.execute("INSERT INTO turn_scores(session_id,message_uuid,judgment,ts) VALUES('t','m','ok',1)")
        self.assertEqual(atlas_db.purge_tmp_sessions(c)["turn_scores"], 1)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM turn_scores").fetchone()[0], 1)  # dry run


class BatchOneTelemetryTest(unittest.TestCase):
    def setUp(self):
        import sqlite3

        self.c = sqlite3.connect(":memory:")
        atlas_db.init(self.c, backfill=False)

    def _run(self, rid, *types):
        self.c.execute("INSERT INTO runs(id,project_id,session_id,started_at) VALUES(?,1,?,1)", (rid, f"s{rid}"))
        for t in types:
            atlas_db.log_dispatch(self.c, rid, t)

    def test_coverage_excludes_generalists_and_readonly_roles(self):  # A-001/A-041
        self._run(1, "atlas:implementer", "general-purpose", "fork", "Agent", "explorer", "planner", "atlas:verifier")
        self.assertEqual(atlas_db.verifier_coverage(self.c), 1.0)
        self._run(2, "implementer", "implementer", "general-purpose")
        # pooled: 3 implementers, 1 verifier
        self.assertAlmostEqual(atlas_db.verifier_coverage(self.c), 1 / 3)

    def test_coverage_is_none_without_implementers(self):  # A-001
        self._run(1, "general-purpose", "explorer")
        self.assertIsNone(atlas_db.verifier_coverage(self.c))

    def test_coverage_counts_legacy_prefixed_rows(self):  # A-002
        self._run(1)
        self.c.execute("INSERT INTO dispatches(run_id,ts,agent_type) VALUES(1,1,'atlas:implementer')")
        self.assertEqual(atlas_db.verifier_coverage(self.c, "SELECT id FROM runs"), 0.0)

    def test_log_dispatch_strips_atlas_prefix_only(self):  # A-002
        self._run(1, "atlas:implementer", "implementer", "armada:helpdesk")
        got = [r[0] for r in self.c.execute("SELECT agent_type FROM dispatches ORDER BY id")]
        self.assertEqual(got, ["implementer", "implementer", "armada:helpdesk"])

    def test_indexes_present(self):  # A-004
        names = {r[0] for r in self.c.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertTrue(
            {"ix_events_run", "ix_runs_session_started", "ix_messages_ts", "ix_dispatches_run", "ix_tool_calls_ts"} <= names
        )

    def test_prune_covers_unbounded_tables(self):  # A-005
        old = time.time() - 200 * 86400
        self.c.execute("INSERT INTO runs(id,project_id,session_id,started_at) VALUES(1,1,'s',?)", (old,))
        self.c.execute("INSERT INTO events(run_id,ts) VALUES(1,?)", (old,))
        self.c.execute("INSERT INTO dispatches(run_id,ts,agent_type) VALUES(1,?,'x')", (old,))
        self.c.execute("INSERT INTO ingest_files(session_id,path,updated_at) VALUES('s','p',?)", (old,))
        self.c.execute("INSERT INTO session_logs(session_id,last_ingest_at) VALUES('s',?)", (old,))
        res = atlas_db.prune_old(self.c, 90)
        for t in ("runs", "events", "dispatches", "ingest_files", "session_logs"):
            self.assertEqual(res[t], 1, t)

    def test_asset_verdicts_without_project_replace_not_pile_up(self):  # A-007
        a = [{"kind": "skill", "key": "k", "tags": [], "verdict": "disable"}]
        atlas_db.record_asset_verdicts(self.c, None, a)
        atlas_db.record_asset_verdicts(self.c, None, a)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM asset_verdicts").fetchone()[0], 1)

    def test_init_does_not_stamp_version_when_alter_fails(self):  # A-042
        import sqlite3

        class Locked:
            def __init__(self, real):
                self.real = real

            def execute(self, sql, *a):
                if sql.startswith("ALTER TABLE"):
                    raise sqlite3.OperationalError("database is locked")
                return self.real.execute(sql, *a)

            def __getattr__(self, n):
                return getattr(self.real, n)

        d = sqlite3.connect(":memory:")
        with self.assertRaises(sqlite3.OperationalError):
            atlas_db.init(Locked(d), backfill=False)
        self.assertEqual(d.execute("PRAGMA user_version").fetchone()[0], 0)

    def test_reset_session_rows_clears_every_child_table(self):  # A-042
        self.c.execute("INSERT INTO turn_scores(session_id,message_uuid,judgment) VALUES('s','m','j')")
        self.c.execute("INSERT INTO friction_events(session_id,category) VALUES('s','c')")
        self.c.execute("INSERT INTO ingest_files(session_id,path) VALUES('s','p')")
        atlas_db.reset_session_rows(self.c, "s")
        for t in ("turn_scores", "friction_events", "ingest_files"):
            self.assertEqual(self.c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0], 0, t)
