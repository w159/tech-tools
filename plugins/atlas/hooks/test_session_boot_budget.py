"""R091 first slice: the two prose lines SessionStart repeats from the output style stay small.

The full context target is 2000 bytes; this pins the part trimmed so far so it cannot regrow.
"""

import json
import os
import subprocess
import sys
import tempfile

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

    def test_the_lead_is_told_the_steps_before_its_first_edit(self):
        hook = os.path.join(os.path.dirname(os.path.abspath(__file__)), "session_boot.py")
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, ".git"))  # its own project: another test's folders above it do not count
            payload = json.dumps({"session_id": "s-boot", "source": "startup", "cwd": tmp, "hook_event_name": "SessionStart"})

            def boot(gate):
                env = {**os.environ, "HOME": tmp, "ATLAS_HOME": tmp, "ATLAS_MODE": "", "ATLAS_PHASE_GATE": gate, "ATLAS_DASHBOARD": "off"}
                return subprocess.run([sys.executable, hook], input=payload, capture_output=True, text=True, cwd=tmp, env=env).stdout

            self.assertIn("build-loop.md", boot(""))  # no source code here yet
            self.assertNotIn("record-plan", boot(""))
            with open(os.path.join(tmp, "main.py"), "w") as f:
                f.write("x = 1\n")
            self.assertIn("record-plan --session s-boot", boot(""))
            self.assertNotIn("record-plan", boot("off"))


if __name__ == "__main__":
    unittest.main()
