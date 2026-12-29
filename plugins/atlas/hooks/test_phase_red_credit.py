"""Real red runs that went uncredited (session 1c1bc855), high-effort approval, `swift test list`."""
import json
import os
import time
import unittest
from pathlib import Path
from unittest import mock


from test_phase_capture import CMD, FAIL_TEXT, SID, Base, atlas_phase, ed, phase_gate
import _test_isolation  # noqa: F401  (redirects ~/.atlas to a tempdir; path set above)
import gate_rerun
import gate_test_credit
import phase_gate_pre


_GATES = mock.patch.dict(os.environ, {"ATLAS_GATES": "always"})


def setUpModule():
    _GATES.start()  # the fixtures live in a temp directory, where no gate arms by design


def tearDownModule():
    _GATES.stop()


class RedCredit(Base):
    def red_after(self, command, error=FAIL_TEXT):
        self.make_ledger("test")
        self.run_failure(command=command, error=error)
        return self.red()

    def test_lean_ctx_rewrite_of_the_named_check_is_credited(self):
        # transcript 1c1bc855:1142: a PreToolUse hook turned the command into `lean-ctx -c '<cmd>'`
        self.assertIsNotNone(self.red_after("/opt/homebrew/bin/lean-ctx -c '%s'" % CMD))

    def test_cd_env_and_redirect_are_the_same_command(self):
        for cmd in ("cd . && " + CMD, "cd %s && " % self.root + CMD, "CI=1 " + CMD, CMD + " > out.log 2>&1"):
            self.assertIsNotNone(self.red_after(cmd), cmd)

    def test_status_hiding_and_outside_root_are_refused(self):
        for cmd in (CMD + " || true", CMD + "; true", CMD + " | cat", "cd / && " + CMD,
                    "cd missing && " + CMD, "lean-ctx -c '%s' || true" % CMD):
            self.assertIsNone(self.red_after(cmd), cmd)

    def test_collection_error_without_counts_is_red_but_unrun_is_not(self):
        self.assertIsNotNone(self.red_after(CMD, "Exit code 2\nImportError while importing test module"))
        atlas_phase.update(self.root, SID, lambda d: d["check"].update(red=None))
        for err in ("Exit code 127\nsh: pytest: command not found", "Exit code 1\nNo module named pytest",
                    "Exit code 124\n", "Permission to use Bash has been denied"):
            self.assertIsNone(self.red_after(CMD, err), err)
        self.make_ledger("test")
        self.run_failure(error="Exit code 127\nsh: pytest: command not found")
        self.assertIn("127", atlas_phase._missing(self.root, self.ledger())[1], "advance must say why")


    def test_another_directory_is_not_the_named_check(self):
        os.makedirs(os.path.join(self.root, "sub"))
        self.assertIsNone(self.red_after("cd sub && " + CMD))

    def test_named_cd_must_be_repeated(self):
        os.makedirs(os.path.join(self.root, "sub"))
        for run, credited in ((CMD, False), ("cd sub && " + CMD, True), ("cd ./sub/ && " + CMD, True)):
            self.make_ledger("test")
            atlas_phase.update(self.root, SID, lambda d: d["check"].update(cmd="cd sub && " + CMD))
            self.run_failure(command=run)
            self.assertEqual(self.red() is not None, credited, run)

    def test_usage_error_is_not_a_red(self):
        for err in ("Exit code 4\nERROR: file or directory not found: x/test_a.py\n\nno tests ran in 0.00s",
                    "Exit code 4\nERROR: usage: pytest [options]\npytest: error: unrecognized arguments: --bogus",
                    "Exit code 4\nERROR: not found: /p/x/test_a.py::T::t\n(no match)\n\nno tests ran in 0.00s",
                    "Exit code 5\nno tests ran in 0.00s", "Exit code 4\n"):
            self.assertIsNone(self.red_after(CMD, err), err)

    def test_collection_error_of_the_test_is_a_red(self):
        for code, extra in ((2, "Interrupted: 1 error during collection\n"), (4, "")):
            err = "Exit code %d\nERROR x/test_a.py\n%s1 error in 0.01s" % (code, extra)
            self.assertIsNotNone(self.red_after(CMD, err), err)

    def test_runner_changing_env_is_another_command(self):
        for env in ("PYTEST_ADDOPTS=--bogus ", "PYTEST_ADDOPTS=-kfoo CI=1 ", "NODE_OPTIONS=x ", "PYTHONPATH=sub "):
            self.assertIsNone(self.red_after(env + CMD), env)


