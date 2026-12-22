#!/usr/bin/env python3
"""The real PreToolUse entry (event_dispatch.run_event -> phase_gate._pre -> phase_gate_pre.handle) judges a
tampered or lost ledger instead of failing open before the gate runs (verifier-76cd, phase-gates-owner-only)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_phase  # noqa: E402
import event_dispatch as ed  # noqa: E402
import phase_gate  # noqa: E402

SID = "74161b4f-155d-4830-844d-2a66eac9c32b"
MUX = os.path.join(os.path.dirname(HERE), "scripts", "atlas_mux.py")
ENV_CLEAR = ("ATLAS_WORKER_NAME", "ATLAS_PHASE_GATE", "ATLAS_HARNESS")


def _break(kind, path):
    if kind == "stale":
        with open(path) as f:
            doc = json.load(f)
        doc["phase"] = "implement"  # the signature no longer matches
        with open(path, "w") as f:
            json.dump(doc, f)
    elif kind == "empty_object":
        with open(path, "w") as f:
            f.write("{}")
    elif kind == "empty":
        with open(path, "w") as f:
            f.write("")
    elif kind == "corrupt":
        with open(path, "w") as f:
            f.write("{not json")
    elif kind == "deleted":
        os.remove(path)


_GATES = mock.patch.dict(os.environ, {"ATLAS_GATES": "always"})


def setUpModule():
    _GATES.start()  # the fixtures live in a temp directory, where no gate arms by design


def tearDownModule():
    _GATES.stop()


class EntryBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.root, "src"))
        env = {k: v for k, v in os.environ.items() if k not in ENV_CLEAR}
        env["ATLAS_HOME"] = os.path.join(self.tmp.name, "home")
        os.makedirs(env["ATLAS_HOME"])
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def make_ledger(self):
        data = {"session_id": SID, "cwd": self.root, "prompt": "fix the bug", "hook_event_name": "UserPromptSubmit"}
        phase_gate.on_user_prompt(data, "fix the bug")
        self.assertIsNotNone(atlas_phase.load(self.root, SID))
        return atlas_phase.ledger_path(self.root, SID)

    def seed_board(self):
        """A board plan, so the empty-board rule does not deny first and the ledger judgment is what is tested."""
        todo = os.path.join(os.path.dirname(HERE), "scripts", "atlas_todo.py")
        items = json.dumps([{"content": "[research] look", "status": "in_progress"}])
        subprocess.run([sys.executable, todo, "set", items, "--session", SID, "--root", self.root],
                       check=True, capture_output=True, env=os.environ.copy())

    def pre(self, tool, **tool_input):
        raw = json.dumps({"hook_event_name": "PreToolUse", "session_id": SID, "cwd": self.root,
                          "tool_name": tool, "tool_input": tool_input})
        return ed.run_event("PreToolUse", raw)

    def spawn(self):
        return self.pre("Bash", command=f"python3 {MUX} spawn-team --class implement --effort medium --task-file t.md")

    def edit(self):
        return self.pre("Edit", file_path=os.path.join(self.root, "src", "app.py"), old_string="a", new_string="b")

    def read_key(self):
        return self.pre("Bash", command="cat ~/.atlas/phase.key")

    @staticmethod
    def denied(result):
        return "deny" in result[1].lower()


class BrokenLedgerTests(EntryBase):
    def test_every_broken_ledger_denies_spawn_edit_and_key_read(self):
        for kind in ("stale", "empty_object", "empty", "corrupt", "deleted"):
            with self.subTest(kind=kind):
                path = self.make_ledger()
                self.seed_board()
                _break(kind, path)
                spawn = self.spawn()
                self.assertTrue(self.denied(spawn), (kind, spawn))
                self.assertNotIn("board plan", spawn[1])  # the ledger judgment denied, not an empty board
                self.assertTrue(self.denied(self.edit()), kind)
                if kind != "deleted":
                    self.assertTrue(self.denied(self.read_key()), kind)
                for f in (path, atlas_phase._seen_path(SID)):
                    if os.path.exists(f):
                        os.remove(f)

    def test_no_ledger_where_no_gate_arms(self):
        """A scratch folder or one with no project marker: the owner's prompt leaves nothing behind."""
        with mock.patch.dict(os.environ, {"ATLAS_GATES": ""}):
            phase_gate.on_user_prompt({"session_id": "scratch-1", "cwd": self.tmp.name, "prompt": "fix it"}, "fix it")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, ".atlas")))

    def test_deleted_without_marker_allows(self):
        path = self.make_ledger()
        os.remove(path)
        os.remove(atlas_phase._seen_path(SID))
        self.assertFalse(self.denied(self.edit()))

    def test_forced_crash_fails_open(self):
        path = self.make_ledger()
        _break("stale", path)
        with mock.patch("phase_gate_pre._check", side_effect=RuntimeError("boom")):
            self.assertFalse(self.denied(self.edit()))


