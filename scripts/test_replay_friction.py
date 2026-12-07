"""Smoke test for scripts/replay_friction.py: one friction and one control scenario against the
current plugin tree (as both before and after), checking the report shape and that the control blocks.

Run from this directory: python3 -m pytest -q -p no:cacheprovider test_replay_friction.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replay_friction as rf  # noqa: E402

PLUGIN = os.path.join(HERE, "..", "plugins", "atlas")


class ReplayFrictionSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = rf.replay(PLUGIN, PLUGIN, 1, rf.select("F2,C1"))
        cls.text, cls.fail = rf.render(cls.results, None, 1)

    def test_result_shape(self):
        names = [r["name"] for r in self.results["scenarios"]]
        self.assertEqual(names, ["F2", "C1"])
        for r in self.results["scenarios"]:
            for tree in ("before", "after"):
                for key in ("blocks", "denials", "tokens", "wall_ms_median", "blocks_per_prompt"):
                    self.assertIn(key, r[tree])

    def test_control_still_blocks(self):
        c1 = next(r for r in self.results["scenarios"] if r["name"] == "C1")
        self.assertGreaterEqual(c1["after"]["blocks"], 1)
        self.assertGreater(c1["after"]["tokens"], 0)
        self.assertFalse(self.fail)
        self.assertIn("C1: blocks", self.text)
        self.assertIn("PASS", self.text)

    def test_full_evidence_friction_scenario_is_clean(self):
        f2 = next(r for r in self.results["scenarios"] if r["name"] == "F2")
        self.assertEqual(f2["after"]["denials"], 0)

    def test_report_text(self):
        for needle in ("Stop blocks per human prompt", "Tripwire denials", "chars / 4",
                       "cost: pass --usd-per-mtok", "TOTAL"):
            self.assertIn(needle, self.text)

    def test_cli_writes_json(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.json")
            p = subprocess.run([sys.executable, os.path.join(HERE, "replay_friction.py"),
                                "--before", PLUGIN, "--after", PLUGIN, "--reps", "1",
                                "--scenarios", "C1", "--usd-per-mtok", "3", "--json", out],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("$", p.stdout)
            data = json.load(open(out))
            self.assertEqual(data["scenarios"][0]["name"], "C1")


if __name__ == "__main__":
    unittest.main()
