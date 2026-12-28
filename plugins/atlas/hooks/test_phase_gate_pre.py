#!/usr/bin/env python3
"""S4: PreToolUse phase gate (hooks/phase_gate_pre.py), spec docs/plans/2026-12-21-phase-gates.md 4A-4F.

Written before the product code: every test fails today (no phase_gate_pre, no atlas_phase).
Entry point assumed (spec names no function): phase_gate_pre.main() reads one PreToolUse payload
from stdin and prints the deny JSON (tripwire_common._deny form) or nothing.
Ledger helper assumed: atlas_phase.hook_init(root, sid, cls, effort) then atlas_phase.update(root, sid, fn).
"""

import os as _iso_os
import sys as _iso_sys

_HERE = _iso_os.path.dirname(_iso_os.path.abspath(__file__))
_iso_sys.path.insert(0, _iso_os.path.join(_HERE, "..", "scripts"))
_iso_sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import atlas_phase  # noqa: E402
import phase_gate_pre  # noqa: E402

SCRIPTS = os.path.normpath(os.path.join(_HERE, "..", "scripts"))
MUX = os.path.join(SCRIPTS, "atlas_mux.py")
PHASE = os.path.join(SCRIPTS, "atlas_phase.py")
TODO = os.path.join(SCRIPTS, "atlas_todo.py")
FULL = ["research", "theory", "test", "validate", "implement", "verify", "docs", "done"]
SID = "74161b4f-155d-4830-844d-2a66eac9c32b"
CLEAR_ENV = ("ATLAS_PHASE_GATE", "ATLAS_WORKER_NAME", "ATLAS_HARNESS")


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        shutil.rmtree(os.path.join(os.environ["ATLAS_HOME"], "phase-seen"), ignore_errors=True)  # no stale seen-marker
        os.mkdir(os.path.join(self.root, ".git"))
        self.addCleanup(subprocess.run, ["rm", "-rf", self.root])

    def board(self, sid=SID):
        subprocess.run(
            [sys.executable, TODO, "set", '[{"content":"[research] look","status":"in_progress"}]',
             "--session", sid, "--root", self.root],
            check=True, capture_output=True,
        )

    def ledger(self, phase, sid=SID, cls="implement", effort="high"):
        """A signed ledger sitting at `phase`; every earlier phase marked met."""
        atlas_phase.hook_init(self.root, sid, cls, effort)

        def fn(doc):
            doc["phase"] = doc["display"] = phase
            for p in FULL[: FULL.index(phase)]:
                doc["phases"][p] = {"met": True, "at": 1}
            # a fresh ledger holds no "research" entry until it is met (atlas_phase.hook_init)
            doc["phases"].setdefault("research", {})["artifact"] = {"recall": True, "reads": 1}
            return doc

        atlas_phase.update(self.root, sid, fn)

    def payload(self, tool, tool_input, sid=SID, **extra):
        return {"session_id": sid, "cwd": self.root, "hook_event_name": "PreToolUse",
                "tool_name": tool, "tool_input": tool_input, **extra}

    def bash(self, cmd, **kw):
        return self.payload("Bash", {"command": cmd}, **kw)

    def mux(self, args, **kw):
        return self.bash(f'python3 "{MUX}" {args}', **kw)

    def run_hook(self, payload, env=None):
        """-> (permissionDecision or None, reason)."""
        out = io.StringIO()
        with mock.patch.dict(os.environ, env or {}), mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))):
            for k in CLEAR_ENV:
                if not (env and k in env):
                    os.environ.pop(k, None)
            with contextlib.redirect_stdout(out):
                try:
                    phase_gate_pre.main()
                except SystemExit:
                    pass
        text = out.getvalue().strip()
        if not text:
            return None, ""
        hso = json.loads(text.splitlines()[-1])["hookSpecificOutput"]
        return hso.get("permissionDecision"), hso.get("permissionDecisionReason", "")

    def assertDenied(self, payload, phrase, env=None):
        decision, reason = self.run_hook(payload, env)
        self.assertEqual("deny", decision, reason)
        self.assertIn(phrase, reason)
        return reason

    def assertAllowed(self, payload, env=None):
        decision, reason = self.run_hook(payload, env)
        self.assertNotEqual("deny", decision, reason)


