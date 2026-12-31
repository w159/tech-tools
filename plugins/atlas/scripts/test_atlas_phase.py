#!/usr/bin/env python3
"""Stage S1 tests: phase ledger library, CLI and contract (docs/plans/2026-12-21_phase-gates.md sections 1-3).

Written before the product code. Every test fails until scripts/atlas_phase.py exists and
contracts/operating-contract.json carries `phasePaths` and `rules.x`.

Assumptions the implementer must meet (spec leaves the signature open):
  * hook_init(root, sid, class_name=None, effort=None) -> doc; None/None means implement/medium.
  * update(root, sid, fn): fn(doc) mutates the doc in place (its return value is ignored or may be the doc).
  * The recall marker is read from <TMPDIR>/atlas-recall-gate/recall-<sid> (hooks/recall_gate.py:62,136),
    the key from $ATLAS_HOME/phase.key; both are read at call time, so tests set TMPDIR and ATLAS_HOME.
"""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.join(SCRIPTS, "..", "hooks"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_phase  # noqa: E402

PLUGIN = Path(SCRIPTS).parent
CONTRACT = json.loads((PLUGIN / "contracts" / "operating-contract.json").read_text())
SCOPE_MATRIX = json.loads((PLUGIN / "contracts" / "scope-matrix.json").read_text())
SID = "74161b4f-155d-4830-844d-2a66eac9c32b"
FULL = ["research", "theory", "test", "validate", "implement", "verify", "docs", "done"]
HOOK_ONLY = ["hook_init", "hook_note_read", "hook_capture_red", "hook_capture_green", "hook_grant", "hook_waive", "hook_note_verified", "hook_note_dispatch", "hook_note_code", "hook_widen"]


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        t = Path(self._tmp.name)
        self.root, self.home, self.tmpdir = t / "proj", t / "home", t / "tmp"
        for d in (self.root, self.home, self.tmpdir):
            d.mkdir()
        (self.root / "main.py").write_text("x = 1\n")  # an existing project, not a new product
        self.env = {**os.environ, "ATLAS_HOME": str(self.home), "TMPDIR": str(self.tmpdir)}
        for name in ("ATLAS_WORKER_NAME", "ATLAS_PHASE_GATE"):
            self.env.pop(name, None)
        p = mock.patch.dict(os.environ, {"ATLAS_HOME": str(self.home), "TMPDIR": str(self.tmpdir)})
        p.start()
        self.addCleanup(p.stop)

    # -- helpers --
    def cli(self, *args, sid=SID, session=True):
        argv = [sys.executable, os.path.join(SCRIPTS, "atlas_phase.py"), *args]
        if session:
            argv += ["--session", sid, "--root", str(self.root)]
        r = subprocess.run(argv, capture_output=True, text=True, env=self.env, timeout=60)
        return r.returncode, r.stdout, r.stderr

    def init(self, cls=None, effort=None, sid=SID):
        return atlas_phase.hook_init(str(self.root), sid, cls, effort)

    def mutate(self, fn, sid=SID):
        atlas_phase.update(str(self.root), sid, fn)

    def at(self, phase, cls=None, effort=None, extra=None):
        """Create a ledger and park it at `phase` with the earlier phases marked met."""
        self.init(cls, effort)

        def fn(doc):
            doc["phase"] = doc["display"] = phase
            for p in doc["path"][: doc["path"].index(phase)]:
                doc["phases"][p] = {"met": True, "at": 1, "artifact": {}}
            if extra:
                extra(doc)
            return doc

        self.mutate(fn)

    def marker(self, sid=SID):
        d = self.tmpdir / "atlas-recall-gate"
        d.mkdir(exist_ok=True)
        (d / f"recall-{sid}").write_text("1")

    def report_file(self):
        d = self.root / ".atlas" / ".run" / "board" / "reports"
        d.mkdir(parents=True, exist_ok=True)
        f = d / "explorer-0d76-1797843807456582000.txt"
        f.write_text("report")
        future = 4102444800  # 2100-01-01, so mtime >= created_at
        os.utime(f, (future, future))

    def doc(self):
        return atlas_phase.load(str(self.root), SID)


class LedgerTests(Base):
    def claude_mem(self, installed):
        """A project with, or a machine without, the claude-mem plugin and its server."""
        self.env["HOME"] = str(self.home)  # never the developer's own install
        if installed:
            (self.root / ".claude").mkdir()
            (self.root / ".claude" / "settings.json").write_text('{"enabledPlugins": {"claude-mem@m": true}}')
            (self.root / ".mcp.json").write_text('{"mcpServers": {"claude-mem": {"command": "x"}}}')

    def test_advance_research_needs_no_marker_when_claude_mem_is_not_installed(self):
        """Without the plugin no search can ever write the marker: the session could never edit a file."""
        self.claude_mem(False)
        self.init()
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)  # the read is still asked for
        self.assertNotIn("claude-mem", out + err)
        atlas_phase.hook_note_read(str(self.root), SID)
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced research -> theory", out)

    def test_advance_refuses_theory_without_recall_marker(self):
        self.claude_mem(True)
        self.init()
        self.report_file()  # a read is present, only the recall marker is missing
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET research", out + err)
        self.assertIn("supply:", out + err)
        self.assertEqual(self.doc()["phase"], "research")

    def test_advance_refuses_with_marker_but_no_read_or_report(self):
        self.init()
        self.marker()
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET research", out + err)

    def test_advance_research_ok_with_marker_and_report(self):
        self.init()
        self.marker()
        self.report_file()
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced research -> theory", out)
        self.assertEqual(self.doc()["phase"], "theory")
        self.assertTrue(atlas_phase.verify_sig(self.doc()))

    def test_advance_research_ok_with_marker_and_recorded_read(self):
        self.init()
        self.marker()
        atlas_phase.hook_note_read(str(self.root), SID)
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)

    def test_ledger_path_and_schema(self):
        doc = self.init()
        p = Path(atlas_phase.ledger_path(str(self.root), SID))
        self.assertEqual(p, self.root / ".atlas" / ".run" / "phase" / f"{SID}.json")
        self.assertTrue(p.is_file())
        on_disk = json.loads(p.read_text())
        for key in ("v", "session", "class", "effort", "path", "phase", "display", "created_at", "seq",
                    "phases", "grants", "waivers", "sig"):
            self.assertIn(key, on_disk)
        self.assertEqual(on_disk["v"], 1)
        self.assertEqual(on_disk["session"], SID)
        self.assertEqual(on_disk["phase"], "research")
        self.assertEqual(on_disk["path"], FULL)
        self.assertEqual(doc["sig"], on_disk["sig"])

    def test_no_scope_defaults_to_implement_medium(self):
        doc = self.init()
        self.assertEqual((doc["class"], doc["effort"]), ("implement", "medium"))

    def test_load_missing_returns_none(self):
        self.assertIsNone(atlas_phase.load(str(self.root), "no-such-session"))

    def test_session_id_is_sanitized_in_ledger_path(self):
        p = Path(atlas_phase.ledger_path(str(self.root), "../../evil/sid"))
        self.assertEqual(p.parent, self.root / ".atlas" / ".run" / "phase")

    def test_key_file_created_outside_project_mode_0600(self):
        self.init()
        key = self.home / "phase.key"
        self.assertTrue(key.is_file())
        self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600)

    def test_update_resigns_and_bumps_seq(self):
        self.init()
        before = self.doc()
        self.mutate(lambda d: d.update(effort="medium") or d)
        after = self.doc()
        self.assertEqual(after["effort"], "medium")
        self.assertGreater(after["seq"], before["seq"])
        self.assertNotEqual(after["sig"], before["sig"])
        self.assertTrue(atlas_phase.verify_sig(after))

    def test_phase_index(self):
        doc = self.init()
        self.assertEqual(atlas_phase.phase_index(doc, "research"), 0)
        self.assertEqual(atlas_phase.phase_index(doc, "implement"), 4)
        self.assertEqual(atlas_phase.phase_index(doc, "done"), 7)


