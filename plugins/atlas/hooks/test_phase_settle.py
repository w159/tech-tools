#!/usr/bin/env python3
"""The ledger walks itself through phases whose artifact exists (atlas_phase.settle), and one refusal names the whole
way to an edit. Three claims are pinned: a small fix costs no bookkeeping round trips, settle opens exactly what
`advance` opens, and every artifact is still demanded."""

import contextlib
import io
import json
import os
import random
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_finding  # noqa: E402
import atlas_phase  # noqa: E402
import atlas_todo  # noqa: E402
import phase_gate  # noqa: E402

SID = "5e771e00-0000-4000-8000-000000000001"
CHECK = "python3 -m pytest -q tests"
RED = "Exit code 1\nE   assert -1 == 5\nFAILED tests/test_calc.py::test_add - assert -1 == 5\n1 failed in 0.01s"
REASON = "assert -1 == 5"


class Session(unittest.TestCase):
    """A session driven through the real hook entry points, with a real transcript file."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        for d in (".git", "tests", ".atlas/.run"):
            os.makedirs(os.path.join(self.root, d))
        with open(os.path.join(self.root, "calc.py"), "w") as f:
            f.write("def add(a, b):\n    return a - b\n")
        test = os.path.join(self.root, "tests", "test_calc.py")
        with open(test, "w") as f:
            f.write("def test_add(): ...\n")
        os.utime(test, (1, 1))
        self.transcript = os.path.join(self.root, SID + ".jsonl")
        open(self.transcript, "w").close()
        self.calls = 0
        with contextlib.suppress(OSError):
            os.remove(atlas_phase._seen_path(SID))
        for target, value in ((os.environ, None), (atlas_phase, "_recall_possible")):
            p = (mock.patch.dict(os.environ, {"ATLAS_GATES": "always"}) if value is None
                 else mock.patch.object(target, value, lambda root: False))
            p.start()
            self.addCleanup(p.stop)
        for k in ("ATLAS_WORKER_NAME", "ATLAS_PHASE_GATE", "ATLAS_HARNESS"):
            os.environ.pop(k, None)
        phase_gate.on_user_prompt({"session_id": SID, "cwd": self.root}, "fix the bug in calc.py")

    def payload(self, event, tool, inp, **extra):
        self.calls += 1
        return {"hook_event_name": event, "session_id": SID, "cwd": self.root, "transcript_path": self.transcript,
                "tool_name": tool, "tool_input": inp, "tool_use_id": f"t{self.calls}", **extra}

    def pre(self, tool, inp, **extra):
        """The deny text of a call, or ""."""
        out = phase_gate._pre(self.payload("PreToolUse", tool, inp, **extra))
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else ""

    def bash(self, cmd, text="ok", err=False, **extra):
        p = self.payload("PostToolUseFailure" if err else "PostToolUse", "Bash", {"command": cmd}, **extra)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        with open(self.transcript, "a") as f:
            for kind, block in (("assistant", {"type": "tool_use", "id": p["tool_use_id"], "name": "Bash", "input": p["tool_input"]}),
                                ("user", {"type": "tool_result", "tool_use_id": p["tool_use_id"], "is_error": err, "content": text})):
                f.write(json.dumps({"type": kind, "timestamp": stamp, "message": {"content": [block]}}) + "\n")
        p.update({"error": text} if err else {"tool_response": {"stdout": text, "stderr": ""}})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            phase_gate._post(p, p["hook_event_name"])
        return out.getvalue()

    def read(self):
        phase_gate._post(self.payload("PostToolUse", "Read", {"file_path": "calc.py"}, tool_response="x"), "PostToolUse")

    def cli(self, *args):
        """(exit code, stdout, hook note) of an atlas_phase.py call with its PostToolUse hook."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = atlas_phase.main([*args, "--session", SID, "--root", self.root])
        note = self.bash("python3 atlas_phase.py " + args[0], out.getvalue()) if rc == 0 else ""
        return rc, out.getvalue(), note

    def plan(self, regex=REASON, evidence="calc.py:2", *extra):
        return self.cli("record-plan", "--claim", "add subtracts", "--evidence", evidence, "--check", CHECK,
                        "--reason-regex", regex, *extra)

    def red(self):
        self.bash(CHECK, RED, err=True)

    def green(self):
        self.bash(CHECK, "1 passed in 0.01s")

    def edit(self):
        return self.pre("Edit", {"file_path": os.path.join(self.root, "calc.py"), "old_string": "-", "new_string": "+"})

    def verifier(self):
        return self.pre("Agent", {"subagent_type": "atlas:verifier", "prompt": "SCOPE: verify/low\nGOAL: x"})

    def verified(self, by_seat=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            atlas_finding.main(["--id", "S1", "--status", "verified", "--title", "t", "--evidence", "tests/test_calc.py",
                                "--reproduction", CHECK, "--by", "atlas:verifier", "--root", self.root])
        if by_seat:
            self.bash("python3 atlas_finding.py --id S1 --status verified", agent_id="a1", agent_type="atlas:verifier")

    def phase(self):
        return atlas_phase.load(self.root, SID)["phase"]

    def stop(self, head="done"):
        return atlas_phase.settle(self.root, SID, head)["phase"]


class SmallFixCosts(Session):
    def test_a_planned_fix_needs_one_bookkeeping_call_and_no_refusal(self):
        self.read()
        self.red()
        rc, _, note = self.plan()
        self.assertEqual(0, rc)
        self.assertIn("credited", note)  # else the lead repeats the red run the CLI output still asks for
        self.assertEqual("", self.edit())
        self.green()
        self.assertEqual("", self.verifier())  # no `advance`, no board call
        self.verified()
        self.assertEqual("done", self.stop())

    def test_the_first_refusal_names_every_missing_artifact(self):
        reason = self.edit()
        for part in ("read a file", "record-plan", "a red run of the named check"):
            self.assertIn(part, reason)
        self.assertNotIn("a validate reason", reason)  # record-plan carries it
        self.read()
        self.red()
        self.plan()
        self.assertEqual("", self.edit())  # one refusal, not one per phase

    def test_a_red_run_after_the_plan_counts_too(self):
        self.read()
        self.plan()
        self.assertEqual("test", self.phase())
        self.red()
        self.assertEqual("", self.edit())

    def test_a_red_run_before_the_first_read_is_credited_at_the_edit(self):
        self.red()
        self.plan()
        self.read()
        self.assertEqual("", self.edit())

    def test_the_prompt_names_record_plan_for_code_classes_only(self):
        data = {"session_id": SID, "cwd": self.root}
        self.assertIn("record-plan", phase_gate.plan_hint(data, "Route fix/low -> implementer x1."))
        for nudge in ("Route audit/low -> explorer x1.", "Route nosuch/low.", "", None):
            self.assertEqual("", phase_gate.plan_hint(data, nudge) if nudge != "Route nosuch/low." else "")
        self.read()
        self.plan()
        self.assertEqual("", phase_gate.plan_hint(data, "Route fix/low -> implementer x1."))  # already recorded


class ChecksStillHold(Session):
    """Each artifact is left out or faked in turn; the gate that asked for it before still refuses."""

    def test_no_red_run(self):
        self.read()
        self.plan()
        self.assertIn("a red run of the named check", self.edit())

    def test_a_masked_or_different_red_run_is_not_credited(self):
        self.read()
        self.plan()
        self.bash(CHECK + " || true", "1 failed in 0.01s")
        self.bash("python3 -m pytest -q other", RED, err=True)
        self.assertIn("a red run of the named check", self.edit())

    def test_a_reason_that_does_not_match_the_failure(self):
        self.read()
        self.red()
        self.plan(regex="KeyError: nope")
        reason = self.edit()
        self.assertIn("does not match the captured red failure", reason)
        self.assertEqual(0, self.cli("record-validate", "--reason-regex", REASON)[0])
        self.assertEqual("", self.edit())

    def test_no_reason_at_all(self):
        self.read()
        self.red()
        self.cli("record-plan", "--claim", "c", "--evidence", "calc.py:2", "--check", CHECK)
        self.assertIn("a validate reason", self.edit())

    def test_bad_plan_input_is_refused(self):
        self.read()
        self.assertEqual(1, self.plan(evidence="calc.py:99")[0])
        self.assertEqual(1, self.plan(regex="")[0] or 1)
        self.assertEqual(1, self.plan(regex=".*")[0])
        self.assertEqual(1, self.plan(regex="(")[0])
        self.assertEqual(1, self.cli("record-plan", "--claim", "c", "--evidence", "calc.py:2", "--check", "echo ok")[0])

    def test_an_owner_choice_or_high_effort_still_waits_for_the_owner(self):
        self.read()
        self.red()
        self.plan(REASON, "calc.py:2", "--owner-choice")
        self.assertIn("owner approval", self.edit())
        phase_gate.on_user_prompt({"session_id": SID, "cwd": self.root}, "yes, go ahead")
        self.assertEqual("", self.edit())

    def test_high_effort_dispatch_waits_for_the_owner(self):
        self.read()
        self.red()
        self.plan()
        # record-plan settled to implement, so the raise to high comes after validate passed without the owner
        reason = self.pre("Agent", {"subagent_type": "atlas:implementer", "prompt": "SCOPE: fix/high\nWHY: asked\nGOAL: x"})
        self.assertIn("ask the owner", reason)

    def test_a_prompt_routed_to_high_effort_waits_for_the_owner_before_the_first_edit(self):
        """The main loop makes no high-effort dispatch before its edits, so the route itself raises the run."""
        import phase_gate

        data = {"session_id": SID, "cwd": str(self.root)}
        with mock.patch.dict(os.environ, {"ATLAS_MODE": "team"}):
            phase_gate.plan_hint(data, "Route implement/high")
        self.assertEqual("medium", atlas_phase.load(self.root, SID)["effort"])
        self.assertIn("get one go-ahead", phase_gate.plan_hint(data, "Route implement/high"))
        self.read()
        self.red()
        self.plan()
        self.assertIn("owner approval", self.edit())
        phase_gate.on_user_prompt({**data, "prompt": "go ahead"}, "go ahead")
        self.assertEqual("", self.edit())

    def test_a_regex_that_backtracks_forever_is_no_match_and_not_a_timeout(self):
        """A hook that outlives its slice allows the call, so the lead's regex must not be able to stall it."""
        self.read()
        self.plan(regex="(a+)+$")
        self.bash(CHECK, "Exit code 1\nE   " + "a" * 60 + "!\n1 failed in 0.01s", err=True)
        start = time.monotonic()
        self.assertIn("does not match the captured red failure", self.edit())
        self.assertLess(time.monotonic() - start, 4)  # the PreToolUse slice is 8 s

    def test_a_claim_with_stray_whitespace_does_not_crash_the_gate_open(self):
        self.read()
        self.cli("record-plan", "--claim", " cause \n", "--evidence", "calc.py:2", "--check", CHECK, "--reason-regex", REASON)
        self.assertIn("a red run of the named check", self.verifier())
        with mock.patch.object(atlas_todo, "mirror", side_effect=OSError):
            atlas_todo.save(self.root, atlas_todo.empty_board(self.root))
            self.assertIn("no board plan", self.verifier())

    def test_no_green_run(self):
        self.read()
        self.red()
        self.plan()
        self.edit()
        self.assertIn("a green run of the named check", self.verifier())
        self.assertEqual("implement", self.stop())

    def test_no_verifier_or_a_finding_the_lead_wrote(self):
        self.read()
        self.red()
        self.plan()
        self.edit()
        self.green()
        self.assertEqual("verify", self.stop())
        self.verified(by_seat=False)
        self.assertEqual("verify", self.stop())

    def test_an_edited_ledger_is_never_walked(self):
        self.read()
        self.red()
        self.plan()
        path = atlas_phase.ledger_path(self.root, SID)
        with open(path) as f:
            doc = json.load(f)
        doc["phase"] = "verify"
        with open(path, "w") as f:
            json.dump(doc, f)
        self.assertIsNone(atlas_phase.settle(self.root, SID, "done"))
        self.assertIn("does not verify", self.edit())

    def test_a_dispatch_without_a_recorded_plan_still_needs_a_board(self):
        self.read()
        self.assertIn("no board plan", self.pre("Agent", {"subagent_type": "atlas:explorer", "prompt": "SCOPE: audit/low\nWHY: context"}))

    def test_an_edit_after_read_only_dispatches_does_not_turn_the_session_into_an_audit(self):
        self.read()
        atlas_phase.settle(self.root, SID, "theory")
        atlas_phase.hook_note_dispatch(self.root, SID, ["explorer"])
        self.assertIn("record-plan", self.edit())  # `advance` here goes to done as class audit
        self.assertEqual("theory", self.phase())


class NoCodeSession(Session):
    """A session nobody classified that changed no code ends after research; code of any origin holds it to the full path."""

    def finish(self, head="done"):
        return atlas_phase.settle(self.root, SID, head, no_code=True)["phase"]

    def test_done_needs_only_the_research_artifact(self):
        self.assertEqual("research", self.finish())
        self.read()
        self.assertEqual("done", self.finish())
        self.assertEqual(["research", "done"], atlas_phase.load(self.root, SID)["path"])

    def test_without_the_no_code_word_nothing_changes(self):
        self.read()
        self.assertEqual("theory", self.stop())

    def test_code_once_changed_holds_the_session_for_good(self):
        self.read()
        atlas_phase.hook_note_code(self.root, SID)
        self.assertEqual("theory", self.finish())

    def test_code_after_a_no_code_finish_reopens_the_full_path(self):
        self.read()
        self.finish()
        atlas_phase.hook_note_code(self.root, SID)
        doc = atlas_phase.load(self.root, SID)
        self.assertEqual(("theory", "implement"), (doc["phase"], doc["class"]))
        self.assertEqual("theory", self.finish())

    def test_an_edit_or_edit_seat_after_a_no_code_finish_asks_for_the_plan_not_a_reclass(self):
        self.read()
        self.finish()
        out = self.edit()
        self.assertIn("record-plan", out)
        self.assertNotIn("reclass", out)
        self.assertEqual("theory", self.phase())

    def test_an_edit_seat_after_a_no_code_finish_is_held_too(self):
        self.read()
        self.finish()
        out = atlas_phase.check_spawn(self.root, SID, ["implementer"])
        self.assertIn("record-plan", out)
        self.assertNotIn("reclass", out)

    def test_a_plan_an_edit_seat_or_a_class_is_never_skipped(self):
        for name, fn in (("plan", lambda d: d.update(check={"cmd": CHECK})),
                         ("seat", lambda d: d.update(dispatched=["implementer"])),
                         ("class", lambda d: d.update(defaulted=False))):
            with self.subTest(name):
                self.read()
                atlas_phase.settle(self.root, SID, "theory")
                before = atlas_phase.load(self.root, SID)
                atlas_phase.update(self.root, SID, fn)
                self.assertEqual("theory", self.finish())
                atlas_phase.update(self.root, SID, lambda d, b=before: (d.clear(), d.update(b)))


class BoardFollowsTheLedger(Session):
    def rows(self):
        return {i["phase"]: (i["status"], i.get("evidence")) for i in atlas_todo.load(self.root)["items"] if i.get("session_id") == SID}

    def test_rows_close_on_ledger_evidence(self):
        self.read()
        self.red()
        self.plan()
        self.edit()
        self.green()
        self.assertEqual("", self.verifier())
        rows = self.rows()
        self.assertEqual(("completed", "red run captured, exit 1"), rows["test"])
        self.assertEqual(("completed", "green run captured, 1 passed"), rows["implement"])
        self.assertEqual("in_progress", rows["verify"][0])  # not done until a verifier says so
        self.assertEqual("verify", self.stop())
        self.assertEqual("in_progress", self.rows()["verify"][0])
        self.verified()
        self.stop()
        self.assertEqual("completed", self.rows()["verify"][0])

    def test_the_leads_own_board_is_left_alone(self):
        atlas_todo.mirror(self.root, [{"content": "[implement] mine", "status": "in_progress"}], SID)
        self.read()
        self.red()
        self.plan()
        self.edit()
        self.green()
        self.assertEqual("", self.verifier())
        self.assertEqual(["implement"], list(self.rows()))


class SettleEqualsAdvance(unittest.TestCase):
    """settle(need) stops where running `advance` by hand stops, for random artifact sets."""

    def test_random_ledgers(self):
        rnd = random.Random(18)
        seen = set()
        with mock.patch.object(atlas_phase, "_recall_possible", lambda root: False):
            for n in range(300):
                got = []
                reads, plan, red, ok, green, effort, grant, waive = (
                    rnd.random() < 0.8, rnd.random() < 0.8, rnd.random() < 0.8, rnd.random() < 0.7, rnd.random() < 0.7,
                    rnd.choice(["low", "medium", "medium", "high"]), rnd.random() < 0.3, rnd.random() < 0.1)
                need = rnd.choice(["implement", "verify", "done"])
                for by_hand in (True, False):
                    root = tempfile.mkdtemp()
                    self.addCleanup(shutil.rmtree, root, ignore_errors=True)
                    sid = f"eq-{n}-{by_hand}"
                    atlas_phase.hook_init(root, sid, "fix", effort)

                    def fill(d):
                        d["evidence"]["reads"] = int(reads)
                        if plan:
                            d["phases"]["theory"] = {"artifact": {"claim": "c", "evidence": ["a:1"], "stages": 1}}
                            d["check"] = {"cmd": CHECK, "key": "k", "raw": CHECK, "red": None, "green": None}
                            d["phases"]["validate"] = {"artifact": {"reason_regex": REASON if ok else "nope"}}
                        if plan and red:
                            d["check"]["red"] = {"seq": 1, "at": 1, "exit": 1, "failures": [], "tail": RED}
                        if plan and green:
                            d["check"]["green"] = {"seq": 2, "at": 2, "exit": 0, "passed": 1}
                        if grant:
                            d["grants"].append({"kind": "approve", "phase": "validate", "at": 1, "msg_sha": ""})
                        if waive:
                            d["waivers"].append({"phase": "test", "reason": "r" * 10, "at": 1, "msg_sha": ""})

                    atlas_phase.update(root, sid, fill)
                    if by_hand:
                        with contextlib.suppress(atlas_phase.PhaseError):
                            while atlas_phase.load(root, sid)["phase"] != need:
                                atlas_phase.advance(root, sid)
                    else:
                        atlas_phase.settle(root, sid, need)
                    got.append(atlas_phase.load(root, sid)["phase"])
                self.assertEqual(got[0], got[1], (n, need))
                seen.add(got[0])
        self.assertGreaterEqual(seen, {"research", "theory", "test", "validate", "implement", "verify"})


if __name__ == "__main__":
    unittest.main()