class TranscriptRed(Base):
    def transcript(self, *runs, name=SID):
        path = os.path.join(self.tmp.name, name + ".jsonl")
        with open(path, "w") as f:
            for i, (cmd, is_error, text, age) in enumerate(runs):
                ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age))
                f.write(json.dumps({"type": "assistant", "timestamp": ts, "message": {"content": [
                    {"type": "tool_use", "id": "t%d" % i, "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
                f.write(json.dumps({"type": "user", "timestamp": ts, "message": {"content": [
                    {"type": "tool_result", "tool_use_id": "t%d" % i, "is_error": is_error, "content": text}]}}) + "\n")
        return path

    def advance_call(self, path):
        self.make_ledger("test")
        ed.run_event("PreToolUse", self.event("PreToolUse", command="python3 s/atlas_phase.py advance --session " + SID,
                                              transcript_path=path))
        return self.red()

    def test_earlier_failing_run_is_credited_at_advance(self):
        red = self.advance_call(self.transcript((CMD, True, FAIL_TEXT, 0)))
        self.assertEqual((red or {}).get("tool_use_id"), "t0")

    def later_run(self, tool, inp, text, is_error=False):
        path = self.transcript((CMD, True, FAIL_TEXT, 5))
        with open(path, "a") as f:
            f.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "m1", "name": tool, "input": inp}]}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "m1", "is_error": is_error, "content": text}]}}) + "\n")
        return self.advance_call(path)

    def test_later_green_through_an_mcp_shell_makes_the_bash_red_stale(self):
        for tool, inp in (("mcp__lean-ctx__ctx_shell", {"command": CMD}),
                          ("mcp__plugin_context-mode_context-mode__ctx_execute", {"language": "shell", "code": CMD}),
                          ("mcp__plugin_context-mode_context-mode__ctx_batch_execute", {"commands": [CMD]})):
            self.assertIsNone(self.later_run(tool, inp, "=== 1 passed in 0.1s ==="), tool)

    def test_later_failing_mcp_run_keeps_the_bash_red(self):
        red = self.later_run("mcp__lean-ctx__ctx_shell", {"command": CMD}, "=== 1 failed in 0.1s ===\n[exit:1]")
        self.assertEqual((red or {}).get("tool_use_id"), "t0")

    def test_newer_run_of_the_check_in_any_shape_drops_the_red(self):
        passed = "=== 1 passed in 0.1s ==="
        for tool, inp, text in (
                ("Bash", {"command": CMD + " 2>&1 | tail -20"}, passed),
                ("Bash", {"command": CMD + " | tail -5"}, passed),
                ("Bash", {"command": CMD + " -v"}, passed),
                ("Bash", {"command": CMD + "; echo done"}, passed),
                ("Bash", {"command": CMD + " | tail -5"}, "=== 1 failed in 0.1s ==="),
                ("mcp__lean-ctx__shell", {"command": CMD}, passed),
                ("mcp__lean-ctx__shell", {"command": CMD + " | tail -5"}, passed),
                ("mcp__plugin_context-mode_context-mode__ctx_batch_execute",
                 {"commands": [CMD, "echo x"]}, "=== 1 failed in 0.1s ===")):
            self.assertIsNone(self.later_run(tool, inp, text), (tool, inp))
            self.assertIn("run the check again", atlas_phase._missing(self.root, self.ledger())[1], inp)

    def test_naming_the_check_after_the_red_keeps_it(self):
        cmd = "python3 s/atlas_phase.py name-check --cmd '%s' --session %s" % (CMD, SID)
        self.assertEqual((self.later_run("Bash", {"command": cmd}, "ok") or {}).get("tool_use_id"), "t0")

    def test_not_credited(self):
        later_green = self.transcript((CMD, True, FAIL_TEXT, 5), (CMD, False, "1 passed", 0))
        self.assertIsNone(self.advance_call(later_green), "a later green makes the red stale")
        self.assertIsNone(self.advance_call(self.transcript(("echo x", True, FAIL_TEXT, 0))))
        self.assertIsNone(self.advance_call(self.transcript((CMD, True, FAIL_TEXT, 0), name="other")))
        old = self.transcript((CMD, True, FAIL_TEXT, 60))
        os.makedirs(os.path.join(self.root, "x"))
        open(os.path.join(self.root, "x", "test_a.py"), "w").close()
        self.assertIsNone(self.advance_call(old), "older than the last test-file edit")