class TamperTests(Base):
    def _hand_edit(self):
        p = Path(atlas_phase.ledger_path(str(self.root), SID))
        d = json.loads(p.read_text())
        d["phase"] = d["display"] = "implement"
        p.write_text(json.dumps(d))

    def test_hand_edited_ledger_fails_verify_sig(self):
        self.init()
        self._hand_edit()
        self.assertFalse(atlas_phase.verify_sig(self.doc()))

    def test_cli_exits_3_on_bad_signature_for_status_and_advance(self):
        self.init()
        self._hand_edit()
        for verb in ("status", "advance"):
            rc, out, err = self.cli(verb)
            self.assertEqual(rc, 3, f"{verb}: {out}{err}")

    def test_hand_added_grant_fails_verify_sig(self):
        self.at("validate")
        p = Path(atlas_phase.ledger_path(str(self.root), SID))
        d = json.loads(p.read_text())
        d["grants"].append({"kind": "approve", "phase": "validate", "at": 1, "msg_sha": "x"})
        p.write_text(json.dumps(d))
        self.assertFalse(atlas_phase.verify_sig(self.doc()))
        self.assertEqual(self.cli("advance")[0], 3)

    def test_signature_from_other_key_fails(self):
        self.init()
        (self.home / "phase.key").write_bytes(b"x" * 32)  # key replaced after signing
        self.assertFalse(atlas_phase.verify_sig(self.doc()))

    def test_hook_only_verbs_refused_with_exit_3(self):
        self.init()
        before = self.doc()
        for name in HOOK_ONLY:
            for spelling in (name, name.replace("_", "-")):
                rc, out, err = self.cli(spelling)
                self.assertEqual(rc, 3, f"{spelling}: {out}{err}")
                self.assertIn("hook-only: recorded from the real tool result or the owner's own message", out + err)
        self.assertEqual(self.doc(), before)