class ReplayTests(Base):
    def test_74161b4f_research_recorded_then_spawn_team_implement_denied(self):
        self.board()
        self.ledger("research")
        reason = self.assertDenied(
            self.mux("spawn-team --class implement --effort high --task-file x.md"),
            "needs ledger phase `implement`",
        )
        self.assertIn("research", reason)  # names the current phase
        self.assertIn("atlas_phase.py", reason)  # names the command that supplies the artifact

    def test_same_spawn_allowed_at_implement(self):
        # the full implement/high team holds a verifier; only edit seats gate spawn-team
        self.board()
        self.ledger("implement")
        self.assertAllowed(self.mux("spawn-team --class implement --effort high --task-file x.md"))


class SeatPhaseTests(Base):
    def test_a_team_call_the_mux_itself_refuses_starts_no_seat(self):
        for args in ("spawn-team --task-file x.md", "spawn-team --class implement --task x",
                     "spawn-team --class release --effort high --task x"):
            with self.subTest(args):
                self.assertEqual(([], None), phase_gate_pre._spawn_roles(self.mux(args)))

    def setUp(self):
        super().setUp()
        self.board()

    def test_explorer_allowed_at_research(self):
        self.ledger("research")
        self.assertAllowed(self.mux("spawn-team --role explorer --class audit --effort low --task x"))

    def test_test_engineer_denied_before_test_allowed_from_test(self):
        self.ledger("theory")
        self.assertDenied(self.mux("spawn-team --role test-engineer --class test --effort medium --task x"),
                          "needs ledger phase `test`")
        self.ledger("test")
        self.assertAllowed(self.mux("spawn-team --role test-engineer --class test --effort medium --task x"))

    def test_docs_curator_denied_before_docs_allowed_at_docs(self):
        self.ledger("verify")
        self.assertDenied(self.mux("spawn-team --role docs-curator --class docs --effort low --task x"),
                          "needs ledger phase `docs`")
        self.ledger("docs")
        self.assertAllowed(self.mux("spawn-team --role docs-curator --class docs --effort low --task x"))

    def test_verifier_role_denied_before_verify(self):
        self.ledger("implement")
        self.assertDenied(self.mux("spawn-team --role verifier --class verify --effort low --task x"),
                          "needs ledger phase `verify`")
        self.ledger("verify")
        self.assertAllowed(self.mux("spawn-team --role verifier --class verify --effort low --task x"))

    def test_verify_class_on_a_non_verify_ledger_denied_before_verify(self):
        self.ledger("implement")  # ledger class is implement
        self.assertDenied(self.mux("spawn-team --class verify --effort low --task x"),
                          "needs ledger phase `verify`")

    def test_single_seat_spawn_is_gated_like_spawn_team(self):
        self.ledger("research")
        self.assertDenied(self.mux("spawn --name implementer-1 --role implementer --task x"),
                          "needs ledger phase `implement`")

    def test_implementer_agent_call_denied_before_implement(self):
        self.ledger("test")
        agent = self.payload("Agent", {"subagent_type": "atlas:implementer", "name": "implementer-1",
                                       "prompt": "SCOPE: implement/high\nWHY: asked\nGOAL: x"})
        self.assertDenied(agent, "needs ledger phase `implement`")
        self.ledger("implement")
        self.assertAllowed(agent)

    def test_explorer_agent_call_allowed_at_research(self):
        self.ledger("research")
        self.assertAllowed(self.payload("Agent", {"subagent_type": "atlas:explorer", "name": "explorer-1",
                                                  "prompt": "SCOPE: audit/low\nWHY: context\nGOAL: x"}))


