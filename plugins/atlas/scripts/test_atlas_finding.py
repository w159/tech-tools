"""atlas_finding.py -- the write path the completion gate reads.

The bug this file guards: atlas:verifier runs with Write disallowed and had no
way to put a verdict into .atlas/.run/findings.json, so verdicts stayed prose,
gate condition (b) tripped, and the orchestrator re-dispatched. These tests
assert the CLI produces exactly the shape condition (b) accepts.

Stdlib only.
"""

from __future__ import annotations

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_db
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "atlas_finding.py"
GATE = Path(__file__).resolve().parent.parent / "hooks" / "completion_gate.py"


def _run(args, cwd):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )


def _findings(root: Path):
    return json.loads((root / ".atlas" / ".run" / "findings.json").read_text())


class AtlasFindingTmpEvidence(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "docs").mkdir()
        self.addCleanup(self._tmp.cleanup)

    def _stamp(self, status, *evidence):
        args = ["--id", "S1", "--status", status, "--title", "t"]
        for e in evidence:
            args += ["--evidence", e]
        return _run(args, self.root)

    def test_verified_on_tmp_only_evidence_is_refused(self):
        r = self._stamp("verified", "/tmp/check.py:3", "python3 /private/tmp/v.py", "/var/folders/ab/x.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(".atlas/evidence/", r.stderr)
        self.assertFalse((self.root / ".atlas" / ".run" / "findings.json").exists())

    def test_durable_evidence_or_other_status_is_accepted(self):
        for args in (("verified", "/tmp/a.py", "tests/test_a.py::T::t"), ("verified", "/tmp/a.py", "a.py:1"),
                     ("needs-evidence", "/tmp/a.py")):
            self.assertEqual(self._stamp(*args).returncode, 0, args)


class AtlasFindingCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "docs").mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_creates_file_and_appends_entry(self):
        r = _run(
            ["--id", "S1", "--status", "verified", "--title", "budget sums income"],
            self.root,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        items = _findings(self.root)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "S1")
        self.assertEqual(items[0]["status"], "verified")
        self.assertIn("verified_at", items[0])

    def _stamp(self, db, status="verified"):
        env = {**os.environ, "ATLAS_DB": str(db), "CLAUDE_CODE_SESSION_ID": "sess-f"}
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--id", "S1", "--status", status, "--title", "t"],
            cwd=str(self.root), env=env, capture_output=True, text=True,
        )

    def test_verified_write_succeeds_with_no_reachable_db(self):
        blocker = self.root / "not-a-dir"
        blocker.write_text("")
        r = self._stamp(blocker / "atlas.db")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(r.stdout.count("\n"), 1)
        self.assertEqual(_findings(self.root)[0]["status"], "verified")

    def test_only_a_verified_write_logs_an_event_on_the_session_run(self):
        db = self.root / "atlas.db"
        conn = atlas_db.connect(str(db))
        self.addCleanup(conn.close)
        atlas_db.init(conn)
        rid = atlas_db.start_run(conn, atlas_db.register_project(conn, str(self.root)), "sess-f")
        for status in ("open", "verified"):
            self.assertEqual(self._stamp(db, status).returncode, 0)
        rows = conn.execute("SELECT run_id, tool, context FROM events").fetchall()
        self.assertEqual(rows, [(rid, atlas_db.VERIFIED_EVENT, "S1")])

    def test_confirms_in_one_short_line_and_json_prints_the_entry(self):
        """The caller passed every field: the default names id, status and path and does not echo the record."""
        args = ["--id", "S1", "--status", "verified", "--title", "budget sums income", "--evidence", "a.py:1"]
        r = _run(args, self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"\Awrote S1 \[verified\] -> \S*findings\.json\n\Z")
        self.assertNotIn("budget sums income", r.stdout)
        full = _run(args + ["--json"], self.root).stdout
        entry = json.loads(full.split(" -> ", 1)[1])
        self.assertEqual(("S1", "verified", ["a.py:1"]), (entry["id"], entry["status"], entry["evidence"]))

    def test_writer_defaults_to_the_caller_not_the_verifier(self):
        """A row the lead stamps from its own test run must not read as an
        independent atlas:verifier verdict (live run 2026-11-10)."""
        import os

        env = {k: v for k, v in os.environ.items() if k != "ATLAS_WORKER_NAME"}
        base = ["--status", "verified", "--title", "t"]
        import atlas_todo

        tok = atlas_todo.issue_owner_token(str(self.root), "impl-auth")
        for args, extra, want in (
            (["--id", "L1"], {}, "lead"),
            # a bare env name is a claim: it counts only with the seat's owner token
            (["--id", "W0"], {"ATLAS_WORKER_NAME": "impl-auth"}, "lead"),
            (["--id", "W1"], {"ATLAS_WORKER_NAME": "impl-auth", "ATLAS_PROJECT_ROOT": str(self.root),
                              "ATLAS_OWNER_TOKEN": tok}, "impl-auth"),
            (["--id", "V1", "--by", "atlas:verifier"], {}, "atlas:verifier"),
        ):
            r = subprocess.run(
                [sys.executable, str(SCRIPT), *args, *base],
                cwd=str(self.root), capture_output=True, text=True, env={**env, **extra},
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(_findings(self.root)[-1]["verified_by"], want)

    def test_entry_records_who_actually_ran_the_stamper(self):
        """stamped_by is the caller even when --by names someone else, so the gate can tell a self-stamp."""
        import os

        env = {k: v for k, v in os.environ.items() if k != "ATLAS_WORKER_NAME"}
        for args, want_by, want_stamped in (
            (["--id", "L1"], "lead", "lead"),
            (["--id", "V1", "--by", "atlas:verifier"], "atlas:verifier", "lead"),
        ):
            r = subprocess.run(
                [sys.executable, str(SCRIPT), *args, "--status", "verified", "--title", "t"],
                cwd=str(self.root), capture_output=True, text=True, env=env,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            row = _findings(self.root)[-1]
            self.assertEqual((row["verified_by"], row["stamped_by"]), (want_by, want_stamped))

    def test_verifier_prompts_pass_their_identity(self):
        """Both verifier definitions stamp --by atlas:verifier explicitly."""
        here = Path(__file__).resolve().parent.parent
        for rel in ("agents/verifier.md", "omp/agents/verifier.md"):
            self.assertIn("--by atlas:verifier", (here / rel).read_text(), rel)

    def test_appends_rather_than_overwrites(self):
        _run(["--id", "S1", "--status", "open", "--title", "a"], self.root)
        _run(["--id", "S2", "--status", "verified", "--title", "b"], self.root)
        self.assertEqual([i["id"] for i in _findings(self.root)], ["S1", "S2"])

    def test_repeatable_evidence_flags(self):
        _run(
            [
                "--id",
                "S1",
                "--status",
                "verified",
                "--title",
                "t",
                "--evidence",
                "a.py:1",
                "--evidence",
                ".atlas/evidence/run.log",
                "--reproduction",
                "pytest -q",
            ],
            self.root,
        )
        entry = _findings(self.root)[0]
        self.assertEqual(entry["evidence"], ["a.py:1", ".atlas/evidence/run.log"])
        self.assertEqual(entry["reproduction"], "pytest -q")

    def test_rejects_status_outside_the_schema_enum(self):
        r = _run(["--id", "S1", "--status", "done", "--title", "t"], self.root)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.root / ".atlas" / ".run" / "findings.json").exists())

    def test_unwraps_dict_shaped_ledger_without_dropping_entries(self):
        run = self.root / ".atlas" / ".run"
        run.mkdir(parents=True)
        (run / "findings.json").write_text(json.dumps({"findings": [{"id": "OLD"}]}))
        _run(["--id", "S1", "--status", "verified", "--title", "t"], self.root)
        self.assertEqual([i["id"] for i in _findings(self.root)], ["OLD", "S1"])

    def test_corrupt_ledger_does_not_abort_the_write(self):
        run = self.root / ".atlas" / ".run"
        run.mkdir(parents=True)
        (run / "findings.json").write_text("{not json")
        r = _run(["--id", "S1", "--status", "verified", "--title", "t"], self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(_findings(self.root)), 1)

    def test_no_project_root_fails_loudly(self):
        with tempfile.TemporaryDirectory() as bare:
            # A bare dir with no docs/ or .atlas/ anywhere it can detect. Use an
            # explicit nonexistent --root so ancestor detection cannot rescue it.
            r = _run(
                ["--id", "S1", "--status", "verified", "--title", "t", "--root", ""],
                bare,
            )
            self.assertNotEqual(r.returncode, 0)

    def test_entry_satisfies_completion_gate_condition_b(self):
        """The whole point: what this CLI writes is what the gate accepts."""
        sys.path.insert(0, str(GATE.parent))
        import completion_gate_core as completion_gate

        _run(["--id", "S1", "--status", "verified", "--title", "t"], self.root)
        self.assertTrue(completion_gate._check_findings(self.root))

    def test_non_verified_entry_does_not_satisfy_condition_b(self):
        sys.path.insert(0, str(GATE.parent))
        import completion_gate_core as completion_gate

        _run(["--id", "S1", "--status", "needs-evidence", "--title", "t"], self.root)
        self.assertFalse(completion_gate._check_findings(self.root))


