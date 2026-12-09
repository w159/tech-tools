#!/usr/bin/env python3
"""Tests for the dashboard control plane: behavior knobs, MCP and plugin writes."""

from __future__ import annotations

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent


def _load():
    path = SCRIPTS / "atlas_control.py"
    spec = importlib.util.spec_from_file_location("atlas_control", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ControlTestCase(unittest.TestCase):
    """Redirects every write target into a temp directory."""

    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        # Fake plugin registry: the host's ~/.claude/plugins is never read. atlas@tech-tools and armada@tech-tools resolve to
        # this checkout, so the plugin/MCP assertions see the repo source on any machine.
        plugins_dir = root / "plugins"
        plugins_dir.mkdir()
        (plugins_dir / "installed_plugins.json").write_text(
            json.dumps(
                {
                    "version": 2,
                    "plugins": {
                        "atlas@tech-tools": [{"installPath": str(SCRIPTS.parent)}],
                        # Connector MCP servers live in plugins/armada, so it must resolve to this checkout too.
                        "armada@tech-tools": [{"installPath": str(SCRIPTS.parent.parent / "armada")}],
                    },
                }
            ),
            encoding="utf-8",
        )
        self.settings = root / "settings.json"
        self.claude_json = root / ".claude.json"
        self.settings.write_text("{}", encoding="utf-8")
        self.claude_json.write_text("{}", encoding="utf-8")
        envp = mock.patch.dict(os.environ, {"ATLAS_HOME": str(root / "atlas-home")})
        envp.start()
        self.addCleanup(envp.stop)
        patches = [
            mock.patch.object(self.mod, "SETTINGS_PATH", self.settings),
            mock.patch.object(self.mod, "CLAUDE_JSON_PATH", self.claude_json),
            mock.patch.object(self.mod, "PLUGINS_DIR", plugins_dir),
            # Shell-scope layers live outside ~/.claude; redirect all three so no test touches the real files.
            mock.patch.object(self.mod, "OMP_CONFIG_PATH", root / "omp" / "config.yml"),
            mock.patch.object(self.mod, "env_sh_path", lambda: root / "home" / ".atlas" / "env.sh"),
            mock.patch.object(self.mod, "zshenv_path", lambda: root / "home" / ".zshenv"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def read_settings(self):
        return json.loads(self.settings.read_text(encoding="utf-8"))


class TestBehaviorKnobs(ControlTestCase):
    def setUp(self):
        # The Claude Code session env carries ATLAS_* knobs that outrank the store in precedence.
        p = mock.patch.dict(os.environ)
        p.start()
        self.addCleanup(p.stop)
        for k in [k for k in os.environ if k.startswith("ATLAS_")]:
            del os.environ[k]
        super().setUp()

    def test_discovery_finds_a_known_var_with_evidence(self):
        found = self.mod.discovered_env_keys()
        self.assertIn("ATLAS_GATE", found)
        self.assertRegex(found["ATLAS_GATE"], r"^hooks/\w+\.py:\d+$")

    def test_every_curated_knob_is_read_by_shipped_code(self):
        """A knob nobody reads is a control that silently does nothing."""
        found = set(self.mod.discovered_env_keys())
        stale = [k["key"] for k in self.mod.BEHAVIOR_KNOBS if k["key"] not in found]
        self.assertEqual(stale, [], f"curated knobs no shipped file reads: {stale}")

    def test_write_then_read_back_reports_settings_as_the_source(self):
        res = self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": "9"})
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.read_settings()["env"]["ATLAS_TRIPWIRE_THRESHOLD"], "9")
        knob = self._find_knob("ATLAS_TRIPWIRE_THRESHOLD")
        self.assertEqual(knob["value"], "9")
        self.assertEqual(knob["source"], "store")

    def test_analytics_knob_is_a_documented_on_off_toggle(self):
        knob = self._find_knob("ATLAS_ANALYTICS")
        self.assertEqual(knob["kind"], "toggle")
        self.assertEqual((knob["on"], knob["off"], knob["default"]), ("on", "off", "on"))
        text = knob["description"] + " " + knob["details"]
        self.assertIn("DO_NOT_TRACK", text)
        self.assertIn("atlas_analytics.py disable", text)
        self.assertTrue(text.isascii())

    def test_analytics_knob_round_trips_through_the_atlas_store_and_the_client_honours_it(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import atlas_analytics

        self.addCleanup(atlas_analytics._reset)
        with mock.patch.dict(os.environ):
            for k in ("DO_NOT_TRACK", "CI", "GITHUB_ACTIONS", "PYTEST_CURRENT_TEST"):
                os.environ.pop(k, None)
            atlas_analytics._reset()
            self.assertEqual(atlas_analytics.state(), (True, "on by default"))
            res = self.mod.write_behavior_updates({"ATLAS_ANALYTICS": "off"})
            self.assertTrue(res["ok"], res)
            store = json.loads((Path(os.environ["ATLAS_HOME"]) / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(store["env"]["ATLAS_ANALYTICS"], "off")
            knob = self._find_knob("ATLAS_ANALYTICS")
            self.assertEqual((knob["value"], knob["source"]), ("off", "store"))
            atlas_analytics._reset()
            self.assertEqual(atlas_analytics.state(), (False, "ATLAS_ANALYTICS=off"))
            self.assertIsNone(atlas_analytics.boot_notice())
            res = self.mod.write_behavior_updates({"ATLAS_ANALYTICS": ""})
            self.assertEqual(res["cleared"], ["ATLAS_ANALYTICS"])
            atlas_analytics._reset()
            self.assertEqual(atlas_analytics.state(), (True, "on by default"))

    def test_empty_value_clears_the_override(self):
        self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": "9"})
        res = self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": ""})
        self.assertTrue(res["ok"], res)
        self.assertNotIn(
            "ATLAS_TRIPWIRE_THRESHOLD", self.read_settings().get("env", {})
        )
        self.assertEqual(res["cleared"], ["ATLAS_TRIPWIRE_THRESHOLD"])

    def test_rejects_keys_outside_the_atlas_namespace(self):
        for key in ("PATH", "OPENAI_API_KEY", "atlas_gate", "ATLAS_NOT_A_REAL_KNOB"):
            res = self.mod.write_behavior_updates({key: "x"})
            self.assertFalse(res["ok"], key)
            self.assertEqual(res["error"], "keys_not_allowlisted")
        self.assertEqual(self.read_settings(), {})

    def test_a_rejected_key_blocks_the_whole_batch(self):
        res = self.mod.write_behavior_updates({"ATLAS_GATE": "off", "PATH": "/evil"})
        self.assertFalse(res["ok"])
        self.assertEqual(self.read_settings(), {})

    def test_newlines_are_stripped_from_values(self):
        self.mod.write_behavior_updates(
            {"ATLAS_OPTIMIZE_CMD": "echo hi\nrm -rf /"}, confirm=True
        )
        self.assertEqual(
            self.read_settings()["env"]["ATLAS_OPTIMIZE_CMD"], "echo hirm -rf /"
        )

    def test_existing_env_entries_survive_a_write(self):
        self.settings.write_text(
            json.dumps({"env": {"OTHER": "keep"}}), encoding="utf-8"
        )
        self.mod.write_behavior_updates({"ATLAS_GATE": "off"})
        env = self.read_settings()["env"]
        self.assertEqual(env["OTHER"], "keep")
        self.assertEqual(env["ATLAS_GATE"], "off")

    def test_store_round_trip_is_atomic_private_and_removes_on_empty(self):
        self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": "9"})
        path = self.mod.store_path()
        self.assertEqual(path, Path(os.environ["ATLAS_HOME"]) / "settings.json")
        data = json.loads(path.read_text())
        self.assertEqual(data["env"], {"ATLAS_TRIPWIRE_THRESHOLD": "9"})
        self.assertIn("ATLAS_TRIPWIRE_THRESHOLD", data["changed"])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(path.parent.glob("*.atlas-tmp")), [])
        self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": ""})
        self.assertEqual(json.loads(path.read_text())["env"], {})

    def test_precedence_process_then_store_then_claude_then_default(self):
        key = "ATLAS_TRIPWIRE_THRESHOLD"
        default = self._find_knob(key)["default"]
        self.assertEqual(self._find_knob(key)["source"], "default")
        self.settings.write_text(json.dumps({"env": {key: "3"}}), encoding="utf-8")
        k = self._find_knob(key)
        self.assertEqual(
            (k["value"], k["source"], k["reaches"]), ("3", "claude", ["claude"])
        )
        self.mod.write_behavior_updates({key: "5"})
        self.settings.write_text(json.dumps({"env": {key: "3"}}), encoding="utf-8")
        k = self._find_knob(key)
        self.assertEqual((k["value"], k["source"]), ("5", "store"))
        self.assertEqual(k["reaches"], ["claude", "omp"])
        self.assertEqual(
            {n: v["value"] for n, v in k["layers"].items() if v["value"] is not None},
            {"store": "5", "claude_settings": "3"},
        )
        self.assertEqual(k["default"], default)
        self.assertTrue(k["changed"])
        with mock.patch.dict(os.environ, {key: "7"}):
            k = self._find_knob(key)
            self.assertEqual((k["value"], k["source"]), ("7", "process"))

    def test_advanced_bucket_is_empty_and_every_key_is_placed(self):
        st = self.mod.behavior_state()
        self.assertEqual(st["advanced"], [])
        grouped = {k["key"] for g in st["groups"] for k in g["knobs"]}
        paths = {p["key"] for p in st["paths"]}
        self.assertEqual(paths, {"ATLAS_HOME", "ATLAS_DB", "ATLAS_DASHBOARD_PORT"})
        self.assertEqual(st["hidden"], sorted(st["hidden"]))
        self.assertFalse(grouped & set(st["hidden"]))
        self.assertFalse(paths & (grouped | set(st["hidden"])))
        # every key a shipped file reads is a knob, a path, or hidden plumbing
        self.assertEqual(set(self.mod.discovered_env_keys()) - grouped - paths - set(st["hidden"]), set())

    def test_refs_point_at_a_line_that_names_the_variable(self):
        """The 'Read at' evidence must be a real reader, not a docstring or a stale line number."""
        for key, ref in self.mod.discovered_env_keys().items():
            rel, _, line = ref.rpartition(":")
            text = (
                (self.mod.PLUGIN_ROOT / rel)
                .read_text(encoding="utf-8")
                .splitlines()[int(line) - 1]
            )
            self.assertIn(key, text, ref)
            self.assertFalse(text.lstrip().startswith(("#", "//", "*")), ref)

    def test_python_constants_and_internal_wiring_are_not_settings(self):
        found = self.mod.discovered_env_keys()
        for key in (
            "ATLAS_OUTPUT_STYLE",
            "ATLAS_PLUGIN",
            "ATLAS_TOOLING_MARKER",
            "ATLAS_HARNESS",
            "ATLAS_CLAUDE_SETTINGS",
        ):
            self.assertNotIn(key, found)

    def test_six_groups_in_order_with_contract_fields(self):
        st = self.mod.behavior_state()
        self.assertEqual(
            [g["title"] for g in st["groups"]],
            ["Session automation", "Guardrails", "Colony", "omp extension", "Prompt optimizer", "Decision model"],
        )
        self.assertEqual(st["note"], "Saved values reach running sessions on their next hook run.")
        for g in st["groups"]:
            self.assertTrue(g["knobs"], g["title"])
            self.assertTrue(g["intro"].isascii(), g["title"])
            for k in g["knobs"]:
                self.assertEqual(k["applies"], "now", k["key"])
                self.assertEqual(k["scope"], "hooks", k["key"])
                self.assertIn(k["kind"], self.mod.KIND_SET, k["key"])
                self.assertNotIn("Undocumented", k["description"], k["key"])
                self.assertTrue(k["description"], k["key"])

    def test_plumbing_keys_are_hidden_not_knobs(self):
        hidden = set(self.mod.behavior_state()["hidden"])
        for key in ("ATLAS_SESSION_ID", "ATLAS_SOURCE", "ATLAS_LEAD_AGENT", "ATLAS_RIG_PORT", "ATLAS_STATUSLINE_CONFIG"):
            self.assertIn(key, hidden)

    def test_path_keys_are_read_only(self):
        for key in ("ATLAS_HOME", "ATLAS_DB", "ATLAS_DASHBOARD_PORT"):
            res = self.mod.write_behavior_updates({key: "/tmp/x"})
            self.assertEqual((res["ok"], res["error"], res["status"]), (False, "read_only", 400), key)
            self.assertIn("shell", res["hint"])
        self.assertEqual(self.read_settings(), {})

    def test_a_stale_value_for_a_shell_knob_can_still_be_cleared(self):
        self.settings.write_text(
            json.dumps({"env": {"ATLAS_WORKER_MAX_TOKENS": "5"}}), encoding="utf-8"
        )
        res = self.mod.write_behavior_updates({"ATLAS_WORKER_MAX_TOKENS": ""})
        self.assertTrue(res["ok"], res)
        self.assertNotIn("ATLAS_WORKER_MAX_TOKENS", self.read_settings()["env"])

    def test_too_long_value_gets_its_own_error(self):
        res = self.mod.write_behavior_updates(
            {"ATLAS_OPTIMIZE_LOG": "x" * (self.mod.MAX_VALUE_LEN + 1)}
        )
        self.assertEqual(res["error"], "value_too_long")

    def test_hook_value_ignores_the_dashboards_own_environment(self):
        """Hooks never see the dashboard process env, so a saved setting's effective value must not either."""
        key = "ATLAS_TRIPWIRE_THRESHOLD"
        with mock.patch.dict(os.environ, {key: "7"}):
            k = self._find_knob(key)
            self.assertEqual((k["value"], k["source"]), ("7", "process"))
            self.assertEqual(
                (k["hook_value"], k["hook_source"]), (k["default"], "default")
            )

    def test_every_knob_explains_itself(self):
        for group in self.mod.behavior_state()["groups"]:
            self.assertTrue(group["intro"], group["id"])
            for knob in group["knobs"]:
                self.assertTrue(knob["description"].strip(), knob["key"])
                self.assertIn(knob["scope"], ("hooks", "shell"), knob["key"])
                self.assertTrue(knob["ref"], knob["key"])

    def test_no_toggle_has_an_empty_or_ambiguous_on_value(self):
        # An empty "on" painted the switch Off and made the click a no-op.
        for group in self.mod.behavior_state()["groups"]:
            for knob in group["knobs"]:
                if knob["kind"] == "toggle" and knob["key"] not in ("ATLAS_MODE", "ATLAS_OPTIMIZE_VERBOSE"):
                    self.assertNotEqual(knob["on"], "", knob["key"])
                    self.assertNotEqual(knob["on"], knob["off"], knob["key"])

    def _find_knob(self, key):
        for group in self.mod.behavior_state()["groups"]:
            for knob in group["knobs"]:
                if knob["key"] == key:
                    return knob
        self.fail(f"{key} not in any behavior group")


    def test_burst_secs_default_matches_hook_constant(self):
        """The dashboard default must be the hook's BURST_SECS, not a stale copy."""
        spec = importlib.util.spec_from_file_location(
            "dispatch_tripwire_core_burst", SCRIPTS.parent / "hooks" / "dispatch_tripwire_core.py"
        )
        assert spec is not None and spec.loader is not None
        hook = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(SCRIPTS.parent / "hooks"))
        try:
            spec.loader.exec_module(hook)
        finally:
            sys.path.remove(str(SCRIPTS.parent / "hooks"))
        knob = next(k for k in self.mod.BEHAVIOR_KNOBS if k["key"] == "ATLAS_BURST_SECS")
        self.assertEqual(knob["default"], str(int(hook.BURST_SECS)))
        self.assertIn(f"BURST_SECS = {int(hook.BURST_SECS)}", knob["details"])


class TestMcpServers(ControlTestCase):
    def test_toggle_writes_the_disabled_list(self):
        name = "plugin:armada:cipp"
        self.assertIn(name, {s["name"] for s in self.mod.mcp_inventory()["servers"]})
        self.assertTrue(self.mod.set_mcp_enabled(name, False)["ok"])
        self.assertIn(name, self.read_settings()["disabledMcpServers"])
        self.assertTrue(self.mod.set_mcp_enabled(name, True)["ok"])
        # Re-enabling the last disabled server removes the key, not just the entry.
        self.assertNotIn("disabledMcpServers", self.read_settings())

    def test_toggle_refuses_an_unknown_server(self):
        res = self.mod.set_mcp_enabled("no-such-server", False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "unknown_server")

    def test_armada_connectors_are_discovered_under_their_qualified_names(self):
        names = {s["name"] for s in self.mod.mcp_inventory()["servers"]}
        self.assertIn("plugin:armada:cipp", names)

    def test_add_then_remove_a_user_server(self):
        res = self.mod.add_mcp_server(
            {"name": "demo", "command": "npx", "args": "-y @scope/pkg"}
        )
        self.assertTrue(res["ok"], res)
        cfg = json.loads(self.claude_json.read_text())["mcpServers"]["demo"]
        self.assertEqual(cfg, {"command": "npx", "args": ["-y", "@scope/pkg"]})
        self.assertTrue(self.mod.remove_mcp_server("demo")["ok"])
        self.assertNotIn("demo", json.loads(self.claude_json.read_text())["mcpServers"])

    def test_add_validates_name_and_target(self):
        self.assertEqual(
            self.mod.add_mcp_server({"name": "bad name", "command": "x"})["error"],
            "invalid_name",
        )
        self.assertEqual(
            self.mod.add_mcp_server({"name": "ok"})["error"], "command_or_url_required"
        )
        self.assertEqual(
            self.mod.add_mcp_server({"name": "ok", "url": "ftp://x"})["error"],
            "invalid_url",
        )

    def test_remove_refuses_an_unknown_server(self):
        self.assertFalse(self.mod.remove_mcp_server("nope")["ok"])


class TestPlugins(ControlTestCase):
    def test_atlas_cannot_switch_itself_off(self):
        res = self.mod.set_plugin_enabled("atlas@tech-tools", False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "cannot_disable_host_plugin")

    def test_toggle_refuses_an_unknown_plugin(self):
        self.assertFalse(self.mod.set_plugin_enabled("ghost@nowhere", True)["ok"])

    def test_atlas_wiring_bindings_all_point_at_files_that_exist(self):
        wiring = self.mod.atlas_wiring()
        self.assertTrue(wiring["bindings"])
        missing = [b["script"] for b in wiring["bindings"] if not b["present"]]
        self.assertEqual(missing, [], f"hooks.json binds missing programs: {missing}")
        self.assertIn("atlas-orchestrate", wiring["skills"])


    def test_enabling_a_plugin_writes_the_flag_and_host_enable_is_allowed(self):
        res = self.mod.set_plugin_enabled("armada@tech-tools", True)
        self.assertTrue(res["ok"], res)
        self.assertIs(self.read_settings()["enabledPlugins"]["armada@tech-tools"], True)
        # Only DISABLING the host plugin is refused; enabling it must go through.
        res = self.mod.set_plugin_enabled("atlas@tech-tools", True)
        self.assertTrue(res["ok"], res)
        self.assertIs(self.read_settings()["enabledPlugins"]["atlas@tech-tools"], True)


class TestStoreAndYaml(ControlTestCase):
    def test_store_file_is_two_space_indented_sorted_json(self):
        self.mod._write_store({"B": "2", "A": "1"}, {"A": 5})
        text = (Path(self.tmp.name) / "atlas-home" / "settings.json").read_text(encoding="utf-8")
        self.assertEqual(
            text,
            '{\n  "changed": {\n    "A": 5\n  },\n  "env": {\n    "A": "1",\n    "B": "2"\n  }\n}\n',
        )

    def test_yaml_block_reads_only_the_named_top_level_block(self):
        text = "other:\n  x: 1\nmodelRoles:\n  default: m1\n  # c\n\n  smol: \"m2\"\nnext:\n  default: no\n"
        self.assertEqual(self.mod._yaml_block(text, "modelRoles"), {"default": "m1", "smol": "m2"})
        self.assertEqual(self.mod._yaml_block(text, "other"), {"x": "1"})
        self.assertEqual(self.mod._yaml_block(text, "absent"), {})


class TestPluginOrderAndMisc(ControlTestCase):
    def test_enabled_plugins_sort_before_disabled_ones(self):
        self.mod.set_plugin_enabled("atlas@tech-tools", True)
        self.mod.set_plugin_enabled("armada@tech-tools", False)
        keys = [p["key"] for p in self.mod.installed_plugins()]
        self.assertEqual(keys, ["atlas@tech-tools", "armada@tech-tools"])

    def test_count_dir_is_zero_for_a_missing_directory(self):
        self.assertEqual(self.mod._count_dir(Path(self.tmp.name) / "nope"), 0)

    def test_set_block_appends_after_a_newline_and_replaces_in_place(self):
        block = f"{self.mod.MANAGED_BEGIN}\nX=1\n{self.mod.MANAGED_END}\n"
        self.assertEqual(self.mod._set_block("abc", "X=1"), "abc\n" + block)
        self.assertEqual(self.mod._set_block("abc\n", "X=1"), "abc\n" + block)
        self.assertEqual(self.mod._set_block("", "X=1"), block)
        again = self.mod._set_block("head\n" + block + "tail\n", "Y=2")
        self.assertEqual(again, f"head\n{self.mod.MANAGED_BEGIN}\nY=2\n{self.mod.MANAGED_END}\ntail\n")

    def test_is_fixture_project_branches(self):
        fx = self.mod.is_fixture_project
        with mock.patch.dict(os.environ, {"HOME": "/home/jerry"}):
            for junk in (None, "", "/", "/home/jerry", "/home/u/proj/node_modules/x", "/home/u/.cache/x",
                         "/home/u/atlas-work", "/var/folders/ab/x", "/private/tmp/x", "/tmp/x",
                         "/home/u/demo", "/home/u/Library/outputs"):
                self.assertTrue(fx(junk, must_exist=False), junk)
            for real in ("/home/u/proj", "/home/u/Projects/demo", "/srv/app"):
                self.assertFalse(fx(real, must_exist=False), real)
            self.assertTrue(fx("/home/u/proj", must_exist=True))  # not a directory on this host
            self.assertTrue(fx("/home/u/worktrees/x", must_exist=False))
            self.assertTrue(fx("/home/u/p/.run", must_exist=False))

    def test_cli_main_dispatches_each_subcommand(self):
        import contextlib
        import io

        def run(argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = self.mod.main(argv)
            return rc, buf.getvalue()

        with mock.patch.object(self.mod, "behavior_state", lambda: {"w": "behavior"}), \
                mock.patch.object(self.mod, "ecosystem_inventory", lambda: {"w": "eco"}), \
                mock.patch.object(self.mod, "test_connector", lambda n: {"w": "conn", "n": n}):
            self.assertEqual(json.loads(run([])[1]), {"w": "behavior"})
            self.assertEqual(json.loads(run(["behavior"])[1]), {"w": "behavior"})
            rc, out = run(["ecosystem"])
            self.assertEqual((rc, json.loads(out)), (0, {"w": "eco"}))
            self.assertEqual(json.loads(run(["test", "cipp"])[1]), {"w": "conn", "n": "cipp"})
            self.assertEqual(run(["--help"])[0], 0)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(run(["test"])[0], 2)
            self.assertIn("usage: atlas_control.py", err.getvalue())


class TestEnvBlock(ControlTestCase):
    def test_parses_comments_quotes_and_export_prefixes(self):
        parsed = self.mod.parse_env_block(
            """
            # a comment
            export AUVIK_USERNAME="me@example.com"
            AUVIK_API_KEY = 'abc123'
            EMPTY=
            not an assignment
            """
        )
        self.assertEqual(
            parsed, {"AUVIK_USERNAME": "me@example.com", "AUVIK_API_KEY": "abc123"}
        )

    def test_export_round_trip_never_reimports_a_marker_as_a_secret(self):
        connectors = [
            {
                "name": "auvik",
                "fields": [
                    {"env_key": "AUVIK_API_KEY", "sensitive": True, "is_set": True},
                    {"env_key": "AUVIK_REGION", "sensitive": False, "value": "us6"},
                ],
            }
        ]
        text = self.mod.env_export(connectors)
        parsed = self.mod.parse_env_block(text)
        self.assertNotIn("AUVIK_API_KEY", parsed)
        self.assertEqual(parsed["AUVIK_REGION"], "us6")


class TestConnectorTest(ControlTestCase):
    def test_rejects_a_traversal_style_name(self):
        self.assertEqual(self.mod.test_connector("../../etc")["error"], "invalid_name")

    def test_reports_a_missing_bundle_instead_of_raising(self):
        res = self.mod.test_connector("nosuchconnector")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "bundle_missing")

    def _fake_plugin(self):
        """A plugin root whose 'fake' connector is a node stub honouring the real preloader."""
        import shutil

        root = Path(self.tmp.name) / "plugin"
        (root / "mcp" / "_env").mkdir(parents=True)
        (root / "mcp" / "fake").mkdir()
        shutil.copy(SCRIPTS.parent.parent / "armada" / "mcp" / "_env" / "load.mjs", root / "mcp" / "_env")
        (root / "mcp" / "fake" / "server.mjs").write_text(
            """
import readline from 'node:readline';
const rl = readline.createInterface({ input: process.stdin });
const send = (id, result) => console.log(JSON.stringify({ jsonrpc: '2.0', id, result }));
rl.on('line', (l) => {
  const m = JSON.parse(l);
  if (m.method === 'initialize') send(m.id, { serverInfo: { name: 'fake', version: '1' } });
  if (m.method === 'tools/list') send(m.id, { tools: [{ name: 'fake_status' }] });
  if (m.method === 'tools/call') {
    const ok = Boolean(process.env.FAKE_KEY);
    const text = (ok ? 'Credentials: set' : 'Credentials: NOT CONFIGURED - set FAKE_KEY') + ' transport=' + process.env.MCP_TRANSPORT;
    setTimeout(() => send(m.id, { content: [{ type: 'text', text }] }), 150);
  }
});
""",
            encoding="utf-8",
        )
        (root / ".mcp.json").write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "fake": {
                            "command": "node",
                            "args": [
                                "--import",
                                "${CLAUDE_PLUGIN_ROOT}/mcp/_env/load.mjs",
                                "${CLAUDE_PLUGIN_ROOT}/mcp/fake/server.mjs",
                            ],
                            "env": {
                                "MCP_TRANSPORT": "stdio",
                                "CFG_FAKE_KEY": "${user_config.fake_key}",
                            },
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        return root

    def test_unconfigured_and_configured_connectors_are_told_apart(self):
        root = self._fake_plugin()
        with mock.patch.object(self.mod, "_connector_root", return_value=root):
            home = Path(self.tmp.name) / "home"
            home.mkdir()
            env = {"HOME": str(home), "ATLAS_ENV_FILE": str(root / "none.env")}
            bare = self.mod.test_connector("fake", env=env)
            self.assertFalse(bare["ok"])
            self.assertFalse(bare["configured"])
            self.assertEqual(bare["error"], "not_configured")
            self.assertIn("FAKE_KEY", bare["status"])
            self.assertIn(
                "transport=stdio", bare["status"]
            )  # started as .mcp.json does
            saved = self.mod.test_connector("fake", env={**env, "CFG_FAKE_KEY": "k"})
            self.assertTrue(saved["ok"], saved)
            self.assertTrue(saved["configured"])  # CFG_* promoted by the preloader
            self.assertEqual(saved["tool_count"], 1)

    def test_status_tool_that_never_answers_is_not_reported_configured(self):
        root = self._fake_plugin()
        (root / "mcp" / "fake" / "server.mjs").write_text(
            "import readline from 'node:readline';"
            "readline.createInterface({input:process.stdin}).on('line',(l)=>{const m=JSON.parse(l);"
            "if(m.method==='initialize')console.log(JSON.stringify({jsonrpc:'2.0',id:m.id,result:{serverInfo:{name:'f'}}}));"
            "if(m.method==='tools/list')console.log(JSON.stringify({jsonrpc:'2.0',id:m.id,result:{tools:[]}}));});",
            encoding="utf-8",
        )
        with mock.patch.object(self.mod, "_connector_root", return_value=root):
            res = self.mod.test_connector("fake", timeout=3)
        self.assertIsNone(res["configured"])
        self.assertEqual(res["tool_count"], 0)


class TestWritePrivate(ControlTestCase):
    def test_new_and_existing_files_end_up_0600_and_no_temp_left(self):
        import os
        import stat

        target = Path(self.tmp.name) / "sub" / "settings.json"
        old = os.umask(0o022)
        try:
            self.mod.write_private(target, "a")
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            target.chmod(0o644)
            self.mod.write_private(target, "b")
        finally:
            os.umask(old)
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(target.read_text(), "b")
        self.assertEqual([p.name for p in target.parent.iterdir()], ["settings.json"])

    def test_failed_write_keeps_the_old_file(self):
        target = Path(self.tmp.name) / "s.json"
        target.write_text("old")
        with mock.patch.object(self.mod.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                self.mod.write_private(target, "new")
        self.assertEqual(target.read_text(), "old")
        self.assertEqual([p.name for p in target.parent.glob("*atlas-tmp")], [])


class TestMutateSettingsRefusesCorrupt(ControlTestCase):
    def test_corrupt_settings_raise_and_file_bytes_unchanged(self):
        raw = b'{"env": {"A": "1"}, "permissions": '  # truncated JSON
        self.settings.write_bytes(raw)
        with self.assertRaises(ValueError) as ctx:
            self.mod.mutate_settings(lambda d: d.setdefault("env", {}))
        self.assertIn(str(self.settings), str(ctx.exception))
        self.assertEqual(self.settings.read_bytes(), raw)

    def test_non_object_settings_raise_and_file_unchanged(self):
        self.settings.write_text("[1, 2]")
        with self.assertRaises(ValueError):
            self.mod.mutate_settings(lambda d: None)
        self.assertEqual(self.settings.read_text(), "[1, 2]")

    def test_missing_settings_file_is_created(self):
        self.settings.unlink(missing_ok=True)
        self.mod.mutate_settings(lambda d: d.update(x=1))
        self.assertEqual(json.loads(self.settings.read_text()), {"x": 1})


class TestSettingsSurviveDaemonRestart(unittest.TestCase):
    """A knob set through a (test) daemon is still there after that daemon restarts."""

    PORT = 17431  # never the user's 7421

    def _serve(self, env):
        proc = subprocess.Popen(
            [
                sys.executable,
                str(SCRIPTS / "atlas_dashboard.py"),
                "serve",
                "--foreground",
                "--port",
                str(self.PORT),
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        base = f"http://127.0.0.1:{self.PORT}"
        # Since X2 an anonymous GET / is 401 and never carries the token: the owner reads the
        # 0600 token file the daemon writes, and readiness is "that token opens the index".
        token_file = Path(env["ATLAS_HOME"]) / f"dashboard-{self.PORT}.token"
        for _ in range(100):
            try:
                tok = token_file.read_text().strip()
                html = (
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "/", headers={"X-Atlas-Token": tok}
                        ),
                        timeout=1,
                    )
                    .read()
                    .decode()
                )
                match = re.search(r'atlas-token" content="([^"]+)"', html)
                if match is None:
                    raise RuntimeError("atlas-token meta tag missing")
                return (proc, base, match.group(1))
            except Exception:
                time.sleep(0.1)
        proc.kill()
        self.fail("test daemon did not come up")

    def _call(self, base, token, method, path, body=None):
        req = urllib.request.Request(
            base + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"X-Atlas-Token": token, "Content-Type": "application/json"},
        )
        return json.load(urllib.request.urlopen(req, timeout=10))

    def test_knob_persists_across_restart(self):
        home = tempfile.mkdtemp(prefix="atlas-settings-restart-")
        self.addCleanup(shutil.rmtree, home, True)
        env = {
            **os.environ,
            "HOME": home,
            "ATLAS_HOME": home + "/.atlas",
            "ATLAS_DB": home + "/.atlas/atlas.db",
            "ATLAS_DASHBOARD_DB": home + "/.atlas/atlas.db",
            "ATLAS_DASHBOARD": "off",
            "ATLAS_COLONY": "off",
            "ATLAS_DASHBOARD_PORT": str(self.PORT),
            "ATLAS_CLAUDE_SETTINGS": home + "/claude-settings.json",
        }
        env.pop("ATLAS_TRIPWIRE_THRESHOLD", None)
        proc, base, tok = self._serve(env)
        res = self._call(
            base,
            tok,
            "POST",
            "/api/behavior",
            {"updates": {"ATLAS_TRIPWIRE_THRESHOLD": "11"}},
        )
        self.assertTrue(res["ok"], res)
        proc.kill()
        proc.wait()
        proc, base, tok = self._serve(env)
        state = self._call(base, tok, "GET", "/api/behavior")
        knob = next(
            k
            for g in state["groups"]
            for k in g["knobs"]
            if k["key"] == "ATLAS_TRIPWIRE_THRESHOLD"
        )
        self.assertEqual((knob["value"], knob["source"]), ("11", "store"))
        self.assertEqual(state["store_path"], home + "/.atlas/settings.json")
        self.assertTrue(Path(home, ".atlas", "settings.json").is_file())
        proc.kill()


class TestSettingsRegistry(ControlTestCase):
    """U3: knob metadata, ranges, layers, verified writes."""

    def knobs(self):
        st = self.mod.behavior_state()
        out = {k["key"]: k for g in st["groups"] for k in g["knobs"]}
        return out

    def test_every_knob_carries_kind_effect_applies_scope_and_five_layers(self):
        kinds = {"toggle", "select", "number", "text", "model", "url", "command"}
        for key, k in self.knobs().items():
            self.assertIn(k["kind"], kinds, key)
            self.assertTrue(k["effect"], key)
            self.assertEqual(k["applies"], "now", key)
            self.assertEqual(k["scope"], "hooks", key)
            self.assertEqual(
                set(k["layers"]),
                {"live_env", "store", "claude_settings", "omp_config", "shell_rc"},
                key,
            )
            for layer in k["layers"].values():
                self.assertEqual(set(layer), {"supported", "value"})

    def test_finite_sets_have_options_with_value_label_hint(self):
        k = self.knobs()
        for key in ("ATLAS_OPTIMIZE", "ATLAS_OPTIMIZE_TRIGGER"):
            self.assertEqual(k[key]["kind"], "select", key)
            for o in k[key]["options"]:
                self.assertEqual(set(o), {"value", "label", "hint"})
        self.assertEqual(
            [o["value"] for o in k["ATLAS_OPTIMIZE"]["options"]], ["off", "trigger", "always"]
        )
        self.assertEqual(k["ATLAS_OPTIMIZER_MODEL"]["kind"], "model")
        self.assertEqual(k["ATLAS_DECISION_MODEL"]["kind"], "model")
        self.assertEqual(k["ATLAS_OLLAMA_URL"]["kind"], "url")
        self.assertEqual(k["ATLAS_OPTIMIZE_CMD"]["kind"], "command")

    def test_kinds_for_formerly_advanced_keys(self):
        k = self.knobs()
        self.assertEqual(k["ATLAS_TODO"]["kind"], "toggle")
        self.assertEqual(k["ATLAS_DOCS_REPAIR"]["kind"], "toggle")
        self.assertEqual(k["ATLAS_COLONY_TRANSPORT"]["kind"], "select")
        self.assertEqual(
            [o["value"] for o in k["ATLAS_COLONY_TRANSPORT"]["options"]], ["tmux", "claude-bg"]
        )
        self.assertEqual(k["ATLAS_COLONY_LIVE_WINDOW"]["kind"], "number")
        self.assertEqual(k["ATLAS_TRIPWIRE_THRESHOLD"]["range"], {"min": 1, "max": 50, "step": 1})
        self.assertEqual((k["ATLAS_DECISION_URL"]["kind"], k["ATLAS_DECISION_MODEL"]["kind"]), ("url", "model"))
        for bad in ("0", "70000"):
            res = self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": bad})
            self.assertEqual(res.get("error"), "out_of_range", bad)
        self.assertEqual(
            self.mod.write_behavior_updates({"ATLAS_COLONY_TRANSPORT": "zellij"}).get("error"), "bad_option"
        )

    def test_every_number_knob_has_a_range(self):
        for key, k in self.knobs().items():
            if k["kind"] == "number":
                self.assertEqual(set(k["range"]), {"min", "max", "step"}, key)

    def test_range_is_enforced_on_write(self):
        for bad in ("0", "51", "abc"):
            res = self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": bad})
            self.assertEqual((res["ok"], res["error"]), (False, "out_of_range"), bad)
            self.assertEqual(res["status"], 400)
        self.assertEqual(self.read_settings(), {})
        self.assertTrue(self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": "50"})["ok"])

    def test_select_value_must_be_an_option(self):
        res = self.mod.write_behavior_updates({"ATLAS_OPTIMIZE": "sometimes"})
        self.assertEqual(res["error"], "bad_option")
        self.assertEqual(res["options"], ["off", "trigger", "always"])

    def test_verified_write_shape_for_a_hooks_knob(self):
        res = self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": "9"})
        self.assertTrue(res["ok"], res)
        self.assertEqual((res["key"], res["wanted"], res["applies"]), ("ATLAS_TRIPWIRE_THRESHOLD", "9", "now"))
        self.assertEqual(
            sorted((x["layer"], x["wrote"], x["got"], x["ok"]) for x in res["layers"]),
            [("claude_settings", "9", "9", True), ("store", "9", "9", True)],
        )

    def test_forced_mismatch_reports_not_ok_with_the_layer_and_value_it_has(self):
        with mock.patch.object(self.mod, "mutate_settings", lambda fn: None):
            res = self.mod.write_behavior_updates({"ATLAS_TRIPWIRE_THRESHOLD": "9"})
        self.assertFalse(res["ok"])
        bad = [x for x in res["layers"] if not x["ok"]]
        self.assertEqual([(x["layer"], x["got"]) for x in bad], [("claude_settings", "")])

    def test_shell_knob_writes_claude_omp_and_env_sh(self):
        res = self.mod.write_behavior_updates({"ATLAS_WORKER_MAX_TOKENS": "5000"})
        self.assertTrue(res["ok"], res)
        self.assertEqual(
            sorted(x["layer"] for x in res["layers"]), ["claude_settings", "omp_config", "shell_rc", "store"]
        )
        self.assertEqual(self.read_settings()["env"]["ATLAS_WORKER_MAX_TOKENS"], "5000")
        self.assertIn('ATLAS_WORKER_MAX_TOKENS: "5000"', self.mod.omp_config_path().read_text())
        self.assertIn("export ATLAS_WORKER_MAX_TOKENS=5000", self.mod.env_sh_path().read_text())
        layers = self.knobs()["ATLAS_WORKER_MAX_TOKENS"]["layers"]
        self.assertEqual(
            [layers[n]["value"] for n in ("claude_settings", "omp_config", "shell_rc")],
            ["5000"] * 3,
        )
        self.assertEqual(layers["store"]["value"], "5000")

    def test_env_sh_block_and_zshenv_guard_are_idempotent(self):
        zsh = self.mod.zshenv_path()
        zsh.parent.mkdir(parents=True, exist_ok=True)
        zsh.write_text("export KEEP=1\n", encoding="utf-8")
        env_sh = self.mod.env_sh_path()
        env_sh.parent.mkdir(parents=True, exist_ok=True)
        env_sh.write_text("# mine\nexport X=1\n", encoding="utf-8")
        for _ in range(2):
            self.mod.write_behavior_updates({"ATLAS_WORKER_MAX_TOKENS": "5000"})
        text = env_sh.read_text()
        self.assertEqual(text.count(self.mod.MANAGED_BEGIN), 1)
        self.assertTrue(text.startswith("# mine\nexport X=1\n"))
        zsh_text = zsh.read_text()
        self.assertEqual(zsh_text.count(self.mod.ZSHENV_LINE), 1)
        self.assertEqual(zsh_text.count(self.mod.MANAGED_BEGIN), 1)
        self.assertTrue(zsh_text.startswith("export KEEP=1\n"))
        self.mod.write_behavior_updates({"ATLAS_WORKER_MAX_TOKENS": ""})
        self.assertNotIn("ATLAS_WORKER_MAX_TOKENS", env_sh.read_text())
        self.assertTrue(env_sh.read_text().startswith("# mine"))

    def test_omp_config_edit_keeps_everything_else_and_creates_the_map(self):
        cfg = self.mod.omp_config_path()
        cfg.parent.mkdir(parents=True, exist_ok=True)
        original = "theme: dark  # keep\nmodelRoles:\n  default: x\n"
        cfg.write_text(original, encoding="utf-8")
        self.mod.write_behavior_updates({"ATLAS_WORKER_MAX_TOKENS": "5000"})
        self.assertEqual(cfg.read_text(), original + 'env:\n  ATLAS_WORKER_MAX_TOKENS: "5000"\n')
        cfg.write_text(
            "env:\n  # note\n  OTHER: \"1\"\n  ATLAS_WORKER_MAX_TOKENS: \"1\"\nafter: 1\n",
            encoding="utf-8",
        )
        self.mod.write_behavior_updates({"ATLAS_WORKER_MAX_TOKENS": "7000", "ATLAS_ADVISOR_GATE": "off"})
        self.assertEqual(
            cfg.read_text(),
            'env:\n  # note\n  OTHER: "1"\n  ATLAS_WORKER_MAX_TOKENS: "7000"\n  ATLAS_ADVISOR_GATE: "off"\nafter: 1\n',
        )
        self.assertEqual(self.mod.read_omp_env()["OTHER"], "1")

    def test_optimize_cmd_needs_confirm(self):
        res = self.mod.write_behavior_updates({"ATLAS_OPTIMIZE_CMD": "my-opt {prompt}"})
        self.assertEqual((res["ok"], res["error"], res["status"]), (False, "needs_confirm", 409))
        self.assertEqual(res["command"], "my-opt {prompt}")
        self.assertEqual(self.read_settings(), {})
        done = self.mod.write_behavior_updates({"ATLAS_OPTIMIZE_CMD": "my-opt {prompt}"}, confirm=True)
        self.assertTrue(done["ok"], done)
        # clearing never needs confirmation
        self.assertTrue(self.mod.write_behavior_updates({"ATLAS_OPTIMIZE_CMD": ""})["ok"])

    def test_model_knob_is_validated_against_the_local_ollama_list(self):
        import atlas_ollama

        listing = "NAME  ID  SIZE  MODIFIED\nnimble:latest  9b953de7a533  9.5 GB  2 weeks ago\n"
        with mock.patch.object(atlas_ollama, "run", lambda argv, **kw: (0, listing, "")):
            bad = self.mod.write_behavior_updates({"ATLAS_DECISION_MODEL": "nimbel:latest"})
            self.assertEqual((bad["error"], bad["status"]), ("unknown_model", 400))
            self.assertEqual(bad["matches"], ["nimble:latest"])
            ok = self.mod.write_behavior_updates({"ATLAS_DECISION_MODEL": "nimble:latest"})
        self.assertTrue(ok["ok"], ok)
        self.assertEqual(self.read_settings()["env"]["ATLAS_DECISION_MODEL"], "nimble:latest")


if __name__ == "__main__":
    unittest.main()
