"""R073(5): the tripwire test module must not inherit ATLAS_* from a worker pane's environment."""

import os
import sys
import unittest

HOOKS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HOOKS)
sys.path.insert(0, os.path.join(HOOKS, "..", "scripts"))
import _test_isolation  # noqa: F401,E402
import test_dispatch_tripwire as tdt  # noqa: E402


class WorkerEnvScrubTest(unittest.TestCase):
    def test_module_setup_hides_ambient_atlas_vars_and_teardown_restores_them(self):
        os.environ["ATLAS_WORKER_NAME"] = "pane-leak"
        try:
            tdt.setUpModule()
            try:
                self.assertNotIn("ATLAS_WORKER_NAME", os.environ)
                self.assertEqual(os.environ.get("ATLAS_BURST_SECS"), "0")
            finally:
                tdt.tearDownModule()
            self.assertEqual(os.environ.get("ATLAS_WORKER_NAME"), "pane-leak")
        finally:
            os.environ.pop("ATLAS_WORKER_NAME", None)


if __name__ == "__main__":
    unittest.main()