class CliBasicsTests(Base):
    def test_status_without_ledger_exits_2(self):
        rc, out, err = self.cli("status")
        self.assertEqual(rc, 2, out + err)

    def test_advance_without_ledger_exits_2(self):
        self.assertEqual(self.cli("advance")[0], 2)

    def test_unknown_verb_exits_2(self):
        self.init()
        self.assertEqual(self.cli("frobnicate")[0], 2)

    def test_status_stdout_form(self):
        self.init()
        rc, out, err = self.cli("status")
        self.assertEqual(rc, 0, err)
        line = out.strip().splitlines()[0]
        self.assertTrue(line.startswith("phase=research path=research>theory>test>validate>implement>verify>docs>done "), line)
        self.assertIn(" pending=", line)
        self.assertIn(" fix=", line)

    def test_status_json(self):
        self.init()
        rc, out, err = self.cli("status", "--json")
        self.assertEqual(rc, 0, err)
        body = json.loads(out)
        self.assertEqual(body["phase"], "research")


class TheoryTransitionTests(Base):
    def setUp(self):
        super().setUp()
        (self.root / "src").mkdir()
        (self.root / "src" / "a.py").write_text("one\ntwo\nthree\n")
        (self.root / "x").mkdir()
        (self.root / "x" / "test_a.py").write_text("def test_t():\n    assert False\n")
        self.cmd = "python3 -m pytest -q x/test_a.py::T::t"
        self.stages = self.root / "stages.json"
        self.at("theory")

    def write_stages(self, stages):
        self.stages.write_text(json.dumps(stages))

    def good_stages(self):
        return [{"id": "S1", "artifact": "src/a.py", "check": self.cmd}]

    def test_advance_refuses_theory_with_nothing_recorded(self):
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET theory", out + err)
        self.assertIn("record-theory", out + err)

    def test_record_theory_rejects_missing_file(self):
        rc, out, err = self.cli("record-theory", "--claim", "c", "--evidence", "src/nope.py:1")
        self.assertEqual(rc, 1, out + err)

    def test_record_theory_rejects_line_past_end_of_file(self):
        rc, out, err = self.cli("record-theory", "--claim", "c", "--evidence", "src/a.py:99")
        self.assertEqual(rc, 1, out + err)

    def test_record_theory_accepts_real_evidence(self):
        rc, out, err = self.cli("record-theory", "--claim", "c", "--evidence", "src/a.py:3", "src/a.py:1")
        self.assertEqual(rc, 0, out + err)
        art = self.doc()["phases"]["theory"]["artifact"]
        self.assertEqual(art["claim"], "c")
        self.assertEqual(len(art["evidence"]), 2)
        self.assertTrue(atlas_phase.verify_sig(self.doc()))

    def test_record_stages_requires_non_empty_check(self):
        self.write_stages([{"id": "S1", "artifact": "src/a.py", "check": ""}])
        rc, out, err = self.cli("record-stages", "--file", str(self.stages))
        self.assertEqual(rc, 1, out + err)

    def test_record_stages_accepts_stage_with_check(self):
        self.write_stages(self.good_stages())
        rc, out, err = self.cli("record-stages", "--file", str(self.stages))
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.doc()["phases"]["theory"]["artifact"]["stages"], 1)

    def test_name_check_rejects_command_that_is_not_a_runner(self):
        rc, out, err = self.cli("name-check", "--cmd", "echo ok")
        self.assertEqual(rc, 1, out + err)
        self.assertIsNone(self.doc().get("check") and self.doc()["check"].get("key"))

    def test_name_check_records_cmd_and_key(self):
        rc, out, err = self.cli("name-check", "--cmd", self.cmd)
        self.assertEqual(rc, 0, out + err)
        import atlas_quality

        check = self.doc()["check"]
        self.assertEqual(check["cmd"], self.cmd)
        self.assertEqual(check["key"], atlas_quality.command_key(self.cmd))

    def test_advance_ok_after_all_three_recorded(self):
        self.write_stages(self.good_stages())
        self.assertEqual(self.cli("record-theory", "--claim", "c", "--evidence", "src/a.py:2")[0], 0)
        self.assertEqual(self.cli("record-stages", "--file", str(self.stages))[0], 0)
        self.assertEqual(self.cli("name-check", "--cmd", self.cmd)[0], 0)
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced theory -> test", out)

    def test_advance_refuses_when_name_check_missing(self):
        self.write_stages(self.good_stages())
        self.cli("record-theory", "--claim", "c", "--evidence", "src/a.py:2")
        self.cli("record-stages", "--file", str(self.stages))
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("name-check", out + err)


