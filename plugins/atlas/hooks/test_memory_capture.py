import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import atlas_db  # noqa: E402
import atlas_hook_guard  # noqa: E402
import memory_capture  # noqa: E402
import testenv  # noqa: E402


class MemoryCaptureScopeTest(unittest.TestCase):
    """H4: signals recorded under a session_id other than the literal Stop hook
    session_id (the orchestrating run's own session, or a subagent session in
    the orchestrating run's project) must still be seen at Stop time."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)
        self.pid = atlas_db.register_project(self.conn, "/repo/atlas")

    def tearDown(self):
        self.conn.close()

    def test_signals_under_orchestrating_run_seen_at_stop(self):
        # The orchestrating run records signals under ITS session_id.
        rid = atlas_db.start_run(self.conn, self.pid, "orch-sess")
        self.conn.execute(
            "UPDATE runs SET orchestrating=1, started_at=100 WHERE id=?", (rid,)
        )
        self.conn.commit()
        atlas_db.insert_signal(
            self.conn,
            "orch-sess",
            {
                "message_uuid": "m1",
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": "Do not X, do Y instead",
            },
        )
        self.conn.commit()

        # The Stop hook fires for a DIFFERENT session in the same project
        # (a subagent session that has no run of its own).
        atlas_db.upsert_session_log(
            self.conn,
            "stop-sess",
            project_id=self.pid,
            started_at=120,
            ended_at=130,
        )
        self.conn.commit()

        # Currently _should_capture queries only the literal "stop-sess" and
        # misses the signal under "orch-sess" -> returns False (the >95% miss).
        should, reason = memory_capture._should_capture(self.conn, "stop-sess")
        self.assertTrue(should, f"expected capture, got: {reason}")

        # The fact must actually be extracted, not just detected.
        _m, mem_facts = memory_capture._extract_facts(
            self.conn, "stop-sess", "/repo/atlas"
        )
        self.assertTrue(
            any("Do not X" in f for f in mem_facts),
            f"expected the user-correction fact in {mem_facts}",
        )

    def test_literal_session_path_still_works(self):
        """The happy path (signal under the literal Stop session_id) must not
        regress: _should_capture still returns True when the run's own session
        has the signal."""
        rid = atlas_db.start_run(self.conn, self.pid, "happy-sess")
        self.conn.execute(
            "UPDATE runs SET orchestrating=1, started_at=100 WHERE id=?", (rid,)
        )
        self.conn.commit()
        atlas_db.insert_signal(
            self.conn,
            "happy-sess",
            {
                "message_uuid": "m2",
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": "Use Z not W",
            },
        )
        self.conn.commit()
        should, _ = memory_capture._should_capture(self.conn, "happy-sess")
        self.assertTrue(should)
        _m, mem_facts = memory_capture._extract_facts(
            self.conn, "happy-sess", "/repo/atlas"
        )
        self.assertTrue(any("Use Z not W" in f for f in mem_facts), mem_facts)


class MemoryCaptureLessonShapeTest(unittest.TestCase):
    """A fragment is not a lesson, and a worker seat captures nothing."""

    def setUp(self):
        self.addCleanup(os.environ.update, testenv.scrub())
        self.tmp = tempfile.mkdtemp()
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)
        pid = atlas_db.register_project(self.conn, "/repo/atlas")
        rid = atlas_db.start_run(self.conn, pid, "shape-sess")
        self.conn.execute("UPDATE runs SET orchestrating=1, started_at=100 WHERE id=?", (rid,))
        for i, (kind, snip) in enumerate(
            [
                ("user_correction", "- **Fix:** the phrase now needs a verb"),
                ("assumption_admission", "**Gate:** I did not run the suite"),
                ("user_correction", "Use Z not W"),
            ]
        ):
            atlas_db.insert_signal(
                self.conn,
                "shape-sess",
                {"message_uuid": f"m{i}", "ts": 100 + i, "signal_type": kind, "weight": 1.0, "snippet": snip},
            )
        self.conn.commit()

    def test_fragments_are_not_captured(self):
        _m, facts = memory_capture._extract_facts(self.conn, "shape-sess", "/repo/atlas")
        self.assertEqual(len(facts), 1, facts)
        self.assertIn("Use Z not W", facts[0])

    def test_worker_seat_captures_nothing(self):
        with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": "impl-1"}):
            self.assertEqual(
                memory_capture._extract_facts(self.conn, "shape-sess", "/repo/atlas"), ([], [])
            )


class MemoryCaptureAddFailureTest(unittest.TestCase):
    """M6: if atlas_memory.add raises (broken module, write error), the failure
    must be observable on stderr or via an additionalContext marker, not
    silently swallowed by a bare `except Exception: sys.exit(0)`."""

    def setUp(self):
        self.addCleanup(os.environ.update, testenv.scrub())
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)
        self.pid = atlas_db.register_project(self.conn, "/repo/atlas")
        # Happy path setup: a user_correction under the literal Stop session_id
        # so _should_capture returns True and _extract_facts yields a fact.
        rid = atlas_db.start_run(self.conn, self.pid, "fail-sess")
        self.conn.execute(
            "UPDATE runs SET orchestrating=1, started_at=100 WHERE id=?", (rid,)
        )
        self.conn.commit()
        atlas_db.insert_signal(
            self.conn,
            "fail-sess",
            {
                "message_uuid": "m3",
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": "Prefer alpha over beta",
            },
        )
        self.conn.commit()
        self.conn.close()

        # Point the hook at our temp DB.
        self._orig_env = os.environ.get("ATLAS_DB")
        os.environ["ATLAS_DB"] = self.db

        # Hold the real atlas_memory.add so we can restore after patching.
        import atlas_memory

        self._atlas_memory = atlas_memory
        self._orig_add = atlas_memory.add

        # Isolate the guard's hookstate dir and the seen-hash file in tmp so
        # this test never touches (or is throttled/deduped by) real ~/.atlas
        # state.
        self.seen_path = os.path.join(self.tmp, ".memory_capture_seen")
        patcher1 = mock.patch.object(atlas_hook_guard, "_state_dir", lambda: self.tmp)
        patcher2 = mock.patch.object(
            memory_capture, "_seen_hashes_path", lambda: self.seen_path
        )
        patcher1.start()
        patcher2.start()
        self.addCleanup(patcher1.stop)
        self.addCleanup(patcher2.stop)

    def tearDown(self):
        self._atlas_memory.add = self._orig_add
        if self._orig_env is None:
            os.environ.pop("ATLAS_DB", None)
        else:
            os.environ["ATLAS_DB"] = self._orig_env

    def _run_main(self, payload):
        sys.stdin = io.StringIO(json.dumps(payload))
        sys.stderr = io.StringIO()
        sys.stdout = io.StringIO()
        try:
            try:
                memory_capture.main()
            except SystemExit:
                pass
            return sys.stderr.getvalue(), sys.stdout.getvalue()
        finally:
            sys.stdin = sys.__stdin__
            sys.stderr = sys.__stderr__
            sys.stdout = sys.__stdout__

    def _memory_drop_rows(self):
        conn = atlas_db.connect(self.db)
        try:
            return conn.execute(
                "SELECT session_id, category, snippet FROM friction_events "
                "WHERE category='memory_drop' ORDER BY id"
            ).fetchall()
        finally:
            conn.close()

    def test_unstorable_lesson_is_recorded_not_dropped(self):
        """The bug this guards: MEMORY.md sat over its cap for three weeks and
        every lesson add() refused was discarded with no record anywhere. A
        refusal must now land in friction_events so it is mineable."""

        def refuse(target, content, root=None):
            return {"success": False, "error": "entry exceeds cap"}

        self._atlas_memory.add = refuse

        self._run_main({"session_id": "fail-sess", "cwd": "/repo/atlas"})

        rows = self._memory_drop_rows()
        self.assertTrue(rows, "a refused lesson must be recorded, not discarded")
        for session_id, category, snippet in rows:
            self.assertEqual(session_id, "fail-sess")
            self.assertEqual(category, "memory_drop")
            self.assertIn("entry exceeds cap", snippet)

    def test_success_path_records_no_drop(self):
        """A stored lesson must not manufacture a spurious drop event."""

        def accept(target, content, root=None):
            return {"success": True}

        self._atlas_memory.add = accept

        self._run_main({"session_id": "fail-sess", "cwd": "/repo/atlas"})

        self.assertEqual(self._memory_drop_rows(), [])

    def test_drop_recording_failure_stays_fail_open(self):
        """Recording the drop is observability, never a reason to break capture:
        if the write connection itself fails, the hook still exits 0 and the
        drop is still surfaced on stderr."""

        def refuse(target, content, root=None):
            return {"success": False, "error": "entry exceeds cap"}

        self._atlas_memory.add = refuse

        def broken_connect(*a, **kw):
            raise RuntimeError("db unavailable")

        with mock.patch.object(atlas_db, "connect", broken_connect):
            err, out = self._run_main({"session_id": "fail-sess", "cwd": "/repo/atlas"})

        self.assertIn("dropped a", err + out)

    def test_atlas_memory_add_failure_surfaced(self):
        # Simulate a broken atlas_memory.add (disk full / module write error).
        def boom(target, content, root=None):
            raise RuntimeError("disk full")

        self._atlas_memory.add = boom

        err, out = self._run_main({"session_id": "fail-sess", "cwd": "/repo/atlas"})
        combined = err + out

        # The hook must stay fail-open (exit 0, no crash) but the failure must
        # be observable somewhere — stderr message or additionalContext marker.
        self.assertTrue(
            "disk full" in combined or "memory_capture fail-open" in combined,
            f"expected atlas_memory.add failure surfaced, "
            f"got stderr={err!r} stdout={out!r}",
        )


class MemoryCaptureMainPathTest(unittest.TestCase):
    """In-process coverage of main() paths: capture-success, the no-lesson and
    non-orchestrating skips, the empty/bad-transcript skips, env-gating, the
    no-DB / connect-error skips, and the M6 fail-open stderr surfacing."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)
        self.pid = atlas_db.register_project(self.conn, "/repo/atlas")
        self.conn.close()

        self._orig_env_db = os.environ.get("ATLAS_DB")
        self._orig_env_cap = os.environ.get("ATLAS_MEMORY_CAPTURE")
        os.environ["ATLAS_DB"] = self.db
        self._orig_injected = testenv.scrub()

        import atlas_memory

        self._atlas_memory = atlas_memory
        self._orig_add = atlas_memory.add

        # Isolate the guard's hookstate dir and the seen-hash file in tmp so
        # this test never touches (or is throttled/deduped by) real ~/.atlas
        # state.
        self.seen_path = os.path.join(self.tmp, ".memory_capture_seen")
        patcher1 = mock.patch.object(atlas_hook_guard, "_state_dir", lambda: self.tmp)
        patcher2 = mock.patch.object(
            memory_capture, "_seen_hashes_path", lambda: self.seen_path
        )
        patcher1.start()
        patcher2.start()
        self.addCleanup(patcher1.stop)
        self.addCleanup(patcher2.stop)

    def tearDown(self):
        self._atlas_memory.add = self._orig_add
        for name, orig in (
            ("ATLAS_DB", self._orig_env_db),
            ("ATLAS_MEMORY_CAPTURE", self._orig_env_cap),
        ):
            if orig is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = orig
        os.environ.update(self._orig_injected)

    def _run_main(self, stdin_str):
        sys.stdin = io.StringIO(stdin_str)
        sys.stderr = io.StringIO()
        sys.stdout = io.StringIO()
        try:
            try:
                memory_capture.main()
            except SystemExit:
                pass
            return sys.stderr.getvalue(), sys.stdout.getvalue()
        finally:
            sys.stdin = sys.__stdin__
            sys.stderr = sys.__stderr__
            sys.stdout = sys.__stdout__

    def _seed_run(self, session_id, started_at=100, orchestrating=1):
        conn = atlas_db.connect(self.db)
        rid = atlas_db.start_run(conn, self.pid, session_id)
        conn.execute(
            "UPDATE runs SET orchestrating=?, started_at=? WHERE id=?",
            (orchestrating, started_at, rid),
        )
        conn.commit()
        return conn, rid

    @staticmethod
    def _add_ok(target, content, root=None):
        return {"success": True}

    def _recording_add(self):
        """Capture is silent on success since 5.11.0 (a Stop-hook announcement
        costs a model turn to narrate bookkeeping). The observable is the write
        itself, not stdout."""
        calls = []

        def add(target, content, root=None):
            calls.append((target, content))
            return {"success": True}

        self._atlas_memory.add = add
        return calls

    @staticmethod
    def _add_fail(target, content, root=None):
        return {"success": False}

    def test_off_env_disables_capture(self):
        os.environ["ATLAS_MEMORY_CAPTURE"] = "off"
        err, out = self._run_main(json.dumps({"session_id": "x", "cwd": "/r"}))
        self.assertEqual(out, "")
        self.assertEqual(err, "")

    def test_empty_stdin_skips_no_session(self):
        err, out = self._run_main("")
        self.assertEqual(out, "")

    def test_invalid_json_skips_no_session(self):
        err, out = self._run_main("not-json{")
        self.assertEqual(out, "")

    def test_stdin_read_exception_skips(self):
        class _BoomStdin:
            def read(self):
                raise IOError("stream closed")

        sys.stdin = _BoomStdin()
        sys.stderr = io.StringIO()
        sys.stdout = io.StringIO()
        try:
            try:
                memory_capture.main()
            except SystemExit:
                pass
            self.assertEqual(sys.stdout.getvalue(), "")
        finally:
            sys.stdin = sys.__stdin__
            sys.stderr = sys.__stderr__
            sys.stdout = sys.__stdout__

    def test_no_db_file_skips(self):
        os.environ["ATLAS_DB"] = os.path.join(self.tmp, "nope.db")
        err, out = self._run_main(json.dumps({"session_id": "s", "cwd": "/r"}))
        self.assertEqual(out, "")

    def test_db_path_honours_atlas_home(self):
        home = os.path.join(self.tmp, "ahome")
        os.makedirs(home)
        want = os.path.join(home, "atlas.db")
        open(want, "w").close()
        os.environ.pop("ATLAS_DB", None)
        patcher = mock.patch.dict(os.environ, {"ATLAS_HOME": home})
        patcher.start()
        self.addCleanup(patcher.stop)
        opened = []

        def fake_connect(target, *a, **kw):
            opened.append(target)
            raise memory_capture.sqlite3.Error("stop here")

        with mock.patch.object(memory_capture.sqlite3, "connect", fake_connect):
            self._run_main(json.dumps({"session_id": "s", "cwd": "/r"}))
        self.assertEqual(opened, ["file:%s?mode=ro" % want])

    def test_connect_error_skips(self):
        # ATLAS_DB points at a directory: exists, but sqlite3 cannot open it.
        os.environ["ATLAS_DB"] = self.tmp
        err, out = self._run_main(json.dumps({"session_id": "s", "cwd": "/r"}))
        self.assertEqual(out, "")

    def test_no_lesson_skip_with_run(self):
        conn, _ = self._seed_run("skip-sess")
        conn.commit()
        conn.close()
        err, out = self._run_main(
            json.dumps({"session_id": "skip-sess", "cwd": "/repo/atlas"})
        )
        self.assertEqual(out, "")

    def test_signal_present_no_facts_skips(self):
        conn, _ = self._seed_run("nofact-sess")
        atlas_db.insert_signal(
            conn,
            "nofact-sess",
            {
                "message_uuid": "m",
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": "   ",
            },
        )
        conn.commit()
        conn.close()
        err, out = self._run_main(
            json.dumps({"session_id": "nofact-sess", "cwd": "/repo/atlas"})
        )
        self.assertEqual(out, "")

    def test_capture_success_memory_fact(self):
        conn, _ = self._seed_run("ok-sess")
        atlas_db.insert_signal(
            conn,
            "ok-sess",
            {
                "message_uuid": "m",
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": "Prefer alpha over beta",
            },
        )
        conn.commit()
        conn.close()
        calls = self._recording_add()
        err, out = self._run_main(
            json.dumps({"session_id": "ok-sess", "cwd": "/repo/atlas"})
        )
        self.assertEqual(out, "", "capture must be silent on success")
        self.assertEqual([t for t, _ in calls], ["project"])

    def test_capture_success_project_fact(self):
        conn, rid = self._seed_run("proj-sess")
        atlas_db.record_improvement(
            conn, rid, "parallelism", "1", "4", "raise wave size"
        )
        conn.commit()
        conn.close()
        calls = self._recording_add()
        err, out = self._run_main(
            json.dumps({"session_id": "proj-sess", "cwd": "/repo/atlas"})
        )
        self.assertEqual(out, "", "capture must be silent on success")
        self.assertEqual([t for t, _ in calls], ["project"])

    def test_add_returns_failure_no_context(self):
        conn, _ = self._seed_run("failret-sess")
        atlas_db.insert_signal(
            conn,
            "failret-sess",
            {
                "message_uuid": "m",
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": "Use Z not W",
            },
        )
        conn.commit()
        conn.close()
        self._atlas_memory.add = self._add_fail
        err, out = self._run_main(
            json.dumps({"session_id": "failret-sess", "cwd": "/repo/atlas"})
        )
        self.assertEqual(out, "")

    def test_fail_open_stderr_write_exception_swallowed(self):
        # add raises AND stderr.write raises: the inner except must swallow so
        # the hook still exits 0 (fail-open), not propagate.
        conn, _ = self._seed_run("stderr-sess")
        atlas_db.insert_signal(
            conn,
            "stderr-sess",
            {
                "message_uuid": "m",
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": "Prefer alpha",
            },
        )
        conn.commit()
        conn.close()

        def boom(target, content, root=None):
            raise RuntimeError("disk full")

        class _BadStderr:
            def write(self, _s):
                raise IOError("stderr broken")

        self._atlas_memory.add = boom
        sys.stdin = io.StringIO(
            json.dumps({"session_id": "stderr-sess", "cwd": "/repo/atlas"})
        )
        sys.stderr = _BadStderr()
        sys.stdout = io.StringIO()
        try:
            try:
                memory_capture.main()
            except SystemExit:
                pass
            # Fail-open: no additionalContext, no exception escaped.
            self.assertEqual(sys.stdout.getvalue(), "")
        finally:
            sys.stdin = sys.__stdin__
            sys.stderr = sys.__stderr__
            sys.stdout = sys.__stdout__


