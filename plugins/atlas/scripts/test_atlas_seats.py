"""atlas_seats unit tests: both backend modules are patched; nothing spawns."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_rig  # noqa: E402
import atlas_seats as s  # noqa: E402


class BackendTests(unittest.TestCase):
    def env(self, **kw):
        s._reset_backend_cache()
        self.addCleanup(s._reset_backend_cache)
        p = mock.patch.dict(os.environ, kw)
        p.start()
        self.addCleanup(p.stop)
        if "ATLAS_SEAT_BACKEND" not in kw:
            os.environ.pop("ATLAS_SEAT_BACKEND", None)

    def test_env_override(self):
        for val, want in (("rig", "rig"), ("off", "none")):
            self.env(ATLAS_SEAT_BACKEND=val)
            self.assertEqual(s.backend(), want)

    def test_rig_when_binary_exists(self):
        self.env()
        with (
            mock.patch.object(atlas_rig, "_bin", return_value="/x/rig"),
            mock.patch.object(atlas_rig, "_rigs", return_value=None),
        ):
            self.assertEqual(s.backend(), "rig")

    def test_backend_memoized_for_30s(self):
        self.env()
        s._reset_backend_cache()
        self.addCleanup(s._reset_backend_cache)
        with (
            mock.patch.object(atlas_rig, "_bin", return_value="/x/rig") as probe,
        ):
            self.assertEqual(s.backend(), "rig")
            self.assertEqual(s.backend(), "rig")
            self.assertEqual(probe.call_count, 1)
            s._reset_backend_cache()
            s.backend()
            self.assertEqual(probe.call_count, 2)

    def test_off_backend_never_raises(self):
        self.env(ATLAS_SEAT_BACKEND="off")
        self.assertFalse(s.status()["ok"] if "ok" in s.status() else False)
        self.assertEqual(s.status()["backend"], "none")
        self.assertEqual(s.list_panes(), [])
        self.assertFalse(s.ensure()["ok"])
        self.assertFalse(s.ensure_server()["ok"])
        self.assertFalse(s.create_pane("n", "true")["ok"])
        self.assertFalse(s.close_pane("p")["ok"])
        self.assertFalse(s.pane_live("p"))
        self.assertFalse(s.send_prompt("p", "x")["ok"])
        self.assertFalse(s.agents()["reachable"])
        self.assertFalse(s.close_run("r")["ok"])
        self.assertEqual(s.capture("p"), {"ok": False, "error": "not_supported"})

    def test_none_when_nothing(self):
        self.env()
        with (
            mock.patch.object(atlas_rig, "_bin", return_value=None),
            mock.patch.object(s, "_node_ok", return_value=False),
        ):
            self.assertEqual(s.backend(), "none")

    def test_delegation_targets_rig(self):
        self.env(ATLAS_SEAT_BACKEND="rig")
        with mock.patch.object(atlas_rig, "status", return_value={"who": "rig"}):
            self.assertEqual(s.status()["who"], "rig")

    def test_agents_come_from_rig(self):
        self.env(ATLAS_SEAT_BACKEND="rig")
        rig = {
            "reachable": True,
            "reason": None,
            "workspaces": [{"workspace_id": "r1"}],
            "agents": [{"pane_id": "a@r1"}, {"pane_id": "dup"}, {"pane_id": "dup"}],
        }
        with mock.patch.object(atlas_rig, "agents", return_value=rig):
            self.assertEqual(
                [a["pane_id"] for a in s.agents()["agents"]], ["a@r1", "dup"]
            )

    def test_status_adds_backend(self):
        self.env(ATLAS_SEAT_BACKEND="rig")
        with mock.patch.object(atlas_rig, "status", return_value={"url": "x"}):
            self.assertEqual(s.status(), {"url": "x", "backend": "rig"})

    def test_status_reports_missing_tmux_for_rig_backend(self):
        self.env(ATLAS_SEAT_BACKEND="rig")
        with (
            mock.patch.object(atlas_rig, "status", return_value={"ok": True, "url": "x"}),
            mock.patch.object(s.shutil, "which", return_value=None),
        ):
            out = s.status()
        self.assertFalse(out["ok"])
        self.assertIn("tmux", out["reason"])
        self.assertEqual(out["backend"], "rig")

    def test_status_rig_with_tmux_is_untouched(self):
        self.env(ATLAS_SEAT_BACKEND="rig")
        with (
            mock.patch.object(atlas_rig, "status", return_value={"ok": True, "url": "x"}),
            mock.patch.object(s.shutil, "which", return_value="/usr/bin/tmux"),
        ):
            self.assertTrue(s.status()["ok"])

    def test_capture_rig_delegates(self):
        self.env(ATLAS_SEAT_BACKEND="rig")
        with mock.patch.object(
            atlas_rig, "capture", return_value={"ok": True, "text": "t"}
        ) as c:
            self.assertEqual(s.capture("p", 5)["text"], "t")
        c.assert_called_once_with("p", 5)

    def test_capture_without_backend_is_not_supported(self):
        self.env(ATLAS_SEAT_BACKEND="off")
        self.assertEqual(s.capture("p"), {"ok": False, "error": "not_supported"})


if __name__ == "__main__":
    unittest.main()


class EnsureBackgroundTests(unittest.TestCase):
    """First-use start: detached ensure, in-flight guard, failure backoff, env flags."""

    def setUp(self):
        import tempfile

        self.home = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.home, True)
        s._reset_backend_cache()
        self.addCleanup(s._reset_backend_cache)
        self.fake_bin = Path(self.home) / "bin"
        self.fake_bin.mkdir()
        npm = self.fake_bin / "npm"
        npm.write_text("#!/bin/sh\nexit 1\n")
        npm.chmod(0o755)
        p = mock.patch.dict(
            os.environ,
            {
                "ATLAS_HOME": self.home,
                "ATLAS_SEAT_BACKEND": "rig",
                "ATLAS_RIG_PORT": "47993",
                "PATH": f"{self.fake_bin}{os.pathsep}{os.environ['PATH']}",
            },
        )
        p.start()
        self.addCleanup(p.stop)
        self.spawned = []
        self.real_popen = __import__("subprocess").Popen

    def popen_runs_sync(self):
        """Stands in for the detached Popen: runs the very same argv to completion so the shell wrapper
        (cache / failure marker) really executes against the fake failing npm."""

        def fake(argv, **kw):
            self.spawned.append(argv)
            self.real_popen(argv, env=kw.get("env")).wait(timeout=60)
            return mock.MagicMock()

        return mock.patch("subprocess.Popen", side_effect=fake)

    def marker(self):
        return Path(self.home) / "seat-ensure-state.json"

    def test_failed_ensure_backs_off_then_retries_after_window(self):
        import json

        with self.popen_runs_sync():
            self.assertEqual("started", s.ensure_background())
            self.assertEqual(1, len(self.spawned))
            st = json.loads(self.marker().read_text())
            self.assertEqual("failed", st["state"])
            self.assertFalse(list(Path(self.home).glob("*.tmp")), "no .tmp leftover after a failed ensure")
            self.assertEqual("backoff", s.ensure_background())
            self.assertEqual(1, len(self.spawned), "inside the backoff window npm install must not rerun")
            st["at"] -= s.ENSURE_BACKOFF_S + 1
            self.marker().write_text(json.dumps(st))
            self.assertEqual("started", s.ensure_background())
            self.assertEqual(2, len(self.spawned))

    def test_in_flight_start_is_not_launched_twice(self):
        with mock.patch("subprocess.Popen") as popen:
            self.assertEqual("started", s.ensure_background())
            self.assertEqual("pending", s.ensure_background())
        self.assertEqual(1, popen.call_count)
        self.assertTrue(popen.call_args[1]["start_new_session"])

    def test_backend_none_never_spawns(self):
        with mock.patch.dict(os.environ, {"ATLAS_SEAT_BACKEND": "off"}), mock.patch(
            "subprocess.Popen"
        ) as popen:
            self.assertEqual("none", s.ensure_background())
            popen.assert_not_called()