class LaterTransitionTests(Base):
    CHECK = {"cmd": "python3 -m pytest -q x/test_a.py::T::t", "key": "k", "red": None, "green": None}
    RED = {"at": 100, "exit": 1, "passed": 0, "failed": 1,
           "failures": [{"test": "T::t", "text": "AssertionError: boom"}], "tool_use_id": "toolu_01"}

    def with_check(self, red=None, green=None):
        def fn(doc):
            doc["check"] = {**self.CHECK, "red": red, "green": green}

        return fn

    def test_only_this_sessions_team_holds_the_ledger(self):
        self.at("implement", extra=self.with_check(red=self.RED, green={"at": 200, "exit": 0}))
        d = self.root / ".atlas" / ".run" / "teams"
        d.mkdir(parents=True)
        team = {"members": [{"name": "implementer-9", "tools_profile": "edit"}]}

        def held(**record):
            (d / "t1.json").write_text(json.dumps({**team, **record}))
            missing = atlas_phase._missing(str(self.root), self.doc())
            return bool(missing and "implementer-9" in missing[0])

        with mock.patch.dict(os.environ):
            for name in ("ATLAS_LEAD_NAME", "ATLAS_WORKER_NAME"):
                os.environ.pop(name, None)
            import atlas_todo

            self.assertFalse(held(lead="lead-zzzzzz", source={"session": "another-session"}))
            self.assertTrue(held(lead="lead-zzzzzz", source={"session": SID}))
            self.assertTrue(held(lead=atlas_todo.lead_name(SID)))

    def test_test_to_validate_refuses_without_red(self):
        self.at("test", extra=self.with_check())
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET test", out + err)
        self.assertIn("supply:", out + err)

    def test_test_to_validate_ok_with_red(self):
        self.at("test", extra=self.with_check(red=self.RED))
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced test -> validate", out)

    def test_validate_refuses_high_effort_without_owner_grant(self):
        self.at("validate", "implement", "high", extra=self.with_check(red=self.RED))
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET validate", out + err)
        self.assertIn("validate: approve", out + err)

    def test_validate_ok_with_owner_grant(self):
        def extra(doc):
            self.with_check(red=self.RED)(doc)
            doc["grants"].append({"kind": "approve", "phase": "validate", "at": 200, "msg_sha": "abc"})

        self.at("validate", extra=extra)
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced validate -> implement", out)

    def test_record_validate_regex_must_match_red_failures(self):
        self.at("validate", effort="medium", extra=self.with_check(red=self.RED))
        rc, out, err = self.cli("record-validate", "--reason-regex", "KeyError")
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.cli("advance")[0], 1)

    def test_record_validate_matching_regex_lets_medium_effort_advance(self):
        self.at("validate", effort="medium", extra=self.with_check(red=self.RED))
        rc, out, err = self.cli("record-validate", "--reason-regex", "Assertion.*boom")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced validate -> implement", out)

    TAIL_RED = {**RED, "failures": [], "tail": "FAIL: test_x\nAssertionError: 3 != 4\nFAILED (failures=1)"}

    def test_record_validate_matches_the_tail_when_no_failures_were_parsed(self):
        self.at("validate", effort="medium", extra=self.with_check(red=self.TAIL_RED))
        self.assertEqual(self.cli("record-validate", "--reason-regex", "KeyError")[0], 1)
        self.assertEqual(self.cli("advance")[0], 1)
        rc, out, err = self.cli("record-validate", "--reason-regex", "AssertionError: 3 != 4")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.cli("advance")[0], 0)

    def test_record_validate_refuses_empty_and_empty_matching_regex(self):
        self.at("validate", effort="medium", extra=self.with_check(red=self.TAIL_RED))
        for rx in ("", ".*", "x*", "(?:)"):
            with self.subTest(rx=rx):
                self.assertEqual(self.cli("record-validate", "--reason-regex", rx)[0], 1)
        self.assertEqual(self.cli("advance")[0], 1)

    def test_verify_not_met_and_status_name_both_verifier_routes(self):
        self.at("verify", extra=self.with_check(red=self.RED))
        rc, out, err = self.cli("advance")
        for text in (out + err, self.cli("status")[1]):
            self.assertIn("verifier seat", text)
            self.assertIn("in-process atlas:verifier", text)

    def test_implement_to_verify_refuses_without_green(self):
        self.at("implement", extra=self.with_check(red=self.RED))
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET implement", out + err)

    def test_implement_to_verify_refuses_green_older_than_red(self):
        green = {"at": 50, "exit": 0, "passed": 1, "failed": 0, "tool_use_id": "toolu_02"}
        self.at("implement", extra=self.with_check(red=self.RED, green=green))
        self.assertEqual(self.cli("advance")[0], 1)

    def test_implement_to_verify_ok_with_green_after_red(self):
        green = {"at": 300, "exit": 0, "passed": 1, "failed": 0, "tool_use_id": "toolu_02"}
        self.at("implement", extra=self.with_check(red=self.RED, green=green))
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced implement -> verify", out)

    def test_implement_to_verify_same_second_green_after_red_by_seq(self):
        red = {**self.RED, "at": 100, "seq": 5}
        green = {"at": 100, "exit": 0, "passed": 1, "failed": 0, "tool_use_id": "toolu_02", "seq": 6}
        self.at("implement", extra=self.with_check(red=red, green=green))
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)

    def test_implement_to_verify_refuses_green_before_red_by_seq(self):
        red = {**self.RED, "at": 100, "seq": 6}
        green = {"at": 100, "exit": 0, "passed": 1, "failed": 0, "tool_use_id": "toolu_02", "seq": 5}
        self.at("implement", extra=self.with_check(red=red, green=green))
        self.assertEqual(self.cli("advance")[0], 1)

    def test_verify_to_docs_refuses_without_verified_finding(self):
        self.at("verify", extra=self.with_check(red=self.RED, green={"at": 300, "exit": 0, "passed": 1, "failed": 0}))
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET verify", out + err)
        self.assertIn("atlas_finding.py", out + err)

    def _verify_with_row(self, stamped_by, issue=False, sign=True, edit=None):
        """A verified row as atlas_finding.py would write it; issue=True gives stamped_by an owner token."""
        import atlas_todo
        self.at("verify", extra=self.with_check(red=self.RED, green={"at": 300, "exit": 0, "passed": 1, "failed": 0}))
        d = self.root / ".atlas" / ".run"
        d.mkdir(parents=True, exist_ok=True)
        if issue:
            atlas_todo.issue_owner_token(str(self.root), stamped_by)
        row = {"id": "x", "status": "verified", "stamped_by": stamped_by, "verified_at": "2026-12-21T00:00:00+00:00"}
        if sign:
            row["sig"] = atlas_phase.sign_row(row)
        row.update(edit or {})
        (d / "findings.json").write_text(json.dumps([row]))
        return self.cli("advance")

    def test_verify_to_docs_refuses_lead_stamped_row(self):
        rc, out, err = self._verify_with_row("lead")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET verify", out + err)

    def test_verify_to_docs_refuses_implementer_stamped_row(self):
        rc, out, err = self._verify_with_row("implementer-1234", issue=True)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT MET verify", out + err)

    def test_verify_to_docs_accepts_token_verified_signed_verifier_row(self):
        rc, out, err = self._verify_with_row("verifier-5620", issue=True)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced verify -> docs", out)

    def test_verify_to_docs_refuses_verifier_name_without_issued_token(self):
        rc, out, err = self._verify_with_row("verifier-5620")
        self.assertEqual(rc, 1, out + err)

    def test_verify_to_docs_refuses_atlas_verifier_name(self):
        rc, out, err = self._verify_with_row("atlas:verifier", issue=True)
        self.assertEqual(rc, 1, out + err)

    def test_verify_to_docs_refuses_hand_written_unsigned_row(self):
        rc, out, err = self._verify_with_row("verifier-5620", issue=True, sign=False)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("through atlas_finding.py", out + err)

    def test_verify_to_docs_refuses_row_edited_after_signing(self):
        for edit in ({"stamped_by": "verifier-9999"}, {"status": "verified", "id": "y"}, {"verified_at": "2027-01-01T00:00:00+00:00"}):
            rc, out, err = self._verify_with_row("verifier-5620", issue=True, edit=edit)
            if "stamped_by" in edit:
                import atlas_todo
                atlas_todo.issue_owner_token(str(self.root), "verifier-9999")
                rc, out, err = self.cli("advance")
            self.assertEqual(rc, 1, (edit, out, err))

    def _row_with_note(self, row_id="x", note_id="x", sign=True, stamped_by="lead", status="verified"):
        """A lead-stamped (in-process verifier) row, plus a hook_note_verified ledger entry for note_id."""
        self.at("verify", extra=self.with_check(red=self.RED, green={"at": 300, "exit": 0, "passed": 1, "failed": 0}))
        d = self.root / ".atlas" / ".run"
        d.mkdir(parents=True, exist_ok=True)
        row = {"id": row_id, "status": status, "stamped_by": stamped_by, "verified_at": "2026-12-21T00:00:00+00:00"}
        if sign:
            row["sig"] = atlas_phase.sign_row(row)
        (d / "findings.json").write_text(json.dumps([row]))
        if note_id:
            atlas_phase.hook_note_verified(str(self.root), SID, note_id, "agent-1", "toolu_9")
        return self.cli("advance")

    def test_hook_note_verified_records_id_agent_time_and_tool_use_id(self):
        self.init()
        atlas_phase.hook_note_verified(str(self.root), SID, "x", "agent-1", "toolu_9")
        e = atlas_phase.load(str(self.root), SID)["verified"][0]
        self.assertEqual((e["id"], e["agent_id"], e["tool_use_id"]), ("x", "agent-1", "toolu_9"))
        self.assertIn("at", e)

    def test_in_process_verifier_row_with_ledger_entry_advances(self):
        rc, out, err = self._row_with_note()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("advanced verify -> docs", out)

    def test_lead_row_without_ledger_entry_does_not_advance(self):
        self.assertEqual(self._row_with_note(note_id=None)[0], 1)

    def test_ledger_entry_for_a_different_finding_id_does_not_advance(self):
        self.assertEqual(self._row_with_note(row_id="x", note_id="y")[0], 1)

    def test_ledger_entry_with_unsigned_row_does_not_advance(self):
        self.assertEqual(self._row_with_note(sign=False)[0], 1)

    def test_ledger_entry_with_non_verified_row_does_not_advance(self):
        self.assertEqual(self._row_with_note(status="rejected")[0], 1)

    def _finding_cli(self, worker, token=None):
        env = {k: v for k, v in self.env.items() if k not in ("ATLAS_WORKER_NAME", "ATLAS_OWNER_TOKEN")}
        env.update(ATLAS_WORKER_NAME=worker, ATLAS_PROJECT_ROOT=str(self.root))
        if token:
            env["ATLAS_OWNER_TOKEN"] = token
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "atlas_finding.py"), "--root", str(self.root), "--id", "x",
                               "--status", "verified", "--title", "t", "--evidence", "e", "--reproduction", "r"],
                              capture_output=True, text=True, env=env, timeout=60)

    def test_env_name_forgery_does_not_advance(self):
        for name in ("verifier-5620", "atlas:verifier"):
            self.at("verify", extra=self.with_check(red=self.RED, green={"at": 300, "exit": 0, "passed": 1, "failed": 0}))
            self.assertEqual(self._finding_cli(name).returncode, 0)
            rows = json.loads((self.root / ".atlas" / ".run" / "findings.json").read_text())
            self.assertEqual(rows[-1]["stamped_by"], "lead", name)
            self.assertEqual(self.cli("advance")[0], 1, name)

    def test_real_seat_through_atlas_finding_advances(self):
        import atlas_todo
        self.at("verify", extra=self.with_check(red=self.RED, green={"at": 300, "exit": 0, "passed": 1, "failed": 0}))
        tok = atlas_todo.issue_owner_token(str(self.root), "verifier-5620")
        self.assertEqual(self._finding_cli("verifier-5620", tok).returncode, 0)
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)


