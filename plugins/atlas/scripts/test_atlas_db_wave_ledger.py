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


if __name__ == "__main__":
    unittest.main()
