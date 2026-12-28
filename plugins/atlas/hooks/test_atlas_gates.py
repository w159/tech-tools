import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402
import json
import shutil
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "atlas_gates.py"
SESSION = "sess-gates-1"


def _run(db, root, env_extra=None):
    env = dict(os.environ, ATLAS_DB=db, ATLAS_HOME=str(Path(db).parent))
    env.pop("ATLAS_GATE", None)
    env.update(env_extra or {})
    p = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--session",
            SESSION,
            "--root",
            str(root),
            "--json",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    return p, json.loads(p.stdout)


class AtlasGatesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "docs").mkdir(parents=True)
        self.db = str(Path(self.tmp.name) / "home" / "atlas.db")
        Path(self.db).parent.mkdir()
        sys.path.insert(0, str(HERE.parent / "scripts"))
        import atlas_db

        conn = sqlite3.connect(self.db)
        atlas_db.init(conn)
        conn.execute(
            "INSERT INTO runs (project_id, session_id, orchestrating, started_at) VALUES (1,?,1,?)",
            (SESSION, 1.0),
        )
        conn.execute(
            "INSERT INTO friction_events (session_id, category, weight, snippet, ts) "
            "VALUES (?, 'dispatch_denied:toolkit', 1, 'no TOOLS block', 5.0)",
            (SESSION,),
        )
        conn.commit()
        self.conn = conn

    def _count(self):
        return self.conn.execute("SELECT COUNT(*) FROM friction_events").fetchone()[0]

    def _write_verdict(self, session, blocked, letters):
        run = self.root / ".atlas" / ".run"
        run.mkdir(parents=True, exist_ok=True)
        (run / "stop-verdict.json").write_text(
            json.dumps(
                {
                    "sessions": {
                        session: {"blocked": blocked, "letters": letters, "at": 1.0}
                    }
                }
            )
        )

    def _stop_line(self, doc):
        comp = next(g for g in doc["groups"] if g["id"] == "completion")
        return [l for l in comp["lines"] if l["id"] == "stop-verdict"]

    def test_stop_verdict_blocked_names_the_refusing_gate(self):
        self._write_verdict(SESSION, True, ["s", "i"])
        _, doc = _run(self.db, self.root)
        (line,) = self._stop_line(doc)
        self.assertEqual(line["label"], "Last Stop blocked")
        self.assertEqual(line["detail"], "Team gate, Todos drained")
        self.assertTrue(
            line["ok"]
        )  # a record, not a check: it never adds to the failing count

    def test_stop_verdict_prefers_the_recorded_plain_reason(self):
        run = self.root / ".atlas" / ".run"
        run.mkdir(parents=True, exist_ok=True)
        (run / "stop-verdict.json").write_text(
            json.dumps(
                {
                    "sessions": {
                        SESSION: {
                            "blocked": True,
                            "letters": ["r"],
                            "why": ["1 todo open"],
                            "at": 1.0,
                        }
                    }
                }
            )
        )
        _, doc = _run(self.db, self.root)
        (line,) = self._stop_line(doc)
        self.assertEqual(line["detail"], "1 todo open")

    def test_stop_verdict_never_shows_a_bare_gate_letter(self):
        self._write_verdict(SESSION, True, ["r"])  # an old record: no `why`
        _, doc = _run(self.db, self.root)
        (line,) = self._stop_line(doc)
        self.assertNotEqual(line["detail"], "r")
        self.assertGreater(len(line["detail"]), 1)

    def test_stop_verdict_allowed(self):
        self._write_verdict(SESSION, False, [])
        _, doc = _run(self.db, self.root)
        (line,) = self._stop_line(doc)
        self.assertEqual(line["label"], "Last Stop allowed")

    def _store(self, gamma_status="pending"):
        fx = json.loads(
            (HERE.parent / "contracts" / "open-work-store.json").read_text()
        )
        items = json.loads(
            json.dumps(fx["items"]).replace('"SESSION"', json.dumps(SESSION))
        )
        for it in items:
            if it["id"] == "t56c769ef":
                it["status"] = gamma_status
        run = self.root / ".atlas" / ".run"
        run.mkdir(parents=True, exist_ok=True)
        (run / "todos.json").write_text(json.dumps({"version": 1, "items": items}))
        return fx["expect"]

    def test_open_work_one_store_gates_stop_and_counts_agree(self):
        # Live run 150-74d8931b-1: Stop said "1 open todo item(s)" while the gates rows read
        # green. One store, one rule: Stop, the gates rows and the helper's counts all state it.
        import atlas_todo
        import completion_gate_core as cg

        expect = self._store()
        board = atlas_todo.load(str(self.root))
        stop = cg._open_work_count("", self.root, SESSION)  # what Stop's (r) reports
        self.assertEqual(stop, expect["open"])
        self.assertEqual(atlas_todo.counts(board, SESSION)["open"], stop)
        _, doc = _run(self.db, self.root)
        comp = {
            l["id"]: l
            for l in next(g for g in doc["groups"] if g["id"] == "completion")["lines"]
        }
        self.assertFalse(comp["i"]["ok"])
        self.assertEqual(comp["i"]["detail"], f"{stop} open")
        ev = expect["evidence"]
        self.assertEqual(
            atlas_todo.plan_evidence(board, SESSION), (ev["ok"], ev["total"])
        )
        # No code changed in this run: Stop's own (a) does not apply, so the row is green (critique 14: an amber row beside a Stop that allowed), and still says the figure.
        self.assertTrue(comp["a"]["ok"])
        self.assertEqual(
            comp["a"]["detail"], f"{ev['ok']} of {ev['total']} done with evidence"
        )
        # the open row closes: Stop's count and the Todos drained row go green together
        self._store("completed")
        self.assertEqual(cg._open_work_count("", self.root, SESSION), 0)
        _, doc = _run(self.db, self.root)
        comp = {
            l["id"]: l
            for l in next(g for g in doc["groups"] if g["id"] == "completion")["lines"]
        }
        self.assertTrue(comp["i"]["ok"])
        self.assertNotIn("detail", comp["i"])

    def test_no_stop_verdict_for_this_session_means_no_line(self):
        self._write_verdict("someone-else", True, ["s"])
        _, doc = _run(self.db, self.root)
        self.assertEqual(self._stop_line(doc), [])

    @mock.patch.dict(os.environ, {"ATLAS_MODE": "team"})
    def test_shape_and_fix_text(self):
        # (c) is scoped to code-shipping runs: record a non-docs write.
        import atlas_db

        rid = atlas_db.current_run_id(self.conn, SESSION) or atlas_db.latest_run_id(
            self.conn, SESSION
        )
        atlas_db.log_event(self.conn, rid, "Write", "main", 1, "src/app.py")
        self.conn.commit()
        p, doc = _run(self.db, self.root)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(
            [g["id"] for g in doc["groups"]], ["completion", "tripwire", "routing", "phases"]
        )
        self.assertIsInstance(doc["generatedAt"], int)
        comp = doc["groups"][0]
        by_id = {ln["id"]: ln for ln in comp["lines"]}
        # G4: a repo that never had a CHANGELOG gets an advisory (ok), not a block
        self.assertTrue(by_id["c"]["ok"])
        # a CHANGELOG that exists but is empty still blocks
        (self.root / "docs" / "CHANGELOG.md").write_text("")
        _, doc_present = _run(self.db, self.root)
        present = {ln["id"]: ln for ln in doc_present["groups"][0]["lines"]}
        self.assertFalse(present["c"]["ok"])
        self.assertIn("CHANGELOG", present["c"]["fix"])
        trip = {ln["id"]: ln for ln in doc["groups"][1]["lines"]}
        self.assertTrue(trip["armed"]["ok"])
        self.assertEqual(trip["inline"]["detail"], "1 direct calls since the last dispatch, limit 4")  # the logged code write
        self.assertEqual(trip["deny0"]["label"], "Denied: toolkit")

    def test_no_side_effects(self):
        before = self._count()
        _run(self.db, self.root)
        self.assertEqual(self._count(), before)
        self.assertEqual(
            [
                p.name
                for p in self.root.rglob("*")
                if "block" in p.name or "seen" in p.name
            ],
            [],
        )

    def test_broken_db_isolates_error(self):
        p, doc = _run(str(Path(self.tmp.name) / "missing" / "x.db"), self.root)
        self.assertEqual(p.returncode, 0)
        groups = {g["id"]: g for g in doc["groups"]}
        self.assertIn("error", groups["tripwire"])
        self.assertIn("error", groups["routing"])
        self.assertNotIn("error", groups["completion"])

    def _native_bash_ok(self, agent, lean_ctx=True):
        self.conn.execute(
            "INSERT INTO session_logs (session_id, agent) VALUES (?,?)",
            (SESSION, agent),
        )
        self.conn.execute(
            "INSERT INTO tool_calls (session_id, tool_use_id, tool_name, kind) "
            "VALUES (?, 'tu-1', 'Bash', 'builtin')",
            (SESSION,),
        )
        self.conn.commit()
        env = {}
        if lean_ctx:  # a reachable replacement: binary on PATH + server in .mcp.json
            bindir = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, bindir, ignore_errors=True)
            exe = bindir / "lean-ctx"
            exe.write_text("#!/bin/sh\n")
            exe.chmod(0o755)
            env["PATH"] = f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"
            Path(self.root, ".mcp.json").write_text(
                json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
            )
        else:  # a host with lean-ctx installed and configured user-wide must not leak into the no-lean-ctx case
            env["PATH"] = os.pathsep.join(
                d for d in os.environ.get("PATH", "").split(os.pathsep) if d and not shutil.which("lean-ctx", path=d)
            )
        _, doc = _run(self.db, self.root, env)
        routing = next(g for g in doc["groups"] if g["id"] == "routing")
        return {ln["id"]: ln["ok"] for ln in routing["lines"]}

    def test_native_bash_counts_in_claude_session(self):
        self.assertFalse(self._native_bash_ok("claude")["native-Bash"])

    def test_native_bash_is_the_route_without_lean_ctx(self):
        """No lean-ctx here: a native call is the only route, not a miss (the band
        read "gates ✖" for it in the 2026-11-10 live run)."""
        self.assertTrue(self._native_bash_ok("claude", lean_ctx=False)["native-Bash"])

    def test_native_bash_ignored_in_omp_session(self):
        ok = self._native_bash_ok("omp")
        self.assertNotIn("native-Bash", ok)
        self.assertIn("native-Read", ok)

    def test_gate_off(self):
        _, doc = _run(self.db, self.root, {"ATLAS_GATE": "off"})
        self.assertEqual(doc["groups"][0]["error"], "gate is off")


