"""Stage S2 of docs/plans/2026-12-21_phase-gates.md: red/green capture, read counting, owner grants
and waivers, and the wiring that carries them (spec sections 4, 5, 6).

Written before the product code: hooks/phase_gate.py and scripts/atlas_phase.py do not exist yet, so
every test here fails today (ImportError at module import). Tests use only spec names:
phase_gate.on_user_prompt(data, prompt), atlas_phase.load/update, event_dispatch.run_event, BINDINGS.
"""

import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_phase  # noqa: E402  (NEW, S1)
import atlas_quality  # noqa: E402
import event_dispatch as ed  # noqa: E402
import gate_rerun  # noqa: E402
import phase_gate  # noqa: E402  (NEW, S2)

SID = "74161b4f-155d-4830-844d-2a66eac9c32b"
CMD = "python3 -m pytest -q x/test_a.py::T::t"
FAIL_TEXT = "Exit code 1\n=== 1 failed in 0.1s ===\nFAILED x/test_a.py::T::t - AssertionError"
PASS_TEXT = "=== 1 passed in 0.1s ==="
ENV_CLEAR = ("ATLAS_WORKER_NAME", "ATLAS_PHASE_GATE", "ATLAS_HARNESS")


_GATES = mock.patch.dict(os.environ, {"ATLAS_GATES": "always"})


def setUpModule():
    _GATES.start()  # the fixtures live in a temp directory, where no gate arms by design


def tearDownModule():
    _GATES.stop()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.root)
        with open(os.path.join(self.root, "main.py"), "w") as f:
            f.write("x = 1\n")  # an existing project, not a new product
        env = {k: v for k, v in os.environ.items() if k not in ENV_CLEAR}
        env["ATLAS_HOME"] = os.path.join(self.tmp.name, "home")
        os.makedirs(env["ATLAS_HOME"])
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.key = atlas_quality.command_key(gate_rerun.runnable_part(CMD, Path(self.root)))

    # -- helpers -------------------------------------------------------------------------------
    def prompt_data(self, prompt):
        return {"session_id": SID, "cwd": self.root, "prompt": prompt, "hook_event_name": "UserPromptSubmit"}

    def make_ledger(self, phase="test", red=None, green=None):
        """Create the ledger through the owner-prompt hook (the only creator), then set the state."""
        phase_gate.on_user_prompt(self.prompt_data("fix the bug"), "fix the bug")
        self.assertIsNotNone(atlas_phase.load(self.root, SID), "on_user_prompt must create the ledger")

        def fn(doc):
            doc["phase"] = doc["display"] = phase
            doc["check"] = {"cmd": CMD, "key": self.key, "red": red, "green": green}
            return doc

        atlas_phase.update(self.root, SID, fn)

    def ledger(self):
        return atlas_phase.load(self.root, SID)

    def event(self, name, tool="Bash", command=CMD, tuid="toolu_01", **extra):
        doc = {
            "hook_event_name": name,
            "session_id": SID,
            "cwd": self.root,
            "tool_name": tool,
            "tool_input": {"command": command},
            "tool_use_id": tuid,
        }
        doc.update(extra)
        return json.dumps(doc)

    def run_failure(self, command=CMD, error=FAIL_TEXT, tuid="toolu_01", **extra):
        extra.setdefault("is_interrupt", False)
        return ed.run_event("PostToolUseFailure", self.event("PostToolUseFailure", command=command, tuid=tuid, error=error, **extra))

    def ok(self, command=CMD, stdout=PASS_TEXT, tuid="toolu_02", tool="Bash", **extra):
        resp = {"stdout": stdout, "stderr": "", "interrupted": False}
        return ed.run_event("PostToolUse", self.event("PostToolUse", tool=tool, command=command, tuid=tuid, tool_response=resp, **extra))

    def red(self):
        return (self.ledger().get("check") or {}).get("red")

    def green(self):
        return (self.ledger().get("check") or {}).get("green")