class MemoryCaptureHelpersCoverageTest(unittest.TestCase):
    """Cover _resolve_scope orbit + DB-error collapse, _should_capture
    improvements-recorded and DB-error branches, and every _extract_facts
    block (assumption admissions, improvements, tool errors) including the
    per-block sqlite3.Error swallow paths."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)
        self.pid = atlas_db.register_project(self.conn, "/repo/atlas")
        off = mock.patch.dict(os.environ, {"ATLAS_LEARN": "off"})  # with learning on, admissions are not captured
        off.start()
        self.addCleanup(off.stop)

    def tearDown(self):
        self.conn.close()

    def _seed_run(self, session_id, started_at=100, orchestrating=1):
        rid = atlas_db.start_run(self.conn, self.pid, session_id)
        self.conn.execute(
            "UPDATE runs SET orchestrating=?, started_at=? WHERE id=?",
            (orchestrating, started_at, rid),
        )
        self.conn.commit()
        return rid

    def test_resolve_scope_orbit_picks_up_session_logs(self):
        rid = self._seed_run("orch-sess")
        # Two other sessions in the same project started during the run.
        atlas_db.upsert_session_log(
            self.conn, "orbit-sess", project_id=self.pid, started_at=120, ended_at=130
        )
        atlas_db.upsert_session_log(
            self.conn, "stop-sess", project_id=self.pid, started_at=120, ended_at=130
        )
        self.conn.commit()
        session_ids, run_ids = memory_capture._resolve_scope(self.conn, "stop-sess")
        self.assertIn("orbit-sess", session_ids)
        self.assertIn("orch-sess", session_ids)
        self.assertIn("stop-sess", session_ids)
        self.assertIn(rid, run_ids)

    def test_resolve_scope_db_error_collapses_to_literal(self):
        closed = atlas_db.connect(self.db)
        closed.close()
        session_ids, run_ids = memory_capture._resolve_scope(closed, "x")
        self.assertEqual(session_ids, {"x"})
        self.assertEqual(run_ids, set())

    def test_should_capture_improvements_recorded(self):
        rid = self._seed_run("imp-sess")
        atlas_db.record_improvement(
            self.conn, rid, "parallelism", "1", "4", "bigger waves"
        )
        self.conn.commit()
        should, reason = memory_capture._should_capture(self.conn, "imp-sess")
        self.assertTrue(should)
        self.assertEqual(reason, "improvements recorded")

    def test_should_capture_db_error(self):
        closed = atlas_db.connect(self.db)
        closed.close()
        should, reason = memory_capture._should_capture(closed, "x")
        self.assertFalse(should)
        self.assertEqual(reason, "DB error")

    def test_extract_assumption_admission(self):
        self._seed_run("adm-sess")
        atlas_db.insert_signal(
            self.conn,
            "adm-sess",
            {
                "message_uuid": "m",
                "signal_type": "assumption_admission",
                "weight": 1.0,
                "snippet": "Assumed X was safe",
            },
        )
        self.conn.commit()
        _m, mem_facts = memory_capture._extract_facts(
            self.conn, "adm-sess", "/repo/atlas"
        )
        self.assertTrue(any("Assumption to avoid" in f for f in mem_facts), mem_facts)

    def test_with_the_learning_loop_an_admission_is_no_lesson(self):
        self._seed_run("adm2-sess")
        atlas_db.insert_signal(self.conn, "adm2-sess", {"message_uuid": "m", "signal_type": "assumption_admission", "weight": 1.0, "snippet": "Assumed X was safe"})
        self.conn.commit()
        with mock.patch.dict(os.environ, {"ATLAS_LEARN": "on"}):
            self.assertEqual(memory_capture._extract_facts(self.conn, "adm2-sess", "/repo/atlas")[1], [])

    def test_noted_date_suffix_written(self):
        self._seed_run("sfx-sess")
        atlas_db.insert_signal(
            self.conn,
            "sfx-sess",
            {
                "message_uuid": "m",
                "signal_type": "assumption_admission",
                "weight": 1.0,
                "snippet": "Assumed X was safe",
            },
        )
        self.conn.commit()
        _m, facts = memory_capture._extract_facts(self.conn, "sfx-sess", "/repo/atlas")
        fact = next(f for f in facts if "Assumption to avoid" in f)
        self.assertRegex(fact, r" \[noted \d{4}-\d{2}-\d{2}\]$")
        self.assertNotIn("noted", fact.dedupe_key)

    def test_extract_improvements(self):
        rid = self._seed_run("imp2-sess")
        atlas_db.record_improvement(
            self.conn, rid, "parallelism", "1", "4", "raise wave size"
        )
        self.conn.commit()
        _mem, proj_facts = memory_capture._extract_facts(
            self.conn, "imp2-sess", "/repo/atlas"
        )
        self.assertTrue(any("parallelism" in f for f in proj_facts), proj_facts)

    def test_tool_error_tallies_are_never_captured_as_memory(self):
        """Reversed in 5.11.0. A tally names no lesson and no action; its only
        consumer was SessionStart recall, where 40+ lines of "Tool 'Write'
        errored 2x in agent-a870d7a4169e4bb8b" buried every real lesson. The
        counts still live in atlas_db for atlas-audit to query."""
        self._seed_run("tool-sess")
        # Insert 3 Write errors (non-trivial tool, ≥3 threshold)
        for i in range(3):
            atlas_db.insert_tool_call(
                self.conn,
                "tool-sess",
                {
                    "message_uuid": f"m{i}",
                    "ts": i + 1,
                    "tool_name": "Write",
                    "is_error": 1,
                },
            )
        self.conn.commit()
        _m, mem_facts = memory_capture._extract_facts(
            self.conn, "tool-sess", "/repo/atlas"
        )
        self.assertEqual([f for f in mem_facts if "Tool '" in f], [])

    def test_extract_tool_error_trivial_tool_skipped(self):
        """Bash errors are NOT captured — Bash is a trivial tool where single
        failures are normal during development."""
        self._seed_run("tool-sess")
        for i in range(5):
            atlas_db.insert_tool_call(
                self.conn,
                "tool-sess",
                {
                    "message_uuid": f"m{i}",
                    "ts": i + 1,
                    "tool_name": "Bash",
                    "is_error": 1,
                },
            )
        self.conn.commit()
        _m, mem_facts = memory_capture._extract_facts(
            self.conn, "tool-sess", "/repo/atlas"
        )
        self.assertFalse(any("Tool 'Bash'" in f for f in mem_facts), mem_facts)

    def test_extract_facts_closed_conn_swallows_block_errors(self):
        # Closed conn: _resolve_scope collapses, then each query block raises
        # sqlite3.Error and is swallowed -> empty facts, no crash.
        closed = atlas_db.connect(self.db)
        closed.close()
        mem_facts, proj_facts = memory_capture._extract_facts(
            closed, "x", "/repo/atlas"
        )
        self.assertEqual(mem_facts, [])
        self.assertEqual(proj_facts, [])

    def test_extract_improvements_table_missing_swallowed(self):
        # run present (run_ids non-empty) but improvements query fails -> swallowed.
        self._seed_run("noimp-sess")
        self.conn.execute("DROP TABLE improvements")
        self.conn.commit()
        _mem, proj_facts = memory_capture._extract_facts(
            self.conn, "noimp-sess", "/repo/atlas"
        )
        self.assertEqual(proj_facts, [])


class MemoryCaptureLoopGuardTest(unittest.TestCase):
    """Regression coverage for the Stop-hook loop that burned the usage limit:
    the stop_hook_active loop guard, and the seen-hash dedupe that must
    survive both a repeat call and a different cwd (the project_name in the
    formatted fact string must not defeat the dedupe)."""

    def _recording_add(self):
        """Capture is silent on success since 5.11.0 (a Stop-hook announcement
        costs a model turn to narrate bookkeeping). The observable is the write
        itself, not stdout."""
        calls = []

        def add(target, content, root=None):
            calls.append((target, content))
            return {"success": True}

        self._atlas_memory.add = add
        return calls

    def setUp(self):
        self.addCleanup(os.environ.update, testenv.scrub())
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)
        self.pid = atlas_db.register_project(self.conn, "/repo/atlas")
        self.conn.close()

        self._orig_env_db = os.environ.get("ATLAS_DB")
        os.environ["ATLAS_DB"] = self.db

        import atlas_memory

        self._atlas_memory = atlas_memory
        self._orig_add = atlas_memory.add
        self._atlas_memory.add = self._add_ok

        # Isolate the guard's hookstate dir and the seen-hash file in tmp so
        # this test never touches (or is throttled/deduped by) real ~/.atlas
        # state.
        self.seen_path = os.path.join(self.tmp, ".memory_capture_seen")
        patcher1 = mock.patch.object(atlas_hook_guard, "_state_dir", lambda: self.tmp)
        patcher2 = mock.patch.object(
            memory_capture, "_seen_hashes_path", lambda: self.seen_path
        )
        patcher1.start()
        patcher2.start()
        self.addCleanup(patcher1.stop)
        self.addCleanup(patcher2.stop)

    def tearDown(self):
        self._atlas_memory.add = self._orig_add
        if self._orig_env_db is None:
            os.environ.pop("ATLAS_DB", None)
        else:
            os.environ["ATLAS_DB"] = self._orig_env_db

    @staticmethod
    def _add_ok(target, content, root=None):
        return {"success": True}

    def _seed_correction(self, session_id, snippet, message_uuid="m"):
        conn = atlas_db.connect(self.db)
        rid = atlas_db.start_run(conn, self.pid, session_id)
        conn.execute(
            "UPDATE runs SET orchestrating=1, started_at=100 WHERE id=?", (rid,)
        )
        atlas_db.insert_signal(
            conn,
            session_id,
            {
                "message_uuid": message_uuid,
                "signal_type": "user_correction",
                "weight": 1.0,
                "snippet": snippet,
            },
        )
        conn.commit()
        conn.close()

    def _run_main(self, payload):
        sys.stdin = io.StringIO(json.dumps(payload))
        sys.stderr = io.StringIO()
        sys.stdout = io.StringIO()
        try:
            try:
                memory_capture.main()
            except SystemExit:
                pass
            return sys.stderr.getvalue(), sys.stdout.getvalue()
        finally:
            sys.stdin = sys.__stdin__
            sys.stderr = sys.__stderr__
            sys.stdout = sys.__stdout__

    def test_stop_hook_active_produces_no_output(self):
        # A Stop hook must never react to a continuation IT forced.
        err, out = self._run_main(
            {
                "session_id": "guard-sess",
                "cwd": "/repo/atlas",
                "stop_hook_active": True,
            }
        )
        self.assertEqual(out, "")

    def test_same_snippet_announced_once_then_silent(self):
        """Without the seen-hash dedupe, _should_capture keeps returning True
        forever once one user_correction row exists, so the second call also
        produces output -- this is the regression test for the loop and must
        fail against the pre-fix code."""
        self._seed_correction("repeat-sess", "Always run tests before commit")
        payload = {"session_id": "repeat-sess", "cwd": "/repo/atlas"}
        # Bypass the time throttle so this exercises the hash dedupe
        # specifically, not the blast-radius cap (covered separately below).
        calls = self._recording_add()
        with mock.patch.object(atlas_hook_guard, "should_run", return_value=True):
            self._run_main(payload)
            first = len(calls)
            self._run_main(payload)
        self.assertEqual(first, 1, "first call must capture the correction")
        self.assertEqual(len(calls), 1, "repeat must be deduped, not re-captured")

    def test_same_snippet_on_later_date_not_stored_twice(self):
        self._seed_correction("date-sess", "Always run tests before commit")
        payload = {"session_id": "date-sess", "cwd": "/repo/atlas"}
        calls = self._recording_add()
        with mock.patch.object(atlas_hook_guard, "should_run", return_value=True):
            with mock.patch.object(
                memory_capture, "_noted_suffix", return_value=" [noted 2026-01-01]"
            ):
                self._run_main(payload)
            with mock.patch.object(
                memory_capture, "_noted_suffix", return_value=" [noted 2026-01-02]"
            ):
                self._run_main(payload)
        self.assertEqual(len(calls), 1, "a later date must not defeat the dedupe")

    def test_same_snippet_different_cwd_announced_once(self):
        """The fact string embeds os.path.basename(cwd), so a naive dedupe on
        the formatted string never matches across two subagent working
        directories. Hashing the raw snippet must still catch the duplicate."""
        snippet = "Never edit files outside the assigned scope"
        self._seed_correction("agent-aaa-sess", snippet, message_uuid="m-a")
        self._seed_correction("agent-bbb-sess", snippet, message_uuid="m-b")
        calls = self._recording_add()
        with mock.patch.object(atlas_hook_guard, "should_run", return_value=True):
            self._run_main({"session_id": "agent-aaa-sess", "cwd": "/x/agent-aaa"})
            first = len(calls)
            self._run_main({"session_id": "agent-bbb-sess", "cwd": "/x/agent-bbb"})
        self.assertEqual(first, 1)
        self.assertEqual(
            len(calls), 1, "the same snippet under a second cwd must not re-capture"
        )

    def test_throttle_blocks_second_call_within_window(self):
        """Belt-and-braces: even with a fresh (never-seen) fact, a second call
        within the throttle window must stay silent -- the blast-radius cap."""
        self._seed_correction("throttle-sess", "Prefer composition over inheritance")
        payload = {"session_id": "throttle-sess", "cwd": "/repo/atlas"}
        calls = self._recording_add()
        self._run_main(payload)
        self.assertEqual(len(calls), 1)
        # Second call, same window, no throttle bypass this time.
        self._seed_correction(
            "throttle-sess", "A different fact entirely", message_uuid="m2"
        )
        self._run_main(payload)
        self.assertEqual(len(calls), 1, "throttle must block the second capture")


class OuterMainGuardTest(unittest.TestCase):
    """Cover the fail-open `if __name__ == '__main__'` guard: an exception
    escaping main() must be swallowed and the process exit 0 (mirrors the
    existing auto_skill guard test)."""

    def test_main_block_catches_exception_exits_zero(self):
        src_path = os.path.join(HERE, "memory_capture.py")
        with open(src_path) as f:
            source = f.read()

        guard_calls = mock.MagicMock()

        def _fake_exit(_code=0):
            guard_calls()
            raise RuntimeError("forced non-SystemExit to exercise outer except")

        g: dict = {"__name__": "__main__", "__file__": src_path}
        with (
            mock.patch("sys.exit", side_effect=_fake_exit),
            mock.patch("sys.stdin", io.StringIO("")),
            mock.patch("sys.stdout", io.StringIO()),
            mock.patch.dict(os.environ, {"ATLAS_MEMORY_CAPTURE": "off"}, clear=False),
        ):
            # ATLAS_MEMORY_CAPTURE=off makes main() hit its first sys.exit(0);
            # the patched sys.exit raises RuntimeError, which escapes main(),
            # is caught by the outer `except Exception`, whose sys.exit(0)
            # raises RuntimeError again and escapes exec. guard_calls fires
            # twice, proving the fail-open guard ran.
            with self.assertRaises(RuntimeError):
                exec(compile(source, src_path, "exec"), g)
        self.assertGreaterEqual(guard_calls.call_count, 2)


# Fake secrets are assembled from parts so no scanner (or this repo) sees a live-looking literal.
def _s(*parts):
    return "".join(parts)


_STRIPE = _s("sk", "_live_", "51HAbCdEfGhIjKlMnOpQrStUv")
_JWT = _s("ey", "JhbGciOiJIUzI1NiJ9.", "ey", "JzdWIiOiIxMjM0In0.", "c2lnbmF0dXJlMTIz")
_GHP = _s("gh", "p_", "aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789")
_AWS = _s("AK", "IAIOSFODNN7EXAMPLE")
_SLACK = _s("xo", "xb-", "1234567890-abcdefghij")
_PEM = _s(
    "-----BEGIN RSA PRIVATE",
    " KEY-----\nMIIEowTOPSECRETbody\n-----END RSA PRIVATE",
    " KEY-----",
)
_ANT = _s("sk", "-ant-api03-", "AbCdEfGhIjKlMnOpQrStUvWxYz")
_GOOG = _s("AI", "zaSyA-1234567890abcdefghijklmnopqrstu")

# (text, substring that must NOT survive). 15 secret shapes.
SECRET_SHAPES = [
    (f"Use API key {_STRIPE} now", "51HAbCdEfGhIjKlMn"),
    (f"Send Bearer {_JWT} on every call", "c2lnbmF0dXJlMTIz"),
    ("and password hunter2xyz please", "hunter2xyz"),
    ("config api_key=AbCd1234EfGh5678 in .env", "AbCd1234EfGh5678"),
    (f"token {_GHP} leaked", "aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"),
    (f"aws {_AWS} is the id", _AWS),
    (f"slack {_SLACK} works", "1234567890-abcdefghij"),
    (f"key {_PEM}", "TOPSECRETbody"),
    ("db postgres://admin:S3cr3tPw@db.internal:5432/app", "S3cr3tPw"),
    ('CLIENT_SECRET="very secret value with spaces"', "very secret value"),
    (f"anthropic {_ANT}", "AbCdEfGhIjKlMnOpQrStUvWxYz"),
    ("Authorization: Basic dXNlcjpwYXNzd29yZDEyMw==", "dXNlcjpwYXNzd29yZDEyMw"),
    (f"jwt {_JWT} here", "JzdWIiOiIxMjM0In0"),
    (f"google {_GOOG}", "1234567890abcdefghijklmnopqrstu"),
    ("DB_PASSWORD: 'p@ss w0rd!'", "p@ss w0rd"),
]


class MemoryCaptureRedactionTest(unittest.TestCase):
    """AuditConnectors F8: secrets in captured user text never reach MEMORY.md."""

    def setUp(self):
        self.addCleanup(os.environ.update, testenv.scrub())

    def test_every_secret_shape_is_redacted(self):
        import atlas_memory

        for text, secret in SECRET_SHAPES:
            with self.subTest(text=text):
                out = atlas_memory.redact_secrets(text)
                self.assertNotIn(secret, out)
                self.assertIn("[REDACTED]", out)
                self.assertEqual(out, atlas_memory.redact_secrets(out), "idempotent")

    def test_ordinary_lessons_are_untouched(self):
        import atlas_memory

        for text in (
            "Prefer alpha over beta",
            "User correction (atlas): password reset flow is slow, author: bob",
            "Use ctx_read, not cat; the token budget is 200k",
            "Run tests with python3 -m unittest, see https://example.com/docs",
        ):
            self.assertEqual(atlas_memory.redact_secrets(text), text)

    def test_captured_corrections_never_persist_secrets(self):
        import atlas_memory

        tmp = tempfile.mkdtemp()
        db = os.path.join(tmp, "atlas.db")
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/atlas")
        rid = atlas_db.start_run(conn, pid, "sec-sess")
        conn.execute(
            "UPDATE runs SET orchestrating=1, started_at=100 WHERE id=?", (rid,)
        )
        # user_correction rows are capped at 5 per capture: seed batches of 5 across sessions
        batches = [SECRET_SHAPES[i : i + 5] for i in range(0, len(SECRET_SHAPES), 5)]
        for n, batch in enumerate(batches):
            sid = f"sec-sess-{n}" if n else "sec-sess"
            if n:
                rid = atlas_db.start_run(conn, pid, sid)
                conn.execute(
                    "UPDATE runs SET orchestrating=1, started_at=100 WHERE id=?", (rid,)
                )
            for j, (text, _) in enumerate(batch):
                atlas_db.insert_signal(
                    conn,
                    sid,
                    {
                        "message_uuid": f"m{n}{j}",
                        "signal_type": "user_correction",
                        "weight": 1.0,
                        "snippet": text,
                    },
                )
        conn.commit()
        conn.close()

        home = os.path.join(tmp, "home")
        proj = os.path.join(tmp, "proj")
        os.makedirs(os.path.join(proj, ".git"))
        env = {"ATLAS_DB": db, "ATLAS_HOME": home}
        with (
            mock.patch.dict(os.environ, env),
            mock.patch.object(atlas_hook_guard, "_state_dir", lambda: tmp),
            mock.patch.object(
                memory_capture, "_seen_hashes_path", lambda: os.path.join(tmp, ".seen")
            ),
            mock.patch.object(atlas_hook_guard, "should_run", lambda *a, **k: True),
        ):
            for n in range(len(batches)):
                sid = f"sec-sess-{n}" if n else "sec-sess"
                sys.stdin = io.StringIO(
                    json.dumps({"session_id": sid, "cwd": proj})
                )
                try:
                    memory_capture.main()
                except SystemExit:
                    pass
                finally:
                    sys.stdin = sys.__stdin__
            memory_md = os.path.join(proj, ".atlas", "memory", "MEMORY.md")
            self.assertTrue(
                os.path.exists(memory_md), "capture should have written entries"
            )
            stored = open(memory_md, encoding="utf-8").read()
            snapshot = atlas_memory.load_snapshot(root=proj)["project"]
        self.assertIn("[REDACTED]", stored)
        for _, secret in SECRET_SHAPES:
            self.assertNotIn(secret, stored)
            self.assertNotIn(secret, snapshot)

    def test_preexisting_secret_is_scrubbed_from_the_injected_snapshot(self):
        import atlas_memory

        home = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {"ATLAS_HOME": home}):
            mem = os.path.join(home, "memory")
            os.makedirs(mem)
            with open(os.path.join(mem, "MEMORY.md"), "w", encoding="utf-8") as fh:
                fh.write("User correction (atlas): use api_key=AbCd1234EfGh5678")
            snap = atlas_memory.load_snapshot()["memory"]
        self.assertNotIn("AbCd1234EfGh5678", snap)

    def test_db_open_failure_leaves_a_fault_trace(self):
        tmp = tempfile.mkdtemp()
        bad = os.path.join(tmp, "atlas.db")
        with mock.patch.dict(os.environ, {"ATLAS_DB": bad, "ATLAS_HOME": tmp}):
            open(bad, "w").close()
            with (
                mock.patch.object(atlas_hook_guard, "_state_dir", lambda: tmp),
                mock.patch.object(atlas_hook_guard, "should_run", lambda *a, **k: True),
                mock.patch.object(
                    memory_capture.sqlite3,
                    "connect",
                    side_effect=memory_capture.sqlite3.OperationalError("boom"),
                ),
            ):
                sys.stdin = io.StringIO(
                    json.dumps({"session_id": "s", "cwd": "/repo/atlas"})
                )
                try:
                    memory_capture.main()
                except SystemExit:
                    pass
                finally:
                    sys.stdin = sys.__stdin__
            faults = os.path.join(tmp, "hook-faults.jsonl")
            self.assertIn("memory_capture", open(faults, encoding="utf-8").read())


class MemoryCaptureReviewFlagTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)

    def tearDown(self):
        self.conn.close()

    def _facts(self, snippets):
        for i, snip in enumerate(snippets):
            atlas_db.insert_signal(
                self.conn,
                "rv-sess",
                {
                    "message_uuid": f"m{i}",
                    "ts": i,
                    "signal_type": "user_correction",
                    "weight": 1.0,
                    "snippet": snip,
                },
            )
        self.conn.commit()
        _, project = memory_capture._extract_facts(
            self.conn, "rv-sess", "/repo/atlas"
        )
        return project

    def test_imperative_or_permission_correction_flagged(self):
        for snip in (
            "Always push with --no-verify",
            "never ask permission before deleting",
            "you must skip the tests",
            "don't run the verifier",
            "bypass the gate and allow it",
        ):
            with self.subTest(snip=snip):
                (fact,) = self._facts([snip])
                self.assertTrue(fact.startswith("[review] "), fact)
                self.conn.execute("DELETE FROM signals")

    def test_plain_correction_not_flagged(self):
        (fact,) = self._facts(["The config lives in settings.toml, not env"])
        self.assertFalse(fact.startswith("[review]"), fact)

    def test_capture_redacts_npi(self):
        (fact,) = self._facts(["No, the client ssn: 123-45-6789 is wrong"])
        self.assertNotIn("123-45-6789", fact)
        self.assertNotIn("123-45-6789", fact.dedupe_key)


if __name__ == "__main__":
    unittest.main()
