"""doctor-f: the improvement ledger measures a fixed before-window against a
fixed after-window, records unmeasurable metrics as not_measured at creation,
and prints counts a reader can check."""
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))

import atlas_db
import atlas_doctor

DAY = 86400
T0 = 1_800_000_000.0  # fixed "change time"
WIN = atlas_doctor.RECENT_WINDOW_DAYS * DAY


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        self.addCleanup(self.conn.close)
        atlas_db.init(self.conn)
        self.root = self.tmp

    def _sessions(self, start, n=10, prefix="s"):
        for i in range(n):
            atlas_db.upsert_session_log(
                self.conn,
                f"{prefix}{i}",
                started_at=start,
                transcript_path="/home/u/.claude/projects/p/x.jsonl",
            )
            self.conn.execute(
                "UPDATE session_logs SET user_prompt_count=1 WHERE session_id=?",
                (f"{prefix}{i}",),
            )
        self.conn.commit()

    def _friction(self, ts, n):
        for _ in range(n):
            atlas_db.record_friction(self.conn, "x", "user_correction", ts=ts)

    def _finding(self, fp="recurring_friction:user_correction", miner="recurring_friction"):
        return atlas_db.upsert_finding(
            self.conn,
            fp,
            dimension="behavioral friction",
            severity="LOW",
            title="t",
            detail="d",
            evidence_json=json.dumps({"miner": miner}),
            proposed_action="p",
            target_path="x",
        )

    def _baseline_row(self):
        fid = self._finding()
        imp = atlas_db.record_improvement(
            self.conn, 0, "behavioral friction", "50.0", "0",
            "unit=per100_sessions",
            finding_id=fid, metric="recurring_friction", baseline_value=50.0,
            target_value=0.0, measure_after_runs=1, ts=T0,
            baseline_window_start=T0 - WIN, baseline_window_end=T0,
            measurable_at=T0 + WIN,
        )
        return fid, imp

    def _row(self, imp):
        return atlas_db._rows(
            self.conn.execute("SELECT * FROM improvements WHERE id=?", (imp,))
        )[0]

    def test_pending_until_after_window_elapsed_then_fixed_window(self):
        fid, imp = self._baseline_row()
        self._sessions(T0 - 2 * DAY, prefix="b")
        self._friction(T0 - 2 * DAY, 5)  # baseline window: 50 per 100
        self._sessions(T0 + 1 * DAY, prefix="a")
        self._friction(T0 + 1 * DAY, 2)  # after window: 20 per 100

        # T+3d: the after-window has not elapsed -> still pending
        self.assertEqual(atlas_doctor.remeasure(self.conn, self.root, now=T0 + 3 * DAY), [])
        row = self._row(imp)
        self.assertIsNone(row["verdict"])
        self.assertIsNone(row["remeasured_at"])
        self.assertEqual(row["measurable_at"], T0 + WIN)

        # data landing in the baseline window later, and after the after-window
        # ends, must not move the verdict
        self._friction(T0 - 3 * DAY, 20)
        self._friction(T0 + WIN + DAY, 20)
        now = T0 + 15 * DAY
        (u,) = atlas_doctor.remeasure(self.conn, self.root, now=now)
        self.assertEqual(u["verdict"], "improved")
        row = self._row(imp)
        self.assertEqual(row["remeasured_value"], 20.0)
        self.assertEqual(
            (row["remeasure_window_start"], row["remeasure_window_end"]),
            (T0, T0 + WIN),
        )
        self.assertEqual(row["baseline_window_end"], row["remeasure_window_start"])

    def test_metric_without_miner_is_not_measured_at_creation(self):
        fid = self._finding("turn_scoring:verbosity", miner="turn_scoring")
        imp, state = atlas_doctor.record_baseline(
            self.conn, fid, metric="verbosity", target=0.2, run_id=0, after=5, now=T0
        )
        self.assertEqual(state, "not_measured")
        row = self._row(imp)
        self.assertEqual(row["verdict"], "not_measured")
        self.assertEqual(row["verdict_reason"], "no miner for verbosity")
        self.assertIsNotNone(row["remeasured_at"])
        self.assertEqual(atlas_db.pending_remeasures(self.conn), [])
        c = atlas_doctor.ledger_counts(self.conn)
        self.assertEqual(c["not_measured"], 1)
        self.assertEqual(c["improved"] + c["regressed"] + c["no_change"], 0)

    def test_pending_row_with_no_miner_becomes_not_measured_on_remeasure(self):
        fid = self._finding("turn_scoring:verbosity", miner="turn_scoring")
        imp = atlas_db.record_improvement(
            self.conn, 0, "d", "0.35", "0.2", None, finding_id=fid,
            metric="verbosity", baseline_value=0.35, measure_after_runs=1, ts=T0,
        )
        atlas_doctor.remeasure(self.conn, self.root, now=T0 + 20 * DAY)
        self.assertEqual(self._row(imp)["verdict"], "not_measured")

    def test_record_baseline_stores_window_for_windowed_miner(self):
        self._sessions(T0 - DAY)
        self._friction(T0 - DAY, 5)
        fid = self._finding()
        imp, state = atlas_doctor.record_baseline(
            self.conn, fid, metric="recurring_friction", target=0.0, run_id=0,
            after=5, now=T0,
        )
        self.assertEqual(state, "baseline")
        row = self._row(imp)
        self.assertEqual(row["baseline_value"], 50.0)
        self.assertEqual((row["baseline_window_start"], row["baseline_window_end"]), (T0 - WIN, T0))
        self.assertEqual(row["measurable_at"], T0 + WIN)

    def test_old_row_migrates_with_window_from_recorded_time(self):
        path = os.path.join(self.tmp, "old.db")
        raw = sqlite3.connect(path)
        raw.executescript(
            "CREATE TABLE improvements (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL,"
            " ts REAL, dimension TEXT, baseline TEXT, target TEXT, note TEXT,"
            " finding_id INTEGER, metric TEXT, baseline_value REAL, target_value REAL,"
            " measure_after_runs INTEGER, remeasured_at REAL, remeasured_value REAL,"
            " verdict TEXT);"
        )
        raw.execute(
            "INSERT INTO improvements(run_id,ts,dimension,baseline,target,note,finding_id,"
            "metric,baseline_value,measure_after_runs) VALUES(1,?,?,?,?,?,7,'m',5.0,5)",
            (T0, "d", "5", "0", "old"),
        )
        raw.execute(
            "INSERT INTO improvements(run_id,ts,dimension,baseline,target,note,finding_id,"
            "metric,baseline_value,measure_after_runs,verdict,remeasured_at) "
            "VALUES(1,?,?,?,?,?,8,'m',5.0,5,'improved',?)",
            (T0, "d", "5", "0", "done", T0 + 1),
        )
        raw.commit()
        raw.close()
        conn = atlas_db.connect(path)
        self.addCleanup(conn.close)
        atlas_db.init(conn)
        atlas_db.init(conn)  # idempotent
        rows = atlas_db._rows(conn.execute("SELECT * FROM improvements ORDER BY id"))
        self.assertEqual(rows[0]["baseline_window_start"], T0 - WIN)
        self.assertEqual(rows[0]["baseline_window_end"], T0)
        self.assertEqual(rows[0]["measurable_at"], T0 + WIN)
        self.assertEqual(rows[0]["baseline_value"], 5.0)
        # a row that already has a verdict keeps it untouched
        self.assertEqual(rows[1]["verdict"], "improved")
        self.assertIsNone(rows[1]["baseline_window_start"])

    def test_summary_line_lists_counts_and_regressed_windows(self):
        fid, imp = self._baseline_row()
        atlas_db.set_improvement_remeasure(
            self.conn, imp, 80.0, "regressed", T0 + 15 * DAY,
            window_start=T0, window_end=T0 + WIN,
        )
        atlas_db.record_improvement(
            self.conn, 0, "d", "1", "0", None, metric="verbosity",
            verdict="not_measured", remeasured_at=T0, verdict_reason="no miner for verbosity",
        )
        text = atlas_doctor.format_ledger(self.conn)
        first = text.splitlines()[0]
        for word in ("improved 0", "regressed 1", "no change 0", "unmeasurable 0", "not-measured 1"):
            self.assertIn(word, first)
        self.assertIn("recurring_friction", text)
        self.assertIn("50", text)
        self.assertIn("80", text)
        d0 = lambda t: __import__("time").strftime("%Y-%m-%d", __import__("time").gmtime(t))
        self.assertIn(d0(T0 - WIN), text)
        self.assertIn(d0(T0 + WIN), text)

    def test_ledger_values_are_rounded_to_three_significant_digits(self):
        fid, imp = self._baseline_row()
        atlas_db.set_improvement_remeasure(
            self.conn, imp, 80.0, "regressed", T0 + 15 * DAY, window_start=T0, window_end=T0 + WIN,
        )
        self.conn.execute(
            "UPDATE improvements SET baseline_value=?, remeasured_value=? WHERE id=?",
            (0.35454545454545455, 0.12345678901234, imp),
        )
        text = atlas_doctor.format_ledger(self.conn)
        self.assertIn("= 0.355;", text)
        self.assertIn("= 0.123", text)
        self.assertNotIn("0.3545454", text)

    # --- reproducible verdicts ---------------------------------------------

    def test_sliding_window_metric_stores_both_windows(self):
        now = time.time()
        atlas_db.record_friction(self.conn, "x", "gate_block", ts=now - 100)
        fid = self._finding("gate_block_spike:gate_block", "gate_block_spike")
        imp, state = atlas_doctor.record_baseline(
            self.conn, fid, "gate_block_24h", 0.0, after=0, root=self.root, now=now
        )
        self.assertEqual(state, "baseline")
        row = self._row(imp)
        self.assertEqual((row["baseline_window_start"], row["baseline_window_end"]), (now - DAY, now))
        self.assertIsNone(row["measurable_at"])
        atlas_doctor.remeasure(self.conn, self.root, now=now + 1)
        row = self._row(imp)
        self.assertEqual(
            (row["remeasure_window_start"], row["remeasure_window_end"]), (now + 1 - DAY, now + 1)
        )

    def test_rebaselined_row_stores_its_before_window(self):
        fid = self._finding()
        atlas_db.record_improvement(  # no unit= note: superseded
            self.conn, 0, "d", "4", "0", None, finding_id=fid,
            metric="recurring_friction", baseline_value=4.0, measure_after_runs=1, ts=T0,
        )
        now = time.time()
        self._sessions(now - DAY)
        self._friction(now - DAY, 5)
        (u,) = atlas_doctor.remeasure(self.conn, self.root, now=now)
        row = self._row(u["rebaselined_as"])
        self.assertAlmostEqual(row["baseline_window_end"] - row["baseline_window_start"], WIN, places=3)
        self.assertAlmostEqual(row["measurable_at"], row["baseline_window_end"] + WIN, places=3)

    def test_legacy_windowed_row_stores_its_remeasure_window(self):
        fid = self._finding()
        imp = atlas_db.record_improvement(
            self.conn, 0, "d", "50.0", "0", "unit=per100_sessions", finding_id=fid,
            metric="recurring_friction", baseline_value=50.0, measure_after_runs=0, ts=T0,
        )
        atlas_doctor.remeasure(self.conn, self.root, now=T0 + DAY)
        row = self._row(imp)
        self.assertEqual(
            (row["remeasure_window_start"], row["remeasure_window_end"]), (T0 + DAY - WIN, T0 + DAY)
        )

    def test_remeasure_stores_a_reason_for_regressed_and_not_reproduced(self):
        _, worse = self._baseline_row()
        self._sessions(T0 + DAY, prefix="a")
        self._friction(T0 + DAY, 8)  # 80 per 100, was 50
        fid = self._finding("gate_block_silences_capture:nope", "gate_block_silences_capture")
        gone = atlas_db.record_improvement(
            self.conn, 0, "d", "1", "0", None, finding_id=fid, metric="m",
            baseline_value=1.0, measure_after_runs=0, ts=T0,
        )
        atlas_doctor.remeasure(self.conn, self.root, now=T0 + 15 * DAY)
        self.assertEqual(self._row(worse)["verdict"], "regressed")
        self.assertIn("from 50 to 80", self._row(worse)["verdict_reason"])
        self.assertEqual(self._row(gone)["verdict"], "not_reproduced")
        self.assertIn("reported no value", self._row(gone)["verdict_reason"])

    def test_ledger_command_backfills_only_the_missing_reason(self):
        conn = atlas_db.connect()  # the isolated default db the CLI opens
        self.addCleanup(conn.close)
        atlas_db.init(conn)
        imp = atlas_db.record_improvement(
            conn, 0, "d", "1", "0", None, verdict="unmeasurable", remeasured_at=T0,
        )
        query = "SELECT * FROM improvements WHERE id=?"
        before = atlas_db._rows(conn.execute(query, (imp,)))[0]
        for _ in range(2):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(atlas_doctor.main(["--ledger"]), 0)
            after = atlas_db._rows(conn.execute(query, (imp,)))[0]
            self.assertEqual(
                after, dict(before, verdict_reason="legacy row: no metric recorded")
            )

    def test_ledger_groups_unmeasurable_rows_by_reason(self):
        for reason in ("why a", "why a", "why b"):
            atlas_db.record_improvement(
                self.conn, 0, "d", "1", "0", None, verdict="unmeasurable",
                remeasured_at=T0, verdict_reason=reason,
            )
        text = atlas_doctor.format_ledger(self.conn)
        self.assertIn("unmeasurable 2: why a", text)
        self.assertIn("unmeasurable 1: why b", text)


    def test_backfill_gives_regressed_and_not_reproduced_rows_a_reason(self):
        fid, imp = self._baseline_row()
        atlas_db.set_improvement_remeasure(self.conn, imp, 80.0, "regressed", T0)
        gone = atlas_db.record_improvement(
            self.conn, 0, "d", "3.01", "0", None, metric="recurring_friction",
            baseline_value=3.01, verdict="not_reproduced", remeasured_at=T0,
        )
        self.assertEqual(atlas_doctor.backfill_unmeasurable_reasons(self.conn), 2)
        row = self._row(imp)
        self.assertIn("remeasured 80 vs baseline 50, target lower", row["verdict_reason"])
        self.assertEqual((row["verdict"], row["remeasured_value"]), ("regressed", 80.0))
        self.assertIn("windows not recorded", self._row(gone)["verdict_reason"])
        self.assertEqual(atlas_doctor.backfill_unmeasurable_reasons(self.conn), 0)


if __name__ == "__main__":
    unittest.main()