class ReclassTests(Base):
    def test_reclass_lengthens_read_to_full(self):
        self.init("audit", "medium")
        self.assertEqual(self.doc()["path"], ["research", "done"])
        rc, out, err = self.cli("reclass", "--class", "implement")
        self.assertEqual(rc, 0, out + err)
        doc = self.doc()
        self.assertEqual(doc["class"], "implement")
        self.assertEqual(doc["path"], FULL)
        self.assertTrue(atlas_phase.verify_sig(doc))

    def test_reclass_refuses_to_shorten(self):
        self.init("implement", "high")
        rc, out, err = self.cli("reclass", "--class", "audit")
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.doc()["path"], FULL)
        self.assertEqual(self.doc()["class"], "implement")

    def test_reclass_effort_option(self):
        self.init("audit", "medium")
        rc, out, err = self.cli("reclass", "--class", "fix", "--effort", "high")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.doc()["effort"], "high")

    def test_reclass_unknown_class_refused(self):
        self.init()
        self.assertEqual(self.cli("reclass", "--class", "banana")[0], 1)


class PathTests(Base):
    def test_every_class_ledger_uses_its_contract_path(self):
        pp = CONTRACT["phasePaths"]
        for cls, key in pp["classPath"].items():
            with self.subTest(cls=cls):
                sid = f"sid-{cls}"
                doc = atlas_phase.hook_init(str(self.root), sid, cls, "medium")
                self.assertEqual(doc["path"], pp["paths"][key])

    def test_audit_class_cannot_reach_implement(self):
        self.init("audit", "medium")
        self.assertNotIn("implement", self.doc()["path"])
        self.marker()
        self.report_file()
        self.assertEqual(self.cli("advance")[0], 0)
        self.assertEqual(self.doc()["phase"], "done")
        self.assertEqual(self.cli("advance")[0], 1)  # nothing past done
        self.assertIsNotNone(atlas_phase.check_spawn(str(self.root), SID, ["implementer"]))


