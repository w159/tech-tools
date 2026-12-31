"""On Pi (ATLAS_HARNESS=pi) there is no ToolSearch: a gate must not demand it or
name it as the fix. Claude Code's own wording is pinned next to each case."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dispatch_tripwire_core as dt  # noqa: E402
import tripwire_shell_policy as shell_policy  # noqa: E402

BRIEF = "TOOLS: rg, read, bash, bun; lean-ctx ctx_read/ctx_search when offered.\n"


class PiWording(unittest.TestCase):
    def setUp(self):
        for p in (
            mock.patch.object(dt, "_lean_ctx_reachable", return_value=True),
            mock.patch.dict(os.environ, {"ATLAS_HARNESS": "pi", "ATLAS_TOOLKIT_LOAD": ""}),
        ):
            p.start()
            self.addCleanup(p.stop)

    def gap(self, prompt):
        return dt._toolkit_gap({"subagent_type": "atlas:verifier", "prompt": prompt})

    def test_a_brief_that_names_lean_ctx_passes(self):
        self.assertIsNone(self.gap(BRIEF))
        with mock.patch.dict(os.environ, {"ATLAS_HARNESS": ""}):
            self.assertEqual(self.gap(BRIEF), "atlas:verifier")

    def test_a_brief_without_a_navigation_tool_is_still_denied(self):
        self.assertEqual(self.gap("TOOLS: rg, read, bash\n"), "atlas:verifier")
        self.assertEqual(self.gap("Use lean-ctx.\n"), "atlas:verifier")

    def test_the_line_the_denial_proposes_passes_the_gate(self):
        reason = dt._toolkit_gap_reason("atlas_agent", "atlas:verifier")
        self.assertNotIn("ToolSearch", reason)
        self.assertIsNone(self.gap(reason.split("`")[1] + "\n"))

    def test_the_pasted_dispatch_is_a_call_pi_has(self):
        block = dt._role_block("atlas:verifier")
        self.assertTrue(block.startswith('atlas_agent(agent="verifier"'), block)
        self.assertNotIn("ToolSearch", block)
        self.assertIsNone(self.gap(block))

    def test_a_denied_read_names_a_loader_pi_has(self):
        reason = shell_policy._exploration_deny("cat a.py", "lean-ctx") or ""
        self.assertIn("tool_search", reason)
        self.assertIn("mcp__lean_ctx__ctx_read", reason)
        self.assertNotIn("ToolSearch", reason)
        with mock.patch.dict(os.environ, {"ATLAS_HARNESS": ""}):
            self.assertIn(
                '(not loaded? ToolSearch("select:mcp__lean-ctx__ctx_read")).',
                shell_policy._exploration_deny("cat a.py", "lean-ctx") or "",
            )


if __name__ == "__main__":
    unittest.main()
