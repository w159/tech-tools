"""atlas_trials_bench: seeded, reproducible, uses the real engine, injecting everything hurts."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import atlas_trials_bench as tb  # noqa: E402  (puts the plugin scripts dir on sys.path)
import atlas_trials  # noqa: E402


class TrialsBenchTests(unittest.TestCase):
    def test_uses_real_engine(self):
        self.assertIs(tb.atlas_trials, atlas_trials)
        self.assertIn("plugins", Path(atlas_trials.__file__).parts)

    def test_seeded_run_is_reproducible(self):
        self.assertEqual(tb.run_seed(3, 150), tb.run_seed(3, 150))

    def test_inject_all_costs_more_context_than_trials(self):
        r = tb.run_seed(1, 200)
        self.assertGreater(r["chars_per_session_all"], r["chars_per_session_trials"])
        self.assertEqual(r["chars_per_session_none"], 0)
        self.assertLess(r["expected_clean_all"], r["expected_clean_none"] + 0.2)

    def test_bench_shape(self):
        b = tb.run_bench(seeds=2, sessions=120)
        self.assertEqual(set(b), {"seeds", "sessions", "tail", "effect", "mean", "min", "max"})
        self.assertIn("harmful_proven_or_trial", b["mean"])

    def test_trials_beats_all_and_none_and_proves_no_harmful_lesson(self):
        # Fixed seed set, +0.08 helpful effect, 400 sessions.
        b = tb.run_bench(seeds=8, sessions=400, effect_size=0.08)
        m = b["mean"]
        self.assertGreater(m["clean_last100_trials"], m["clean_last100_all"])
        self.assertGreater(m["clean_last100_trials"], m["clean_last100_none"])
        self.assertEqual(b["max"]["harmful_proven"], 0)

    def test_per_kind_world_is_reproducible_and_credits_by_mode(self):
        a = tb.run_seed(2, 150, credit_by="kind")
        self.assertEqual(a, tb.run_seed(2, 150, credit_by="kind"))
        # the world draws are shared, so the no-lesson policy is identical under both credits
        self.assertEqual(a["clean_all_none"], tb.run_seed(2, 150, credit_by="clean")["clean_all_none"])


if __name__ == "__main__":
    unittest.main()