class CheckSpawnTests(Base):
    def spawn(self, roles, sid=SID):
        return atlas_phase.check_spawn(str(self.root), sid, roles)

    def test_no_ledger_allows(self):
        self.assertIsNone(self.spawn(["implementer"]))

    def test_read_only_roles_allowed_at_research(self):
        self.init()
        self.assertIsNone(self.spawn(["explorer", "planner"]))

    def test_each_seat_min_phase_denied_one_phase_early(self):
        pp = CONTRACT["phasePaths"]["seatMinPhase"]
        self.assertEqual(set(pp), {"implementer", "test-engineer", "docs-curator", "verifier"})
        for role, need in pp.items():
            idx = FULL.index(need)
            with self.subTest(role=role):
                self.at(FULL[idx - 1])
                text = self.spawn([role])
                self.assertIsInstance(text, str)
                self.assertIn(f"needs ledger phase `{need}`", text)
                self.assertIn(f"`{FULL[idx - 1]}`", text)
                self.assertIn("Supply it:", text)

    def test_each_seat_min_phase_allowed_at_its_phase(self):
        for role, need in CONTRACT["phasePaths"]["seatMinPhase"].items():
            with self.subTest(role=role):
                self.at(need)
                self.assertIsNone(self.spawn([role]))

    def test_team_needs_the_highest_phase(self):
        self.at("test")
        text = self.spawn(["test-engineer", "implementer"])
        self.assertIn("needs ledger phase `implement`", text)

    def test_tampered_ledger_does_not_allow_a_spawn_by_forging_phase(self):
        self.init()
        p = Path(atlas_phase.ledger_path(str(self.root), SID))
        d = json.loads(p.read_text())
        d["phase"] = d["display"] = "implement"
        p.write_text(json.dumps(d))
        self.assertIsNotNone(self.spawn(["implementer"]))


