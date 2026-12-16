"""R030: stamped_by is a worker name only when the worker proves it with its owner token."""

import _test_isolation  # noqa: F401,E402
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))

import atlas_finding
import atlas_todo


class StampedByToken(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.tok = atlas_todo.issue_owner_token(self.root, "w1")

    def stamp(self, name="w1", token=None):
        env = {"ATLAS_PROJECT_ROOT": self.root, "ATLAS_WORKER_NAME": name}
        if token:
            env["ATLAS_OWNER_TOKEN"] = token
        with mock.patch.dict(os.environ, env):
            if not token:
                os.environ.pop("ATLAS_OWNER_TOKEN", None)
            return atlas_finding._writer(None)

    def test_valid_token_keeps_worker_name(self):
        self.assertEqual(self.stamp(token=self.tok), "w1")

    def test_forged_name_without_token_is_the_lead(self):
        self.assertEqual(self.stamp(), "lead")

    def test_wrong_token_is_the_lead(self):
        self.assertEqual(self.stamp(token="0" * len(self.tok)), "lead")

    def test_name_with_no_issued_token_is_kept(self):
        # a worker the board never issued a token to (legacy spawn) keeps the old behavior
        self.assertEqual(self.stamp(name="other"), "other")


if __name__ == "__main__":
    unittest.main()