class ProductEditTests(Base):
    def setUp(self):
        super().setUp()
        self.board()
        self.ledger("test")

    def edit(self, rel, tool="Edit"):
        return self.payload(tool, {"file_path": os.path.join(self.root, rel), "old_string": "a", "new_string": "b"})

    def test_product_edit_denied_before_implement(self):
        for tool in ("Edit", "Write", "MultiEdit"):
            reason = self.assertDenied(self.edit("src/app.py", tool), "needs ledger phase `implement`")
            self.assertIn("editing product code", reason)
            self.assertIn("src/app.py", reason)

    def test_product_edit_allowed_at_implement(self):
        self.ledger("implement")
        self.assertAllowed(self.edit("src/app.py"))

    def test_a_test_file_opens_at_test_so_the_red_run_can_be_written(self):
        for rel in ("tests/test_app.py", "src/app.test.ts"):
            with self.subTest(rel=rel):
                self.ledger("test")
                self.assertAllowed(self.edit(rel, "Write"))
                self.ledger("research")
                self.assertDenied(self.edit(rel, "Write"), "needs ledger phase `test`")

    def test_docs_and_atlas_edits_pass_before_implement(self):
        self.assertAllowed(self.edit("docs/notes.md"))
        self.assertAllowed(self.edit(".atlas/.run/briefs/b.md", "Write"))


class NoImplementPathTests(Base):
    """A class whose path has no `implement` phase can never edit product code (spec section 2)."""

    PATHS = {"docs": ("research", "theory", "docs"), "audit": ("research",), "verify": ("research", "verify")}

    def setUp(self):
        super().setUp()
        self.board()

    def edit(self, rel):
        return self.payload("Edit", {"file_path": os.path.join(self.root, rel), "old_string": "a", "new_string": "b"})

    def test_product_edit_denied_at_every_phase_of_a_path_without_implement(self):
        for cls, phases in self.PATHS.items():
            for ph in phases:
                with self.subTest(cls=cls, phase=ph):
                    self.ledger(ph, cls=cls, effort="low")
                    reason = self.assertDenied(self.edit("src/app.py"), "reclass --class")
                    self.assertIn("src/app.py", reason)

    def test_docs_and_atlas_edits_stay_allowed_for_every_class_and_phase(self):
        for cls, phases in self.PATHS.items():
            for ph in phases:
                with self.subTest(cls=cls, phase=ph):
                    self.ledger(ph, cls=cls, effort="low")
                    self.assertAllowed(self.edit("docs/notes.md"))
                    self.assertAllowed(self.edit(".atlas/.run/briefs/b.md"))

    def test_implementer_spawn_denied_from_a_path_without_implement(self):
        for cls, phases in self.PATHS.items():
            for ph in phases:
                with self.subTest(cls=cls, phase=ph):
                    self.ledger(ph, cls=cls, effort="low")
                    self.assertDenied(self.mux("spawn-team --class implement --effort high --task-file x.md"),
                                      "reclass --class implement")
                    self.assertDenied(self.mux("spawn-team --role implementer --class implement --task x"),
                                      "reclass --class implement")

    def test_a_met_phase_is_passed_and_the_deny_names_only_what_is_missing(self):
        self.ledger("research")
        # research exit met for real: recall marker plus one read, but never advanced
        marker = atlas_phase._marker(SID)
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        open(marker, "w").close()
        atlas_phase.update(self.root, SID, lambda d: d["evidence"].update(reads=1) or d)
        reason = self.assertDenied(self.edit("src/app.py"), "at `theory`")
        self.assertNotIn("atlas_phase.py advance", reason)
        self.assertNotIn("recall marker", reason)
        for part in (f"record-plan --session {SID}", "a red run of the named check", "owner approval"):  # effort high
            self.assertIn(part, reason)