class ContractTests(unittest.TestCase):
    def test_phase_paths_block(self):
        pp = CONTRACT["phasePaths"]
        self.assertEqual(pp["paths"]["full"], FULL)
        self.assertEqual(pp["paths"]["read"], ["research", "done"])
        self.assertEqual(pp["paths"]["verify"], ["research", "verify", "done"])
        self.assertEqual(pp["paths"]["docs"], ["research", "theory", "docs", "done"])
        self.assertEqual(pp["seatMinPhase"], {"implementer": "implement", "test-engineer": "test",
                                              "docs-curator": "docs", "verifier": "verify"})
        self.assertEqual(pp["validateOwnerEfforts"], ["high"])
        self.assertEqual(pp["lowEffortPlanMinStages"], 1)
        self.assertEqual(pp["defaultStages"], 2)

    def test_class_path_covers_every_scope_matrix_class(self):
        pp = CONTRACT["phasePaths"]
        self.assertEqual(set(pp["classPath"]), set(SCOPE_MATRIX["classes"]))
        for cls in ("implement", "fix", "db", "test", "ui-test"):
            self.assertEqual(pp["classPath"][cls], "full")
        for cls in ("audit", "db-audit"):
            self.assertEqual(pp["classPath"][cls], "read")
        self.assertEqual(pp["classPath"]["verify"], "verify")
        self.assertEqual(pp["classPath"]["docs"], "docs")

    def test_read_classes_never_reach_implement(self):
        pp = CONTRACT["phasePaths"]
        for cls, key in pp["classPath"].items():
            if key == "read":
                self.assertNotIn("implement", pp["paths"][key], cls)

    def test_rules_x_present(self):
        x = CONTRACT["rules"]["x"]
        self.assertEqual(x["name"], "header ahead of ledger")
        self.assertEqual(x["label"], "Header matches ledger")
        self.assertEqual(x["fix"], "correct the header phase or supply the artifact")
        self.assertEqual(x["lesson"], "The header shows the ledger phase; it cannot move it.")
        self.assertIs(x["stopOnly"], True)


class FailClosedTests(Base):
    DENY = ("DENY (phase gate) - the phase ledger does not verify (edited, emptied or corrupt). "
            "It resets to research on the owner's next message; nothing can be spawned or edited until then.")

    def denied_text(self):
        return '%s Check it with: python3 "%s" status --session %s.' % (
            self.DENY, os.path.join(SCRIPTS, "atlas_phase.py"), SID)

    def lp(self):
        return Path(atlas_phase.ledger_path(str(self.root), SID))

    def seen(self):
        return self.home / "phase-seen" / SID

    def check(self):
        return atlas_phase.load_checked(str(self.root), SID)

    def spawn(self, roles):
        return atlas_phase.check_spawn(str(self.root), SID, roles)

    def test_corrupt_json_is_tampered(self):
        self.init()
        self.lp().write_text("{not json")
        self.assertEqual(self.check(), (None, "tampered"))
        self.assertEqual(self.spawn(["explorer"]), self.denied_text())

    def test_empty_file_is_tampered(self):
        self.init()
        self.lp().write_text("")
        self.assertEqual(self.check(), (None, "tampered"))
        self.assertEqual(self.spawn(["explorer"]), self.denied_text())

    def test_empty_object_is_tampered(self):
        self.init()
        self.lp().write_text("{}")
        self.assertEqual(self.check(), (None, "tampered"))
        self.assertEqual(self.spawn(["implementer"]), self.denied_text())

    def test_stale_signature_is_tampered(self):
        self.init()
        d = json.loads(self.lp().read_text())
        d["phase"] = d["display"] = "implement"
        self.lp().write_text(json.dumps(d))
        self.assertEqual(self.check(), (None, "tampered"))
        self.assertEqual(self.spawn(["implementer"]), self.denied_text())

    def test_valid_ledger_is_ok(self):
        self.init()
        doc, status = self.check()
        self.assertEqual(status, "ok")
        self.assertEqual(doc["phase"], "research")

    def test_deleted_ledger_with_marker_is_lost_and_judged_as_research(self):
        self.init()
        self.assertTrue(self.seen().exists())
        self.lp().unlink()
        self.assertEqual(self.check(), (None, "lost"))
        self.assertIsNone(self.spawn(["explorer"]))
        text = self.spawn(["implementer"])
        self.assertIn("needs ledger phase `implement`", text)
        self.assertIn("`research`", text)

    def test_deleted_ledger_without_marker_is_absent(self):
        self.init()
        self.lp().unlink()
        self.seen().unlink()
        self.assertEqual(self.check(), (None, "absent"))
        self.assertIsNone(self.spawn(["implementer"]))

    def test_hook_init_after_loss_recreates_at_research_with_reset_note(self):
        self.at("implement")
        self.lp().unlink()
        doc = self.init()
        self.assertEqual(doc["phase"], "research")
        self.assertEqual(doc["resets"][-1]["why"], "lost")
        self.assertEqual(self.check()[1], "ok")

    def test_hook_init_after_tamper_resets_with_note(self):
        self.at("implement")
        self.lp().write_text("")
        doc = self.init()
        self.assertEqual(doc["phase"], "research")
        self.assertEqual(doc["resets"][-1]["why"], "tampered")

    def test_cli_status_prints_tampered_and_lost(self):
        self.init()
        self.lp().write_text("{}")
        rc, out, err = self.cli("status")
        self.assertEqual(rc, 3)
        self.assertIn("tampered", out + err)
        self.lp().unlink()
        rc, out, err = self.cli("status")
        self.assertEqual(rc, 3)
        self.assertIn("lost", out + err)

    def test_advance_into_docs_displays_verify(self):
        self.at("verify")
        fdir = self.root / ".atlas" / ".run"
        fdir.mkdir(parents=True, exist_ok=True)
        import atlas_todo
        atlas_todo.issue_owner_token(str(self.root), "verifier-1")
        row = {"id": "x", "status": "verified", "stamped_by": "verifier-1", "verified_at": "t"}
        row["sig"] = atlas_phase.sign_row(row)
        (fdir / "findings.json").write_text(json.dumps([row]))
        self.assertEqual(atlas_phase.advance(str(self.root), SID), ("verify", "docs"))
        doc = self.doc()
        self.assertEqual(doc["phase"], "docs")
        self.assertEqual(doc["display"], "verify")
        self.assertEqual(atlas_phase.display_phase(doc), "verify")

    def test_display_phase_maps_docs_even_when_display_says_docs(self):
        self.assertEqual(atlas_phase.display_phase({"phase": "docs", "display": "docs"}), "verify")
        self.assertEqual(atlas_phase.display_phase({"phase": "test", "display": "test"}), "test")
        self.assertEqual(atlas_phase.display_phase({"phase": "done"}), "done")

    def test_met_but_not_advanced_pending_text(self):
        self.init()
        self.marker()
        self.report_file()
        rc, out, err = self.cli("status")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("pending=artifact met: the ledger moves on by itself at your next edit or reply", out)
        self.assertIn("fix=none", out)


