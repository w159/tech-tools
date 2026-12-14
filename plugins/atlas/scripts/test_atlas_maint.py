import fcntl
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_maint  # noqa: E402

OLD = time.time() - 30 * 86400


def _touch(path, mtime=None, data="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(data)
    if mtime:
        os.utime(path, (mtime, mtime))


class VacuumTest(unittest.TestCase):
    """_db_part against a throwaway DB; thresholds are arguments so pages stay few."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dbp = os.path.join(self.tmp.name, "atlas.db")
        env = mock.patch.dict(os.environ, {"ATLAS_DB": self.dbp})
        env.start()
        self.addCleanup(env.stop)
        import atlas_db

        conn = atlas_db.connect(self.dbp)
        atlas_db.init(conn)
        conn.execute("CREATE TABLE junk(b BLOB)")
        conn.executemany("INSERT INTO junk VALUES(?)", [(b"x" * 4000,)] * 400)
        conn.commit()
        conn.execute("DELETE FROM junk")
        conn.commit()
        self.free = conn.execute("PRAGMA freelist_count").fetchone()[0]
        conn.close()
        self.assertGreater(self.free, 100)

    def test_below_threshold_no_vacuum(self):
        out = atlas_maint._db_part(False, False, min_free_pages=self.free + 1, min_free_ratio=0)
        self.assertNotIn("vacuumed", out)
        self.assertIn("improvements_closed", out)

    def test_above_threshold_vacuums_and_shrinks(self):
        before = os.path.getsize(self.dbp)
        out = atlas_maint._db_part(False, False, min_free_pages=10, min_free_ratio=0.01)
        self.assertTrue(out["vacuumed"])
        self.assertEqual(out["freelist_pages"], self.free)
        self.assertLess(os.path.getsize(self.dbp), before)

    def test_dry_run_never_vacuums(self):
        before = os.path.getsize(self.dbp)
        out = atlas_maint._db_part(True, True, min_free_pages=0, min_free_ratio=0)
        self.assertEqual(out, {"skipped": "dry-run"})
        self.assertEqual(os.path.getsize(self.dbp), before)

    def test_facets_backfill_nulls_fabricated_zeros_only(self):
        import atlas_db

        conn = atlas_db.connect(self.dbp)
        conn.execute(
            "INSERT INTO facets(session_id, message_count, edit_count, read_count) "
            "VALUES('zero', NULL, 0, 0)"
        )
        conn.execute(
            "INSERT INTO facets(session_id, message_count, edit_count, read_count) "
            "VALUES('real', 5, 0, 0)"
        )
        conn.commit()
        conn.close()
        out = atlas_maint._db_part(False, False, min_free_pages=10**9)
        self.assertEqual(out["facets_nulled"], 1)
        conn = atlas_db.connect(self.dbp)
        rows = dict(
            (r[0], (r[1], r[2]))
            for r in conn.execute("SELECT session_id, edit_count, read_count FROM facets")
        )
        conn.close()
        self.assertEqual(rows["zero"], (None, None))
        self.assertEqual(rows["real"], (0, 0))

    def test_facets_backfill_keeps_real_dispatch_count_zero(self):
        import atlas_db

        cols = "edit_count, read_count, correction_count, dispatch_count, gate_block_count"
        conn = atlas_db.connect(self.dbp)
        conn.execute(
            f"INSERT INTO facets(session_id, message_count, {cols}) "
            "VALUES('only', NULL, NULL, NULL, NULL, 0, NULL), "
            "('mixed', NULL, 0, NULL, NULL, 0, NULL)"
        )
        conn.commit()
        conn.close()
        out = atlas_maint._db_part(False, False, min_free_pages=10**9)
        self.assertEqual(out["facets_nulled"], 1)
        conn = atlas_db.connect(self.dbp)
        rows = {
            r[0]: (r[1], r[2])
            for r in conn.execute("SELECT session_id, edit_count, dispatch_count FROM facets")
        }
        conn.close()
        self.assertEqual(rows, {"only": (None, 0), "mixed": (None, 0)})

    def test_vacuum_error_is_recorded_not_raised(self):
        import sqlite3

        import atlas_db

        with mock.patch.object(atlas_db, "vacuum", side_effect=sqlite3.OperationalError("locked")):
            out = atlas_maint._db_part(False, False, min_free_pages=10, min_free_ratio=0.01)
        self.assertFalse(out["vacuumed"])
        self.assertEqual(out["vacuum_error"], "locked")


class MaintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        self.root = os.path.join(self.tmp.name, "proj")
        self.run_dir = os.path.join(self.root, ".atlas", ".run")
        os.makedirs(self.run_dir)
        os.makedirs(self.home)
        env = mock.patch.dict(
            os.environ,
            {"ATLAS_HOME": self.home, "HOME": self.tmp.name, "ATLAS_RUN_RETENTION_DAYS": "14"},
        )
        env.start()
        self.addCleanup(env.stop)

    def test_old_deleted_new_kept(self):
        _touch(os.path.join(self.run_dir, "logs", "old.log"), OLD)
        _touch(os.path.join(self.run_dir, "logs", "new.log"))
        _touch(os.path.join(self.run_dir, "inbox", "a", "old"), OLD)
        _touch(os.path.join(self.run_dir, "evidence", "old"), OLD)
        _touch(os.path.join(self.run_dir, "todos.json"), OLD)
        s = atlas_maint.clean_project(self.root)
        self.assertEqual(s["files"], 2)
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "logs", "old.log")))
        self.assertTrue(os.path.exists(os.path.join(self.run_dir, "logs", "new.log")))
        self.assertTrue(os.path.exists(os.path.join(self.run_dir, "evidence", "old")))
        self.assertTrue(os.path.exists(os.path.join(self.run_dir, "todos.json")))

    def test_logs_over_cap_lose_oldest_first_but_never_the_last_day(self):
        now = time.time()
        logs = os.path.join(self.run_dir, "logs")
        for name, age_days in (("a.log", 3), ("b.log", 2), ("live1.log", 0), ("live2.log", 0)):
            _touch(os.path.join(logs, name), now - age_days * 86400, data="x" * 10)
        with mock.patch.object(atlas_maint, "LOG_CAP_BYTES", 30, create=True):
            self.assertEqual(atlas_maint.clean_project(self.root, dry_run=True)["files"], 1)
            self.assertEqual(atlas_maint.clean_project(self.root)["files"], 1)
        self.assertEqual(sorted(os.listdir(logs)), ["b.log", "live1.log", "live2.log"])
        with mock.patch.object(atlas_maint, "LOG_CAP_BYTES", 0, create=True):
            atlas_maint.clean_project(self.root)
        self.assertEqual(sorted(os.listdir(logs)), ["live1.log", "live2.log"])

    def test_non_project_root_is_neither_swept_nor_stamped(self):
        downloads = os.path.join(self.tmp.name, "Downloads")  # HOME is self.tmp
        old = os.path.join(downloads, ".atlas", ".run", "logs", "old.log")
        _touch(old, OLD)
        with open(os.path.join(self.home, "maint-stamp.json"), "w") as fh:
            json.dump({"projects": {os.path.realpath(downloads): 1.0}}, fh)
        with mock.patch.object(atlas_maint, "_db_part", return_value={}):
            atlas_maint.main(["--project", downloads])
        self.assertTrue(os.path.exists(old))
        stamp = json.load(open(os.path.join(self.home, "maint-stamp.json")))
        self.assertEqual(stamp["projects"], {})

    def test_crew_dir_with_recent_file_kept(self):
        _touch(os.path.join(self.run_dir, "crew", "keep", "a"), OLD)
        _touch(os.path.join(self.run_dir, "crew", "keep", "sub", "b"))
        _touch(os.path.join(self.run_dir, "crew", "gone", "a"), OLD)
        s = atlas_maint.clean_project(self.root)
        self.assertEqual(s["crew_dirs"], 1)
        self.assertTrue(os.path.isdir(os.path.join(self.run_dir, "crew", "keep")))
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "crew", "gone")))

    def test_symlink_not_followed(self):
        outside = os.path.join(self.tmp.name, "outside")
        _touch(os.path.join(outside, "old"), OLD)
        os.makedirs(os.path.join(self.run_dir, "logs"))
        os.symlink(outside, os.path.join(self.run_dir, "logs", "link"))
        os.makedirs(os.path.join(self.run_dir, "crew"))
        os.symlink(outside, os.path.join(self.run_dir, "crew", "lnk"))
        atlas_maint.clean_project(self.root)
        self.assertTrue(os.path.exists(os.path.join(outside, "old")))

    def test_dry_run_deletes_nothing(self):
        p = os.path.join(self.run_dir, "logs", "old.log")
        _touch(p, OLD)
        _touch(os.path.join(self.run_dir, "crew", "c", "a"), OLD)
        s = atlas_maint.clean_project(self.root, dry_run=True)
        self.assertEqual((s["files"], s["crew_dirs"]), (1, 1))
        self.assertTrue(os.path.exists(p))
        self.assertTrue(os.path.isdir(os.path.join(self.run_dir, "crew", "c")))

    def test_refuses_home_and_missing_run(self):
        self.assertIn("refused", atlas_maint.clean_project(self.tmp.name))
        self.assertIn("refused", atlas_maint.clean_project(os.path.join(self.tmp.name, "nope")))
        self.assertIn("refused", atlas_maint.clean_project("/"))

    def test_retention_off(self):
        _touch(os.path.join(self.run_dir, "logs", "old.log"), OLD)
        with mock.patch.dict(os.environ, {"ATLAS_RUN_RETENTION_DAYS": "0"}):
            self.assertIn("skipped", atlas_maint.clean_project(self.root))
        self.assertTrue(os.path.exists(os.path.join(self.run_dir, "logs", "old.log")))

    def test_lock_held_exits_zero(self):
        fh = open(os.path.join(self.home, "maint.lock"), "w")
        fcntl.flock(fh, fcntl.LOCK_EX)
        self.addCleanup(fh.close)
        with mock.patch.object(atlas_maint, "_db_part") as db:
            self.assertEqual(atlas_maint.main(["--project", self.root]), 0)
            db.assert_not_called()

    def test_stamp_throttle(self):
        with mock.patch.object(atlas_maint, "_db_part", return_value={}) as db:
            atlas_maint.main(["--project", self.root])
            atlas_maint.main(["--project", self.root])
            self.assertEqual(db.call_count, 1)
            atlas_maint.main(["--project", self.root, "--force"])
            self.assertEqual(db.call_count, 2)
        stamp = json.load(open(os.path.join(self.home, "maint-stamp.json")))
        self.assertIn("db", stamp)
        self.assertIn(os.path.realpath(self.root), stamp["projects"])

    def test_main_prunes_stale_caches_and_dead_projects(self):
        old = time.time() - 8 * 86400
        stale = ["status-gates-0123456789ab.json", "statusline-fallow-0123456789ab.cache"]
        for name in stale:
            _touch(os.path.join(self.home, name), old)
        _touch(os.path.join(self.home, "statusline-fallow-ba9876543210.cache"))
        dead = os.path.join(self.tmp.name, "gone")
        with open(os.path.join(self.home, "maint-stamp.json"), "w") as fh:
            json.dump({"projects": {dead: 1.0, self.root: 1.0}}, fh)
        with mock.patch.object(atlas_maint, "_db_part", return_value={}):
            atlas_maint.main(["--project", self.root])
        for name in stale:
            self.assertFalse(os.path.exists(os.path.join(self.home, name)), name)
        self.assertTrue(os.path.exists(os.path.join(self.home, "statusline-fallow-ba9876543210.cache")))
        projects = json.load(open(os.path.join(self.home, "maint-stamp.json")))["projects"]
        self.assertNotIn(dead, projects)
        self.assertIn(os.path.realpath(self.root), projects)

    def test_db_failure_is_recorded_as_fault(self):
        with mock.patch.object(atlas_maint, "_db_part", side_effect=RuntimeError("boom")):
            with mock.patch("atlas_faults.record") as rec:
                atlas_maint.main([])
        rec.assert_called_once()
        self.assertEqual(rec.call_args[0][0], "atlas_maint.db")

    def test_main_dry_run_writes_no_stamp(self):
        with mock.patch.object(atlas_maint, "_db_part", return_value={}):
            atlas_maint.main(["--project", self.root, "--dry-run"])
        self.assertFalse(os.path.exists(os.path.join(self.home, "maint-stamp.json")))


if __name__ == "__main__":
    unittest.main()
