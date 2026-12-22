"""Gates that refused correct work: the recall marker across TMPDIRs, the ledger path match, and the
owner approval demanded for a scope nobody classified."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HOOKS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HOOKS, "..", "scripts")
sys.path[:0] = [HOOKS, SCRIPTS]
import _test_isolation  # noqa: E402,F401
import atlas_phase  # noqa: E402
import gate_evidence  # noqa: E402
import phase_gate_pre  # noqa: E402

SID = "sess-false-blocks"


class _Env(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home, self.root = os.path.join(self.tmp, "home"), os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.root, ".git"))
        os.makedirs(os.path.join(self.home, ".claude"))
        env = mock.patch.dict(os.environ, {"ATLAS_HOME": os.path.join(self.home, ".atlas")})
        env.start()
        self.addCleanup(env.stop)


class RecallAcrossTmpdirTest(_Env):
    """Real hook entry point and real CLI, each with its own TMPDIR."""

    def setUp(self):
        super().setUp()
        for name, body in ((".claude.json", {"mcpServers": {"claude-mem": {"command": "true"}}}),
                           (".claude/settings.json", {"enabledPlugins": {"claude-mem@thedotmack": True}})):
            with open(os.path.join(self.home, name), "w") as fh:
                json.dump(body, fh)

    def _env(self, tmpdir):
        os.makedirs(os.path.join(self.tmp, tmpdir), exist_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ATLAS_", "CLAUDE"))}
        return {**env, "HOME": self.home, "ATLAS_HOME": os.environ["ATLAS_HOME"], "ATLAS_GATES": "always",
                "TMPDIR": os.path.join(self.tmp, tmpdir)}

    def _hook(self, session, tool):
        payload = {"hook_event_name": "PreToolUse", "session_id": session, "cwd": self.root,
                   "tool_name": tool, "tool_input": {"query": "x", "file_path": os.path.join(self.root, "a")}}
        return subprocess.run([sys.executable, os.path.join(HOOKS, "event_dispatch.py"), "PreToolUse"],
                              input=json.dumps(payload), capture_output=True, text=True,
                              env=self._env("hooktmp"), timeout=60).stdout

    def _status(self, session):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "atlas_phase.py"), "--session", session, "--root", self.root,
             "status"], capture_output=True, text=True, env=self._env("shelltmp"), timeout=60).stdout

    def test_search_after_the_advice_clears_the_marker(self):
        for i, verb in enumerate(("search", "get_observations", "timeline")):
            with self.subTest(verb=verb):
                sid = f"{SID}-{i}"
                atlas_phase.hook_init(self.root, sid)
                self.assertIn("claude-mem", self._hook(sid, "Read"), "advice not shown")
                self.assertIn("recall marker", self._status(sid))
                self._hook(sid, f"mcp__plugin_claude-mem_mcp-search__{verb}")
                status = self._status(sid)
                self.assertIn("research", status)
                self.assertNotIn("recall marker", status)

    def test_search_before_the_ledger_exists_counts(self):
        self._hook(SID, "mcp__plugin_claude-mem_mcp-search__search")
        atlas_phase.hook_init(self.root, SID)
        status = self._status(SID)
        self.assertIn("research", status)
        self.assertNotIn("recall marker", status)


class SwiftEvidenceTest(unittest.TestCase):
    def test_a_swift_test_run_is_evidence(self):
        for cmd in ("swift test", "swift test --package-path Core", "swift test --filter list"):
            self.assertEqual(gate_evidence._evidence_test_commands({"reproduction": cmd}), [cmd], cmd)

    def test_a_swift_form_that_runs_nothing_is_not(self):
        for cmd in ("swift test list", "swift test --package-path Core list", "swift test --list-tests",
                    "swift test -l", "swift test --version", "swift build"):
            self.assertEqual(gate_evidence._evidence_test_commands({"reproduction": cmd}), [], cmd)


class LedgerPathTest(_Env):
    def _denied(self, tool, **tool_input):
        return phase_gate_pre._tamper({"tool_name": tool, "tool_input": tool_input}, SID)

    def test_neighbours_of_the_ledger_directory_are_free(self):
        for path in (".atlas/.run/phase.sh", ".atlas/.run/phase-notes.md", ".atlas/.run/phase_2/x"):
            with self.subTest(path=path):
                self.assertIsNone(self._denied("Bash", command=f"bash {path} x"))
                self.assertIsNone(self._denied("Edit", file_path=f"/r/{path}"))

    def test_the_ledger_stays_refused(self):
        for cmd in ("rm -rf .atlas/.run/phase", "rm -rf .atlas/.run/phase*", "mv .atlas/.run/phase/ /tmp/x",
                    'echo {} > ".atlas/.run/phase/s.json"', "rm -rf .atlas/.run/phase;true", "cat x > phase.key"):
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(self._denied("Bash", command=cmd))
        self.assertIsNotNone(self._denied("Write", file_path="/r/.atlas/.run/phase/s.json"))


class ValidateOwnerTest(_Env):
    def _missing(self, **edit):
        doc = atlas_phase.load_checked(self.root, SID)[0]
        doc.update(phase="validate", phases={"validate": {"artifact": {"regex_ok": True}}}, **edit)
        return atlas_phase._missing(self.root, doc)

    def test_a_defaulted_scope_needs_no_owner(self):
        atlas_phase.hook_init(self.root, SID)
        self.assertIsNone(self._missing())

    def test_an_old_defaulted_high_ledger_needs_no_owner(self):
        atlas_phase.hook_init(self.root, SID)
        self.assertIsNone(self._missing(effort="high", defaulted=True))

    def test_reclass_without_effort_stays_free_of_the_owner(self):
        atlas_phase.hook_init(self.root, SID)
        self.assertEqual(0, atlas_phase.main(["--session", SID, "--root", self.root, "reclass", "--class", "fix"]))
        self.assertIsNone(self._missing())

    def test_explicit_high_still_needs_the_owner(self):
        atlas_phase.hook_init(self.root, SID)
        self.assertEqual(0, atlas_phase.main(
            ["--session", SID, "--root", self.root, "reclass", "--class", "fix", "--effort", "high"]))
        self.assertEqual("owner approval", self._missing()[0])


if __name__ == "__main__":
    unittest.main()
