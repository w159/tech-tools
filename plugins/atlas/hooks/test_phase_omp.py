"""The phase gate on omp: the payloads omp/phase-bridge.ts sends, run through phase_gate.main as omp runs it, and
omp's own session file as the transcript. The bridge itself is tested in omp/phase-bridge.test.ts."""

import contextlib
import io
import json
import os
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_phase  # noqa: E402
import phase_gate  # noqa: E402
import prompt_optimizer_core  # noqa: E402
import test_phase_capture as cc  # noqa: E402  (the Claude Code fixtures: same ledger, same named check)

setUpModule, tearDownModule = cc.setUpModule, cc.tearDownModule


class OmpBase(cc.Base):
    def setUp(self):
        super().setUp()
        os.environ["ATLAS_HARNESS"] = "omp"

    def send(self, name, **fields):
        """One bridged hook run: the payload on stdin, the parsed stdout back."""
        data = {"hook_event_name": name, "session_id": cc.SID, "cwd": self.root, **fields}
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(data))), contextlib.redirect_stdout(out):
            self.assertEqual(phase_gate.main(), 0)
        return json.loads(out.getvalue()) if out.getvalue().strip() else None

    def bash(self, command=cc.CMD, failed=None, tuid="call_1", **args):
        call = {"tool_name": "Bash", "tool_input": {"command": command, **args}, "tool_use_id": tuid}
        if failed:
            return self.send("PostToolUseFailure", error=failed, **call)
        return self.send("PostToolUse", tool_response=cc.PASS_TEXT, **call)