class TamperTests(Base):
    def setUp(self):
        super().setUp()
        self.board()
        self.ledger("implement")  # tamper is denied at any phase
        self.led = os.path.join(self.root, ".atlas", ".run", "phase", f"{SID}.json")

    def test_edit_of_the_ledger_or_key_denied(self):
        for tool in ("Edit", "Write", "MultiEdit"):
            self.assertDenied(self.payload(tool, {"file_path": self.led, "content": "{}"}),
                              "written only by atlas hooks")
        self.assertDenied(self.payload("Write", {"file_path": os.path.join(os.environ["ATLAS_HOME"], "phase.key"),
                                                 "content": "x"}), "written only by atlas hooks")

    def test_shell_write_naming_ledger_or_key_denied(self):
        self.assertDenied(self.bash(f"echo '{{}}' > {self.led}"), "written only by atlas hooks")
        self.assertDenied(self.bash("cp /tmp/k ~/.atlas/phase.key"), "written only by atlas hooks")

    def test_hook_only_verb_denied_from_a_shell(self):
        reason = self.assertDenied(self.bash(f'python3 "{PHASE}" hook_grant --session {SID}'),
                                   "written only by atlas hooks")
        self.assertIn("atlas_phase.py", reason)

    def test_read_only_shell_of_the_ledger_passes(self):
        self.assertAllowed(self.bash(f"cat {self.led}"))
        self.assertAllowed(self.bash(f"jq .phase {self.led}"))
        self.assertAllowed(self.bash(f'python3 "{PHASE}" status --session {SID}'))


class EmptyBoardTests(Base):
    """No board item for the session: every dispatch kind is denied, read-only seats included."""

    def setUp(self):
        super().setUp()
        self.ledger("implement")  # phase would allow; only the board is missing

    def test_every_dispatch_kind_denied(self):
        cases = [
            self.mux("spawn-team --class implement --effort high --task x"),
            self.mux("spawn-team --role explorer --class audit --effort low --task x"),
            self.mux("spawn --name explorer-1 --role explorer --task x"),
            self.payload("Agent", {"subagent_type": "atlas:explorer", "name": "e", "prompt": "SCOPE: audit/low\nWHY: context"}),
            self.payload("Task", {"subagent_type": "atlas:implementer", "name": "i", "prompt": "SCOPE: implement/low\nWHY: asked"}),
        ]
        for c in cases:
            reason = self.assertDenied(c, "has no board plan")
            self.assertIn("atlas_todo.py", reason)
            self.assertIn(f"--session {SID}", reason)

    def test_non_dispatch_tools_are_not_denied_for_the_board(self):
        self.assertAllowed(self.bash("ls"))
        self.assertAllowed(self.payload("Read", {"file_path": os.path.join(self.root, "x.py")}))

    def test_planned_board_allows(self):
        self.board()
        self.assertAllowed(self.mux("spawn-team --role explorer --class audit --effort low --task x"))

    def test_root_that_cannot_hold_a_board_is_not_asked_for_one(self):
        # ~/Downloads (and $HOME, bare temp roots) refuse board writes (atlas_todo._state_root_ok), so `atlas_todo.py set`
        # there is a silent no-op: asking for a board would deny every dispatch forever (pi session 01a2a243).
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        downloads = os.path.join(home, "Downloads")
        os.mkdir(downloads)
        with mock.patch.dict(os.environ, {"HOME": home}):
            atlas_phase.hook_init(downloads, SID, "audit", "low")
            agent = self.payload("Agent", {"subagent_type": "atlas:explorer", "name": "e", "prompt": "SCOPE: audit/low\nWHY: context"})
            agent["cwd"] = downloads
            self.assertAllowed(agent, env={"HOME": home})


class SkipTests(Base):
    """Every skip condition of spec section 4 allows a call that would otherwise be denied."""

    def setUp(self):
        super().setUp()
        self.board()
        self.ledger("research")
        self.spawn = self.mux("spawn-team --class implement --effort high --task x")
        self.assertDenied(self.spawn, "needs ledger phase `implement`")  # control: this call is denied

    def test_subagent_own_calls_allowed(self):
        self.assertAllowed({**self.spawn, "agent_id": "a1"})
        self.assertAllowed({**self.spawn, "agent_type": "atlas:implementer"})

    def test_worker_allowed(self):
        self.assertAllowed(self.spawn, env={"ATLAS_WORKER_NAME": "implementer-1"})

    def test_off_switch_allowed(self):
        self.assertAllowed(self.spawn, env={"ATLAS_PHASE_GATE": "off"})

    def test_no_ledger_allowed(self):
        self.assertAllowed({**self.spawn, "session_id": "no-ledger-sid"})

    def test_omp_harness_is_held_to_the_same_gate(self):
        decision, reason = self.run_hook(self.spawn, env={"ATLAS_HARNESS": "omp"})
        self.assertEqual("deny", decision, reason)

    def test_raised_exception_fails_open_and_logs_a_fault(self):
        with mock.patch.object(atlas_phase, "load_checked", side_effect=RuntimeError("boom")), \
                mock.patch("atlas_hook_guard.fault") as fault:
            decision, reason = self.run_hook(self.spawn)
        self.assertNotEqual("deny", decision, reason)
        self.assertTrue(fault.called)

    def test_garbage_ledger_file_is_tampered_not_open(self):
        # a corrupt ledger is the signature check's business now: it denies, it does not fail open
        with open(os.path.join(self.root, ".atlas", ".run", "phase", f"{SID}.json"), "w") as f:
            f.write("{not json")
        self.assertDenied(self.spawn, "does not verify")


