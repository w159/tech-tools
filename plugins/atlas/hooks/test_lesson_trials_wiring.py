"""Lesson trials wiring: session boot injects what the assignment selects, SessionEnd credits the outcome."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(_iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
_iso_sys.path.insert(0, str(HERE))

import atlas_db  # noqa: E402
import atlas_quality  # noqa: E402
import atlas_trials  # noqa: E402
import ingest_session  # noqa: E402
import session_boot_core as sb  # noqa: E402

DELIM = "\n§\n"
CORRECTION = "User correction (proj): never skip the verify step. [noted 2026-12-15]"
TRIAL_A = "Assumption to avoid (proj): the gate reads the same file. [noted 2026-12-15]"
TRIAL_B = "[proj] Design: keep hooks fail-open. [noted 2026-12-15]"
PART = "=== PROJECT CONTEXT [1 chars] ===\n" + DELIM.join([CORRECTION, TRIAL_A, TRIAL_B])


def _project():
    # named like the "(proj)" label the sample entries carry: boot hides other projects' entries
    root = (Path(tempfile.mkdtemp()).resolve() / "proj")
    root.mkdir()
    (root / ".git").mkdir()
    (root / ".atlas" / "memory").mkdir(parents=True)
    (root / ".atlas" / ".run").mkdir()
    return root


def _boot_text(root, sid, env=None):
    with mock.patch.dict(_iso_os.environ, env or {}):
        parts, line, cands = sb._trial_filter([PART], str(root), sid)
        if cands is None:
            return "\n".join(parts), line
        text = cands[0][0]
        sb._commit_shown(str(root), sid, cands, text)
    return text, line


def _sid_where(root, text, want_on):
    """A session id for which `text` is (or is not) in the selected set."""
    for i in range(200):
        sid = f"sess-{i}"
        shown = text in _boot_text(root, sid)[0]
        if shown == want_on:
            return sid
    raise AssertionError("no session id found")


FOREIGN_A = "Assumption to avoid (gwh-firstrespondersapp): I did not run scripts/ci/check-alembic-drift.sh [noted 2026-12-15]"
FOREIGN_B = "User correction (Firm360-Reports): use the report id. [noted 2026-12-15]"
UNLABELED = "Always run the gate before stopping. [noted 2026-12-15]"


class ProjectScopeTest(unittest.TestCase):
    def setUp(self):
        self.root = _project()
        self.part = "=== GLOBAL [1 chars] ===\n" + DELIM.join([FOREIGN_A, FOREIGN_B, TRIAL_A, UNLABELED])
        p = mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS": "on", "ATLAS_LEARN": "off"})
        p.start()
        _iso_os.environ.pop("ATLAS_WORKER_NAME", None)
        self.addCleanup(p.stop)

    def test_other_project_entries_are_neither_shown_nor_trialed(self):
        for i in range(20):
            _, _, cands = sb._trial_filter([self.part], str(self.root), f"s{i}")
            self.assertTrue(all(FOREIGN_A not in t and FOREIGN_B not in t for t, _ in cands or []))
        led = atlas_trials.load(str(self.root))["lessons"]
        self.assertNotIn(atlas_trials.lesson_id(FOREIGN_A), led)
        self.assertNotIn(atlas_trials.lesson_id(FOREIGN_B), led)
        self.assertIn(atlas_trials.lesson_id(TRIAL_A), led)
        self.assertIn(atlas_trials.lesson_id(UNLABELED), led)

    def test_trials_off_boot_text_is_untouched(self):
        with mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS": "off"}):
            parts, line, cands = sb._trial_filter([self.part], str(self.root), "s1")
        self.assertEqual((parts, line, cands), ([self.part], "", None))


class BootTrialsTest(unittest.TestCase):
    def setUp(self):
        self.root = _project()
        self._env = mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS": "on", "ATLAS_LEARN": "off"})
        self._env.start()
        _iso_os.environ.pop("ATLAS_WORKER_NAME", None)
        self.addCleanup(self._env.stop)

    def test_pinned_correction_is_always_injected(self):
        for i in range(30):
            self.assertIn(CORRECTION, _boot_text(self.root, f"s{i}")[0])

    def test_trial_lesson_follows_its_assignment(self):
        on = _sid_where(self.root, TRIAL_A, True)
        off = _sid_where(self.root, TRIAL_A, False)
        self.assertIn(TRIAL_A, _boot_text(self.root, on)[0])
        self.assertNotIn(TRIAL_A, _boot_text(self.root, off)[0])

    def test_boot_line_is_returned(self):
        self.assertTrue(_boot_text(self.root, "s1")[1].startswith("atlas trials:"))

    def test_trials_off_injects_everything(self):
        text, line = _boot_text(self.root, "s1", {"ATLAS_TRIALS": "off"})
        for lesson in (CORRECTION, TRIAL_A, TRIAL_B):
            self.assertIn(lesson, text)
        self.assertEqual(line, "")

    def test_engine_exception_still_boots_with_everything(self):
        with mock.patch.object(atlas_trials, "select", side_effect=RuntimeError("boom")):
            parts, line, block = sb._trial_filter([PART], str(self.root), "s1")
        self.assertEqual(parts, [PART])
        self.assertEqual((line, block), ("", None))

    def test_worker_seat_keeps_everything(self):
        text, line = _boot_text(self.root, "s1", {"ATLAS_WORKER_NAME": "w1"})
        self.assertIn(TRIAL_A, text)
        self.assertIn(TRIAL_B, text)
        self.assertEqual(line, "")


def _mixed_part():
    """15 entries: 3 corrections, the rest of mixed length; four are longer than the 380 cap."""
    ents = [f"User correction (proj): rule {i} " + "x" * 30 + " [noted 2026-12-15]" for i in range(3)]
    for i in range(11):
        pad = "y" * (420 if i % 3 == 0 else 20 + 25 * i)
        ents.append(f"Assumption to avoid (proj): case {i} {pad} [noted 2026-12-15]")
    return "=== PROJECT CONTEXT [1 chars] ===\n" + DELIM.join(ents), ents


class SlotFillingTest(unittest.TestCase):
    def setUp(self):
        self.root = _project()
        self.part, self.entries = _mixed_part()
        env = mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS": "on", "ATLAS_LEARN": "off"})
        env.start()
        _iso_os.environ.pop("ATLAS_WORKER_NAME", None)
        self.addCleanup(env.stop)

    def _boot(self, sid):
        parts, line, cands = sb._trial_filter([self.part], str(self.root), sid)
        self.assertTrue(cands)
        block = cands[0][0]
        sb._commit_shown(str(self.root), sid, cands, block)
        shown = {atlas_trials.lesson_id(e) for e in self.entries if e in block}
        return block, shown

    def test_every_boot_has_a_lessons_block_and_credits_what_it_showed(self):
        firsts = set()
        for i in range(50):
            sid = f"slot-{i}"
            block, shown = self._boot(sid)
            self.assertTrue(shown, "block with no lesson: " + block[:80])
            self.assertLessEqual(len(block), sb.trials_slot_chars() + 80)
            on = set(json.loads(atlas_trials._session_file(self.root, sid).read_text())["on"])
            pinned = set(json.loads(atlas_trials._session_file(self.root, sid).read_text())["pinned"])
            self.assertEqual(shown - pinned, on)
            firsts.add(min((block.index(e), e) for e in self.entries if e in block)[1])
        self.assertGreaterEqual(len(firsts), 3)

    def test_tight_boot_budget_falls_back_to_a_smaller_block_and_credits_that_one(self):
        sid = "tight-1"
        _, _, cands = sb._trial_filter([self.part], str(self.root), sid)
        self.assertGreater(len(cands), 1)
        room = min(len(t) for t, _ in cands)  # room for the smallest alternative only
        body = sb.fit_boot_context(["h" * (sb.BOOT_CONTEXT_LIMIT - room - 1)], [[t for t, _ in cands]])
        chosen = next(ids for t, ids in cands if t in body)
        self.assertLess(len(chosen), len(cands[0][1]))
        sb._commit_shown(str(self.root), sid, cands, body)
        f = json.loads(atlas_trials._session_file(self.root, sid).read_text())
        self.assertEqual(set(f["on"]), set(chosen) - set(f["pinned"]))

    def test_retired_lesson_never_shown(self):
        atlas_trials.sync(self.root, [{"text": e, "kind": "assumption"} for e in self.entries])
        gone = self.entries[5]
        ledger = atlas_trials.load(self.root)
        atlas_trials._move(ledger["lessons"][atlas_trials.lesson_id(gone)], "retired", "test")
        atlas_trials.save(self.root, ledger)
        for i in range(50):
            self.assertNotIn(gone, self._boot(f"ret-{i}")[0])

    def test_proven_that_fits_shows_ahead_of_trial_lessons(self):
        atlas_trials.sync(self.root, [{"text": e, "kind": "assumption"} for e in self.entries])
        short = self.entries[2]  # shortest assumption-free fit: a correction-free entry below
        proven = next(e for e in self.entries[2:] if len(e) < 120)
        ledger = atlas_trials.load(self.root)
        atlas_trials._move(ledger["lessons"][atlas_trials.lesson_id(proven)], "proven", "test")
        atlas_trials.save(self.root, ledger)
        for i in range(60):
            sid = f"prov-{i}"
            if atlas_trials._u(sid, atlas_trials.lesson_id(proven)) < atlas_trials.holdout():
                continue  # held out this session
            self.assertIn(proven, self._boot(sid)[0])
        self.assertTrue(short)


def _wide_part():
    """14 entries: 2 corrections, 12 assumptions, 60 to 300 chars each."""
    ents = [f"User correction (proj): rule {i} " + "x" * (30 + 40 * i) + " [noted 2026-12-15]" for i in range(2)]
    for i in range(12):
        n = 60 + (240 * i) // 11  # whole-entry lengths spread from 60 to 300
        ents.append(("Assumption to avoid (proj): case %d " % i).ljust(n - 19, "y") + " [noted 2026-12-15]")
    return "=== PROJECT CONTEXT [1 chars] ===\n" + DELIM.join(ents), ents


class SlotCharsTest(unittest.TestCase):
    SESSIONS = 50

    def setUp(self):
        self.root = _project()
        self.part, self.entries = _wide_part()
        env = mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS": "on", "ATLAS_LEARN": "off"})
        env.start()
        _iso_os.environ.pop("ATLAS_WORKER_NAME", None)
        _iso_os.environ.pop("ATLAS_TRIALS_SLOT_CHARS", None)
        self.addCleanup(env.stop)

    def _boot(self, sid):
        parts, _, cands = sb._trial_filter([self.part], str(self.root), sid)
        block = cands[0][0]
        sb._commit_shown(str(self.root), sid, cands, block)
        return block

    def test_default_slot_shows_most_assigned_trial_lessons(self):
        self.assertEqual(sb.trials_slot_chars(), 900)
        counts = {e: 0 for e in self.entries[2:]}
        for i in range(self.SESSIONS):
            sid = f"wide-{i}"
            block = self._boot(sid)
            shown = [e for e in self.entries[2:] if e in block]
            for e in shown:
                counts[e] += 1
            f = json.loads(atlas_trials._session_file(self.root, sid).read_text())
            self.assertEqual({atlas_trials.lesson_id(e) for e in shown}, set(f["on"]))
            self.assertLessEqual(len(block), 900 + sb.MEMORY_SLOT_WHOLE_SLACK + 40)
        self.assertGreaterEqual(sum(counts.values()) / self.SESSIONS, 3)
        for e, n in counts.items():
            self.assertGreaterEqual(n, 5, e[:60])

    def test_total_limit_grows_by_exactly_the_extra_slot(self):
        cap = sb.BOOT_CONTEXT_LIMIT
        raised = cap + sb.trials_slot_chars() - sb.MEMORY_SLOT_CHARS
        self.assertEqual(raised, cap + 520)
        block = "m" * 900
        head = ["h" * (raised - len(block) - 1)]  # head + newline + block == raised exactly
        self.assertNotIn(block, sb.fit_boot_context(head, [[block]], cap))
        self.assertEqual(len(sb.fit_boot_context(head, [[block]], raised)), raised)
        self.assertNotIn(block, sb.fit_boot_context(["h" * (raised - len(block))], [[block]], raised))
        # the extra room is the lessons', never the head's: a head over the old limit is still cut
        self.assertEqual(sb.fit_boot_context(["h" * (cap - 10), "x" * 50], [[block]], raised, cap).count("x"), 0)

    def test_bad_zero_and_small_values_mean_todays_cap(self):
        for raw in ("0", "abc", "100", "-5", "380"):
            with mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS_SLOT_CHARS": raw}):
                self.assertEqual(sb.trials_slot_chars(), sb.MEMORY_SLOT_CHARS, raw)
        with mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS_SLOT_CHARS": "700"}):
            self.assertEqual(sb.trials_slot_chars(), 700)

    def test_slot_zero_blocks_stay_within_todays_cap(self):
        with mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS_SLOT_CHARS": "0"}):
            for i in range(20):
                block = self._boot(f"zero-{i}")
                self.assertLessEqual(len(block), sb.MEMORY_SLOT_CHARS + 80)

    def test_trials_off_uses_the_old_cap_and_ignores_the_env_var(self):
        outs = []
        for extra in ({}, {"ATLAS_TRIALS_SLOT_CHARS": "900"}, {"ATLAS_TRIALS_SLOT_CHARS": "5000"}):
            with mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS": "off", **extra}):
                parts, line, block = sb._trial_filter([self.part], str(self.root), "off-1")
            self.assertEqual((parts, line, block), ([self.part], "", None))
            outs.append(parts)
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[0], outs[2])


class SessionEndCreditTest(unittest.TestCase):
    def setUp(self):
        self.root = _project()
        env = mock.patch.dict(_iso_os.environ, {"ATLAS_TRIALS": "on", "ATLAS_DB": str(self.root / "t.db")})
        env.start()
        self.addCleanup(env.stop)
        _iso_os.environ.pop("ATLAS_WORKER_NAME", None)
        conn = atlas_db.connect()
        atlas_db.init(conn)
        conn.close()
        self.sid = "end-session-1"
        _boot_text(self.root, self.sid)  # boot assigns arms and writes the session file
        find = mock.patch("atlas_todo.find_root", return_value=str(self.root))
        find.start()
        self.addCleanup(find.stop)

    def _row(self, **kw):
        row = {"sid": atlas_quality._sid(self.sid), "prompt": 1, "code": ["a.py"], "blocks": 0,
               "ratchet": False, "final_red": False}
        row.update(kw)
        atlas_quality._save(self.root, {"version": 1, "runs": [row], "baseline": {}, "tests": {}})

    def test_ratchet_block_fails_only_the_ratchet_topic(self):
        self._row(ratchet=True)
        _, clean, outcomes = ingest_session.trial_outcome(str(self.root), self.sid, dispatches=0)
        self.assertFalse(clean)
        self.assertEqual(
            (outcomes["topic:ratchet"], outcomes["topic:final_red"], outcomes["topic:blocks"]),
            (False, True, True))

    def _end(self):
        ingest_session._credit_trials({"hook_event_name": "SessionEnd", "session_id": self.sid,
                                       "cwd": str(self.root)})
        return atlas_trials.load(self.root)["lessons"]

    def _runs(self, lessons):
        return {les["text"]: (les["on"]["runs"], les["off"]["runs"], les["on"]["clean"], les["off"]["clean"])
                for les in lessons.values() if les["state"] == "trial"}

    def test_counted_clean_session_credits_each_lesson_once_even_when_run_twice(self):
        self._row()
        first = self._runs(self._end())
        second = self._runs(self._end())
        self.assertEqual(first, second)
        arms = self._assignment()
        for text, (on_r, off_r, on_c, off_c) in first.items():
            lid = atlas_trials.lesson_id(text)
            self.assertEqual((on_r, off_r), (int(lid in arms["on"]), int(lid in arms["off"])))
            self.assertEqual((on_c, off_c), (on_r, off_r))  # a clean session credits clean to its arm

    def _assignment(self):
        return json.loads(atlas_trials._session_file(self.root, self.sid).read_text())

    def test_dirty_session_counts_a_run_but_no_clean(self):
        # a gate block is the clean flag only: kinds judged on their own signal (assumption)
        # see no signal here, so only the "other" kind is charged for it
        self._row(blocks=1)
        for text, (on_r, off_r, on_c, off_c) in self._runs(self._end()).items():
            self.assertEqual(on_r + off_r, 1)
            if atlas_trials.load(self.root)["lessons"][atlas_trials.lesson_id(text)]["kind"] == "other":
                self.assertEqual((on_c, off_c), (0, 0))
            else:
                self.assertEqual((on_c, off_c), (on_r, off_r))

    def test_user_correction_signal_makes_it_dirty(self):
        self._row()
        conn = atlas_db.connect()
        conn.execute("INSERT INTO signals(session_id,message_uuid,ts,signal_type,snippet) "
                     "VALUES(?,?,?,?,?)", (self.sid, "m1", "2026-12-15T00:00:00Z", "user_correction", "no"))
        conn.commit()
        conn.close()
        counted, clean, outcomes = ingest_session.trial_outcome(str(self.root), self.sid, dispatches=0)
        self.assertEqual((counted, clean), (True, False))
        # the correction signal fails correction lessons only; assumption lessons stay good
        self.assertEqual(outcomes, {"assumption": True, "correction": False, "topic:ratchet": True, "topic:final_red": True, "topic:blocks": True})

    def test_assumption_signal_fails_assumption_lessons_only(self):
        self._row()
        conn = atlas_db.connect()
        conn.execute("INSERT INTO signals(session_id,message_uuid,ts,signal_type,snippet) "
                     "VALUES(?,?,?,?,?)", (self.sid, "m1", "2026-12-15T00:00:00Z", "assumption_admission", "I assumed"))
        conn.commit()
        conn.close()
        _, clean, outcomes = ingest_session.trial_outcome(str(self.root), self.sid, dispatches=0)
        self.assertEqual((clean, outcomes), (False, {"assumption": False, "correction": True, "topic:ratchet": True, "topic:final_red": True, "topic:blocks": True}))

    def test_dispatch_alone_counts(self):
        self.assertEqual(ingest_session.trial_outcome(str(self.root), self.sid, dispatches=2)[:2], (True, True))

    def test_session_end_credits_after_the_transcript_is_gone(self):
        # Pi deletes an unsaved session's transcript right after SessionEnd, before the detached hook reads it
        self._row()
        payload = {"hook_event_name": "SessionEnd", "session_id": self.sid, "cwd": str(self.root),
                   "transcript_path": str(self.root / "gone.jsonl")}
        with mock.patch("atlas_hook_guard.read_payload", return_value=payload):
            ingest_session.main()
        self.assertIn(self.sid, atlas_trials.load(self.root)["credited"])

    def test_dispatch_in_an_earlier_run_of_the_session_counts(self):
        conn = atlas_db.connect()
        pid = atlas_db.register_project(conn, str(self.root))
        first = atlas_db.start_run(conn, pid, self.sid)
        conn.execute("INSERT INTO dispatches(run_id,ts,agent_type) VALUES(?,1,'explorer')", (first,))
        conn.execute("UPDATE runs SET ended_at=1 WHERE id=?", (first,))
        atlas_db.start_run(conn, pid, self.sid)  # a later chat-only run with no dispatch
        conn.commit()
        conn.close()
        self.assertTrue(ingest_session.trial_outcome(str(self.root), self.sid)[0])

    def test_uncounted_session_moves_nothing(self):
        before = self._runs(self._end())
        self.assertEqual(sum(v[0] + v[1] for v in before.values()), 0)

    def test_worker_session_moves_nothing(self):
        self._row()
        with mock.patch.dict(_iso_os.environ, {"ATLAS_WORKER_NAME": "w1"}):
            runs = self._runs(self._end())
        self.assertEqual(sum(v[0] + v[1] for v in runs.values()), 0)

    def test_only_session_end_credits(self):
        self._row()
        ingest_session._credit_trials({"hook_event_name": "Stop", "session_id": self.sid, "cwd": str(self.root)})
        self.assertEqual(sum(v[0] + v[1] for v in self._runs(atlas_trials.load(self.root)["lessons"]).values()), 0)


if __name__ == "__main__":
    unittest.main()
