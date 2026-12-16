"""R052: storing a scope prunes atlas-scope files older than the scope TTL."""

import os
import sys
import tempfile
import time
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402

import prompt_optimizer_core as P  # noqa: E402


class ScopePruneTest(unittest.TestCase):
    def test_old_scope_files_are_removed_on_store(self):
        root = tempfile.mkdtemp()
        d = os.path.join(root, ".atlas", ".run", "atlas-scope")
        os.makedirs(d)
        old, fresh = os.path.join(d, "old.json"), os.path.join(d, "fresh.json")
        for p in (old, fresh):
            with open(p, "w") as f:
                f.write("{}")
        t = time.time() - P._SCOPE_TTL_S - 60
        os.utime(old, (t, t))
        P._prune_scopes(os.path.join(d, "new.json"))
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(fresh))


if __name__ == "__main__":
    unittest.main()
