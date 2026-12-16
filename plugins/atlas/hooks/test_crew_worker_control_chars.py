"""R084: crew_worker parses a payload with raw control characters instead of dropping it."""

import io
import os
import sys
import unittest
from unittest import mock

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402

import crew_worker  # noqa: E402


class ControlCharTest(unittest.TestCase):
    def test_raw_tab_in_a_string_is_parsed(self):
        seen = []
        stdin = io.StringIO('{"tool_name": "Bash", "tool_input": {"command": "a\tb"}}')
        with (
            mock.patch.dict(os.environ, {"ATLAS_CREW_WORKER": "w1"}),
            mock.patch.object(sys, "argv", ["crew_worker.py", "PreToolUse"]),
            mock.patch.object(sys, "stdin", stdin),
            mock.patch.object(crew_worker, "pre_tool_use", side_effect=seen.append),
        ):
            self.assertEqual(crew_worker.main(), 0)
        self.assertEqual(seen[0]["tool_name"], "Bash")


if __name__ == "__main__":
    unittest.main()
