"""O2: record_stamp_identity logs the host-written agent_id next to agent_type."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import _test_isolation  # noqa: F401,E402
import gate_evidence  # noqa: E402


class StampIdentityAgentIdTest(unittest.TestCase):
    def test_row_carries_agent_id_and_agent_type(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gate_evidence.record_stamp_identity(
                {
                    "hook_event_name": "PreToolUse",
                    "tool_name": "Bash",
                    "agent_id": "agent-abc123",
                    "agent_type": "atlas:verifier",
                    "session_id": "s1",
                    "tool_input": {"command": "python3 scripts/atlas_finding.py add --id X"},
                },
                root,
            )
            rows = [json.loads(x) for x in (root / ".atlas/.run/stamp-identity.jsonl").read_text().splitlines()]
        self.assertEqual(1, len(rows))
        self.assertEqual("atlas:verifier", rows[0]["agent_type"])
        self.assertEqual("agent-abc123", rows[0].get("agent_id"))


if __name__ == "__main__":
    unittest.main()
