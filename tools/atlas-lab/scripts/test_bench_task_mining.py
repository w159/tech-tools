"""Tiers, flags, ranking and mining on a throwaway repo; the stored task set's shape."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_task_mining as bm  # noqa: E402

SRC, TEST = "plugins/atlas/hooks/gate.py", "plugins/atlas/hooks/test_gate.py"


class PureTests(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(bm.tier([SRC], [TEST], {SRC: 50, TEST: 50}), "easy")
        self.assertEqual(bm.tier([SRC], [TEST], {SRC: 101}), "medium")
        self.assertEqual(bm.tier([SRC], [TEST], {SRC: 401}), "hard")
        self.assertEqual(bm.tier([SRC, "plugins/atlas/scripts/a.py"], [TEST], {}), "hard")
        self.assertEqual(bm.tier([SRC], [TEST], {SRC: 1, "docs/CHANGELOG.md": 900}), "easy")

    def test_flags(self):
        long = "the gate counts nothing when the evidence file sits in a nested run directory " * 2
        self.assertEqual(bm.flags("fix: x", long, {SRC: 1}), [])
        self.assertEqual(bm.flags("Revert \"fix\"", long, {SRC: 1}), ["revert"])
        self.assertEqual(bm.flags("fix: x", long, {"a/yarn.lock": 1}), ["generated_only"])
        self.assertEqual(bm.flags("fix: x", long, {SRC: 2001}), ["huge"])
        self.assertEqual(bm.flags("fix: x", "", {SRC: 1}), ["thin_description"])


class MineTests(unittest.TestCase):
    def test_mine_excludes_reverts_and_ranks(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)

            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
                                "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],
                               cwd=repo, check=True, capture_output=True)

            git("init", "-q")
            (repo / "plugins/atlas/hooks").mkdir(parents=True)
            for body, msg in (("0", "init"), ("1", "fix: gate"), ("2", "Revert \"fix: gate\"")):
                (repo / SRC).write_text(body)
                (repo / TEST).write_text(body)
                git("add", "-A")
                git("commit", "-q", "-m", msg)
            got = bm.mine("2000-01-01", repo)
            self.assertEqual([c["subject"] for c in got], ["fix: gate"])
            self.assertEqual(got[0]["tier"], "easy")
            self.assertEqual(got[0]["rank"]["score"], round(sum(got[0]["rank"]["parts"].values()), 2))
            everything = bm.mine("2000-01-01", repo, include_excluded=True)
            self.assertTrue(any(c["excluded"] and "revert" in c["flags"] for c in everything))


class StoredTaskTests(unittest.TestCase):
    def test_task_set(self):
        tasks = json.loads(Path(__file__).with_name("bench_history_tasks.json").read_text())["tasks"]
        self.assertGreaterEqual(len(tasks), 12)
        self.assertGreaterEqual(len({t["tier"] for t in tasks}), 2)
        self.assertEqual(len({t["id"] for t in tasks}), len(tasks))
        for t in tasks:
            with self.subTest(t["id"]):
                self.assertIn(t["tier"], ("easy", "medium", "hard"))
                self.assertTrue(t["success_criteria"])
                self.assertTrue(t["fail_to_pass"])
                self.assertEqual(t["validation"]["after_failed"], [])


if __name__ == "__main__":
    unittest.main()
