#!/usr/bin/env python3
"""Audit batch 7 (A-035, A-069, A-070): loopback-only Ollama host, warm-lead kill/parse/log hygiene,
transcript-scan cache, retry-count reset, doctor/resolve sharing one model choice."""

from __future__ import annotations

import _test_isolation  # noqa: F401
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import atlas_colony_model as cm
import atlas_ollama as ol
import atlas_provider as ap
import atlas_warm_lead as wl


class OllamaLoopbackTest(unittest.TestCase):  # A-035
    def test_env_drops_a_private_url_unless_remote_is_allowed(self):
        base = {"ATLAS_OLLAMA_URL": "http://192.168.1.5:11434", "OLLAMA_HOST": "inherited"}
        with mock.patch.dict(os.environ, base):
            os.environ.pop("ATLAS_OLLAMA_ALLOW_REMOTE", None)
            self.assertNotIn("OLLAMA_HOST", ol._env())
            self.assertNotIn("OLLAMA_HOST", ol._env("http://10.0.0.2:1"))
            self.assertEqual(ol._env("http://127.0.0.1:2")["OLLAMA_HOST"], "http://127.0.0.1:2")
            os.environ["ATLAS_OLLAMA_ALLOW_REMOTE"] = "1"
            self.assertEqual(ol._env()["OLLAMA_HOST"], "http://192.168.1.5:11434")

    def test_status_route_rejects_private_url_without_allow_remote(self):
        ctx = mock.Mock(query={"url": "http://192.168.1.5:11434"})
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("ATLAS_OLLAMA_ALLOW_REMOTE", None)
            self.assertEqual(ol._status(ctx), (400, {"ok": False, "error": "bad_url"}))


class WarmLeadTest(unittest.TestCase):  # A-069
    def test_same_process_rejects_a_reused_pid(self):
        with mock.patch.object(wl, "_ps", return_value=["00:10"]):  # started 10 s ago
            self.assertTrue(wl.same_process(1, wl.time.time() - 10))
            self.assertFalse(wl.same_process(1, wl.time.time() - 86400))
        self.assertTrue(wl.same_process(1, None))

    def test_stop_lead_does_not_signal_a_pid_started_at_another_time(self):
        with tempfile.TemporaryDirectory() as root:
            rd = wl.rundir(root, "w")
            rd.mkdir(parents=True)
            wl.write_state(rd, host_pid=4242, started=1.0, lead_pid=4343, lead_started=1.0, status="idle")
            with (
                mock.patch.object(wl, "pid_alive", return_value=True),
                mock.patch.object(wl, "_ps", return_value=["00:05"]),
                mock.patch.object(wl.os, "kill") as kill,
                mock.patch.object(wl.os, "killpg") as killpg,
            ):
                wl.stop_lead(root, "w")
            kill.assert_not_called()
            killpg.assert_not_called()

    def _host(self, root):
        rd = wl.rundir(root, "w")
        rd.mkdir(parents=True)
        return wl.Host(root, "w", False, ["true"]), rd

    def test_read_lead_reads_state_only_for_state_lines(self):
        with tempfile.TemporaryDirectory() as root:
            h, rd = self._host(root)
            proc = mock.Mock(stdout=io.StringIO('{"type":"assistant","message":"x"}\n' * 5 + '{"type":"result"}\n'))
            h.proc = proc
            with mock.patch.object(wl, "read_state", return_value={"status": "idle"}) as rs:
                h.read_lead(proc)
            self.assertEqual(rs.call_count, 1)
            self.assertEqual(len((rd / "lead.log").read_text().splitlines()), 6)

    def test_rotate_log_moves_an_oversized_log_aside(self):
        with tempfile.TemporaryDirectory() as root:
            h, rd = self._host(root)
            h.log.write("x" * 100 + "\n")
            with mock.patch.object(wl, "LOG_CAP_BYTES", 10):
                h.rotate_log()
            h.log.write("new\n")
            self.assertEqual((rd / "lead.log.1").read_text(), "x" * 100 + "\n")
            self.assertEqual((rd / "lead.log").read_text(), "new\n")


class ColonyModelTest(unittest.TestCase):  # A-069
    def test_transcript_scan_is_cached_by_mtime_and_size(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.jsonl"
            p.write_text(json.dumps({"type": "custom", "customType": "session_exit", "timestamp": 5}) + "\n")
            cm._SCAN_CACHE.clear()
            with mock.patch.object(cm, "_scan_tail", wraps=cm._scan_tail) as scan:
                a, b, c = cm._transcript_scan(str(p)), cm._transcript_scan(str(p)), cm._transcript_scan(str(p))
                self.assertEqual(scan.call_count, 1)
                self.assertEqual((a, b), (b, c))
                self.assertTrue(a[0])
                p.write_text(p.read_text() * 2)
                cm._transcript_scan(str(p))
                self.assertEqual(scan.call_count, 2)


class ProviderTest(unittest.TestCase):  # A-070
    def test_isolated_retries_do_not_add_up(self):
        retry = json.dumps({"type": "system", "subtype": "api_retry", "error_status": None})
        ok = json.dumps({"type": "assistant", "message": "hi"})
        state = {"kind": None, "retries": 0}
        with mock.patch.dict(os.environ, {"ATLAS_OLLAMA_RETRY_LIMIT": "3"}):
            for _ in range(5):
                self.assertFalse(ap.stream_failed(retry, state))
                self.assertFalse(ap.stream_failed(ok, state))
            self.assertFalse(ap.stream_failed(retry, state))
            self.assertFalse(ap.stream_failed(retry, state))
            self.assertTrue(ap.stream_failed(retry, state))

    def test_doctor_checks_the_model_resolve_launches(self):
        env = {"ATLAS_OLLAMA_MODEL": "role-default:1b"}
        # an explicit Ollama model wins in resolve, so doctor must health-check it too
        self.assertEqual(ap.choose_ollama_model("x", "qwen3:8b", "ollama", env)[0], "qwen3:8b")
        # without provider=ollama the explicit model is a Claude one: resolve ignores it, and so must doctor
        self.assertEqual(ap.choose_ollama_model("x", "qwen3:8b", None, env)[0], ap.model_for_role("x", env))
        seen = {}
        args = mock.Mock(cmd="doctor", role="x", model="qwen3:8b", provider="ollama")
        with (
            mock.patch.object(ap, "resolve", return_value={"fallback": None, "env": {}, "provider": "ollama", "model": "qwen3:8b"}),
            mock.patch.object(ap, "health", side_effect=lambda u, m, **k: seen.setdefault("m", m) and {"ok": True}),
        ):
            ap._cmd(args)
        self.assertEqual(seen["m"], "qwen3:8b")


if __name__ == "__main__":
    unittest.main()
