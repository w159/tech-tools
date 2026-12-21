#!/usr/bin/env python3
"""S4: atlas_mux.py spawn check (spec docs/plans/2026-12-21-phase-gates.md 4F). No tmux, no claude.

Written before the product code: fails today (no atlas_phase module).
cmd_spawn_team calls atlas_phase.check_spawn(root, sid, roles) after the --dry-run block and
returns exit 2 with {"ok": false, "error": <deny text>} before any seat is launched.
Ledger helper assumed: atlas_phase.hook_init(root, sid, cls, effort) then atlas_phase.update(root, sid, fn).
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_mux  # noqa: E402
import atlas_phase  # noqa: E402

FULL = ["research", "theory", "test", "validate", "implement", "verify", "docs", "done"]
SID = "74161b4f-155d-4830-844d-2a66eac9c32b"


class SpawnTeamGate(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        shutil.rmtree(os.path.join(os.environ["ATLAS_HOME"], "phase-seen"), ignore_errors=True)  # no stale seen-marker
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True, capture_output=True)
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.launched = []

    def ledger(self, phase):
        atlas_phase.hook_init(self.root, SID, "implement", "high")

        def fn(doc):
            doc["phase"] = doc["display"] = phase
            for p in FULL[: FULL.index(phase)]:
                doc["phases"][p] = {"met": True, "at": 1}
            return doc

        atlas_phase.update(self.root, SID, fn)

    def spawn_team(self, *extra, env=None):
        """Real main(); the seat launcher is a recorder, so no tmux or claude can start."""
        def fake_spawn(ns):
            self.launched.append(ns)
            print(json.dumps({"ok": True, "name": ns.name}))
            return 0

        base = {"ATLAS_COLONY_TRANSPORT": "claude-bg", "ATLAS_MUX": "on", "ATLAS_ISOLATION": "shared",
                "ATLAS_MUX_WORKER_CMD": "true"}
        out = io.StringIO()
        with mock.patch.dict(os.environ, {**base, **(env or {})}), \
                mock.patch.object(atlas_mux, "cmd_spawn", fake_spawn), \
                contextlib.redirect_stdout(out):
            for k in ("ATLAS_PHASE_GATE", "ATLAS_WORKER_NAME"):
                if not (env and k in env):
                    os.environ.pop(k, None)
            # The full implement/high team has three editors, and spawn-team refuses one unsplit `--task x` for
            # them before any launch (random member names, so no `## member:` text can be written here).
            # One implementer seat keeps the edit-seat phase need without that unrelated refusal.
            solo = [] if "--role" in extra else ["--role", "implementer"]
            code = atlas_mux.main(["spawn-team", "--json", "--class", "implement", "--effort", "high",
                                   "--task", "x", "--session", SID, "--root", self.root, *solo, *extra])
        return code, json.loads(out.getvalue().strip().splitlines()[-1])

    def teams(self):
        d = os.path.join(self.root, ".atlas", ".run", "teams")
        return os.listdir(d) if os.path.isdir(d) else []

    def test_spawn_team_exit_2_below_implement(self):
        self.ledger("research")
        code, out = self.spawn_team()
        self.assertEqual(2, code, out)
        self.assertFalse(out["ok"])
        self.assertIn("needs ledger phase `implement`", out["error"])
        self.assertEqual([], self.launched)  # no seat started
        self.assertEqual([], self.teams())  # no team record written

    def test_spawn_team_allowed_at_implement(self):
        self.ledger("implement")
        code, out = self.spawn_team()
        self.assertEqual(0, code, out)
        self.assertTrue(self.launched)

    def test_dry_run_is_not_gated(self):
        self.ledger("research")
        code, out = self.spawn_team("--dry-run")
        self.assertEqual(0, code, out)

    def test_read_only_role_allowed_at_research(self):
        self.ledger("research")
        code, out = self.spawn_team("--role", "explorer")
        self.assertEqual(0, code, out)

    def test_no_ledger_allows(self):
        code, out = self.spawn_team()
        self.assertEqual(0, code, out)

    def test_worker_and_off_switch_skip_the_check(self):
        self.ledger("research")
        for env in ({"ATLAS_WORKER_NAME": "implementer-1"}, {"ATLAS_PHASE_GATE": "off"}):
            self.launched.clear()
            code, out = self.spawn_team("--team-id", "t" + str(len(env)) + next(iter(env))[6:9].lower(), env=env)
            self.assertEqual(0, code, (env, out))

    def test_tampered_ledger_refuses_every_kind_and_the_direct_spawn(self):
        path = atlas_phase.ledger_path(self.root, SID)
        for kind in ("stale", "{}", "", "{not json"):
            self.ledger("implement")
            if kind == "stale":
                with open(path) as f:
                    doc = json.load(f)
                doc["phase"] = "verify"
                with open(path, "w") as f:
                    json.dump(doc, f)
            else:
                with open(path, "w") as f:
                    f.write(kind)
            code, out = self.spawn_team()
            self.assertEqual(2, code, (kind, out))
            self.assertIn("does not verify", out["error"])
            self.assertEqual([], self.launched)
            self.assertEqual([], self.teams())
            self.assertIn("does not verify", atlas_mux._phase_refusal(self.root, SID, ["explorer"]))

    def test_deleted_ledger_with_marker_is_research_without_marker_allowed(self):
        self.ledger("implement")
        os.remove(atlas_phase.ledger_path(self.root, SID))
        code, out = self.spawn_team()
        self.assertEqual(2, code, out)
        self.assertIn("needs ledger phase `implement`", out["error"])
        self.assertEqual(0, self.spawn_team("--role", "explorer", "--team-id", "tlost")[0])
        shutil.rmtree(os.path.join(os.environ["ATLAS_HOME"], "phase-seen"), ignore_errors=True)
        self.assertEqual(0, self.spawn_team("--team-id", "tnomark")[0])

    def test_check_spawn_library_contract(self):
        self.ledger("research")
        text = atlas_phase.check_spawn(self.root, SID, ["planner", "implementer"])
        self.assertIn("needs ledger phase `implement`", text)
        self.assertIsNone(atlas_phase.check_spawn(self.root, SID, ["explorer", "planner"]))
        self.assertIsNone(atlas_phase.check_spawn(self.root, "no-such-session", ["implementer"]))


if __name__ == "__main__":
    unittest.main()
