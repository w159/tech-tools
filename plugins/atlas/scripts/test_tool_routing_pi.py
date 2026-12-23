"""Under Pi (ATLAS_HARNESS=pi) only Pi's own config says which servers and packages exist; Claude Code's is ignored."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "hooks")]

import _test_isolation  # noqa: E402,F401  (redirects ~/.atlas to a tempdir)
import dispatch_tripwire_core  # noqa: E402
import recall_gate  # noqa: E402
import tool_routing  # noqa: E402


class PiConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.project = Path(tmp.name) / "home", Path(tmp.name) / "project"
        env = {"HOME": str(self.home), "ATLAS_HARNESS": "pi", "PI_CODING_AGENT_DIR": ""}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def put(self, path: Path, doc: dict):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc))

    def test_claude_config_does_not_count(self):
        self.put(self.home / ".claude.json", {"mcpServers": {"lean-ctx": {}, "claude-mem": {}}})
        self.put(self.home / ".claude" / "settings.json", {"enabledPlugins": {"claude-mem@x": True}})
        root = str(self.project)
        self.assertFalse(tool_routing.mcp_configured("lean-ctx", root))
        self.assertFalse(tool_routing.plugin_enabled("claude-mem", root))
        self.assertFalse(recall_gate.recall_possible(root))
        self.assertEqual(dispatch_tripwire_core._lean_ctx_loadable_keys(self.project), [])

    def test_pi_servers_count_and_a_project_can_turn_one_off(self):
        self.put(self.home / ".pi" / "agent" / "mcp.json", {"mcpServers": {"lean_ctx": {"command": "x"}, "claude-mem": {"command": "y"}}})
        root = str(self.project)
        self.assertTrue(tool_routing.mcp_configured("lean-ctx", root))
        self.assertTrue(recall_gate.recall_possible(root))
        self.assertEqual(recall_gate.recall_route(root), "mcp__claude_mem__search")
        self.put(self.project / ".pi" / "mcp.json", {"mcpServers": {"claude-mem": {"enabled": False}}})
        self.assertFalse(recall_gate.recall_possible(root))
        self.assertTrue(tool_routing.mcp_configured("lean-ctx", root))

    def test_packages_count_in_every_source_form(self):
        packages = ["npm:@scope/context-mode@1.2.3", {"source": "git:github.com/x/ponytail.git@v2"}, "/src/claude-mem"]
        self.put(self.home / ".pi" / "agent" / "settings.json", {"packages": packages})
        for name in ("context-mode", "ponytail", "claude-mem"):
            self.assertTrue(tool_routing.plugin_enabled(name), name)
        self.assertFalse(tool_routing.plugin_enabled("lean-ctx"))


if __name__ == "__main__":
    unittest.main()
