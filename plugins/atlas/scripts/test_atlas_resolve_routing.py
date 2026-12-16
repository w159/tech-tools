"""Outcome-fed model routing: a per-role override is honoured only inside the role's tier_allow."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _test_isolation  # noqa: E402,F401
import atlas_resolve  # noqa: E402


def impl_models(res):
    return {s["model"] for s in res["team"] if s["role"] == "implementer"}


class RoutingTest(unittest.TestCase):
    def test_override_applies_inside_tier_allow(self):
        res = atlas_resolve.resolve("implement", "medium", routing={"implementer": "opus"})
        self.assertEqual(impl_models(res), {"opus"})

    def test_override_outside_tier_allow_ignored(self):
        res = atlas_resolve.resolve("implement", "medium", routing={"implementer": "haiku"})
        self.assertEqual(impl_models(res), {"sonnet"})

    def test_learn_routing_picks_best_pass_rate_with_enough_samples(self):
        runs = [{"role": "implementer", "model": "opus", "ok": True}] * 5
        runs += [{"role": "implementer", "model": "sonnet", "ok": i < 2} for i in range(5)]
        runs += [{"role": "implementer", "model": "haiku", "ok": True}] * 5  # not in tier_allow
        self.assertEqual(atlas_resolve.learn_routing(runs, min_n=5), {"implementer": "opus"})

    def test_learn_routing_ignores_thin_data(self):
        runs = [{"role": "implementer", "model": "opus", "ok": True}] * 2
        self.assertEqual(atlas_resolve.learn_routing(runs, min_n=5), {})

    def test_load_routing_reads_env_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "routing.json")
            f.write_text(json.dumps({"implementer": "opus"}))
            os.environ["ATLAS_ROUTING_FILE"] = str(f)
            try:
                self.assertEqual(atlas_resolve.load_routing(), {"implementer": "opus"})
            finally:
                del os.environ["ATLAS_ROUTING_FILE"]
            self.assertEqual(atlas_resolve.load_routing(), {})

    def test_record_then_learn_writes_routing_file(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["ATLAS_ROUTING_FILE"] = str(Path(d, "routing.json"))
            try:
                for i in range(5):
                    self.assertEqual(atlas_resolve.main(["record", "implementer", "opus", "ok"]), 0)
                    atlas_resolve.main(["record", "implementer", "sonnet", "ok" if i < 2 else "fail"])
                self.assertEqual(atlas_resolve.main(["learn"]), 0)
                self.assertEqual(atlas_resolve.load_routing(), {"implementer": "opus"})
                self.assertEqual(atlas_resolve.main(["record", "implementer", "opus", "maybe"]), 2)
            finally:
                del os.environ["ATLAS_ROUTING_FILE"]


if __name__ == "__main__":
    unittest.main()