class CaptureTests(Base):
    def test_failure_event_exit_1_records_red_for_named_check(self):
        self.make_ledger("test")
        code, out, _err = self.run_failure()
        self.assertEqual(code, 0)
        red = self.red()
        self.assertIsNotNone(red, "a PostToolUseFailure `Exit code 1` for the named check must record red")
        self.assertEqual(red["exit"], 1)
        self.assertEqual(red["failed"], 1)
        self.assertEqual(red["tool_use_id"], "toolu_01")
        self.assertTrue(red["failures"], "failures text is stored (atlas_lessons.parse_failures)")

    UNITTEST_FAIL = ("Exit code 1\nF\n" + "=" * 70 + "\nFAIL: test_x (test_a.T.test_x)\n" + "-" * 70 + "\n"
                     "Traceback (most recent call last):\n  File \"test_a.py\", line 5, in test_x\n"
                     "AssertionError: 3 != 4\x1b[0m\x07\n\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\nFAILED (failures=1)")

    def test_unittest_red_keeps_a_sanitized_bounded_tail(self):
        self.make_ledger("test")
        self.run_failure(error=self.UNITTEST_FAIL)
        tail = self.red()["tail"]
        self.assertIn("AssertionError: 3 != 4", tail)
        self.assertNotIn("\x1b", tail)
        self.assertNotIn("\x07", tail)
        long_err = "Exit code 1\n" + "\n".join(f"line{i}" for i in range(500))
        atlas_phase.hook_capture_red(self.root, SID, 1, tail=long_err)
        lines = self.red()["tail"].splitlines()
        self.assertEqual((len(lines), lines[-1]), (200, "line499"))
        atlas_phase.hook_capture_red(self.root, SID, 1, tail="x" * 20000)
        self.assertEqual(len(self.red()["tail"]), 12000)

    def test_the_first_of_several_unittest_failures_can_be_named(self):
        self.make_ledger("test")
        one = "=" * 70 + "\nFAIL: test_%d (test_a.T)\n" + "-" * 70 + "\nTraceback (most recent call last):\n  File \"a.py\", line 5\n    self.assertEqual(a, b)\nAssertionError: %d != 4\n\n"
        self.run_failure(error="Exit code 1\n" + "".join(one % (i, i + 90) for i in range(6)) + "FAILED (failures=6)")
        self.assertIn("AssertionError: 90 != 4", self.red()["tail"])

    def test_captured_unittest_red_lets_record_validate_pass_or_refuse(self):
        self.make_ledger("validate")
        atlas_phase.update(self.root, SID, lambda d: d.update(effort="medium"))
        atlas_phase.hook_capture_red(self.root, SID, 1, tail=self.UNITTEST_FAIL)
        cli = lambda rx: atlas_phase.main(["record-validate", "--root", self.root, "--session", SID, "--reason-regex", rx])
        with mock.patch("sys.stderr", io.StringIO()), mock.patch("sys.stdout", io.StringIO()):
            self.assertNotEqual(cli("NoSuchThingAnywhere"), 0)
            self.assertEqual(cli("AssertionError: 3 != 4"), 0)

    def test_red_not_recorded_outside_test_phase(self):
        for phase in ("research", "implement", "verify"):
            with self.subTest(phase=phase):
                self.make_ledger(phase)
                self.run_failure()
                self.assertIsNone(self.red())

    def test_different_command_records_nothing(self):
        self.make_ledger("test")
        self.run_failure(command="python3 -m pytest -q x/test_other.py")
        self.assertIsNone(self.red())

    def test_command_with_or_true_records_nothing(self):
        # Departure from spec text: gate_rerun.runnable_part STRIPS `|| true`, so the key alone does
        # not tell them apart (PROVEN by running it). The raw command must still be refused.
        self.make_ledger("test")
        self.run_failure(command=CMD + " || true")
        self.assertIsNone(self.red())
        self.run_failure(command=CMD + "; exit 0", tuid="toolu_03")
        self.assertIsNone(self.red())

    def test_interrupt_records_nothing(self):
        self.make_ledger("test")
        self.run_failure(is_interrupt=True)
        self.assertIsNone(self.red())

    def test_timeout_records_nothing(self):
        self.make_ledger("test")
        self.run_failure(error="Exit code 1\nCommand timed out after 120s")
        self.assertIsNone(self.red())

    def test_non_exit_error_records_nothing(self):
        self.make_ledger("test")
        self.run_failure(error="Permission denied: user rejected the tool call")
        self.assertIsNone(self.red())

    def test_echoed_failure_text_from_another_command_records_nothing(self):
        self.make_ledger("test")
        self.run_failure(command="echo 'Exit code 1 1 failed'", error=FAIL_TEXT)
        self.assertIsNone(self.red())

    def test_dedupe_by_tool_use_id(self):
        self.make_ledger("test")
        self.run_failure(tuid="toolu_dup")
        first = self.red()
        self.assertIsNotNone(first)
        self.run_failure(tuid="toolu_dup", error="Exit code 1\n=== 3 failed in 0.1s ===")
        self.assertEqual(self.red(), first, "the same tool_use_id must not be counted twice")

    def test_a_check_named_again_at_implement_gets_its_own_red_and_green(self):
        red = {"at": 1, "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "t0"}
        self.make_ledger("implement", red=red, green={**red, "exit": 0, "at": 2})
        cmd = CMD.replace("test_a", "test_b")
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertFalse(atlas_phase.main(["--root", self.root, "--session", SID, "name-check", "--cmd", cmd]))
        self.assertIn("red run", atlas_phase._missing(self.root, self.ledger())[0])
        self.ok(cmd)
        self.assertIsNone(self.green(), "a pass alone proves nothing")
        self.run_failure(cmd)
        self.assertIsNotNone(self.red(), "the new check's failing run counts at implement too")
        self.ok(cmd, tuid="toolu_03")
        self.assertIsNotNone(self.green())
        self.assertIsNone(atlas_phase._missing(self.root, self.ledger()))

    def test_green_after_red_in_implement_records_green(self):
        red = {"at": 1, "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "t0"}
        for phase in ("implement", "verify"):
            with self.subTest(phase=phase):
                self.make_ledger(phase, red=red)
                self.ok()
                g = self.green()
                self.assertIsNotNone(g, "green after red must be recorded in %s" % phase)
                self.assertGreater(g["at"], red["at"])

    def test_green_without_red_records_nothing(self):
        self.make_ledger("implement", red=None)
        self.ok()
        self.assertIsNone(self.green())

    def test_green_in_test_phase_records_nothing(self):
        red = {"at": 1, "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "t0"}
        self.make_ledger("test", red=red)
        self.ok()
        self.assertIsNone(self.green())

    def test_success_with_or_true_records_nothing(self):
        red = {"at": 1, "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "t0"}
        self.make_ledger("implement", red=red)
        self.ok(command=CMD + " || true")
        self.assertIsNone(self.green())

    def test_success_with_failed_counts_records_nothing(self):
        red = {"at": 1, "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "t0"}
        self.make_ledger("implement", red=red)
        self.ok(stdout="=== 2 passed, 1 failed in 0.1s ===")
        self.assertIsNone(self.green())

    def test_green_dedupe_by_tool_use_id(self):
        red = {"at": 1, "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "t0"}
        self.make_ledger("implement", red=red)
        self.ok(tuid="toolu_g")
        first = self.green()
        self.assertIsNotNone(first)
        self.ok(tuid="toolu_g", stdout="=== 9 passed in 0.1s ===")
        self.assertEqual(self.green(), first)

    def test_tampered_ledger_is_not_written_and_call_is_allowed(self):
        self.make_ledger("research")
        path = atlas_phase.ledger_path(self.root, SID)
        doc = json.load(open(path))
        doc["phase"] = doc["display"] = "test"  # hand edit, signature now wrong
        doc["check"] = {"cmd": CMD, "key": self.key, "red": None, "green": None}
        with open(path, "w") as fh:
            json.dump(doc, fh)
        before = open(path, "rb").read()
        code, out, _err = self.run_failure()
        self.assertEqual(code, 0)
        self.assertNotIn('"deny"', out or "")
        self.assertEqual(open(path, "rb").read(), before, "a bad-signature ledger is never re-signed or extended")


class ReadCountTests(Base):
    def reads(self):
        return (self.ledger().get("evidence") or {}).get("reads", 0)

    def test_listed_read_tools_are_counted(self):
        self.make_ledger("research")
        tools = ("Read", "Grep", "Glob", "mcp__lean-ctx__ctx_read", "mcp__lean-ctx__ctx_search",
                 "mcp__lean-ctx__ctx_compose", "mcp__lean-ctx__ctx_glob")
        for i, tool in enumerate(tools, 1):
            ed.run_event("PostToolUse", self.event("PostToolUse", tool=tool, tuid="r%d" % i,
                                                   tool_response={"stdout": "x"}))
            self.assertEqual(self.reads(), i, "%s must count as one read" % tool)

    def test_unlisted_tools_are_not_counted(self):
        self.make_ledger("research")
        ed.run_event("PostToolUse", self.event("PostToolUse", tool="mcp__lean-ctx__ctx_shell", tuid="s1",
                                               tool_response={"stdout": "x"}))
        ed.run_event("PostToolUse", self.event("PostToolUse", tool="Bash", command="ls", tuid="s2",
                                               tool_response={"stdout": "x"}))
        self.assertEqual(self.reads(), 0)

    def shell_reads(self, command):
        self.make_ledger("research")
        before = self.reads()
        ed.run_event("PostToolUse", self.event("PostToolUse", tool="Bash", command=command, tuid="s3",
                                               tool_response={"stdout": "x"}))
        return self.reads() - before

    def test_a_file_shown_by_a_shell_command_is_a_read(self):
        for command in ("cat shop/cart.py", "cd /x && head -n 40 a.py 2>/dev/null", "sed -n 1,40p a.py",
                        'for f in $(find shop -name "*.py"); do echo "== $f"; cat -n "$f"; done'):
            self.assertEqual(self.shell_reads(command), 1, command)

    def test_a_shell_command_that_shows_no_file_is_not_a_read(self):
        for command in ("cat > a.py <<'E'\nx = 1\nE", "python3 -m unittest 2>&1 | tail -5", "git log | head -n 5", "ls shop",
                        "sed -i s/a/b/ a.py", "git diff | sed -n 1,5p"):
            self.assertEqual(self.shell_reads(command), 0, command)


class SkipConditionTests(Base):
    def test_phase_gate_off_records_nothing(self):
        self.make_ledger("test")
        with mock.patch.dict(os.environ, {"ATLAS_PHASE_GATE": "off"}):
            code, out, _ = self.run_failure()
        self.assertEqual(code, 0)
        self.assertIsNone(self.red())

    def test_worker_session_records_nothing(self):
        self.make_ledger("test")
        with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": "implementer-1"}):
            self.run_failure()
        self.assertIsNone(self.red())

    def test_subagent_call_with_agent_id_records_nothing(self):
        self.make_ledger("test")
        self.run_failure(agent_id="agent-123")
        self.assertIsNone(self.red())

    def test_omp_harness_records_like_claude_code(self):
        self.make_ledger("test")
        with mock.patch.dict(os.environ, {"ATLAS_HARNESS": "omp"}):
            self.run_failure()
        self.assertEqual(self.red()["exit"], 1)

    def test_no_ledger_allows_and_creates_nothing(self):
        code, out, _ = self.run_failure()
        self.assertEqual(code, 0)
        self.assertNotIn('"deny"', out or "")
        self.assertFalse(os.path.exists(os.path.join(self.root, ".atlas", ".run", "phase")))

    def test_raised_exception_allows(self):
        self.make_ledger("test")
        with mock.patch.object(atlas_phase, "load", side_effect=RuntimeError("boom")), \
                mock.patch.object(atlas_phase, "update", side_effect=RuntimeError("boom")):
            code, out, _ = self.run_failure()
            code2, out2, _ = ed.run_event("PreToolUse", self.event("PreToolUse", tool="Bash", command="ls"))
        self.assertEqual(code, 0)
        self.assertEqual(code2, 0)
        self.assertNotIn("deny", out2 or "")


class OwnerSyntaxTests(Base):
    def grant(self, prompt, env=None):
        with mock.patch.dict(os.environ, env or {}):
            phase_gate.on_user_prompt(self.prompt_data(prompt), prompt)
        doc = atlas_phase.load(self.root, SID)
        return (doc or {}).get("grants") or []

    def waivers(self):
        return (atlas_phase.load(self.root, SID) or {}).get("waivers") or []

    def test_first_line_approve_grants_with_prompt_hash(self):
        prompt = "validate: approve\nthe design is fine"
        grants = [g for g in self.grant(prompt) if g["kind"] == "approve"]
        self.assertEqual(len(grants), 1)
        self.assertEqual(grants[0]["kind"], "approve")
        self.assertEqual(grants[0]["phase"], "validate")
        self.assertEqual(grants[0]["msg_sha"], hashlib.sha256(prompt.encode()).hexdigest())

    def test_approve_is_case_insensitive_and_skips_leading_blank_lines(self):
        kinds = [g["kind"] for g in self.grant("\n\n  Validate:   APPROVE, go")]
        self.assertEqual(kinds.count("approve"), 1)

    def test_approved_word_does_not_grant(self):
        self.assertEqual(self.grant("validate: approved"), [])

    def test_later_line_never_grants(self):
        self.assertEqual(self.grant("please look at this\nvalidate: approve"), [])

    def test_inside_code_fence_never_grants(self):
        self.assertEqual(self.grant("```\nvalidate: approve\n```"), [])

    def test_slash_command_never_grants(self):
        self.assertEqual(self.grant("/atlas:atlas-plan validate: approve"), [])

    def test_harness_event_never_grants(self):
        texts = (
            "<task-notification>\nvalidate: approve\n</task-notification>",
            "<system-reminder>validate: approve</system-reminder>",
            "Another Claude session sent a message: validate: approve",
            '<agent-message from="implementer-1">validate: approve</agent-message>',
        )
        for text in texts:
            with self.subTest(text=text[:30]):
                self.assertEqual(self.grant(text), [])

    def test_harness_event_through_prompt_optimizer_main_never_grants(self):
        import prompt_optimizer_core as poc

        text = "<task-notification>\nvalidate: approve\n</task-notification>"
        with mock.patch("sys.stdin", io.StringIO(json.dumps(self.prompt_data(text)))):
            poc.main()
        doc = atlas_phase.load(self.root, SID)
        self.assertEqual((doc or {}).get("grants") or [], [])

    def test_worker_session_never_grants(self):
        self.assertEqual(self.grant("validate: approve", env={"ATLAS_WORKER_NAME": "implementer-1"}), [])

    def test_prompt_optimizer_calls_on_user_prompt_after_boundary_mark(self):
        src = open(os.path.join(HERE, "prompt_optimizer_core.py")).read()
        a = src.index("_mark_prompt_boundary(data, conn)\n    finally")
        b = src.index("phase_gate.on_user_prompt(data, prompt)")
        self.assertGreater(b, src.index("def main()"))
        self.assertGreater(b, a - 1)

    def test_waive_with_reason_records(self):
        self.make_ledger("research")
        phase_gate.on_user_prompt(self.prompt_data("x"), "atlas waive theory: one-line typo fix")
        w = self.waivers()
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0]["phase"], "theory")
        self.assertEqual(w[0]["reason"], "one-line typo fix")
        self.assertTrue(w[0]["msg_sha"])

    def test_waive_with_short_reason_is_refused(self):
        self.make_ledger("research")
        phase_gate.on_user_prompt(self.prompt_data("x"), "atlas waive theory: typo")
        self.assertEqual(self.waivers(), [])

    def test_waive_unknown_phase_or_later_line_is_refused(self):
        self.make_ledger("research")
        phase_gate.on_user_prompt(self.prompt_data("x"), "atlas waive deploy: because I said so")
        phase_gate.on_user_prompt(self.prompt_data("x"), "hello\natlas waive theory: because I said so")
        phase_gate.on_user_prompt(self.prompt_data("x"), "```\natlas waive theory: because I said so\n```")
        self.assertEqual(self.waivers(), [])

    def test_waive_in_harness_event_or_worker_is_refused(self):
        self.make_ledger("research")
        phase_gate.on_user_prompt(self.prompt_data("x"), "<task-notification>atlas waive theory: because I said so")
        with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": "w1"}):
            phase_gate.on_user_prompt(self.prompt_data("x"), "atlas waive theory: because I said so")
        self.assertEqual(self.waivers(), [])

    def test_lead_has_no_cli_verb_for_grants(self):
        # Spec section 3: hook-only verbs are refused by the CLI with exit 3.
        import subprocess

        script = os.path.join(PLUGIN, "scripts", "atlas_phase.py")
        self.make_ledger("test")
        for verb in ("hook_grant", "hook_waive", "hook_capture_red"):
            r = subprocess.run([sys.executable, script, verb, "--session", SID, "--root", self.root],
                               capture_output=True, text=True, env=dict(os.environ))
            self.assertEqual(r.returncode, 3, verb)
            self.assertIn("hook-only", r.stdout + r.stderr)


class SubagentPromptTests(Base):
    def test_agent_id_or_agent_type_prompt_records_no_grant_and_no_waiver(self):
        self.make_ledger("research")
        for extra in ({"agent_id": "a1"}, {"agent_type": "atlas:implementer"}):
            for prompt in ("validate: approve", "atlas waive theory: because I said so"):
                with self.subTest(extra=extra, prompt=prompt):
                    data = dict(self.prompt_data(prompt), **extra)
                    self.assertIsNone(phase_gate.on_user_prompt(data, prompt))
                    doc = self.ledger()
                    self.assertEqual(doc["grants"], [])
                    self.assertEqual(doc["waivers"], [])


class ResetTests(Base):
    def corrupt(self, how):
        path = atlas_phase.ledger_path(self.root, SID)
        old = open(path, "rb").read()
        if how == "edited":
            doc = json.loads(old)
            doc["phase"] = doc["display"] = "verify"
            open(path, "w").write(json.dumps(doc))
        elif how == "empty":
            open(path, "w").close()
        elif how == "list":
            open(path, "w").write("[]")
        elif how == "lost":
            os.remove(path)
        return old

    def test_tampered_or_lost_ledger_resets_to_research_on_owner_prompt(self):
        for how in ("edited", "empty", "list", "lost"):
            with self.subTest(how=how):
                self.make_ledger("implement")
                old = self.corrupt(how)
                path = atlas_phase.ledger_path(self.root, SID)
                before = open(path, "rb").read() if os.path.exists(path) else b""
                out = phase_gate.on_user_prompt(self.prompt_data("go on"), "go on")
                doc = self.ledger()
                self.assertTrue(atlas_phase.verify_sig(doc))
                self.assertEqual(doc["phase"], "research")
                self.assertEqual(len(doc["resets"]), 1)
                rec = doc["resets"][0]
                self.assertEqual(rec["why"], "lost" if how == "lost" else "tampered")
                if before:
                    self.assertEqual(rec["old_sha256"], hashlib.sha256(before).hexdigest())
                    self.assertIsInstance(rec["old_time"], int)
                self.assertIn("reset", out or "")
                os.remove(path)
                os.remove(os.path.join(os.environ["ATLAS_HOME"], "phase-seen", SID))

    def test_intact_ledger_is_not_reset(self):
        self.make_ledger("implement")
        phase_gate.on_user_prompt(self.prompt_data("go on"), "go on")
        doc = self.ledger()
        self.assertEqual(doc["phase"], "implement")
        self.assertFalse(doc.get("resets"))

    def test_subagent_prompt_does_not_reset_a_tampered_ledger(self):
        self.make_ledger("implement")
        self.corrupt("empty")
        phase_gate.on_user_prompt(dict(self.prompt_data("x"), agent_id="a1"), "x")
        self.assertEqual(open(atlas_phase.ledger_path(self.root, SID)).read(), "")


class SameSecondTests(Base):
    def test_green_in_the_same_second_as_red_is_recorded(self):
        import time
        red = {"at": int(time.time()), "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "t0"}
        self.make_ledger("implement", red=red)
        self.ok()
        self.assertIsNotNone(self.green(), "seq order, not whole seconds, decides green after red")

    def test_green_from_the_red_tool_call_is_not_recorded(self):
        red = {"at": 1, "exit": 1, "passed": 0, "failed": 1, "failures": [], "tool_use_id": "toolu_x"}
        self.make_ledger("implement", red=red)
        self.ok(tuid="toolu_x")
        self.assertIsNone(self.green())


class VerifierCaptureTests(Base):
    """An in-process atlas:verifier subagent's atlas_finding.py call is noted in the lead's ledger.
    Relied on: Claude Code stamps agent_id and agent_type (the host-written subagent name, e.g.
    atlas:verifier) on hooks fired inside a subagent (tripwire_common, gate_evidence.record_stamp_identity)."""

    FIND = "python3 /x/plugins/atlas/scripts/atlas_finding.py --root /x --id %s --status %s --title t --evidence e --reproduction r"
    SUB = {"agent_id": "a1b2", "agent_type": "atlas:verifier"}

    def setUp(self):
        super().setUp()
        self.make_ledger("verify")

    def post(self, command=None, failure=False, **extra):
        command = command or self.FIND % ("f1", "verified")
        if failure:
            return ed.run_event("PostToolUseFailure", self.event("PostToolUseFailure", command=command, tuid="toolu_v1", error="Exit code 1\nboom", is_interrupt=False, **extra))
        resp = {"stdout": "ok", "stderr": "", "interrupted": False}
        return ed.run_event("PostToolUse", self.event("PostToolUse", command=command, tuid="toolu_v1", tool_response=resp, **extra))

    def noted(self):
        return self.ledger().get("verified") or []

    def test_verifier_subagent_call_is_noted_with_id_agent_time_and_tool_use_id(self):
        self.post(**self.SUB)
        (e,) = self.noted()
        self.assertEqual((e["id"], e["agent_id"], e["tool_use_id"]), ("f1", "a1b2", "toolu_v1"))
        self.assertIn("at", e)

    def test_lean_ctx_wrapped_command_is_noted(self):
        self.post("/opt/homebrew/bin/lean-ctx -c '%s'" % (self.FIND % ("f1", "verified")), **self.SUB)
        self.assertEqual(len(self.noted()), 1)

    def test_a_chained_command_is_noted(self):
        # the shape a verifier on Pi really sent: cd, a script-folder variable, more commands after it
        run = 'python3 $P/atlas_finding.py --root /x --id f1 --status verified --title "a; b" --json'
        self.post("cd /x && P=/y/scripts; " + run + '; echo "rc=$?"\ngit status --short', **self.SUB)
        self.assertEqual([e["id"] for e in self.noted()], ["f1"])

    def test_lead_own_call_is_not_noted(self):
        self.post()
        self.assertEqual(self.noted(), [])

    def test_other_subagent_types_are_not_noted(self):
        for t in ("atlas:implementer", "general-purpose", "atlas:verifier-x", ""):
            self.post(agent_id="a1b2", agent_type=t)
        self.assertEqual(self.noted(), [])

    def test_agent_type_without_agent_id_is_not_noted(self):
        self.post(agent_type="atlas:verifier")
        self.assertEqual(self.noted(), [])

    def test_failed_call_is_not_noted(self):
        self.post(failure=True, **self.SUB)
        self.assertEqual(self.noted(), [])

    def test_rejected_status_is_not_noted(self):
        self.post(self.FIND % ("f1", "rejected"), **self.SUB)
        self.assertEqual(self.noted(), [])

    def test_echo_of_the_command_is_not_noted(self):
        self.post("echo " + self.FIND % ("f1", "verified"), **self.SUB)
        self.post("python3 -c \"print('atlas_finding.py --id f1 --status verified')\"", **self.SUB)
        self.post("cd /x; echo '; " + self.FIND % ("f1", "verified") + "'", **self.SUB)
        self.assertEqual(self.noted(), [])

    def test_verifier_note_then_advance_needs_the_matching_signed_row(self):
        self.post(**self.SUB)
        row = {"id": "f2", "status": "verified", "stamped_by": "lead", "verified_at": "t"}
        row["sig"] = atlas_phase.sign_row(row)
        os.makedirs(os.path.join(self.root, ".atlas", ".run"), exist_ok=True)
        with open(os.path.join(self.root, ".atlas", ".run", "findings.json"), "w") as f:
            json.dump([row], f)
        self.assertFalse(atlas_phase._verified_finding(self.root, self.ledger()))  # noted f1, row is f2
        row["id"] = "f1"
        row["sig"] = atlas_phase.sign_row(row)
        with open(os.path.join(self.root, ".atlas", ".run", "findings.json"), "w") as f:
            json.dump([row], f)
        self.assertTrue(atlas_phase._verified_finding(self.root, self.ledger()))


class WiringTests(unittest.TestCase):
    def test_hooks_json_has_post_tool_use_failure_group(self):
        doc = json.load(open(os.path.join(HERE, "hooks.json")))["hooks"]
        groups = doc.get("PostToolUseFailure")
        self.assertTrue(groups, "hooks.json needs a PostToolUseFailure group")
        g = groups[0]
        self.assertEqual(g["matcher"], "*")
        h = g["hooks"][0]
        self.assertEqual(h["command"], 'python3 -S "${CLAUDE_PLUGIN_ROOT}/hooks/event_dispatch.py" PostToolUseFailure')
        self.assertEqual(h["timeout"], 45)

    def test_bindings_carry_phase_gate(self):
        self.assertIn(("phase_gate", "Bash|mcp__.*", 8), ed.BINDINGS["PostToolUseFailure"])
        self.assertEqual(ed.BUDGET_S["PostToolUseFailure"], 40.0)
        pre = [b for b in ed.BINDINGS["PreToolUse"]]
        names = [b[0] for b in pre]
        self.assertIn(("phase_gate", "*", 8), pre)
        self.assertLess(names.index("phase_gate"), names.index("dispatch_tripwire"))
        self.assertIn(("phase_gate", "Bash|mcp__.*|Read|Grep|Glob", 8), ed.BINDINGS["PostToolUse"])

    def test_hook_bridge_runs_phase_gate_with_the_dispatchers_prefilter(self):
        with open(os.path.join(PLUGIN, "contracts", "hook-bridge.json")) as f:
            doc = json.load(f)
        self.assertIn("phase_gate.py", doc["bridged"])
        self.assertNotIn("phase_gate.py", doc["notBridged"])
        self.assertEqual(doc["prefilter"], {"phase_gate.py": ed._PREFILTER["phase_gate"].pattern})

    def test_dispatcher_outer_matcher_covers_failure_event(self):
        self.assertTrue(ed.outer_matcher("PostToolUseFailure").startswith("Bash|mcp__.*"))


class GoAheadTests(Base):
    """18.3.1 defect 10: a plain affirmative owner prompt is the owner's grant."""

    def say(self, prompt, phase="validate", **extra):
        self.make_ledger(phase)
        phase_gate.on_user_prompt(dict(self.prompt_data(prompt), **extra), prompt)
        return atlas_phase.load(self.root, SID)

    def kinds(self, doc):
        return [g["kind"] for g in doc["grants"]]

    def test_affirmative_prompts_approve_validate_and_record_a_go_ahead(self):
        for prompt in ("yes", "Y.", "ok", "go ahead", "Proceed with it", "lgtm", "do it", "looks right, proceed",
                       "please fix the bug", "sounds good"):
            with self.subTest(prompt=prompt):
                kinds = self.kinds(self.say(prompt))
                self.assertIn("approve", kinds)
                self.assertIn("go_ahead", kinds)
                self.assertTrue(atlas_phase.owner_go_ahead(self.root, SID))
                os.remove(atlas_phase.ledger_path(self.root, SID))
                os.remove(atlas_phase._seen_path(SID))

    def test_a_round_of_a_loop_opens_the_ledger_and_grants_nothing(self):
        for prompt in ("Atlas loop, round 1 of 3: go ahead and implement it", "Atlas loop, to set up. The person wants this done in a loop: yes, go ahead"):
            with self.subTest(prompt):
                phase_gate.on_user_prompt({"session_id": SID, "cwd": self.root}, prompt)
                self.assertFalse(atlas_phase.owner_go_ahead(self.root, SID))
                self.assertEqual(atlas_phase.load_checked(self.root, SID)[1], "ok")

    def test_not_a_go_ahead(self):
        for prompt in ("should we proceed?", "do not proceed", "don't fix it", "no", "ok wait", "yes, but stop",
                       "why is the fix broken", "what does implement mean here", "```\nproceed\n```",
                       "> go ahead\nwhat is this", "ok, what does this do", "continue explaining",
                       "go through the logs and tell me what failed", "ok but first explain the plan",
                       "don\u2019t, just fix nothing"):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.say(prompt)["grants"], [])

    OWNER_PROMPT = ("yes. you also need to fix the tmux/teams subagents as well. sessions constantly freeze and become "
                    "stuck. when i view them, there's nothing happening at all and they even indicate they're done but "
                    "they sit with no activity for long periods of time; one sat doing nothing for almost 20 mintues "
                    "before it picked back up and continued tasks. check logs, transcripts, and identify root cause. "
                    "this is the fourth or fifth time i've asked for you to implement a fix for this.")

    def test_a_leading_go_word_survives_later_negatives(self):
        for prompt in (self.OWNER_PROMPT, "yes. don't push", "approved. nothing else is needed",
                       "go ahead. do not commit"):
            with self.subTest(prompt=prompt):
                self.assertTrue(phase_gate.is_go_ahead(prompt))

    def test_a_later_sentence_takes_the_go_word_back(self):
        for prompt in ("yes, but wait", "ok. what happens next?", "no. yes later", "yes. wait", "yes. don't do it",
                       "ok. but don't start", "yes.\nStop.", "go ahead. not yet", "yes. hold off",
                       "yes. actually no", "yes. scratch that", "yes. cancel", "ok. no.", "yes. never mind"):
            with self.subTest(prompt=prompt):
                self.assertFalse(phase_gate.is_go_ahead(prompt))

    def test_subagent_prompt_is_never_a_go_ahead(self):
        self.assertEqual(self.say("proceed", agent_id="a1")["grants"], [])

    def test_go_ahead_before_validate_records_no_approval(self):
        self.assertEqual(self.kinds(self.say("proceed", phase="theory")), ["go_ahead"])


if __name__ == "__main__":
    unittest.main()