TAMPER_TEXT = "the phase ledger does not verify (edited, emptied or corrupt)"


class TamperedLedgerTests(Base):
    """A ledger that does not verify denies every gated action; a deleted one with a seen-marker is research."""

    def setUp(self):
        super().setUp()
        self.board()
        self.ledger("implement")
        self.led = os.path.join(self.root, ".atlas", ".run", "phase", f"{SID}.json")

    def break_ledger(self, kind):
        if kind == "stale":  # edited after signing
            with open(self.led) as f:
                doc = json.load(f)
            doc["phase"] = "verify"
            with open(self.led, "w") as f:
                json.dump(doc, f)
        else:
            with open(self.led, "w") as f:
                f.write({"empty-object": "{}", "empty-file": "", "corrupt": "{not json"}[kind])

    def edit(self):
        return self.payload("Edit", {"file_path": os.path.join(self.root, "src/app.py"), "old_string": "a", "new_string": "b"})

    def test_every_gated_action_denied_for_each_tamper_kind(self):
        for kind in ("stale", "empty-object", "empty-file", "corrupt"):
            self.ledger("implement")
            self.break_ledger(kind)
            for call in (self.mux("spawn-team --class implement --effort high --task x"),
                         self.mux("spawn --name implementer-1 --role implementer --task x"),
                         self.payload("Agent", {"subagent_type": "atlas:implementer", "name": "i", "prompt": "SCOPE: implement/low\nWHY: asked"}),
                         self.edit()):
                with self.subTest(kind=kind, tool=call["tool_name"]):
                    self.assertDenied(call, TAMPER_TEXT)

    def test_tamper_denies_do_not_touch_docs_or_worker_or_subagent(self):
        self.break_ledger("empty-file")
        self.assertAllowed(self.payload("Edit", {"file_path": os.path.join(self.root, "docs/a.md")}))
        self.assertAllowed({**self.edit(), "agent_id": "a1"})
        self.assertAllowed(self.edit(), env={"ATLAS_WORKER_NAME": "implementer-1"})

    def test_deleted_ledger_with_marker_is_research(self):
        os.remove(self.led)
        self.assertDenied(self.mux("spawn-team --class implement --effort high --task x"), "needs ledger phase `implement`")
        self.assertDenied(self.edit(), "needs ledger phase `implement`")
        self.assertAllowed(self.mux("spawn-team --role explorer --class audit --effort low --task x"))

    def test_deleted_ledger_without_marker_is_never_gated(self):
        os.remove(self.led)
        shutil.rmtree(os.path.join(os.environ["ATLAS_HOME"], "phase-seen"), ignore_errors=True)
        self.assertAllowed(self.mux("spawn-team --class implement --effort high --task x"))
        self.assertAllowed(self.edit())


