"""Headless per-stage loop: a stage that overflows the context is split and re-run in fresh sessions."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _test_isolation  # noqa: E402,F401
import atlas_stage_loop  # noqa: E402

OVERFLOW = (1, "error: context_limit_exceeded")


def fake_runner(max_steps):
    calls = []

    def run(steps):
        calls.append(list(steps))
        return OVERFLOW if len(steps) > max_steps else (0, "ok")

    return run, calls


class StageLoopTest(unittest.TestCase):
    def test_clean_stage_runs_once(self):
        run, calls = fake_runner(9)
        res = atlas_stage_loop.run_stage(["a", "b"], run)
        self.assertEqual((res["status"], len(calls)), ("done", 1))

    def test_overflow_splits_in_halves_until_it_fits(self):
        run, calls = fake_runner(1)
        res = atlas_stage_loop.run_stage(["a", "b", "c"], run)
        self.assertEqual(res["status"], "done")
        self.assertEqual([c for c in calls if len(c) == 1], [["a"], ["b"], ["c"]])

    def test_single_step_overflow_is_blocked_not_looped(self):
        run, calls = fake_runner(0)
        res = atlas_stage_loop.run_stage(["huge"], run)
        self.assertEqual((res["status"], res["blocked"]), ("blocked", ["huge"]))
        self.assertEqual(len(calls), 1)

    def test_other_failure_is_not_split(self):
        res = atlas_stage_loop.run_stage(["a", "b"], lambda s: (1, "boom"))
        self.assertEqual(res["status"], "failed")


if __name__ == "__main__":
    unittest.main()
