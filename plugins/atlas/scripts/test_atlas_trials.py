#!/usr/bin/env python3
"""atlas_trials: assignment, crediting, promote/retire/demote, priors, safety rules, CLI."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import _test_isolation  # noqa: F401,E402
import atlas_trials as T  # noqa: E402


def L(text, kind="assumption"):
    return {"text": text, "kind": kind, "source": "test"}


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        env = {k: v for k, v in os.environ.items() if not k.startswith("ATLAS_TRIALS")}
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def set_counts(self, lid, on, off, state="trial"):
        led = T.load(self.root)
        les = led["lessons"][lid]
        les["on"], les["off"], les["state"] = dict(on), dict(off), state
        T.save(self.root, led)

    def run_session(self, sid, clean):
        T.assign(self.root, sid)
        return T.credit(self.root, sid, clean)


class AssignmentTests(Base):
    def test_deterministic_and_roughly_half(self):
        T.sync(self.root, [L("lesson %d" % i) for i in range(200)])
        a = T.assign(self.root, "s1")
        self.assertEqual(a, T.assign(self.root, "s1"))
        self.assertTrue(70 <= len(a["on"]) <= 130, len(a["on"]))
        self.assertEqual(len(a["on"]) + len(a["off"]), 200)
        self.assertNotEqual(a, T.assign(self.root, "s2"))

    def test_pinned_never_held_out(self):
        T.sync(self.root, [L("user said no", "correction")])
        for i in range(50):
            a = T.assign(self.root, "s%d" % i)
            self.assertEqual(len(a["pinned"]), 1)
            self.assertEqual(a["off"] + a["on"], [])

    def test_proven_held_out_about_ten_percent(self):
        T.sync(self.root, [L("p%d" % i) for i in range(300)])
        led = T.load(self.root)
        for les in led["lessons"].values():
            les["state"] = "proven"
        T.save(self.root, led)
        a = T.assign(self.root, "s1")
        self.assertTrue(10 <= len(a["off"]) <= 55, len(a["off"]))

    def test_retired_never_on(self):
        (lid,) = T.sync(self.root, [L("x")])["lessons"]
        self.set_counts(lid, T._arm(), T._arm(), "retired")
        a = T.assign(self.root, "s1")
        self.assertEqual(a, {"on": [], "off": [], "pinned": []})


class CreditTests(Base):
    def test_idempotent(self):
        (lid,) = T.sync(self.root, [L("x")])["lessons"]
        T.assign(self.root, "s1")
        self.assertTrue(T.credit(self.root, "s1", True)["credited"])
        self.assertFalse(T.credit(self.root, "s1", True)["credited"])
        les = T.load(self.root)["lessons"][lid]
        self.assertEqual(les["on"]["runs"] + les["off"]["runs"], 1)

    def test_uncounted_moves_nothing(self):
        (lid,) = T.sync(self.root, [L("x")])["lessons"]
        T.assign(self.root, "s1")
        T.credit(self.root, "s1", True, counted=False)
        les = T.load(self.root)["lessons"][lid]
        self.assertEqual(les["on"]["runs"] + les["off"]["runs"], 0)

    def test_credited_ids_bounded(self):
        T.sync(self.root, [L("x")])
        for i in range(T.CREDITED_CAP + 20):
            self.run_session("s%d" % i, True)
        self.assertEqual(len(T.load(self.root)["credited"]), T.CREDITED_CAP)

    def test_pinned_counters_untouched(self):
        (lid,) = T.sync(self.root, [L("u", "correction")])["lessons"]
        self.run_session("s1", False)
        les = T.load(self.root)["lessons"][lid]
        self.assertEqual((les["on"]["runs"], les["off"]["runs"]), (0, 0))


class DecisionTests(Base):
    def one(self, on, off, state="trial", text="x", kind="assumption"):
        (lid,) = T.sync(self.root, [L(text, kind)])["lessons"]
        self.set_counts(lid, on, off, state)
        return lid

    def decide(self, lid):
        led = T.load(self.root)
        ch = T._decide(led, lid)
        T.save(self.root, led)
        return ch, T.load(self.root)["lessons"][lid]

    def test_promote(self):
        lid = self.one({"runs": 20, "clean": 19}, {"runs": 20, "clean": 8})
        ch, les = self.decide(lid)
        self.assertEqual(les["state"], "proven")
        self.assertEqual((ch or {}).get("to"), "proven")

    def test_harmful_retire(self):
        lid = self.one({"runs": 20, "clean": 3}, {"runs": 20, "clean": 19})
        _, les = self.decide(lid)
        self.assertEqual((les["state"], les["reason"]), ("retired", "harmful"))

    def test_chance_gap_is_not_harmful(self):
        # 12 on / 8 off with a modest gap: the old 0.25 line retired this null lesson as harmful.
        lid = self.one({"runs": 12, "clean": 6}, {"runs": 8, "clean": 6})
        _, les = self.decide(lid)
        self.assertEqual(les["state"], "trial")

    def test_retire_and_demote_env_overrides(self):
        lid = self.one({"runs": 12, "clean": 6}, {"runs": 8, "clean": 6})
        with mock.patch.dict(os.environ, {"ATLAS_TRIALS_RETIRE_AT": "0.25"}):
            _, les = self.decide(lid)
        self.assertEqual((les["state"], les["reason"]), ("retired", "harmful"))
        lid2 = T.lesson_id("y")
        T.sync(self.root, [L("y")])
        self.set_counts(lid2, {"runs": 20, "clean": 13}, {"runs": 20, "clean": 11}, "proven")
        with mock.patch.dict(os.environ, {"ATLAS_TRIALS_DEMOTE_BELOW": "0.95"}):
            _, les2 = self.decide(lid2)
        self.assertEqual(les2["state"], "trial")

    def test_futile_retire_at_max(self):
        # p_better 0.38 at 40 total runs: below the futility line, retired.
        lid = self.one({"runs": 20, "clean": 11}, {"runs": 20, "clean": 12})
        _, les = self.decide(lid)
        self.assertEqual((les["state"], les["reason"]), ("retired", "no measured lift"))

    def test_leaning_helpful_survives_max_and_retires_at_hard_cap(self):
        # p_better 0.74 at 40 runs: neither promoted nor futile, so it stays on trial.
        lid = self.one({"runs": 20, "clean": 13}, {"runs": 20, "clean": 11})
        ch, les = self.decide(lid)
        self.assertEqual((ch, les["state"]), (None, "trial"))
        # Same lean at 3 x MAX total runs (p_better 0.77): the hard cap retires it.
        self.set_counts(lid, {"runs": 60, "clean": 38}, {"runs": 60, "clean": 34})
        _, les = self.decide(lid)
        self.assertEqual((les["state"], les["reason"]), ("retired", "no measured lift"))

    def test_hard_cap_env_override(self):
        lid = self.one({"runs": 20, "clean": 13}, {"runs": 20, "clean": 11})
        with mock.patch.dict(os.environ, {"ATLAS_TRIALS_HARD_MAX": "40"}):
            _, les = self.decide(lid)
        self.assertEqual((les["state"], les["reason"]), ("retired", "no measured lift"))

    def test_waits_below_min_runs(self):
        lid = self.one({"runs": 5, "clean": 5}, {"runs": 5, "clean": 0})
        ch, les = self.decide(lid)
        self.assertIsNone(ch)
        self.assertEqual(les["state"], "trial")

    def test_demote_keeps_counters(self):
        lid = self.one({"runs": 20, "clean": 10}, {"runs": 10, "clean": 6}, "proven")
        _, les = self.decide(lid)
        self.assertEqual(les["state"], "trial")
        self.assertEqual(les["on"], {"runs": 20, "clean": 10})
        self.assertEqual(les["history"][-1]["to"], "trial")

    def test_end_to_end_credit_promotes(self):
        (lid,) = T.sync(self.root, [L("helpful")])["lessons"]
        i = 0
        while T.load(self.root)["lessons"][lid]["state"] == "trial" and i < 300:
            sid = "s%d" % i
            a = T.assign(self.root, sid)
            T.credit(self.root, sid, lid in a["on"])  # clean exactly when the lesson was on
            i += 1
        self.assertEqual(T.load(self.root)["lessons"][lid]["state"], "proven")

    def test_kind_prior_moves_new_lesson(self):
        sample = {"runs": 6, "clean": 4}
        base = self.one(sample, sample, text="new", kind="fresh")
        led = T.load(self.root)
        p0 = T.p_better(led, led["lessons"][base])
        led["kinds"]["fresh"] = {"on": {"runs": 40, "clean": 38}, "off": {"runs": 40, "clean": 10}}
        p1 = T.p_better(led, led["lessons"][base])
        self.assertAlmostEqual(p0, 0.5, delta=0.01)
        self.assertGreater(p1, p0 + 0.1)

    def test_decision_pools_into_kind(self):
        lid = self.one({"runs": 20, "clean": 19}, {"runs": 20, "clean": 8})
        self.decide(lid)
        self.assertEqual(T.load(self.root)["kinds"]["assumption"]["on"], {"runs": 20, "clean": 19})

    def test_no_decided_lessons_is_flat_prior(self):
        self.assertEqual(T._prior(T._empty(), "x", "on"), (1.0, 1.0))


class SyncAndSafetyTests(Base):
    def test_retired_not_resurrected(self):
        (lid,) = T.sync(self.root, [L("x")])["lessons"]
        self.set_counts(lid, T._arm(), T._arm(), "retired")
        led = T.sync(self.root, [L("  X  ")])
        self.assertEqual(led["lessons"][lid]["state"], "retired")

    def test_correction_starts_pinned(self):
        led = T.sync(self.root, [L("u", "correction"), L("m")])
        self.assertEqual(sorted(l["state"] for l in led["lessons"].values()), ["pinned", "trial"])

    def test_off_passthrough(self):
        lessons = [L("a"), L("b")]
        with mock.patch.dict(os.environ, {"ATLAS_TRIALS": "off"}):
            self.assertIs(T.select(self.root, "s1", lessons), lessons)
        self.assertEqual(snapshot(self.root), {})

    def test_select_returns_subset(self):
        lessons = [L("lesson %d" % i) for i in range(40)] + [L("fixed", "correction")]
        got = T.select(self.root, "s1", lessons)
        self.assertIn("fixed", [x["text"] for x in got])
        self.assertTrue(10 < len(got) < 35)

    def test_corrupt_ledger_recovers(self):
        p = T.ledger_path(self.root)
        p.parent.mkdir(parents=True)
        for junk in ("{not json", "[1]", '{"lessons": []}'):
            p.write_text(junk)
            self.assertEqual(T.load(self.root)["lessons"], {})
            T.select(self.root, "s1", [L("a")])  # must not raise
            self.assertEqual(len(T.load(self.root)["lessons"]), 1)
        p.write_text("{not json")
        T.sync(self.root, [L("a")])
        self.assertEqual(len(json.loads(p.read_text())["lessons"]), 1)

    def test_writes_only_allowed_paths_and_no_temp_left(self):
        T.select(self.root, "s1", [L("a"), L("u", "correction")])
        T.credit(self.root, "s1", True)
        T.credit(self.root, "../../evil", True)
        files = sorted(snapshot(self.root))
        for f in files:
            self.assertTrue(f in (".atlas/memory/trials.json", ".atlas/memory/trials.lock") or f.startswith(".atlas/.run/trials/"), f)
            self.assertFalse(Path(f).name.startswith(".tmp-"), f)
        self.assertFalse(any(x in f for f in files for x in ("SKILL.md", "agents/", "commands/", "hooks")))

    def test_session_id_cannot_escape(self):
        T.sync(self.root, [L("a")])
        T.assign(self.root, "../../../escape")
        self.assertEqual(sorted(snapshot(self.root)), [".atlas/.run/trials/.._.._.._escape.json", ".atlas/memory/trials.json", ".atlas/memory/trials.lock"])

    def test_atomic_write_failure_keeps_old_ledger(self):
        T.sync(self.root, [L("a")])
        before = T.ledger_path(self.root).read_bytes()
        with mock.patch("os.replace", side_effect=OSError("boom")):
            self.assertEqual(T.sync(self.root, [L("b")])["lessons"].keys() >= set(), True)
        self.assertEqual(T.ledger_path(self.root).read_bytes(), before)

    def test_boot_line(self):
        T.sync(self.root, [L("a"), L("b"), L("u", "correction")])
        line = T.boot_line(self.root, "s1")
        self.assertTrue(line.isascii() and len(line) < 160 and "\n" not in line)
        self.assertTrue(line.startswith("atlas trials: 0 proven, 2 on trial ("))
        self.assertTrue(line.endswith("0 retired, 1 pinned"))


class CliTests(Base):
    def cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = T.main(["--root", self.root, *args])
        return rc, buf.getvalue()

    def test_status_missing_ledger(self):
        rc, out = self.cli("status", "--json")
        self.assertEqual((rc, json.loads(out)), (0, {"proven": 0, "trial": 0, "retired": 0, "pinned": 0}))
        self.assertEqual(snapshot(self.root), {})

    def test_explain_pin_retire_revive(self):
        (lid,) = T.sync(self.root, [L("x")])["lessons"]
        rc, out = self.cli("explain", lid)
        e = json.loads(out)
        self.assertEqual((rc, e["state"], e["p_better"]), (0, "trial", 0.5))
        self.assertEqual(self.cli("explain", "nope")[0], 1)
        self.cli("pin", lid)
        self.assertEqual(T.load(self.root)["lessons"][lid]["state"], "pinned")
        self.cli("retire", lid, "--reason", "stale")
        les = T.load(self.root)["lessons"][lid]
        self.assertEqual((les["state"], les["reason"]), ("retired", "stale"))
        les["on"]["runs"] = 5
        T.save(self.root, {**T.load(self.root), "lessons": {lid: les}})
        self.cli("revive", lid)
        les = T.load(self.root)["lessons"][lid]
        self.assertEqual((les["state"], les["on"]["runs"]), ("trial", 0))

    def test_cli_credit(self):
        T.sync(self.root, [L("x")])
        T.assign(self.root, "s1")
        _, out = self.cli("credit", "--session", "s1", "--dirty")
        self.assertTrue(json.loads(out)["credited"])


class LockAndShownTests(Base):
    def test_interleaved_credits_for_different_sessions_both_land(self):
        (lid,) = T.sync(self.root, [L("x")])["lessons"]
        T.assign(self.root, "a")
        T.assign(self.root, "b")
        real_save = T.save

        def slow_save(root, ledger):
            time.sleep(0.05)  # widen the load-modify-save window so unlocked writers collide
            real_save(root, ledger)

        with mock.patch.object(T, "save", slow_save):
            ts = [threading.Thread(target=T.credit, args=(self.root, s, True)) for s in ("a", "b")]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        les = T.load(self.root)["lessons"][lid]
        self.assertEqual(les["on"]["runs"] + les["off"]["runs"], 2)
        self.assertEqual(sorted(T.load(self.root)["credited"]), ["a", "b"])

    def test_set_shown_drops_unshown_on_lessons_only(self):
        T.sync(self.root, [L("lesson %d" % i) for i in range(40)] + [L("fix", "correction")])
        a = T.assign(self.root, "s1")
        keep = a["on"][:1]
        T.set_shown(self.root, "s1", keep)
        b = json.loads(T._session_file(self.root, "s1").read_text())
        self.assertEqual(b["on"], keep)
        self.assertEqual(b["off"], a["off"])
        self.assertEqual(b["pinned"], a["pinned"])


class PinFragmentOutcomeTests(Base):
    def cli(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = T.main(["--root", self.root, *argv])
        return rc, buf.getvalue()

    def test_unpin_moves_a_pinned_lesson_to_trial_and_retire_works_on_pinned(self):
        (a, b) = T.sync(self.root, [L("fix a", "correction"), L("fix b", "correction")])["lessons"]
        self.assertEqual(self.cli("unpin", a)[0], 0)
        self.assertEqual(T.load(self.root)["lessons"][a]["state"], "trial")
        self.assertEqual(self.cli("retire", b, "--reason", "wrong")[0], 0)
        les = T.load(self.root)["lessons"][b]
        self.assertEqual((les["state"], les["reason"]), ("retired", "wrong"))

    def test_unpin_refuses_a_lesson_that_is_not_pinned(self):
        (lid,) = T.sync(self.root, [L("plain")])["lessons"]
        with self.assertRaises(SystemExit):
            self.cli("unpin", lid)

    def test_fragments_are_retired_by_sync_new_and_existing(self):
        frag = "User correction (p): - **Fix:** the phrase now needs a verb"
        self.assertTrue(T.is_fragment(frag))
        self.assertTrue(T.is_fragment("**Fix:** x"))
        self.assertFalse(T.is_fragment("User correction (p): never skip the verify step"))
        led = T.sync(self.root, [L(frag, "correction"), L("a real lesson")])
        by_text = {v["text"]: v for v in led["lessons"].values()}
        self.assertEqual((by_text[frag]["state"], by_text[frag]["reason"]), ("retired", "fragment"))
        self.assertEqual(by_text["a real lesson"]["state"], "trial")
        # an existing on-trial fragment is retired on the next sync
        old = T.load(self.root)
        old["lessons"][T.lesson_id(frag)].update(state="trial", reason="")
        T.save(self.root, old)
        T.sync(self.root, [L(frag, "correction")])
        self.assertEqual(T.load(self.root)["lessons"][T.lesson_id(frag)]["state"], "retired")
        T.assign(self.root, "s1")
        self.assertNotIn(T.lesson_id(frag), T.assign(self.root, "s1")["on"] + T.assign(self.root, "s1")["off"])

    def test_credit_judges_each_kind_on_its_own_outcome(self):
        T.sync(self.root, [L("asm %d" % i) for i in range(30)] + [L("oth %d" % i, "other") for i in range(30)])
        T.assign(self.root, "s1")
        # session is dirty overall; assumption lessons were fine, other kinds fall back to clean
        T.credit(self.root, "s1", False, outcomes={"assumption": True})
        for les in T.load(self.root)["lessons"].values():
            runs = les["on"]["runs"] + les["off"]["runs"]
            clean = les["on"]["clean"] + les["off"]["clean"]
            self.assertEqual(clean, runs if les["kind"] == "assumption" else 0)

    def test_credit_judges_a_lesson_on_the_topic_it_names(self):
        T.sync(self.root, [L("keep the test ratchet green", "other"), L("plain note", "other")])
        T.assign(self.root, "s1")
        # session dirty overall, but ratchet never fired: the ratchet lesson is clean, the other is not
        T.credit(self.root, "s1", False, outcomes={"topic:ratchet": True})
        for les in T.load(self.root)["lessons"].values():
            clean = les["on"]["clean"] + les["off"]["clean"]
            self.assertEqual(clean, 1 if "ratchet" in les["text"] else 0)

    def test_credit_without_outcomes_is_unchanged(self):
        (lid,) = T.sync(self.root, [L("x")])["lessons"]
        T.assign(self.root, "s1")
        T.credit(self.root, "s1", True)
        les = T.load(self.root)["lessons"][lid]
        self.assertEqual(les["on"]["clean"] + les["off"]["clean"], 1)


class GateAblationTest(Base):
    """R016: a gate condition rides the same randomized on/off trial as a lesson."""

    def test_arms_are_stable_per_session_and_both_occur(self):
        arms = {T.gate_on(self.root, "s%d" % i, "ratchet") for i in range(40)}
        self.assertEqual(arms, {True, False})
        self.assertEqual(T.gate_on(self.root, "s3", "ratchet"), T.gate_on(self.root, "s3", "ratchet"))

    def test_credit_counts_the_gate_arm_and_retires_a_gate_with_no_effect(self):
        for i in range(60):
            T.gate_on(self.root, "s%d" % i, "ratchet")
            T.credit(self.root, "s%d" % i, True)  # every session clean in both arms: no effect
        (les,) = [v for v in T.load(self.root)["lessons"].values() if v["kind"] == "gate"]
        self.assertEqual(les["state"], "retired")
        self.assertGreaterEqual(les["on"]["runs"], 1)
        self.assertGreaterEqual(les["off"]["runs"], 1)
        # retired: the condition no longer enforces in any session
        self.assertFalse(any(T.gate_on(self.root, "n%d" % i, "ratchet") for i in range(20)))

    def test_assign_after_gate_on_keeps_the_gate_arm_and_lessons_skip_gates(self):
        T.sync(self.root, [L("a lesson")])
        T.gate_on(self.root, "s1", "ratchet")
        a = T.assign(self.root, "s1")
        self.assertEqual(len(a["on"]) + len(a["off"]), 1)
        self.assertEqual(len(json.loads(T._session_file(self.root, "s1").read_text())["gates"]["on"] + json.loads(T._session_file(self.root, "s1").read_text())["gates"]["off"]), 1)

    def test_disabled_engine_always_enforces(self):
        with mock.patch.dict(os.environ, {"ATLAS_TRIALS": "off"}):
            self.assertTrue(all(T.gate_on(self.root, "s%d" % i, "ratchet") for i in range(20)))


class LiftReportTest(Base):
    """R017: on/off clean rates per lesson and for the whole set, shown once 50 sessions are counted."""

    def _ledger(self, sessions):
        T.sync(self.root, [L("lesson one"), L("lesson two")])
        ids = sorted(T.load(self.root)["lessons"])
        self.set_counts(ids[0], {"runs": 30, "clean": 24}, {"runs": 20, "clean": 10})
        self.set_counts(ids[1], {"runs": 10, "clean": 5}, {"runs": 40, "clean": 30})
        led = T.load(self.root)
        led["credited"] = ["s%d" % i for i in range(sessions)]
        T.save(self.root, led)
        return ids

    def test_report_pending_below_50_sessions(self):
        self._ledger(49)
        r = T.lift_report(self.root)
        self.assertFalse(r["ready"])
        self.assertEqual((r["sessions"], r["needed"]), (49, 50))

    def test_report_rates_per_lesson_and_whole_set(self):
        ids = self._ledger(50)
        r = T.lift_report(self.root)
        self.assertTrue(r["ready"])
        rows = {x["id"]: x for x in r["lessons"]}
        self.assertEqual((rows[ids[0]]["on_rate"], rows[ids[0]]["off_rate"]), (0.8, 0.5))
        self.assertAlmostEqual(rows[ids[0]]["lift"], 0.3)
        # whole set pools the arms: on 29/40, off 40/60
        self.assertAlmostEqual(r["total"]["on_rate"], 29 / 40)
        self.assertAlmostEqual(r["total"]["off_rate"], 40 / 60, places=3)

    def test_cli_report_prints_and_writes_nothing(self):
        self._ledger(50)
        before = snapshot(self.root)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(T.main(["--root", self.root, "report"]), 0)
        self.assertIn("whole set", out.getvalue())
        self.assertEqual(snapshot(self.root), before)


if __name__ == "__main__":
    unittest.main()
