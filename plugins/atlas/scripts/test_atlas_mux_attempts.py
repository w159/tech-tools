#!/usr/bin/env python3
"""atlas_mux best-of-N attempt planning/choice (R026) and the lead step loop (R089)."""
import pathlib
import subprocess
import sys
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _test_isolation  # noqa: F401,E402

import atlas_mux  # noqa: E402


class BestOfNTests(unittest.TestCase):
    def _rec(self):
        return {"team_id": "t1", "isolation": "worktree", "members": [
            {"name": "implementer-1", "role": "implementer"}, {"name": "verifier-1", "role": "verifier"}]}

    def test_plan_gives_n_distinct_worktrees_for_an_edit_member(self):
        with unittest.mock.patch.object(atlas_mux, "_is_git_repo", return_value=True):
            plan = atlas_mux.best_of_n_plan(self._rec(), "/r", "implementer-1", 3)
        self.assertEqual(sorted(plan), ["implementer-1-a1", "implementer-1-a2", "implementer-1-a3"])
        self.assertEqual(plan["implementer-1-a2"]["branch"], "worker/t1-implementer-1-a2")
        self.assertEqual(len({p["path"] for p in plan.values()}), 3)

    def test_plan_empty_without_worktree_isolation_or_for_read_only_member(self):
        rec = self._rec()
        with unittest.mock.patch.object(atlas_mux, "_is_git_repo", return_value=True):
            self.assertEqual(atlas_mux.best_of_n_plan(rec, "/r", "verifier-1", 3), {})
            self.assertEqual(atlas_mux.best_of_n_plan(rec, "/r", "implementer-1", 0), {})
            rec["isolation"] = "shared"
            self.assertEqual(atlas_mux.best_of_n_plan(rec, "/r", "implementer-1", 3), {})

    def test_pick_prefers_tests_then_verifier_then_smallest_diff(self):
        a = [
            {"name": "a1", "tests_pass": False, "verified": True, "diff_lines": 1},
            {"name": "a2", "tests_pass": True, "verified": False, "diff_lines": 5},
            {"name": "a3", "tests_pass": True, "verified": True, "diff_lines": 40},
            {"name": "a4", "tests_pass": True, "verified": True, "diff_lines": 9},
        ]
        self.assertEqual(atlas_mux.best_of_n_pick(a)["name"], "a4")

    def test_pick_none_when_no_attempt_passes_tests(self):
        self.assertIsNone(atlas_mux.best_of_n_pick([{"name": "a1", "tests_pass": False}]))
        self.assertIsNone(atlas_mux.best_of_n_pick([]))


class StepLoopTests(unittest.TestCase):
    def test_each_step_starts_only_after_the_previous_one_ends(self):
        events, done = [], set()

        def spawn(step):
            events.append(("spawn", step))
            return {"ok": True}

        def is_done(step):
            events.append(("poll", step))
            done.add(step)  # the worker ends on the first poll
            return True

        out = atlas_mux.run_steps(["research", "implement", "verify"], spawn, is_done, sleep=lambda s: None)
        self.assertEqual([e[1] for e in events if e[0] == "spawn"], ["research", "implement", "verify"])
        self.assertEqual(events[:2], [("spawn", "research"), ("poll", "research")])
        self.assertEqual([r["step"] for r in out], ["research", "implement", "verify"])

    def test_loop_stops_at_a_failed_spawn(self):
        spawned = []

        def spawn(step):
            spawned.append(step)
            return {"ok": step != "implement", "error": "boom"}

        out = atlas_mux.run_steps(["research", "implement", "verify"], spawn, lambda s: True, sleep=lambda s: None)
        self.assertEqual(spawned, ["research", "implement"])
        self.assertFalse(out[-1]["ok"])

    def test_loop_gives_up_after_max_polls(self):
        out = atlas_mux.run_steps(["a", "b"], lambda s: {"ok": True}, lambda s: False, sleep=lambda s: None, max_polls=3)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["error"], "timeout")


if __name__ == "__main__":
    unittest.main()
