"""R016: a failing completion-gate condition is put on the lesson-trials on/off split."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import atlas_trials  # noqa: E402
import completion_gate_core as core  # noqa: E402


class GateAblation(unittest.TestCase):
    def run(self, result=None):
        with mock.patch.dict(os.environ, {"ATLAS_GATE_ABLATION": "on"}):
            return super().run(result)

    def test_default_is_off_so_a_gate_never_opens_by_accident(self):
        with mock.patch.dict(os.environ, {"ATLAS_GATE_ABLATION": ""}):
            self.assertTrue(all(not core._ablate(self.root, "s%d" % i, "e", False) for i in range(20)))

    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.root = Path(self._d.name)
        (self.root / ".atlas").mkdir()
        self.addCleanup(self._d.cleanup)

    def test_failing_condition_is_split_and_passing_one_is_untouched(self):
        arms = {core._ablate(self.root, "s%d" % i, "e", False) for i in range(40)}
        self.assertEqual(arms, {True, False})  # off arm passes, on arm still blocks
        self.assertTrue(all(core._ablate(self.root, "p%d" % i, "e", True) for i in range(10)))

    def test_retired_condition_stops_blocking(self):
        for i in range(60):
            core._ablate(self.root, "s%d" % i, "e", False)
            atlas_trials.credit(self.root, "s%d" % i, True)  # clean either way: no effect
        self.assertTrue(all(core._ablate(self.root, "n%d" % i, "e", False) for i in range(10)))

    def test_no_atlas_dir_or_engine_off_keeps_the_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(core._ablate(Path(d), "s1", "e", False))
        with mock.patch.dict(os.environ, {"ATLAS_TRIALS": "off"}):
            self.assertFalse(core._ablate(self.root, "s1", "e", False))


if __name__ == "__main__":
    unittest.main()