class OmpEventTests(OmpBase):
    def test_owner_message_opens_the_ledger_and_a_go_ahead_grants(self):
        self.send("UserPromptSubmit", prompt="fix the bug")
        self.assertEqual(self.ledger()["phase"], "research")
        self.assertEqual(self.ledger()["grants"], [])
        self.send("UserPromptSubmit", prompt="yes, go ahead")
        self.assertTrue(self.ledger()["grants"])

    def test_the_prompt_hook_leaves_omps_own_prompts_to_the_bridge(self):
        """omp also runs prompt_optimizer.py for prompts it wrote itself; one of them reads as a go-ahead."""
        text = "Continue the autoresearch loop now."
        self.assertTrue(phase_gate.is_go_ahead(text))
        payload = json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": cc.SID, "cwd": self.root, "prompt": text})
        for harness, calls in (("omp", 0), ("", 1)):
            with self.subTest(harness=harness), mock.patch.dict(os.environ, {"ATLAS_HARNESS": harness}), \
                    mock.patch.object(sys, "stdin", io.StringIO(payload)), contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(phase_gate, "on_user_prompt", return_value=None) as seen:
                prompt_optimizer_core.main()
            self.assertEqual(seen.call_count, calls)

    def test_an_early_edit_is_refused_and_an_edit_in_implement_is_not(self):
        edit = {"tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.root, "calc.py")}}
        self.make_ledger("theory")
        out = self.send("PreToolUse", **edit)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.make_ledger("implement")
        self.assertIsNone(self.send("PreToolUse", **edit))

    def test_red_then_green(self):
        self.make_ledger("test")
        self.bash()  # a pass in `test` is never a red
        self.assertIsNone(self.red())
        self.bash(failed=cc.FAIL_TEXT, tuid="call_2")
        self.assertEqual((self.red()["exit"], self.red()["tool_use_id"]), (1, "call_2"))
        atlas_phase.update(self.root, cc.SID, lambda d: d.update(phase="implement") or d)
        self.bash(failed=cc.FAIL_TEXT, tuid="call_3")
        self.assertIsNone(self.green())
        self.bash(tuid="call_4")
        self.assertEqual(self.green()["tool_use_id"], "call_4")

    def test_a_timeout_or_cancelled_run_is_not_a_red(self):
        self.make_ledger("test")
        self.bash(failed="Command timed out\n=== 1 failed in 0.1s ===")
        self.bash(failed="[cancelled]")
        self.assertIsNone(self.red())

    def test_omps_cwd_and_env_arguments_are_part_of_the_command(self):
        os.makedirs(os.path.join(self.root, "sub"))
        for args, counts in (({"cwd": "sub"}, False), ({"env": {"PYTHONPATH": "other"}}, False), ({"cwd": "/"}, False),
                             ({"cwd": "."}, True), ({"cwd": self.root}, True), ({"env": {"CI": "1"}}, True), ({"cwd": 3, "env": []}, True)):
            with self.subTest(args=args):
                self.make_ledger("test")
                self.bash(failed=cc.FAIL_TEXT, **args)
                self.assertEqual(self.red() is not None, counts)

    def test_a_subagents_calls_never_count_for_the_lead(self):
        self.make_ledger("test")
        self.bash(failed=cc.FAIL_TEXT)
        red = self.red()
        self.make_ledger("test")
        self.send("PostToolUseFailure", tool_name="Bash", tool_input={"command": cc.CMD}, tool_use_id="c", error=cc.FAIL_TEXT,
                  agent_id="implementer-1", agent_type="atlas:implementer")
        self.assertIsNotNone(red)
        self.assertIsNone(self.red())

    def test_the_first_prompt_names_the_plan_call_before_the_ledger_exists(self):
        """omp runs the prompt hook before it hands over the owner's message, which creates the ledger."""
        nudge, data = "Route fix/low -> implementer x1.", self.prompt_data("fix the bug")
        self.assertIn("record-plan", phase_gate.plan_hint(data, nudge))
        self.assertEqual(phase_gate.plan_hint(data, "Route audit/low -> explorer x1."), "")
        with mock.patch.dict(os.environ, {"ATLAS_HARNESS": ""}):
            self.assertEqual(phase_gate.plan_hint(data, nudge), "")
        self.make_ledger("implement")
        self.assertEqual(phase_gate.plan_hint(data, nudge), "")

    def missing(self):
        return " ".join(atlas_phase._missing(self.root, self.ledger()) or ())

    def test_no_recall_route_is_not_asked_for_a_recall(self):
        cli = {"tool_name": "Bash", "tool_input": {"command": "python3 atlas_phase.py advance --session " + cc.SID}}
        self.make_ledger("research")
        absent = os.path.join(self.tmp.name, "absent")  # the shared temp folder may hold another test's marker
        with mock.patch.object(atlas_phase, "_recall_possible", return_value=True), \
                mock.patch.object(atlas_phase, "_marker", return_value=absent):
            self.assertIn("claude-mem recall marker", self.missing())
            self.send("PreToolUse", **cli)
            self.assertIn("claude-mem recall marker", self.missing())
            # any call does: the ledger moves by itself, so no atlas_phase.py call may come first
            self.send("PreToolUse", recall_route=False, tool_name="Read", tool_input={"file_path": "calc.py"})
            self.assertNotIn("claude-mem recall marker", self.missing())


class OmpSessionFileTests(OmpBase):
    """A run made before the check was named is read from omp's session file."""

    def entries(self, *runs, sid=cc.SID):
        now = time.time()
        stamp = lambda n: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(now + n))  # noqa: E731
        out = [{"type": "session", "version": 3, "id": sid, "timestamp": stamp(0), "cwd": self.root}]
        for i, (command, code, text) in enumerate(runs):
            out.append({"type": "message", "id": "a%d" % i, "timestamp": stamp(i + 1), "message": {
                "role": "assistant", "content": [{"type": "toolCall", "id": "t%d" % i, "name": "bash", "arguments": {"command": command}}]}})
            out.append({"type": "message", "id": "r%d" % i, "timestamp": stamp(i + 1), "message": {
                "role": "toolResult", "toolCallId": "t%d" % i, "toolName": "bash", "content": [{"type": "text", "text": text}],
                "details": {"exitCode": code} if code else {}, "isError": bool(code)}})
        path = os.path.join(self.tmp.name, "omp.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(e) + "\n" for e in out)
        return path

    def harvest(self, *runs, **kw):
        self.make_ledger("theory")
        self.send("PreToolUse", tool_name="Bash", session_file=self.entries(*runs, **kw),
                  tool_input={"command": "python3 atlas_phase.py advance --session " + cc.SID})
        return self.red()

    def test_the_edit_itself_credits_the_early_run_and_a_refused_plan_call_does_not_drop_it(self):
        plan = "python3 atlas_phase.py record-plan --claim c --evidence nope.py:1 --check '%s' --reason-regex E" % cc.CMD
        for sid_ok in (True, False):
            self.make_ledger("test")
            atlas_phase.update(self.root, cc.SID, lambda d: d["phases"].setdefault("validate", {}).update(artifact={"reason_regex": "FAILED"}))
            path = self.entries(self.FAILED, (plan, 1, "bad evidence\n\n[exit code 1]"), **({} if sid_ok else {"sid": "another"}))
            out = self.send("PreToolUse", tool_name="Edit", session_file=path, tool_input={"file_path": os.path.join(self.root, "calc.py")})
            self.assertEqual((self.ledger()["phase"], out is None), ("implement", True) if sid_ok else ("test", False))

    FAILED = (cc.CMD, 1, "=== 1 failed in 0.1s ===\nFAILED x\n\n[exit code 1]")

    def test_an_early_failing_run_is_credited(self):
        red = self.harvest(("ls", 0, "x"), self.FAILED)
        self.assertEqual((red["exit"], red["failed"], red["tool_use_id"]), (1, 1, "t1"))

    def test_a_later_pass_another_command_or_another_session_is_not(self):
        self.assertIsNone(self.harvest(self.FAILED, (cc.CMD, 0, cc.PASS_TEXT)))
        self.assertIsNone(self.harvest(("python3 -m pytest -q x/test_b.py", 1, self.FAILED[2])))
        self.assertIsNone(self.harvest(self.FAILED, sid="another-session"))


if __name__ == "__main__":
    unittest.main()