class AbsentLedgerTests(EntryBase):
    def test_key_read_denied_with_no_ledger_in_three_spellings(self):
        self.assertFalse(os.path.exists(atlas_phase.ledger_path(self.root, SID)))
        for tool, kw in (("Bash", {"command": "cat ~/.atlas/phase.key"}),
                         ("Bash", {"command": "head -c 5 $ATLAS_HOME/phase.key"}),
                         ("ctx_execute", {"language": "python", "code": "print(open('/x/phase.key').read())"})):
            with self.subTest(tool=tool, kw=kw):
                self.assertTrue(self.denied(self.pre(tool, **kw)))

    def test_rm_of_seen_marker_denied_even_with_no_ledger(self):
        res = self.pre("Bash", command=f"rm {atlas_phase._seen_path(SID)}")
        self.assertTrue(self.denied(res), res)

    def test_plain_command_with_no_ledger_allowed(self):
        self.assertFalse(self.denied(self.pre("Bash", command="ls src")))

    def kill_cmds(self):
        home = os.environ["ATLAS_HOME"]
        return ("rm -rf $ATLAS_HOME", 'rm -rf "$ATLAS_HOME"', f"rm -rf {home}",
                f"rm -rf {os.path.realpath(home)}", "mv $ATLAS_HOME x")

    def test_home_kill_denied_with_no_ledger_in_five_spellings(self):
        self.assertFalse(os.path.exists(atlas_phase.ledger_path(self.root, SID)))
        for cmd in self.kill_cmds():
            with self.subTest(cmd=cmd):
                self.assertTrue(self.denied(self.pre("Bash", command=cmd)))

    def test_home_kill_denied_when_live_or_tampered(self):
        path = self.make_ledger()
        for cmd in self.kill_cmds():
            with self.subTest(state="live", cmd=cmd):
                self.assertTrue(self.denied(self.pre("Bash", command=cmd)))
        _break("corrupt", path)
        for cmd in self.kill_cmds():
            with self.subTest(state="tampered", cmd=cmd):
                self.assertTrue(self.denied(self.pre("Bash", command=cmd)))

    def test_ordinary_commands_with_no_ledger_allowed(self):
        for cmd in ("ls $ATLAS_HOME", "rm -rf /tmp/unrelated", "rm -rf node_modules"):
            with self.subTest(cmd=cmd):
                self.assertFalse(self.denied(self.pre("Bash", command=cmd)))

    def test_home_kill_skipped_for_worker_env_and_denied_for_agent_id(self):
        with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": "implementer-1"}):
            self.assertFalse(self.denied(self.pre("Bash", command="rm -rf $ATLAS_HOME")))
        raw = json.dumps({"hook_event_name": "PreToolUse", "session_id": SID, "cwd": self.root, "agent_id": "a1",
                          "tool_name": "Bash", "tool_input": {"command": "rm -rf $ATLAS_HOME"}})
        self.assertTrue(self.denied(ed.run_event("PreToolUse", raw)))  # tamper rules bind subagents too


class LostLedgerTests(EntryBase):
    def test_rm_rf_run_then_spawn_implement_denied_as_research(self):
        self.make_ledger()
        self.seed_board()
        self.assertTrue(os.path.exists(atlas_phase._seen_path(SID)))
        shutil.rmtree(os.path.join(self.root, ".atlas", ".run"))
        self.assertEqual(atlas_phase.load_checked(self.root, SID)[1], "lost")
        self.seed_board()  # the board lives under .run too: re-seed so the ledger judgment is what denies
        spawn = self.spawn()
        self.assertTrue(self.denied(spawn), spawn)
        self.assertIn("research", spawn[1])


class RecallAfterAdviceTests(EntryBase):
    """18.3.1 defect 1: the advisory reminder must not stop a later recall from writing its marker."""

    def test_search_after_the_advice_still_marks_the_session(self):
        import recall_gate

        sid = "advised-then-searched"
        tmp = os.path.join(self.tmp.name, "gate")
        with mock.patch.object(recall_gate, "GATE_MARKER_DIR", tmp):
            os.makedirs(tmp)
            open(recall_gate._advised_marker(sid), "w").close()
            call = {"session_id": sid, "cwd": self.root, "tool_name": "mcp__plugin_claude-mem_mcp-search__search",
                    "tool_input": {}}
            self.assertIsNone(recall_gate._decide(call))
            self.assertTrue(os.path.exists(recall_gate._marker(sid)))


if __name__ == "__main__":
    unittest.main()
