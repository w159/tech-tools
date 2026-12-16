"""R091 first slice: the two prose lines SessionStart repeats from the output style stay small.

The full context target is 2000 bytes; this pins the part trimmed so far so it cannot regrow.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402
import unittest
from unittest import mock

import session_boot

PROSE_BYTES_MAX = 800


class BootProseBudget(unittest.TestCase):
    def test_header_rule_and_team_flow_fit_budget(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": "/p"}):
            total = len(session_boot.team_flow_line().encode()) + len(
                session_boot.status_contract_lines()[0].encode()
            )
        self.assertLessEqual(total, PROSE_BYTES_MAX)

    def test_pinned_phrases_survive(self):
        text = session_boot.status_contract_lines()[0]
        self.assertIn("only the header", text)
        self.assertIn("Before the first tool call", text)
        self.assertIn("atlas_mux.py", session_boot.team_flow_line())


if __name__ == "__main__":
    unittest.main()
