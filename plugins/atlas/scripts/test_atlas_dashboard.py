#!/usr/bin/env python3
from __future__ import annotations
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import http.server, importlib.util, json, os, tempfile, threading, unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent


def _load():
    path = SCRIPTS / "atlas_dashboard.py"
    spec = importlib.util.spec_from_file_location("atlas_dashboard", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestAtlasDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def test_server_header_uses_manifest_version(self):
        ver = self.mod._plugin_manifest()["version"]
        self.assertEqual(self.mod.Handler.server_version, f"AtlasDashboard/{ver}")

    def test_version_survives_manifest_removal(self):
        ver = self.mod._plugin_manifest()["version"]
        manifest = self.mod.PLUGIN_ROOT / ".claude-plugin" / "plugin.json"
        with mock.patch.object(
            self.mod, "PLUGIN_ROOT", Path(tempfile.mkdtemp())
        ):  # manifest now missing
            self.assertFalse(
                (self.mod.PLUGIN_ROOT / ".claude-plugin" / "plugin.json").exists()
            )
            self.assertEqual(self.mod._plugin_manifest()["version"], ver)
        self.assertTrue(manifest.exists())

    def test_static_assets_never_cached(self):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.mod.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        for path in ("/", "/ui/js/app.js", "/ui/js/pages/terminal.js"):
            req = urllib.request.Request(
                base + path, headers={"X-Atlas-Token": self.mod.DASH_TOKEN}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                self.assertEqual(resp.headers["Cache-Control"], "no-store", path)

    def test_editable_projects_not_hidden_by_recency(self):
        import time
        from unittest import mock

        row = {
            "id": 1,
            "root_path": "/x/stale-proj",
            "name": "stale-proj",
            "last_seen": time.time() - 90 * 86400,
            "run_count": 1,
            "last_run_at": time.time() - 90 * 86400,
        }
        with (
            mock.patch.object(self.mod, "_q", return_value=[dict(row)]),
            mock.patch.object(self.mod, "_is_junk_project", return_value=False),
            mock.patch.object(self.mod, "_junk_project_row", return_value=False),
        ):
            self.assertEqual(self.mod._projects(None), [])
            got = self.mod._projects(None, editable_only=True)
        self.assertEqual([r["root_path"] for r in got], ["/x/stale-proj"])

    def test_snapshot_canonical_and_filtered(self):
        snap = self.mod.snapshot()
        self.assertTrue(snap["ok"])
        self.assertTrue(str(snap["db_path"]).endswith("atlas.db"))
        self.assertEqual(snap["db_path"], os.environ["ATLAS_DASHBOARD_DB"])
        self.assertLessEqual(len(snap.get("projects") or []), self.mod.MAX_PROJECTS)
        self.assertLessEqual(len(snap.get("sessions") or []), self.mod.MAX_SESSIONS)
        for s in snap.get("sessions") or []:
            if s.get("is_live"):
                # live requires recent tools/events fields present
                self.assertTrue(
                    (s.get("recent_tool_calls") or 0) + (s.get("recent_events") or 0)
                    > 0
                )
        self.assertFalse(hasattr(self.mod, "UI_HTML"))
        self.assertFalse(hasattr(self.mod, "_maybe_refresh_open_sessions"))

    def test_legacy_api_surface_still_routed(self):
        """The pages the old embedded UI drove are still served by the same paths."""
        src = (SCRIPTS / "atlas_dashboard.py").read_text(encoding="utf-8")
        for marker in (
            "/api/behavior",
            "/api/ecosystem",
            "/api/mcp/toggle",
            "/api/plugins/toggle",
            "/api/connectors/test",
            "/api/connectors/import",
            "/api/connectors/export",
            "/api/todo",
            "/api/agents",
            "/api/memory",
            "/api/status",
            "/api/runs",
            "/api/findings",
            "/api/sessions",
            "/api/projects",
        ):
            self.assertIn(marker, src, marker)

    def test_v2_modules_mounted(self):
        self.assertTrue(self.mod.V2_ROUTES)
        routes = [(m, rx) for m, rx, _f in self.mod.V2_ROUTES]
        for path in (
            "/api/v2/irc",
            "/api/v2/todos",
            "/api/v2/colony",
        ):
            self.assertTrue(
                any(m == "GET" and rx.fullmatch(path) for m, rx in routes), path
            )
        # the old nameless send route stays gone; send is /colony/<name>/send
        self.assertFalse(any(rx.fullmatch("/api/v2/colony/send") for _m, rx in routes))
        for name in ("atlas_dash_work", "atlas_dash_irc", "atlas_dash_colony"):
            self.assertNotIn(name, self.mod.V2_MOUNT_ERRORS)

    def test_api_routes_answer(self):
        """Boot the real handler and exercise every read endpoint."""
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer

        httpd = ThreadingHTTPServer((self.mod.LOOPBACK, 0), self.mod.Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        base = f"http://{self.mod.LOOPBACK}:{httpd.server_address[1]}"
        try:
            for path, key in (
                ("/api/behavior", "groups"),
                ("/api/ecosystem", "plugins"),
                ("/api/connectors", "connectors"),
                ("/api/connectors/export", "text"),
            ):
                req = urllib.request.Request(
                    base + path, headers={"X-Atlas-Token": self.mod.DASH_TOKEN}
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    self.assertEqual(resp.status, 200, path)
                    payload = json.loads(resp.read().decode())
                self.assertTrue(payload["ok"], path)
                self.assertIn(key, payload)
        finally:
            httpd.server_close()

    def test_connector_env_resolves_user_config_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / ".mcp.json").write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "auvik": {
                                "env": {
                                    "CFG_AUVIK_REGION": "${user_config.auvik_region}"
                                }
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            with (
                mock.patch.object(self.mod, "_armada_root", return_value=troot),
                mock.patch.object(
                    self.mod,
                    "_plugin_config_options",
                    return_value={"auvik_region": "eu1"},
                ),
                mock.patch.object(self.mod, "_env_file_values", return_value={}),
            ):
                self.assertEqual(
                    self.mod._connector_env("auvik"), {"CFG_AUVIK_REGION": "eu1"}
                )

    def test_secret_values_never_leave_the_server(self):
        for connector in self.mod._connector_status():
            for field in connector["fields"]:
                if field["sensitive"]:
                    self.assertEqual(field.get("value"), "", field["env_key"])

    def test_settings_write_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / ".env.example").write_text("AUVIK_API_KEY=\n", encoding="utf-8")
            (troot / ".claude-plugin").mkdir()
            (troot / ".claude-plugin" / "plugin.json").write_text(
                json.dumps(
                    {
                        "name": "armada",
                        "userConfig": {
                            "auvik_api_key": {"title": "Auvik key", "sensitive": True}
                        },
                    }
                ),
                encoding="utf-8",
            )
            (troot / ".mcp.json").write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "auvik": {
                                "env": {
                                    "CFG_AUVIK_API_KEY": "${user_config.auvik_api_key}"
                                }
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            settings = troot / "settings.json"
            settings.write_text("{}", encoding="utf-8")
            with (
                mock.patch.object(self.mod, "_armada_root", return_value=troot),
                mock.patch.object(self.mod, "_settings_path", return_value=settings),
            ):
                res = self.mod.write_settings_updates({"auvik_api_key": "secret-value"})
                self.assertTrue(res["ok"], res)
                # sensitive fields are read from Claude secure storage: say so
                self.assertEqual(res["sensitive_needs_configure"], ["auvik_api_key"])
                self.assertIn("configure prompt", res["note"])
                data = json.loads(settings.read_text())
                self.assertEqual(
                    data["pluginConfigs"]["armada@tech-tools"]["options"][
                        "auvik_api_key"
                    ],
                    "secret-value",
                )
                st = self.mod._connector_status()
                blob = json.dumps(st)
                self.assertNotIn("secret-value", blob)

    def test_label_prefers_folder(self):
        lab = self.mod._label_for(
            {
                "project_name": "gwh-firstrespondersapp",
                "session_id": "abcdef12-xxxx",
                "cwd": "/x/gwh-firstrespondersapp",
                "is_live": True,
                "last_activity_at": None,
            }
        )
        self.assertIn("gwh-firstrespondersapp", lab)
        self.assertIn("LIVE", lab)

    def _plugin_version(self) -> str:
        manifest = SCRIPTS.parent / ".claude-plugin" / "plugin.json"
        return json.loads(manifest.read_text(encoding="utf-8"))["version"]

    def _run_ensure(self, health: dict):
        """Run ensure_daemon against a fake daemon; return (result, stop, popen).

        The fake daemon answers until stop_daemon runs; nothing touches the real
        ~/.atlas pidfile or log and no process is spawned.
        """
        state = {"stopped": False}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        def fake_stop(port=None):
            state["stopped"] = True
            return {"ok": True}

        with (
            mock.patch.object(
                self.mod, "_port_open", lambda *a, **k: not state["stopped"]
            ),
            mock.patch.object(self.mod, "_daemon_db_ok", return_value=True),
            mock.patch.object(self.mod, "_health_payload", return_value=health),
            mock.patch.object(self.mod, "stop_daemon", side_effect=fake_stop) as stop,
            mock.patch.object(self.mod.subprocess, "Popen") as popen,
            mock.patch.object(self.mod.time, "sleep"),
            mock.patch.object(self.mod, "_write_pidfile"),
            mock.patch.object(self.mod, "STATE_DIR", Path(tmp.name)),
            mock.patch.object(self.mod, "LOG_PATH", Path(tmp.name) / "dashboard.log"),
        ):
            popen.return_value.pid = 4242
            res = self.mod.ensure_daemon(17499)
        return res, stop, popen

    def test_ensure_idempotent_when_ok(self):
        res, stop, popen = self._run_ensure(
            {"pid": 1, "version": self._plugin_version()}
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["already_running"])
        stop.assert_not_called()
        popen.assert_not_called()

    def test_ensure_replaces_daemon_from_older_plugin_version(self):
        """A daemon with no or an older version is restarted, not reused.

        The script path is deliberately ignored: harnesses install the plugin at
        different paths, so comparing it would make each one kill the other's
        healthy daemon.
        """
        for health in (
            {"pid": 1},
            {"pid": 1, "version": None},
            {"pid": 1, "version": ""},
            {"pid": 1, "version": "not-a-version"},
            {"pid": 1, "version": "0.0.1"},
            {"pid": 1, "version": "9.7.0"},
            {"pid": 1, "version": "9.7.0", "script": str(Path(__file__).resolve())},
        ):
            with self.subTest(health=health):
                res, stop, popen = self._run_ensure(health)
                stop.assert_called_once()
                popen.assert_called_once()
                self.assertFalse(res.get("already_running"))

    def test_ensure_keeps_daemon_at_same_or_newer_version(self):
        """Equal or newer versions are reused whatever script path they report."""
        current = self._plugin_version()
        major, *rest = current.split(".")
        for version in (current, f"{int(major) + 1}.0.0", f"{current}.1"):
            with self.subTest(version=version):
                res, stop, popen = self._run_ensure(
                    {
                        "pid": 1,
                        "version": version,
                        "script": "/elsewhere/atlas_dashboard.py",
                    }
                )
                self.assertTrue(res["already_running"])
                stop.assert_not_called()
                popen.assert_not_called()

    def test_version_tuple_parsing(self):
        vt = self.mod._version_tuple
        self.assertEqual(vt("10.1.2"), (10, 1, 2))
        self.assertEqual(vt("10.1.x"), (10, 1, 0))
        self.assertEqual(vt("10.1.2-rc1"), (10, 1, 2))
        self.assertGreater(vt("10.10.0"), vt("10.9.9"))
        for bad in (None, "", "  ", "abc", "0.0.0", 10, ["10"]):
            self.assertIsNone(vt(bad), bad)

    def test_health_reports_plugin_version(self):
        """The real handler's /api/health carries the plugin.json version."""
        import threading
        from http.server import ThreadingHTTPServer

        httpd = ThreadingHTTPServer((self.mod.LOOPBACK, 0), self.mod.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = f"http://{self.mod.LOOPBACK}:{httpd.server_address[1]}/api/health"
        with urllib.request.urlopen(url, timeout=10) as resp:
            payload = json.loads(resp.read().decode())
        self.assertEqual(payload["version"], self._plugin_version())


class StopDaemonTest(unittest.TestCase):
    """stop_daemon signals the old daemon and the LISTEN socket owner, nobody else.

    Every process and clock primitive is mocked, so no signal is ever sent and
    the real ~/.atlas/dashboard.pid is never read, cleared or written.
    """

    PORT = 17498
    DAEMON = 777001

    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def _stop(
        self,
        alive,
        lsof_out="",
        port_open=True,
        lsof_exc=None,
        pidfile_pid=None,
        db_ok=True,
        port_calls=None,
        expect_clear=True,
    ):
        """Run stop_daemon with a fake pidfile; return (result, kill, lsof, sleep).

        The port closes as soon as a lsof-found listener is signaled, unless ``port_calls``
        scripts _port_open's answers (the last one repeats).
        """
        alive_calls = iter(alive)
        state = {"closed": False}
        script = list(port_calls) if port_calls is not None else None

        def fake_port(*a, **k):
            if script is not None:
                return script.pop(0) if len(script) > 1 else script[0]
            return port_open and not state["closed"]

        def fake_kill(pid, sig):
            if pid != self.DAEMON:
                state["closed"] = True

        with (
            mock.patch.object(
                self.mod,
                "_read_pidfile",
                return_value={"pid": pidfile_pid or self.DAEMON, "port": self.PORT},
            ),
            mock.patch.object(self.mod, "_clear_pidfile") as clear,
            mock.patch.object(
                self.mod, "_pid_alive", side_effect=lambda pid: next(alive_calls)
            ),
            mock.patch.object(self.mod, "_port_open", side_effect=fake_port),
            mock.patch.object(self.mod, "_daemon_db_ok", return_value=db_ok),
            mock.patch.object(self.mod.os, "kill", side_effect=fake_kill) as kill,
            mock.patch.object(
                self.mod.subprocess,
                "check_output",
                return_value=lsof_out,
                side_effect=lsof_exc,
            ) as lsof,
            mock.patch.object(self.mod.time, "sleep") as sleep,
        ):
            res = self.mod.stop_daemon(self.PORT)
        if expect_clear:
            clear.assert_called_once_with(port=self.PORT)
        else:
            clear.assert_not_called()
        return res, kill, lsof, sleep

    def test_fallback_lists_listeners_only(self):
        """The fallback asks lsof for LISTEN sockets, never plain tcp:<port>."""
        _, _, lsof, _ = self._stop(alive=[True] * 40, lsof_out="")
        lsof.assert_called_once()
        self.assertEqual(
            lsof.call_args.args[0],
            ["lsof", "-ti", f"tcp:{self.PORT}", "-sTCP:LISTEN"],
        )

    def test_fallback_skipped_when_old_daemon_exits_in_window(self):
        """The upgrade case: the pidfile daemon exits, so lsof is never run."""
        res, kill, lsof, sleep = self._stop(
            alive=[True, True, True, False], port_open=False
        )
        lsof.assert_not_called()
        kill.assert_called_once_with(self.DAEMON, self.mod.signal.SIGTERM)
        polls = [c.args[0] for c in sleep.call_args_list if c.args[0] != 0.15]
        self.assertEqual(polls, [0.1, 0.1])
        self.assertEqual(
            res,
            {"ok": True, "stopped": True, "pid": self.DAEMON, "port": self.PORT},
        )

    def test_wait_is_bounded_when_daemon_ignores_sigterm(self):
        """A daemon that never exits is waited for ~2 s, then the fallback runs."""
        _, _, lsof, sleep = self._stop(alive=[True] * 40, lsof_out="")
        polls = [c.args[0] for c in sleep.call_args_list if c.args[0] != 0.15]
        self.assertEqual(len(polls), 20)
        self.assertAlmostEqual(sum(polls), 2.0)
        lsof.assert_called_once()

    def test_fallback_kills_only_listener_pids_never_self(self):
        """Only the pids lsof returned are signaled, and never this process."""
        me = os.getpid()
        res, kill, _, _ = self._stop(
            alive=[True] * 40, lsof_out=f"4101\n{me}\nnot-a-pid\n4102\n"
        )
        signaled = [c.args for c in kill.call_args_list]
        sigterm = self.mod.signal.SIGTERM
        self.assertEqual(
            signaled,
            [(self.DAEMON, sigterm), (4101, sigterm), (4102, sigterm)],
        )
        self.assertTrue(res["ok"] and res["stopped"])

    def test_never_signals_real_pid(self):
        """Even a pidfile or lsof entry naming this process is never signaled."""
        me = os.getpid()
        res, kill, lsof, _ = self._stop(
            alive=[True] * 40, lsof_out=f"{me}\n", pidfile_pid=me
        )
        kill.assert_not_called()
        lsof.assert_called_once()
        self.assertEqual(res["stopped"], False)
        self.assertTrue(res["ok"])

    def test_waits_for_lsof_killed_listener_to_release_the_port(self):
        """stop returns only once the SIGTERMed listener is gone: `stop` then `ensure`
        must not see the dying daemon and report already_running."""
        res, kill, _, sleep = self._stop(
            alive=[False],
            lsof_out="4101\n",
            port_calls=[True, True, True, False],
        )
        kill.assert_called_once_with(4101, self.mod.signal.SIGTERM)
        polls = [c.args[0] for c in sleep.call_args_list if c.args[0] != 0.15]
        self.assertEqual(polls, [0.1, 0.1])
        self.assertTrue(res["ok"] and res["stopped"])

    def test_listener_that_never_exits_reports_port_still_held(self):
        res, _, _, sleep = self._stop(
            alive=[False],
            lsof_out="4101\n",
            port_calls=[True],
            expect_clear=False,
        )
        polls = [c.args[0] for c in sleep.call_args_list if c.args[0] != 0.15]
        self.assertEqual(len(polls), 20)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "port_still_held")

    def test_exiting_daemon_keeps_a_newer_daemons_pidfile(self):
        """Old daemon's exit handler must not delete the pidfile a replacement wrote."""
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(self.mod, "STATE_DIR", Path(tmp)):
                self.mod._write_pidfile(222, 17401, "/db")
                path = self.mod._pidfile_path(17401)
                self.mod._clear_pidfile(111, 17401)
                self.assertTrue(path.exists())
                self.mod._clear_pidfile(222, 17401)
                self.assertFalse(path.exists())

    def test_pidfiles_are_per_port_and_isolated(self):
        """A scratch daemon on another port never overwrites, is read by, or clears the
        default port's record; stop on the default port leaves the other port alone."""
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(self.mod, "STATE_DIR", Path(tmp)),
                mock.patch.object(self.mod, "PID_PATH", Path(tmp) / "dashboard.pid"),
            ):
                self.mod._write_pidfile(111, 17401, "/db")
                self.mod._write_pidfile(222, 17402, "/db")
                self.assertEqual(self.mod._read_pidfile(17401)["pid"], 111)
                self.assertEqual(self.mod._read_pidfile(17402)["pid"], 222)
                self.mod._clear_pidfile(port=17401)
                self.assertIsNone(self.mod._read_pidfile(17401))
                self.assertEqual(self.mod._read_pidfile(17402)["pid"], 222)
                # stop on a port with no record signals nothing, reads no other record
                with (
                    mock.patch.object(self.mod.os, "kill") as kill,
                    mock.patch.object(self.mod, "_port_open", return_value=False),
                    mock.patch.object(self.mod.time, "sleep"),
                ):
                    res = self.mod.stop_daemon(17401)
                kill.assert_not_called()
                self.assertIsNone(res["pid"])
                self.assertEqual(res["port"], 17401)
                self.assertEqual(self.mod._read_pidfile(17402)["pid"], 222)

    def test_legacy_pidfile_only_honoured_for_its_own_port(self):
        with tempfile.TemporaryDirectory() as tmp:
            legacy = Path(tmp) / "dashboard.pid"
            legacy.write_text(json.dumps({"pid": 5, "port": 17401}))
            with (
                mock.patch.object(self.mod, "STATE_DIR", Path(tmp)),
                mock.patch.object(self.mod, "PID_PATH", legacy),
            ):
                self.assertEqual(self.mod._read_pidfile(17401)["pid"], 5)
                self.assertIsNone(self.mod._read_pidfile(17402))
                self.mod._clear_pidfile(port=17402)
                self.assertTrue(legacy.exists())
                self.mod._clear_pidfile(port=17401)
                self.assertFalse(legacy.exists())

    def test_foreign_db_listener_is_left_alone(self):
        """Dead pidfile pid and a listener serving another DB: lsof never runs, nothing is killed."""
        res, kill, lsof, _ = self._stop(
            alive=[False], lsof_out="4101\n", pidfile_pid=self.DAEMON, db_ok=False
        )
        lsof.assert_not_called()
        kill.assert_not_called()
        self.assertTrue(res["ok"])
        self.assertFalse(res["stopped"])


class SharedPortGuardTest(unittest.TestCase):
    """A temp-dir caller must never bind, stop or replace the shared :7421 daemon."""

    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def test_ensure_from_temp_env_on_shared_port_does_nothing(self):
        listener = {"pid": 8415, "db_path": "/Users/jerry/.atlas/atlas.db"}
        with (
            mock.patch.object(self.mod, "_port_open", return_value=True),
            mock.patch.object(self.mod, "_health_payload", return_value=listener),
            mock.patch.object(self.mod, "stop_daemon") as stop,
            mock.patch.object(self.mod.subprocess, "Popen") as popen,
            mock.patch.object(self.mod.os, "kill") as kill,
        ):
            res = self.mod.ensure_daemon(7421)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "temp_env_on_shared_port")
        self.assertIn("temp dir", res["reason"])
        stop.assert_not_called()
        popen.assert_not_called()
        kill.assert_not_called()

    def test_ensure_never_replaces_healthy_daemon_on_other_db(self):
        """Non-default port: a healthy daemon serving another DB is not touched."""
        with (
            mock.patch.object(self.mod, "_port_open", return_value=True),
            mock.patch.object(
                self.mod,
                "_health_payload",
                return_value={"pid": 9, "db_path": "/elsewhere/atlas.db"},
            ),
            mock.patch.object(self.mod, "_daemon_db_ok", return_value=False),
            mock.patch.object(self.mod, "stop_daemon") as stop,
            mock.patch.object(self.mod.subprocess, "Popen") as popen,
        ):
            res = self.mod.ensure_daemon(17499)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "port_held_by_other_db")
        self.assertEqual(res["served_db"], "/elsewhere/atlas.db")
        stop.assert_not_called()
        popen.assert_not_called()

    def _ensure_against_listener(self, served_db, want_db, lsof_out="4242\n"):
        state = {"killed": False, "spawned": False}

        def port_open(_h, _p):
            return state["spawned"] or not state["killed"]

        def kill(pid, sig):
            state["killed"] = True

        def popen(*a, **k):
            state["spawned"] = True
            return mock.Mock(pid=5151)

        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        tmp = Path(td.name)
        with (
            mock.patch.object(self.mod, "_guard_shared_port", return_value=None),
            mock.patch.object(self.mod, "dashboard_db_path", return_value=want_db),
            mock.patch.object(self.mod, "STATE_DIR", tmp),
            mock.patch.object(self.mod, "LOG_PATH", tmp / "d.log"),
            mock.patch.object(self.mod, "_write_pidfile"),
            mock.patch.object(self.mod, "_port_open", side_effect=port_open),
            mock.patch.object(
                self.mod,
                "_health_payload",
                return_value={"pid": 4242, "db_path": served_db},
            ),
            mock.patch.object(
                self.mod, "_daemon_db_ok", side_effect=lambda p: state["spawned"]
            ),
            mock.patch.object(self.mod, "stop_daemon") as stop,
            mock.patch.object(
                self.mod.subprocess, "check_output", return_value=lsof_out
            ),
            mock.patch.object(self.mod.os, "kill", side_effect=kill) as osk,
            mock.patch.object(self.mod.subprocess, "Popen", side_effect=popen) as pop,
            mock.patch.object(self.mod.time, "sleep"),
        ):
            res = self.mod.ensure_daemon(7421)
        return res, osk, pop, stop

    def test_real_caller_reclaims_port_from_temp_db_listener(self):
        res, osk, pop, stop = self._ensure_against_listener(
            "/var/folders/ab/cd/T/atlas-x/atlas.db", "/Users/x/.atlas/atlas.db"
        )
        self.assertTrue(res["ok"], res)
        osk.assert_called_once_with(4242, self.mod.signal.SIGTERM)
        pop.assert_called_once()
        stop.assert_not_called()

    def test_reclaim_requires_health_pid_to_be_the_lsof_listener(self):
        res, osk, pop, _ = self._ensure_against_listener(
            "/var/folders/ab/cd/T/atlas-x/atlas.db",
            "/Users/x/.atlas/atlas.db",
            lsof_out="999\n",
        )
        self.assertEqual(res["error"], "port_held_by_other_db")
        osk.assert_not_called()
        pop.assert_not_called()

    def test_temp_caller_never_reclaims(self):
        res, osk, pop, _ = self._ensure_against_listener(
            "/var/folders/ab/cd/T/other/atlas.db", "/var/folders/ab/cd/T/mine/atlas.db"
        )
        self.assertEqual(res["error"], "port_held_by_other_db")
        osk.assert_not_called()
        pop.assert_not_called()

    def test_real_caller_never_reclaims_real_other_db(self):
        res, osk, pop, _ = self._ensure_against_listener(
            "/Users/other/.atlas/atlas.db", "/Users/x/.atlas/atlas.db"
        )
        self.assertEqual(res["error"], "port_held_by_other_db")
        osk.assert_not_called()
        pop.assert_not_called()

    def test_serve_refuses_temp_db_on_shared_port(self):
        with (
            mock.patch.object(self.mod, "_Server") as server,
            self.assertRaises(SystemExit) as cm,
        ):
            self.mod.serve(self.mod.LOOPBACK, 7421)
        self.assertEqual(cm.exception.code, 1)
        server.assert_not_called()

    def test_temp_roots_are_detected(self):
        for p in (
            tempfile.gettempdir(),
            "/tmp/x/atlas.db",
            "/var/folders/ab/cd/T/x",
            "/private/var/folders/ab/cd/T/x",
        ):
            self.assertTrue(self.mod.under_temp_dir(p), p)
        self.assertFalse(self.mod.under_temp_dir("/Users/jerry/.atlas/atlas.db"))

    def test_real_state_is_not_blocked(self):
        with (
            mock.patch.object(
                self.mod, "dashboard_db_path", return_value="/Users/x/.atlas/atlas.db"
            ),
            mock.patch.object(self.mod.Path, "home", return_value=Path("/Users/x")),
            mock.patch.object(self.mod, "STATE_DIR", Path("/Users/x/.atlas")),
        ):
            self.assertIsNone(self.mod.temp_env_reason())
            self.assertIsNone(self.mod._guard_shared_port(7421))


class WorkBoardApiTest(unittest.TestCase):
    """The Work tab and Agents tab run on the durable board and agent overrides."""

    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.db = os.path.join(self.tmp.name, "atlas.db")
        self._prev_db_env = os.environ.get("ATLAS_DASHBOARD_DB")
        os.environ["ATLAS_DASHBOARD_DB"] = self.db
        self.addCleanup(self._restore_db_env)
        import atlas_db

        conn = atlas_db.connect(self.db)
        atlas_db.init(conn)
        self.pid = atlas_db.register_project(conn, self.root)
        conn.commit()
        conn.close()

    def _restore_db_env(self):
        if self._prev_db_env is None:
            os.environ.pop("ATLAS_DASHBOARD_DB", None)
        else:
            os.environ["ATLAS_DASHBOARD_DB"] = self._prev_db_env

    def _server(self):
        import threading
        from http.server import ThreadingHTTPServer

        httpd = ThreadingHTTPServer((self.mod.LOOPBACK, 0), self.mod.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        return "http://%s:%d" % (self.mod.LOOPBACK, httpd.server_address[1])

    def _get(self, base, path):
        import urllib.request

        with urllib.request.urlopen(base + path, timeout=10) as resp:
            return json.loads(resp.read().decode())

    def _post(self, base, path, body):
        import urllib.request

        req = urllib.request.Request(
            base + path,
            data=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                "X-Atlas-Token": self.mod.DASH_TOKEN,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())

    def test_work_board_routes_present(self):
        src = (SCRIPTS / "atlas_dashboard.py").read_text(encoding="utf-8")
        for marker in ("/api/todo", "/api/agents", "/api/memory"):
            self.assertIn(marker, src, marker)

    def test_health_url_reports_the_bound_port(self):
        """/api/health must name the port actually served, not DEFAULT_PORT."""
        base = self._server()
        port = int(base.rsplit(":", 1)[1])
        self.assertNotEqual(port, self.mod.DEFAULT_PORT)
        for path in ("/api/health", "/health"):
            d = self._get(base, path)
            self.assertTrue(d["ok"], path)
            self.assertEqual(
                d["url"], "http://%s:%d/" % (self.mod.LOOPBACK, port), path
            )

    def test_todo_roundtrip(self):
        import atlas_todo

        base = self._server()
        atlas_todo.mirror(
            self.root,
            [
                {"content": "ship it", "status": "in_progress"},
                {"content": "docs", "status": "completed"},
            ],
            "sess-x",
        )
        d = self._get(base, "/api/todo?project_id=%d" % self.pid)
        self.assertTrue(d["ok"])
        self.assertEqual(d["counts"]["needed"], 2)
        self.assertEqual(d["counts"]["remaining"], 1)
        self.assertEqual(d["counts"]["complete"], 1)
        item = next(i for i in d["items"] if i["content"] == "ship it")
        r = self._post(
            base,
            "/api/todo",
            {
                "project_id": self.pid,
                "action": "complete",
                "id": item["id"],
                "owner": "dashboard",
            },
        )
        self.assertTrue(r["ok"], r)
        board = atlas_todo.load(self.root)
        got = next(i for i in board["items"] if i["content"] == "ship it")
        self.assertEqual(got["status"], "completed")

        r2 = self._post(
            base,
            "/api/todo",
            {"project_id": self.pid, "action": "reopen", "id": item["id"]},
        )
        self.assertTrue(r2["ok"], r2)
        board = atlas_todo.load(self.root)
        got = next(i for i in board["items"] if i["content"] == "ship it")
        self.assertEqual(got["status"], "pending")

    def test_todo_add_is_manual_origin(self):
        import atlas_todo

        base = self._server()
        r = self._post(
            base,
            "/api/todo",
            {"project_id": self.pid, "action": "add", "content": "human note"},
        )
        self.assertTrue(r["ok"], r)
        board = atlas_todo.load(self.root)
        note = next(i for i in board["items"] if i["content"] == "human note")
        self.assertEqual(note["origin"], "manual")

    def test_todo_unknown_project_is_400(self):
        base = self._server()
        with self.assertRaises(urllib.error.HTTPError):
            self._get(base, "/api/todo?project_id=999999")

    def test_agents_list_and_content(self):
        base = self._server()
        d = self._get(base, "/api/agents?project_id=%d" % self.pid)
        self.assertTrue(d["ok"])
        names = [a["name"] for a in d["agents"]]
        self.assertIn("verifier", names)
        c = self._get(base, "/api/agents/verifier?project_id=%d" % self.pid)
        self.assertTrue(c["ok"])
        self.assertEqual(c["source"], "plugin")
        self.assertTrue(c["content"].lstrip().startswith("---"))

    def test_agent_save_writes_override_and_reset_removes_it(self):

        base = self._server()
        body = "---\nname: verifier\ndescription: test override\n---\n\nBody.\n"
        r = self._post(
            base,
            "/api/agents",
            {
                "project_id": self.pid,
                "action": "save",
                "name": "verifier",
                "content": body,
            },
        )
        self.assertTrue(r["ok"], r)
        over = os.path.join(self.root, ".claude", "agents", "verifier.md")
        self.assertTrue(os.path.isfile(over))
        c = self._get(base, "/api/agents/verifier?project_id=%d" % self.pid)
        self.assertEqual(c["source"], "override")
        self.assertEqual(c["content"], body)
        d = self._get(base, "/api/agents?project_id=%d" % self.pid)
        row = next(a for a in d["agents"] if a["name"] == "verifier")
        self.assertTrue(row["overridden"])
        r2 = self._post(
            base,
            "/api/agents",
            {"project_id": self.pid, "action": "reset", "name": "verifier"},
        )
        self.assertTrue(r2["ok"], r2)
        self.assertFalse(os.path.isfile(over))

    def test_agent_save_requires_frontmatter(self):
        base = self._server()
        r = self._post(
            base,
            "/api/agents",
            {
                "project-level": None,
                "project_id": self.pid,
                "action": "save",
                "name": "verifier",
                "content": "no frontmatter",
            },
        )
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "frontmatter_required")

    def test_agent_save_rejects_pathy_names(self):
        base = self._server()
        for bad in ("../evil", "a/b", ".hidden"):
            r = self._post(
                base,
                "/api/agents",
                {
                    "project_id": self.pid,
                    "action": "save",
                    "name": bad,
                    "content": "---\nx: y\n---\n",
                },
            )
            self.assertFalse(r["ok"], bad)
            self.assertEqual(r["error"], "invalid_name", bad)


class SecurityGuardTest(unittest.TestCase):
    """Central guard: Host 403, non-JSON 415, Origin 403, token 401, traversal 404."""

    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def setUp(self):
        import threading
        from http.server import ThreadingHTTPServer

        self.static = tempfile.TemporaryDirectory()
        self.addCleanup(self.static.cleanup)
        root = Path(self.static.name)
        (root / "css").mkdir()
        (root / "index.html").write_text(
            '<html><head><meta name="atlas-token" content="__ATLAS_TOKEN__"></head></html>'
        )
        (root / "css" / "a.css").write_text("body{}")
        (root / ".secret").write_text("nope")
        outside = root.parent / "outside.txt"
        outside.write_text("outside")
        self.addCleanup(lambda: outside.unlink(missing_ok=True))
        patcher = mock.patch.object(self.mod, "STATIC_DIR", root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.httpd = ThreadingHTTPServer((self.mod.LOOPBACK, 0), self.mod.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.port = self.httpd.server_address[1]
        self.settings = Path(self.static.name) / "claude-settings.json"
        envp = mock.patch.dict(
            os.environ, {"ATLAS_CLAUDE_SETTINGS": str(self.settings)}
        )
        envp.start()
        self.addCleanup(envp.stop)
        ctl = self.mod.atlas_control
        self.addCleanup(setattr, ctl, "SETTINGS_PATH", ctl.SETTINGS_PATH)
        ctl.SETTINGS_PATH = self.settings

    def _req(self, method, path, body=None, headers=None, host=None):
        import http.client

        conn = http.client.HTTPConnection(self.mod.LOOPBACK, self.port, timeout=10)
        hdrs = {"Host": host or "%s:%d" % (self.mod.LOOPBACK, self.port)}
        hdrs.update(headers or {})
        conn.putrequest(method, path, skip_host=True)
        for k, v in hdrs.items():
            conn.putheader(k, v)
        data = json.dumps(body).encode() if body is not None else None
        if data is not None:
            conn.putheader("Content-Length", str(len(data)))
        conn.endheaders(data)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        return resp.status, raw

    def _tok(self, **extra):
        return {
            "Content-Type": "application/json",
            "X-Atlas-Token": self.mod.DASH_TOKEN,
            **extra,
        }

    def _cookie(self):
        return {"Cookie": f"atlas_dash={self.mod.DASH_TOKEN}"}

    def _req_full(self, method, path, headers=None):
        import http.client

        conn = http.client.HTTPConnection(self.mod.LOOPBACK, self.port, timeout=10)
        hdrs = {"Host": "%s:%d" % (self.mod.LOOPBACK, self.port)}
        hdrs.update(headers or {})
        conn.request(method, path, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        out = (resp.status, resp.getheaders(), raw)
        conn.close()
        return out

    def test_index_injects_token(self):
        status, raw = self._req("GET", "/", headers=self._cookie())
        self.assertEqual(status, 200)
        self.assertIn(self.mod.DASH_TOKEN.encode(), raw)
        self.assertNotIn(b"__ATLAS_TOKEN__", raw)

    def test_index_without_placeholder_still_gets_token(self):
        (Path(self.static.name) / "index.html").write_text("<html><head></head></html>")
        status, raw = self._req("GET", "/", headers=self._cookie())
        self.assertEqual(status, 200)
        self.assertIn(self.mod.DASH_TOKEN.encode(), raw)

    def test_anonymous_loopback_get_gets_no_token_and_cannot_open_pty(self):
        # X2: another local user can reach 127.0.0.1 with a valid Host; the index used to hand
        # them the token, and the token mints a pty shell ticket.
        status, raw = self._req("GET", "/")
        self.assertEqual(status, 401)
        self.assertNotIn(self.mod.DASH_TOKEN.encode(), raw)
        self.assertNotIn(b"atlas-token", raw)
        body = {"kind": "shell", "cwd": "/"}
        self.assertEqual(
            self._req("POST", "/api/v2/term/ticket", body, {"Content-Type": "application/json"})[0],
            401,
        )
        # a wrong cookie or a wrong launch secret is no better than none
        self.assertEqual(self._req("GET", "/", headers={"Cookie": "atlas_dash=nope"})[0], 401)
        self.assertEqual(self._req("GET", "/?launch=nope")[0], 401)
        _, _, head_body = self._req_full("HEAD", "/")
        self.assertEqual(head_body, b"")

    def test_launch_url_is_exchanged_for_httponly_strict_cookie(self):
        status, headers, _ = self._req_full("GET", "/?launch=" + self.mod.DASH_TOKEN)
        self.assertEqual(status, 302)
        h = {k.lower(): v for k, v in headers}
        self.assertEqual(h["location"], "/")  # the secret does not stay in the address bar
        cookie = h["set-cookie"]
        self.assertIn("atlas_dash=" + self.mod.DASH_TOKEN, cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        status, _, raw = self._req_full("GET", "/", {"Cookie": cookie.split(";")[0]})
        self.assertEqual(status, 200)
        self.assertIn(self.mod.DASH_TOKEN.encode(), raw)

    def test_index_accepts_header_token_for_programmatic_clients(self):
        status, raw = self._req("GET", "/", headers={"X-Atlas-Token": self.mod.DASH_TOKEN})
        self.assertEqual(status, 200)
        self.assertIn(self.mod.DASH_TOKEN.encode(), raw)

    def test_token_file_is_owner_only_and_removed_with_the_pidfile(self):
        home = Path(self.static.name) / "home"
        with mock.patch.object(self.mod, "STATE_DIR", home):
            path = self.mod._write_token_file(7999)
            self.assertEqual(path.read_text(), self.mod.DASH_TOKEN)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.mod._read_token_file(7999), self.mod.DASH_TOKEN)
            self.mod._clear_pidfile(port=7999)
            self.assertFalse(path.exists())

    def test_static_asset_and_traversal(self):
        self.assertEqual(self._req("GET", "/ui/css/a.css"), (200, b"body{}"))
        for bad in (
            "/ui/../outside.txt",
            "/ui/%2e%2e/outside.txt",
            "/ui/css/../../outside.txt",
            "/ui/.secret",
            "/ui/missing.js",
            "/ui/..%5coutside.txt",
        ):
            self.assertEqual(self._req("GET", bad)[0], 404, bad)

    def test_bad_host_is_403_on_every_route(self):
        for path in ("/", "/api/health", "/api/behavior", "/api/v2/todos"):
            self.assertEqual(self._req("GET", path, host="evil.example")[0], 403, path)
        self.assertEqual(self._req("GET", "/api/health", host="127.0.0.1:1")[0], 403)

    def test_localhost_host_is_accepted(self):
        status, _ = self._req("GET", "/api/health", host="localhost:%d" % self.port)
        self.assertEqual(status, 200)

    def test_non_json_post_is_415(self):
        for ctype in ("text/plain", "application/x-www-form-urlencoded", ""):
            hdrs = {"X-Atlas-Token": self.mod.DASH_TOKEN}
            if ctype:
                hdrs["Content-Type"] = ctype
            status, _ = self._req("POST", "/api/v2/todos", {}, hdrs)
            self.assertEqual(status, 415, ctype)

    def test_foreign_origin_is_403(self):
        for origin in ("http://evil.example", "http://127.0.0.1:1", "null"):
            status, _ = self._req("POST", "/api/v2/todos", {}, self._tok(Origin=origin))
            self.assertEqual(status, 403, origin)

    def test_same_origin_passes_the_guard(self):
        origin = "http://%s:%d" % (self.mod.LOOPBACK, self.port)
        status, _ = self._req("POST", "/api/v2/todos", {}, self._tok(Origin=origin))
        self.assertNotIn(status, (401, 403, 415))

    def test_missing_or_wrong_token_is_401_on_all_mutations(self):
        json_only = {"Content-Type": "application/json"}
        wrong = {**json_only, "X-Atlas-Token": "wrong"}
        for path in (
            "/api/v2/todos",
            "/api/todo",
            "/api/behavior",
            "/api/connectors/env",
        ):
            self.assertEqual(self._req("POST", path, {}, json_only)[0], 401, path)
            self.assertEqual(self._req("POST", path, {}, wrong)[0], 401, path)

    def test_sensitive_gets_need_token_and_health_does_not(self):
        for path in (
            "/api/v2/irc",
            "/api/v2/stream",
            "/api/v2/colony",
        ):
            self.assertEqual(self._req("GET", path)[0], 401, path)
        # with the token the route is mounted (served through atlas_dash_colony), not a 404
        tok = {"X-Atlas-Token": self.mod.DASH_TOKEN}
        self.assertNotIn(self._req("GET", "/api/v2/colony", None, tok)[0], (401, 404))
        self.assertEqual(self._req("GET", "/api/health")[0], 200)

    def test_session_connector_export_and_memory_gets_need_token(self):
        tok = {"X-Atlas-Token": self.mod.DASH_TOKEN}
        for path in (
            "/api/sessions",
            "/api/sessions/abc123",
            "/api/connectors/export",
            "/api/memory",
        ):
            self.assertEqual(self._req("GET", path)[0], 401, path)
            self.assertEqual(
                self._req("GET", path, None, {"X-Atlas-Token": "wrong"})[0], 401, path
            )
            # past the guard the route answers (404 is fine for an unknown session id)
            self.assertIn(self._req("GET", path, None, tok)[0], (200, 404), path)
        self.assertEqual(self._req("GET", "/api/connectors/export", None, tok)[0], 200)

    def test_query_token_is_never_honoured(self):
        tok = self.mod.DASH_TOKEN
        self.assertEqual(self._req("GET", "/api/v2/irc?token=" + tok)[0], 401)
        self.assertEqual(self._stream_status("/api/v2/stream?token=" + tok), 401)

    def _stream_status(self, path, headers=None):
        import http.client

        conn = http.client.HTTPConnection(self.mod.LOOPBACK, self.port, timeout=10)
        hdrs = {"Host": "%s:%d" % (self.mod.LOOPBACK, self.port)}
        hdrs.update(headers or {})
        conn.request("GET", path, headers=hdrs)
        status = conn.getresponse().status
        conn.close()
        return status

    def _mint_stream_ticket(self):
        status, raw = self._req("POST", "/api/v2/stream/ticket", {}, self._tok())
        self.assertEqual(status, 200, raw)
        return json.loads(raw)["ticket"]

    def test_stream_header_token_works(self):
        self.assertEqual(
            self._stream_status(
                "/api/v2/stream", {"X-Atlas-Token": self.mod.DASH_TOKEN}
            ),
            200,
        )

    def test_stream_ticket_mint_needs_token(self):
        status, _ = self._req(
            "POST", "/api/v2/stream/ticket", {}, {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 401)

    def test_stream_ticket_is_single_use(self):
        t = self._mint_stream_ticket()
        self.assertEqual(self._stream_status("/api/v2/stream?ticket=" + t), 200)
        self.assertIn(self._stream_status("/api/v2/stream?ticket=" + t), (401, 403))

    def test_stream_ticket_expires(self):
        with mock.patch.object(self.mod, "STREAM_TICKET_TTL_S", 0):
            t = self._mint_stream_ticket()
        self.assertIn(self._stream_status("/api/v2/stream?ticket=" + t), (401, 403))

    def test_unknown_stream_ticket_is_refused(self):
        self.assertIn(self._stream_status("/api/v2/stream?ticket=nope"), (401, 403))

    def test_ticket_does_not_authorise_other_routes(self):
        t = self._mint_stream_ticket()
        self.assertEqual(self._req("GET", "/api/v2/irc?ticket=" + t)[0], 401)

    def test_access_log_redacts_token_and_ticket(self):
        import io

        buf = io.StringIO()
        with mock.patch.object(self.mod.sys, "stderr", buf):
            for q in (
                "token=abc123secret&project=all",
                "project=all&ticket=tkt456secret",
            ):
                self.mod.Handler.log_message(
                    None, '"%s" %s %s', f"GET /api/v2/stream?{q} HTTP/1.1", "401", "-"
                )
        out = buf.getvalue()
        self.assertIn("/api/v2/stream", out)
        self.assertIn("project=all", out)
        self.assertNotIn("abc123secret", out)
        self.assertNotIn("tkt456secret", out)

    def test_non_sensitive_gets_need_no_token(self):
        self.assertEqual(self._req("GET", "/api/behavior")[0], 200)
        self.assertEqual(self._req("GET", "/api/v2/todos")[0], 200)

    def test_options_grants_no_cors(self):
        import http.client

        conn = http.client.HTTPConnection(self.mod.LOOPBACK, self.port, timeout=10)
        conn.request("OPTIONS", "/api/v2/todos")
        resp = conn.getresponse()
        resp.read()
        conn.close()
        self.assertIsNone(resp.getheader("Access-Control-Allow-Origin"))

    def test_invalid_json_and_non_object_bodies_are_400(self):
        import http.client

        for payload in (b"{not json", b"[1,2]"):
            conn = http.client.HTTPConnection(self.mod.LOOPBACK, self.port, timeout=10)
            conn.request("POST", "/api/v2/todos", payload, self._tok())
            resp = conn.getresponse()
            resp.read()
            conn.close()
            self.assertEqual(resp.status, 400, payload)

    def test_behavior_post_returns_the_verified_write_shape(self):
        status, body = self._req(
            "POST",
            "/api/behavior",
            {"updates": {"ATLAS_TRIPWIRE_THRESHOLD": "8"}},
            self._tok(),
        )
        self.assertEqual(status, 200)
        body = json.loads(body)
        self.assertTrue(body["ok"], body)
        self.assertEqual(
            (body["key"], body["wanted"]), ("ATLAS_TRIPWIRE_THRESHOLD", "8")
        )
        self.assertTrue(all(x["ok"] for x in body["layers"]))

    def test_behavior_post_status_codes_for_confirm_and_range(self):
        cmd = {"updates": {"ATLAS_OPTIMIZE_CMD": "my-opt {prompt}"}}
        status, body = self._req("POST", "/api/behavior", cmd, self._tok())
        self.assertEqual((status, json.loads(body)["error"]), (409, "needs_confirm"))
        status, body = self._req(
            "POST",
            "/api/behavior",
            {"updates": {"ATLAS_TRIPWIRE_THRESHOLD": "999"}},
            self._tok(),
        )
        self.assertEqual((status, json.loads(body)["error"]), (400, "out_of_range"))

    def test_ollama_routes_are_mounted_and_delete_needs_the_token(self):
        self.assertEqual(self._req("GET", "/api/v2/ollama/status")[0], 200)
        json_only = {"Content-Type": "application/json"}
        self.assertEqual(
            self._req(
                "DELETE",
                "/api/v2/ollama/models/ghost%3A1b",
                {"confirm": True},
                json_only,
            )[0],
            401,
        )
        status, body = self._req(
            "DELETE", "/api/v2/ollama/models/ghost%3A1b", {}, self._tok()
        )
        self.assertEqual((status, json.loads(body)["error"]), (409, "needs_confirm"))

    def test_behavior_post_writes_only_the_override_file(self):
        real = Path.home() / ".claude" / "settings.json"
        before = real.stat().st_mtime_ns if real.exists() else None
        status, _ = self._req(
            "POST",
            "/api/behavior",
            {"updates": {"ATLAS_TRIPWIRE_THRESHOLD": "12"}},
            self._tok(),
        )
        self.assertEqual(status, 200)
        data = json.loads(self.settings.read_text())
        self.assertEqual(data["env"]["ATLAS_TRIPWIRE_THRESHOLD"], "12")
        self.assertEqual(real.stat().st_mtime_ns if real.exists() else None, before)


class SettingsDataTest(unittest.TestCase):
    """Connector usage/health, agent roster, fixture projects and omp roles."""

    @classmethod
    def setUpClass(cls):
        cls.mod = _load()
        cls.ctl = cls.mod.atlas_control

    def _conn(self, with_denied=True):
        import sqlite3

        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE tool_calls (id INTEGER PRIMARY KEY, ts REAL, kind TEXT, server TEXT,"
            " is_error INTEGER"
            + (", denied INTEGER DEFAULT 0" if with_denied else "")
            + ")"
        )
        return conn

    def test_connector_usage_counts_errors_and_excludes_denied(self):
        conn = self._conn()
        now = 2_000_000.0
        rows = [(now - 10, "mcp", "ninjaone", 0, 0)] * 8 + [
            (now - 10, "mcp", "ninjaone", 1, 0),
            (now - 10, "mcp", "ninjaone", 1, 0),
            (now - 10, "mcp", "ninjaone", 1, 1),  # denied: policy, not a failure
            (now - 40 * 86400, "mcp", "ninjaone", 1, 0),  # outside the window
            (now - 5, "mcp", "falcon-mcp", 0, 0),  # legacy server name
            (now - 5, "builtin", "ninjaone", 1, 0),  # not an MCP call
        ]
        conn.executemany(
            "INSERT INTO tool_calls(ts,kind,server,is_error,denied) VALUES(?,?,?,?,?)",
            rows,
        )
        usage = self.ctl.connector_usage(conn, now=now)
        n = usage["ninjaone"]
        self.assertEqual((n["calls"], n["errors"], n["calls_total"]), (10, 2, 11))
        self.assertEqual(n["error_rate"], 0.2)
        self.assertEqual(n["last_used"], now - 10)
        self.assertIn("falcon", usage)  # alias merged
        self.assertNotIn("falcon-mcp", usage)

    def test_connector_usage_without_denied_column_or_table(self):
        conn = self._conn(with_denied=False)
        conn.execute(
            "INSERT INTO tool_calls(ts,kind,server,is_error) VALUES(1,'mcp','x',1)"
        )
        self.assertEqual(self.ctl.connector_usage(conn, now=10.0)["x"]["errors"], 1)
        import sqlite3

        self.assertEqual(self.ctl.connector_usage(sqlite3.connect(":memory:")), {})
        self.assertEqual(self.ctl.connector_usage(None), {})

    def test_connector_health_definition(self):
        h = self.ctl.connector_health
        self.assertEqual(h(True, False, {}), "disabled")
        self.assertEqual(
            h(False, True, {"calls": 99, "error_rate": 1.0}), "unconfigured"
        )
        self.assertEqual(h(True, True, {"calls": 10, "error_rate": 0.25}), "degraded")
        self.assertEqual(h(True, True, {"calls": 9, "error_rate": 1.0}), "ok")
        self.assertEqual(h(True, True, {"calls": 12, "error_rate": 0.1}), "ok")
        self.assertEqual(h(True, True, {}), "idle")

    def test_connector_status_carries_usage_and_health(self):
        for c in self.mod._connector_status():
            self.assertIn(
                c["health"], {"ok", "idle", "degraded", "unconfigured", "disabled"}
            )
            for k in (
                "calls",
                "calls_total",
                "errors",
                "error_rate",
                "last_used",
                "window_days",
            ):
                self.assertIn(k, c["usage"])

    def test_health_connectors_uses_the_settings_definition(self):
        import atlas_dash_insights as ins

        rows = [
            {
                "name": "a",
                "health": "unconfigured",
                "usage": {"last_used": None, "errors": 0, "calls": 0},
            },
            {
                "name": "b",
                "health": "degraded",
                "usage": {"last_used": 5.0, "errors": 6, "calls": 10},
            },
            {
                "name": "c",
                "health": "ok",
                "usage": {"last_used": 9.0, "errors": 0, "calls": 3},
            },
        ]
        with mock.patch.object(ins, "CONNECTOR_STATUS_PROVIDER", lambda: rows):
            with (
                tempfile.TemporaryDirectory() as tmp,
                mock.patch.dict(os.environ, {"ATLAS_HOME": tmp}),
            ):
                ctx = type(
                    "C",
                    (),
                    {
                        "query": {},
                        "db": lambda s: None,
                        "project_root": lambda s, p: None,
                    },
                )()
                _, body = ins.route_health(ctx)
        sub = next(s for s in body["subsystems"] if s["id"] == "connectors")
        self.assertEqual(sub["status"], "warn")
        self.assertIn("2 of 3", sub["detail"])
        self.assertIn("b: degraded (6/10 calls failed)", sub["evidence"])

    def test_fixture_projects_are_filtered(self):
        f = self.ctl.is_fixture_project
        # /usr is a real, non-scratch directory on every host (the OS temp dir is scratch, and the checkout
        # itself may sit under a "worktrees" path, which is junk by design).
        real = Path("/usr")
        with tempfile.TemporaryDirectory() as tmp:
            wt = Path(tmp) / "proj" / ".claude" / "worktrees" / "x"
            wt.mkdir(parents=True)
            repo = Path(tmp) / "scratch" / "repo"
            repo.mkdir(parents=True)
            self.assertFalse(f(str(real)))
            self.assertTrue(f(str(wt)))
            self.assertTrue(f(str(repo)))
        self.assertTrue(f("/"))
        self.assertTrue(f("/tmp/atlas-demo/repo"))
        self.assertTrue(f("/definitely/not/here"))
        self.assertFalse(f("/definitely/not/here", must_exist=False))

    def test_agents_payload_has_models_omp_chain_and_dispatch_stats(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agents").mkdir()
            (root / "omp" / "agents").mkdir(parents=True)
            (root / "agents" / "implementer.md").write_text(
                "---\nname: implementer\nmodel: sonnet\neffort: low\n---\nbody\n"
            )
            (root / "omp" / "agents" / "implementer.md").write_text(
                '---\n# GENERATED\nname: "implementer"\nthinkingLevel: low\n'
                'model: ["@atlas-worker","@smol"]\n---\n'
            )
            now = 3_000_000.0
            conn = sqlite3.connect(":memory:")
            conn.execute(
                "CREATE TABLE dispatches (id INTEGER PRIMARY KEY, run_id INT, ts REAL, agent_type TEXT, model TEXT, wave_id INT)"
            )
            conn.executemany(
                "INSERT INTO dispatches(run_id,ts,agent_type) VALUES(1,?,?)",
                [
                    (now - 60, "atlas:implementer"),
                    (now - 60, "implementer"),
                    (now - 30 * 86400, "atlas:implementer"),
                ],
            )
            conn.row_factory = None
            with (
                mock.patch.object(self.mod, "PLUGIN_ROOT", root),
                mock.patch.object(self.mod, "_db", lambda: (conn, ":memory:")),
                mock.patch.object(self.mod.time, "time", lambda: now),
            ):
                payload = self.mod._agents_payload(None)
        (agent,) = payload["agents"]
        self.assertEqual((agent["model"], agent["effort"]), ("sonnet", "low"))
        self.assertEqual(agent["omp"]["model_chain"], ["@atlas-worker", "@smol"])
        self.assertEqual(agent["omp"]["tier"], "atlas-worker")
        self.assertEqual(agent["omp"]["effort"], "low")
        d = agent["dispatches"]
        self.assertEqual((d["total"], d["last7d"]), (3, 2))
        self.assertEqual(d["last_used"], now - 60)

    def test_omp_model_roles_reports_what_resolves(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.yml"
            cfg.write_text(
                "modelRoles:\n  smol: anthropic/sonnet:off\n  default: anthropic/opus:medium\n"
                "  atlas-worker: ollama/x:cloud:low\n  tiny: a/b\nother:\n  k: v\n"
            )
            res = self.ctl.omp_model_roles(cfg)
            by = {r["role"]: r for r in res["roles"]}
            self.assertTrue(by["atlas-worker"]["resolves"])
            self.assertEqual(by["atlas-worker"]["model"], "ollama/x:cloud:low")
            self.assertFalse(by["atlas-verifier"]["resolves"])
            self.assertEqual(by["atlas-verifier"]["falls_back_to"], "default")
            self.assertEqual(by["atlas-mechanic"]["falls_back_to"], "smol")
            self.assertEqual([o["role"] for o in res["other"]], ["tiny"])
            missing = self.ctl.omp_model_roles(Path(tmp) / "nope.yml")
            self.assertFalse(missing["exists"])

    def test_behavior_lists_the_omp_env_flags_and_roles(self):
        state = self.ctl.behavior_state()
        keys = {k["key"] for g in state["groups"] for k in g["knobs"]}
        for k in (
            "ATLAS_BRIDGE_HOOK_TIMEOUT_S",
            "ATLAS_WORKER_MAX_TOKENS",
            "ATLAS_HOOK_BRIDGE",
            "ATLAS_ADVISOR_GATE",
        ):
            self.assertIn(k, keys)
        self.assertNotIn(
            "ATLAS_WORKER_MAX_TOKENS_DEFAULT", keys
        )  # a TS constant, not env
        self.assertIn("roles", state["omp"])


class OwnerUrlAndTokenFileTest(unittest.TestCase):
    """X2 follow-ups: every command that hands out a URL hands one that opens; no unreadable token."""

    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        p = mock.patch.object(self.mod, "STATE_DIR", self.home)
        p.start()
        self.addCleanup(p.stop)

    def test_url_command_prints_the_launch_url_not_the_bare_one(self):
        import contextlib
        import io

        (self.home / f"dashboard-{self.mod.DEFAULT_PORT}.token").write_text("tok-abc")
        out = io.StringIO()
        with (
            mock.patch.object(self.mod, "_port_open", return_value=True),
            contextlib.redirect_stdout(out),
        ):
            rc = self.mod.main(["url"])
        self.assertEqual(rc, 0)
        self.assertEqual(
            out.getvalue().strip(), self.mod.dashboard_url() + "?launch=tok-abc"
        )

    def test_url_command_without_token_file_fails_instead_of_printing_a_dead_url(self):
        import contextlib
        import io

        out = io.StringIO()
        with (
            mock.patch.object(self.mod, "_port_open", return_value=True),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            rc = self.mod.main(["url"])
        self.assertEqual(rc, 1)
        self.assertEqual(out.getvalue(), "")

    def test_ensure_reports_the_launch_url(self):
        ver = json.loads(
            (SCRIPTS.parent / ".claude-plugin" / "plugin.json").read_text()
        )["version"]
        (self.home / "dashboard-17499.token").write_text("tok-xyz")
        with (
            mock.patch.object(self.mod, "_guard_shared_port", return_value=None),
            mock.patch.object(self.mod, "_port_open", return_value=True),
            mock.patch.object(self.mod, "_patient_health", return_value={"pid": 1, "version": ver}),
            mock.patch.object(self.mod, "_daemon_db_ok", return_value=True),
        ):
            res = self.mod.ensure_daemon(17499)
        self.assertTrue(res["ok"])
        self.assertEqual(res["url"], self.mod.dashboard_url(17499) + "?launch=tok-xyz")

    def test_serve_fails_closed_when_the_token_file_cannot_be_written(self):
        httpd = mock.MagicMock()
        with (
            mock.patch.dict(os.environ, {}),
            mock.patch.object(self.mod, "_guard_shared_port", return_value=None),
            mock.patch.object(self.mod, "dashboard_db_path", return_value=str(self.home / "a.db")),
            mock.patch.object(self.mod, "_Server", return_value=httpd),
            mock.patch.object(self.mod, "_write_pidfile") as pidfile,
            mock.patch.object(self.mod, "_write_token_file", side_effect=PermissionError("ro")),
            mock.patch.object(self.mod.sys, "stderr", new=__import__("io").StringIO()),
        ):
            with self.assertRaises(SystemExit) as cm:
                self.mod.serve(self.mod.LOOPBACK, 17498)
        self.assertEqual(cm.exception.code, 1)
        httpd.serve_forever.assert_not_called()
        httpd.server_close.assert_called_once()
        pidfile.assert_not_called()  # no record of a daemon nobody can open


if __name__ == "__main__":
    unittest.main()


class TestReapTick(unittest.TestCase):
    def test_rate_limited_and_fail_open(self):
        import atlas_dashboard as d

        calls = []
        d._REAP_LAST = 0.0
        orig = d.dashboard_db_path
        d.dashboard_db_path = lambda: "/nonexistent/x.db"
        try:
            self.assertEqual(
                d.reap_tick(now=1000.0, interval=300), {}
            )  # bad db: fail-open
            self.assertIsNone(d.reap_tick(now=1100.0, interval=300))  # inside interval
            self.assertEqual(d.reap_tick(now=1400.0, interval=300), {})
        finally:
            d.dashboard_db_path = orig
        self.assertEqual(calls, [])


class TestReapTickLogging(unittest.TestCase):
    def test_swallowed_errors_log_once_per_distinct_message(self):
        import atlas_dashboard as d

        orig = d.dashboard_db_path
        d.dashboard_db_path = lambda: "/nonexistent/x.db"
        d._REAP_WARNED.clear()
        try:
            with self.assertLogs(d.log, level="WARNING") as cm:
                d.reap_tick(now=1000.0, interval=0)
                d.reap_tick(
                    now=2000.0, interval=0
                )  # identical failure: no second record
        finally:
            d.dashboard_db_path = orig
        self.assertEqual(len(cm.records), 1)


class TestLogRotation(unittest.TestCase):
    def test_dashboard_log_rotates_past_the_size_cap(self):
        import atlas_dashboard as d

        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "dashboard.log"
            path.write_text("x" * 20, encoding="utf-8")
            with mock.patch.object(d, "LOG_PATH", path), mock.patch.object(d, "LOG_ROTATE_BYTES", 10):
                d._open_log().close()
            self.assertEqual(path.stat().st_size, 0)
            self.assertEqual((Path(t) / "dashboard.log.1").stat().st_size, 20)


class TestReapTickNonProject(unittest.TestCase):
    def test_skips_rows_without_atlas_run(self):
        import sqlite3
        import tempfile

        import atlas_dashboard as d

        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            plain = os.path.join(t, "Downloads", "plain")
            real = os.path.join(t, "real")
            os.makedirs(plain)
            os.makedirs(os.path.join(real, ".atlas", ".run"))
            db = os.path.join(t, "x.db")
            c = sqlite3.connect(db)
            c.execute("CREATE TABLE projects(root_path TEXT)")
            c.executemany("INSERT INTO projects VALUES(?)", [(plain,), (real,)])
            c.commit()
            c.close()
            orig, d._REAP_LAST = d.dashboard_db_path, 0.0
            d.dashboard_db_path = lambda: db
            try:
                with mock.patch(
                    "atlas_dash_work._junk_root", lambda _p: False
                ):  # tmp roots are junk
                    out = d.reap_tick(now=1000.0, interval=0)
            finally:
                d.dashboard_db_path = orig
            self.assertFalse(os.path.exists(os.path.join(plain, ".atlas")))
            out = out or {}
            self.assertNotIn(plain, out)
            self.assertIn(real, out)


class TestJunkProjectRow(unittest.TestCase):
    def test_home_subdirs_and_worktrees_are_junk(self):
        import atlas_dashboard as d

        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            repo = os.path.join(t, "repo")
            os.makedirs(os.path.join(repo, ".git"))
            os.makedirs(os.path.join(repo, "plugins", "atlas"))
            with (
                mock.patch(
                    "atlas_dash_work._junk_root", lambda _p: False
                ),  # tmp roots are junk
                mock.patch.dict(os.environ, {"HOME": t}),
            ):
                self.assertFalse(d._junk_project_row(repo))
                self.assertTrue(
                    d._junk_project_row(os.path.join(repo, "plugins", "atlas"))
                )
                self.assertTrue(d._junk_project_row(t))  # $HOME
                self.assertTrue(d._junk_project_row(""))
            home = os.path.expanduser("~")
            self.assertTrue(d._junk_project_row(os.path.join(home, ".omp", "wt", "x")))
            self.assertTrue(
                d._junk_project_row(os.path.join(home, ".omp", "plugins", "cache", "p"))
            )
            self.assertTrue(
                d._junk_project_row(os.path.join(home, ".atlas", "worktrees", "w"))
            )

    def test_markerless_dir_is_junk_marked_dir_is_not(self):
        import atlas_dashboard as d

        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            downloads = os.path.join(t, "Downloads")
            os.makedirs(downloads)
            docs_proj = os.path.join(t, "notes")
            os.makedirs(os.path.join(docs_proj, "docs"))
            with (
                mock.patch("atlas_dash_work._junk_root", lambda _p: False),
                mock.patch.dict(os.environ, {"HOME": t}),
            ):
                self.assertTrue(d._junk_project_row(downloads, require_marker=True))
                self.assertFalse(d._junk_project_row(docs_proj, require_marker=True))
                # reaper path (no flag) is unchanged: marker-less dirs are not junk here
                self.assertFalse(d._junk_project_row(downloads))


class TestSelfHeal(unittest.TestCase):
    """Watchdog: exec into the newest sibling install when the own dir vanishes."""

    @classmethod
    def setUpClass(cls):
        import atlas_dashboard as d

        cls.d = d

    @staticmethod
    def _install(
        root: Path,
        rel: str,
        with_ui: bool = True,
        manifest: bool = True,
        version: str | None = None,
    ) -> Path:
        scripts = root / rel / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        (scripts / "atlas_dashboard.py").write_text("# fake install\n")
        if manifest:
            (scripts.parent / ".claude-plugin").mkdir(exist_ok=True)
            (scripts.parent / ".claude-plugin" / "plugin.json").write_text(
                json.dumps(
                    {"name": "atlas", "version": version or rel.split("___")[-1]}
                )
            )
        if with_ui:
            ui = scripts / "dashboard_ui"
            ui.mkdir(exist_ok=True)
            (ui / "index.html").write_text("<html></html>\n")
        return scripts / "atlas_dashboard.py"

    def test_semver_ordering(self):
        d = self.d
        self.assertIsNone(d._version_tuple("not-a-version"))
        for a, b in (("1.10.0", "1.9"), ("1.10", "1.9")):
            new, old = d._version_tuple(a), d._version_tuple(b)
            assert new is not None and old is not None
            self.assertGreater(new, old)

    def test_omp_layout_picks_newest_semver(self):
        d = self.d
        with tempfile.TemporaryDirectory() as t:
            cache = Path(t) / "cache" / "plugins"
            s19 = self._install(cache, "tech-tools___atlas___1.9.0", with_ui=False)
            s110 = self._install(cache, "tech-tools___atlas___1.10.0", with_ui=False)
            self._install(
                cache, "tech-tools___other___9.9.9", with_ui=False
            )  # decoy family
            (cache / "tech-tools___atlas___broken").mkdir(parents=True, exist_ok=True)
            own_root = cache / "tech-tools___atlas___1.9.0"
            self.assertEqual(d._sibling_installs([own_root])[-1][1], s110)
            self.assertEqual(
                d._self_heal_target([own_root], {os.path.realpath(s19)}), s110
            )

    def test_claude_layout_picks_newest_semver(self):
        d = self.d
        with tempfile.TemporaryDirectory() as t:
            plugin = Path(t) / "cache" / "mkt" / "atlas"
            s19 = self._install(plugin, "1.9.0", with_ui=False)
            s110 = self._install(plugin, "1.10.0", with_ui=False)
            self._install(plugin, "not-a-version", with_ui=False)  # ignored
            own_root = plugin / "1.9.0"
            self.assertEqual(d._sibling_installs([own_root])[-1][1], s110)
            self.assertEqual(
                d._self_heal_target([own_root], {os.path.realpath(s19)}), s110
            )

    def test_symlinked_file_still_heals_via_raw_root(self):
        d = self.d
        with tempfile.TemporaryDirectory() as t:
            cache = Path(t) / "cache" / "plugins"
            real = self._install(cache, "tech-tools___atlas___1.9.0", with_ui=True)
            s110 = self._install(cache, "tech-tools___atlas___1.10.0", with_ui=False)
            link_root = Path(t) / "raw" / "tech-tools___atlas___1.9.0"
            link_root.parent.mkdir(parents=True)
            link_root.symlink_to(cache / "tech-tools___atlas___1.9.0")
            self_scripts = {os.path.realpath(real)}
            # intact install: no heal
            self.assertIsNone(d._self_heal_target([link_root], self_scripts))
            # real tree's UI deleted under the running daemon: heal
            (real.parent / "dashboard_ui" / "index.html").unlink()
            got = d._self_heal_target([link_root], self_scripts)
            assert got is not None
            # same file; spelled via the resolved root when only it has siblings
            self.assertEqual(os.path.realpath(got), os.path.realpath(s110))

    def test_unqualified_siblings_are_never_chosen(self):
        d = self.d
        with tempfile.TemporaryDirectory() as t:
            plugin = Path(t) / "cache" / "mkt" / "atlas"
            s19 = self._install(plugin, "1.9.0", with_ui=False)
            self._install(
                plugin, "2.0.0", with_ui=False, manifest=False
            )  # no plugin.json
            self._install(
                plugin, "2.1.0", with_ui=False, version="9.9.9"
            )  # version != dir
            bad_name = self._install(plugin, "2.2.0", with_ui=False)
            (bad_name.parent.parent / ".claude-plugin" / "plugin.json").write_text(
                json.dumps({"name": "evil", "version": "2.2.0"})
            )
            corrupt = self._install(plugin, "2.3.0", with_ui=False)
            (corrupt.parent.parent / ".claude-plugin" / "plugin.json").write_text(
                "{nope"
            )
            own_root = plugin / "1.9.0"
            self.assertEqual([p for _v, p in d._sibling_installs([own_root])], [s19])
            self.assertIsNone(d._self_heal_target([own_root], {os.path.realpath(s19)}))

    def test_escaping_symlink_sibling_is_never_chosen(self):
        d = self.d
        with tempfile.TemporaryDirectory() as t:
            plugin = Path(t) / "cache" / "mkt" / "atlas"
            s19 = self._install(plugin, "1.9.0", with_ui=False)
            elsewhere = Path(t) / "attacker"
            self._install(elsewhere, "3.0.0", with_ui=False)
            (plugin / "3.0.0").symlink_to(elsewhere / "3.0.0")
            own_root = plugin / "1.9.0"
            got = [p.parent.parent.name for _v, p in d._sibling_installs([own_root])]
            self.assertNotIn("3.0.0", got)
            self.assertIsNone(d._self_heal_target([own_root], {os.path.realpath(s19)}))

    def test_no_sibling_means_no_replacement(self):
        d = self.d
        with tempfile.TemporaryDirectory() as t:
            own_root = Path(t) / "tech-tools___atlas___1.9.0"
            s19 = self._install(
                own_root.parent, "tech-tools___atlas___1.9.0", with_ui=False
            )
            self.assertIsNone(d._self_heal_target([own_root], {os.path.realpath(s19)}))

    def test_exec_replaces_process_on_same_argv_tail(self):
        d = self.d
        calls = []
        closed = []
        with tempfile.TemporaryDirectory() as t:
            import sys

            target = self._install(Path(t), "tech-tools___atlas___2.0.0", with_ui=False)
            fake = type("S", (), {"server_close": lambda self: closed.append(True)})()
            with (
                mock.patch.object(
                    d, "_EXEC", lambda exe, argv: calls.append((exe, argv))
                ),
                mock.patch.object(d, "_HTTPD", fake),
                mock.patch.object(
                    sys,
                    "argv",
                    ["/old/scripts/atlas_dashboard.py", "serve", "--port", "7439"],
                ),
            ):
                d._self_heal_exec(target)
        self.assertEqual(
            calls,
            [
                (
                    sys.executable,
                    [sys.executable, str(target), "serve", "--port", "7439"],
                )
            ],
        )
        self.assertEqual(closed, [True])

    def test_ui_missing_hint_names_exact_ensure_command(self):
        d = self.d
        newer = Path("/newest/scripts/atlas_dashboard.py")
        with mock.patch.object(d, "_self_heal_target", return_value=newer):
            self.assertEqual(d._ui_missing_hint(), f"python3 {newer} ensure")
        with (
            mock.patch.object(d, "_self_heal_target", return_value=None),
            mock.patch.object(d, "_cache_install_scripts", return_value=[]),
        ):
            hint = d._ui_missing_hint()
        self.assertTrue(hint.startswith("python3 "))
        self.assertTrue(hint.endswith("atlas_dashboard.py ensure"))


class TestReapTick(unittest.TestCase):
    def test_reap_tick_reaps_each_project_without_a_pane_probe(self):
        import sqlite3
        import tempfile

        import atlas_dashboard as d
        with tempfile.TemporaryDirectory() as t:
            real = os.path.join(os.path.realpath(t), "real")
            os.makedirs(os.path.join(real, ".atlas", ".run"))
            db = os.path.join(t, "x.db")
            c = sqlite3.connect(db)
            c.execute("CREATE TABLE projects(root_path TEXT)")
            c.execute("INSERT INTO projects VALUES(?)", (real,))
            c.commit()
            c.close()
            orig, d._REAP_LAST = d.dashboard_db_path, 0.0
            d.dashboard_db_path = lambda: db
            try:
                with (
                    mock.patch("atlas_dash_work._junk_root", lambda _p: False),
                    mock.patch("atlas_todo.is_project", return_value=True),
                    mock.patch("atlas_todo.reap_channels", return_value={}) as reap,
                ):
                    d.reap_tick(now=1000.0, interval=0)
            finally:
                d.dashboard_db_path = orig
        self.assertTrue(reap.called)
        self.assertNotIn("pane_live", reap.call_args.kwargs)
        self.assertIsNone(reap.call_args.kwargs["keep"])

    def test_reap_tick_keeps_the_named_lead_channel(self):
        import sqlite3
        import tempfile

        import atlas_dashboard as d
        with tempfile.TemporaryDirectory() as t:
            real = os.path.join(os.path.realpath(t), "real")
            os.makedirs(os.path.join(real, ".atlas", ".run"))
            db = os.path.join(t, "x.db")
            c = sqlite3.connect(db)
            c.execute("CREATE TABLE projects(root_path TEXT)")
            c.execute("INSERT INTO projects VALUES(?)", (real,))
            c.commit()
            c.close()
            orig, d._REAP_LAST = d.dashboard_db_path, 0.0
            d.dashboard_db_path = lambda: db
            try:
                with (
                    mock.patch.dict(os.environ, {"ATLAS_LEAD_NAME": "lead-abc123"}),
                    mock.patch("atlas_dash_work._junk_root", lambda _p: False),
                    mock.patch("atlas_todo.is_project", return_value=True),
                    mock.patch("atlas_todo.reap_channels", return_value={}) as reap,
                ):
                    d.reap_tick(now=1000.0, interval=0)
            finally:
                d.dashboard_db_path = orig
        self.assertEqual(reap.call_args.kwargs["keep"], "lead-abc123")


class TestReapTickHealth(unittest.TestCase):
    def test_reaper_failure_surfaces_in_health(self):
        import sqlite3
        import tempfile

        import atlas_dash_insights as ins
        import atlas_dashboard as d

        class Ctx:
            query = {"window": "7d"}

        with tempfile.TemporaryDirectory() as t:
            real = os.path.join(os.path.realpath(t), "real")
            os.makedirs(os.path.join(real, ".atlas", ".run"))
            db = os.path.join(t, "x.db")
            c = sqlite3.connect(db)
            c.execute("CREATE TABLE projects(root_path TEXT)")
            c.execute("INSERT INTO projects VALUES(?)", (real,))
            c.commit()
            c.close()
            orig, d._REAP_LAST = d.dashboard_db_path, 0.0
            d.dashboard_db_path = lambda: db
            ins.REAP_FAILURES.clear()
            try:
                with (
                    mock.patch("atlas_dash_work._junk_root", lambda _p: False),
                    mock.patch(
                        "atlas_todo.reap_channels",
                        side_effect=PermissionError(1, "Operation not permitted"),
                    ),
                ):
                    d.reap_tick(now=1000.0, interval=0)
            finally:
                d.dashboard_db_path = orig
            with mock.patch.object(
                ins, "_open", lambda ctx: ins._Db(sqlite3.connect(":memory:"))
            ):
                card = {s["id"]: s for s in ins._health_payload(Ctx())["subsystems"]}
        r = card["reaper"]
        self.assertEqual(r["status"], "warn")
        self.assertIn("recent failures", r["detail"])
        self.assertTrue(
            any(real in e and "PermissionError" in e for e in r["evidence"])
        )
        self.assertIn(f"reap {real}", [f["path"] for f in ins.REAP_FAILURES])
