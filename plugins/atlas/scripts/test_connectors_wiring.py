#!/usr/bin/env python3
"""Verify the vendor connector wiring (shipped by armada): .mcp.json, plugin.json userConfig, and bundles.

This test is intentionally data-driven from the filesystem so it stays current
as connectors are added or removed inside plugins/armada/mcp/.
"""

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import json
import re
import unittest
from pathlib import Path

PLUGINS_ATLAS = Path(__file__).parent.parent
# The vendor connectors moved from atlas to armada; their wiring is asserted there.
PLUGINS_ARMADA = PLUGINS_ATLAS.parent / "armada"
MCP_DIR = PLUGINS_ARMADA / "mcp"
PLUGIN_JSON = PLUGINS_ARMADA / ".claude-plugin" / "plugin.json"
MCP_JSON = PLUGINS_ARMADA / ".mcp.json"

# userConfig interpolation pattern used in this repo's .mcp.json files.
_INTERPOLATION_RE = re.compile(r"\$\{user_config\.([a-z_][a-z0-9_]*)\}")


def _discover_connectors() -> dict[str, Path]:
    """Return a map of connector name -> vendored entry point.

    Node connectors ship a single ESM bundle (mcp/<name>/server.mjs); Python
    connectors ship a vendored source tree with its own pyproject.toml.
    """
    connectors: dict[str, Path] = {}
    if MCP_DIR.exists():
        for bundle in sorted(MCP_DIR.glob("*/server.mjs")):
            connectors[bundle.parent.name] = bundle
        for project in sorted(MCP_DIR.glob("*/pyproject.toml")):
            connectors.setdefault(project.parent.name, project)
    return connectors


class TestConnectorsWiring(unittest.TestCase):
    def setUp(self) -> None:
        with PLUGIN_JSON.open() as f:
            self.plugin = json.load(f)
        with MCP_JSON.open() as f:
            self.mcp = json.load(f)
        self.connectors = _discover_connectors()
        self.user_config = self.plugin.get("userConfig", {})
        self.mcp_servers = self.mcp.get("mcpServers", {})

    def test_plugin_json_declares_mcp_servers_reference(self) -> None:
        self.assertEqual(
            self.plugin.get("mcpServers"),
            "./.mcp.json",
            "plugin.json must point at the bundled .mcp.json",
        )

    def test_mcp_json_exists(self) -> None:
        self.assertTrue(MCP_JSON.exists(), f"{MCP_JSON} must exist")

    def test_mcp_json_references_every_bundle(self) -> None:
        missing = sorted(set(self.connectors) - set(self.mcp_servers))
        self.assertEqual(
            missing,
            [],
            "every vendored connector must have a matching mcpServers entry",
        )

    def test_every_mcp_server_has_a_bundle(self) -> None:
        extra = sorted(set(self.mcp_servers) - set(self.connectors))
        self.assertEqual(
            extra,
            [],
            "every mcpServers entry must have a vendored mcp/<name>/ entry point",
        )

    def test_connectors_are_discoverable_at_all(self) -> None:
        """Guard against a discovery bug making every bundle test vacuous."""
        self.assertTrue(
            self.connectors,
            f"no connector bundles discovered under {MCP_DIR}; discovery is broken",
        )

    def test_mcp_server_runs_vendored_bundle_through_env_preloader(self) -> None:
        for name, entry in self.connectors.items():
            server = self.mcp_servers[name]
            if "url" in server:
                # Remote MCP server (cipp): nothing is launched locally.
                self.assertNotIn("command", server, name)
                continue
            if entry.name == "server.mjs":
                self.assertEqual(
                    server.get("command"),
                    "node",
                    f"{name}: vendored ESM bundles are launched with node",
                )
                self.assertEqual(
                    server.get("args"),
                    [
                        "--import",
                        "${CLAUDE_PLUGIN_ROOT}/mcp/_env/load.mjs",
                        f"${{CLAUDE_PLUGIN_ROOT}}/mcp/{name}/server.mjs",
                    ],
                    f"{name}: must preload the env loader, then run its own server.mjs",
                )
                continue
            # Python connector: uv resolves the vendored project's own pinned
            # dependencies, then the Python preloader runs its server module.
            self.assertEqual(
                server.get("command"),
                "uv",
                f"{name}: vendored Python connectors are launched with uv",
            )
            args = server.get("args") or []
            self.assertEqual(
                args[:5],
                [
                    "run",
                    "--project",
                    f"${{CLAUDE_PLUGIN_ROOT}}/mcp/{name}",
                    "python",
                    "${CLAUDE_PLUGIN_ROOT}/mcp/_env/load.py",
                ],
                f"{name}: must run its vendored project through the Python env preloader",
            )
            self.assertEqual(
                len(args), 6, f"{name}: preloader takes exactly one module argument"
            )

    def test_every_interpolated_user_config_key_exists(self) -> None:
        referenced: set[str] = set()
        for server in self.mcp_servers.values():
            for value in server.get("env", {}).values():
                for match in _INTERPOLATION_RE.finditer(value):
                    referenced.add(match.group(1))

        missing = sorted(referenced - set(self.user_config))
        self.assertEqual(
            missing,
            [],
            "every ${user_config.<key>} in .mcp.json must be declared in plugin.json",
        )

    def _oauth_client_id_keys(self) -> set[str]:
        found: set[str] = set()
        for server in self.mcp_servers.values():
            client_id = (server.get("oauth") or {}).get("clientId", "")
            found.update(_INTERPOLATION_RE.findall(client_id))
            for env_name, value in server.get("env", {}).items():
                if "CLIENT_ID" in env_name:
                    found.update(_INTERPOLATION_RE.findall(value))
        return found

    def test_every_user_config_key_defaults_to_empty_string(self) -> None:
        bad: list[str] = []
        for key, spec in self.user_config.items():
            # Connector keys are strings; a boolean toggle (atlas_mod_sound) is not a credential.
            if spec.get("type") == "boolean":
                continue
            default = spec.get("default")
            # An OAuth client id (oauth.clientId or a *CLIENT_ID* env var) is public and ships with a default.
            if key in self._oauth_client_id_keys():
                continue
            if default != "":
                bad.append(f"{key}={default!r}")
        self.assertEqual(
            bad,
            [],
            "every connector userConfig key must default to the empty string for inert-by-default",
        )

    def test_user_config_entries_for_every_connector(self) -> None:
        """Each connector's required env vars are backed by userConfig keys."""
        for name, server in self.mcp_servers.items():
            env = server.get("env", {})
            required_envs = {
                k
                for k, v in env.items()
                if k not in {"MCP_TRANSPORT", "LOG_LEVEL"}
                and _INTERPOLATION_RE.search(v)
            }
            for env_key in required_envs:
                config_keys = {
                    m.group(1) for m in _INTERPOLATION_RE.finditer(env[env_key])
                }
                self.assertTrue(
                    config_keys.issubset(set(self.user_config)),
                    f"{name}: env {env_key} references undeclared userConfig key(s) {sorted(config_keys - set(self.user_config))}",
                )


