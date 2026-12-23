"""atlas_phase_rig without omp: its Claude Code side meets every pinned expectation, and judge() sees a difference."""

import tempfile
import unittest
from pathlib import Path

import atlas_phase_rig as rig


class PhaseRigTests(unittest.TestCase):
    def test_the_hooks_meet_the_expectations_and_a_difference_is_reported(self):
        scenario = rig.SCENARIOS["fix a bug"]
        steps = scenario["prompts"][0][1]
        with tempfile.TemporaryDirectory() as tmp:
            rows = rig.run_claude(rig.Side(Path(tmp).resolve(), scenario), scenario)
        self.assertEqual(rig.judge(steps, rows, rows), [])
        ungated = [{**r, "denied": False} for r in rows]
        self.assertTrue(rig.judge(steps, rows, ungated))


if __name__ == "__main__":
    unittest.main()
