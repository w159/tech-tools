import os
import sys
import tempfile
import unittest

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atlas_db


class WaveLedgerTest(unittest.TestCase):
    def setUp(self):
        self.conn = atlas_db.connect(os.path.join(tempfile.mkdtemp(), "atlas.db"))
        atlas_db.init(self.conn)

    def tearDown(self):
        self.conn.close()

    def _msg(self, sid, ts, inp, out):
        self.conn.execute(
            "INSERT INTO messages(session_id,uuid,ts,role,input_tokens,output_tokens,"
            "cache_read_tokens,cache_creation_tokens) VALUES(?,?,?,?,?,?,0,0)",
            (sid, "u%s%s" % (sid, ts), ts, "assistant", inp, out),
        )

    def test_wave_cost_rollup_splits_tokens_by_wave_window(self):
        pid = atlas_db.register_project(self.conn, tempfile.mkdtemp())
        rid = atlas_db.start_run(self.conn, pid, "s1")
        for ts, wave in ((100.0, "w1"), (101.0, "w1"), (200.0, "w2")):
            self.conn.execute(
                "INSERT INTO dispatches(run_id,ts,agent_type,wave_id) VALUES(?,?,?,?)",
                (rid, ts, "atlas:implementer", wave),
            )
        self._msg("s1", 150.0, 10, 5)  # inside the w1 window
        self._msg("s1", 250.0, 7, 3)  # inside the w2 window
        self._msg("s1", 50.0, 99, 99)  # before any wave: excluded
        self._msg("other", 150.0, 99, 99)  # another session: excluded
        self.conn.commit()
        rows = atlas_db.wave_cost_rollup(self.conn, rid)
        self.assertEqual([r["wave_id"] for r in rows], ["w1", "w2"])
        self.assertEqual([r["dispatches"] for r in rows], [2, 1])
        self.assertEqual(
            [(r["input_tokens"], r["output_tokens"]) for r in rows], [(10, 5), (7, 3)]
        )

    def test_friction_rank_orders_categories_by_total_weight(self):
        for cat, w in (("a", 1.0), ("b", 1.0), ("b", 2.0), ("b", 1.0)):
            atlas_db.record_friction(self.conn, "s", cat, w)
        rows = atlas_db.friction_rank(self.conn)
        self.assertEqual(
            [(r["category"], r["n"], r["weight"]) for r in rows],
            [("b", 3, 4.0), ("a", 1, 1.0)],
        )
        self.assertEqual(len(atlas_db.friction_rank(self.conn, limit=1)), 1)

    def test_arm_precision_counts_armed_runs_without_dispatches(self):
        pid = atlas_db.register_project(self.conn, tempfile.mkdtemp())
        for sid, arm, disp in (("a", 1, 1), ("b", 1, 0), ("c", 1, 0), ("d", 0, 0)):
            rid = atlas_db.start_run(self.conn, pid, sid)
            self.conn.execute("UPDATE runs SET orchestrating=? WHERE id=?", (arm, rid))
            if disp:
                atlas_db.log_dispatch(self.conn, rid, "implementer")
        self.conn.commit()
        got = atlas_db.arm_precision(self.conn)
        self.assertEqual((got["armed"], got["false_arms"]), (3, 2))
        self.assertAlmostEqual(got["false_arm_rate"], 2 / 3)

    def test_friction_consolidation_plan_names_ranking_query(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))))
        plan = os.path.join(root, "docs", "plans", "2026-12-15_hook-friction-consolidation.md")
        with open(plan, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("friction_rank", text)
        self.assertIn("formatter_skipped:missing", text)

    def test_error_clusters_group_real_errors_by_tool_and_snippet(self):
        rows = (
            ("s1", "u1", "Bash", "no such file", 1, 0),
            ("s2", "u2", "Bash", "no such file", 1, 0),
            ("s2", "u3", "Bash", "no such file", 1, 1),  # gate denial: excluded
            ("s1", "u4", "Read", "too big", 1, 0),
            ("s1", "u5", "Read", None, 0, 0),  # not an error
        )
        for sid, uid, tool, snip, err, den in rows:
            self.conn.execute(
                "INSERT INTO tool_calls(session_id,tool_use_id,tool_name,is_error,denied,"
                "error_snippet) VALUES(?,?,?,?,?,?)",
                (sid, uid, tool, err, den, snip),
            )
        got = atlas_db.error_clusters(self.conn)
        self.assertEqual(
            [(r["tool_name"], r["error_snippet"], r["n"], r["sessions"]) for r in got],
            [("Bash", "no such file", 2, 2), ("Read", "too big", 1, 1)],
        )

    def test_arm_precision_is_none_without_armed_runs(self):
        self.assertIsNone(atlas_db.arm_precision(self.conn)["false_arm_rate"])


if __name__ == "__main__":
    unittest.main()