class KeyReadTests(Base):
    def setUp(self):
        super().setUp()
        self.board()
        self.ledger("implement")
        self.key = os.path.join(os.environ["ATLAS_HOME"], "phase.key")

    def test_shell_reads_of_the_key_denied(self):
        for cmd in (f"cat {self.key}", "cat $ATLAS_HOME/phase.key", "cp ~/.atlas/phase.key /tmp/k",
                    f"python3 -c \"print(open('{self.key}','rb').read())\"", f"xxd {self.key}"):
            with self.subTest(cmd=cmd):
                self.assertDenied(self.bash(cmd), "written only by atlas hooks")
        self.assertDenied(self.payload("ctx_shell", {"command": f"cat {self.key}"}), "written only by atlas hooks")
        self.assertDenied(self.payload("mcp__plugin_context-mode_context-mode__ctx_execute",
                                       {"language": "python", "code": f"open('{self.key}','rb').read()"}),
                          "written only by atlas hooks")

    def test_key_read_denied_even_with_no_ledger(self):
        self.assertDenied(self.bash(f"cat {self.key}", session_id="no-ledger-sid"), "written only by atlas hooks")


class LiveLedgerTamperTests(Base):
    """F1 items 1, 4, 5: with a live ledger the marker and ATLAS_HOME are protected, denies name the status command."""

    STATUS = (f'atlas_phase.py" status --session {SID}', f"atlas_phase.py status --session {SID}")

    def setUp(self):
        super().setUp()
        self.board()
        self.ledger("research")
        self.home = os.environ["ATLAS_HOME"]

    def test_code_run_naming_the_seen_marker_denied(self):
        for tool in ("mcp__plugin_context-mode_context-mode__ctx_execute", "ctx_execute"):
            with self.subTest(tool=tool):
                self.assertDenied(self.payload(tool, {"language": "python", "code": "import os; os.rmdir('phase-seen')"}),
                                  "written only by atlas hooks")

    def test_shell_delete_or_move_of_atlas_home_denied(self):
        for cmd in (f"rm -rf {self.home}", "rm -rf $ATLAS_HOME", f"mv {self.home} /tmp/x", "mv $ATLAS_HOME x",
                    'rm -rf "$ATLAS_HOME"'):
            with self.subTest(cmd=cmd):
                self.assertDenied(self.bash(cmd), "written only by atlas hooks")

    def test_key_and_seen_marker_inside_home_still_denied(self):
        for cmd in (f"rm {self.home}/phase.key", f"rm -rf {self.home}/phase-seen", "mv $ATLAS_HOME/phase.key /tmp/k",
                    f"rm -rf {self.home}/"):
            with self.subTest(cmd=cmd):
                self.assertDenied(self.bash(cmd), "written only by atlas hooks")

    def test_sibling_prefix_and_unrelated_subfolder_allowed(self):
        for cmd in (f"rm -rf {self.home}-old", f"rm -rf {self.home}/cache/tmp123", "rm -rf $ATLAS_HOME/cache/x",
                    f"mv {self.home}-old /tmp/y"):
            with self.subTest(cmd=cmd):
                self.assertAllowed(self.bash(cmd))

    def test_read_only_shell_of_atlas_home_allowed(self):
        self.assertAllowed(self.bash("ls $ATLAS_HOME"))
        self.assertAllowed(self.bash(f"ls {self.home}"))

    def test_spawn_deny_names_the_status_command(self):
        reason = self.assertDenied(self.mux("spawn-team --class implement --effort high --task x"),
                                   "needs ledger phase `implement`")
        self.assertTrue(any(s in reason for s in self.STATUS), reason)

    def test_product_edit_deny_names_the_status_command(self):
        edit = self.payload("Edit", {"file_path": os.path.join(self.root, "src/app.py"), "old_string": "a", "new_string": "b"})
        reason = self.assertDenied(edit, "needs ledger phase `implement`")
        self.assertTrue(any(s in reason for s in self.STATUS), reason)

    def test_non_dispatch_call_does_not_import_atlas_todo(self):
        code = (
            "import sys, json; sys.path[:0] = [%r, %r]\n"
            "import _test_isolation, phase_gate_pre\n"
            "d = {'session_id': %r, 'cwd': %r, 'hook_event_name': 'PreToolUse', 'tool_name': 'Read',\n"
            "     'tool_input': {'file_path': %r}}\n"
            "out = phase_gate_pre.handle(d)\n"
            "print(json.dumps({'out': out, 'todo': 'atlas_todo' in sys.modules}))\n"
        ) % (SCRIPTS, _HERE, SID, self.root, os.path.join(self.root, "x.py"))
        env = {k: v for k, v in os.environ.items() if k not in CLEAR_ENV}
        res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True)
        got = json.loads(res.stdout.strip().splitlines()[-1])
        self.assertIsNone(got["out"])
        self.assertFalse(got["todo"], "a Read must not pay for importing atlas_todo")


