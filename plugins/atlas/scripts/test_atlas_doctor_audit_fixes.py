"""atlas_doctor audit fixes A-008, A-044..A-047 (fakes only; no network, no real install)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import json
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock

import atlas_doctor  # noqa: E402
import doctor_measure  # noqa: E402


class HookSkipsWarnOnlyChecks(unittest.TestCase):
    def _cmux_called(self, hook):
        add = lambda cid, ok, detail, severity="fail": None  # noqa: E731
        ok = (True, "")
        with (
            mock.patch.object(atlas_doctor, "HOOK_MODE", hook),
            mock.patch.object(atlas_doctor, "check_operating_contract", return_value=ok),
            mock.patch.object(atlas_doctor, "check_output_style", return_value=ok),
            mock.patch.object(atlas_doctor, "check_mod_surface", return_value=ok),
            mock.patch.object(atlas_doctor, "check_context_tooling", return_value=ok),
            mock.patch.object(atlas_doctor, "check_context_footprint", return_value=ok),
            mock.patch.object(atlas_doctor, "check_omp_model_roles", return_value=ok),
            mock.patch.object(atlas_doctor, "check_cmux_socket", return_value=ok) as sock,
            mock.patch.object(atlas_doctor, "check_cmux_browser_mcp", return_value=ok),
        ):
            try:
                atlas_doctor._content_checks(add, {}, "/nope", None, "atlas")
            except Exception:
                pass  # checks before the warn-only tail may need a real tree
        return sock.called

    def test_hook_skips_cmux_check_but_cli_runs_it(self):
        self.assertFalse(self._cmux_called(True))
        self.assertTrue(self._cmux_called(False))


class FixMarketplaceAndMaintenance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _ctx(self, source, clone=None):
        plugins = os.path.join(self.tmp, "plugins")
        os.makedirs(plugins)
        with open(os.path.join(plugins, "known_marketplaces.json"), "w") as f:
            json.dump({"tech-tools": {"source": source}}, f)
        return plugins, {
            "expected_repo": "w159/tech-tools",
            "mkt_name": "tech-tools",
            "key": "atlas@tech-tools",
            "reg": None,
            "clone": clone,
        }

    def test_marketplace_repair_compares_and_writes_repo_field(self):
        plugins, ctx = self._ctx(
            {"source": "github", "repo": "someone/fork", "url": "https://github.com/w159/tech-tools.git"}
        )
        with (
            mock.patch.object(atlas_doctor, "PLUGINS_DIR", plugins),
            mock.patch.object(atlas_doctor, "quarantine_omp_orphans", return_value=[]),
            mock.patch.object(atlas_doctor, "marketplace_plugin_version", return_value=None),
            mock.patch.object(atlas_doctor, "record_maintenance"),
        ):
            atlas_doctor.apply_fixes(ctx)
        with open(os.path.join(plugins, "known_marketplaces.json")) as f:
            src = json.load(f)["tech-tools"]["source"]
        self.assertEqual(src["repo"], "w159/tech-tools")

    def test_git_failure_stops_repair_before_reset(self):
        clone = os.path.join(self.tmp, "clone")
        os.makedirs(os.path.join(clone, ".git"))
        plugins, ctx = self._ctx({"source": "github", "repo": "w159/tech-tools"}, clone)
        calls = []

        def fake_git(args, cwd):
            calls.append(args[0])
            return mock.Mock(
                returncode=1 if args[0] == "fetch" else 0, stdout="", stderr="no network"
            )

        with (
            mock.patch.object(atlas_doctor, "PLUGINS_DIR", plugins),
            mock.patch.object(atlas_doctor, "_git", fake_git),
        ):
            actions = atlas_doctor.apply_fixes(ctx)
        self.assertNotIn("reset", calls)
        self.assertTrue(any("failed" in a and "stopped" in a for a in actions))

    def test_fix_display_refuses_to_write_a_file_it_cannot_back_up(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        user = os.path.join(self.tmp, "settings.json")
        with open(user, "w") as f:
            json.dump({}, f)
        layer = os.path.join(proj, "settings.json")
        with open(layer, "w") as f:
            json.dump({"env": {"ATLAS_CARD": "off"}}, f)
        with (
            mock.patch.object(atlas_doctor, "_card_off_files", return_value=[(layer, "off")]),
            mock.patch.object(atlas_doctor, "_backup_settings", return_value=None),
        ):
            notes = atlas_doctor.fix_display(
                settings_path=user, env={}, project_dir=proj,
                omp_agent_dir=self.tmp, atlas_home=self.tmp,
            )
        with open(layer) as f:
            self.assertEqual(json.load(f), {"env": {"ATLAS_CARD": "off"}})
        self.assertTrue(any("could not back up" in n for n in notes))

    def test_record_maintenance_corrupt_state_is_a_fault_not_a_crash(self):
        state = os.path.join(self.tmp, "doctor-state.json")
        with open(state, "w") as f:
            f.write("{not json")
        with (
            mock.patch.object(atlas_doctor, "STATE_PATH", state),
            mock.patch.object(atlas_doctor, "_record_fault") as fault,
        ):
            entry = atlas_doctor.record_maintenance("purge", {"n": 1})
        self.assertEqual(entry["action"], "purge")
        fault.assert_called_once()
        with open(state) as f:
            self.assertEqual(f.read(), "{not json")

    def test_record_maintenance_appends_under_lock(self):
        state = os.path.join(self.tmp, "doctor-state.json")
        with mock.patch.object(atlas_doctor, "STATE_PATH", state):
            atlas_doctor.record_maintenance("a")
            atlas_doctor.record_maintenance("b")
        with open(state) as f:
            self.assertEqual([e["action"] for e in json.load(f)["maintenance_log"]], ["a", "b"])
        self.assertTrue(os.path.exists(state + ".lock"))

    def test_record_hook_verdict_closes_connection_and_records_fault(self):
        conn = mock.Mock()
        with (
            mock.patch.object(atlas_doctor.atlas_db, "connect", return_value=conn),
            mock.patch.object(
                atlas_doctor.atlas_db, "init", side_effect=sqlite3.OperationalError("locked")
            ),
            mock.patch.object(atlas_doctor, "_record_fault") as fault,
        ):
            atlas_doctor.record_hook_verdict("atlas", [])
        conn.close.assert_called_once()
        fault.assert_called_once()


class OmpBridgePassRowSeverity(unittest.TestCase):
    def test_pass_rows_are_not_severity_fail(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(
            atlas_doctor, "_omp_plugins_dir", return_value=d
        ):
            ok, _, sev = atlas_doctor.check_omp_bridge("atlas", "1.0.0")
        self.assertTrue(ok)
        self.assertNotEqual(sev, "fail")


class RemeasureRunsMinerOnce(unittest.TestCase):
    def test_miner_runs_once_per_remeasure_for_many_findings(self):
        calls = []

        def miner(conn, root):
            calls.append(1)
            return atlas_doctor.MinerResult()

        def finding(key):
            return {"evidence_json": json.dumps({"miner": "m"}), "fingerprint": f"m:{key}"}

        with mock.patch.dict(atlas_doctor.MINERS, {"m": miner}):
            doctor_measure._MINER_RUNS = {}
            try:
                for key in ("a", "b", "c"):
                    atlas_doctor._measure(None, finding(key), root="/x")
            finally:
                doctor_measure._MINER_RUNS = None
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