class AtlasFindingLedgerSafety(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / "docs").mkdir()
        self.ledger = self.root / ".atlas" / ".run" / "findings.json"

    def test_corrupt_ledger_is_quarantined_not_overwritten(self):
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text("{not json", encoding="utf-8")
        r = _run(["--id", "S1", "--status", "open", "--title", "a"], self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("corrupt", r.stderr)
        kept = list(self.ledger.parent.glob("findings.json.corrupt-*"))
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].read_text(encoding="utf-8"), "{not json")
        self.assertEqual([i["id"] for i in _findings(self.root)], ["S1"])

    def test_missing_ledger_starts_fresh_silently(self):
        r = _run(["--id", "S1", "--status", "open", "--title", "a"], self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        self.assertEqual(list(self.ledger.parent.glob("*.corrupt-*")), [])

    def test_concurrent_appends_lose_nothing(self):
        n = 12
        procs = [
            subprocess.Popen(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--id",
                    "C%d" % i,
                    "--status",
                    "open",
                    "--title",
                    "t",
                ],
                cwd=str(self.root),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for i in range(n)
        ]
        for p in procs:
            p.wait()
        ids = sorted(i["id"] for i in _findings(self.root))
        self.assertEqual(ids, sorted("C%d" % i for i in range(n)))

    def test_find_root_matches_board_root_and_accepts_git(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import atlas_finding

        repo = self.root / "repo"
        (repo / ".git").mkdir(parents=True)
        sub = repo / "a" / "b"
        sub.mkdir(parents=True)
        self.assertEqual(atlas_finding.find_root(sub), repo)


if __name__ == "__main__":
    unittest.main()