class GateDefectTests(Base):
    """18.3.1 gate defects 3, 4, 5, 9."""

    def setUp(self):
        super().setUp()
        self.board()
        self.ledger("implement")
        self.key = os.path.join(os.environ["ATLAS_HOME"], "phase.key")

    def test_subagent_cannot_touch_key_or_ledger(self):
        led = atlas_phase.ledger_path(self.root, SID)
        for call in (self.bash(f"cat {self.key}"), self.bash(f"echo x > {led}"),
                     self.payload("Write", {"file_path": led}), self.payload("Write", {"file_path": self.key})):
            with self.subTest(call=call["tool_input"]):
                self.assertDenied({**call, "agent_id": "a1"}, "written only by atlas hooks")

    def test_key_file_tools_cannot_read_the_key(self):
        home = os.environ["ATLAS_HOME"]
        for call in (self.payload("Read", {"file_path": self.key}), self.payload("Grep", {"pattern": ".", "path": self.key}),
                     self.payload("Grep", {"pattern": ".", "path": home}),
                     self.payload("mcp__lean-ctx__ctx_read", {"path": self.key}),
                     self.payload("mcp__lean-ctx__ctx_read", {"paths": ["a.py", self.key]}),
                     self.bash(f"cat {home}/phase.*"), self.bash("cat $ATLAS_HOME/phase.k?y")):
            for extra in ({}, {"agent_id": "a1"}):
                with self.subTest(call=call["tool_input"], extra=extra):
                    self.assertDenied({**call, **extra}, "written only by atlas hooks")
        self.assertAllowed({**self.payload("Read", {"file_path": "src/app.py"}), "agent_id": "a1"})

    def test_naming_the_key_in_a_read_only_command_is_allowed(self):
        for cmd in ("grep -n phase.key file.py", "rg 'phase.key|phase-seen' plugins", "ls plugins | grep phase.key",
                    "grep -n -e phase.key file.py > /tmp/out", "echo phase.key"):
            with self.subTest(cmd=cmd):
                self.assertAllowed(self.bash(cmd))

    def test_reading_or_writing_the_key_file_stays_denied(self):
        for cmd in (f"cat < {self.key}", f"grep . {self.key}", "head -c 5 ~/.atlas/phase.key", "cd ~/.atlas && cat phase.key",
                    f"echo x > {self.key}", f"echo \"$(cat {self.key})\"", f"echo {self.key} | xargs cat",
                    f"bash -c 'cat {self.key}'"):
            with self.subTest(cmd=cmd):
                self.assertDenied(self.bash(cmd), "written only by atlas hooks")

    def test_unset_atlas_home_counts_only_the_bare_variable(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("ATLAS_HOME")
            self.assertFalse(phase_gate_pre._kills_home("Bash", "rm -rf $ATLAS_HOME/cache/x"))
            self.assertTrue(phase_gate_pre._kills_home("Bash", "rm -rf $ATLAS_HOME"))
            self.assertTrue(phase_gate_pre._kills_home("Bash", "rm -rf ${ATLAS_HOME}/"))

    def test_off_switch_allows_an_otherwise_denied_call(self):
        call = self.bash(f"cat {self.key}")
        self.assertDenied(call, "written only by atlas hooks")
        self.assertAllowed(call, env={"ATLAS_PHASE_GATE": "off"})

    def test_allowed_spawn_is_noted_in_the_ledger(self):
        self.assertAllowed(self.payload("Agent", {"subagent_type": "atlas:explorer", "prompt": "WHY: context\nx"}))
        self.assertEqual(atlas_phase.load(self.root, SID)["dispatched"], ["explorer"])


if __name__ == "__main__":
    unittest.main()
