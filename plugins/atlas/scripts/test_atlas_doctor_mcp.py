"""check_mcp_servers: claude-mem, context-mode, lean-ctx and ponytail are found from the
Claude config (user and project mcpServers, installed plugins), not from $PATH."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _test_isolation  # noqa: F401,E402
import json  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402

import atlas_doctor  # noqa: E402


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


class McpServersCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cj = os.path.join(self.tmp, ".claude.json")
        self.plugins = os.path.join(self.tmp, "plugins")

    def run_check(self):
        return atlas_doctor.check_mcp_servers(self.cj, self.plugins)

    def test_no_config_is_skipped_not_failed(self):
        ok, detail = self.run_check()
        self.assertTrue(ok)
        self.assertIn("not identified in this pass", detail)

    def test_user_and_project_servers_and_plugins_are_found(self):
        write(
            self.cj,
            {
                "mcpServers": {"lean-ctx": {}},
                "projects": {"/p": {"mcpServers": {"context_mode": {}}}},
            },
        )
        write(
            os.path.join(self.plugins, "installed_plugins.json"),
            {"plugins": {"claude-mem@x": [{}], "ponytail@y": [{}]}},
        )
        ok, detail = self.run_check()
        self.assertTrue(ok, detail)

    def test_missing_tools_are_named_and_fail(self):
        write(self.cj, {"mcpServers": {"lean-ctx": {}}})
        ok, detail = self.run_check()
        self.assertFalse(ok)
        for name in ("claude-mem", "context-mode", "ponytail"):
            self.assertIn(name, detail)
        self.assertNotIn("lean-ctx,", detail)

    def test_plugin_mcp_json_servers_count(self):
        ip = os.path.join(self.tmp, "cache", "cm")
        write(os.path.join(ip, ".mcp.json"), {"mcpServers": {"context-mode": {}}})
        write(
            os.path.join(self.plugins, "installed_plugins.json"),
            {"plugins": {"other@z": [{"installPath": ip}]}},
        )
        write(self.cj, {"mcpServers": {}})
        _, detail = self.run_check()
        self.assertNotIn("context-mode", detail)

    def test_unreadable_config_does_not_raise(self):
        with open(self.cj, "w") as f:
            f.write("{not json")
        ok, detail = self.run_check()
        self.assertTrue(ok)
        self.assertIn("not identified in this pass", detail)


if __name__ == "__main__":
    unittest.main()