class DefectTests(Base):
    """18.3.1 ledger defects 2, 6, 8, 10, 11."""

    def test_empty_or_short_key_fails_closed(self):
        self.init()
        key = self.home / "phase.key"
        for data in (b"", b"x" * 31):
            with self.subTest(n=len(data)):
                key.write_bytes(data)
                with self.assertRaises(atlas_phase.PhaseError):
                    atlas_phase._key()
                self.assertFalse(atlas_phase.verify_sig(self.doc()))
                self.assertEqual(atlas_phase.load_checked(str(self.root), SID)[1], "tampered")
                self.assertFalse(atlas_phase.row_sig_ok({"sig": "x"}))

    def test_tampered_deny_names_the_status_command(self):
        self.init()
        Path(atlas_phase.ledger_path(str(self.root), SID)).write_text("{}")
        text = atlas_phase.check_spawn(str(self.root), SID, ["implementer"])
        self.assertIn(os.path.join(SCRIPTS, "atlas_phase.py") + '" status --session ' + SID, text)

    def test_verify_not_met_prints_the_absolute_finding_script(self):
        self.at("verify")
        miss = atlas_phase._missing(str(self.root), self.doc())
        self.assertIn(os.path.join(SCRIPTS, "atlas_finding.py"), miss[1])

    def test_reclass_never_lowers_effort(self):
        self.init("implement", "high")
        for effort in ("medium", "low"):
            rc, out, err = self.cli("reclass", "--class", "fix", "--effort", effort)
            self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.doc()["effort"], "high")

    def test_unclassified_read_only_session_reaches_done(self):
        self.at("theory")
        atlas_phase.hook_note_dispatch(str(self.root), SID, ["explorer"])
        rc, out, err = self.cli("advance")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.doc()["phase"], "done")
        self.assertNotIn("implement", self.doc()["path"])
        # reclassing back to a code path restarts at the first skipped gate, never past `implement`
        rc, out, err = self.cli("reclass", "--class", "implement")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.doc()["phase"], "theory")

    def test_edit_role_dispatch_or_explicit_class_keeps_the_full_path(self):
        self.at("theory")
        atlas_phase.hook_note_dispatch(str(self.root), SID, ["explorer", "implementer"])
        self.assertEqual(self.cli("advance")[0], 1)
        os.remove(atlas_phase.ledger_path(str(self.root), SID))
        os.remove(atlas_phase._seen_path(SID))
        self.at("theory", "implement", "high")
        atlas_phase.hook_note_dispatch(str(self.root), SID, ["explorer"])
        self.assertEqual(self.cli("advance")[0], 1)

    def test_owner_go_ahead_window(self):
        self.init()
        root = str(self.root)
        self.assertFalse(atlas_phase.owner_go_ahead(root, SID))
        atlas_phase.hook_grant(root, SID, "go_ahead", "", "sha")
        self.assertTrue(atlas_phase.owner_go_ahead(root, SID))
        self.mutate(lambda d: d["grants"][-1].update(at=d["grants"][-1]["at"] - 3600))
        self.assertFalse(atlas_phase.owner_go_ahead(root, SID))
        self.assertTrue(atlas_phase.owner_go_ahead(root, SID, within_s=7200))


if __name__ == "__main__":
    unittest.main()