class TestAtlasDeclaresNoConnectors(unittest.TestCase):

    """Clean break: atlas ships no vendor servers, bundles or credential keys."""
    def test_atlas_has_no_mcp_servers_bundles_or_connector_keys(self) -> None:
        manifest = json.loads(
            (PLUGINS_ATLAS / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        self.assertNotIn("mcpServers", manifest)
        self.assertFalse((PLUGINS_ATLAS / ".mcp.json").exists())
        self.assertFalse((PLUGINS_ATLAS / "mcp").exists())
        # atlas may declare its own settings (atlas_*), but never a vendor
        # connector credential: those live on armada only.
        atlas_keys = set(manifest.get("userConfig", {}))
        self.assertTrue(
            all(key.startswith("atlas_") for key in atlas_keys),
            f"non-atlas userConfig keys on atlas: {sorted(atlas_keys)}",
        )
        armada = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
        self.assertFalse(atlas_keys & set(armada.get("userConfig", {})))


class TestDisclosureDocMatchesHarness(unittest.TestCase):

    """references/connector-tool-disclosure.md must state what test-mcp-tools.mjs asserts."""
    HARNESS = PLUGINS_ATLAS.parent.parent / "test-mcp-tools.mjs"
    DOC = PLUGINS_ATLAS / "references" / "connector-tool-disclosure.md"

    def _harness(self) -> dict[str, tuple[int, int]]:
        text = self.HARNESS.read_text(encoding="utf-8")
        start = text.index("const CONNECTORS = {")
        end = text.index("\n};", start)
        out: dict[str, tuple[int, int]] = {}
        for block in re.split(r"\n  (?=\w+: \{)", text[start:end])[1:]:
            name = block.split(":", 1)[0]
            floor_m = re.search(r"floor: (\d+)", block)
            bare_m = re.search(r"bare: \[([^\]]*)\]", block)
            assert floor_m is not None and bare_m is not None, name
            floor = int(floor_m.group(1))
            bare = bare_m.group(1)
            out[name] = (len(re.findall(r"'[^']+'", bare)), floor)
        return out

    def _doc(self) -> dict[str, tuple[int, int]]:
        text = self.DOC.read_text(encoding="utf-8")
        table = text.split("<!-- connector-table:start -->")[1].split(
            "<!-- connector-table:end -->"
        )[0]
        rows = re.findall(r"^\| (\w+) \| (\d+) \| (\d+) \|", table, re.M)
        return {n: (int(a), int(b)) for n, a, b in rows}

    def test_table_matches_harness_for_every_connector(self) -> None:
        harness = self._harness()
        self.assertEqual(len(harness), 12)
        self.assertEqual(self._doc(), harness)


if __name__ == "__main__":
    unittest.main()