class AtlasGatesInProcess(unittest.TestCase):
    """Direct calls of the group builders against a private DB (no subprocess)."""

    def setUp(self):
        from unittest import mock

        self.mock = mock
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = str(Path(self.tmp.name) / "atlas.db")
        sys.path.insert(0, str(HERE.parent / "scripts"))
        import atlas_db
        import atlas_gates

        self.atlas_db, self.gates = atlas_db, atlas_gates
        patcher = mock.patch.dict(
            os.environ, {"ATLAS_DB": self.db, "ATLAS_HOME": self.tmp.name}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("ATLAS_TRIPWIRE_THRESHOLD", None)
        self.conn = sqlite3.connect(self.db)
        atlas_db.init(self.conn)
        self.conn.execute(
            "INSERT INTO runs (project_id, session_id, orchestrating, started_at) VALUES (1,?,1,?)",
            (SESSION, 1.0),
        )
        self.conn.commit()
        self.addCleanup(self.conn.close)

    def _inline_ops(self, n):
        rid = self.atlas_db.current_run_id(self.conn, SESSION)
        for i in range(n):
            self.atlas_db.log_event(self.conn, rid, "Write", "main", 1, f"src/f{i}.py")
        self.conn.commit()

    def _tripwire(self):
        return {ln["id"]: ln for ln in self.gates.tripwire_group(SESSION)["lines"]}

    @mock.patch.dict(os.environ, {"ATLAS_MODE": "team"})
    def test_inline_limit_default_is_four_and_strict(self):
        self._inline_ops(3)
        self.assertTrue(self._tripwire()["inline"]["ok"])
        self.assertEqual(self._tripwire()["inline"]["detail"], "3 direct calls since the last dispatch, limit 4")
        self._inline_ops(1)
        line = self._tripwire()["inline"]
        self.assertEqual(line["detail"], "4 direct calls since the last dispatch, limit 4")
        self.assertFalse(line["ok"])

    @mock.patch.dict(os.environ, {"ATLAS_MODE": "team"})
    def test_inline_limit_env_override_and_bad_value_fallback(self):
        self._inline_ops(4)
        with self.mock.patch.dict(os.environ, {"ATLAS_TRIPWIRE_THRESHOLD": "5"}):
            line = self._tripwire()["inline"]
            self.assertEqual((line["ok"], line["detail"]), (True, "4 direct calls since the last dispatch, limit 5"))
        with self.mock.patch.dict(os.environ, {"ATLAS_TRIPWIRE_THRESHOLD": "lots"}):
            line = self._tripwire()["inline"]
            self.assertEqual((line["ok"], line["detail"]), (False, "4 direct calls since the last dispatch, limit 4"))

    def test_completion_group_lists_every_gate_that_can_block_stop(self):
        """Critique 6: the team gate (s) blocks Stop but had no row. (r) is decided at Stop alone, evaluate() never fails it: no row."""
        import completion_gate as cg

        def group(failed):
            with (
                self.mock.patch.object(
                    cg, "_delegation_state", return_value=(False, [], "")
                ),
                self.mock.patch.object(
                    cg, "_session_is_orchestrating", return_value=True
                ),
                self.mock.patch.object(cg, "evaluate", return_value={"failed": failed}),
                self.mock.patch.object(
                    cg,
                    "_team_gate",
                    return_value=(2, False) if "s" in failed else (None, False),
                ),
            ):
                return {
                    ln["id"]: ln
                    for ln in self.gates.completion_group(
                        SESSION, Path(self.tmp.name), ""
                    )["lines"]
                }

        by_id = group(["s"])
        self.assertEqual(by_id["s"]["label"], "Team gate")
        self.assertFalse(by_id["s"]["ok"])
        self.assertIn("spawn-team", by_id["s"]["fix"])  # a failing row says what to do
        self.assertNotIn("r", by_id)
        self.assertTrue(group([])["s"]["ok"])

    def test_evidence_row_follows_stop_when_the_run_changed_no_code(self):
        """Critique 14: `Evidence captured` is amber only where Stop's own (a) applies (the run changed non-docs code); a read-only run with plan rows lacking evidence is green, its figure kept."""
        import completion_gate as cg

        def row(code_changed):
            with (
                self.mock.patch.object(
                    cg, "_delegation_state", return_value=(False, [], "")
                ),
                self.mock.patch.object(
                    cg, "_session_is_orchestrating", return_value=True
                ),
                self.mock.patch.object(cg, "evaluate", return_value={"failed": []}),
                self.mock.patch.object(cg, "_team_gate", return_value=(None, False)),
                self.mock.patch.object(
                    self.gates, "_plan_evidence", return_value=(0, 5)
                ),
                self.mock.patch.object(
                    self.gates, "_code_changed", return_value=code_changed
                ),
            ):
                lines = self.gates.completion_group(SESSION, Path(self.tmp.name), "")[
                    "lines"
                ]
                return next(ln for ln in lines if ln["id"] == "a")

        self.assertTrue(row(False)["ok"])
        self.assertEqual(row(False)["detail"], "0 of 5 done with evidence")
        self.assertFalse(row(True)["ok"])

    def test_gate_labels_are_plain_words(self):
        """Critique 14: no `Colony channel used`, `Inline ops since last dispatch` or `Orchestration armed` on the tab."""
        self.assertEqual(self.gates._LABELS["p"], "Team channel used")
        line = self._tripwire()
        self.assertEqual(line["armed"]["label"], "Full Stop checks")
        with mock.patch.dict(os.environ, {"ATLAS_MODE": "team"}):
            line = self._tripwire()
        self.assertEqual(line["armed"]["label"], "Team mode")
        self.assertEqual(
            line["inline"]["label"], "Lead hands work to subagents"
        )

    def test_the_main_loop_has_no_inline_limit(self):
        self._inline_ops(40)
        line = self._tripwire()["inline"]
        self.assertEqual((line["ok"], line["detail"]), (True, "40 direct calls since the last dispatch, no limit"))

    def test_team_row_is_the_stop_gates_own_team_gate(self):
        """Critique 7 A1: `Team gate` is red exactly when completion_gate._team_gate says Stop blocks on (s), whatever evaluate() lists."""
        import completion_gate as cg

        def row(failed, team):
            with (
                self.mock.patch.object(
                    cg, "_delegation_state", return_value=(False, [], "")
                ),
                self.mock.patch.object(
                    cg, "_session_is_orchestrating", return_value=True
                ),
                self.mock.patch.object(cg, "evaluate", return_value={"failed": failed}),
                self.mock.patch.object(cg, "_team_gate", return_value=team) as tg,
            ):
                out = {
                    ln["id"]: ln
                    for ln in self.gates.completion_group(
                        SESSION, Path(self.tmp.name), ""
                    )["lines"]
                }
                self.assertEqual(tg.call_count, 1)
                return out["s"]

        self.assertFalse(row([], (2, False))["ok"])  # Stop would block on (s)
        self.assertTrue(row(["s"], (None, False))["ok"])  # Stop would not
        self.assertTrue(
            row([], (2, True))["ok"]
        )  # ATLAS_TEAM_GATE=off: advisory, not a block

    def test_armed_line_reports_state(self):
        line = self._tripwire()["armed"]
        self.assertEqual((line["ok"], line["detail"]), (True, "on"))
        self.conn.execute("UPDATE runs SET orchestrating=0")
        self.conn.commit()
        line = self._tripwire()["armed"]
        self.assertEqual((line["ok"], line["detail"]), (True, "off"))

    def test_denial_age_uses_seconds_then_minutes_and_truncates_snippet(self):
        now = 10_000.0
        rows = [
            ("dispatch_denied:a", "x" * 100, now - 119),
            ("dispatch_denied:b", "boundary", now - 120),
            ("dispatch_denied:c", None, now - 600),
            ("dispatch_denied:d", "future", now + 50),
            ("other:e", "ignored", now - 1),
        ]
        for cat, snip, ts in rows:
            self.conn.execute(
                "INSERT INTO friction_events (session_id, category, weight, snippet, ts) VALUES (?,?,1,?,?)",
                (SESSION, cat, snip, ts),
            )
        self.conn.commit()
        with self.mock.patch.object(self.gates.time, "time", return_value=now):
            lines = self.gates.tripwire_group(SESSION)["lines"]
        deny = [ln for ln in lines if ln["id"].startswith("deny")]
        self.assertEqual(
            [(ln["label"], ln["detail"], ln["ok"]) for ln in deny],
            [
                ("Denied: d", "future (0s ago)", False),
                ("Denied: a", "x" * 80 + " (119s ago)", False),
                ("Denied: b", "boundary (2m ago)", False),
                ("Denied: c", " (10m ago)", False),
            ],
        )

    def test_routing_counts_only_matching_kind_and_server(self):
        self.conn.execute(
            "INSERT INTO session_logs (session_id, agent) VALUES (?, 'claude')",
            (SESSION,),
        )
        calls = [
            ("mcp", "lean-ctx", "ctx_read", 1),
            ("mcp", "Lean_Ctx", "ctx_search", 0),
            ("mcp", "other", "x", 0),
            ("builtin", "lean-ctx", "Read", 0),
            ("builtin", None, "Read", 0),
            ("builtin", None, "Edit", 0),
        ]
        for i, (k, s, t, d) in enumerate(calls):
            self.conn.execute(
                "INSERT INTO tool_calls (session_id, tool_use_id, tool_name, kind, server, denied) VALUES (?,?,?,?,?,?)",
                (SESSION, f"tu{i}", t, k, s, d),
            )
        self.conn.commit()
        lines = {ln["id"]: ln for ln in self.gates.routing_group(SESSION)["lines"]}
        note = self.gates._ROUTING_NOTE
        self.assertEqual(lines["lean-ctx"]["detail"], f"2 {note}")
        self.assertEqual(lines["context-mode"]["detail"], f"0 {note}")
        self.assertTrue(
            all(lines[n]["ok"] for n in ("lean-ctx", "context-mode", "claude-mem"))
        )
        self.assertEqual(
            {k for k in lines if not k.startswith("native-")},
            {"lean-ctx", "context-mode", "claude-mem", "denied"},
        )
        self.assertEqual(
            (lines["native-Read"]["ok"], lines["native-Read"]["detail"]),
            (False, f"2 {note}"),
        )
        self.assertTrue(lines["native-Grep"]["ok"])
        self.assertEqual(
            (lines["denied"]["ok"], lines["denied"]["detail"]), (False, f"1 {note}")
        )

    def test_a_session_where_nothing_ran_marks_every_line_pending(self):
        doc = self.gates.build("nothing-ran", self.tmp.name)
        lines = [ln for g in doc["groups"] for ln in g["lines"] if ln["ok"]]
        self.assertTrue(lines)
        self.assertEqual([ln["id"] for ln in lines if not ln.get("pending")], [])

    def test_lines_with_data_are_not_pending(self):
        self._inline_ops(1)
        self.atlas_db.upsert_session_log(self.conn, SESSION, agent="claude")
        self.conn.commit()
        lines = self._tripwire()
        self.assertNotIn("pending", lines["inline"])
        self.assertNotIn(
            True, [ln.get("pending", False) for ln in self.gates.routing_group(SESSION)["lines"]]
        )

    def test_routing_no_calls_all_ok(self):
        lines = self.gates.routing_group(SESSION)["lines"]
        self.assertTrue(all(ln["ok"] for ln in lines))
        self.assertEqual(
            [ln["id"] for ln in lines][-5:],
            ["native-Read", "native-Grep", "native-Glob", "native-Bash", "denied"],
        )

    def test_build_timestamp_is_epoch_milliseconds_and_isolates_failures(self):
        with self.mock.patch.object(self.gates.time, "time", return_value=1234.5):
            doc = self.gates.build(SESSION, self.tmp.name)
        self.assertEqual(doc["generatedAt"], 1234500)
        with self.mock.patch.object(
            self.gates, "tripwire_group", side_effect=ValueError("bad")
        ):
            doc = self.gates.build(SESSION, self.tmp.name)
        trip = doc["groups"][1]
        self.assertEqual(
            trip,
            {
                "id": "tripwire",
                "title": "Dispatch tripwire",
                "lines": [],
                "error": "ValueError: bad",
            },
        )
        self.assertEqual(len(doc["groups"][2]["lines"]) > 0, True)

    def test_main_requires_json_flag_and_prints_document(self):
        import contextlib
        import io

        with (
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as cm,
        ):
            self.gates.main(["--session", SESSION, "--root", self.tmp.name])
        self.assertEqual(cm.exception.code, 2)
        for argv in (["--root", "/r", "--json"], ["--session", SESSION, "--json"]):
            with (
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as cm,
            ):
                self.gates.main(argv)
            self.assertEqual(cm.exception.code, 2, argv)
        buf = io.StringIO()
        with self.mock.patch.object(
            self.gates, "build", return_value={"groups": []}
        ) as b:
            with contextlib.redirect_stdout(buf):
                rc = self.gates.main(
                    [
                        "--session",
                        SESSION,
                        "--root",
                        "/r",
                        "--transcript",
                        "/t",
                        "--json",
                    ]
                )
        b.assert_called_once_with(SESSION, "/r", "/t")
        self.assertEqual((rc, json.loads(buf.getvalue())), (0, {"groups": []}))


if __name__ == "__main__":
    unittest.main()