class ReasonAfterTheRun(Base):
    """2026-12-29: with a real model the reason named with the plan rarely fits the failure that comes. Once the ledger
    stood at `validate`, a newer failing run was ignored, a renamed check could never fail again, and only the first five
    failing tests were looked at, so finished fixes never reached the code (docs/audits/2026-12-29_duet-habits)."""

    NEWER = "Exit code 1\nFAILED t/test_b.py::test_sum - AssertionError: assert 4825 == 6075\n1 failed in 0.1s"

    def at_validate(self, regex="something else"):
        self.make_ledger("test")
        atlas_phase.update(self.root, SID, lambda d: d["phases"].setdefault("validate", {}).update(artifact={"reason_regex": regex}))
        out = self.run_failure()
        self.assertIsNotNone(self.red())
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="validate"))
        return out

    def validate(self, regex):
        import types

        atlas_phase._cmd_validate(types.SimpleNamespace(root=self.root, session=SID, reason_regex=regex))

    def test_a_newer_failing_run_is_the_one_the_reason_is_judged_on(self):
        self.at_validate()
        with self.assertRaises(atlas_phase.PhaseError):
            self.validate("4825 == 6075")
        self.run_failure(error=self.NEWER, tuid="toolu_newer")
        self.validate("4825 == 6075")

    def test_a_check_renamed_at_validate_can_fail_again(self):
        self.at_validate()
        atlas_phase.update(self.root, SID, lambda d: d["check"].update(red=None))  # what name-check does for a new command
        self.assertIn("a red run of the named check", atlas_phase._missing(self.root, self.ledger())[0])
        self.run_failure(error=self.NEWER, tuid="toolu_renamed")
        self.assertIsNotNone(self.red())

    def test_an_accepted_reason_does_not_cover_another_failure(self):
        self.at_validate()
        self.run_failure(error=self.NEWER, tuid="toolu_newer")
        self.validate("4825 == 6075")
        self.assertIsNone(atlas_phase._missing(self.root, self.ledger()))
        self.run_failure(error=self.NEWER.replace("AssertionError: assert 4825 == 6075", "KeyError: 'week'"), tuid="toolu_third")
        self.assertIn("a validate reason", atlas_phase._missing(self.root, self.ledger())[0])

    def test_an_accepted_reason_does_not_cover_a_renamed_check(self):
        self.at_validate()
        self.run_failure(error=self.NEWER, tuid="toolu_newer")
        self.validate("4825 == 6075")
        atlas_phase.update(self.root, SID, lambda d: d["check"].update(red=None))
        self.assertIn("a red run of the named check", atlas_phase._missing(self.root, self.ledger())[0])
        self.assertEqual(atlas_phase.settle(self.root, SID, "implement")["phase"], "validate")

    def test_a_passing_or_unrelated_run_at_validate_changes_nothing(self):
        self.at_validate()
        before = self.red()
        self.run_failure(command="python3 -m pytest -q other", error=self.NEWER, tuid="toolu_other")
        self.assertEqual(self.red(), before)

    def test_every_failing_test_can_be_the_reason(self):
        self.make_ledger("test")
        rows = "".join("FAILED t/test_a.py::test_%d - AssertionError: assert %d == 0\n" % (i, i) for i in range(1, 41))
        self.run_failure(error="Exit code 1\n" + rows + "40 failed in 0.1s")
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="validate"))
        self.validate("test_33")
        with self.assertRaises(atlas_phase.PhaseError):
            self.validate("40 failed")  # a count is still no reason

    def test_a_refused_reason_shows_the_failure(self):
        self.at_validate()
        self.run_failure(error=self.NEWER, tuid="toolu_newer")
        with self.assertRaises(atlas_phase.PhaseError) as e:
            self.validate("no such text")
        self.assertIn("assert 4825 == 6075", str(e.exception))

    def test_the_lead_hears_at_once_that_the_reason_does_not_fit(self):
        said = self.at_validate()
        self.assertIn("record-validate", str(said))
        self.make_ledger("test")
        atlas_phase.update(self.root, SID, lambda d: d["phases"].setdefault("validate", {}).update(artifact={"reason_regex": "AssertionError"}))
        self.assertNotIn("record-validate", str(self.run_failure()))


class HighEffort(Base):
    def dispatch(self, tool, inp):
        atlas_phase.hook_init(self.root, SID)
        roles = phase_gate_pre._effort_is_high({"tool_name": tool, "tool_input": inp})
        return roles

    def test_high_is_read_from_the_real_call(self):
        self.assertTrue(self.dispatch("Agent", {"subagent_type": "atlas:planner", "prompt": "SCOPE: audit/high\nWHY: asked\nx"}))
        self.assertTrue(self.dispatch("Bash", {"command": "python3 atlas_mux.py spawn-team --class fix --effort high"}))
        self.assertFalse(self.dispatch("Bash", {"command": "python3 atlas_mux.py spawn-team --class fix --effort medium"}))
        self.assertFalse(self.dispatch("Bash", {"command": "echo 'SCOPE: fix/high'"}))

    def test_earlier_go_ahead_does_not_count_later_one_does(self):
        self.make_ledger("test", red={"seq": 1})
        phase_gate.on_user_prompt(self.prompt_data("go ahead"), "go ahead")
        atlas_phase.hook_raise_high(self.root, SID)
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="validate"))
        self.assertEqual(atlas_phase._missing(self.root, self.ledger())[0], "owner approval")
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="test"))
        phase_gate.on_user_prompt(self.prompt_data("go ahead"), "go ahead")
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="validate"))
        self.assertIsNone(atlas_phase._missing(self.root, self.ledger()), "asked at most once")


class HighDispatch(Base):
    HIGH = {"subagent_type": "atlas:implementer", "prompt": "SCOPE: implement/high\nWHY: asked\nx"}
    TEAM = {"command": "python3 atlas_mux.py spawn-team --class implement --effort high"}

    def setUp(self):
        super().setUp()
        p = mock.patch.object(phase_gate_pre, "_empty_board", return_value=None)
        p.start()
        self.addCleanup(p.stop)

    def call(self, tool="Agent", inp=None):
        out = phase_gate_pre.handle({"session_id": SID, "cwd": self.root, "tool_name": tool,
                                     "tool_input": inp or self.HIGH})
        return json.dumps(out) if out else ""

    def go(self):
        phase_gate.on_user_prompt(self.prompt_data("go ahead"), "go ahead")

    def test_denied_high_spawn_is_recorded_and_the_owner_asked_once(self):
        self.make_ledger("theory", red={"seq": 1})
        self.assertIn("needs ledger phase", self.call("Bash", self.TEAM))
        self.assertEqual(self.ledger()["effort"], "high")
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="validate"))
        self.assertEqual(atlas_phase._missing(self.root, self.ledger())[0], "owner approval")
        self.go()
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="implement"))
        self.assertEqual(self.call(), "")

    def test_high_after_validate_passed_needs_one_go_ahead(self):
        self.make_ledger("test")
        self.go()  # given before anyone said high: does not count
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="implement"))
        self.assertIn("owner", self.call())
        self.assertIn("owner", self.call("Bash", self.TEAM))
        self.go()
        self.assertEqual(self.call(), "")
        self.assertEqual(self.call("Bash", self.TEAM), "")

    def test_reclass_to_high_after_validate_still_asks(self):
        self.make_ledger("implement")
        with mock.patch("sys.stdout"):
            atlas_phase.main(["reclass", "--root", self.root, "--session", SID, "--class", "implement",
                              "--effort", "high"])
        self.assertIn("owner", self.call())
        self.go()
        self.assertEqual(self.call(), "")

    def test_approved_or_not_high_is_not_asked(self):
        self.make_ledger("implement")
        self.assertEqual(self.call(inp={**self.HIGH, "prompt": "SCOPE: implement/medium"}), "")
        atlas_phase.hook_grant(self.root, SID, "approve", "validate", "x")
        self.assertEqual(self.call(), "")


class ListLocals(unittest.TestCase):
    def test_pytest_show_locals_is_a_test_run(self):
        self.assertIsNotNone(gate_rerun.normalize("pytest -l", Path(os.getcwd())))


class SwiftList(unittest.TestCase):
    def test_list_is_not_a_test_run(self):
        self.assertFalse(gate_test_credit._runs_tests('{"command": "swift test list"}'))
        self.assertTrue(gate_test_credit._runs_tests('{"command": "swift test --filter A"}'))
        self.assertTrue(gate_test_credit._runs_tests('{"command": "swift test list && pytest"}'))


if __name__ == "__main__":
    unittest.main()
