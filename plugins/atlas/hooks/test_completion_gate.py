import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import re
from datetime import datetime, timezone
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import atlas_db  # noqa: E402
import atlas_todo  # noqa: E402
import completion_gate as _hook_entry  # noqa: E402,F401  (loads the hook shim, registering the core as sys.modules["completion_gate"] for mock.patch strings)
import completion_gate_core as completion_gate  # noqa: E402
import completion_gate_core as cg  # noqa: E402

for _worker_var in ("ATLAS_WORKER_NAME", "ATLAS_CREW_WORKER"):
    os.environ.pop(_worker_var, None)  # the gate skips (p)/(s) in worker sessions
from completion_gate_core import (
    _check_findings,
    _docs_drift,
    _find_root,
    _git_changed_paths,
    _nondocs_changed,
    _reason,
    _unpaired_implementer_dispatches,
)

GATE = os.path.join(os.path.dirname(__file__), "completion_gate.py")


def _empty_docs(root):
    """CHANGELOG/ROADMAP/README present but empty: (c)/(d)/(e) block a repo that HAS the file."""
    for rel in ("docs/CHANGELOG.md", "docs/ROADMAP.md", "README.md"):
        p = Path(root, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("")


def _run_gate(payload, env):
    return subprocess.run(
        [sys.executable, GATE],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
    )


def _seed_plan(root, session_id="sess-orch"):
    """Satisfy condition (k): prove this run committed to a plan.

    (k) blocks a code-shipping run that never made a todo list at all. Every
    fixture that asserts "no block" while isolating some OTHER condition needs
    a plan on the board, or it is really asserting (k). One already-drained
    item is the smallest plan that leaves (i) at zero open items.
    """
    atlas_todo.mirror(
        root, [{"content": "fixture plan", "status": "completed"}], session_id
    )


def _seed_dispatch(db_path, session_id="sess-orch"):
    with atlas_db.connect(db_path) as conn:
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        conn.execute(
            "INSERT INTO dispatches(run_id,ts,agent_type) VALUES(?,?,?)",
            (rid, datetime.now(timezone.utc).timestamp(), "atlas:explorer"),
        )


def _seed_verifier_dispatch(db_path, session_id="sess-orch", ago=60):
    """A hook-recorded atlas:verifier dispatch that started `ago` seconds ago: the record that backs a
    findings row's `verified_by` for gate (b). Pairs one implementer for (g), like any verifier dispatch."""
    with atlas_db.connect(db_path) as conn:
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        conn.execute(
            "INSERT INTO dispatches(run_id,ts,agent_type) VALUES(?,?,?)",
            (rid, time.time() - ago, "atlas:verifier"),
        )


def _lead_channel(root, session_id="sess-orch", members=()):
    """The run's lead subchannel (`<main>/lead-<first 6 of the session id>`) with
    `members` registered lead-side, as a dispatch/launch does; returns its name."""
    lead = "lead-" + atlas_todo._sanitize_owner(session_id)[:6]
    return atlas_todo.open_lead_channel(root, lead, list(members))["name"]


def _team_record(root, session_id, channel, members, team_id="t-p", archive=False):
    """A tmux team record (atlas_mux shape) for `session_id`'s lead on `channel`."""
    teams = Path(root) / ".atlas" / ".run" / "teams"
    if archive:
        teams = teams / "archive"
    teams.mkdir(parents=True, exist_ok=True)
    rec = {
        "team_id": team_id,
        "lead": atlas_todo.lead_name(session_id),
        "channel": channel,
        "members": [{"name": n, "role": "explorer"} for n in members],
    }
    (teams / f"{team_id}.json").write_text(json.dumps(rec), encoding="utf-8")


def _seed_report_notes(root, owners=("worker-a", "worker-b"), session_id="sess-orch"):
    """Channel traffic for gate (p): one final-report note per registered worker of
    the run's lead channel, written through atlas_todo.note exactly as atlas_mux
    does (C2: kind='report')."""
    chan = _lead_channel(root, session_id, owners)
    for owner in owners:
        atlas_todo.note(
            root, owner, "STATUS: DONE\nexit 0", channel=chan, kind="report"
        )


class DecisionVerifyNegativeCacheTest(unittest.TestCase):
    """The verify check runs on every fresh Stop (the decision endpoint defaults to loopback), so a machine
    without Ollama must pay the refused connection at most once a minute."""

    def test_refused_endpoint_is_not_retried_within_a_minute(self):
        import socket

        import completion_gate_core as cgc
        import prompt_decision

        with socket.socket() as sk:
            sk.bind(("127.0.0.1", 0))
            dead = "http://127.0.0.1:%d" % sk.getsockname()[1]
        data = {
            "last_assistant_message": "All done, the fix is in and everything is working now. "
            * 4
        }
        calls = []
        real = prompt_decision._urlopen

        def counting(req, timeout):
            calls.append(1)
            return real(req, timeout)

        prompt_decision.reset_cache()
        env = {
            "ATLAS_DECISION": "on",
            "ATLAS_DECISION_URL": dead,
            "ATLAS_DONE_CLAIM": "block",
        }
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch.object(prompt_decision, "_urlopen", counting),
        ):
            for _ in range(
                3
            ):  # no second opinion available: the deterministic block stands
                self.assertIn("(v)", cgc._decision_verify_reason(data, False))
        prompt_decision.reset_cache()
        self.assertEqual(len(calls), 1, "one refused connection, then 60 s of skipping")


class DocsDriftTest(unittest.TestCase):
    def test_non_docs_only_returns_true(self):
        """Non-docs changes with no docs changes -> drift detected."""
        self.assertTrue(_docs_drift(["src/foo.py", "README.md"]))

    def test_docs_change_present_returns_false(self):
        """The CHANGELOG in the list -> no drift: the record was written."""
        self.assertFalse(_docs_drift(["src/foo.py", "docs/CHANGELOG.md"]))

    def test_only_docs_path_returns_false(self):
        """Only docs/ paths -> no drift."""
        self.assertFalse(_docs_drift(["docs/ROADMAP.md"]))

    def test_nested_docs_path_returns_false(self):
        """A path containing /docs/ is a docs path, so a docs-only run is not drift."""
        self.assertFalse(_docs_drift(["plugins/atlas/docs/features.md"]))

    def test_empty_list_returns_false(self):
        """Empty input -> no drift (nothing changed)."""
        self.assertFalse(_docs_drift([]))

    def test_unrelated_docs_edit_does_not_clear_drift(self):
        """The regression that let docs rot: any single docs/ path used to clear
        (f), so a scratch edit under docs/architecture/ kept the gate quiet while
        the CHANGELOG went unwritten."""
        self.assertTrue(_docs_drift(["src/foo.py", "docs/architecture/notes.md"]))

    def test_roadmap_alone_does_not_clear_drift(self):
        """ROADMAP holds what is NOT done yet, so it is not the record of a
        shipped change -- only the CHANGELOG is."""
        self.assertTrue(_docs_drift(["src/foo.py", "docs/ROADMAP.md"]))

    def test_nested_changelog_clears_drift(self):
        """A nested project (plugins/<x>/docs/CHANGELOG.md) clears it too."""
        self.assertFalse(_docs_drift(["src/foo.py", "plugins/atlas/docs/CHANGELOG.md"]))


class GateOrchestrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(
            os.path.join(self.tmp, "docs"), exist_ok=True
        )  # docs/ exists, no artifacts
        self.env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, "atlas.db"),
            # Isolate the guard's breaker/throttle state: several tests reuse
            # "sess-orch" across many _run_gate calls, and must never touch
            # real ~/.atlas or trip the breaker across unrelated tests.
            ATLAS_HOOKSTATE_DIR=os.path.join(self.tmp, "hookstate"),
            # (o) phased todo and (s) team gate are one-shot per session via
            # marker files; left on, whether they fire here depends on test
            # order, xdist and tmux on PATH. Tests of (o)/(s) live in
            # ContractVisibilityTest, which owns its marker dir.
            ATLAS_CONTRACT_GATE_DIR=os.path.join(self.tmp, "markers"),
            ATLAS_GATE_PHASES="off",
            ATLAS_TEAM_GATE="off",
        )
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(c)
        pid = atlas_db.register_project(c, self.tmp)
        atlas_db.start_run(c, pid, "sess-chat")  # non-orchestration
        atlas_db.start_run(c, pid, "sess-orch")
        atlas_db.mark_orchestrating(c, "sess-orch")  # orchestration
        c.close()

    def test_non_orchestration_session_is_not_blocked(self):
        r = _run_gate({"session_id": "sess-chat", "cwd": self.tmp}, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_orchestration_session_missing_artifacts_is_blocked(self):
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)

    def _log_run_write(self, path):
        """Simulate this run's own activity writing `path` -- what
        dispatch_tripwire (main-thread) or session_ingest (dispatched
        subagents) would have recorded in atlas_db for a real run. (f)/(g)
        are now scoped to this signal instead of the whole working tree."""
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        atlas_db.log_event(c, rid, "Write", "main", 1, path)
        c.commit()
        c.close()

    def test_legacy_atlas_docs_only_does_not_engage_gate(self):
        """A repo with only a legacy .atlas/docs/ but no root docs/ -> gate is
        a no-op, even for an orchestrating session. The SSOT is docs/ only;
        a bare legacy .atlas/docs/ must NOT trigger the gate."""
        shutil.rmtree(os.path.join(self.tmp, "docs"))
        os.makedirs(os.path.join(self.tmp, ".atlas", "docs"), exist_ok=True)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('"decision": "block"', r.stdout)

    def _log_run_read(self, path):
        """Telemetry that is NOT a write: proves the recorder was working this
        run, so 'this run wrote no files' is a measurement and not a silence."""
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        atlas_db.log_event(c, rid, "Read", "main", 1, path)
        c.commit()
        c.close()

    def _satisfy_all_conditions(self):
        docs = os.path.join(self.tmp, "docs")
        atlas_dir = os.path.join(self.tmp, ".atlas")
        os.makedirs(os.path.join(atlas_dir, "evidence"), exist_ok=True)
        os.makedirs(os.path.join(atlas_dir, ".run"), exist_ok=True)
        with open(os.path.join(atlas_dir, "evidence", "run.txt"), "w") as f:
            f.write("observed output")
        with open(os.path.join(atlas_dir, ".run", "findings.json"), "w") as f:
            json.dump(
                [
                    {
                        "claim": "x works",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                        "verified_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                f,
            )
        for name in ("CHANGELOG.md", "ROADMAP.md"):
            with open(os.path.join(docs, name), "w") as f:
                f.write(f"# {name}\ncontent\n")
        with open(os.path.join(self.tmp, "README.md"), "w") as f:
            f.write("# project\n")
        _seed_plan(self.tmp)
        _seed_dispatch(self.env["ATLAS_DB"])

    def test_all_conditions_met_passes(self):
        self._satisfy_all_conditions()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_missing_roadmap_blocks_with_condition_d(self):
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        self._satisfy_all_conditions()
        open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w").close()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("ROADMAP.md is empty", r.stdout)

    def test_missing_readme_blocks_with_condition_e(self):
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        self._satisfy_all_conditions()
        open(os.path.join(self.tmp, "README.md"), "w").close()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("README.md at the project root is empty", r.stdout)

    def test_docs_drift_blocks_with_condition_f(self):
        """(b) (f) DOES fire when the run itself wrote non-docs files (via the
        atlas_db run-write signal, not a git diff) and no docs/ file changed."""
        self._satisfy_all_conditions()
        app_py = os.path.join(self.tmp, "app.py")
        with open(app_py, "w") as f:
            f.write("print('x')\n")
        self._log_run_write(app_py)  # this run wrote non-docs code, no docs touched
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("Docs drift", r.stdout)
        # this run ALSO touching a docs file clears the drift block
        docs_md = os.path.join(self.tmp, "docs", "CHANGELOG.md")
        with open(docs_md, "a") as f:
            f.write("- change\n")
        self._log_run_write(docs_md)
        r2 = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r2.stdout)

    def test_dirty_tree_from_other_run_does_not_block_condition_f(self):
        """(a) (f) does NOT fire when the tree is dirty from files THIS run did
        not write -- the exact false-positive this fix targets: a prior
        session's leftover uncommitted files must never block a run that
        touched nothing itself.

        The run must have logged SOMETHING for its "wrote no files" to be data
        rather than an absence of data: a run with no telemetry at all falls
        back to the git tree (see test_no_telemetry_falls_back_to_git below).
        One read event is enough to say the recorder was working.
        """
        self._satisfy_all_conditions()
        self._log_run_read(os.path.join(self.tmp, "README.md"))
        subprocess.run(["git", "init", "-q", self.tmp], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", self.tmp, "add", "-A"], check=True, capture_output=True
        )
        subprocess.run(
            ["git", "-C", self.tmp, "commit", "-qm", "base"],
            check=True,
            capture_output=True,
            env=_git_env(),
        )
        # A stale, non-docs, uncommitted change left dirty by some other run --
        # NOT logged via _log_run_write, so atlas_db has no record that THIS
        # run touched it.
        with open(os.path.join(self.tmp, "stale_from_prior_session.py"), "w") as f:
            f.write("print('leftover')\n")
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_no_telemetry_falls_back_to_git_condition_f(self):
        """(a2) A run that logged NOTHING is not evidence that nothing shipped.

        Before this fallback, a session whose telemetry never landed got a gate
        that checked only "the docs files exist", and unverified code shipped
        straight through. With no events and no tool_calls the gate reads the
        git working tree instead.
        """
        self._satisfy_all_conditions()
        subprocess.run(["git", "init", "-q", self.tmp], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", self.tmp, "add", "-A"], check=True, capture_output=True
        )
        subprocess.run(
            ["git", "-C", self.tmp, "commit", "-qm", "base"],
            check=True,
            capture_output=True,
            env=_git_env(),
        )
        # Tracked file modified, nothing logged in atlas_db for this run.
        with open(os.path.join(self.tmp, "app.py"), "w") as f:
            f.write("print('shipped with no telemetry')\n")
        subprocess.run(
            ["git", "-C", self.tmp, "add", "app.py"], check=True, capture_output=True
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("Docs drift", r.stdout)

    def test_zero_writes_passes_silently_condition_f(self):
        """(c) The gate passes silently -- EMPTY stdout -- when the run wrote
        zero non-docs files: there is nothing for (a)/(b)/(f)/(g) to check,
        and a pass never narrates. Silence on pass is the contract; only a
        block speaks."""
        self._satisfy_all_conditions()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r.stdout)
        self.assertEqual(r.stdout.strip(), "")

    def test_zero_writes_skips_a_and_b_even_when_unsatisfied(self):
        """DEFECT 1: a research-only run (zero non-docs writes) must pass even
        with no .atlas/evidence/ and no verified findings.json entry -- (a)
        and (b) only apply once this run has shipped non-docs code. Docs
        (c)/(d)/(e)/(h) are still required and satisfied here."""
        docs = os.path.join(self.tmp, "docs")
        for name in ("CHANGELOG.md", "ROADMAP.md"):
            with open(os.path.join(docs, name), "w") as f:
                f.write(f"# {name}\ncontent\n")
        with open(os.path.join(self.tmp, "README.md"), "w") as f:
            f.write("# project\n")
        # Deliberately no .atlas/evidence/ and no findings.json.
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r.stdout)
        self.assertEqual(r.stdout.strip(), "")

    def test_code_shipped_still_blocks_on_missing_evidence_condition_a(self):
        """A run that DID ship non-docs code still blocks on missing (a)
        evidence, exactly as before the defect-1 scoping fix."""
        self._satisfy_all_conditions()
        shutil.rmtree(os.path.join(self.tmp, ".atlas", "evidence"))
        app_py = os.path.join(self.tmp, "app.py")
        with open(app_py, "w") as f:
            f.write("print('x')\n")
        self._log_run_write(app_py)
        docs_md = os.path.join(self.tmp, "docs", "CHANGELOG.md")
        with open(docs_md, "a") as f:
            f.write("- change\n")
        self._log_run_write(docs_md)  # clear (f) drift so only (a) blocks
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("evidence/", r.stdout)

    def test_code_shipped_still_blocks_on_missing_findings_condition_b(self):
        """A run that DID ship non-docs code still blocks on missing (b)
        verified findings, exactly as before the defect-1 scoping fix."""
        self._satisfy_all_conditions()
        os.remove(os.path.join(self.tmp, ".atlas", ".run", "findings.json"))
        app_py = os.path.join(self.tmp, "app.py")
        with open(app_py, "w") as f:
            f.write("print('x')\n")
        self._log_run_write(app_py)
        docs_md = os.path.join(self.tmp, "docs", "CHANGELOG.md")
        with open(docs_md, "a") as f:
            f.write("- change\n")
        self._log_run_write(docs_md)  # clear (f) drift so only (b) blocks
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("findings.json", r.stdout)

    def _commit_and_make_mixed_diff(self):
        """Satisfy (a)-(f): a non-docs code change AND a docs touch, both
        recorded as THIS run's own writes via the atlas_db signal, so drift
        is cleared (f passes) but code did change this run (g is live)."""
        self._satisfy_all_conditions()
        # non-docs code change -> code_changed True
        app_py = os.path.join(self.tmp, "app.py")
        with open(app_py, "w") as f:
            f.write("print('x')\n")
        self._log_run_write(app_py)
        # docs change -> drift cleared, so (f) passes and only (g) can block
        docs_md = os.path.join(self.tmp, "docs", "CHANGELOG.md")
        with open(docs_md, "a") as f:
            f.write("- change\n")
        self._log_run_write(docs_md)

    def _log_dispatches(self, implementers, verifiers):
        """Record implementer/verifier dispatches on the orch session's run."""
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        for _ in range(implementers):
            atlas_db.log_dispatch(c, rid, "atlas:implementer")
        for _ in range(verifiers):
            atlas_db.log_dispatch(c, rid, "atlas:verifier")
        c.commit()
        c.close()

    def _log_general_purpose_dispatches(self, count):
        """Record general-purpose (code-shipping) dispatches on the orch run."""
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        for _ in range(count):
            atlas_db.log_dispatch(c, rid, "general-purpose")
        c.commit()
        c.close()

    def test_unpaired_implementer_dispatches_blocks_with_condition_g(self):
        """2 implementers + 0 verifiers, code changed, (a)-(f) met -> (g) blocks."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=2, verifiers=0)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)
        self.assertIn("atlas_finding.py", r.stdout)
        self.assertIn("2 implementer", r.stdout)

    def test_general_purpose_shipping_without_verifier_blocks_condition_g(self):
        """2 general-purpose (code-shipping) + 0 verifiers, code changed, (a)-(f)
        met -> (g) blocks. general-purpose ships code; an orchestrator must not
        escape the Law 5 gate by dispatching general-purpose instead of
        atlas:implementer."""
        self._commit_and_make_mixed_diff()
        self._log_general_purpose_dispatches(2)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)
        self.assertIn("atlas_finding.py", r.stdout)
        self.assertIn("2 implementer", r.stdout)

    def test_paired_verifier_dispatches_do_not_block(self):
        """2 implementers + 2 verifiers -> unpaired count 0 -> no (g) block."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=2, verifiers=2)
        _seed_report_notes(self.tmp)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_no_implementer_dispatches_do_not_block(self):
        """0 implementers -> unpaired count 0 -> no (g) block."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=0, verifiers=0)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_implementer_dispatch_with_no_diff_does_not_block_condition_g(self):
        """(d) (g) does NOT fire for an implementer dispatch that produced no
        diff: dispatched but still running (or shipped nothing) means
        run_written_paths is empty, so code_changed is False and (g) is
        never evaluated -- it must not be conflated with 'unverified'."""
        self._satisfy_all_conditions()  # (a)-(e)/(h) satisfied, no writes logged
        self._log_dispatches(implementers=1, verifiers=0)
        # Two atlas workers (the fixture's explorer + this implementer): the (p)
        # colony channel needs one worker handoff note to count as used.
        _seed_report_notes(self.tmp, ("worker-a",))
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn('"decision": "block"', r.stdout)


class GateBlockSnippetTest(unittest.TestCase):
    """friction_events.snippet for a gate block used to be the bare letters
    ("conditions: m", "conditions: c,d,e"), which names no rule. It must keep the
    stable `conditions: <letters>` lead and add the human-readable reasons."""

    def test_single_condition_is_named(self):
        self.assertEqual(
            completion_gate._gate_block_snippet(["m"]),
            "conditions: m (unchecked change)",
        )

    def test_multiple_conditions_keep_the_letters_and_all_names(self):
        snip = completion_gate._gate_block_snippet(["c", "d", "e"])
        self.assertTrue(snip.startswith("conditions: c,d,e "))
        self.assertIn("CHANGELOG empty", snip)
        self.assertIn("ROADMAP empty", snip)
        self.assertIn("README empty", snip)
        self.assertFalse(snip.endswith(" "))

    def test_unknown_letter_is_kept_not_dropped(self):
        self.assertEqual(
            completion_gate._gate_block_snippet(["z"]), "conditions: z (z)"
        )

    def test_every_letter_the_gate_can_emit_has_a_name(self):
        """main() builds `failed` from letters a..p; each must be named or a new
        condition silently regresses to an unreadable bare letter."""
        for letter in "abcdefghijklmnop":
            self.assertIn(letter, completion_gate._CONDITION_NAMES, letter)

    def test_record_gate_block_stores_the_named_snippet(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        db = os.path.join(tmp, "atlas.db")
        # The hook writes into an existing DB (the session's own init created it),
        # so seed the schema the way a real session would have.
        conn = atlas_db.connect(db)
        self.addCleanup(conn.close)
        atlas_db.init(conn)
        with mock.patch.dict(os.environ, {"ATLAS_DB": db}):
            completion_gate._record_gate_block("sess-snip", ["c", "d", "e"])
        row = conn.execute(
            "SELECT category, snippet FROM friction_events WHERE session_id=?",
            ("sess-snip",),
        ).fetchone()
        self.assertEqual(row[0], "gate_block")
        self.assertEqual(
            row[1],
            "conditions: c,d,e (CHANGELOG empty, ROADMAP empty, README empty)",
        )


class ConditionGHelperTest(unittest.TestCase):
    def test_nondocs_changed_true_for_code_path(self):
        self.assertTrue(_nondocs_changed(["src/foo.py", "docs/CHANGELOG.md"]))

    def test_nondocs_changed_false_for_docs_only(self):
        self.assertFalse(_nondocs_changed(["docs/CHANGELOG.md", "a/docs/b.md"]))

    def test_nondocs_changed_false_for_empty(self):
        self.assertFalse(_nondocs_changed([]))

    def test_nondocs_changed_ignores_uri_paths(self):
        """agent:// / xd:// are not files: they are never shipped code."""
        self.assertFalse(_nondocs_changed(["agent://Foo", "xd://x", "proc://j/kill"]))
        self.assertFalse(_nondocs_changed(["docs/CHANGELOG.md", "agent://Foo"]))
        self.assertTrue(_nondocs_changed(["agent://Foo", "src/foo.py"]))
        # A Windows drive path is a file, not a URI.
        self.assertTrue(_nondocs_changed(["C:\\repo\\src\\app.py"]))

    def test_unpaired_fails_open_to_zero_on_db_error(self):
        """atlas_db unavailable (DB path unopenable) -> helper returns 0, no crash."""
        blocker = tempfile.NamedTemporaryFile(delete=False)
        blocker.write(b"x")
        blocker.close()
        old = os.environ.get("ATLAS_DB")
        # A path *under* a regular file: connect()'s makedirs raises -> fail-open.
        os.environ["ATLAS_DB"] = os.path.join(blocker.name, "atlas.db")
        try:
            self.assertEqual(_unpaired_implementer_dispatches("sess-orch"), 0)
        finally:
            if old is None:
                os.environ.pop("ATLAS_DB", None)
            else:
                os.environ["ATLAS_DB"] = old
            os.unlink(blocker.name)

    def test_unpaired_returns_zero_when_no_run_exists(self):
        """A session with no observability run in the DB -> helper returns 0
        at the `if rid is None` guard, NOT the DB-error except branch. This
        documents that condition (g) (Law 5 verifier coverage) is NOT enforced
        when a session never started a run: the gate cannot detect unpaired
        dispatches for a run that does not exist, so it silently passes and a
        session that never opened an observability run ships code with zero
        verifier coverage undetected."""
        tmp = tempfile.mkdtemp()
        db_path = os.path.join(tmp, "atlas.db")
        old = os.environ.get("ATLAS_DB")
        os.environ["ATLAS_DB"] = db_path
        try:
            # Initialize schema so `runs` exists and the run-id queries reach the
            # `rid is None` guard rather than raising on a missing table.
            conn = atlas_db.connect()
            try:
                atlas_db.init(conn)
            finally:
                conn.close()
            # No run row was inserted for "sess-no-run", so both
            # current_run_id and latest_run_id return None.
            self.assertEqual(_unpaired_implementer_dispatches("sess-no-run"), 0)
        finally:
            if old is None:
                os.environ.pop("ATLAS_DB", None)
            else:
                os.environ["ATLAS_DB"] = old
            shutil.rmtree(tmp, ignore_errors=True)


class CheckFindingsMalformedTest(unittest.TestCase):
    def test_malformed_findings_does_not_pass_condition_b(self):
        """A structurally malformed findings.json (non-list, non-dict top-level
        value with no "findings" key) must NOT count as a verified entry.
        _check_findings must return False so condition (b) fails rather than
        silently passing as if a verified entry existed."""
        tmp = tempfile.mkdtemp()
        root = Path(tmp)
        run_dir = root / ".atlas" / ".run"
        run_dir.mkdir(parents=True, exist_ok=True)
        # Top-level JSON string: not a list, and has no "findings" key. Calling
        # .get() on a str raises AttributeError, which the buggy code swallowed
        # to return True (silently passing condition b). It must return False.
        (run_dir / "findings.json").write_text('"not-a-findings-file"')
        self.assertFalse(_check_findings(root))


class FindingsSelfStampTest(unittest.TestCase):
    """(b): a verified row satisfies the gate only when someone other than the claimant stamped it, or a
    test-runner command it names really ran, and passed, in this session's transcript."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        self.started = time.time() - 600
        db = os.path.join(
            self.tmp, "atlas.db"
        )  # an initialised, empty db: no dispatch backs any row
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        conn.close()
        patcher = mock.patch.dict(os.environ, {"ATLAS_DB": db})
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _row(self, **kw):
        row = {
            "id": "S1",
            "status": "verified",
            "title": "t",
            "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "verified_by": "lead",
            "stamped_by": "lead",
        }
        row.update(kw)
        (self.root / ".atlas" / ".run" / "findings.json").write_text(json.dumps([row]))

    def _transcript(self, cmd=None, out="36 passed in 2.1s", is_error=False):
        path = self.root / "t.jsonl"
        ts = datetime.now(timezone.utc).isoformat()
        rows = [
            {
                "type": "user",
                "timestamp": ts,
                "message": {"role": "user", "content": "go"},
            }
        ]
        if cmd:
            rows.append(
                {
                    "type": "assistant",
                    "timestamp": ts,
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "id": "t1",
                                "name": "Bash",
                                "input": {"command": cmd},
                            }
                        ]
                    },
                }
            )
            rows.append(
                {
                    "type": "user",
                    "timestamp": ts,
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": "t1",
                                "content": out,
                                "is_error": is_error,
                            }
                        ]
                    },
                }
            )
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return str(path)

    def check(self, transcript):
        return _check_findings(self.root, self.started, transcript, "sess-x")

    def test_self_stamp_without_a_test_command_does_not_count(self):
        self._row()
        self.assertFalse(self.check(self._transcript()))
        self.assertIn("self-stamp", completion_gate._FINDINGS_WHY["text"])

    def _stamp_row(self, **kw):
        row = {
            "id": "S1",
            "status": "verified",
            "title": "t",
            "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "verified_by": "",
            "verifier": "",
            "stamped_by": "",
        }
        row.update(kw)
        return row

    def _write_rows(self, rows):
        (self.root / ".atlas" / ".run" / "findings.json").write_text(json.dumps(rows))

    def test_legacy_row_with_empty_verifier_neither_satisfies_nor_blocks(self):
        old = datetime.fromtimestamp(self.started - 3600, timezone.utc).isoformat(timespec="seconds")
        self._write_rows([self._stamp_row(verified_at=old)])
        self.assertFalse(self.check(self._transcript()))
        self.assertEqual(completion_gate._FINDINGS_WHY["text"], "")  # not counted as a self-stamp either

    def test_legacy_row_does_not_hide_a_fresh_row_that_has_a_passing_test(self):
        old = datetime.fromtimestamp(self.started - 3600, timezone.utc).isoformat(timespec="seconds")
        self._write_rows(
            [
                self._stamp_row(id="S0", verified_at=old),
                self._stamp_row(id="S1", reproduction="pytest hooks -q"),
            ]
        )
        self.assertTrue(self.check(self._transcript(cmd="pytest hooks -q")))

    def test_fresh_row_with_empty_verifier_and_no_test_is_a_self_stamp(self):
        self._write_rows([self._stamp_row()])
        self.assertFalse(self.check(self._transcript()))
        self.assertIn("self-stamp", completion_gate._FINDINGS_WHY["text"])

    def test_fresh_row_with_empty_verifier_counts_with_a_passing_test(self):
        self._write_rows([self._stamp_row(reproduction="pytest hooks -q")])
        self.assertTrue(self.check(self._transcript(cmd="pytest hooks -q")))

    def test_bare_stamp_by_another_agent_does_not_count(self):
        # a --by value is free text: only a hook-written record backs it (FindingsIdentityBackingTest)
        self._row(verified_by="atlas:verifier")
        self.assertFalse(self.check(self._transcript()))

    def test_self_stamp_with_a_passing_test_run_counts(self):
        self._row(reproduction="pytest hooks -q -p no:cacheprovider")
        tp = self._transcript(cmd="cd /x && pytest hooks -q -p no:cacheprovider")
        self.assertTrue(self.check(tp))

    _COMPOUND_REPRO = (
        "fallow audit --base origin/main --format json; "
        "cd plugins/atlas && env -u NO_COLOR bun test omp mod"
    )

    def test_compound_reproduction_counts_when_its_test_segment_passed(self):
        self._row(reproduction=self._COMPOUND_REPRO)
        tp = self._transcript(cmd="cd plugins/atlas && env -u NO_COLOR bun test omp mod")
        self.assertTrue(self.check(tp))

    def test_compound_reproduction_without_a_passing_test_run_stays_rejected(self):
        self._row(reproduction=self._COMPOUND_REPRO)
        self.assertFalse(self.check(self._transcript()))
        tp = self._transcript(
            cmd="bun test omp mod", out="Exit code 1\n1 fail", is_error=True
        )
        self.assertFalse(self.check(tp))

    def test_longer_test_segment_is_not_credited_by_a_prefix_run(self):
        self._row(reproduction=self._COMPOUND_REPRO)
        self.assertFalse(self.check(self._transcript(cmd="bun test omp")))

    # 2026-11-25: real passing runs never matched: newlines, output shaping and subshell parens stayed attached
    _SHAPED_RUNS = (
        "set -e\n(cd plugins/atlas && bun test mod omp 2>&1 | tail -5)\nfor t in a b; do echo $t; done",
        "bun test mod omp 2>&1 | tail -5",
        "# don't stop\nbun test \\\n  mod omp > /tmp/bt.txt 2>&1",
        "(cd plugins/atlas && bun test mod omp) | grep -E 'pass|fail' | head -3",
    )

    def test_shaped_and_multiline_passing_runs_are_credited(self):
        self._row(reproduction="bun test mod omp")
        for cmd in self._SHAPED_RUNS:
            with self.subTest(cmd=cmd):
                self.assertTrue(self.check(self._transcript(cmd=cmd, out="4656 pass\n 0 fail")))

    def test_shaped_and_multiline_failing_runs_earn_nothing(self):
        self._row(reproduction="bun test mod omp")
        for cmd in self._SHAPED_RUNS:
            for out, is_error in (("Exit code 1\n 3 fail", True), ("1 passed, 3 failed", False)):
                with self.subTest(cmd=cmd, out=out):
                    self.assertFalse(self.check(self._transcript(cmd=cmd, out=out, is_error=is_error)))

    def test_piped_bun_failure_summary_earns_nothing(self):
        # `| tail` exits 0, so bun's own `N fail` summary line is the only failure signal
        self._row(reproduction="bun test mod omp")
        out = " 4650 pass\n 31 skip\n 3 fail\nRan 4684 tests across 300 files."
        self.assertFalse(self.check(self._transcript(cmd="bun test mod omp 2>&1 | tail -5", out=out)))

    def test_each_batch_command_is_its_own_segment(self):
        self._row(reproduction="bun test mod omp")
        tp = self._transcript(cmd="x", out="4656 pass\n 0 fail")
        rows = [json.loads(line) for line in Path(tp).read_text().splitlines()]
        rows[1]["message"]["content"][0].update(
            name="mcp__plugin_context-mode_context-mode__ctx_batch_execute",
            input={"commands": [{"command": "git status"}, {"command": "bun test mod omp"}]},
        )
        Path(tp).write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        self.assertTrue(self.check(tp))

    def test_heredoc_body_and_comment_lines_are_not_runs(self):
        self._row(reproduction="bun test mod omp")
        for cmd in ("cat > run.sh <<'EOF'\nbun test mod omp\nEOF", "git status # then:\n# bun test mod omp"):
            with self.subTest(cmd=cmd):
                self.assertFalse(self.check(self._transcript(cmd=cmd, out="")))

    def test_direct_unittest_file_run_is_a_test_command(self):
        for cmd in (
            "python3 plugins/atlas/hooks/test_completion_gate.py",
            ".venv/bin/python plugins/atlas/scripts/test_atlas_mux.py",
        ):
            with self.subTest(cmd=cmd):
                self._row(reproduction=cmd)
                self.assertTrue(self.check(self._transcript(cmd=cmd + " 2>&1 | tail -3", out="OK")))
                self.assertFalse(
                    self.check(self._transcript(cmd=cmd, out="Exit code 1\nFAILED (failures=1)", is_error=True))
                )
                self.assertFalse(self.check(self._transcript(cmd=cmd + " | tail -3", out="FAILED (failures=1)")))

    def test_non_test_python_script_is_not_a_test_command(self):
        self._row(reproduction="python3 plugins/atlas/scripts/atlas_todo.py")
        self.assertFalse(self.check(self._transcript(cmd="python3 plugins/atlas/scripts/atlas_todo.py", out="ok")))

    def test_semicolon_inside_quotes_does_not_split(self):
        self._row(reproduction="pytest -k 'a; b' -q")
        self.assertTrue(self.check(self._transcript(cmd="pytest -k 'a; b' -q")))

    def test_evidence_entry_with_arrow_suffix_counts(self):
        self._row(evidence=["pytest hooks -q -> 36 passed"])
        self.assertTrue(self.check(self._transcript(cmd="pytest hooks -q")))

    def test_failing_test_run_does_not_count(self):
        self._row(reproduction="pytest hooks -q")
        tp = self._transcript(
            cmd="pytest hooks -q", out="Exit code 1\n1 failed, 4 passed", is_error=True
        )
        self.assertFalse(self.check(tp))

    def test_named_command_that_never_ran_does_not_count(self):
        self._row(reproduction="pytest hooks -q")
        self.assertFalse(self.check(self._transcript(cmd="git status", out="clean")))

    def test_non_test_command_in_evidence_does_not_count(self):
        self._row(reproduction="ls -la")
        self.assertFalse(self.check(self._transcript(cmd="ls -la", out="total 0")))

    def test_legacy_row_without_stamped_by(self):
        self._row(verified_by="lead", stamped_by=None)
        self.assertFalse(self.check(self._transcript()))
        self._row(verified_by="atlas:verifier", stamped_by=None)
        self.assertFalse(self.check(self._transcript()))

    def test_default_stamper_equal_to_verified_by_is_a_self_stamp(self):
        self._row(verified_by="impl-auth", stamped_by="impl-auth")
        self.assertFalse(self.check(self._transcript()))

    def test_unreadable_transcript_fails_open(self):
        self._row()
        self.assertTrue(self.check(""))
        self.assertTrue(self.check(str(self.root / "missing.jsonl")))


class FindingsIdentityBackingTest(unittest.TestCase):
    """(b): an independent `verified_by` is a CLI string anyone can type, so it only counts when a
    hook-written record backs it: an atlas:verifier / completeness-critic dispatch row of this session's run
    that started before the stamp, or a team/crew member record of this session whose stamper has a verifier
    role. The test-command credit needs the exact normalized command, not a substring."""

    SESSION = "sess-x"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        self.started = time.time() - 600
        self.db = os.path.join(self.tmp, "atlas.db")
        patcher = mock.patch.dict(os.environ, {"ATLAS_DB": self.db})
        patcher.start()
        self.addCleanup(patcher.stop)
        conn = atlas_db.connect(self.db)
        atlas_db.init(conn)
        self.pid = atlas_db.register_project(conn, self.tmp)
        self.rid = atlas_db.start_run(conn, self.pid, self.SESSION)
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _dispatch(self, agent_type, ts):
        conn = atlas_db.connect(self.db)
        conn.execute(
            "INSERT INTO dispatches(run_id,ts,agent_type) VALUES(?,?,?)",
            (self.rid, ts, agent_type),
        )
        conn.commit()
        conn.close()

    def _row(self, **kw):
        row = {
            "id": "S1",
            "status": "verified",
            "title": "t",
            "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "verified_by": "atlas:verifier",
            "stamped_by": "lead",
        }
        row.update(kw)
        (self.root / ".atlas" / ".run" / "findings.json").write_text(json.dumps([row]))

    def _transcript(self, *cmds):
        path = self.root / "t.jsonl"
        ts = datetime.now(timezone.utc).isoformat()
        rows = [
            {
                "type": "user",
                "timestamp": ts,
                "message": {"role": "user", "content": "go"},
            }
        ]
        for i, cmd in enumerate(cmds):
            rows.append(
                {
                    "type": "assistant",
                    "timestamp": ts,
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "id": f"t{i}",
                                "name": "Bash",
                                "input": {"command": cmd},
                            }
                        ]
                    },
                }
            )
            rows.append(
                {
                    "type": "user",
                    "timestamp": ts,
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": f"t{i}",
                                "content": "36 passed in 2.1s",
                                "is_error": False,
                            }
                        ]
                    },
                }
            )
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return str(path)

    def check(self, transcript=""):
        return _check_findings(
            self.root, self.started, transcript or self._transcript(), self.SESSION
        )

    def _team(self, members, team_id="t-v"):
        teams = self.root / ".atlas" / ".run" / "teams"
        teams.mkdir(parents=True, exist_ok=True)
        rec = {
            "team_id": team_id,
            "lead": atlas_todo.lead_name(self.SESSION),
            "members": members,
        }
        (teams / f"{team_id}.json").write_text(json.dumps(rec))

    def test_verified_by_flag_without_a_verifier_dispatch_is_not_credited(self):
        self._row()
        self.assertFalse(self.check())
        self.assertNotIn("--by", completion_gate._FINDINGS_WHY["text"])

    def test_verified_by_flag_with_earlier_verifier_dispatch_is_credited(self):
        self._dispatch("atlas:verifier", time.time() - 120)
        self._row()
        self.assertTrue(self.check())

    def test_verifier_dispatch_after_the_stamp_is_not_credited(self):
        self._dispatch("atlas:verifier", time.time() + 120)
        self._row()
        self.assertFalse(self.check())

    def test_other_session_verifier_dispatch_is_not_credited(self):
        conn = atlas_db.connect(self.db)
        other = atlas_db.start_run(conn, self.pid, "sess-other")
        conn.execute(
            "INSERT INTO dispatches(run_id,ts,agent_type) VALUES(?,?,?)",
            (other, time.time() - 120, "atlas:verifier"),
        )
        conn.commit()
        conn.close()
        self._row()
        self.assertFalse(self.check())

    def test_non_verifier_dispatch_does_not_back_a_verifier_claim(self):
        self._dispatch("atlas:implementer", time.time() - 120)
        self._row()
        self.assertFalse(self.check())

    def test_strict_stamp_identity_needs_the_recorded_subagent(self):
        self._dispatch("atlas:verifier", time.time() - 120)
        self._row()
        with mock.patch.dict(os.environ, {"ATLAS_STAMP_IDENTITY": "strict"}):
            self.assertFalse(self.check())  # a dispatch row alone no longer pairs with a lead stamp
            payload = {
                "tool_name": "Bash",
                "agent_type": "atlas:verifier",
                "session_id": self.SESSION,
                "tool_input": {"command": "python3 scripts/atlas_finding.py add --id X"},
            }
            import gate_evidence

            gate_evidence.record_stamp_identity(payload, self.root)
            self.assertTrue(self.check())

    def test_identity_recording_session_enforces_stamp_identity_without_env(self):
        # R029: once the host recorded any stamper identity this session, a lead stamp paired with a
        # verifier dispatch row (no recorded verifier) stops counting, with no env switch.
        import gate_evidence

        self._dispatch("atlas:verifier", time.time() - 120)
        self._row()
        self.assertTrue(self.check())  # nothing recorded yet: dispatch row alone still credits
        payload = {
            "tool_name": "Bash",
            "agent_type": "atlas:implementer",
            "session_id": self.SESSION,
            "tool_input": {"command": "python3 scripts/atlas_finding.py add --id X"},
        }
        gate_evidence.record_stamp_identity(payload, self.root)
        self.assertFalse(self.check())

    def test_team_worker_with_verifier_role_is_credited(self):
        self._team([{"name": "verifier-1a2b", "role": "verifier"}])
        self._row(verified_by="verifier-1a2b", stamped_by="verifier-1a2b")
        self.assertTrue(self.check())

    def test_team_worker_with_other_role_is_not_credited(self):
        self._team([{"name": "implementer-1a2b", "role": "implementer"}])
        self._row(verified_by="atlas:verifier", stamped_by="implementer-1a2b")
        self.assertFalse(self.check())

    def test_crew_worker_with_verifier_role_is_credited(self):
        rundir = self.root / ".atlas" / ".run" / "crew" / "r1"
        rundir.mkdir(parents=True)
        (rundir / "run.json").write_text(
            json.dumps(
                {
                    "run_id": "r1",
                    "lead_session": self.SESSION,
                    "plan": {
                        "workers": [{"name": "chk", "owns": [], "role": "verifier"}]
                    },
                }
            )
        )
        self._row(verified_by="chk", stamped_by="chk")
        self.assertTrue(self.check())

    def test_reproduction_must_match_the_ran_command_exactly(self):
        self._row(verified_by="lead", stamped_by="lead", reproduction="pytest -q")
        self.assertFalse(self.check(self._transcript("pytest -q --collect-only")))

    def test_reproduction_matches_after_whitespace_and_cd_prefix_normalization(self):
        self._row(
            verified_by="lead", stamped_by="lead", reproduction="pytest  hooks -q"
        )
        self.assertTrue(self.check(self._transcript("cd /x && pytest hooks   -q")))
        self.assertTrue(
            self.check(
                self._transcript("env -u CLAUDE_PLUGIN_ROOT FOO=1 pytest hooks -q")
            )
        )

    def test_block_text_no_longer_suggests_the_by_flag(self):
        self._row(verified_by="lead", stamped_by="lead")
        self.assertFalse(self.check())
        why = completion_gate._FINDINGS_WHY["text"]
        self.assertNotIn("--by", why)
        self.assertIn("atlas:verifier", why)


# ---------------------------------------------------------------------------
# In-process main() tests -- these import completion_gate and invoke main()
# directly with mocked sys.stdin / os.environ so the real code paths are
# traced for coverage (subprocess tests run in a separate process and
# contribute nothing to the coverage of completion_gate.py).
# ---------------------------------------------------------------------------


def _git_env():
    return dict(
        os.environ,
        GIT_AUTHOR_NAME="t",
        GIT_AUTHOR_EMAIL="t@t",
        GIT_COMMITTER_NAME="t",
        GIT_COMMITTER_EMAIL="t@t",
        # Baseline commits predate any run, so the gate's "committed since the
        # run start" cross-check does not mistake the fixture for run work.
        GIT_COMMITTER_DATE="1000000000 +0000",
    )


class InProcessMainTest(unittest.TestCase):
    """Drive completion_gate.main() in-process across each of the 7 conditions,
    the git-error fail-closed path, malformed findings, the non-orchestrating
    no-op, ATLAS_GATE=off, and the stop_hook_active loop guard."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "docs"), exist_ok=True)
        self.db_path = os.path.join(self.tmp, "atlas.db")
        self.env = dict(
            os.environ,
            ATLAS_DB=self.db_path,
            ATLAS_HOOKSTATE_DIR=os.path.join(self.tmp, "hookstate"),
            # (o) phased todo and (s) team gate are one-shot per session via
            # marker files; left on, whether they fire here depends on test
            # order, xdist and tmux on PATH. Tests of (o)/(s) live in
            # ContractVisibilityTest, which owns its marker dir.
            ATLAS_CONTRACT_GATE_DIR=os.path.join(self.tmp, "markers"),
            ATLAS_GATE_PHASES="off",
            ATLAS_TEAM_GATE="off",
        )
        c = atlas_db.connect(self.db_path)
        atlas_db.init(c)
        pid = atlas_db.register_project(c, self.tmp)
        atlas_db.start_run(c, pid, "sess-chat")  # non-orchestration
        atlas_db.start_run(c, pid, "sess-orch")
        atlas_db.mark_orchestrating(c, "sess-orch")
        c.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- invocation harness -------------------------------------------------

    def _invoke(self, payload, env_extra=None, scrub_path=False):
        env = dict(self.env)
        if env_extra:
            env.update(env_extra)
        if scrub_path:
            env["PATH"] = ""
        stdin_data = io.StringIO(json.dumps(payload))
        stdout_buf = io.StringIO()
        with (
            mock.patch("sys.stdin", new=stdin_data),
            mock.patch("sys.stdout", new=stdout_buf),
            mock.patch.dict(os.environ, env, clear=True),
        ):
            rc = completion_gate.main()
        return rc, stdout_buf.getvalue()

    def _satisfy_all(self):
        docs = os.path.join(self.tmp, "docs")
        atlas_dir = os.path.join(self.tmp, ".atlas")
        os.makedirs(os.path.join(atlas_dir, "evidence"), exist_ok=True)
        os.makedirs(os.path.join(atlas_dir, ".run"), exist_ok=True)
        with open(os.path.join(atlas_dir, "evidence", "run.txt"), "w") as f:
            f.write("observed output")
        with open(os.path.join(atlas_dir, ".run", "findings.json"), "w") as f:
            json.dump(
                [
                    {
                        "claim": "x works",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                        "verified_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                f,
            )
        for name in ("CHANGELOG.md", "ROADMAP.md"):
            with open(os.path.join(docs, name), "w") as f:
                f.write(f"# {name}\ncontent\n")
        with open(os.path.join(self.tmp, "README.md"), "w") as f:
            f.write("# project\n")
        _seed_plan(self.tmp)
        _seed_dispatch(self.env["ATLAS_DB"])

    def _init_git_repo(self):
        subprocess.run(["git", "init", "-q", self.tmp], check=True, capture_output=True)
        # Observability DB lives outside the project repo in production; exclude it
        # so conn.close() checkpointing WAL into atlas.db does not register as drift.
        with open(os.path.join(self.tmp, ".gitignore"), "w") as f:
            # Hook state also lives outside the repo in production; untracked
            # files now count as changes, so keep the test's hookstate dir out.
            f.write("atlas.db*\nhookstate/\n")
        subprocess.run(
            ["git", "-C", self.tmp, "add", "-A"], check=True, capture_output=True
        )
        subprocess.run(
            ["git", "-C", self.tmp, "commit", "-qm", "base"],
            check=True,
            capture_output=True,
            env=_git_env(),
        )

    def _log_run_write(self, path):
        """Simulate this run's own activity writing `path` (what
        dispatch_tripwire/session_ingest would have recorded for a real run).
        (f)/(g) are scoped to this signal, not the whole working tree."""
        c = atlas_db.connect(self.db_path)
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        atlas_db.log_event(c, rid, "Write", "main", 1, path)
        c.commit()
        c.close()

    def _stage_code_change(self):
        """Write app.py to disk AND record it as this run's own write."""
        app_py = os.path.join(self.tmp, "app.py")
        with open(app_py, "w") as f:
            f.write("print('x')\n")
        subprocess.run(
            ["git", "-C", self.tmp, "add", "app.py"], check=True, capture_output=True
        )
        self._log_run_write(app_py)

    def _stage_mixed_diff(self):
        self._stage_code_change()
        docs_md = os.path.join(self.tmp, "docs", "CHANGELOG.md")
        with open(docs_md, "a") as f:
            f.write("- change\n")
        self._log_run_write(docs_md)

    def _log_dispatches(self, implementers, verifiers):
        c = atlas_db.connect(self.db_path)
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        assert rid is not None
        for _ in range(implementers):
            atlas_db.log_dispatch(c, rid, "atlas:implementer")
        for _ in range(verifiers):
            atlas_db.log_dispatch(c, rid, "atlas:verifier")
        c.commit()
        c.close()

    def _run_start_epoch(self):
        c = atlas_db.connect(self.db_path)
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        started = atlas_db.run_started_at(c, rid)
        c.close()
        assert started is not None
        return started

    # -- early-exit / no-op paths -------------------------------------------

    def test_malformed_stdin_returns_zero(self):
        rc = self._invoke_raw("not-json")
        self.assertEqual(rc, 0)

    def _invoke_raw(self, raw_stdin, env_extra=None):
        env = dict(self.env)
        if env_extra:
            env.update(env_extra)
        stdin_data = io.StringIO(raw_stdin)
        stdout_buf = io.StringIO()
        with (
            mock.patch("sys.stdin", new=stdin_data),
            mock.patch("sys.stdout", new=stdout_buf),
            mock.patch.dict(os.environ, env, clear=True),
        ):
            rc = completion_gate.main()
        return rc

    def test_non_dict_stdin_treated_as_empty(self):
        # Top-level JSON list -> not a dict -> treated as {} -> no SSOT (cwd tmp
        # has docs/ but session_id empty -> non-orchestrating -> no-op).
        rc, _ = self._invoke(["not", "a", "dict"])
        self.assertEqual(rc, 0)

    def test_atlas_gate_off_short_circuits(self):
        self._satisfy_all()
        rc, out = self._invoke(
            {"session_id": "sess-orch", "cwd": self.tmp},
            env_extra={"ATLAS_GATE": "off"},
        )
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_stop_hook_active_loop_guard(self):
        self._satisfy_all()
        rc, out = self._invoke(
            {
                "session_id": "sess-orch",
                "cwd": self.tmp,
                "stop_hook_active": True,
            }
        )
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_non_orchestrating_session_is_noop(self):
        self._satisfy_all()
        rc, out = self._invoke({"session_id": "sess-chat", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_no_ssot_is_noop(self):
        shutil.rmtree(os.path.join(self.tmp, "docs"))
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    # -- all-pass + each failing condition (a)-(e) --------------------------

    def test_all_conditions_pass_without_git_repo(self):
        self._satisfy_all()
        # No git repo and no run-write logged -> run_written_paths returns [],
        # code_changed=False -> (a)/(b)/(f)/(g) skipped -> all pass silently.
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)
        self.assertEqual(out.strip(), "")

    def test_all_conditions_pass_with_git_repo_clean(self):
        self._satisfy_all()
        self._init_git_repo()
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_missing_evidence_condition_a(self):
        """(a) only applies once this run shipped non-docs code; stage a
        mixed diff (code + docs) so (f)/(g) stay clear and only (a) blocks."""
        self._satisfy_all()
        shutil.rmtree(os.path.join(self.tmp, ".atlas", "evidence"))
        self._init_git_repo()
        self._stage_mixed_diff()
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)  # block returns 0
        self.assertIn('"decision": "block"', out)
        self.assertIn("evidence/", out)

    def test_missing_evidence_skipped_when_no_code_shipped(self):
        """DEFECT 1: with zero non-docs writes this run, missing (a) evidence
        must NOT block -- there is nothing to have captured evidence of."""
        self._satisfy_all()
        shutil.rmtree(os.path.join(self.tmp, ".atlas", "evidence"))
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)
        self.assertEqual(out.strip(), "")

    def test_missing_findings_condition_b(self):
        self._satisfy_all()
        os.remove(os.path.join(self.tmp, ".atlas", ".run", "findings.json"))
        self._init_git_repo()
        self._stage_mixed_diff()
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("findings.json", out)

    def test_missing_findings_skipped_when_no_code_shipped(self):
        """DEFECT 1: with zero non-docs writes this run, a missing/absent
        verified finding must NOT block -- nothing was shipped to verify."""
        self._satisfy_all()
        os.remove(os.path.join(self.tmp, ".atlas", ".run", "findings.json"))
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)
        self.assertEqual(out.strip(), "")

    def test_malformed_findings_blocks_condition_b(self):
        """M1: structurally malformed findings.json must NOT count as verified,
        once this run has shipped non-docs code."""
        self._satisfy_all()
        with open(os.path.join(self.tmp, ".atlas", ".run", "findings.json"), "w") as f:
            f.write('"not-a-findings-file"')
        self._init_git_repo()
        self._stage_mixed_diff()
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("findings.json", out)

    def test_stale_evidence_blocks_condition_a(self):
        """Evidence left over from an earlier session (mtime before this run
        started) must not satisfy (a) -- that is the spoofability the run
        scoping closes."""
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()
        started = self._run_start_epoch()
        evidence_file = os.path.join(self.tmp, ".atlas", "evidence", "run.txt")
        stale = started - 3600
        os.utime(evidence_file, (stale, stale))
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("evidence/", out)

    def test_fresh_evidence_passes_condition_a(self):
        """Evidence written during this run (mtime at/after run start) passes."""
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()
        started = self._run_start_epoch()
        evidence_file = os.path.join(self.tmp, ".atlas", "evidence", "run.txt")
        fresh = started + 5
        os.utime(evidence_file, (fresh, fresh))
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_evidence_started_none_falls_back_to_any_file(self):
        """When this run's start time cannot be determined, (a) falls back
        (documented, fail-open) to 'any file exists' rather than blocking."""
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()
        evidence_file = os.path.join(self.tmp, ".atlas", "evidence", "run.txt")
        os.utime(evidence_file, (1, 1))  # ancient mtime
        with mock.patch("completion_gate._run_started_at", return_value=None):
            rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_stale_verified_finding_blocks_condition_b(self):
        """A 'verified' row stamped before this run started must not satisfy
        (b) -- that is the spoofability the run scoping closes."""
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()
        started = self._run_start_epoch()
        stale_iso = datetime.fromtimestamp(started - 3600, tz=timezone.utc).isoformat()
        findings_path = os.path.join(self.tmp, ".atlas", ".run", "findings.json")
        with open(findings_path, "w") as f:
            json.dump(
                [
                    {
                        "claim": "x works",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                        "verified_at": stale_iso,
                    }
                ],
                f,
            )
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("findings.json", out)

    def test_fresh_verified_finding_passes_condition_b(self):
        """A 'verified' row stamped during this run satisfies (b)."""
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()
        started = self._run_start_epoch()
        fresh_iso = datetime.fromtimestamp(started + 5, tz=timezone.utc).isoformat()
        findings_path = os.path.join(self.tmp, ".atlas", ".run", "findings.json")
        with open(findings_path, "w") as f:
            json.dump(
                [
                    {
                        "claim": "x works",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                        "verified_at": fresh_iso,
                    }
                ],
                f,
            )
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_undated_verified_finding_blocks_when_started_known_condition_b(self):
        """An undated 'verified' row cannot be proven to belong to this run,
        so once `started` is known it earns no credit -- same rule (g)
        already applies via _test_verified_this_run."""
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()
        findings_path = os.path.join(self.tmp, ".atlas", ".run", "findings.json")
        with open(findings_path, "w") as f:
            json.dump(
                [
                    {
                        "claim": "x works",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                    }
                ],
                f,
            )
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("findings.json", out)

    def test_missing_changelog_condition_c(self):
        self._satisfy_all()
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        open(os.path.join(self.tmp, "docs", "CHANGELOG.md"), "w").close()
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("CHANGELOG.md is empty", out)

    def test_missing_roadmap_condition_d(self):
        self._satisfy_all()
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w").close()
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("ROADMAP.md is empty", out)

    def test_missing_readme_condition_e(self):
        self._satisfy_all()
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        open(os.path.join(self.tmp, "README.md"), "w").close()
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("README.md at the project root is empty", out)

    # -- the Stop verdict record the band reads (critique 8: BLOCKED only when Stop blocked) --

    def _verdict(self, session="sess-orch"):
        path = os.path.join(self.tmp, ".atlas", ".run", "stop-verdict.json")
        with open(path) as f:
            return json.load(f)["sessions"][session]

    def test_block_records_stop_verdict_with_letters(self):
        self._satisfy_all()
        self._log_run_write("src/app.py")
        open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w").close()
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        v = self._verdict()
        self.assertTrue(v["blocked"])
        self.assertIn("d", v["letters"])
        self.assertGreater(v["at"], 0)

    def test_a_later_block_overwrites_an_allowed_verdict(self):
        self._satisfy_all()
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertNotIn('"decision": "block"', out)
        v = self._verdict()
        self.assertFalse(v["blocked"])
        self.assertEqual(v["letters"], [])
        self._log_run_write("src/app.py")
        open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w").close()
        self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertTrue(self._verdict()["blocked"])

    def test_stop_hook_active_continuation_is_rechecked(self):
        self._satisfy_all()
        self._log_run_write("src/app.py")
        open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w").close()
        self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertTrue(self._verdict()["blocked"])
        cont = {"session_id": "sess-orch", "cwd": self.tmp, "stop_hook_active": True}
        self._invoke(cont)
        self.assertTrue(self._verdict()["blocked"])  # nothing fixed: still blocked

    def test_verdicts_are_kept_per_session(self):
        self._satisfy_all()
        self._log_run_write("src/app.py")
        open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w").close()
        self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self._invoke({"session_id": "sess-chat", "cwd": self.tmp})
        self.assertTrue(self._verdict("sess-orch")["blocked"])
        self.assertFalse(self._verdict("sess-chat")["blocked"])

    # -- (f) docs drift + (g) verifier coverage + git fail-closed -----------

    def test_docs_drift_condition_f(self):
        self._satisfy_all()
        self._init_git_repo()
        self._stage_code_change()  # code only, no docs change -> drift
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("Docs drift", out)

    def test_unpaired_implementer_condition_g(self):
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()  # code + docs -> drift cleared, code changed
        self._log_dispatches(implementers=2, verifiers=0)
        _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertIn('"decision": "block"', out)
        self.assertIn("implementer dispatch(es) shipped code", out)
        self.assertIn("2 implementer", out)

    def test_paired_verifier_no_block_condition_g(self):
        self._satisfy_all()
        self._init_git_repo()
        self._stage_mixed_diff()
        self._log_dispatches(implementers=2, verifiers=2)
        # (o) phased todo and (p) colony channel traffic are satisfied explicitly,
        # so this test isolates (g); markers stay under the temp root.
        atlas_todo.mirror(
            self.tmp,
            [
                {"content": "[implement] fixture step", "status": "completed"},
                {"content": "[verify] fixture check", "status": "completed"},
            ],
            "sess-orch",
        )
        _seed_report_notes(self.tmp)
        rc, out = self._invoke(
            {"session_id": "sess-orch", "cwd": self.tmp},
            env_extra={"ATLAS_CONTRACT_GATE_DIR": os.path.join(self.tmp, "markers")},
        )
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_db_read_error_fails_open_to_pass_silently(self):
        """(f)/(g) are scoped to the atlas_db run-write signal, not git -- git
        being unreachable is irrelevant to them now. What DOES matter is
        atlas_db's run-write query itself failing: that must fail open
        (run_written_paths -> [], same as 'wrote nothing') and pass silently,
        matching every other fail-open condition in this gate -- a pass never
        narrates, on the happy path or the fail-open path alike.
        `is_orchestrating`/`connect` must keep working (a real run exists and
        the gate must still evaluate it) -- only `run_changed_paths` errors,
        simulating a read failure isolated to that one query."""
        self._satisfy_all()
        self._init_git_repo()
        with mock.patch.object(
            atlas_db, "run_changed_paths", side_effect=Exception("db read error")
        ):
            _, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertNotIn('"decision": "block"', out)
        self.assertEqual(out.strip(), "")

    def test_implementer_dispatch_with_no_diff_does_not_block_condition_g(self):
        """(d) (g) does NOT fire for an implementer dispatch that produced no
        diff: dispatched but nothing written this run -> code_changed False
        -> (g) is never evaluated."""
        self._satisfy_all()
        self._log_dispatches(implementers=1, verifiers=0)
        # Fixture explorer + this implementer = 2 workers: (p) needs a worker note.
        _seed_report_notes(self.tmp, ("worker-a",))
        rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertNotIn('"decision": "block"', out)

    def test_outer_catch_all_failopens_on_unexpected_crash(self):
        """GAP-3: an unexpected crash in the gate logic (e.g. _reason raising)
        must fail-open to rc=0 without emitting a block decision, and the
        swallowed error must surface on stderr so the silent allow-through is
        observable in hook logs rather than zero-observability."""
        self._satisfy_all()
        # Fail condition (a) so the gate reaches the block-decision path that
        # calls _reason; then make _reason raise to hit the outer catch-all.
        # (a) only applies once this run shipped non-docs code, so stage a
        # mixed diff (code + docs) to make it live.
        shutil.rmtree(os.path.join(self.tmp, ".atlas", "evidence"))
        self._init_git_repo()
        self._stage_mixed_diff()
        env = dict(self.env)
        stdin_data = io.StringIO(
            json.dumps({"session_id": "sess-orch", "cwd": self.tmp})
        )
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with (
            mock.patch("sys.stdin", new=stdin_data),
            mock.patch("sys.stdout", new=stdout_buf),
            mock.patch("sys.stderr", new=stderr_buf),
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch(
                "completion_gate._reason", side_effect=RuntimeError("reasoner crashed")
            ),
        ):
            rc = completion_gate.main()
        self.assertEqual(rc, 0)  # fail-open: never wedge the session
        self.assertNotIn('"decision": "block"', stdout_buf.getvalue())
        self.assertIn("fail-open", stderr_buf.getvalue())
        self.assertIn("reasoner crashed", stderr_buf.getvalue())

    # -- _finalize_db / _session_is_orchestrating fail-open -----------------

    def test_finalize_db_best_effort_on_unopenable_db(self):
        """Point ATLAS_DB under a regular file so atlas_db.connect raises.
        _finalize_db must swallow (best-effort) and _session_is_orchestrating
        must fail-open to False -> no-op (never block on observability I/O)."""
        blocker = tempfile.NamedTemporaryFile(delete=False)
        blocker.write(b"x")
        blocker.close()
        bad_db = os.path.join(blocker.name, "atlas.db")
        try:
            rc, out = self._invoke(
                {"session_id": "sess-orch", "cwd": self.tmp},
                env_extra={"ATLAS_DB": bad_db},
            )
            self.assertEqual(rc, 0)
            self.assertNotIn('"decision": "block"', out)
        finally:
            os.unlink(blocker.name)


class HelperUnitTest(unittest.TestCase):
    """Direct unit coverage of the pure/IO helpers in completion_gate."""

    def test_find_root_finds_docs_dir(self):
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(
                os.path.join(tmp, ".git")
            )  # docs/ alone is no longer a root marker
            os.makedirs(os.path.join(tmp, "docs"))
            nested = Path(tmp) / "a" / "b" / "c"
            nested.mkdir(parents=True)
            found = _find_root(nested)
            self.assertEqual(found, Path(tmp))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_find_root_returns_none_when_absent(self):
        tmp = tempfile.mkdtemp()
        try:
            self.assertIsNone(_find_root(Path(tmp)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_check_evidence_oserror_failopen(self):
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            (root / ".atlas" / "evidence").mkdir(
                parents=True
            )  # evidence/ exists so is_dir() True
            with mock.patch.object(Path, "rglob", side_effect=OSError):
                # (a) fails open on OSError
                from completion_gate_core import _check_evidence

                self.assertTrue(_check_evidence(root))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _nested_evidence_root(self, mtime_offset):
        """Root whose only evidence file is evidence/run-1/proof.txt, with its
        mtime `mtime_offset` seconds from a fixed run start. Returns (root, started)."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        root = Path(tmp)
        nested = root / ".atlas" / "evidence" / "run-1"
        nested.mkdir(parents=True)
        proof = nested / "proof.txt"
        proof.write_text("x")
        started = 1_000_000.0
        os.utime(proof, (started + mtime_offset, started + mtime_offset))
        return root, started

    def test_check_evidence_counts_fresh_nested_file(self):
        from completion_gate_core import _check_evidence

        root, started = self._nested_evidence_root(5)
        self.assertTrue(_check_evidence(root, started))

    def test_check_evidence_ignores_stale_nested_file(self):
        from completion_gate_core import _check_evidence

        root, started = self._nested_evidence_root(-3600)
        self.assertFalse(_check_evidence(root, started))

    def test_check_evidence_nested_started_none_failopen(self):
        from completion_gate_core import _check_evidence

        root, _ = self._nested_evidence_root(-3600)
        self.assertTrue(_check_evidence(root, None))

    def test_check_nonempty_oserror_failopen(self):
        # is_file() must return True so stat() is reached and raises OSError.
        with (
            mock.patch.object(Path, "is_file", return_value=True),
            mock.patch.object(Path, "stat", side_effect=OSError),
        ):
            from completion_gate_core import _check_nonempty

            self.assertTrue(_check_nonempty(Path("/whatever/file.md")))

    def test_check_findings_oserror_failopen(self):
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            (root / ".atlas" / ".run").mkdir(parents=True)
            (root / ".atlas" / ".run" / "findings.json").write_text("[]")
            with mock.patch.object(Path, "read_text", side_effect=OSError):
                # OSError -> fail open -> True
                self.assertTrue(_check_findings(root))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_check_findings_dict_with_findings_key(self):
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            (root / ".atlas" / ".run").mkdir(parents=True)
            (root / ".atlas" / ".run" / "findings.json").write_text(
                json.dumps(
                    {
                        "findings": [
                            {"status": "verified", "verified_by": "atlas:verifier"}
                        ]
                    }
                )
            )
            self.assertTrue(_check_findings(root))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_check_findings_no_verified_entry(self):
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            (root / ".atlas" / ".run").mkdir(parents=True)
            (root / ".atlas" / ".run" / "findings.json").write_text(
                json.dumps([{"status": "unverified"}])
            )
            self.assertFalse(_check_findings(root))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_git_changed_paths_non_repo_returns_empty(self):
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp) / "sub"
            root.mkdir(parents=True)
            # Not a git repo -> rev-parse fails (non-FileNotFoundError) -> []
            self.assertEqual(_git_changed_paths(root), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_git_changed_paths_real_repo(self):
        tmp = tempfile.mkdtemp()
        try:
            subprocess.run(["git", "init", "-q", tmp], check=True, capture_output=True)
            docs = Path(tmp) / "docs"
            docs.mkdir(parents=True)
            (docs / "CHANGELOG.md").write_text("# c\n")
            subprocess.run(
                ["git", "-C", tmp, "add", "-A"], check=True, capture_output=True
            )
            subprocess.run(
                ["git", "-C", tmp, "commit", "-qm", "base"],
                check=True,
                capture_output=True,
                env=_git_env(),
            )
            # New staged change
            (Path(tmp) / "app.py").write_text("print('x')\n")
            subprocess.run(
                ["git", "-C", tmp, "add", "app.py"], check=True, capture_output=True
            )
            changed = _git_changed_paths(Path(tmp))
            self.assertIn("app.py", changed)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_reason_emits_every_condition(self):
        """Cover the full _reason formatter with every flag set."""
        msg = _reason(
            missing_a=True,
            missing_b=True,
            missing_c=True,
            missing_d=True,
            missing_e=True,
            drift=True,
            unverified=3,
            git_error="git exploded",
        )
        self.assertIn("(a)", msg)
        self.assertIn("(b)", msg)
        self.assertIn("(c)", msg)
        self.assertIn("(d)", msg)
        self.assertIn("(e)", msg)
        self.assertIn("Docs drift", msg)
        self.assertIn("verifier coverage", msg)
        self.assertIn("3 implementer", msg)
        self.assertIn("git exploded", msg)

    def test_reason_script_paths_are_absolute_and_exist(self):
        """Block texts name scripts by absolute path resolved hook-side. The
        literal $CLAUDE_PLUGIN_ROOT is only expanded by Claude Code's hook
        runner, never in a model-run shell, so it must not appear."""
        msg = _reason(
            missing_a=False,
            missing_b=True,
            missing_c=False,
            unverified=1,
            missing_plan=True,
            name_violations=[("docs/plans/x-2026-01-01.md", "trailing date")],
        )
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", msg)
        scripts = Path(completion_gate.__file__).resolve().parent.parent / "scripts"
        for name in ("atlas_finding.py", "atlas_todo.py", "lint_docs_names.py"):
            path = str(scripts / name)
            self.assertTrue(os.path.isabs(path) and os.path.exists(path), path)
            self.assertIn(f'python3 "{path}"', msg)


class ScriptsDirNotResolvedTest(unittest.TestCase):
    """SCRIPTS_DIR in remediation text keeps the plugin root as spelled, never the
    symlink target (the plugin cache under ~/.claude/plugins is often a symlink)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        real = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.link = os.path.join(self.tmp, "plugin-link")
        os.symlink(real, self.link)

    def _scripts_dir(self, env_root):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
        if env_root is not None:
            env["CLAUDE_PLUGIN_ROOT"] = env_root
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "sys.path.insert(1, sys.argv[2]); "
            "import completion_gate_core as c; print(c.SCRIPTS_DIR)"
        )
        out = subprocess.run(
            [
                sys.executable,
                "-c",
                code,
                os.path.join(self.link, "hooks"),
                os.path.join(self.link, "scripts"),
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip().splitlines()[-1]

    def test_plugin_root_env_is_not_resolved(self):
        self.assertEqual(
            self._scripts_dir(self.link), os.path.join(self.link, "scripts")
        )

    def test_symlinked_file_path_is_not_resolved(self):
        self.assertEqual(self._scripts_dir(None), os.path.join(self.link, "scripts"))

    def test_symlinked_entry_script_is_not_resolved(self):
        """Real hook run: `python3 <link>/hooks/completion_gate.py` (Python resolves the
        script dir for sys.path[0], so the core module's own __file__ is the target)."""
        site = os.path.join(self.tmp, "site")
        os.mkdir(site)
        with open(os.path.join(site, "sitecustomize.py"), "w") as fh:
            fh.write(
                "import atexit, sys\n"
                "def _p():\n"
                "    m = sys.modules.get('completion_gate_core')\n"
                "    if m: print('SD=' + str(m.SCRIPTS_DIR))\n"
                "atexit.register(_p)\n"
            )
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
        env["PYTHONPATH"] = site
        out = subprocess.run(
            [sys.executable, os.path.join(self.link, "hooks", "completion_gate.py")],
            input="{}",
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        sd = [ln for ln in out.stdout.splitlines() if ln.startswith("SD=")]
        self.assertEqual(
            sd, ["SD=" + os.path.join(self.link, "scripts")], out.stdout + out.stderr
        )


def _todo_transcript(path, todos, name="TodoWrite"):
    """Write a minimal Claude Code transcript containing one TodoWrite tool_use."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
        fh.write(
            json.dumps(
                {
                    "type": "assistant",
                    "message": {
                        "content": [
                            {"type": "text", "text": "planning"},
                            {
                                "type": "tool_use",
                                "name": name,
                                "input": {"todos": todos},
                            },
                        ]
                    },
                }
            )
            + "\n"
        )
    return path


class OpenTodosTest(unittest.TestCase):
    """(i) reads the LAST TodoWrite call as current state, and fails open."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.t = os.path.join(self.tmp, "transcript.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_no_transcript_path_is_zero(self):
        self.assertEqual(completion_gate._open_todos(""), 0)

    def test_missing_file_fails_open(self):
        self.assertEqual(
            completion_gate._open_todos(os.path.join(self.tmp, "nope.jsonl")), 0
        )

    def test_no_todowrite_call_is_zero(self):
        """No todo list at all passes: (i) enforces draining, not creating."""
        with open(self.t, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n")
        self.assertEqual(completion_gate._open_todos(self.t), 0)

    def test_all_completed_is_zero(self):
        _todo_transcript(
            self.t,
            [
                {"content": "a", "status": "completed"},
                {"content": "b", "status": "completed"},
            ],
        )
        self.assertEqual(completion_gate._open_todos(self.t), 0)

    def test_open_items_are_counted(self):
        _todo_transcript(
            self.t,
            [
                {"content": "a", "status": "completed"},
                {"content": "b", "status": "in_progress"},
                {"content": "c", "status": "pending"},
            ],
        )
        self.assertEqual(completion_gate._open_todos(self.t), 2)

    def test_last_call_wins(self):
        """TodoWrite rewrites the whole list, so only the final call is state."""
        with open(self.t, "w", encoding="utf-8") as fh:
            for todos in (
                [{"content": "a", "status": "pending"}],
                [{"content": "a", "status": "completed"}],
            ):
                fh.write(
                    json.dumps(
                        {
                            "type": "assistant",
                            "message": {
                                "content": [
                                    {
                                        "type": "tool_use",
                                        "name": "TodoWrite",
                                        "input": {"todos": todos},
                                    }
                                ]
                            },
                        }
                    )
                    + "\n"
                )
        self.assertEqual(completion_gate._open_todos(self.t), 0)

    def test_other_tool_named_in_line_is_ignored(self):
        """An allowedTools listing mentioning TodoWrite is not a TodoWrite call."""
        with open(self.t, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"tools": ["Read", "TodoWrite"], "message": {}}) + "\n")
        self.assertEqual(completion_gate._open_todos(self.t), 0)

    def test_malformed_json_line_is_skipped(self):
        with open(self.t, "w", encoding="utf-8") as fh:
            fh.write('{"TodoWrite" broken json\n')
        self.assertEqual(completion_gate._open_todos(self.t), 0)


class LeftoverWorktreeTest(unittest.TestCase):
    """(j) reports only the extra trees, and only for a real repo."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_non_repo_returns_empty(self):
        self.assertEqual(completion_gate._leftover_worktrees(Path(self.tmp)), [])

    def test_main_tree_alone_is_not_leftover(self):
        out = b"worktree /repo\nHEAD abc\nbranch refs/heads/main\n\n"
        with mock.patch("subprocess.check_output", return_value=out):
            self.assertEqual(completion_gate._leftover_worktrees(Path(self.tmp)), [])

    def test_extra_trees_are_reported(self):
        out = (
            b"worktree /repo\nHEAD abc\nbranch refs/heads/main\n\n"
            b"worktree /tmp/wt-1\nHEAD def\nbranch refs/heads/feat\n\n"
        )
        with mock.patch("subprocess.check_output", return_value=out):
            self.assertEqual(
                completion_gate._leftover_worktrees(Path(self.tmp)), ["/tmp/wt-1"]
            )


class GateConditionIJTest(GateOrchestrationTest):
    """End-to-end: (i) and (j) block Stop, and only when this run earned them."""

    def _satisfy_everything_else(self):
        """Make (a)-(h) pass so a block can only come from (i)/(j)."""
        os.makedirs(os.path.join(self.tmp, ".atlas", "evidence"), exist_ok=True)
        with open(os.path.join(self.tmp, ".atlas", "evidence", "e.md"), "w") as fh:
            fh.write("red->green")
        os.makedirs(os.path.join(self.tmp, ".atlas", ".run"), exist_ok=True)
        with open(os.path.join(self.tmp, ".atlas", ".run", "findings.json"), "w") as fh:
            json.dump(
                [
                    {
                        "id": "S1",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                        "verified_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                fh,
            )
        for name in ("CHANGELOG.md", "ROADMAP.md"):
            with open(os.path.join(self.tmp, "docs", name), "w") as fh:
                fh.write(f"# {name}\ncontent\n")
        with open(os.path.join(self.tmp, "README.md"), "w") as fh:
            fh.write("# readme\n")
        # A docs write in the same run clears (f).
        self._log_run_write("docs/CHANGELOG.md")
        self._log_run_write("src/app.py")
        _seed_plan(self.tmp)
        _seed_dispatch(self.env["ATLAS_DB"])
        _seed_verifier_dispatch(
            self.env["ATLAS_DB"]
        )  # backs the row's verified_by for (b)

    def test_open_todos_block_the_stop(self):
        self._satisfy_everything_else()
        t = _todo_transcript(
            os.path.join(self.tmp, "t.jsonl"),
            [{"content": "ship it", "status": "in_progress"}],
        )
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("todo item(s) still open", r.stdout)

    def test_drained_todos_do_not_block(self):
        self._satisfy_everything_else()
        t = _todo_transcript(
            os.path.join(self.tmp, "t.jsonl"),
            [{"content": "ship it", "status": "completed"}],
        )
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_worktrees_only_block_when_this_run_used_one(self):
        """A user's own worktree must never trip the gate."""
        self._satisfy_everything_else()
        with mock.patch.object(
            completion_gate, "_leftover_worktrees", return_value=["/tmp/wt-1"]
        ):
            self.assertFalse(
                completion_gate._run_used_worktrees("sess-orch"),
                "no isolated dispatch was recorded, so the flag must be off",
            )

    def test_recorded_worktree_dispatch_blocks_on_leftovers(self):
        self._satisfy_everything_else()
        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.mark_used_worktrees(c, "sess-orch")
        c.close()
        out = (
            b"worktree /repo\nHEAD abc\n\n"
            b"worktree /tmp/wt-1\nHEAD def\nbranch refs/heads/feat\n\n"
        )
        with mock.patch("subprocess.check_output", return_value=out):
            reason = _reason(
                False, False, False, False, False, False, 0, "", False, 0, ["/tmp/wt-1"]
            )
        self.assertIn("(j) 1 git worktree(s) from this run are still on disk", reason)
        self.assertIn("git worktree remove", reason)
        self.assertIn("never run it unasked", reason)


class DocsMovedInGitTest(unittest.TestCase):
    """(f)'s cross-check: git-visible docs movement suppresses a false block.

    The tool-call signal is blind to a docs file written by a Bash-invoked
    script, which blocked two genuinely-docs-current runs while shipping 5.14.0.
    """

    def test_docs_path_in_git_diff_suppresses(self):
        with mock.patch.object(
            completion_gate, "_git_changed_paths", return_value=["docs/CHANGELOG.md"]
        ):
            self.assertTrue(completion_gate._docs_moved_in_git(Path("/x")))

    def test_nested_changelog_counts(self):
        """Only a CHANGELOG path clears drift (same rule as docs_drift.py)."""
        with mock.patch.object(
            completion_gate,
            "_git_changed_paths",
            return_value=["plugins/atlas/docs/CHANGELOG.md"],
        ):
            self.assertTrue(completion_gate._docs_moved_in_git(Path("/x")))

    def test_code_only_diff_does_not_suppress(self):
        with mock.patch.object(
            completion_gate, "_git_changed_paths", return_value=["src/app.py"]
        ):
            self.assertFalse(completion_gate._docs_moved_in_git(Path("/x")))

    def test_git_failure_does_not_suppress(self):
        """One-directional: the cross-check can only prevent a false block."""
        with mock.patch.object(
            completion_gate, "_git_changed_paths", side_effect=RuntimeError("no git")
        ):
            self.assertFalse(completion_gate._docs_moved_in_git(Path("/x")))


class ShellEditDelegationTest(unittest.TestCase):
    """(m) also sees code written through the shell (sed -i, tee, ...): non-docs
    paths dirty now but absent/changed vs the SessionStart snapshot."""

    SESSION = "shell-edit"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.put("src/calc.py", "def add(a, b):\n    return a - b\n")
        self.put("docs/guide.md", "# guide\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "init")
        # Gate state lives OUTSIDE the repo so it never shows up as dirty code.
        self.state = tempfile.TemporaryDirectory()
        self.addCleanup(self.state.cleanup)
        state = Path(self.state.name)
        self.env = dict(
            os.environ,
            ATLAS_DB=str(state / "atlas.db"),
            ATLAS_HOOKSTATE_DIR=str(state / "hookstate"),
        )
        self.conn = atlas_db.connect(self.env["ATLAS_DB"])
        self.addCleanup(self.conn.close)
        atlas_db.init(self.conn)
        pid = atlas_db.register_project(self.conn, str(self.root))
        self.rid = atlas_db.start_run(self.conn, pid, self.SESSION)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def put(self, rel, body):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)

    def snapshot(self):
        import session_boot_core as session_boot

        return session_boot.write_dirty_snapshot(str(self.root), self.SESSION)

    def gate(self, **extra):
        return _run_gate(
            dict(session_id=self.SESSION, cwd=str(self.root), **extra), self.env
        ).stdout

    def test_shell_edit_after_snapshot_blocks_and_dispatch_clears_it(self):
        self.snapshot()
        subprocess.run(
            ["sed", "-i.bak", "s/a - b/a + b/", str(self.root / "src/calc.py")],
            check=True,
        )
        (self.root / "src/calc.py.bak").unlink()
        self.assertIn("(m) Unchecked change", self.gate())
        atlas_db.log_event(self.conn, self.rid, "Task", "main", 0)
        self.assertEqual(self.gate(), "")

    def test_new_untracked_code_after_snapshot_blocks(self):
        self.snapshot()
        self.put("src/extra.py", "x = 1\n")
        self.assertIn("(m) Unchecked change", self.gate())

    def test_pre_dirty_file_left_untouched_is_not_counted(self):
        self.put("src/calc.py", "def add(a, b):\n    return a + b  # dirty at start\n")
        self.put("src/wip.py", "x = 1\n")
        self.snapshot()
        self.assertEqual(self.gate(), "")

    def test_pre_dirty_file_edited_again_is_counted(self):
        self.put("src/wip.py", "x = 1\n")
        self.snapshot()
        self.put("src/wip.py", "x = 2\n")
        self.assertIn("(m) Unchecked change", self.gate())

    def test_docs_markdown_and_atlas_changes_are_not_counted(self):
        self.snapshot()
        self.put("docs/guide.md", "# changed\n")
        self.put("docs/notes.txt", "n\n")
        self.put("README.md", "r\n")
        self.put("sub/.atlas/state.json", "{}\n")
        self.assertEqual(self.gate(), "")

    def test_mdx_is_code(self):
        self.snapshot()
        self.put("notes.mdx", "m\n")
        self.assertIn("(m) Unchecked change", self.gate())

    def test_no_snapshot_fails_open(self):
        self.put("src/calc.py", "def add(a, b):\n    return a + b\n")
        self.assertEqual(self.gate(), "")

    def test_corrupt_snapshot_fails_open(self):
        self.snapshot()
        snap = self.root / ".atlas" / ".run" / ("dirty-snapshot-%s.json" % self.SESSION)
        snap.write_text("{not json")
        self.put("src/calc.py", "def add(a, b):\n    return a + b\n")
        self.assertEqual(self.gate(), "")

    def _other_session_write(self, path):
        self.conn.execute(
            "INSERT INTO tool_calls (session_id, ts, is_sidechain, tool_use_id, tool_name, input_summary) "
            "VALUES ('other-sess', ?, 1, ?, 'edit', ?)",
            (
                time.time() + 5,
                "tu-" + path,
                json.dumps({"file_path": str(self.root / path)}),
            ),
        )
        self.conn.commit()

    def test_other_sessions_write_is_not_blamed_on_this_session(self):
        self.snapshot()
        self.put("src/extra.py", "x = 1\n")
        self._other_session_write("src/extra.py")
        self.assertEqual(self.gate(), "")

    def test_own_shell_edit_still_blocks_when_other_session_wrote_elsewhere(self):
        self.snapshot()
        self.put("src/extra.py", "x = 1\n")
        self._other_session_write("src/unrelated.py")
        self.assertIn("(m) Unchecked change", self.gate())

    def test_non_git_project_fails_open(self):
        with tempfile.TemporaryDirectory() as plain:
            plain = Path(os.path.realpath(plain))
            (plain / "docs").mkdir()
            run = plain / ".atlas" / ".run"
            run.mkdir(parents=True)
            (run / ("dirty-snapshot-%s.json" % self.SESSION)).write_text(
                json.dumps({"paths": {}})
            )
            (plain / "app.py").write_text("x = 1\n")
            pid = atlas_db.register_project(self.conn, str(plain))
            atlas_db.start_run(self.conn, pid, "plain-sess")
            out = _run_gate(
                dict(session_id=self.SESSION, cwd=str(plain)), self.env
            ).stdout
            self.assertEqual(out, "")

    def test_subagent_transcript_stays_exempt(self):
        self.snapshot()
        self.put("src/extra.py", "x = 1\n")
        self.assertEqual(
            self.gate(transcript_path="/session/subagents/agent-a.jsonl"), ""
        )

    def _dirty_code(self):
        self.snapshot()
        self.put("src/extra.py", "x = 1\n")

    def test_lowercase_task_event_counts_as_dispatch(self):
        self._dirty_code()
        self.assertIn("(m) Unchecked change", self.gate())
        atlas_db.log_event(self.conn, self.rid, "task", "main", 0)
        self.assertEqual(self.gate(), "")

    def test_lowercase_task_tool_call_counts_as_dispatch(self):
        self._dirty_code()
        self.conn.execute(
            "INSERT INTO tool_calls (session_id, ts, is_sidechain, tool_use_id, tool_name) "
            "VALUES (?, ?, 0, 'omp-1', 'task')",
            (self.SESSION, time.time() + 5),
        )
        self.conn.commit()
        self.assertEqual(self.gate(), "")

    def _transcript(self, block):
        path = os.path.join(self.state.name, "t.jsonl")
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() + 5))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "type": "message",
                        "timestamp": stamp,
                        "message": {"role": "assistant", "content": [block]},
                    }
                )
                + "\n"
            )
        return path

    def test_omp_transcript_task_toolcall_counts_as_dispatch(self):
        self._dirty_code()
        t = self._transcript(
            {"type": "toolCall", "id": "x", "name": "task", "arguments": {}}
        )
        self.assertEqual(self.gate(transcript_path=t), "")

    def test_claude_transcript_task_tool_use_still_counts(self):
        self._dirty_code()
        t = self._transcript(
            {"type": "tool_use", "id": "x", "name": "Task", "input": {}}
        )
        self.assertEqual(self.gate(transcript_path=t), "")

    def test_a_refused_dispatch_is_not_a_check(self):
        """The hook sends a dispatch back (LOOP) and the lead edits here instead: that call never ran."""
        self._dirty_code()
        for call, result in (
            ({"type": "tool_use", "id": "x", "name": "Agent", "input": {}},
             {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "is_error": True, "content": "LOOP"}]}),
            ({"type": "toolCall", "id": "x", "name": "task", "arguments": {}},
             {"role": "toolResult", "toolCallId": "x", "isError": True, "content": []}),
        ):
            t = self._transcript(call)
            with open(t, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "user", "timestamp": datetime.now(timezone.utc).isoformat(), "message": result}) + "\n")
            self.assertIn("(m) Unchecked change", self.gate(transcript_path=t))

    def test_non_dispatch_transcript_tool_still_blocks(self):
        self._dirty_code()
        t = self._transcript(
            {"type": "toolCall", "id": "x", "name": "bash", "arguments": {}}
        )
        self.assertIn("(m) Unchecked change", self.gate(transcript_path=t))

    def _earlier_run_dispatch(self):
        """Close run 1 with a Task dispatch, then open a later run (new prompt)."""
        atlas_db.log_event(self.conn, self.rid, "Task", "main", 0)
        self.conn.execute(
            "UPDATE runs SET started_at=?, ended_at=? WHERE id=?",
            (time.time() - 200, time.time() - 100, self.rid),
        )
        self.conn.execute(
            "INSERT INTO tool_calls (session_id, ts, is_sidechain, tool_use_id, tool_name) "
            "VALUES (?, ?, 0, 'old-1', 'Task')",
            (self.SESSION, time.time() - 150),
        )
        self.conn.commit()
        pid = atlas_db.register_project(self.conn, str(self.root))
        return atlas_db.start_run(self.conn, pid, self.SESSION)

    def test_shell_dirt_covered_by_dispatch_in_earlier_run(self):
        self._dirty_code()
        self._earlier_run_dispatch()
        self.assertEqual(self.gate(), "")

    def test_later_run_write_still_needs_dispatch_in_that_run(self):
        self.snapshot()
        self.put("src/extra.py", "x = 1\n")
        later = self._earlier_run_dispatch()
        atlas_db.log_event(
            self.conn, later, "Edit", "main", 0, str(self.root / "src/extra.py")
        )
        self.assertIn("(m) Unchecked change", self.gate())


class DocsConditionsScopedToCodeTest(GateOrchestrationTest):
    """(c)/(d)/(e)/(h) only apply to a run that shipped non-docs code."""

    def _gate(self):
        env = dict(self.env, ATLAS_GATE_PHASES="off", ATLAS_GATE_COLONY="off")
        return _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, env)

    def _assert_cdeh_silent(self, out):
        for frag in (
            "CHANGELOG.md is empty",
            "ROADMAP.md is empty",
            "README.md at the project root is empty",
            "ROADMAP reconciliation",
        ):
            self.assertNotIn(frag, out)

    def test_read_only_run_passes_cdeh(self):
        self._log_run_read("src/app.py")
        with open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w") as f:
            f.write("- [done] shipped thing\n")
        r = self._gate()
        self._assert_cdeh_silent(r.stdout)

    def test_docs_only_run_passes_cdeh(self):
        self._log_run_write("docs/notes.md")
        r = self._gate()
        self._assert_cdeh_silent(r.stdout)

    def test_code_shipped_still_blocks_cde(self):
        # the files exist but are empty: a repo that HAS them keeps the block (G4)
        self._log_run_write("src/app.py")
        for rel in ("docs/CHANGELOG.md", "docs/ROADMAP.md", "README.md"):
            Path(self.tmp, rel).write_text("")
        r = self._gate()
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("CHANGELOG.md is empty", r.stdout)
        self.assertIn("ROADMAP.md is empty", r.stdout)
        self.assertIn("README.md at the project root is empty", r.stdout)

    def test_code_shipped_never_had_the_files_is_not_blocked_on_them(self):
        self._log_run_write("src/app.py")
        r = self._gate()
        self._assert_cdeh_silent(r.stdout)
        self.assertIn("advisory: this repo has no", r.stderr)

    def test_unreadable_todo_board_is_named_in_the_block(self):
        self._log_run_write("src/app.py")
        run = Path(self.tmp, ".atlas", ".run")
        run.mkdir(parents=True, exist_ok=True)
        (run / "todos.json").write_text("{not json")
        r = self._gate()
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("could not read", r.stdout)
        self.assertIn("todo board", r.stdout)

    def test_code_shipped_still_blocks_h(self):
        self._log_run_write("src/app.py")
        with open(os.path.join(self.tmp, "docs", "ROADMAP.md"), "w") as f:
            f.write("- [done] shipped thing\n")
        r = self._gate()
        self.assertIn("ROADMAP reconciliation", r.stdout)


class StatusHeaderParserTest(unittest.TestCase):
    """H3/H4: ONE parser, 'first non-empty line, stripped', pattern from the contract (no second copy)."""

    def test_first_nonempty_line_stripped_matches(self):
        m = cg.parse_status_header("\n\n  ATLAS | \U0001f50d research | go  \nbody")
        self.assertIsNotNone(m)
        assert m is not None
        self.assertEqual(m.group(1), "research")

    def test_headerless_empty_and_non_string_give_none(self):
        self.assertIsNone(cg.parse_status_header("just prose\nATLAS | \U0001f50d research | go"))
        self.assertIsNone(cg.parse_status_header(""))
        self.assertIsNone(cg.parse_status_header("   \n \n"))
        self.assertIsNone(cg.parse_status_header(None))

    def test_pattern_comes_from_the_contract_argument(self):
        contract = {"headerFirstLinePattern": r"^X (\w+)"}
        hit = cg.parse_status_header("\n X foo", contract)
        assert hit is not None
        self.assertEqual(hit.group(1), "foo")
        self.assertIsNone(cg.parse_status_header("ATLAS | \U0001f50d research | go", contract))

    def test_condition_n_routes_through_the_one_parser(self):
        contract = cg._contract_doc()
        data = {"last_assistant_message": "ATLAS | ✅ verify | ok"}
        self.assertFalse(cg._status_header_would_block(data, contract))
        with mock.patch.object(cg, "parse_status_header", return_value=None):
            self.assertTrue(cg._status_header_would_block(data, contract))
            self.assertFalse(cg._reply_has_header(data))


class GateBoardFaultTest(unittest.TestCase):
    """S1: an unreadable todo board is a recorded, visible fault, never a silent 'no open items'."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        db = os.path.join(self.tmp, "atlas.db")
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        conn.close()
        patcher = mock.patch.dict(os.environ, {"ATLAS_DB": db})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        del cg._GATE_FAULTS[:]
        self.addCleanup(cg._GATE_FAULTS.clear)

    def test_corrupt_board_records_a_fault_and_notice(self):
        (self.root / ".atlas" / ".run" / "todos.json").write_text("{not json")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(cg._board_open_todos(self.root, "s1"), 0)
        self.assertTrue(cg._GATE_FAULTS)
        self.assertIn("todo board", err.getvalue())
        self.assertIn("could not read", cg._faults_notice())
        self.assertIn("not zero", cg._faults_notice())

    def test_exception_in_the_open_count_records_a_fault(self):
        with mock.patch.object(atlas_todo, "open_items", side_effect=RuntimeError("boom")):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cg._board_open_todos(self.root, "s1"), 0)
        self.assertTrue(any("boom" in f for f in cg._GATE_FAULTS))

    def test_readable_board_records_no_fault(self):
        atlas_todo.mirror(str(self.root), [{"content": "x", "status": "pending"}], "s1")
        self.assertEqual(cg._board_open_todos(self.root, "s1"), 1)
        self.assertEqual(cg._GATE_FAULTS, [])
        self.assertEqual(cg._faults_notice(), "")

    def test_plan_check_on_a_corrupt_board_records_a_fault(self):
        (self.root / ".atlas" / ".run" / "todos.json").write_text("[]")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(cg._has_todo_plan("", self.root, "s1"))
        self.assertTrue(cg._GATE_FAULTS)


class GateLettersBlockPathTest(unittest.TestCase):
    """Direct block-path tests for Stop letters (o), (p), (q), (s): the input that must block and the
    adjacent input that must pass, through evaluate()."""

    SESS = "sess-letters"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        (self.root / "docs").mkdir()
        db = os.path.join(self.tmp, "atlas.db")
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        conn.close()
        env = {
            "ATLAS_DB": db,
            "ATLAS_CONTRACT_GATE_DIR": os.path.join(self.tmp, "markers"),
            "ATLAS_HOOKSTATE_DIR": os.path.join(self.tmp, "hookstate"),
        }
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        for var in ("ATLAS_GATE_PHASES", "ATLAS_TEAM_GATE", "ATLAS_GATE_COLONY", "ATLAS_WT_GATE"):
            os.environ.pop(var, None)
        for target, val in (
            (cg, ("_run_written_paths", ["src/app.py"])),
            (cg, ("_shell_changed_code", [])),
            (cg, ("_run_started_at", None)),
            (cg.gate_rerun, ("valid_proof", None)),
            (cg.gate_rerun, ("crew_proof", None)),
        ):
            pp = mock.patch.object(target, val[0], return_value=val[1])
            pp.start()
            self.addCleanup(pp.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def ev(self):
        data = {"session_id": self.SESS, "cwd": self.tmp, "transcript_path": ""}
        with contextlib.redirect_stderr(io.StringIO()):
            return cg.evaluate(data, self.root)

    def test_o_blocks_without_phase_items_and_passes_with_them(self):
        atlas_todo.mirror(str(self.root), [{"content": "[research] look", "status": "completed"}], self.SESS)
        self.assertIn("o", self.ev()["failed"])
        atlas_todo.mirror(
            str(self.root),
            [
                {"content": "[implement] build", "status": "completed"},
                {"content": "[verify] check", "status": "completed"},
            ],
            self.SESS,
        )
        self.assertNotIn("o", self.ev()["failed"])

    def test_p_blocks_two_workers_without_channel_traffic(self):
        chan = _lead_channel(self.root, self.SESS, ("w-a", "w-b"))
        _team_record(self.root, self.SESS, chan, ["w-a", "w-b"])
        ev = self.ev()
        self.assertIn("p", ev["failed"])
        self.assertEqual(ev["colony_workers"], 2)

    def test_p_passes_once_each_worker_reported(self):
        chan = _lead_channel(self.root, self.SESS, ("w-a", "w-b"))
        _team_record(self.root, self.SESS, chan, ["w-a", "w-b"])
        _seed_report_notes(self.root, ("w-a", "w-b"), self.SESS)
        self.assertNotIn("p", self.ev()["failed"])

    def test_p_passes_for_a_single_worker(self):
        chan = _lead_channel(self.root, self.SESS, ("w-a",))
        _team_record(self.root, self.SESS, chan, ["w-a"])
        self.assertNotIn("p", self.ev()["failed"])

    def _wt_script(self, merged: bool, dirty: bool = False):
        script = self.root / "fake_wt.py"
        rows = [{"agent": "a", "branch": "worker/a", "merged": merged, "dirty": dirty, "ahead": 0 if merged else 2}]
        # (q) only counts branches of members of this session's teams
        _team_record(self.root, self.SESS, _lead_channel(self.root, self.SESS, ("a",)), ["a"])
        script.write_text(f"import json\nprint(json.dumps({rows!r}))\n")
        return mock.patch.object(cg, "_WT_SCRIPT", script)

    def test_q_blocks_an_unmerged_worker_branch(self):
        with self._wt_script(merged=False):
            ev = self.ev()
        self.assertIn("q", ev["failed"])
        self.assertEqual(ev["wt_unmerged"][0]["branch"], "worker/a")

    def test_q_blocks_a_dirty_merged_branch(self):
        with self._wt_script(merged=True, dirty=True):
            self.assertIn("q", self.ev()["failed"])

    def test_q_passes_when_merged_and_clean(self):
        with self._wt_script(merged=True):
            self.assertNotIn("q", self.ev()["failed"])

    def test_q_ignores_a_branch_of_another_sessions_team(self):
        with self._wt_script(merged=False):
            data = {"session_id": "sess-other", "cwd": self.tmp, "transcript_path": ""}
            with contextlib.redirect_stderr(io.StringIO()):
                ev = cg.evaluate(data, self.root)
        self.assertNotIn("q", ev["failed"])

    def test_q_kill_switch_passes(self):
        with self._wt_script(merged=False), mock.patch.dict(os.environ, {"ATLAS_WT_GATE": "off"}):
            self.assertNotIn("q", self.ev()["failed"])

    def _team_patches(self, count: int):
        return (
            mock.patch.object(cg, "_inprocess_working_dispatches", return_value=count),
            mock.patch.object(cg, "_tmux_available", return_value=True),
        )

    def test_s_blocks_two_inprocess_workers_without_a_team(self):
        a, b = self._team_patches(2)
        with a, b:
            ev = self.ev()
        self.assertIn("s", ev["failed"])
        self.assertEqual(ev["team_inprocess"], 2)

    def test_s_passes_for_one_inprocess_worker(self):
        a, b = self._team_patches(1)
        with a, b:
            self.assertNotIn("s", self.ev()["failed"])

    def test_s_passes_when_a_team_record_exists(self):
        chan = _lead_channel(self.root, self.SESS, ("w-a",))
        _team_record(self.root, self.SESS, chan, ["w-a"])
        a, b = self._team_patches(3)
        with a, b:
            self.assertNotIn("s", self.ev()["failed"])

    def test_s_is_an_advisory_under_the_team_gate_switch(self):
        a, b = self._team_patches(2)
        with a, b, mock.patch.dict(os.environ, {"ATLAS_TEAM_GATE": "off"}):
            ev = self.ev()
        self.assertNotIn("s", ev["failed"])
        self.assertEqual(ev["team_advisory"], 2)

    def test_s_passes_without_tmux(self):
        with mock.patch.object(cg, "_inprocess_working_dispatches", return_value=2), mock.patch.object(
            cg, "_tmux_available", return_value=False
        ):
            self.assertNotIn("s", self.ev()["failed"])


class DocsFilesNeverHadTest(unittest.TestCase):
    """G4: (c)/(d)/(e) block only a repo that HAS the file (and left it empty); a repo that never had it
    gets an advisory."""

    SESS = "sess-docs"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        (self.root / "docs").mkdir()
        db = os.path.join(self.tmp, "atlas.db")
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        conn.close()
        p = mock.patch.dict(os.environ, {"ATLAS_DB": db, "ATLAS_HOOKSTATE_DIR": os.path.join(self.tmp, "hs")})
        p.start()
        self.addCleanup(p.stop)
        for target, val in (
            (cg, ("_run_written_paths", ["src/app.py"])),
            (cg, ("_shell_changed_code", [])),
            (cg, ("_run_started_at", None)),
            (cg.gate_rerun, ("valid_proof", None)),
            (cg.gate_rerun, ("crew_proof", None)),
        ):
            pp = mock.patch.object(target, val[0], return_value=val[1])
            pp.start()
            self.addCleanup(pp.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def ev(self):
        data = {"session_id": self.SESS, "cwd": self.tmp, "transcript_path": ""}
        with contextlib.redirect_stderr(io.StringIO()):
            return cg.evaluate(data, self.root)

    def test_absent_files_are_an_advisory_not_a_block(self):
        ev = self.ev()
        for letter in "cde":
            self.assertNotIn(letter, ev["failed"])
        self.assertEqual(ev["docs_advisory"], ["c", "d", "e"])

    def test_present_but_empty_files_still_block(self):
        (self.root / "docs" / "CHANGELOG.md").write_text("")
        (self.root / "docs" / "ROADMAP.md").write_text("")
        (self.root / "README.md").write_text("")
        ev = self.ev()
        for letter in "cde":
            self.assertIn(letter, ev["failed"])
        self.assertEqual(ev["docs_advisory"], [])

    def test_only_the_absent_file_is_advisory(self):
        (self.root / "docs" / "CHANGELOG.md").write_text("")
        ev = self.ev()
        self.assertIn("c", ev["failed"])
        self.assertNotIn("d", ev["failed"])
        self.assertEqual(ev["docs_advisory"], ["d", "e"])

    def test_populated_files_pass_with_no_advisory(self):
        (self.root / "docs" / "CHANGELOG.md").write_text("x\n")
        (self.root / "docs" / "ROADMAP.md").write_text("x\n")
        (self.root / "README.md").write_text("x\n")
        ev = self.ev()
        for letter in "cde":
            self.assertNotIn(letter, ev["failed"])
        self.assertEqual(ev["docs_advisory"], [])


class GateFaultVisibilityTest(unittest.TestCase):
    def test_unrecorded_fault_is_visible_in_the_gate_output(self):
        import io
        from unittest import mock

        sys.path.insert(
            0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
        )
        import atlas_db
        import completion_gate_core as core

        del core._GATE_FAULTS[:]
        self.addCleanup(lambda: core._GATE_FAULTS.clear())
        with mock.patch.object(
            atlas_db, "connect", side_effect=OSError("db locked")
        ), mock.patch("sys.stderr", io.StringIO()):
            core._record_gate_fault("todo board", ValueError("bad"), "s")
        notice = core._faults_notice()
        self.assertIn("todo board", notice)
        self.assertIn("not recorded", notice)
        self.assertIn("db locked", notice)


class DocsLettersTest(unittest.TestCase):
    def test_absent_file_is_advisory_present_empty_file_blocks(self):
        import completion_gate_core as core

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs").mkdir()
            self.assertEqual(core._docs_letters(Path(d), True), (True, True, True, ["c", "d", "e"]))
            _empty_docs(d)
            self.assertEqual(core._docs_letters(Path(d), True), (False, False, False, []))
            self.assertEqual(core._docs_letters(Path(d), False), (True, True, True, []))

if __name__ == "__main__":
    unittest.main()


class TestRunPairsAnImplementerTest(GateOrchestrationTest):
    """Law 5 used to accept only an atlas:verifier DISPATCH as pairing, which
    forced a second subagent onto every task no matter how small. Atlas's own
    doctrine is that a deterministic test beats a verifier agent. A `verified`
    findings.json entry stamped DURING this run now pairs an implementer exactly
    like a dispatch -- and one stamped before the run still does not."""

    def _write_findings(self, entries):
        path = os.path.join(self.tmp, ".atlas", ".run", "findings.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(entries, f)

    def _pass_result(self, transcript):
        """Append the passing tool_result of the transcript's id-less command: (b) credits a self-stamped
        row only for a command that ran AND passed, and names it exactly in the row's reproduction."""
        with open(transcript, "a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "type": "user",
                        "message": {
                            "content": [
                                {
                                    "type": "tool_result",
                                    "tool_use_id": "",
                                    "content": "5 passed in 0.1s",
                                }
                            ]
                        },
                    }
                )
                + "\n"
            )

    def _stamp(self, offset_seconds):
        """ISO-8601 UTC stamp offset from the run's start."""
        import datetime as _dt

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        started = atlas_db.run_started_at(c, rid)
        c.close()
        return _dt.datetime.fromtimestamp(
            started + offset_seconds, _dt.timezone.utc
        ).isoformat(timespec="seconds")

    def _exec_test_command(self):
        """Log a test-runner bash call inside the run window. A `verified`
        stamp only earns (g) credit when the run actually executed a test
        (self-attestation without an executed test is the hole that collapsed
        real verifier coverage to zero)."""
        import time as _time

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.insert_tool_call(
            c,
            "sess-orch",
            {
                "message_uuid": "msg-testrun",
                "ts": _time.time(),
                "tool_use_id": "toolu-testrun",
                "tool_name": "Bash",
                "kind": "bash",
                "is_error": 0,
                "input_summary": '{"command": "pytest -q"}',
            },
        )
        c.commit()
        c.close()

    def _exec_mcp_test_command(self, target, tool_name, server):
        """Log a test-runner command executed through an MCP shell tool
        (lean-ctx's ctx_shell or context-mode's ctx_execute/ctx_batch_execute)
        instead of the builtin Bash tool. This workspace's CLAUDE.md mandates
        those MCP tools for shell commands, so a run that ran pytest honestly
        through one of them must earn the same (g) credit a Bash call does."""
        import time as _time

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.insert_tool_call(
            c,
            "sess-orch",
            {
                "message_uuid": "msg-mcp-testrun",
                "ts": _time.time(),
                "tool_use_id": "toolu-mcp-testrun",
                "tool_name": tool_name,
                "kind": "mcp",
                "target": target,
                "server": server,
                "is_error": 0,
                "input_summary": '{"command": "pytest -q"}',
            },
        )
        c.commit()
        c.close()

    def test_one_implementer_plus_a_test_verified_finding_passes(self):
        """The simple-task path: one subagent, verification by test, no verifier
        dispatch, gate green."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._exec_test_command()
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                    "reproduction": "pytest -q",
                }
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_lean_ctx_shell_test_command_earns_credit(self):
        """A pytest run through lean-ctx's ctx_shell MCP tool (this
        workspace's mandated shell path) must earn (g) credit exactly like a
        Bash call -- not just tool_name='Bash' rows."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._exec_mcp_test_command(
            target="lean-ctx.ctx_shell",
            tool_name="mcp__lean-ctx__ctx_shell",
            server="lean-ctx",
        )
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_context_mode_ctx_execute_test_command_earns_credit(self):
        """Same as above for context-mode's ctx_execute MCP tool, the other
        shell path CLAUDE.md mandates over native Bash."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._exec_mcp_test_command(
            target="context-mode.ctx_execute",
            tool_name="mcp__plugin_context-mode_context-mode__ctx_execute",
            server="context-mode",
        )
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_transcript_only_test_command_earns_credit_before_ingest(self):
        """The Stop-hook ordering gap: `tool_calls` only gets rows from
        ingest_session.py, which hooks.json runs AFTER completion_gate.py at
        the same Stop event. A pytest run the main thread makes in the turn
        that triggers this Stop is therefore not yet in the DB -- only in the
        raw transcript. No _exec_test_command/_exec_mcp_test_command call
        here: the DB has zero matching tool_calls rows, so credit can only
        come from the transcript scan."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        transcript = os.path.join(self.tmp, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
            fh.write(
                json.dumps(
                    {
                        "type": "assistant",
                        "timestamp": self._stamp(1),
                        "message": {
                            "content": [
                                {
                                    "type": "tool_use",
                                    "name": "Bash",
                                    "input": {"command": "pytest -q"},
                                }
                            ]
                        },
                    }
                )
                + "\n"
            )
        self._pass_result(transcript)
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "lead",
                    "reproduction": "pytest -q",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate(
            {
                "session_id": "sess-orch",
                "cwd": self.tmp,
                "transcript_path": transcript,
            },
            self.env,
        )
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_transcript_mention_of_pytest_does_not_earn_credit(self):
        """`_TEST_RUNNER_RE` must anchor to an actual invocation, not any
        mention: `grep -n pytest .`, `ls pytest.ini`, `echo pytest` all
        contain the word without running anything. Matching on mere presence
        would reopen the exact self-attestation hole condition (g) exists to
        close (a run could "prove" testing by grepping for the word)."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        transcript = os.path.join(self.tmp, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
            fh.write(
                json.dumps(
                    {
                        "type": "assistant",
                        "timestamp": self._stamp(1),
                        "message": {
                            "content": [
                                {
                                    "type": "tool_use",
                                    "name": "Bash",
                                    "input": {"command": "grep -n pytest ."},
                                }
                            ]
                        },
                    }
                )
                + "\n"
            )
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate(
            {
                "session_id": "sess-orch",
                "cwd": self.tmp,
                "transcript_path": transcript,
            },
            self.env,
        )
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)

    def test_ctx_execute_multiline_code_earns_credit(self):
        """context-mode's ctx_execute wraps a multi-line script in a single
        `code` string. After JSON-encoding (both `input_summary` and the
        transcript-scan's `json.dumps`), an embedded newline before `pytest`
        appears as the literal two characters `\\n`, not a real newline byte
        -- the anchor must recognize that escaped form too, or an honest
        multi-line ctx_execute test run earns no credit."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        # No _exec_mcp_test_command call here: that helper writes an
        # unrelated single-line "pytest -q" row that would satisfy (g) on
        # its own regardless of this fix, making the test vacuous. Only the
        # multi-line row below is inserted, isolating the behavior tested.
        import time as _time

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.insert_tool_call(
            c,
            "sess-orch",
            {
                "message_uuid": "msg-ctx-multiline",
                "ts": _time.time(),
                "tool_use_id": "toolu-ctx-multiline",
                "tool_name": "mcp__plugin_context-mode_context-mode__ctx_execute",
                "kind": "mcp",
                "target": "context-mode.ctx_execute",
                "server": "context-mode",
                "is_error": 0,
                "input_summary": json.dumps({"code": "cd plugins/atlas\npytest -q"}),
            },
        )
        c.commit()
        c.close()
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_cd_and_python3_dash_m_pytest_earns_credit(self):
        """The most common real shape in this repo's own sessions:
        `cd plugins/atlas && python3 -m pytest scripts/ hooks/ -q`. Explicit
        regression so anchoring the regex can never silently zero out this
        specific, extremely common form."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        transcript = os.path.join(self.tmp, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
            fh.write(
                json.dumps(
                    {
                        "type": "assistant",
                        "timestamp": self._stamp(1),
                        "message": {
                            "content": [
                                {
                                    "type": "tool_use",
                                    "name": "Bash",
                                    "input": {
                                        "command": (
                                            "cd plugins/atlas && "
                                            "python3 -m pytest scripts/ hooks/ -q"
                                        )
                                    },
                                }
                            ]
                        },
                    }
                )
                + "\n"
            )
        self._pass_result(transcript)
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "lead",
                    "reproduction": "python3 -m pytest scripts/ hooks/ -q",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate(
            {
                "session_id": "sess-orch",
                "cwd": self.tmp,
                "transcript_path": transcript,
            },
            self.env,
        )
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_undated_transcript_record_earns_no_credit(self):
        """A transcript record with no `timestamp` cannot be proven to belong
        to this run -- same "undated" rule `_test_verified_this_run` already
        applies to findings.json stamps. Regression for the strict (fail-
        closed, not fail-open) undated-record handling in
        `_transcript_test_commands`."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        transcript = os.path.join(self.tmp, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
            fh.write(
                json.dumps(
                    {
                        "type": "assistant",
                        "message": {
                            "content": [
                                {
                                    "type": "tool_use",
                                    "name": "Bash",
                                    "input": {"command": "pytest -q"},
                                }
                            ]
                        },
                    }
                )
                + "\n"
            )
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate(
            {
                "session_id": "sess-orch",
                "cwd": self.tmp,
                "transcript_path": transcript,
            },
            self.env,
        )
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)

    def test_stamp_without_executed_test_earns_no_credit(self):
        """A `verified` stamp written by the run itself, with no test-runner
        command executed during the run, is self-attestation: it must not
        pair an implementer."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)

    def test_credit_is_scoped_to_the_run_window(self):
        """A verified row inherited from an earlier session proves nothing about
        the code THIS run shipped. It satisfies (b) but must not pair (g)."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._write_findings(
            [
                {
                    "id": "OLD",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(-86400),
                }
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)

    def test_undated_verified_entry_earns_no_credit(self):
        """No verified_at means it cannot be proven to belong to this run."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._write_findings(
            [{"id": "S1", "status": "verified", "verified_by": "atlas:verifier"}]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)

    def test_credit_does_not_cover_more_implementers_than_it_earned(self):
        """Three implementers, one executed-test-verified finding -> still 2 unpaired."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=3, verifiers=0)
        self._exec_test_command()
        self._write_findings(
            [
                {
                    "id": "S1",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(1),
                }
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn("2 implementer", r.stdout)

    def test_non_verified_status_earns_no_credit(self):
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._write_findings(
            [
                {
                    "id": "S0",
                    "status": "verified",
                    "verified_by": "atlas:verifier",
                    "verified_at": self._stamp(-86400),
                },
                {
                    "id": "S1",
                    "status": "needs-evidence",
                    "verified_at": self._stamp(1),
                },
            ]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn("implementer dispatch(es) shipped code", r.stdout)

    def test_one_implementer_plus_a_test_run_without_a_verdict_still_blocks(self):
        """ATLAS_MODE unset (default): an executed test run pairs nothing by
        itself -- the findings entry must also be status 'verified'. This is
        the strictness the solo fast path relaxes (see
        SoloModeVerifierCoverageTest)."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        self._exec_test_command()
        self._write_findings(
            [{"id": "S1", "status": "needs-evidence", "verified_at": self._stamp(1)}]
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("(g)", r.stdout)


class SoloModeVerifierCoverageTest(GateOrchestrationTest):
    """ATLAS_MODE=solo fast path for (g): a real test-runner command executed
    during this run pairs one unpaired implementer even with no stamped
    findings entry. Not a blanket exemption: with no executed test (or a stamp
    whose run never executed a test) the gate still blocks, and one test run
    covers exactly one implementer. Standalone fixture (not a subclass of
    TestRunPairsAnImplementerTest) because those tests assert NON-solo
    strictness and must not re-run under solo."""

    def setUp(self):
        super().setUp()
        self.env["ATLAS_MODE"] = "solo"

    def _write_findings(self, entries):
        path = os.path.join(self.tmp, ".atlas", ".run", "findings.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(entries, f)

    def _exec_test_command(self):
        """Log a test-runner bash call inside the run window."""
        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.insert_tool_call(
            c,
            "sess-orch",
            {
                "message_uuid": "msg-testrun",
                "ts": time.time(),
                "tool_use_id": "toolu-testrun",
                "tool_name": "Bash",
                "kind": "bash",
                "is_error": 0,
                "input_summary": '{"command": "pytest -q"}',
            },
        )
        c.commit()
        c.close()

    def test_solo_test_run_covers_the_second_unpaired_implementer(self):
        """Solo: two implementers, one verified stamp, one executed test run
        -> the test run itself pairs the second implementer, gate silent.
        (Without solo the same fixture blocks: the stamp covers only one.)"""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=2, verifiers=0)
        self._exec_test_command()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_solo_without_a_test_run_still_blocks(self):
        """Non-test evidence still flags in solo mode: a verified stamp with
        no executed test behind it pairs nothing."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=1, verifiers=0)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("(g)", r.stdout)

    def test_solo_test_run_covers_only_one_implementer(self):
        """The solo credit is one independent check: three unpaired
        implementers still leave one uncovered after one pytest run."""
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=3, verifiers=0)
        self._exec_test_command()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("(g)", r.stdout)
        self.assertIn("1 implementer", r.stdout)

    def test_env_unset_keeps_g_strict(self):
        """ATLAS_MODE unset: the same two-implementer fixture that solo
        passes silently still blocks -- solo is opt-in only."""
        self.env.pop("ATLAS_MODE", None)
        self._commit_and_make_mixed_diff()
        self._log_dispatches(implementers=2, verifiers=0)
        self._exec_test_command()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("(g)", r.stdout)


class TodoBoardDrainTest(GateConditionIJTest):
    """(i) beyond the transcript: the durable board and the LEDGER line.

    Signals, first to report open items wins: transcript TodoWrite, the
    .atlas/.run/todos.json board todo_capture mirrors (or the orchestrator CLI
    writes in auto mode), then the `LEDGER | n/m` line when the board has no
    items for this session.
    """

    def _seed_board(self, todos, session_id="sess-orch"):
        atlas_todo.mirror(self.tmp, todos, session_id)

    def test_open_board_items_block(self):
        self._satisfy_everything_else()
        self._seed_board([{"content": "wire the gate", "status": "in_progress"}])
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("todo item(s) still open", r.stdout)

    def test_drained_board_passes(self):
        self._satisfy_everything_else()
        self._seed_board([{"content": "wire the gate", "status": "completed"}])
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_manual_items_never_block(self):
        """Only this session's non-manual items count on the shared board."""
        self._satisfy_everything_else()
        atlas_todo.add(self.tmp, "human note")
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_other_session_items_never_block(self):
        """Only this session's non-manual items count on the shared board."""
        self._satisfy_everything_else()
        self._seed_board(
            [{"content": "other run", "status": "pending"}], session_id="sess-other"
        )
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_board_beats_ledger_when_board_reports_open(self):
        """The board is consulted before the LEDGER: open board items block
        even when the last LEDGER line says 3/3 done."""
        self._satisfy_everything_else()
        self._seed_board([{"content": "wire the gate", "status": "pending"}])
        t = os.path.join(self.tmp, "t.jsonl")
        with open(t, "w", encoding="utf-8") as fh:
            fh.write("LEDGER | 3/3 | now: done | left: nothing\n")
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertIn('"decision": "block"', r.stdout)

    def test_ledger_line_blocks_until_complete(self):
        """No board items for this session -> the orchestrator's LEDGER line is
        the only drain signal (auto mode without CLI writes)."""
        self._satisfy_everything_else()
        t = os.path.join(self.tmp, "t.jsonl")
        with open(t, "w", encoding="utf-8") as fh:
            fh.write("ATLAS | implement | shipping\n")
            fh.write("LEDGER | 1/3 | now: wire the gate | left: docs, tests\n")
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertIn('"decision": "block"', r.stdout)
        with open(t, "w", encoding="utf-8") as fh:
            fh.write("LEDGER | 3/3 | now: handoff | left: nothing\n")
        r2 = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertNotIn('"decision": "block"', r2.stdout)

    def _style_attachment_transcript(self, extra=()):
        """A transcript whose only LEDGER text is the output style's quoted
        example, stored as Claude Code stores it: an attachment entry."""
        t = os.path.join(self.tmp, "t.jsonl")
        style = {
            "type": "attachment",
            "attachment": {
                "type": "output_style_instructions",
                "content": "fallback:\n\n    LEDGER | 3/5 | now: wire the gate | left: contract test, docs\n",
            },
        }
        with open(t, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(style) + "\n")
            for entry in extra:
                fh.write(json.dumps(entry) + "\n")
        return t

    def test_style_example_ledger_is_not_open_work(self):
        """The output style's example `LEDGER | 3/5` is not the orchestrator's
        ledger: a drained board must pass (live run 2026-11-10 showed 2
        phantom open todos on the gates view)."""
        self._satisfy_everything_else()
        self._seed_board([{"content": "wire the gate", "status": "completed"}])
        t = self._style_attachment_transcript()
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertNotIn("todo item(s) still open", r.stdout)

    def test_assistant_ledger_still_counts_in_json_transcript(self):
        """A LEDGER line the assistant wrote in a JSON transcript is read."""
        self._satisfy_everything_else()
        said = {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "type": "text",
                        "text": "ATLAS | implement | x\nLEDGER | 1/3 | now: a | left: b",
                    },
                ],
            },
        }
        t = self._style_attachment_transcript([said])
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertIn("(i) 2 todo item(s) still open", r.stdout)

    def test_style_example_ledger_is_not_a_plan(self):
        """(k): the quoted example proves no plan was made."""
        self._satisfy_everything_else()
        atlas_todo.mirror(self.tmp, [], "sess-orch")
        t = self._style_attachment_transcript()
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertIn("(k) no plan; write the todo list now", r.stdout)

    def test_board_replan_blocks_after_drained_todowrite(self):
        """A CLI re-plan on the board after a drained TodoWrite is open work:
        the board is consulted even when the transcript shows a drained list."""
        self._satisfy_everything_else()
        t = _todo_transcript(
            os.path.join(self.tmp, "t.jsonl"),
            [{"content": "ship it", "status": "completed"}],
        )
        self._seed_board([{"content": "follow-up", "status": "pending"}])
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertIn('"decision": "block"', r.stdout)


class GatePlanMandateTest(GateConditionIJTest):
    """(k): a code-shipping run must have committed to a plan somewhere.

    (i) only enforces DRAINING a list, and an absent list has zero open items,
    so before (k) a run that never planned anything satisfied both trivially.
    That is the gap that let orchestration runs ship with no todo state at all.
    """

    def _clear_plan(self):
        """Remove the plan _satisfy_everything_else seeds, so these tests see
        a run that genuinely never made a list."""
        atlas_todo.mirror(self.tmp, [], "sess-orch")

    def test_no_plan_on_any_surface_blocks(self):
        self._satisfy_everything_else()
        self._clear_plan()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("(k) no plan; write the todo list now", r.stdout)

    def test_drained_board_plan_satisfies_k(self):
        """A fully completed list still proves a plan existed."""
        self._satisfy_everything_else()  # seeds one already-completed item
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn("(k) No plan", r.stdout)

    def test_transcript_todowrite_satisfies_k(self):
        self._satisfy_everything_else()
        self._clear_plan()
        t = _todo_transcript(
            os.path.join(self.tmp, "t.jsonl"),
            [{"content": "ship it", "status": "completed"}],
        )
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_drained_ledger_line_satisfies_k(self):
        """Presence, not arithmetic: `3/3` reports zero open items but still
        proves a plan existed, so (k) reads the line's presence rather than
        going through _ledger_open_todos."""
        self._satisfy_everything_else()
        self._clear_plan()
        t = os.path.join(self.tmp, "t.jsonl")
        with open(t, "w", encoding="utf-8") as fh:
            fh.write("LEDGER | 3/3 | now: handoff | left: nothing\n")
        r = _run_gate(
            {"session_id": "sess-orch", "cwd": self.tmp, "transcript_path": t}, self.env
        )
        self.assertNotIn('"decision": "block"', r.stdout)

    def test_manual_notes_are_not_a_plan(self):
        """Manual board items are a human's notes, not the orchestrator's plan
        -- the same rule (i) applies when counting open items."""
        self._satisfy_everything_else()
        self._clear_plan()
        atlas_todo.add(self.tmp, "human note")
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn("(k) no plan; write the todo list now", r.stdout)

    def test_run_that_shipped_no_code_needs_no_plan(self):
        """(k) is scoped to code-shipping runs: demanding a plan for a
        read-only answer is the busywork this gate exists to avoid."""
        os.makedirs(os.path.join(self.tmp, ".atlas", "evidence"), exist_ok=True)
        with open(os.path.join(self.tmp, ".atlas", "evidence", "e.md"), "w") as fh:
            fh.write("read-only audit")
        os.makedirs(os.path.join(self.tmp, ".atlas", ".run"), exist_ok=True)
        with open(os.path.join(self.tmp, ".atlas", ".run", "findings.json"), "w") as fh:
            json.dump(
                [
                    {
                        "id": "S1",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                        "verified_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                fh,
            )
        for name in ("CHANGELOG.md", "ROADMAP.md"):
            with open(os.path.join(self.tmp, "docs", name), "w") as fh:
                fh.write(f"# {name}\ncontent\n")
        with open(os.path.join(self.tmp, "README.md"), "w") as fh:
            fh.write("# readme\n")
        self._log_run_read("src/app.py")  # the recorder was working this run
        self._log_run_write("docs/CHANGELOG.md")  # ...and recorded docs only
        self._clear_plan()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn('"decision": "block"', r.stdout)


class GateDocsNamingTest(GateConditionIJTest):
    """(l) end-to-end: a dated record this run touched must be date-first.

    Uses an untracked file in a bare `git init` -- `ls-files --others` needs no
    commit, which is also how the linter sees a brand-new plan.
    """

    def _git_init(self):
        subprocess.run(["git", "init", "-q", self.tmp], check=True, capture_output=True)

    def _write_plan(self, name):
        plans = os.path.join(self.tmp, "docs", "plans")
        os.makedirs(plans, exist_ok=True)
        with open(os.path.join(plans, name), "w", encoding="utf-8") as fh:
            fh.write("# plan\n")

    def test_misnamed_plan_blocks_with_condition_l(self):
        self._satisfy_everything_else()
        self._git_init()
        self._write_plan("00-MASTER-plan.md")
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn("(l)", r.stdout)
        self.assertIn("00-MASTER-plan.md", r.stdout)

    def test_trailing_date_plan_blocks_with_condition_l(self):
        """The reported failure mode: a date that is present but not first."""
        self._satisfy_everything_else()
        self._git_init()
        self._write_plan("packer-consolidation-2026-09-15.md")
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertIn("(l)", r.stdout)
        self.assertIn("packer-consolidation-2026-09-15.md", r.stdout)
        self.assertIn("<YYYY-MM-DD>_<slug>", r.stdout)

    def test_date_first_plan_does_not_trip_l(self):
        self._satisfy_everything_else()
        self._git_init()
        self._write_plan("2026-09-15_packer-consolidation.md")
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)
        self.assertNotIn("(l)", r.stdout)


class InFlightDispatchHelperTest(unittest.TestCase):
    """Defect 1: the gate must not fire once per Stop while 1-7 implementer
    subagents are still running in the background. Per the hooks docs (Stop
    input `background_tasks`), each entry carries `type` and `status`; an
    empty/absent list means nothing is in flight."""

    def test_no_background_tasks_field_does_not_suppress(self):
        self.assertFalse(completion_gate._has_in_flight_dispatch({}))

    def test_empty_background_tasks_does_not_suppress(self):
        self.assertFalse(
            completion_gate._has_in_flight_dispatch({"background_tasks": []})
        )

    def test_running_subagent_suppresses(self):
        self.assertTrue(
            completion_gate._has_in_flight_dispatch(
                {
                    "background_tasks": [
                        {"id": "1", "type": "subagent", "status": "running"}
                    ]
                }
            )
        )

    def test_running_workflow_and_teammate_suppress(self):
        for task_type in ("workflow", "teammate", "WORKFLOW", "Subagent"):
            self.assertTrue(
                completion_gate._has_in_flight_dispatch(
                    {
                        "background_tasks": [
                            {"id": "1", "type": task_type, "status": "in_progress"}
                        ]
                    }
                ),
                task_type,
            )

    def test_completed_subagent_does_not_suppress(self):
        for status in (
            "completed",
            "failed",
            "killed",
            "cancelled",
            "stopped",
            "COMPLETED",
        ):
            self.assertFalse(
                completion_gate._has_in_flight_dispatch(
                    {
                        "background_tasks": [
                            {"id": "1", "type": "subagent", "status": status}
                        ]
                    }
                ),
                status,
            )

    def test_malformed_background_tasks_does_not_suppress(self):
        self.assertFalse(
            completion_gate._has_in_flight_dispatch({"background_tasks": "not a list"})
        )
        self.assertFalse(
            completion_gate._has_in_flight_dispatch({"background_tasks": [None, 5]})
        )

    def test_mixed_list_one_running_subagent_among_completed_suppresses(self):
        self.assertTrue(
            completion_gate._has_in_flight_dispatch(
                {
                    "background_tasks": [
                        {"id": "1", "type": "subagent", "status": "completed"},
                        {"id": "2", "type": "subagent", "status": "running"},
                        {"id": "3", "type": "shell", "status": "running"},
                    ]
                }
            )
        )


class BackgroundJobStopTest(unittest.TestCase):
    """A lead waiting on a running `shell` or `monitor` job is not forced into
    another reply, unless that reply claims `done`."""

    setUp = GateOrchestrationTest.setUp
    _log_run_write = GateOrchestrationTest._log_run_write

    def _stop(self, text, job):
        self._log_run_write("src/app.py")  # shipped code, nothing proven
        payload = {"session_id": "sess-orch", "cwd": self.tmp}
        payload["last_assistant_message"] = text
        payload["background_tasks"] = [{"id": "1", "type": job, "status": "running"}]
        return _run_gate(payload, self.env).stdout

    def _check(self, job):
        for header in (
            "ATLAS | \U0001f527 implement | waiting",
            "ATLAS | ✅ verify | waiting",
        ):
            self.assertEqual(self._stop(header, job).strip(), "", header)
        for text in ("ATLAS | \U0001f3c1 done | shipped", "waiting on the job"):
            self.assertIn('"decision": "block"', self._stop(text, job), text)

    def test_running_shell_holds_the_gate_until_done(self):
        self._check("shell")

    def test_running_monitor_holds_the_gate_until_done(self):
        self._check("monitor")


class InFlightTmuxTeamTest(unittest.TestCase):
    """A tmux team launched by this session with a running member is work in
    flight (its members are not in the Stop payload's `background_tasks`)."""

    SID = "sess-team-1"

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.teams = Path(self.root) / ".atlas" / ".run" / "teams"
        self.teams.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.root, True)
        self.created = time.time() - 60

    def _team(self, tid="t111111", session=None, created=None, members=("w-1", "w-2")):
        rec = {
            "team_id": tid,
            "transport": "tmux",
            "created": self.created if created is None else created,
            "source": {"session": session or self.SID},
            "members": [{"name": m} for m in members],
        }
        (self.teams / f"{tid}.json").write_text(json.dumps(rec), encoding="utf-8")

    def _exit(self, name):
        atlas_todo.note(self.root, name, "exit 0")

    def _flight(self, tmux_rc=0):
        import atlas_mux

        res = subprocess.CompletedProcess([], tmux_rc, "", "")
        with mock.patch.object(atlas_mux, "_tmux", return_value=res):
            return completion_gate._has_in_flight_dispatch(
                {"session_id": self.SID}, self.root
            )

    def test_running_team_of_this_session_is_in_flight(self):
        self._team()
        self._exit("w-1")  # w-2 still running
        self.assertTrue(self._flight())

    def test_all_exited_team_is_not_in_flight(self):
        self._team()
        self._exit("w-1")
        self._exit("w-2")
        self.assertFalse(self._flight())

    def test_other_session_team_is_not_in_flight(self):
        self._team(session="sess-other")
        self.assertFalse(self._flight())

    def test_stale_record_is_not_in_flight(self):
        self._team(created=time.time() - completion_gate.TEAM_IN_FLIGHT_MAX_AGE_S - 60)
        self.assertFalse(self._flight())

    def test_gone_tmux_session_is_not_in_flight(self):
        self._team()
        self.assertFalse(self._flight(tmux_rc=1))

    def test_missing_record_is_not_in_flight(self):
        self.assertFalse(self._flight())

    def test_unreadable_record_is_not_in_flight(self):
        (self.teams / "t222222.json").write_text("{not json", encoding="utf-8")
        self.assertFalse(self._flight())


class UnwatchedTeamTest(InFlightTmuxTeamTest):
    """(w) A running tmux team with no live `atlas_mux wait` process blocks the Stop:
    a member's exit wakes no one. Inherits the team-record fixtures."""

    def _waiter(self, text, tid="t111111"):
        (self.teams / f"{tid}.waiter").write_text(text, encoding="utf-8")

    def _unwatched(self):
        import atlas_mux

        res = subprocess.CompletedProcess([], 0, "", "")
        with mock.patch.object(atlas_mux, "_tmux", return_value=res):
            return completion_gate._unwatched_teams(self.root, self.SID)

    def test_running_team_without_waiter_is_unwatched(self):
        self._team()
        self.assertEqual(self._unwatched(), ["t111111"])

    def test_live_waiter_pid_means_watched(self):
        self._team()
        self._waiter(str(os.getpid()))
        self.assertEqual(self._unwatched(), [])

    def test_dead_waiter_pid_is_unwatched(self):
        self._team()
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self._waiter(str(p.pid))
        self.assertEqual(self._unwatched(), ["t111111"])

    def test_garbage_waiter_is_unwatched(self):
        self._team()
        self._waiter("not-a-pid")
        self.assertEqual(self._unwatched(), ["t111111"])

    def test_finished_team_is_not_reported(self):
        self._team()
        self._exit("w-1")
        self._exit("w-2")
        self.assertEqual(self._unwatched(), [])


class UnwatchedTeamStopTest(GateOrchestrationTest):
    """End-to-end Stop run. The gate is a subprocess, so a fake `tmux` on PATH (exit 0)
    stands in for the live `atlas-<id>` session."""

    TID = "t333333"

    def _seed_team(self):
        # per test, not in setUp: the inherited GateOrchestrationTest cases must not see a running team
        bindir = os.path.join(self.tmp, "fakebin")
        os.makedirs(bindir)
        fake = os.path.join(bindir, "tmux")
        Path(fake).write_text("#!/bin/sh\nexit 0\n")
        os.chmod(fake, 0o755)
        self.env["PATH"] = bindir + os.pathsep + self.env.get("PATH", "")
        self.teams = Path(self.tmp) / ".atlas" / ".run" / "teams"
        self.teams.mkdir(parents=True)
        rec = {
            "team_id": self.TID,
            "transport": "tmux",
            "created": time.time() - 60,
            "source": {"session": "sess-orch"},
            "members": [{"name": "w-1"}],
        }
        (self.teams / f"{self.TID}.json").write_text(json.dumps(rec), encoding="utf-8")

    def _stop(self):
        return _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)

    def test_unwatched_running_team_blocks_with_wait_command(self):
        self._seed_team()
        r = self._stop()
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn(f"wait --team {self.TID}", r.stdout)
        self.assertIn("--max-s 120", r.stdout)
        self.assertIn("foreground", r.stdout)

    def test_two_unwatched_teams_get_one_wait_each_not_a_chain(self):
        # 2026-11-25: `wait A ; wait B` in one Monitor left B unwatched, so the next Stop was refused again for B
        self._seed_team()
        rec = json.loads((self.teams / f"{self.TID}.json").read_text())
        rec["team_id"] = "t444444"
        (self.teams / "t444444.json").write_text(json.dumps(rec), encoding="utf-8")
        reason = json.loads(self._stop().stdout)["reason"]
        self.assertIn("one call per team", reason)
        self.assertIn("(1) python3", reason)
        self.assertIn("(2) python3", reason)
        self.assertNotIn("570 ; python3", reason)

    def test_watched_running_team_has_no_w_block(self):
        self._seed_team()
        (self.teams / f"{self.TID}.waiter").write_text(str(os.getpid()))
        r = self._stop()
        self.assertNotIn("wait --team", r.stdout)
        self.assertNotIn("nothing will wake you", r.stdout)


class InFlightDispatchOrchestrationTest(GateOrchestrationTest):
    """End-to-end: an orchestrating session with everything else missing must
    still pass silently while a dispatched subagent is in flight."""

    def test_gate_stays_silent_while_subagent_runs(self):
        r = _run_gate(
            {
                "session_id": "sess-orch",
                "cwd": self.tmp,
                "background_tasks": [
                    {"id": "1", "type": "subagent", "status": "running"}
                ],
            },
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_gate_blocks_once_subagent_completes(self):
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        r = _run_gate(
            {
                "session_id": "sess-orch",
                "cwd": self.tmp,
                "background_tasks": [
                    {"id": "1", "type": "subagent", "status": "completed"}
                ],
            },
            self.env,
        )
        self.assertIn('"decision": "block"', r.stdout)


class DoneHeaderClaimTest(GateOrchestrationTest):
    """(r) A reply headed `done` while a dispatched agent runs or a todo is
    open contradicts the status header's own phase. Keyed on the claim, so a
    non-`done` header keeps the old in-flight silence."""

    DONE = "ATLAS | \U0001f3c1 done | shipped"
    VERIFY = "ATLAS | ✅ verify | waiting on agents"
    RUNNING = [{"id": "1", "type": "subagent", "status": "running"}]

    def _stop(self, text, env=None, **extra):
        payload = {"session_id": "sess-orch", "cwd": self.tmp}
        payload["last_assistant_message"] = text
        payload.update(extra)
        return _run_gate(payload, env or self.env)

    def _open_todo_transcript(self):
        return _todo_transcript(
            os.path.join(self.tmp, "t.jsonl"),
            [{"content": "ship it", "status": "in_progress"}],
        )

    def test_done_header_with_running_subagent_blocks(self):
        r = self._stop(self.DONE, background_tasks=self.RUNNING)
        self.assertIn('"decision": "block"', r.stdout)
        reason = json.loads(r.stdout)["reason"]
        self.assertIn("(r)", reason)
        self.assertIn("1 running agent", reason)

    def test_done_header_with_open_todo_and_no_code_change_blocks(self):
        r = self._stop(self.DONE, transcript_path=self._open_todo_transcript())
        self.assertIn('"decision": "block"', r.stdout)
        reason = json.loads(r.stdout)["reason"]
        self.assertIn("(r)", reason)
        self.assertIn("1 open todo", reason)

    def _why(self):
        path = os.path.join(self.tmp, ".atlas", ".run", "stop-verdict.json")
        with open(path) as f:
            return json.load(f)["sessions"]["sess-orch"].get("why")

    def test_done_claim_records_a_plain_reason_in_the_verdict(self):
        # critique 9: the band said `stop: r`; the record now carries what Stop said, in words
        os.makedirs(os.path.join(self.tmp, ".atlas", ".run"), exist_ok=True)
        self._stop(self.DONE, transcript_path=self._open_todo_transcript())
        self.assertEqual(self._why(), ["1 todo open"])

    def test_done_claim_with_running_agents_and_todos_records_both(self):
        os.makedirs(os.path.join(self.tmp, ".atlas", ".run"), exist_ok=True)
        self._stop(
            self.DONE,
            background_tasks=self.RUNNING,
            transcript_path=self._open_todo_transcript(),
        )
        self.assertEqual(self._why(), ["1 agent running", "1 todo open"])

    def _board_with_open_dispatch_row(self):
        # critique 19 (stoprun-150-232567af-1 f0125:17 vs :37): the only open row is a dispatch
        # row (T2 read ghost.py) while the plan reads 5/5; Stop said "1 open todo item(s)".
        os.makedirs(os.path.join(self.tmp, ".atlas", ".run"), exist_ok=True)
        atlas_todo.add(
            self.tmp,
            "plan step",
            session_id="sess-orch",
            origin="session",
            status="completed",
        )
        atlas_todo.add(
            self.tmp,
            "read ghost.py",
            owner="ghost-explorer",
            origin="dispatch",
            session_id="sess-orch",
        )

    def test_done_header_names_an_open_dispatch_row_not_a_todo_item(self):
        self._board_with_open_dispatch_row()
        reason = json.loads(self._stop(self.DONE).stdout)["reason"]
        self.assertIn("1 open dispatch row", reason)
        self.assertNotIn("open todo item", reason)
        self.assertEqual(self._why(), ["1 dispatch row open"])

    def test_done_header_counts_dispatch_rows_and_plan_items_apart(self):
        self._board_with_open_dispatch_row()
        atlas_todo.add(
            self.tmp, "second step", session_id="sess-orch", origin="session"
        )
        reason = json.loads(self._stop(self.DONE).stdout)["reason"]
        self.assertIn("1 open dispatch row and 1 open todo item", reason)

    def test_verify_header_with_running_subagent_stays_silent(self):
        r = self._stop(self.VERIFY, background_tasks=self.RUNNING)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_verify_header_with_open_todo_and_no_code_change_stays_silent(self):
        r = self._stop(self.VERIFY, transcript_path=self._open_todo_transcript())
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_done_header_with_nothing_open_passes(self):
        r = self._stop(self.DONE)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_done_header_with_running_shell_only_passes(self):
        shell = [{"id": "2", "type": "shell", "status": "running"}]
        r = self._stop(self.DONE, background_tasks=shell)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_sidechain_payload_is_skipped(self):
        r = self._stop(
            self.DONE,
            background_tasks=self.RUNNING,
            transcript_path="/session/subagents/agent-1.jsonl",
        )
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_stop_hook_active_continuation_still_blocks(self):
        r = self._stop(self.DONE, background_tasks=self.RUNNING, stop_hook_active=True)
        self.assertIn('"decision": "block"', r.stdout)

    def test_kill_switch_allows(self):
        env = dict(self.env, ATLAS_GATE_DONE="off")
        r = self._stop(self.DONE, env=env, background_tasks=self.RUNNING)
        self.assertEqual(r.stdout.strip(), "", r.stdout)


class AtlasFindingHintTest(unittest.TestCase):
    """Defect 2: the (b)/(g) block-reason hints tell the orchestrator to run
    atlas_finding.py without --title, which argparse rejects outright
    ("the following arguments are required: --title"). Every flag the hint
    names must actually be accepted by the real parser."""

    def _finding_script(self):
        return os.path.join(
            os.path.dirname(__file__), "..", "scripts", "atlas_finding.py"
        )

    def test_help_lists_title_as_required(self):
        out = subprocess.run(
            [sys.executable, self._finding_script(), "--help"],
            capture_output=True,
            text=True,
        ).stdout
        self.assertIn("--title", out)
        self.assertIn("--id", out)
        self.assertIn("--status", out)

    def test_missing_title_is_rejected(self):
        r = subprocess.run(
            [
                sys.executable,
                self._finding_script(),
                "--id",
                "S1",
                "--status",
                "verified",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--title", r.stderr)

    def test_condition_b_hint_names_title_flag(self):
        reason = _reason(False, True, False)
        self.assertIn("--title", reason)

    def test_condition_g_hint_names_title_flag(self):
        reason = _reason(False, False, False, unverified=1)
        self.assertIn("--title", reason)


class TestRunnerRegexUnittestTest(unittest.TestCase):
    """Defect 3: `_TEST_RUNNER_RE` did not recognize `python -m unittest`,
    the test runner this repo's own suites actually use (stdlib unittest,
    not pytest)."""

    def test_python3_dash_m_unittest_discover_matches(self):
        self.assertTrue(
            completion_gate._TEST_RUNNER_RE.search(
                "python3 -m unittest discover -s plugins/atlas/hooks"
            )
        )

    def test_cd_and_python3_dash_m_unittest_matches(self):
        self.assertTrue(
            completion_gate._TEST_RUNNER_RE.search(
                "cd plugins/atlas && python3 -m unittest discover -s hooks"
            )
        )

    def test_quoted_prose_mention_does_not_match(self):
        """Mirrors the existing pytest negative test: the anchor group only
        matches at a command position (start of string, after a shell
        separator, or inside a `"command"`/`"code"` JSON value) -- never
        inside an unrelated JSON string value."""
        blob = json.dumps({"text": "we use python -m unittest here"})
        self.assertIsNone(completion_gate._TEST_RUNNER_RE.search(blob))

    def test_command_key_with_unittest_matches(self):
        blob = json.dumps({"command": "python3 -m unittest discover -s ."})
        self.assertIsNotNone(completion_gate._TEST_RUNNER_RE.search(blob))


class DelegationMandateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs").mkdir()
        self.env = dict(
            os.environ,
            ATLAS_DB=str(self.root / "atlas.db"),
            ATLAS_HOOKSTATE_DIR=str(self.root / "hookstate"),
        )
        self.conn = atlas_db.connect(self.env["ATLAS_DB"])
        self.addCleanup(self.conn.close)
        atlas_db.init(self.conn)
        pid = atlas_db.register_project(self.conn, str(self.root))
        self.rid = atlas_db.start_run(self.conn, pid, "mandate")

    def write(self, path="src/app.py", context="main"):
        # F2: the gate re-verifies target existence at block time, so a logged
        # write must correspond to a real file on disk for (m) to fire.
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
        atlas_db.log_event(self.conn, self.rid, "Write", context, 1, path)

    def gate(self, **extra):
        return _run_gate(
            dict(session_id="mandate", cwd=str(self.root), **extra), self.env
        ).stdout

    def test_unarmed_code_write_blocks_and_dispatch_clears_m(self):
        self.write()
        self.assertIn("(m) Unchecked change", self.gate())
        atlas_db.log_event(self.conn, self.rid, "Task", "main", 0)
        self.assertEqual(self.gate(), "")

    def test_unflagged_m_continuation_chain_ends_at_the_loop_cap(self):
        """An unflagged run's (m) is re-checked on the stop_hook_active
        continuation and ends at ATLAS_GATE_BLOCK_LOOP like every letter."""
        self.write()
        self.assertIn("(m) Unchecked change", self.gate())
        for _ in range(2):  # BLOCK_LOOP_LIMIT default is 3
            self.assertIn("(m) Unchecked change", self.gate(stop_hook_active=True))
        doc = json.loads(self.gate(stop_hook_active=True))
        self.assertNotIn("decision", doc)
        self.assertIn("gave up", doc["systemMessage"])

    def test_m_names_each_file_once(self):
        """The same file logged relative (events) and absolute (tool_calls),
        and edited twice, is one file in the (m) clause."""
        self.write()
        self.write()
        self.conn.execute(
            "INSERT INTO tool_calls(session_id,ts,tool_name,is_sidechain,input_summary) VALUES(?,?,?,0,?)",
            (
                "mandate",
                datetime.now(timezone.utc).timestamp(),
                "Edit",
                json.dumps({"file_path": str(self.root / "src" / "app.py")}),
            ),
        )
        self.conn.commit()
        reason = json.loads(self.gate())["reason"]
        self.assertIn("(m) Unchecked change", reason)
        self.assertEqual(reason.count("app.py"), 1, reason)

    def test_dispatch_table_and_tool_call_dispatch_clear_m(self):
        self.write()
        atlas_db.log_dispatch(self.conn, self.rid, "atlas:implementer")
        self.assertEqual(self.gate(), "")
        self.conn.execute("DELETE FROM dispatches")
        self.conn.execute("DELETE FROM events WHERE is_inline_op=0")
        self.conn.execute(
            "INSERT INTO tool_calls(session_id,ts,tool_name,is_sidechain) VALUES(?,?,?,0)",
            ("mandate", datetime.now(timezone.utc).timestamp(), "Agent"),
        )
        self.conn.commit()
        self.assertEqual(self.gate(), "")

    def test_transcript_current_dispatch_clears_m(self):
        self.write()
        transcript = self.root / "session.jsonl"
        transcript.write_text(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "message": {"content": [{"type": "tool_use", "name": "Task"}]},
                }
            )
            + "\n"
        )
        self.assertEqual(self.gate(transcript_path=str(transcript)), "")

    def _transcript(self, **rec):
        transcript = self.root / "session.jsonl"
        base = {"message": {"content": [{"type": "tool_use", "name": "Task"}]}}
        transcript.write_text(json.dumps({**base, **rec}) + "\n")
        return str(transcript)

    def test_transcript_dispatch_before_run_start_does_not_clear_m(self):
        self.write()
        old = self._transcript(timestamp="2000-01-01T00:00:00+00:00")
        self.assertIn("(m) Unchecked change", self.gate(transcript_path=old))

    def test_transcript_dispatch_without_timestamp_does_not_clear_m(self):
        self.write()
        undated = self._transcript()
        self.assertIn("(m) Unchecked change", self.gate(transcript_path=undated))

    def test_shared_exemption_cases_match_contract(self):
        """contracts/native-tools.json delegationExemptCases are asserted by both
        harnesses (omp/contracts.test.ts runs the same list through isNonDocsPath)."""
        cases = json.loads(
            (
                Path(completion_gate.__file__).resolve().parent.parent
                / "contracts"
                / "native-tools.json"
            ).read_text()
        )["delegationExemptCases"]
        for path in cases["exempt"]:
            with self.subTest(exempt=path):
                self.conn.execute("DELETE FROM events")
                self.conn.commit()
                self.write(path)
                self.assertEqual(self.gate(), "")
        for path in cases["code"]:
            with self.subTest(code=path):
                self.conn.execute("DELETE FROM events")
                self.conn.commit()
                # Each case is its own first block, not a step in a loop.
                with contextlib.suppress(FileNotFoundError):
                    os.remove(self.root / "hookstate" / "gate-loop-mandate")
                self.write(path)
                self.assertIn("(m) Unchecked change", self.gate())

    def test_docs_and_metadata_only_writes_are_silent(self):
        for path in ("docs/CHANGELOG.md", ".atlas/run.json", "README.md"):
            self.write(path)
        self.assertEqual(self.gate(), "")

    def test_sidechain_only_writes_are_silent(self):
        self.write(context="sidechain")
        self.conn.execute(
            "INSERT INTO tool_calls(session_id,ts,tool_name,is_sidechain,input_summary) VALUES(?,?,?,1,?)",
            (
                "mandate",
                datetime.now(timezone.utc).timestamp(),
                "Write",
                json.dumps({"file_path": "src/app.py"}),
            ),
        )
        self.conn.commit()
        self.assertEqual(self.gate(), "")

    def test_background_dispatch_and_kill_switch_suppress_m(self):
        self.write()
        self.assertEqual(
            self.gate(background_tasks=[{"type": "subagent", "status": "running"}]), ""
        )
        self.env["ATLAS_GATE"] = "off"
        self.assertEqual(self.gate(), "")

    def test_db_error_fails_open(self):
        self.write()
        with mock.patch("atlas_db.connect", side_effect=RuntimeError("DB down")):
            self.assertFalse(completion_gate._missing_delegation("mandate"))

    def test_subagent_transcript_is_exempt(self):
        self.write()
        self.assertEqual(
            self.gate(transcript_path="/session/subagents/agent-a.jsonl"), ""
        )

    def test_uri_scheme_writes_are_not_main_thread_code(self):
        """An IRC message (agent://) or xd:// device call is logged as a Write
        with a URI path. It is not a file, so it must not make (m) demand a
        dispatch."""
        for path in ("agent://Foo", "xd://report_issue", "proc://j/kill"):
            self.write(path)
        self.conn.execute(
            "INSERT INTO tool_calls(session_id,ts,tool_name,is_sidechain,input_summary) VALUES(?,?,?,0,?)",
            (
                "mandate",
                datetime.now(timezone.utc).timestamp(),
                "Write",
                json.dumps({"file_path": "agent://Bar"}),
            ),
        )
        self.conn.commit()
        self.assertEqual(self.gate(), "")

    def test_real_code_write_next_to_uri_writes_still_blocks(self):
        self.write("agent://Foo")
        self.write("src/app.py")
        self.assertIn("(m) Unchecked change", self.gate())


class GateHelperPinsTest(unittest.TestCase):
    """Return-value and cleanup contracts of small gate helpers."""

    def test_docs_name_gate_judges_only_names_this_run_gave(self):
        """A project's own docs/commands.md, edited because the feature changed it, was refused in every run that
        touched one (2026-12-29): the project named it, links point to it, and the gate asked to rename it."""
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git = lambda *a: subprocess.run(  # noqa: E731
                ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True, capture_output=True)
            (root / "docs" / "plans").mkdir(parents=True)
            (root / "docs" / "commands.md").write_text("old\n")
            (root / "docs" / "plans" / "roadmap-ideas.md").write_text("old\n")
            (root / "docs" / "plans" / "olddir").mkdir()
            (root / "docs" / "plans" / "olddir" / "a.md").write_text("old\n")
            git("init", "-q")
            git("add", "-A")
            git("commit", "-qm", "base")
            (root / "docs" / "commands.md").write_text("new\n")
            (root / "docs" / "plans" / "roadmap-ideas.md").write_text("new\n")
            (root / "docs" / "plans" / "olddir" / "a.md").write_text("new\n")
            self.assertEqual(completion_gate._docs_name_violations(root), [])
            (root / "docs" / "plans" / "next.md").write_text("x\n")
            (root / "docs" / "review.md").write_text("x\n")
            git("mv", "docs/plans/roadmap-ideas.md", "docs/plans/ideas.md")  # a new name is this run's
            self.assertEqual(sorted(p for p, _ in completion_gate._docs_name_violations(root)),
                             ["docs/plans/ideas.md", "docs/plans/next.md", "docs/review.md"])

    def test_docs_name_the_run_committed_itself_is_still_the_runs(self):
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*a, at=None):
                env = {**os.environ, **({"GIT_COMMITTER_DATE": f"@{at} +0000"} if at else {})}
                subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True, capture_output=True, env=env)

            (root / "docs" / "plans").mkdir(parents=True)
            (root / "docs" / "commands.md").write_text("old\n")
            git("init", "-q")
            git("add", "-A")
            git("commit", "-qm", "base", at=1000000000)
            run = root / ".atlas" / ".run"
            run.mkdir(parents=True)
            (run / "dirty-snapshot-s1.json").write_text(json.dumps({"session": "s1", "paths": {}, "git": {"at": 1000000100}}))
            (root / "docs" / "plans" / "next.md").write_text("x\n")
            git("add", "docs")
            git("commit", "-qm", "mine", at=1000000200)
            (root / "docs" / "plans" / "next.md").write_text("y\n")
            (root / "docs" / "commands.md").write_text("y\n")
            self.assertEqual([p for p, _ in completion_gate._docs_name_violations(root, "s1")], ["docs/plans/next.md"])

    def test_docs_name_violations_fails_open_to_empty_list(self):
        import lint_docs_names

        with mock.patch.object(
            lint_docs_names, "changed_paths", side_effect=RuntimeError("boom")
        ):
            self.assertEqual(completion_gate._docs_name_violations(Path(".")), [])

    def test_unmerged_reason_part_names_branches_with_commit_counts(self):
        rows = [
            {"branch": "worker/a", "ahead": 2, "dirty": True},
            {"branch": "worker/b", "ahead": 1, "dirty": False},
        ]
        text = completion_gate._unmerged_reason_part(rows)
        self.assertIn(
            "(q) Unmerged worker branches: worker/a (+2, dirty), worker/b (+1).", text
        )
        self.assertIn('atlas_wt.py" merge a', text)
        self.assertEqual(text.count("-> "), 1)
        self.assertNotIn("<", text)

    def test_session_is_orchestrating_closes_connection_and_fails_open(self):
        conn = mock.MagicMock()
        with (
            mock.patch("atlas_db.connect", return_value=conn),
            mock.patch("atlas_db.is_orchestrating", return_value=True),
        ):
            self.assertIs(completion_gate._session_is_orchestrating("s"), True)
        conn.close.assert_called_once_with()
        with mock.patch("atlas_db.connect", side_effect=RuntimeError("DB down")):
            self.assertIs(completion_gate._session_is_orchestrating("s"), False)

    def test_run_written_paths_without_a_run_falls_back_to_git_paths(self):
        with tempfile.TemporaryDirectory() as td:
            env = {"ATLAS_DB": os.path.join(td, "atlas.db")}
            c = atlas_db.connect(env["ATLAS_DB"])
            atlas_db.init(c)
            c.close()
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(
                    completion_gate, "_git_changed_paths", return_value=["src/x.py"]
                ),
            ):
                self.assertEqual(
                    completion_gate._run_written_paths("no-such-session", Path(td)),
                    ["src/x.py"],
                )
                self.assertEqual(
                    completion_gate._run_written_paths("no-such-session"), []
                )

    def test_check_evidence_without_directory_is_exactly_false(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertIs(completion_gate._check_evidence(Path(td)), False)
            self.assertIs(completion_gate._check_evidence(Path(td), 1.0), False)

    def test_run_used_worktrees_fails_open_to_false(self):
        with mock.patch("atlas_db.connect", side_effect=RuntimeError("DB down")):
            self.assertIs(completion_gate._run_used_worktrees("s"), False)

    def test_test_run_credit_is_zero_without_a_run(self):
        with tempfile.TemporaryDirectory() as td:
            env = {"ATLAS_DB": os.path.join(td, "atlas.db")}
            c = atlas_db.connect(env["ATLAS_DB"])
            atlas_db.init(c)
            c.close()
            with mock.patch.dict(os.environ, env):
                self.assertEqual(
                    completion_gate._test_run_credit(Path(td), "no-such-session"), 0
                )

    def test_test_run_credit_is_zero_when_run_start_is_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            env = {"ATLAS_DB": os.path.join(td, "atlas.db")}
            c = atlas_db.connect(env["ATLAS_DB"])
            atlas_db.init(c)
            atlas_db.start_run(c, atlas_db.register_project(c, td), "has-run")
            c.close()
            with (
                mock.patch.dict(os.environ, env),
                mock.patch("atlas_db.run_started_at", return_value=None),
                mock.patch.object(
                    completion_gate, "_tests_executed_this_run", return_value=True
                ),
            ):
                self.assertEqual(
                    completion_gate._test_run_credit(Path(td), "has-run"), 0
                )

    def test_switch_name_accepts_only_nonempty_strings(self):
        sw = completion_gate._switch_name
        self.assertEqual(sw({"switches": {"k": "ATLAS_X"}}, "k", "D"), "ATLAS_X")
        self.assertEqual(sw({"switches": {"k": ""}}, "k", "D"), "D")
        self.assertEqual(sw({"switches": {"k": 5}}, "k", "D"), "D")
        self.assertEqual(sw({"switches": {}}, "k", "D"), "D")
        self.assertEqual(sw(None, "k", "D"), "D")


class SoloModeDelegationTest(unittest.TestCase):
    """ATLAS_MODE=solo fast path for (m): main-thread direct changes to at
    most 5 non-docs source files are acknowledged instead of demanding an
    implementer dispatch. Above 5 files, or with the env var unset, the
    delegation mandate is unchanged. The (m) path list is untouched; solo
    only changes what the gate does with it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs").mkdir()
        self.env = dict(
            os.environ,
            ATLAS_DB=str(self.root / "atlas.db"),
            ATLAS_HOOKSTATE_DIR=str(self.root / "hookstate"),
            ATLAS_MODE="solo",
        )
        self.conn = atlas_db.connect(self.env["ATLAS_DB"])
        self.addCleanup(self.conn.close)
        atlas_db.init(self.conn)
        pid = atlas_db.register_project(self.conn, str(self.root))
        self.rid = atlas_db.start_run(self.conn, pid, "mandate")

    def write(self, path="src/app.py", context="main"):
        # F2: the gate re-verifies target existence at block time, so a logged
        # write must correspond to a real file on disk for (m) to fire.
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
        atlas_db.log_event(self.conn, self.rid, "Write", context, 1, path)

    def gate(self, **extra):
        return _run_gate(
            dict(session_id="mandate", cwd=str(self.root), **extra), self.env
        ).stdout

    def test_solo_five_code_writes_are_acknowledged(self):
        for i in range(1, 6):
            self.write(f"src/app{i}.py")
        self.assertEqual(self.gate(), "")

    def test_solo_six_code_writes_still_block(self):
        for i in range(1, 7):
            self.write(f"src/app{i}.py")
        self.assertIn("(m) Unchecked change", self.gate())

    def test_solo_mode_is_case_insensitive(self):
        self.env["ATLAS_MODE"] = "SOLO"
        self.write()
        self.assertEqual(self.gate(), "")

    def test_solo_counts_nondocs_files_only(self):
        for i in range(1, 6):
            self.write(f"src/app{i}.py")
        self.write("docs/notes.md")
        self.write("README.md")
        self.assertEqual(self.gate(), "")

    def test_env_unset_keeps_delegation_block(self):
        self.env.pop("ATLAS_MODE", None)
        self.write()
        self.assertIn("(m) Unchecked change", self.gate())


class SoloModeSurfaceTest(unittest.TestCase):
    """In solo mode the (m) acknowledgment surfaces in any block the gate
    emits for another reason: the delegation demand is gone, the note is
    not. Standalone fixture: the base GateOrchestrationTest cases assert
    non-solo conditions and must not re-run with a main-thread code write
    baked into setUp. The note is informative -- it never makes the gate
    speak on a pass."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        os.makedirs(os.path.join(self.tmp, "docs"), exist_ok=True)
        self.env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, "atlas.db"),
            ATLAS_HOOKSTATE_DIR=os.path.join(self.tmp, "hookstate"),
            ATLAS_MODE="solo",
        )
        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(c)
        pid = atlas_db.register_project(c, self.tmp)
        rid = atlas_db.start_run(c, pid, "sess-solo")
        atlas_db.mark_orchestrating(c, "sess-solo")
        target = os.path.join(self.tmp, "app.py")
        with open(target, "w") as f:
            f.write("print('x')\n")
        atlas_db.log_event(c, rid, "Write", "main", 1, target)
        c.commit()
        c.close()

    def test_solo_ack_note_surfaced_and_mandate_dropped(self):
        r = _run_gate({"session_id": "sess-solo", "cwd": self.tmp}, self.env)
        self.assertIn('"decision": "block"', r.stdout)
        self.assertIn(
            "(m) solo mode: direct changes acknowledged for 1 files; "
            "verifier still required for shipped work",
            r.stdout,
        )
        self.assertNotIn("(m) Unchecked change", r.stdout)


class ContractVisibilityTest(unittest.TestCase):
    """Conditions (n)/(o)/(p) -- the contract-visibility conditions.

    (o) and (p) block AT MOST ONCE per session (an O_EXCL marker file under
    the contract-gate marker dir, isolated from the real one via
    ATLAS_CONTRACT_GATE_DIR); (n) blocks every header-less reply up to the
    loop limit. Each is switchable off individually.

    The base fixture models a run that satisfies (a)-(m): code shipped as a
    mixed diff (code change + CHANGELOG touch, both logged as this run's own
    writes, so drift is cleared), fresh evidence, a verified findings entry,
    a phased drained board plan ("[implement] ..." / "[verify] ..." prefixes),
    and exactly one atlas:explorer dispatch (below the (p) two-worker
    threshold). Each test perturbs exactly one surface.
    """

    SID_A = "sess-cv-a"
    SID_B = "sess-cv-b"
    OK = "ATLAS | ✅ verify | ok"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "docs"), exist_ok=True)
        self.env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, "atlas.db"),
            ATLAS_HOOKSTATE_DIR=os.path.join(self.tmp, "hookstate"),
            ATLAS_CONTRACT_GATE_DIR=os.path.join(self.tmp, "markers"),
        )
        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(c)
        pid = atlas_db.register_project(c, self.tmp)
        for sid in (self.SID_A, self.SID_B):
            atlas_db.start_run(c, pid, sid)
            atlas_db.mark_orchestrating(c, sid)
        c.close()
        atlas_dir = os.path.join(self.tmp, ".atlas")
        os.makedirs(os.path.join(atlas_dir, "evidence"), exist_ok=True)
        os.makedirs(os.path.join(atlas_dir, ".run"), exist_ok=True)
        with open(os.path.join(atlas_dir, "evidence", "run.txt"), "w") as f:
            f.write("observed output")
        with open(os.path.join(atlas_dir, ".run", "findings.json"), "w") as f:
            json.dump(
                [
                    {
                        "claim": "x works",
                        "status": "verified",
                        "verified_by": "atlas:verifier",
                        "verified_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                f,
            )
        for rel in ("docs/CHANGELOG.md", "docs/ROADMAP.md", "README.md"):
            with open(os.path.join(self.tmp, rel), "w") as f:
                f.write(f"# {rel}\n")
        self.prepare_run(self.SID_A)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- fixture helpers -----------------------------------------------------

    def prepare_run(self, sid, plan_items=None, log_code=True, dispatch=True):
        """Make `sid`'s run a compliant code-shipping run (a)-(m), minus
        whatever the caller perturbs: a phased drained plan, one
        atlas:explorer dispatch (telemetry, below the (p) threshold), and a
        mixed code+docs run-write log so (f) drift is cleared."""
        atlas_todo.mirror(
            self.tmp,
            plan_items
            if plan_items is not None
            else [
                {"content": "[implement] fixture step", "status": "completed"},
                {"content": "[verify] fixture check", "status": "completed"},
            ],
            sid,
        )
        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, sid) or atlas_db.latest_run_id(c, sid)
        if dispatch:
            atlas_db.log_dispatch(c, rid, "atlas:explorer")
        if log_code:
            for path in (
                os.path.join(self.tmp, "app.py"),
                os.path.join(self.tmp, "docs", "CHANGELOG.md"),
            ):
                with open(path, "a") as f:
                    f.write("x\n")
                atlas_db.log_event(c, rid, "Write", "main", 1, path)
        c.commit()
        c.close()

    def _run_start(self, sid):
        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, sid) or atlas_db.latest_run_id(c, sid)
        started = atlas_db.run_started_at(c, rid)
        c.close()
        assert started is not None
        return started

    def _dispatch(self, agent_type):
        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, self.SID_A) or atlas_db.latest_run_id(
            c, self.SID_A
        )
        atlas_db.log_dispatch(c, rid, agent_type)
        c.commit()
        c.close()

    def _two_workers(self, members=("worker-a", "worker-b")):
        # A real colony: a tmux team record for SID_A with two members on the
        # run's lead channel. In-process dispatches no longer count for (p).
        _team_record(
            self.tmp, self.SID_A, _lead_channel(self.tmp, self.SID_A, []), members
        )

    def _irc_event(self, peer="agent://worker-a"):
        """IRC (SendMessage) traffic: the harness routes peer messages
        through a Write whose path is an `agent://` URI."""
        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, self.SID_A) or atlas_db.latest_run_id(
            c, self.SID_A
        )
        atlas_db.log_event(c, rid, "Write", "main", 1, peer)
        c.commit()
        c.close()

    def _worker_note(self, owner="worker-a", to="lead", ts=None, text="handoff"):
        """One board note in atlas_todo.note's exact on-disk shape."""
        chan = _lead_channel(
            self.tmp, self.SID_A, [] if atlas_todo.is_lead_name(owner) else [owner]
        )
        record = {
            "ts": time.time() if ts is None else ts,
            "owner": owner,
            "to": to,
            "item": None,
            "text": text,
            "channel": chan,
        }
        notes_dir = os.path.join(self.tmp, ".atlas", ".run", "board")
        os.makedirs(notes_dir, exist_ok=True)
        with open(os.path.join(notes_dir, f"{owner}.jsonl"), "a") as f:
            f.write(json.dumps(record) + "\n")

    def gate(self, payload=None, sid=None):
        p = dict({"session_id": sid or self.SID_A, "cwd": self.tmp}, **(payload or {}))
        return _run_gate(p, self.env)

    def say(self, text=None, **extra):
        """Run the gate for SID_A with a final reply; stdout only."""
        payload = dict(extra)
        payload["last_assistant_message"] = self.OK if text is None else text
        return self.gate(payload).stdout

    # -- (n) status header ----------------------------------------------------

    def test_n_blocks_without_header_and_quotes_required_form(self):
        out = self.say("All done.")
        self.assertIn('"decision": "block"', out)
        reason = json.loads(out)["reason"]  # the model sees the decoded text
        self.assertIn("(n)", reason)
        # the exact form _header_reason_part prints: the contract headerTemplate, bold brand included
        self.assertIn("`**ATLAS** | <glyph> <phase> | <one-line state>`", reason)
        self.assertIn("research", reason)  # phase ids; glyphs come from SessionStart
        self.assertIn("blocked", reason)
        self.assertIn("re-send", reason.lower())
        self.assertNotIn("SMALLEST deterministic action", reason)  # no done-gap footer
        import sqlite3

        conn = sqlite3.connect(self.env["ATLAS_DB"])
        rows = conn.execute(
            "SELECT snippet FROM friction_events WHERE session_id=?", (self.SID_A,)
        ).fetchall()
        conn.close()
        # The snippet names the failed condition, not just its letter, so a
        # friction row is diagnosable on its own (was the bare "conditions: n").
        self.assertEqual(
            [r[0] for r in rows if r[0].startswith("conditions:")],
            ["conditions: n (status header missing)"],
        )

    def test_n_passes_when_header_is_the_first_non_empty_line(self):
        self.assertEqual(self.say("ATLAS | ✅ verify | suites green"), "")

    def test_n_ignores_leading_blank_lines(self):
        self.assertEqual(self.say("\n\n\nATLAS | 🔍 research | digging"), "")

    def test_n_blocks_when_header_is_not_the_first_non_empty_line(self):
        self.assertIn("(n)", self.say("Sure!\nATLAS | ✅ verify | suites green"))

    def test_n_fails_open_without_last_assistant_message(self):
        self.assertEqual(self.gate().stdout, "")

    def test_n_fails_open_on_empty_text(self):
        self.assertEqual(self.say(""), "")

    def test_n_fails_open_on_whitespace_text_but_blocks_nonempty_headerless(self):
        # A background notification that needs nothing gets an EMPTY reply: no header required.
        self.assertEqual(self.say(" \n\t\n "), "")
        self.assertIn("(n)", self.say("Nothing to report."))

    def test_n_checks_a_stop_hook_active_continuation(self):
        self.assertIn("(n)", self.say("All done.", stop_hook_active=True))

    def test_n_sidechain_exempt(self):
        self.assertEqual(
            self.say("All done.", transcript_path="/session/subagents/agent-1.jsonl"),
            "",
        )

    def test_n_reblocks_every_headerless_stop(self):
        self.assertIn("(n)", self.say("All done."))
        self.assertIn("(n)", self.say("All done."))  # second Stop, same session
        self.prepare_run(self.SID_B)  # sessions count independently
        out = self.gate({"last_assistant_message": "All done."}, sid=self.SID_B).stdout
        self.assertIn("(n)", out)

    def test_n_loop_limit_allows_and_records_friction(self):
        for _ in range(3):  # BLOCK_LOOP_LIMIT default
            self.assertIn("(n)", self.say("All done."))
        self._gave_up(self.say("All done."))
        import sqlite3

        conn = sqlite3.connect(self.env["ATLAS_DB"])
        rows = conn.execute(
            "SELECT gate_letter FROM friction_events WHERE category='gate_block_loop'"
            " AND session_id=?",
            (self.SID_A,),
        ).fetchall()
        conn.close()
        self.assertEqual(rows, [("n",)])

    def test_n_valid_header_after_block_passes(self):
        self.assertIn("(n)", self.say("All done."))
        self.assertEqual(self.say(), "")

    RUNNING = [{"id": "1", "type": "subagent", "status": "running"}]

    def _loop_friction_letters(self):
        import sqlite3

        conn = sqlite3.connect(self.env["ATLAS_DB"])
        rows = conn.execute(
            "SELECT gate_letter FROM friction_events WHERE category='gate_block_loop'"
            " AND session_id=?",
            (self.SID_A,),
        ).fetchall()
        conn.close()
        return rows

    def test_n_blocks_every_headerless_turn_after_a_corrected_continuation(self):
        """The corrected re-send arrives as a stop_hook_active Stop. Its pass
        resets the loop count, or the 4th header-less turn of a session slips
        through."""
        for turn in range(1, 6):
            self.assertIn("(n)", self.say("All done."), f"turn {turn} not blocked")
            self.assertEqual(self.say(stop_hook_active=True), "")
        self.assertEqual(self._loop_friction_letters(), [])

    def test_n_uncorrected_chain_blocks_to_the_limit_then_allows(self):
        """A model that never fixes the header still escapes: a header-less
        continuation blocks and counts, and the loop row is written once."""
        self.assertIn("(n)", self.say("All done."))
        for _ in range(2):  # BLOCK_LOOP_LIMIT default is 3
            self.assertIn("(n)", self.say("Still no header.", stop_hook_active=True))
        self._gave_up(self.say("Still no header.", stop_hook_active=True))
        self._gave_up(self.say("All done."))
        self.assertEqual(self._loop_friction_letters(), [("n",)])

    def test_valid_header_continuation_leaves_other_conditions_counting(self):
        """A valid header is no pass: a run stuck on (a) blocks every
        continuation that carries one and reaches the loop cap."""
        os.remove(os.path.join(self.tmp, ".atlas", "evidence", "run.txt"))
        self.assertIn("(a)", self.say())
        for _ in range(2):
            self.assertIn("(a)", self.say(stop_hook_active=True))
        self._gave_up(self.say(stop_hook_active=True))

    def test_mixed_signature_header_fix_keeps_the_count_accruing(self):
        """Signature "a,n": (a) cannot be fixed, the header is dropped on the
        fresh Stop and corrected in the continuation. "a" shares a letter with
        "a,n", so the chain counts on and ends at the cap with one loop row."""
        os.remove(os.path.join(self.tmp, ".atlas", "evidence", "run.txt"))
        first = self.say("All done.")
        self.assertIn("(a)", first)
        self.assertIn("(n)", first)
        for _ in range(2):  # BLOCK_LOOP_LIMIT default is 3
            out = self.say(stop_hook_active=True)
            self.assertIn("(a)", out)
            self.assertNotIn("(n)", out)
        self._gave_up(self.say(stop_hook_active=True))
        self.assertEqual(self._loop_friction_letters(), [("a",)])

    def _drop_loop_marker(self):
        state_dir = self.env["ATLAS_HOOKSTATE_DIR"]
        # Also reset the session's Stop-burst breaker state: Stops more than
        # STOP_EVENT_DEDUP_SECONDS apart each count, so on a loaded machine the
        # subtests would trip the breaker (silencing the gate) and flake.
        loop = "gate-loop-" + self.SID_A  # .conceded: letters the cap already let through
        for name in (loop, loop + ".conceded", self.SID_A + ".json"):
            path = os.path.join(state_dir, name)
            if os.path.exists(path):
                os.remove(path)

    def test_n_continuation_without_a_matched_header_does_not_reset_the_count(self):
        """Only a main-thread continuation whose first non-empty line matches
        the header pattern resets the (n) count. Empty, missing or non-string
        text and a subagent's continuation prove nothing, so the chain still
        reaches the cap."""
        shapes = {
            "empty text": {"last_assistant_message": ""},
            "whitespace text": {"last_assistant_message": " \n\n "},
            "missing text": {},
            "non-string text": {"last_assistant_message": 5},
            "sidechain agent_id": {"last_assistant_message": self.OK, "agent_id": "w1"},
            "sidechain transcript": {
                "last_assistant_message": self.OK,
                "transcript_path": "/session/subagents/agent-1.jsonl",
            },
        }
        for label, continuation in shapes.items():
            with self.subTest(continuation=label):
                self._drop_loop_marker()
                for _ in range(3):  # BLOCK_LOOP_LIMIT default
                    self.assertIn("(n)", self.say("All done."))
                    self.gate(dict(continuation, stop_hook_active=True))
                self._gave_up(self.say("All done."))

    def test_n_in_flight_reply_without_a_matched_header_does_not_reset_the_count(self):
        for text in ("Done.", "Done.", "", "Done."):
            self.say(text, background_tasks=self.RUNNING)
        self._gave_up(self.say("Done.", background_tasks=self.RUNNING))

    def test_n_in_flight_loop_limit_allow_is_stated_on_stderr(self):
        for _ in range(3):  # BLOCK_LOOP_LIMIT default
            self.say("Done.", background_tasks=self.RUNNING)
        r = self.gate(
            {"last_assistant_message": "Done.", "background_tasks": self.RUNNING}
        )
        self.assertIn("status header missing", self._gave_up(r.stdout))
        self.assertIn("completion-gate: allowed the Stop after", r.stderr)
        self.assertIn("status header missing", r.stderr)

    def test_n_fifth_and_later_identical_stop_allows(self):
        for _ in range(3):
            self.assertIn("(n)", self.say("All done."))
        for _nth in (4, 5, 6):
            self._gave_up(self.say("All done."))
        self.assertEqual(self._loop_friction_letters(), [("n",)])

    # -- in-turn re-check: a stop_hook_active continuation is checked too -----

    def _gave_up(self, out):
        """The loop cap's allowed Stop: no block decision, one systemMessage
        that tells the user the gate gave up and what is still open."""
        doc = json.loads(out)
        self.assertNotIn("decision", doc)
        self.assertIn("gave up", doc["systemMessage"])
        return doc["systemMessage"]

    def test_continuation_with_the_same_failure_still_blocks(self):
        """Claude Code sends stop_hook_active=true on every Stop after a block
        in the same turn, so the continuation must be re-checked."""
        self.assertIn("(n)", self.say("All done."))
        self.assertIn("(n)", self.say("Still no header.", stop_hook_active=True))

    def test_continuation_rechecks_evaluated_conditions(self):
        os.remove(os.path.join(self.tmp, ".atlas", "evidence", "run.txt"))
        self.assertIn("(a)", self.say())
        self.assertIn("(a)", self.say(stop_hook_active=True))

    def test_continuation_chain_blocks_to_the_cap_then_gives_up(self):
        self.assertIn("(n)", self.say("All done."))
        for _ in range(2):  # BLOCK_LOOP_LIMIT default is 3
            self.assertIn("(n)", self.say("All done.", stop_hook_active=True))
        msg = self._gave_up(self.say("All done.", stop_hook_active=True))
        self.assertIn("status header missing", msg)
        self.assertEqual(self._loop_friction_letters(), [("n",)])

    def test_continuation_cap_follows_atlas_gate_block_loop(self):
        self.env = dict(self.env, ATLAS_GATE_BLOCK_LOOP="1")
        self.assertIn("(n)", self.say("All done."))
        self._gave_up(self.say("All done.", stop_hook_active=True))

    def test_flip_flopping_header_in_a_chain_still_reaches_the_cap(self):
        """(a) cannot be fixed and the header comes and goes: the letter
        sets overlap, so the chain counts toward one cap and ends."""
        os.remove(os.path.join(self.tmp, ".atlas", "evidence", "run.txt"))
        self.assertIn("(a)", self.say("All done."))
        self.assertIn("(a)", self.say(stop_hook_active=True))
        self.assertIn("(a)", self.say("All done.", stop_hook_active=True))
        self._gave_up(self.say(stop_hook_active=True))

    def test_corrected_continuation_passes_silently(self):
        self.assertIn("(n)", self.say("All done."))
        self.assertEqual(self.say(stop_hook_active=True), "")

    def test_n_blocks_headerless_reply_while_subagent_in_flight(self):
        """(n) is a property of the reply text, so like (r) it is checked
        before the in-flight silence."""
        out = self.say("Done.", background_tasks=self.RUNNING)
        self.assertIn('"decision": "block"', out)
        reason = json.loads(out)["reason"]
        self.assertIn("(n) Status header missing", reason)
        self.assertNotIn("(r)", reason)

    def test_n_valid_header_in_flight_is_allowed(self):
        self.assertEqual(
            self.say(
                "ATLAS | 🔧 implement | explorer running", background_tasks=self.RUNNING
            ),
            "",
        )

    def test_n_in_flight_keeps_every_other_condition_silent(self):
        self._research_only_plan()  # (o) would fail on a Stop with nothing running
        self.assertEqual(self.say(background_tasks=self.RUNNING), "")
        reason = json.loads(self.say("Done.", background_tasks=self.RUNNING))["reason"]
        self.assertIn("(n)", reason)
        self.assertNotIn("(o)", reason)

    def test_n_valid_header_in_flight_resets_the_loop_count(self):
        for text in ("Done.", "Done.", None, "Done.", "Done.", "Done."):
            out = self.say(text, background_tasks=self.RUNNING)
            if text is None:
                self.assertEqual(out, "")
            else:
                self.assertIn("(n)", out)

    def test_n_in_flight_loop_limit_allows(self):
        for _ in range(3):
            self.assertIn("(n)", self.say("Done.", background_tasks=self.RUNNING))
        self._gave_up(self.say("Done.", background_tasks=self.RUNNING))

    def test_n_fails_open_on_non_string_last_assistant_message(self):
        for value in (5, None, ["All done."], {"text": "All done."}):
            with self.subTest(value=value):
                self.assertEqual(
                    self.gate({"last_assistant_message": value}).stdout, ""
                )

    def test_n_sidechain_identified_by_agent_id_exempt(self):
        self.assertEqual(self.say("All done.", agent_id="agent-1"), "")

    def test_n_accepts_unknown_glyph_with_valid_phase(self):
        self.assertEqual(self.say("ATLAS | X verify | ok"), "")

    def test_n_accepts_count_form_header(self):
        self.assertEqual(self.say("ATLAS | 🔧 implement 2/9 | ok"), "")

    def test_n_accepts_phase_first_header_on_a_fresh_stop(self):
        """A phase-then-glyph header is harmless: it must not block in the first place."""
        for header in (
            "ATLAS | done 🏁 | all 8 modules implemented",
            "ATLAS | implement 🔧 2/9 | ok",
            "ATLAS | verify ✅ | suites green",
        ):
            with self.subTest(header=header):
                self.assertEqual(self.say(header), "")
        self.assertIn("(n)", self.say("ATLAS | done | no glyph"))

    def test_n_fails_open_when_the_header_check_raises(self):
        reply = {"last_assistant_message": "All done."}
        for contract in ({"switches": {}}, {"headerFirstLinePattern": "("}):
            with self.subTest(contract=contract):
                self.assertFalse(
                    completion_gate._status_header_would_block(reply, contract)
                )

    def test_n_block_message_stays_short(self):
        first = json.loads(self.say("All done."))["reason"]
        repeat = json.loads(self.say("All done."))["reason"]
        # Budget: was 1633 chars before the glyph table and done-gap footer were dropped.
        self.assertLess(len(first), 520)
        self.assertLess(len(repeat), 260)
        self.assertNotIn("once per session", first)
        # The repeat still carries the one thing needed to fix the reply: the template.
        self.assertIn("`**ATLAS** | <glyph> <phase> | <one-line state>`", repeat)
        self.assertIn("(n)", repeat)

    def test_n_kill_switch_and_global_off(self):
        self.env["ATLAS_GATE_HEADER"] = "off"
        self.assertEqual(self.say("All done."), "")
        del self.env["ATLAS_GATE_HEADER"]
        self.env["ATLAS_GATE"] = "off"
        self.assertEqual(self.say("All done."), "")

    # -- (o) phased todo ------------------------------------------------------

    def _research_only_plan(self):
        """Replace the plan with one that lacks implement/verify. The run
        already shipped code and logged its dispatch in setUp, so neither is
        repeated here."""
        self.prepare_run(
            self.SID_A,
            plan_items=[{"content": "[research] dig", "status": "completed"}],
            log_code=False,
            dispatch=False,
        )

    def test_o_names_missing_phases_and_both_fixes(self):
        self._research_only_plan()
        out = self.say()
        self.assertIn('"decision": "block"', out)
        self.assertIn("(o)", out)
        self.assertIn("implement", out)
        self.assertIn("verify", out)
        self.assertIn("TodoWrite", out)
        self.assertIn("[<phase>] ", out)
        # Re-tag the model's own steps: a scaffolded copy of the prompt per phase
        # filled PLAN with rows that repeat the prompt (2026-12-09).
        self.assertNotIn("scaffold", out)
        self.assertIn("Re-tag existing todo items", out)
        self.assertIn("no ticking items you did not do", out)
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", out)

    def test_o_passes_when_prefixes_cover_required_phases(self):
        self.assertEqual(self.say(), "")

    def test_o_passes_when_phase_fields_cover_required_phases(self):
        """The `phase` field (omp's todo phase) is the other carrier."""
        board = Path(self.tmp, ".atlas", ".run", "todos.json")
        data = json.loads(board.read_text(encoding="utf-8"))
        template = data["items"][0]
        data["items"] = [
            {
                **template,
                "id": f"cv-{phase}",
                "content": "step",
                "phase": phase,
                "status": "completed",
            }
            for phase in ("implement", "verify")
        ]
        board.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.say(), "")

    def test_o_counts_items_of_every_status(self):
        """All statuses cover a phase; a pending [verify] item is still a
        verify phase item (the drain check (i) is a separate condition)."""
        self.assertEqual(
            completion_gate._item_phase(
                {"content": "[verify] later", "status": "pending"}, ["verify"]
            ),
            "verify",
        )

    def test_o_fails_open_on_corrupt_board(self):
        """An unreadable board never manufactures an (o) block. (k) is kept
        quiet by a LEDGER line (another plan surface) so (o) is what is under
        test."""
        Path(self.tmp, ".atlas", ".run", "todos.json").write_text(
            "{not json", encoding="utf-8"
        )
        transcript = Path(self.tmp, "session.jsonl")
        transcript.write_text("LEDGER | 3/3 | done\n", encoding="utf-8")
        out = self.say(transcript_path=str(transcript))
        self.assertNotIn("(o)", out)

    def test_o_skipped_when_no_code_shipped(self):
        """A run with telemetry but zero writes shipped nothing: (o) must not
        demand phases (same scoping as (a)/(b)/(f)/(g))."""
        c = atlas_db.connect(self.env["ATLAS_DB"])
        c.execute(
            "DELETE FROM events WHERE run_id IN (SELECT id FROM runs WHERE session_id=?) AND tool='Write'",
            (self.SID_A,),
        )
        c.commit()
        c.close()
        atlas_todo.mirror(
            self.tmp, [{"content": "[research] dig", "status": "completed"}], self.SID_A
        )
        self.assertEqual(self.say(), "")

    def test_o_is_one_shot_per_session(self):
        self._research_only_plan()
        self.assertIn("(o)", self.say())
        self.assertEqual(self.say(), "")

    def test_o_kill_switch_and_sidechain_exempt(self):
        self._research_only_plan()
        self.env["ATLAS_GATE_PHASES"] = "off"
        self.assertEqual(self.say(), "")
        del self.env["ATLAS_GATE_PHASES"]
        self.assertEqual(
            self.say(transcript_path="/session/subagents/agent-1.jsonl"), ""
        )

    # -- (p) colony channel ---------------------------------------------------

    def test_p_names_colony_fix_when_two_workers_silence_channel(self):
        self._two_workers()
        out = self.say()
        self.assertIn('"decision": "block"', out)
        self.assertIn("(p)", out)
        self.assertIn("note --owner", out)
        self.assertIn("--to lead", out)
        self.assertIn("atlas_todo.py", out)

    def test_p_below_two_workers_is_silent(self):
        self.assertEqual(self.say(), "")

    def test_p_passes_with_worker_board_note(self):
        self._two_workers()
        self._worker_note(owner="worker-a")
        self.assertEqual(self.say(), "")

    def test_p_passes_with_worker_final_report_note(self):
        """C2: a registered member's kind='report' note counts."""
        self._two_workers()
        _seed_report_notes(self.tmp, ("worker-a",), self.SID_A)
        self.assertEqual(self.say(), "")

    def test_p_lead_owned_report_and_stranger_reports_do_not_count(self):
        self._two_workers()
        chan = _lead_channel(self.tmp, self.SID_A, ["worker-a"])
        other = _lead_channel(self.tmp, "other-session", ["worker-b"])
        for owner, channel in (
            ("lead-" + atlas_todo._sanitize_owner(self.SID_A)[:6], chan),
            ("lead", chan),
            ("stranger", chan),  # never registered in this run's channel
            ("worker-b", other),  # a member, but of another lead's channel
        ):
            atlas_todo.note(
                self.tmp, owner, "STATUS: DONE\nexit 0", channel=channel, kind="report"
            )
        self.assertIn("(p)", self.say())

    def test_p_lead_irc_event_under_another_run_does_not_count(self):
        """agent:// writes are the lead's traffic, not a member's line."""
        self._two_workers()
        c = atlas_db.connect(self.env["ATLAS_DB"])
        c.execute(
            "INSERT INTO runs(project_id, session_id, started_at) "
            "SELECT project_id, session_id, started_at - 1 FROM runs "
            "WHERE session_id=? ORDER BY id DESC LIMIT 1",
            (self.SID_A,),
        )
        other = c.execute("SELECT MAX(id) FROM runs").fetchone()[0]
        atlas_db.log_event(c, other, "Write", "main", 1, "agent://worker-a")
        c.commit()
        c.close()
        self.assertIn("(p)", self.say())

    def test_p_lead_irc_event_does_not_count(self):
        self._two_workers()
        self._irc_event()
        self.assertIn("(p)", self.say())

    def test_p_passes_with_crew_member_irc_line(self):
        crew = Path(self.tmp, ".atlas", ".run", "crew", "crew-x")
        (crew / "irc").mkdir(parents=True)
        (crew / "run.json").write_text(
            json.dumps(
                {
                    "run_id": "crew-x",
                    "lead_session": self.SID_A,
                    "started": time.time(),
                    "plan": {"workers": [{"name": "w1"}, {"name": "w2"}]},
                }
            ),
            encoding="utf-8",
        )
        log = crew / "irc" / "log.jsonl"
        log.write_text(
            json.dumps(
                {"seq": 1, "ts": time.time(), "from": "lead", "to": "#c", "text": "go"}
            )
            + "\n",
            encoding="utf-8",
        )
        self.assertIn("(p)", self.say())
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "seq": 2,
                        "ts": time.time(),
                        "from": "w1",
                        "to": "#c",
                        "text": "DONE",
                    }
                )
                + "\n"
            )
        self._clear_marker("p")
        self.assertEqual(self.say(), "")

    def _clear_marker(self, letter):
        path = completion_gate._contract_marker(letter, self.SID_A)
        marker_dir = self.env.get("ATLAS_CONTRACT_GATE_DIR")
        if marker_dir:
            path = os.path.join(marker_dir, os.path.basename(path))
        if os.path.exists(path):
            os.remove(path)

    def test_p_sendmessage_tool_call_does_not_count(self):
        self._two_workers()
        import sqlite3

        conn = sqlite3.connect(self.env["ATLAS_DB"])
        conn.execute(
            "INSERT INTO tool_calls(session_id,ts,tool_name,is_sidechain,input_summary)"
            " VALUES(?,?,?,?,?)",
            (self.SID_A, time.time(), "SendMessage", 0, json.dumps({"to": "worker-a"})),
        )
        conn.commit()
        conn.close()
        self.assertIn("(p)", self.say())

    def test_p_note_outside_run_window_does_not_count(self):
        self._two_workers()
        self._worker_note(owner="worker-a", ts=self._run_start(self.SID_A) - 100)
        self.assertIn("(p)", self.say())

    def test_p_lead_note_does_not_count(self):
        self._two_workers()
        self._worker_note(owner="lead")
        self.assertIn("(p)", self.say())

    def test_p_ignores_inprocess_dispatches(self):
        """In-process dispatches are not colony workers: (p) stays silent;
        (s) is the backstop that names them."""
        self._dispatch("Explore")
        self._dispatch("Explore")
        out = self.say()
        self.assertNotIn("(p)", out)
        if shutil.which("tmux"):
            self.assertIn("(s)", out)

    def test_p_lead_only_board_note_no_longer_satisfies(self):
        self._two_workers()
        self._worker_note(owner="lead")
        self._worker_note(owner="lead-" + atlas_todo._sanitize_owner(self.SID_A)[:6])
        self.assertIn("(p)", self.say())

    # -- (s) team gate --------------------------------------------------------

    def _only_dispatches(self, *agent_types):
        c = atlas_db.connect(self.env["ATLAS_DB"])
        c.execute(
            "DELETE FROM dispatches WHERE run_id IN (SELECT id FROM runs WHERE session_id=?)",
            (self.SID_A,),
        )
        c.commit()
        c.close()
        for agent_type in agent_types:
            self._dispatch(agent_type)

    @unittest.skipUnless(shutil.which("tmux"), "tmux missing: (s) stands down")
    def test_s_two_inprocess_workers_without_team_blocks(self):
        self._only_dispatches("atlas:runner", "atlas:runner")
        out = self.say()
        self.assertIn('"decision": "block"', out)
        reason = json.loads(out)["reason"]
        self.assertIn("(s)", reason)
        self.assertIn("2 in-process working-role dispatches", reason)
        self.assertIn("spawn-team", reason)
        self.assertIn("atlas_mux.py", reason)
        self.assertNotIn("(p)", reason)
        self.assertEqual(self.say(), "")  # one-shot

    def test_s_team_record_with_member_board_line_passes(self):
        self._only_dispatches("atlas:runner", "atlas:runner")
        self._two_workers()
        self._worker_note(owner="worker-a")
        self.assertEqual(self.say(), "")

    def test_s_implementer_plus_verifier_inprocess_passes(self):
        self._only_dispatches("atlas:implementer", "atlas:verifier")
        out = self.say()
        self.assertNotIn("(s)", out)
        self.assertNotIn("(p)", out)

    @unittest.skipUnless(shutil.which("tmux"), "tmux missing: (s) stands down")
    def test_s_read_only_roles_never_trip_d11(self):
        # D11: explorer / db-prober cannot edit, so (s) neither counts nor blocks them.
        for types in (
            ("atlas:explorer",) * 3,
            ("atlas-explorer", "atlas:db-prober", "atlas:explorer"),
            ("atlas:db-prober",) * 2,
        ):
            self._only_dispatches(*types)
            self.assertNotIn("(s) Team gate", self.say(), types)

    @unittest.skipUnless(shutil.which("tmux"), "tmux missing: (s) stands down")
    def test_s_two_inprocess_workers_still_block(self):
        self._only_dispatches("atlas:runner", "atlas:runner")
        reason = json.loads(self.say())["reason"]
        self.assertIn("(s)", reason)
        self.assertIn("2 in-process working-role dispatches", reason)

    def test_s_mixed_run_counts_only_non_read_only(self):
        self._only_dispatches("atlas:runner", "atlas:explorer", "atlas:explorer")
        with mock.patch.dict(os.environ, {"ATLAS_DB": self.env["ATLAS_DB"]}):
            self.assertEqual(
                completion_gate._inprocess_working_dispatches(self.SID_A), 1
            )
            with mock.patch.object(
                completion_gate, "_tmux_available", return_value=True
            ):
                self.assertEqual(
                    completion_gate._team_gate(Path(self.tmp), self.SID_A, None),
                    (None, False),
                )
        self.assertNotIn("(s) Team gate", self.say())

    def test_s_read_only_set_matches_dispatch_tripwire(self):
        import dispatch_tripwire_core

        self.assertEqual(
            completion_gate.READ_ONLY_ROLES, dispatch_tripwire_core.READ_ONLY_ROLES
        )

    def test_s_kill_switch_is_advisory(self):
        self._only_dispatches("atlas:runner", "Explore")
        self.env["ATLAS_TEAM_GATE"] = "off"
        res = self.gate({"last_assistant_message": self.OK})
        self.assertNotIn("(s)", res.stdout)
        if shutil.which("tmux"):
            self.assertIn("ATLAS_TEAM_GATE=off", res.stderr)
            self.assertIn("spawn-team", res.stderr)

    def test_s_stands_down_without_tmux(self):
        self._only_dispatches("atlas:runner", "atlas:runner")
        with mock.patch.dict(os.environ, {"ATLAS_DB": self.env["ATLAS_DB"]}):
            with mock.patch.object(
                completion_gate, "_tmux_available", return_value=False
            ):
                self.assertEqual(
                    completion_gate._team_gate(Path(self.tmp), "sess-no-tmux", None),
                    (None, False),
                )

    def _crew(self, run_id, lead_session=None, members=("w1", "w2")):
        crew = Path(self.tmp, ".atlas", ".run", "crew", run_id)
        (crew / "irc").mkdir(parents=True, exist_ok=True)
        meta = dict(
            run_id=run_id,
            started=time.time(),
            plan=dict(workers=[dict(name=m) for m in members]),
        )
        if lead_session is not None:
            meta["lead_session"] = lead_session
        (crew / "run.json").write_text(json.dumps(meta), encoding="utf-8")
        return crew

    def _workers(self, sid):
        return completion_gate._colony_workers_dispatched(
            sid, self.tmp, self._run_start(sid) - 10
        )

    def test_crew_counts_only_for_its_lead_session_both_directions(self):
        self._crew("crew-a", lead_session=self.SID_A)
        self.assertEqual(self._workers(self.SID_A), 2)
        self.assertEqual(self._workers(self.SID_B), 0)
        self._crew("crew-b", lead_session=self.SID_B, members=("x1", "x2", "x3"))
        self.assertEqual(self._workers(self.SID_A), 2)
        self.assertEqual(self._workers(self.SID_B), 3)

    def test_crew_without_lead_session_belongs_to_no_session(self):
        self._crew("crew-none")
        self._crew("crew-empty", lead_session="")
        for sid in (self.SID_A, self.SID_B):
            self.assertEqual(self._workers(sid), 0, sid)
            self.assertEqual(
                completion_gate._team_records(self.tmp, sid, self._run_start(sid) - 10),
                [],
            )

    def test_other_sessions_crew_does_not_fail_p_either_direction(self):
        self._crew("crew-b", lead_session=self.SID_B)
        self.assertNotIn("(p)", self.say())
        self.prepare_run(self.SID_B)
        out = self.gate({"last_assistant_message": self.OK}, sid=self.SID_B).stdout
        self.assertIn("(p)", out)

    def test_ownerless_crew_does_not_fail_p(self):
        self._crew("crew-none")
        self._crew("crew-empty", lead_session="")
        self.assertNotIn("(p)", self.say())

    @unittest.skipUnless(shutil.which("tmux"), "tmux missing: (s) stands down")
    def test_other_sessions_crew_does_not_suppress_s(self):
        self._only_dispatches("atlas:runner", "atlas:runner")
        self._crew("crew-b", lead_session=self.SID_B)
        self._crew("crew-none")
        self.assertIn("(s)", self.say())

    @unittest.skipUnless(shutil.which("tmux"), "tmux missing: (s) stands down")
    def test_own_crew_suppresses_s(self):
        self._only_dispatches("atlas:runner", "atlas:runner")
        crew = self._crew("crew-a", lead_session=self.SID_A)
        line = dict(seq=1, ts=time.time(), to="c", text="DONE")
        line["from"] = "w1"
        (crew / "irc" / "log.jsonl").write_text(
            json.dumps(line) + chr(10), encoding="utf-8"
        )
        self.assertNotIn("(s) Team gate", self.say())

    def test_worker_session_never_gets_p(self):
        self._two_workers()
        for var in ("ATLAS_WORKER_NAME", "ATLAS_CREW_WORKER"):
            self.env[var] = "worker-a"
            self.assertNotIn("(p)", self.say(), var)
            del self.env[var]
        self.assertIn("(p)", self.say())

    def test_worker_session_never_gets_s(self):
        self._only_dispatches("atlas:runner", "atlas:runner")
        for var in ("ATLAS_WORKER_NAME", "ATLAS_CREW_WORKER"):
            self.env[var] = "w1"
            self.assertNotIn("(s) Team gate", self.say(), var)
            del self.env[var]
            env = dict(ATLAS_DB=self.env["ATLAS_DB"])
            env[var] = "w1"
            with mock.patch.dict(os.environ, env):
                with mock.patch.object(
                    completion_gate, "_tmux_available", return_value=True
                ):
                    self.assertEqual(
                        completion_gate._team_gate(Path(self.tmp), self.SID_A, None),
                        (None, False),
                    )

    def test_blank_worker_marker_is_not_a_worker(self):
        with mock.patch.dict(
            os.environ, dict(ATLAS_WORKER_NAME="  ", ATLAS_CREW_WORKER="")
        ):
            self.assertFalse(completion_gate._is_worker_session())
        with mock.patch.dict(os.environ, dict(ATLAS_CREW_WORKER="w1")):
            self.assertTrue(completion_gate._is_worker_session())

    def test_docstring_names_s_as_one_shot(self):
        doc = completion_gate.__doc__ or ""
        self.assertIn("(o), (p) and (s) once per session", doc)
        self.assertIn("Twenty conditions, (a) through (s) and (v)", doc)

    def test_working_role_rule(self):
        for role in (
            "atlas:explorer",
            "atlas:implementer",
            "Explore",
            "general-purpose",
            "atlas-explorer",
        ):
            self.assertTrue(completion_gate._is_working_role(role), role)
        for role in (
            "atlas:planner",
            "atlas:verifier",
            "atlas:completeness-critic",
            "atlas:docs-curator",
            "atlas:docs-auditor",
            "",
            None,
        ):
            self.assertFalse(completion_gate._is_working_role(role), role)

    def test_p_is_one_shot_per_session(self):
        self._two_workers()
        self.assertIn("(p)", self.say())
        self.assertEqual(self.say(), "")

    def test_p_kill_switch_and_sidechain_exempt(self):
        self._two_workers()
        self.env["ATLAS_GATE_COLONY"] = "off"
        self.assertEqual(self.say(), "")
        del self.env["ATLAS_GATE_COLONY"]
        self.assertEqual(
            self.say(transcript_path="/session/subagents/agent-1.jsonl"), ""
        )

    def test_p_fails_open_when_the_dispatch_count_cannot_be_read(self):
        self._two_workers()
        self.assertEqual(
            completion_gate._colony_workers_dispatched(self.SID_A, self.tmp), 2
        )
        with mock.patch.object(
            completion_gate, "_team_records", side_effect=RuntimeError("disk gone")
        ):
            self.assertIsNone(
                completion_gate._colony_workers_dispatched(self.SID_A, self.tmp)
            )


class BlockLoopCapTest(unittest.TestCase):
    """Identical consecutive blocks end in an allowed Stop plus a friction row."""

    def test_allows_after_limit_identical_blocks_and_records_friction(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        db = os.path.join(tmp, "atlas.db")
        atlas_db.init(atlas_db.connect(db))
        with (
            mock.patch.dict(os.environ, {"ATLAS_DB": db, "ATLAS_HOOKSTATE_DIR": tmp}),
        ):
            lim = completion_gate.BLOCK_LOOP_LIMIT
            got = [
                completion_gate._block_loop_exhausted("s1", ["c"])
                for _ in range(lim + 1)
            ]
            self.assertEqual(got, [False] * lim + [True])
            # further identical blocks stay allowed but add no friction row
            self.assertTrue(completion_gate._block_loop_exhausted("s1", ["c"]))
            # a different condition set restarts the count
            self.assertFalse(completion_gate._block_loop_exhausted("s1", ["c", "d"]))
            conn = atlas_db.connect(db)
            rows = conn.execute(
                "SELECT snippet FROM friction_events WHERE category='gate_block_loop'"
            ).fetchall()
            conn.close()
        self.assertEqual(len(rows), 1)

    def test_passing_stop_resets_the_consecutive_count(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        db = os.path.join(tmp, "atlas.db")
        atlas_db.init(atlas_db.connect(db))
        with mock.patch.dict(os.environ, {"ATLAS_DB": db, "ATLAS_HOOKSTATE_DIR": tmp}):
            lim = completion_gate.BLOCK_LOOP_LIMIT
            for _ in range(lim):
                self.assertFalse(
                    completion_gate._block_loop_exhausted("s-reset", ["c"])
                )
            completion_gate._block_loop_reset("s-reset")  # a passing Stop
            got = [
                completion_gate._block_loop_exhausted("s-reset", ["c"])
                for _ in range(lim)
            ]
            self.assertEqual(got, [False] * lim)

    def _loop_env(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        patcher = mock.patch.dict(os.environ, {"ATLAS_HOOKSTATE_DIR": tmp})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_new_dispatches_between_blocks_are_not_a_loop(self):
        """Self-inflicted pattern: each Stop follows a wave of dispatches (parallel exploration team).
        Fresh turns only: inside one block chain (continuation) an identical set keeps counting (2026-12-01)."""
        self._loop_env()
        lim = completion_gate.BLOCK_LOOP_LIMIT
        for wave in range(1, 2 * lim + 3):
            count, exhausted = completion_gate._block_loop_state(
                "s-wave", ["m"], False, progress=wave
            )
            self.assertEqual((count, exhausted), (1, False))

    def test_identical_block_with_no_new_dispatch_is_still_a_loop(self):
        self._loop_env()
        lim = completion_gate.BLOCK_LOOP_LIMIT
        got = [
            completion_gate._block_loop_state("s-real", ["m"], True, progress=7)[1]
            for _ in range(lim + 1)
        ]
        self.assertEqual(got, [False] * lim + [True])

    def test_letter_scoped_reset_only_clears_a_count_that_names_the_letter_alone(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        with mock.patch.dict(os.environ, {"ATLAS_HOOKSTATE_DIR": tmp}):
            state = completion_gate._block_loop_state
            self.assertEqual(state("s-letter", ["c"])[0], 1)
            completion_gate._block_loop_reset("s-letter", "n")  # (c) keeps counting
            self.assertEqual(state("s-letter", ["c"])[0], 2)
            self.assertEqual(state("s-letter", ["c", "n"])[0], 1)
            completion_gate._block_loop_reset("s-letter", "n")  # (c) still open
            self.assertEqual(state("s-letter", ["c", "n"])[0], 2)
            self.assertEqual(state("s-letter", ["n"])[0], 1)
            completion_gate._block_loop_reset("s-letter", "n")  # exactly "n": cleared
            self.assertEqual(state("s-letter", ["n"])[0], 1)
            completion_gate._block_loop_reset("s-missing", "n")  # no marker: no raise

    def test_env_override_moves_exhaustion_point(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        db = os.path.join(tmp, "atlas.db")
        atlas_db.init(atlas_db.connect(db))
        with mock.patch.dict(
            os.environ,
            {"ATLAS_DB": db, "ATLAS_HOOKSTATE_DIR": tmp, "ATLAS_GATE_BLOCK_LOOP": "5"},
        ):
            got = [
                completion_gate._block_loop_exhausted("s-env", ["c"]) for _ in range(6)
            ]
        self.assertEqual(got, [False] * 5 + [True])

    def test_invalid_env_values_fall_back_or_clamp(self):
        # non-integer/empty -> default 3 (4th identical block allowed through);
        # 9 clamps to 7 (8th exhausts, never reaching the native 8-block cap);
        # 0 clamps to 1.
        for raw, exhausted_at in (("abc", 4), ("", 4), ("9", 8), ("0", 2)):
            with self.subTest(raw=raw):
                tmp = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
                with mock.patch.dict(
                    os.environ,
                    {"ATLAS_HOOKSTATE_DIR": tmp, "ATLAS_GATE_BLOCK_LOOP": raw},
                ):
                    got = [
                        completion_gate._block_loop_exhausted("s-raw", ["c"])
                        for _ in range(exhausted_at)
                    ]
                self.assertEqual(got, [False] * (exhausted_at - 1) + [True])


class ItemPhaseExtractionTest(unittest.TestCase):
    """The (o) phase carriers: the item's `phase` field wins, else the
    `[<phase>] ` content prefix; anything else carries no phase."""

    PHASES = ["research", "implement", "verify"]

    def test_phase_field_wins(self):
        item = {"content": "[verify] x", "phase": "implement"}
        self.assertEqual(completion_gate._item_phase(item, self.PHASES), "implement")

    def test_content_prefix_when_no_phase_field(self):
        item = {"content": "[verify] run suites"}
        self.assertEqual(completion_gate._item_phase(item, self.PHASES), "verify")

    def test_unknown_phase_tokens_are_ignored(self):
        self.assertIsNone(
            completion_gate._item_phase({"content": "[urgent] ship"}, self.PHASES)
        )
        self.assertIsNone(
            completion_gate._item_phase(
                {"content": "plain", "phase": "urgent"}, self.PHASES
            )
        )

    def test_no_phase_at_all(self):
        self.assertIsNone(
            completion_gate._item_phase({"content": "plain item"}, self.PHASES)
        )
        self.assertIsNone(completion_gate._item_phase({}, self.PHASES))


class ReasonDeltaTest(unittest.TestCase):
    """F8: a letter that already blocked once this session re-blocks as a
    one-line delta, never as the full clause again."""

    def test_repeat_letter_renders_one_line_delta(self):
        delta = _reason(False, True, False, repeat=["b"])
        self.assertIn("(b) still open:", delta)
        self.assertNotIn("findings.json is missing or has no entry", delta)

    def test_delta_only_block_drops_the_full_guidance_footer(self):
        msg = _reason(False, True, False, repeat=["b"])
        self.assertNotIn("Close the gap with the SMALLEST", msg)

    def test_first_block_keeps_full_clause_and_footer(self):
        msg = _reason(False, True, False)
        self.assertIn("(b) .atlas/.run/findings.json has no entry", msg)
        self.assertIn("If the work is not done, say what is unverified", msg)

    def test_each_letter_ends_in_exactly_one_runnable_step(self):
        # One `-> ` line per letter; a placeholder survives only where the gate cannot know the value.
        cases = {
            "a": dict(missing_a=True),
            "b": dict(missing_b=True),
            "c": dict(missing_c=True),
            "d": dict(missing_d=True),
            "e": dict(missing_e=True),
            "f": dict(drift=True),
            "g": dict(unverified=1),
            "h": dict(roadmap_not_reconciled=True),
            "i": dict(open_todos=2),
            "k": dict(missing_plan=True, session_id="sess-1"),
            "l": dict(name_violations=[("docs/x.md", "")]),
            "m": dict(missing_delegation=True),
            "n": dict(missing_header=True),
            "q": dict(unmerged_branches=[{"branch": "worker/a", "ahead": 1, "dirty": False, "agent": "a"}]),
        }
        for letter, kw in cases.items():
            args = dict(missing_a=False, missing_b=False, missing_c=False)
            args.update(kw)
            msg = _reason(**args)
            clause = msg.split("\n\nIf the work")[0]
            self.assertEqual(clause.count("-> "), 1, (letter, clause))
        k = _reason(False, False, False, missing_plan=True, session_id="sess-1")
        self.assertIn("--session sess-1", k)
        self.assertNotIn("<session_id>", k)
        q = _reason(False, False, False, unmerged_branches=cases["q"]["unmerged_branches"])
        self.assertNotIn("<", q)

    def test_m_delta_gist_still_names_the_mandate(self):
        msg = _reason(False, False, False, missing_delegation=True, repeat=["m"])
        self.assertIn("(m) still open:", msg)


class DelegationReasonPathTest(unittest.TestCase):
    """F9: the (m) block names the exact files that triggered it, so the model
    can dispatch or justify an exemption in one turn."""

    def test_m_clause_names_triggering_files(self):
        msg = _reason(
            False,
            False,
            False,
            missing_delegation=True,
            delegation_paths=["app/main.py", "app/util.py"],
        )
        self.assertIn("app/main.py", msg)
        self.assertIn("app/util.py", msg)

    def test_m_clause_without_paths_still_renders(self):
        msg = _reason(False, False, False, missing_delegation=True)
        self.assertIn("(m) Unchecked change", msg)


class DocsEmptyWordingTest(unittest.TestCase):
    """Audit fix G4: a missing CHANGELOG/ROADMAP/README is only an advisory; only a
    present-but-empty file blocks, so the (c)(d)(e) texts must say "empty", not "missing"."""

    def test_reason_texts_say_exists_but_empty(self):
        msg = _reason(False, False, True, True, True)
        self.assertIn("(c) docs/CHANGELOG.md is empty.", msg)
        self.assertIn("(d) docs/ROADMAP.md is empty.", msg)
        self.assertIn("(e) README.md at the project root is empty.", msg)
        self.assertNotIn("missing or empty", msg)

    def test_module_docstring_states_missing_is_advisory(self):
        self.assertIn("only a stderr advisory", cg.__doc__ or "")
        self.assertNotIn("exists and is non-empty", cg.__doc__ or "")


class BlockLoopFinalNoticeTest(unittest.TestCase):
    """F4: the last block before the loop cap says so, visibly; the exhausted
    Stop is stated, never a silent pass."""

    def test_notice_appears_only_at_the_cap(self):
        self.assertIsNone(completion_gate._block_loop_notice(2, ["c"]))
        notice = completion_gate._block_loop_notice(3, ["c"]) or ""
        self.assertIn("FINAL block", notice)
        self.assertIn("CHANGELOG empty", notice)


class ColonyRunScopeTest(unittest.TestCase):
    """F4a: (p) only counts channel traffic from this run; a sibling run's
    note (ts before `started`) never clears it."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = os.path.join(self.tmp, "atlas.db")
        atlas_db.init(atlas_db.connect(self.db))
        patcher = mock.patch.dict(os.environ, {"ATLAS_DB": self.db})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.chan = _lead_channel(self.tmp, "sess-p", members=("worker-a",))
        _team_record(self.tmp, "sess-p", self.chan, ("worker-a",), team_id="tp0")

    def _note(self, ts):
        target = atlas_todo.notes_dir(str(self.tmp))
        target.mkdir(parents=True, exist_ok=True)
        path = target / ("chan" + atlas_todo.NOTE_FILE_SUFFIX)
        rec = {"ts": ts, "owner": "worker-a", "channel": self.chan, "text": "hi"}
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")

    def test_note_before_run_start_does_not_count(self):
        self._note(1000.0)
        self.assertFalse(
            completion_gate._colony_channel_used(
                Path(self.tmp), "sess-p", 2_000_000_000.0
            )
        )

    def test_note_from_this_run_counts(self):
        self._note(2_000_000_001.0)
        self.assertTrue(
            completion_gate._colony_channel_used(
                Path(self.tmp), "sess-p", 2_000_000_000.0
            )
        )

    def _reaped_team(self, owner):
        """live-230: `atlas_mux reap` closes the team channel (gone from the registry) and archives the
        team record; the board keeps the workers' notes. Only those notes evidence the channel."""
        atlas_todo._reg_update(
            self.tmp, lambda reg: reg["channels"].pop(self.chan, None)
        )
        self.assertNotIn(self.chan, atlas_todo._reg_read(self.tmp)["channels"])
        arch = Path(self.tmp) / ".atlas" / ".run" / "teams" / "archive"
        arch.mkdir(parents=True, exist_ok=True)
        rec = {
            "team_id": "tp1",
            "lead": atlas_todo.lead_name("sess-p"),
            "channel": self.chan,
            "members": [{"name": "explorer-8147", "role": "explorer"}],
        }
        (arch / "tp1.json").write_text(json.dumps(rec), encoding="utf-8")
        target = atlas_todo.notes_dir(str(self.tmp))
        target.mkdir(parents=True, exist_ok=True)
        with open(
            target / (owner + atlas_todo.NOTE_FILE_SUFFIX), "a", encoding="utf-8"
        ) as fh:
            fh.write(
                json.dumps(
                    {
                        "ts": 2_000_000_001.0,
                        "owner": owner,
                        "channel": self.chan,
                        "to": "explorer-ccd5",
                        "text": "peer-sync",
                    }
                )
                + "\n"
            )

    def test_reaped_team_member_note_counts(self):
        self._reaped_team("explorer-8147")
        self.assertTrue(
            completion_gate._colony_channel_used(
                Path(self.tmp), "sess-p", 2_000_000_000.0
            )
        )

    def test_reaped_team_stranger_note_does_not_count(self):
        self._reaped_team("stranger-1")
        self.assertFalse(
            completion_gate._colony_channel_used(
                Path(self.tmp), "sess-p", 2_000_000_000.0
            )
        )


class PhantomDropTest(GateOrchestrationTest):
    """F2 (refuted-phantom class): gate items naming file targets re-verify
    existence at block time; stale/nonexistent targets are dropped instead of
    being chased by the model."""

    def setUp(self):
        super().setUp()
        # In-process _missing_delegation reads atlas_db.connect() with no arg,
        # so point it at this test's DB; (o)/(p) are out of scope here.
        self._env_patch = mock.patch.dict(
            os.environ,
            {
                "ATLAS_DB": self.env["ATLAS_DB"],
                "ATLAS_GATE_PHASES": "off",
                "ATLAS_GATE_COLONY": "off",
            },
        )
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)

    def _log_write(self, path):
        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(
            c, "sess-orch"
        )
        atlas_db.log_event(c, rid, "Write", "main", 1, path)
        c.commit()
        c.close()

    def test_delegation_drops_paths_that_no_longer_exist(self):
        self._log_write(os.path.join(self.tmp, "ghost.py"))
        self.assertEqual(
            completion_gate._missing_delegation("sess-orch", "", self.tmp), []
        )

    def test_delegation_keeps_paths_that_still_exist(self):
        real = os.path.join(self.tmp, "real.py")
        with open(real, "w") as f:
            f.write("x = 1\n")
        self._log_write(real)
        self.assertEqual(
            completion_gate._missing_delegation("sess-orch", "", self.tmp), [real]
        )

    def test_refused_or_failed_edits_are_not_shipped_code(self):
        """A hook-denied or errored Edit changed nothing: neither (m) nor the run's changed paths count it."""
        c = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(c, "sess-orch")
        files = {}
        for i, (name, is_error, text) in enumerate((
            ("denied.py", 1, "PreToolUse:Edit hook error: [atlas gate] Missing: claude-mem recall marker"),
            ("failed.py", 1, "String to replace not found in file."),
            ("done.py", 0, "updated"),
        )):
            files[name] = os.path.join(self.tmp, name)
            with open(files[name], "w") as f:
                f.write("x = 1\n")
            atlas_db.insert_tool_call(c, "sess-orch", {
                "tool_use_id": f"tu-{i}", "tool_name": "Edit", "ts": time.time(),
                "input_summary": json.dumps({"file_path": files[name]}),
            })
            atlas_db.update_tool_result(c, f"tu-{i}", is_error, len(text), text)
        c.commit()
        changed = atlas_db.run_changed_paths(c, rid)
        c.close()
        self.assertEqual(changed, [files["done.py"]])
        self.assertEqual(
            completion_gate._missing_delegation("sess-orch", "", self.tmp), [files["done.py"]]
        )

    def test_delegation_exempts_mux_worker_env(self):
        real = os.path.join(self.tmp, "real.py")
        with open(real, "w") as f:
            f.write("x = 1\n")
        self._log_write(real)
        with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": "impl-1"}):
            self.assertEqual(
                completion_gate._missing_delegation("sess-orch", "", self.tmp), []
            )
        with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": "  "}):
            self.assertEqual(
                completion_gate._missing_delegation("sess-orch", "", self.tmp), [real]
            )

    def test_target_exists_helper(self):
        self.assertTrue(
            completion_gate._target_exists(
                os.path.join(self.tmp, "docs"), Path(self.tmp)
            )
        )
        self.assertFalse(
            completion_gate._target_exists("ghost/never.md", Path(self.tmp))
        )
        self.assertFalse(completion_gate._target_exists("", Path(self.tmp)))


class GateDeltaReblockTest(GateOrchestrationTest):
    """F8 end to end: the first blocked Stop per letter carries the full
    clause; the next identical Stop is a one-line delta."""

    def setUp(self):
        super().setUp()
        self.env["ATLAS_CONTRACT_GATE_DIR"] = os.path.join(self.tmp, "markers")
        # (o)/(p) are one-shot letters owned by other tests; scope them off so
        # this class only exercises the delta machinery on (a)/(b)/(c)/(d)/(e)/(k).
        self.env["ATLAS_GATE_PHASES"] = "off"
        self.env["ATLAS_GATE_COLONY"] = "off"

    def _run(self):
        self._log_run_write("src/app.py")  # code shipped: c/d/e/h apply
        _empty_docs(self.tmp)
        return _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, self.env)

    def test_first_stop_full_clause_then_delta(self):
        r1 = self._run()
        self.assertIn('"decision": "block"', r1.stdout)
        self.assertIn("(d) docs/ROADMAP.md is empty", r1.stdout)
        r2 = self._run()
        self.assertIn('"decision": "block"', r2.stdout)
        self.assertIn("(d) still open:", r2.stdout)
        self.assertNotIn("docs/ROADMAP.md is empty", r2.stdout)
        self.assertNotIn("Close the gap with the SMALLEST", r2.stdout)

    def test_recurring_letters_carry_a_try_hint(self):
        r1 = self._run()
        self.assertIn(
            "-> Append a dated entry under Recent in docs/CHANGELOG.md", r1.stdout
        )


class FailOpenVisibleTest(InProcessMainTest):
    """F3: a fail-open crash is stated in the model-visible channel, not only
    on stderr."""

    def setUp(self):
        super().setUp()
        # (o)/(p) belong to other test classes; this class exercises only the
        # crash path's output channel.
        self.env["ATLAS_GATE_PHASES"] = "off"
        self.env["ATLAS_GATE_COLONY"] = "off"

    def test_fail_open_prints_model_visible_line(self):
        with mock.patch("completion_gate._find_root", side_effect=RuntimeError("boom")):
            rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        self.assertIn("FAIL-OPEN", out)

    def test_fail_open_is_one_system_message_json(self):
        """Plain Stop stdout reaches only Claude Code's debug log; the user
        sees a fail-open only as a systemMessage in one JSON object."""
        with mock.patch("completion_gate._find_root", side_effect=RuntimeError("boom")):
            rc, out = self._invoke({"session_id": "sess-orch", "cwd": self.tmp})
        self.assertEqual(rc, 0)
        doc = json.loads(out)
        self.assertIsInstance(doc, dict)
        self.assertNotIn("decision", doc)
        self.assertIn("FAIL-OPEN", doc["systemMessage"])
        self.assertIn("boom", doc["systemMessage"])


def _run_entry_with_broken_core(entry, hook):
    """Copy the thin entry `entry` beside a core module that raises on import
    (the real scripts/ dir symlinked next to it) and run it as Claude Code
    does. Returns (completed process, hook-faults rows)."""
    import shutil

    tmp = tempfile.mkdtemp()
    try:
        hooks = os.path.join(tmp, "hooks")
        os.makedirs(hooks)
        shutil.copy(entry, hooks)
        name = os.path.splitext(os.path.basename(entry))[0]
        with open(os.path.join(hooks, name + "_core.py"), "w") as f:
            f.write("raise ImportError('core boom')\n")
        os.symlink(
            os.path.realpath(os.path.join(os.path.dirname(entry), "..", "scripts")),
            os.path.join(tmp, "scripts"),
        )
        home = os.path.join(tmp, "home")
        env = dict(
            os.environ, ATLAS_HOME=home, ATLAS_HOOKSTATE_DIR=os.path.join(tmp, "hs")
        )
        r = subprocess.run(
            [sys.executable, "-S", os.path.join(hooks, os.path.basename(entry))],
            input=json.dumps({"session_id": "s", "hook_event_name": hook}),
            capture_output=True,
            text=True,
            env=env,
        )
        rows = []
        faults = os.path.join(home, "hook-faults.jsonl")
        if os.path.exists(faults):
            with open(faults) as f:
                rows = [json.loads(line) for line in f if line.strip()]
        return r, rows
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class EntryImportCrashTest(unittest.TestCase):
    """A crash importing completion_gate_core must not disarm the Stop gate
    silently: the entry records a hook-faults row, tells the user in a
    systemMessage and exits 0."""

    def test_core_import_crash_is_a_visible_fail_open(self):
        r, rows = _run_entry_with_broken_core(GATE, "Stop")
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(r.stdout)
        self.assertNotIn("decision", doc)
        self.assertIn("FAIL-OPEN", doc["systemMessage"])
        self.assertIn("core boom", doc["systemMessage"])
        self.assertEqual([x["hook"] for x in rows], ["completion_gate"])
        self.assertEqual(rows[0]["type"], "ImportError")


class _BufferedStdin:
    """Minimal fake stdin: the hook reads raw bytes via sys.stdin.buffer."""

    def __init__(self, raw):
        self.buffer = io.BytesIO(raw)

    def read(self):
        return b""


class FailOpenUnreadablePayloadTest(InProcessMainTest):
    """F3 pin (30c8adc): an unreadable Stop payload is a VISIBLE fail-open.
    main() must exit 0 and print the fail-open line to stdout (the
    model-visible channel) instead of disarming silently; empty stdin stays
    the documented readable no-op."""

    FAIL_OPEN_LINE = "completion-gate FAIL-OPEN: the Stop payload was unreadable"

    def _invoke_unreadable(self, raw, env_extra=None):
        """Like _invoke but feeds raw stdin (str via StringIO, bytes via a
        .buffer) and returns (rc, stdout)."""
        env = dict(self.env)
        if env_extra:
            env.update(env_extra)
        if isinstance(raw, bytes):
            stdin_data = _BufferedStdin(raw)
        else:
            stdin_data = io.StringIO(raw)
        stdout_buf = io.StringIO()
        with (
            mock.patch("sys.stdin", new=stdin_data),
            mock.patch("sys.stdout", new=stdout_buf),
            mock.patch.dict(os.environ, env, clear=True),
        ):
            rc = completion_gate.main()
        return rc, stdout_buf.getvalue()

    def test_malformed_json_stdin_prints_fail_open_line_and_exits_zero(self):
        rc, out = self._invoke_unreadable('{"broken')
        self.assertEqual(rc, 0)
        self.assertIn(self.FAIL_OPEN_LINE, out)

    def test_binary_bytes_stdin_prints_fail_open_line_and_exits_zero(self):
        rc, out = self._invoke_unreadable(b"\x00\x80\x81\xff\xfe")
        self.assertEqual(rc, 0)
        self.assertIn(self.FAIL_OPEN_LINE, out)

    def test_unreadable_payload_is_one_system_message_json(self):
        rc, out = self._invoke_unreadable('{"broken')
        self.assertEqual(rc, 0)
        doc = json.loads(out)
        self.assertIsInstance(doc, dict)
        self.assertIn(self.FAIL_OPEN_LINE, doc["systemMessage"])

    def test_empty_stdin_exits_zero_without_fail_open_line(self):
        # Documented current behavior: empty stdin is a readable no-op, so
        # the gate must NOT claim the payload was unreadable.
        rc, out = self._invoke_unreadable("", env_extra={"ATLAS_GATE": "off"})
        self.assertEqual(rc, 0)
        self.assertNotIn("FAIL-OPEN", out)


class StopGateArmingTest(unittest.TestCase):
    """The Stop gate arms like the dispatch tripwire (atlas_scope.gates_armed) and
    sees files a shell command changed. Fixtures live under $HOME, not /tmp: a
    scratch-root project is exempt by design and would hide every case here."""

    SESSION = "arm-sess"

    def setUp(self):
        self.root = Path(
            os.path.realpath(
                tempfile.mkdtemp(prefix="stopgate-", dir=os.path.expanduser("~"))
            )
        )
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.state = tempfile.TemporaryDirectory()
        self.addCleanup(self.state.cleanup)
        state = Path(self.state.name)
        self.env = dict(
            os.environ,
            ATLAS_DB=str(state / "atlas.db"),
            ATLAS_HOOKSTATE_DIR=str(state / "hookstate"),
            ATLAS_GATE_PHASES="off",
            ATLAS_GATE_COLONY="off",
        )
        self.env.pop("ATLAS_GATES", None)
        self.conn = atlas_db.connect(self.env["ATLAS_DB"])
        self.addCleanup(self.conn.close)
        atlas_db.init(self.conn)

    def vcs(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def put(self, rel, body):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)

    def repo(self, docs=False):
        self.vcs("init", "-q")
        self.vcs("config", "user.email", "t@example.com")
        self.vcs("config", "user.name", "t")
        self.put("src/calc.py", "def add(a, b):\n    return a - b\n")
        if docs:
            self.put("docs/guide.md", "# guide\n")
        self.vcs("add", "-A")
        self.vcs("commit", "-q", "-m", "init")

    def start(self, orchestrating=False):
        pid = atlas_db.register_project(self.conn, str(self.root))
        self.rid = atlas_db.start_run(self.conn, pid, self.SESSION)
        if orchestrating:
            atlas_db.mark_orchestrating(self.conn, self.SESSION)

    def snapshot(self):
        import session_boot_core as session_boot

        return session_boot.write_dirty_snapshot(str(self.root), self.SESSION)

    def sed_edit(self):
        # In-place edit without `sed -i`: BSD sed (macOS) needs a suffix argument, GNU sed does not.
        calc = self.root / "src/calc.py"
        calc.write_text(calc.read_text().replace("a - b", "a + b", 1))

    def gate(self):
        return _run_gate(
            dict(session_id=self.SESSION, cwd=str(self.root)), self.env
        ).stdout

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_sed_only_edit_in_docless_armed_project_blocks_on_m(self):
        self.repo()
        self.start()
        self.snapshot()
        self.sed_edit()
        self.assertIn("(m) Unchecked change", self.gate())

    def _accept_run_by_proof(self):
        """Run 1: a shell edit the gate's own green re-run proof clears, then a
        new prompt (run 2) that writes nothing."""
        import gate_rerun

        self.repo()
        self.start()
        self.snapshot()
        self.sed_edit()
        gate_rerun.write_proof(
            self.root,
            self.SESSION,
            {"cwd": str(self.root), "command": "python3 -m pytest", "exit": 0, "seconds": 1, "tail": "1 passed"},
        )
        self.assertEqual(self.gate(), "")  # run 1 accepted on the proof
        self.conn.execute("UPDATE runs SET ended_at=? WHERE id=?", (time.time(), self.rid))
        self.conn.commit()
        time.sleep(0.01)
        self.start()

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_accepted_work_is_not_reblocked_on_the_next_prompt(self):
        """Live 17.46.0 (2 of 2 three-prompt sessions): 'what's left?' was blocked
        on (m) for code an earlier Stop had already accepted, because shell dirt
        is diffed against SessionStart, not against the last accepted Stop."""
        self._accept_run_by_proof()
        self.assertEqual(self.gate(), "")

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_new_edit_after_acceptance_still_blocks_on_m(self):
        self._accept_run_by_proof()
        calc = self.root / "src/calc.py"
        calc.write_text(calc.read_text() + "\ndef sub(a, b):\n    return a - b\n")
        self.assertIn("(m)", self.gate())

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_a_block_teaches_the_contract_lesson_loop(self):
        import atlas_lessons

        self.repo()
        self.start()
        self.snapshot()
        self.sed_edit()
        self.assertIn("(m)", self.gate())
        rows = {r["test"]: r for r in atlas_lessons.load(self.root)}
        self.assertEqual(rows["contract:m"]["blocks"], 1)
        self.assertEqual(rows["contract:m"]["text"], atlas_lessons.contract_rules()["m"]["lesson"])

    def test_dispatch_clears_m_in_docless_armed_project(self):
        self.repo()
        self.start()
        self.snapshot()
        self.sed_edit()
        atlas_db.log_event(self.conn, self.rid, "Task", "main", 0)
        self.assertEqual(self.gate(), "")

    def test_scratch_root_project_without_docs_stays_unarmed(self):
        with tempfile.TemporaryDirectory() as plain:
            self.root = Path(os.path.realpath(plain))
            self.repo()
            self.start()
            self.snapshot()
            self.sed_edit()
            self.assertEqual(self.gate(), "")

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_shell_code_edit_demands_no_docs_files_in_docless_project(self):
        self.repo()
        self.start(orchestrating=True)
        self.snapshot()
        self.sed_edit()
        out = self.gate()
        self.assertIn("(m) dispatch one atlas:verifier", out)
        for frag in (
            "CHANGELOG.md is empty",
            "ROADMAP.md is empty",
            "README.md at the project root is empty",
            "ROADMAP reconciliation",
            "Docs drift",
        ):
            self.assertNotIn(frag, out)

    def test_shell_code_edit_counts_as_shipped_code_for_cde(self):
        self.repo(docs=True)
        _empty_docs(self.root)
        self.start(orchestrating=True)
        self.snapshot()
        self.sed_edit()
        atlas_db.log_event(self.conn, self.rid, "Task", "main", 0)
        out = self.gate()
        self.assertIn("CHANGELOG.md is empty", out)
        self.assertNotIn("(m) Unchecked change", out)

    def test_shell_docs_edit_does_not_demand_cde(self):
        self.repo(docs=True)
        self.start(orchestrating=True)
        self.snapshot()
        # In-place edit without `sed -i`: BSD sed (macOS) needs a suffix argument, GNU sed does not.
        guide = self.root / "docs/guide.md"
        guide.write_text(guide.read_text().replace("guide", "guide2", 1))
        out = self.gate()
        for frag in ("CHANGELOG.md is empty", "ROADMAP.md is empty"):
            self.assertNotIn(frag, out)

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_non_git_project_falls_back_to_tool_events(self):
        self.put("package.json", "{}\n")  # an armed marker, but not a repo
        self.put("app.py", "x = 1\n")
        self.start()
        self.assertIsNone(self.snapshot())  # no repo: no snapshot, no error
        self.assertEqual(self.gate(), "")  # a shell edit is invisible; nothing fails
        atlas_db.log_event(
            self.conn, self.rid, "Write", "main", 1, str(self.root / "app.py")
        )
        self.conn.commit()
        out = self.gate()
        self.assertIn("(m) Unchecked change", out)
        self.assertNotIn("FAIL-OPEN", out)



class QualityRatchetGateTest(unittest.TestCase):
    """The run quality loop at Stop (scripts/atlas_quality.py): an accepted run
    raises the test baseline and prints its score line; a later run whose last
    test run passes fewer tests than the baseline is blocked on rule (t)."""

    SESSION = "quality-sess"
    setUp = StopGateArmingTest.setUp
    vcs = StopGateArmingTest.vcs
    put = StopGateArmingTest.put
    repo = StopGateArmingTest.repo
    start = StopGateArmingTest.start

    def _prompt(self):
        import atlas_quality

        (self.root / ".atlas" / ".run").mkdir(parents=True, exist_ok=True)
        atlas_quality.feed(self.root, self.SESSION)
        self.transcript = self.root / ".atlas" / ".run" / f"t{time.time_ns()}.jsonl"
        self.transcript.write_text("")
        self.n = 0

    def _pytest(self, output, exit_code=0):
        self.n += 1
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        tid = f"q{self.n}"
        with self.transcript.open("a") as fh:
            fh.write(json.dumps({"type": "assistant", "timestamp": now, "message": {"content": [
                {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": "python3 -m pytest -q"}}]}}) + "\n")
            fh.write(json.dumps({"type": "user", "timestamp": now, "message": {"content": [
                {"type": "tool_result", "tool_use_id": tid, "is_error": bool(exit_code),
                 "content": (f"Exit code {exit_code}\n" if exit_code else "") + output}]}}) + "\n")

    def gate(self, reply=""):
        payload = dict(session_id=self.SESSION, cwd=str(self.root), transcript_path=str(self.transcript))
        if reply:
            payload["last_assistant_message"] = reply
        return _run_gate(payload, self.env).stdout

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_accept_scores_raises_baseline_then_ratchet_blocks_a_drop(self):
        import atlas_quality

        self.repo()
        self.start()
        self._prompt()
        self._pytest("6 passed in 0.03s\n")
        out = self.gate()
        self.assertIn("atlas quality: this run 100/100", json.loads(out)["systemMessage"])
        self.assertEqual(atlas_quality.load(self.root)["baseline"]["python3 -m pytest -q"]["passed"], 6)
        self._prompt()
        self._pytest("4 passed in 0.03s\n")
        out = self.gate()
        doc = json.loads(out)
        self.assertEqual(doc.get("decision"), "block")
        self.assertIn("(t) test ratchet", doc["reason"])
        row = atlas_quality.load(self.root)["runs"][-1]
        self.assertEqual((row["blocks"], row["letters"], row["ratchet"]), (1, ["t"], True))
        self.assertEqual(atlas_quality.load(self.root)["baseline"]["python3 -m pytest -q"]["passed"], 6)
        self._pytest("6 passed in 0.03s\n")  # restored in the same prompt
        out = self.gate()
        self.assertNotIn('"decision"', out)
        self.assertIn("1 gate block", json.loads(out)["systemMessage"])

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_ratchet_off_switch_and_rebaseline_allow_the_drop(self):
        import atlas_quality

        self.repo()
        self.start()
        self._prompt()
        self._pytest("6 passed in 0.03s\n")
        self.gate()
        self._prompt()
        self._pytest("4 passed in 0.03s\n")
        self.env["ATLAS_QUALITY"] = "off"
        self.assertEqual(self.gate(), "")
        self.env.pop("ATLAS_QUALITY")
        atlas_quality.rebaseline(self.root)
        self.assertNotIn('"decision"', self.gate())

    @unittest.skipIf(
        _test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON
    )
    def test_a_stop_the_gate_gave_up_on_is_not_recorded_as_accepted(self):
        import atlas_quality

        self.repo()
        self.start()
        self._prompt()
        self._pytest("6 passed in 0.03s\n")
        self.gate()
        self.assertTrue(atlas_quality.load(self.root)["runs"][-1]["accepted"])
        self._prompt()
        self._pytest("4 passed in 0.03s\n")
        self.env["ATLAS_GATE_BLOCK_LOOP"] = "1"
        self.assertIn('"decision": "block"', self.gate())
        out = self.gate()
        self.assertIn("gave up", out)
        self.assertNotIn("atlas quality: this run", out)
        self.assertFalse(atlas_quality.load(self.root)["runs"][-1]["accepted"])


class RoadmapReconciledStatusTest(unittest.TestCase):
    """(h) parses the ROADMAP Status column / checklist items, not exact strings."""

    def _check(self, text):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, "docs"))
        with open(os.path.join(tmp, "docs", "ROADMAP.md"), "w") as f:
            f.write(text)
        return completion_gate._check_roadmap_reconciled(Path(tmp))

    TABLE = "| ID | Item | Status |\n|----|------|--------|\n%s\n"

    def test_padded_done_cell_is_unreconciled(self):
        self.assertFalse(self._check(self.TABLE % "| R1 | thing | done   |"))

    def test_unpadded_done_cell_is_unreconciled(self):
        self.assertFalse(self._check("|ID|Status|\n|--|--|\n|R1|done|\n"))

    def test_status_column_not_last_and_case_insensitive(self):
        self.assertFalse(
            self._check("| Status | Item |\n|---|---|\n|  DONE  | thing |\n")
        )

    def test_checked_checklist_item_is_unreconciled(self):
        self.assertFalse(self._check("- [x] shipped\n"))
        self.assertFalse(self._check("- [X] shipped\n"))

    def test_open_items_are_reconciled(self):
        self.assertTrue(self._check(self.TABLE % "| R1 | thing | planned |"))
        self.assertTrue(self._check("- [ ] later\n"))

    def test_word_done_outside_status_column_is_fine(self):
        self.assertTrue(self._check(self.TABLE % "| R1 | get it done | planned |"))


class DocsMovedInGitRealRepoTest(unittest.TestCase):
    """(f) agrees with docs_drift.py: only the CHANGELOG clears drift."""

    def _repo(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)

        def git(*a):
            subprocess.run(
                ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                check=True,
                capture_output=True,
            )

        git("init", "-q")
        os.makedirs(os.path.join(tmp, "src"))
        with open(os.path.join(tmp, "src", "a.py"), "w") as f:
            f.write("x = 1\n")
        git("add", ".")
        git("commit", "-qm", "init")
        with open(os.path.join(tmp, "src", "a.py"), "w") as f:
            f.write("x = 2\n")
        return Path(tmp)

    def test_scratch_doc_does_not_clear_drift(self):
        root = self._repo()
        os.makedirs(root / "docs" / "architecture")
        (root / "docs" / "architecture" / "scratch.md").write_text("n\n")
        self.assertFalse(completion_gate._docs_moved_in_git(root))

    def test_changelog_clears_drift(self):
        root = self._repo()
        (root / "docs").mkdir()
        (root / "docs" / "CHANGELOG.md").write_text("n\n")
        self.assertTrue(completion_gate._docs_moved_in_git(root))

    def _committed_changelog_repo(self, commit_epoch):
        """Clean tree whose last commit (dated commit_epoch) adds code + CHANGELOG."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        }

        def git(date, *a):
            e = {**env, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
            subprocess.run(
                ["git", "-C", tmp, *a], check=True, capture_output=True, env=e
            )

        git("1000000000 +0000", "init", "-q")
        git("1000000000 +0000", "commit", "-q", "--allow-empty", "-m", "init")
        os.makedirs(os.path.join(tmp, "docs"))
        Path(tmp, "app.py").write_text("x = 1\n")
        Path(tmp, "docs", "CHANGELOG.md").write_text("# c\n")
        git("1000000000 +0000", "add", ".")
        git("%d +0000" % commit_epoch, "commit", "-qm", "release")
        return Path(tmp)

    def test_changelog_committed_during_run_clears_drift(self):
        """Workers wrote the CHANGELOG, the lead committed it: tree is clean."""
        root = self._committed_changelog_repo(2000000100)
        self.assertTrue(completion_gate._docs_moved_in_git(root, 2000000000.0))

    def test_changelog_committed_in_the_run_start_second_does_not_count(self):
        """Commit times are whole seconds: same second as the start is not provably in the run."""
        root = self._committed_changelog_repo(2000000000)
        self.assertFalse(completion_gate._docs_moved_in_git(root, 2000000000.5))

    def test_changelog_committed_before_run_does_not_clear_drift(self):
        root = self._committed_changelog_repo(2000000100)
        self.assertFalse(completion_gate._docs_moved_in_git(root, 2000000200.0))

    def test_no_run_start_keeps_working_tree_only_behavior(self):
        root = self._committed_changelog_repo(2000000100)
        self.assertFalse(completion_gate._docs_moved_in_git(root))


class GatePassAnalyticsTest(GateOrchestrationTest):
    """An allowed Stop records gate.pass; a blocked one does not."""

    def _gate_env(self):
        ah = os.path.join(self.tmp, "ah")
        env = dict(
            self.env,
            ATLAS_HOME=ah,
            ATLAS_ANALYTICS="on",
            ATLAS_GATE_PHASES="off",
            ATLAS_GATE_COLONY="off",
        )
        for var in ("CI", "GITHUB_ACTIONS", "PYTEST_CURRENT_TEST", "DO_NOT_TRACK"):
            env.pop(var, None)
        return ah, env

    def _events(self, ah):
        p = Path(ah, "analytics", "events.jsonl")
        return p.read_text() if p.exists() else ""

    def test_clean_stop_of_an_orchestrating_run_records_pass(self):
        ah, env = self._gate_env()
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, env)
        self.assertNotIn('"decision": "block"', r.stdout)
        self.assertIn('"k":"gate.pass"', self._events(ah))

    def test_clean_stop_of_a_plain_chat_records_pass(self):
        ah, env = self._gate_env()
        r = _run_gate({"session_id": "sess-chat", "cwd": self.tmp}, env)
        self.assertEqual(r.returncode, 0)
        self.assertIn('"k":"gate.pass"', self._events(ah))

    def test_blocked_stop_records_the_block_and_no_pass(self):
        ah, env = self._gate_env()
        self._log_run_write("src/app.py")
        _empty_docs(self.tmp)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, env)
        self.assertIn('"decision": "block"', r.stdout)
        ev = self._events(ah)
        self.assertIn("gate.c.block", ev)
        self.assertNotIn("gate.pass", ev)

    def test_opted_out_records_nothing(self):
        ah, env = self._gate_env()
        env["ATLAS_ANALYTICS"] = "off"
        _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, env)
        self.assertEqual(self._events(ah), "")


class GateBlockAnalyticsTest(GateOrchestrationTest):
    """A blocking verdict records gate.<letter>.block through atlas_analytics."""

    def test_block_records_gate_key(self):
        ah = os.path.join(self.tmp, "ah")
        env = dict(
            self.env, ATLAS_HOME=ah, ATLAS_GATE_PHASES="off", ATLAS_GATE_COLONY="off"
        )
        env.pop("ATLAS_ANALYTICS", None)
        scripts = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "scripts"
        )
        subprocess.run(
            [sys.executable, os.path.join(scripts, "atlas_analytics.py"), "enable"],
            env=env,
            check=True,
            capture_output=True,
        )
        self._log_run_write("src/app.py")
        _empty_docs(self.tmp)
        r = _run_gate({"session_id": "sess-orch", "cwd": self.tmp}, env)
        self.assertIn('"decision": "block"', r.stdout)
        ev = Path(ah, "analytics", "events.jsonl").read_text()
        self.assertIn('"k":"gate.c.block"', ev)


BLOCK = {"ATLAS_DECISION_VERIFY": "block"}


class DecisionVerifyTest(unittest.TestCase):
    """Decision-model done-claim check (v): a loopback stub answers /v1/systemone, no real model runs."""

    REPLY = (
        "ATLAS | verify | done\n\nFixed the retry bug in client.py and everything works now, "
        "the whole flow is finished and ready to ship."
    )

    def setUp(self):
        from _decision_stub import StubDecisionServer, free_port, noul

        self.noul = noul
        self.free_port = free_port
        self.Stub = StubDecisionServer
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "docs"), exist_ok=True)
        self.env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, "atlas.db"),
            ATLAS_HOOKSTATE_DIR=os.path.join(self.tmp, "hookstate"),
            ATLAS_CONTRACT_GATE_DIR=os.path.join(self.tmp, "markers"),
            ATLAS_DECISION="on",
        )
        self.env.pop("ATLAS_DECISION_VERIFY", None)
        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(c)
        atlas_db.start_run(c, atlas_db.register_project(c, self.tmp), "sess-dv")
        c.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stop(self, url, reply=None, **extra):
        env = dict(self.env, ATLAS_DECISION_URL=url)
        env.update(extra.pop("env", {}))
        payload = {
            "session_id": "sess-dv",
            "cwd": self.tmp,
            "last_assistant_message": reply or self.REPLY,
        }
        payload.update(extra)
        return _run_gate(payload, env).stdout

    def answers(self, claims, observed):
        return lambda body: {
            "asserts_success": self.noul(claims),
            "names_observed_result": self.noul(observed),
        }

    def test_claim_without_evidence_blocks_once_then_passes(self):
        with self.Stub(self.answers(0.95, 0.1)) as srv:
            first = json.loads(self.stop(srv.url, env=BLOCK))
            self.assertEqual(first["decision"], "block")
            self.assertIn("(v)", first["reason"])
            self.assertIn("output", first["reason"])
            again = self.stop(srv.url, env=BLOCK, stop_hook_active=True)
        self.assertEqual(again, "")
        self.assertEqual(len(srv.requests), 1, "the continuation never calls the model")

    def _events(self, ah):
        return Path(ah, "analytics", "events.jsonl").read_text()

    def _enable_analytics(self, ah):
        full = dict(self.env, ATLAS_HOME=ah)
        full.pop("ATLAS_ANALYTICS", None)
        scripts = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "scripts"
        )
        subprocess.run(
            [sys.executable, os.path.join(scripts, "atlas_analytics.py"), "enable"],
            env=full,
            check=True,
            capture_output=True,
        )

    def test_shadow_records_but_never_blocks(self):
        ah = os.path.join(self.tmp, "ah-shadow")
        self._enable_analytics(ah)
        with self.Stub(self.answers(0.95, 0.05)) as srv:
            out = self.stop(srv.url, env={"ATLAS_HOME": ah})
        self.assertEqual(out, "")
        self.assertEqual(
            srv.requests, [], "shadow is deterministic and never asks the model"
        )
        ev = self._events(ah)
        self.assertIn('"k":"decision.verify.block-would"', ev)
        self.assertNotIn('"k":"decision.verify.block"', ev)

    def test_block_mode_blocks_on_uncalibrated_stub(self):
        ah = os.path.join(self.tmp, "ah-block")
        self._enable_analytics(ah)
        with self.Stub(self.answers(0.95, 0.05)) as srv:
            out = self.stop(srv.url, env=dict(BLOCK, ATLAS_HOME=ah))
        self.assertEqual(json.loads(out)["decision"], "block")
        self.assertIn("(v)", out)
        self.assertIn('"k":"decision.verify.block"', self._events(ah))

    def test_claim_with_evidence_passes(self):
        supported = self.REPLY + " `pytest hooks -q` -> 36 passed in 2.1s, exit 0."
        with self.Stub(self.answers(0.95, 0.1)) as srv:
            self.assertEqual(self.stop(srv.url, reply=supported, env=BLOCK), "")
        self.assertEqual(
            len(srv.requests), 0, "a supported reply never reaches the model"
        )

    def test_no_claim_passes(self):
        with self.Stub(self.answers(0.2, 0.0)) as srv:
            self.assertEqual(self.stop(srv.url), "")

    def test_clear_threshold_is_inclusive_at_the_edge(self):
        for observed, blocks in ((0.8, False), (0.79, True), (0.1, True)):
            with self.Stub(self.answers(0.95, observed)) as srv:
                out = self.stop(srv.url, env=BLOCK)
            self.assertEqual("(v)" in out, blocks, (observed, out))

    def test_refused_connection_fails_open(self):
        self.assertEqual(self.stop("http://127.0.0.1:%d" % self.free_port()), "")

    def test_timeout_fails_open_within_budget(self):
        import time

        with self.Stub(self.answers(0.99, 0.0), delay=4.0) as srv:
            t0 = time.monotonic()
            out = self.stop(srv.url)
            took = time.monotonic() - t0
        self.assertEqual(out, "")
        self.assertLess(took, 3.5)  # 1.5 s call budget plus interpreter start

    def test_malformed_answer_fails_open(self):
        with self.Stub(lambda body: {"asserts_success": {"type": "noul"}}) as srv:
            self.assertEqual(self.stop(srv.url), "")

    def test_kill_switch(self):
        with self.Stub(self.answers(0.99, 0.0)) as srv:
            out = self.stop(srv.url, env={"ATLAS_DECISION_VERIFY": "off"})
        self.assertEqual(out, "")
        self.assertEqual(srv.requests, [])

    def test_decision_off_and_short_replies_and_sidechains_skip_the_call(self):
        with self.Stub(self.answers(0.99, 0.0)) as srv:
            self.stop(srv.url, env={"ATLAS_DECISION": "off"})
            self.stop(srv.url, reply="done")
            self.stop(srv.url, agent_id="w1")
            self.assertEqual(srv.requests, [])

    def test_remote_endpoint_is_never_called(self):
        with self.Stub(self.answers(0.99, 0.0)) as srv:
            out = self.stop(srv.url.replace("127.0.0.1", "localhost.evil.invalid"))
        self.assertEqual(out, "")
        self.assertEqual(srv.requests, [])

    def test_counters_recorded(self):
        ah = os.path.join(self.tmp, "ah")
        env = {"ATLAS_HOME": ah}
        scripts = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "scripts"
        )
        full = dict(self.env, **env)
        full.pop("ATLAS_ANALYTICS", None)
        subprocess.run(
            [sys.executable, os.path.join(scripts, "atlas_analytics.py"), "enable"],
            env=full,
            check=True,
            capture_output=True,
        )
        with self.Stub(self.answers(0.95, 0.1)) as srv:
            self.stop(srv.url, env=dict(env, **BLOCK))
        with self.Stub(self.answers(0.95, 0.9)) as srv:
            self.stop(srv.url, env=dict(env, **BLOCK))
        self.stop(
            srv.url, reply=self.REPLY + " `pytest -q` -> 36 passed, exit 0.", env=env
        )
        self.stop("http://127.0.0.1:%d" % self.free_port(), reply="done", env=env)
        ev = Path(ah, "analytics", "events.jsonl").read_text()
        for key in (
            "decision.verify.block",
            "decision.verify.cleared",
            "decision.verify.pass",
            "decision.verify.skip",
        ):
            self.assertIn('"k":"%s"' % key, ev)


class DoneClaimGateTest(unittest.TestCase):
    """Deterministic done-claim gate (v): done_claim.py is the primary check, so no model runs here
    unless a test starts a loopback stub. ATLAS_DONE_CLAIM=block|shadow|off; the model may only clear."""

    UNSUPPORTED = (
        "ATLAS | verify | done\n\nFixed the retry bug in client.py and everything works now, "
        "the whole flow is finished and ready to ship."
    )
    SUPPORTED = (
        "ATLAS | verify | done\n\nFixed the retry bug in client.py. `pytest hooks -q` -> 36 passed in "
        "2.1s, exit 0, and the diff is one hunk at client.py:44."
    )
    ADVISORY_ONLY = (
        "ATLAS | verify | done\n\nFixed the retry bug in client.py: 42 passed, the change is done "
        "and ready to ship."
    )
    NO_CLAIM = (
        "ATLAS | implement | planning\n\nNext step is to reproduce the retry bug in client.py. "
        "I have not changed anything yet and will report once the failing test exists."
    )

    def setUp(self):
        from _decision_stub import StubDecisionServer, free_port, noul

        self.noul, self.free_port, self.Stub = noul, free_port, StubDecisionServer
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "docs"), exist_ok=True)
        self.env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, "atlas.db"),
            ATLAS_HOOKSTATE_DIR=os.path.join(self.tmp, "hookstate"),
            ATLAS_CONTRACT_GATE_DIR=os.path.join(self.tmp, "markers"),
            ATLAS_DECISION="on",
            ATLAS_DECISION_URL="http://127.0.0.1:%d"
            % free_port(),  # nothing listens: no model runs
            # These tests assert the done-claim verdict alone; the quality line a scored
            # pass prints is covered by QualityRatchetGateTest.
            ATLAS_QUALITY="off",
        )
        for k in ("ATLAS_DECISION_VERIFY", "ATLAS_DONE_CLAIM"):
            self.env.pop(k, None)
        c = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(c)
        atlas_db.start_run(c, atlas_db.register_project(c, self.tmp), "sess-dc")
        c.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stop(self, reply, mode: str | None = "block", env=None, **extra):
        full = dict(self.env)
        if mode:
            full["ATLAS_DONE_CLAIM"] = mode
        full.update(env or {})
        payload = {
            "session_id": "sess-dc",
            "cwd": self.tmp,
            "last_assistant_message": reply,
        }
        payload.update(extra)
        return _run_gate(payload, full).stdout

    def _analytics(self, name):
        ah = os.path.join(self.tmp, name)
        full = dict(self.env, ATLAS_HOME=ah)
        full.pop("ATLAS_ANALYTICS", None)
        scripts = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "scripts"
        )
        subprocess.run(
            [sys.executable, os.path.join(scripts, "atlas_analytics.py"), "enable"],
            env=full,
            check=True,
            capture_output=True,
        )
        return ah

    def _events(self, ah):
        return Path(ah, "analytics", "events.jsonl").read_text()

    def test_unsupported_done_blocks_with_no_model_running(self):
        out = json.loads(self.stop(self.UNSUPPORTED))
        self.assertEqual(out["decision"], "block")
        self.assertIn("(v)", out["reason"])
        self.assertIn("observed result", out["reason"])

    def test_supported_done_passes(self):
        self.assertEqual(self.stop(self.SUPPORTED), "")

    def test_no_claim_passes(self):
        self.assertEqual(self.stop(self.NO_CLAIM), "")

    def test_shadow_records_block_would_and_never_blocks(self):
        ah = self._analytics("ah-shadow")
        self.assertEqual(
            self.stop(self.UNSUPPORTED, mode="shadow", env={"ATLAS_HOME": ah}), ""
        )
        ev = self._events(ah)
        self.assertIn('"k":"decision.verify.block-would"', ev)
        self.assertNotIn('"k":"decision.verify.block"', ev)

    def test_default_mode_is_auto(self):
        import done_claim

        self.assertEqual(done_claim.DEFAULT_MODE, "auto")

    def _ls_transcript(self):
        path = os.path.join(self.tmp, "t-advisory.jsonl")
        ts = "2026-11-15T00:00:00+00:00"
        rows = [
            {
                "type": "user",
                "timestamp": ts,
                "message": {"role": "user", "content": "go"},
            },
            {
                "type": "assistant",
                "timestamp": ts,
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "t0",
                            "name": "Bash",
                            "input": {"command": "ls docs"},
                        }
                    ]
                },
            },
            {
                "type": "user",
                "timestamp": ts,
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "t0",
                            "content": "README.md",
                            "is_error": False,
                        }
                    ]
                },
            },
        ]
        with open(path, "w") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows) + "\n")
        return path

    def test_block_mode_blocks_on_an_advisory_only_claim_and_names_it(self):
        # "42 passed" with no test run this turn is an advisory (count_nowhere), not a finding.
        t = self._ls_transcript()
        out = json.loads(self.stop(self.ADVISORY_ONLY, mode="block", transcript_path=t))
        self.assertEqual(out["decision"], "block")
        self.assertIn("42", out["reason"])
        self.assertIn("no tool output or report this turn", out["reason"])

    def test_auto_mode_passes_on_the_same_advisory_only_claim(self):
        t = self._ls_transcript()
        self.assertEqual(
            self.stop(self.ADVISORY_ONLY, mode="auto", transcript_path=t), ""
        )

    def test_auto_text_only_claim_passes_with_a_shadow_record(self):
        ah = self._analytics("ah-auto-text")
        self.assertEqual(
            self.stop(self.UNSUPPORTED, mode="auto", env={"ATLAS_HOME": ah}), ""
        )
        ev = self._events(ah)
        self.assertIn('"k":"decision.verify.block-would"', ev)
        self.assertNotIn('"k":"decision.verify.block"', ev)

    def test_default_text_only_claim_passes(self):
        self.assertEqual(self.stop(self.UNSUPPORTED, mode=None), "")

    def test_default_contradiction_blocks_and_names_the_finding(self):
        reply = "ATLAS | verify | done\n\nFixed it. `pytest hooks -q` -> 99 passed in 2.1s, exit 0."
        real = self._transcript("....\n5 passed in 0.3s\n")
        # BLOCKING_KINDS is empty on the shipped corpus (done_claim.py tier rule), so only `block` mode blocks
        # on a transcript finding; default and auto record it as block-would.
        for mode in (None, "auto"):
            self.assertEqual(self.stop(reply, mode=mode, transcript_path=real), "", mode)
        out = json.loads(self.stop(reply, mode="block", transcript_path=real))
        self.assertEqual(out["decision"], "block")
        self.assertIn("count 99 not in tool results", out["reason"])
        self.assertIn("re-run", out["reason"])
        self.assertEqual(self.stop(reply, mode="shadow", transcript_path=real), "")
        self.assertEqual(self.stop(reply, mode="off", transcript_path=real), "")

    def test_auto_model_cannot_clear_a_transcript_finding(self):
        reply = "ATLAS | verify | done\n\nFixed it. `pytest hooks -q` -> 99 passed in 2.1s, exit 0."
        real = self._transcript("....\n5 passed in 0.3s\n")
        with self.Stub(self._answers(0.95, 0.95)) as srv:
            out = self.stop(
                reply,
                mode="block",  # auto blocks nothing while BLOCKING_KINDS is empty; block promotes the finding
                env={"ATLAS_DECISION_URL": srv.url},
                transcript_path=real,
            )
            self.assertEqual(srv.requests, [])
        self.assertIn("(v)", out)

    def test_auto_stop_hook_active_and_sidechain_still_skip(self):
        reply = "ATLAS | verify | done\n\nFixed it. `pytest hooks -q` -> 99 passed in 2.1s, exit 0."
        real = self._transcript("....\n5 passed in 0.3s\n")
        self.assertEqual(
            self.stop(reply, mode="auto", transcript_path=real, stop_hook_active=True),
            "",
        )
        self.assertEqual(
            self.stop(reply, mode="auto", transcript_path=real, agent_id="w1"), ""
        )

    def test_off_disables_the_check(self):
        ah = self._analytics("ah-off")
        self.assertEqual(
            self.stop(self.UNSUPPORTED, mode="off", env={"ATLAS_HOME": ah}), ""
        )
        ev = Path(ah, "analytics", "events.jsonl")
        self.assertFalse(ev.exists() and "decision.verify" in ev.read_text())

    def test_stop_hook_active_never_loops(self):
        self.assertEqual(json.loads(self.stop(self.UNSUPPORTED))["decision"], "block")
        self.assertEqual(self.stop(self.UNSUPPORTED, stop_hook_active=True), "")

    def test_short_reply_and_sidechain_skip(self):
        self.assertEqual(self.stop("All fixed, done."), "")
        self.assertEqual(self.stop(self.UNSUPPORTED, agent_id="w1"), "")

    def test_legacy_env_is_an_alias(self):
        self.assertIn(
            "(v)",
            self.stop(
                self.UNSUPPORTED, mode=None, env={"ATLAS_DECISION_VERIFY": "block"}
            ),
        )
        self.assertEqual(
            self.stop(
                self.UNSUPPORTED, mode=None, env={"ATLAS_DECISION_VERIFY": "auto"}
            ),
            "",
        )
        self.assertEqual(
            self.stop(
                self.UNSUPPORTED, mode=None, env={"ATLAS_DECISION_VERIFY": "off"}
            ),
            "",
        )
        # the new knob wins over the alias
        self.assertEqual(
            self.stop(
                self.UNSUPPORTED, mode="off", env={"ATLAS_DECISION_VERIFY": "block"}
            ),
            "",
        )

    def _answers(self, claims, observed):
        return lambda body: {
            "asserts_success": self.noul(claims),
            "names_observed_result": self.noul(observed),
        }

    def test_model_can_clear_a_deterministic_block(self):
        ah = self._analytics("ah-clear")
        with self.Stub(self._answers(0.95, 0.95)) as srv:
            out = self.stop(
                self.UNSUPPORTED, env={"ATLAS_DECISION_URL": srv.url, "ATLAS_HOME": ah}
            )
            asked = len(srv.requests)
        self.assertEqual(out, "")
        self.assertEqual(asked, 1)
        self.assertIn('"k":"decision.verify.cleared"', self._events(ah))

    def test_model_unsure_leaves_the_block(self):
        with self.Stub(self._answers(0.95, 0.5)) as srv:
            out = self.stop(self.UNSUPPORTED, env={"ATLAS_DECISION_URL": srv.url})
        self.assertIn("(v)", out)

    def test_model_never_adds_a_block(self):
        with self.Stub(self._answers(0.99, 0.0)) as srv:
            out = self.stop(self.SUPPORTED, env={"ATLAS_DECISION_URL": srv.url})
            self.assertEqual(
                srv.requests, [], "a supported reply never reaches the model"
            )
        self.assertEqual(out, "")
        with self.Stub(self._answers(0.99, 0.0)) as srv:
            self.assertEqual(
                self.stop(self.NO_CLAIM, env={"ATLAS_DECISION_URL": srv.url}), ""
            )
            self.assertEqual(srv.requests, [])

    def test_shadow_does_not_call_the_model(self):
        with self.Stub(self._answers(0.99, 0.0)) as srv:
            self.stop(
                self.UNSUPPORTED, mode="shadow", env={"ATLAS_DECISION_URL": srv.url}
            )
            self.assertEqual(srv.requests, [])

    def _transcript(self, output):
        path = os.path.join(self.tmp, "t.jsonl")
        rows = [
            {"type": "user", "message": {"role": "user", "content": "fix the bug"}},
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "t1",
                            "name": "Bash",
                            "input": {"command": "pytest hooks -q"},
                        }
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {"type": "tool_result", "tool_use_id": "t1", "content": output}
                    ]
                },
            },
        ]
        Path(path).write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return path

    def test_quoted_count_missing_from_the_transcript_blocks(self):
        reply = "ATLAS | verify | done\n\nFixed it. `pytest hooks -q` -> 99 passed in 2.1s, exit 0."
        real = self._transcript("....\n5 passed in 0.3s\n")
        self.assertIn("(v)", self.stop(reply, transcript_path=real))
        self.assertEqual(self.stop(reply.replace("99", "5"), transcript_path=real), "")

    def test_pass_claimed_after_failing_run_blocks(self):
        reply = "ATLAS | verify | done\n\nFixed the retry bug in client.py. the suite is green now, exit 0, ready to merge."
        failing = self._transcript(
            "FAILED hooks/test_x.py::test_a - AssertionError\n1 failed, 4 passed\n"
        )
        self.assertIn("(v)", self.stop(reply, transcript_path=failing))

    def test_unreadable_transcript_fails_open_to_the_text_check(self):
        out = self.stop(
            self.SUPPORTED, transcript_path=os.path.join(self.tmp, "missing.jsonl")
        )
        self.assertEqual(out, "")


class BatchTwoGateTest(unittest.TestCase):
    """Audit batch 2: A-014 concession lifetime, A-076 (j), (h), (w) and (m)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        db = os.path.join(self.tmp, "atlas.db")
        env = mock.patch.dict(os.environ, {"ATLAS_DB": db})
        env.start()
        self.addCleanup(env.stop)
        c = atlas_db.connect(db)
        atlas_db.init(c)
        atlas_db.start_run(c, atlas_db.register_project(c, self.tmp), "sess-orch")
        c.close()

    def _log_write(self, path):
        c = atlas_db.connect(os.environ["ATLAS_DB"])
        rid = atlas_db.current_run_id(c, "sess-orch") or atlas_db.latest_run_id(c, "sess-orch")
        atlas_db.log_event(c, rid, "Write", "main", 1, path)
        c.commit()
        c.close()

    def _loop_path(self, state):
        return os.path.join(state, "gate-loop-sess-c")

    def _state(self):
        state = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, state, True)
        p = mock.patch.object(
            completion_gate.atlas_hook_guard, "_state_dir", return_value=state
        )
        p.start()
        self.addCleanup(p.stop)
        return state

    def test_a014_passing_stop_clears_the_concession(self):
        path = self._loop_path(self._state())
        for suffix in (".conceded", ".conceded.n", ".prog"):
            Path(path + suffix).write_text("a\n")
        completion_gate._block_loop_reset("sess-c")
        left = [s for s in (".conceded", ".conceded.n", ".prog") if os.path.exists(path + s)]
        self.assertEqual(left, [])

    def test_a014_concession_lapses_when_the_changed_set_grows(self):
        path = self._loop_path(self._state())
        Path(path + ".conceded").write_text("a\n")
        Path(path + ".conceded.n").write_text("2")
        self.assertTrue(completion_gate._conceded(path, ["a"], 2))
        self.assertFalse(completion_gate._conceded(path, ["a"], 3))
        self.assertFalse(os.path.exists(path + ".conceded"))

    def test_j_lists_only_worktrees_this_run_created(self):
        out = (
            b"worktree /repo\nHEAD abc\n\n"
            b"worktree /tmp/mine\nHEAD def\n\n"
            b"worktree /tmp/users-own\nHEAD 123\n\n"
        )
        with mock.patch("subprocess.check_output", return_value=out):
            got = completion_gate._leftover_worktrees(Path(self.tmp), {"/tmp/mine"})
        self.assertEqual(got, ["/tmp/mine"])

    def test_h_ignores_fenced_blocks_and_legend_lines(self):
        text = "Legend: - [x] means done\n```\n- [x] sample\nstatus: done\n```\n- [ ] open\n"
        self.assertEqual(completion_gate._roadmap_done_lines(text), [])
        self.assertEqual(
            completion_gate._roadmap_done_lines(text + "- [x] shipped it\n"),
            ["- [x] shipped it"],
        )

    def test_w_is_documented_and_has_a_kill_switch(self):
        self.assertIn("(w) Running team unwatched", completion_gate.__doc__)
        self.assertIn("w", completion_gate._GISTS)
        self.assertIn("w", completion_gate._CONDITION_NAMES)
        self.assertEqual(completion_gate._SWITCH_WATCH, "ATLAS_GATE_WATCH")

    def test_m_torn_transcript_line_does_not_hide_a_missing_dispatch(self):
        real = os.path.join(self.tmp, "real.py")
        Path(real).write_text("x = 1\n")
        self._log_write(real)
        tr = os.path.join(self.tmp, "t.jsonl")
        Path(tr).write_text('{"torn json\n')
        self.assertEqual(
            completion_gate._missing_delegation("sess-orch", tr, self.tmp), [real]
        )


class TestRunCreditNeedsAPassTest(unittest.TestCase):
    """(g) credits a test-runner command only when its tool_result passed."""

    def _credit(self, tool, result_body, is_error=False, with_result=True):
        with tempfile.TemporaryDirectory() as d:
            tr = os.path.join(d, "t.jsonl")
            use = {"type": "tool_use", "id": "tu1", "name": tool, "input": {"command": "pytest -q"}}
            recs = [{"type": "assistant", "message": {"content": [use]}}]
            if with_result:
                res = {"type": "tool_result", "tool_use_id": "tu1", "is_error": is_error, "content": result_body}
                recs.append({"type": "user", "message": {"content": [res]}})
            Path(tr).write_text("\n".join(json.dumps(r) for r in recs) + "\n")
            return cg._transcript_test_commands(tr, None)

    def test_passed_run_is_credited(self):
        self.assertTrue(self._credit("Bash", "5 passed in 0.1s"))
        self.assertTrue(self._credit("mcp__lean-ctx__ctx_shell", "5 passed\n[exit:0]"))

    def test_failed_runs_earn_nothing(self):
        self.assertFalse(self._credit("Bash", "boom", is_error=True))
        self.assertFalse(self._credit("Bash", "Exit code 1\n2 failed"))
        self.assertFalse(self._credit("Bash", "3 failed, 2 passed in 1s"))
        self.assertFalse(self._credit("mcp__lean-ctx__ctx_shell", "oops\n[exit:1]"))

    def test_run_without_a_result_earns_nothing(self):
        self.assertFalse(self._credit("Bash", "", with_result=False))

    def test_db_row_needs_is_error_zero(self):
        import atlas_db

        with tempfile.TemporaryDirectory() as d:
            conn = atlas_db.connect(os.path.join(d, "a.db"))
            atlas_db.init(conn, backfill=False)
            for i, err in enumerate((None, 1, 0)):
                atlas_db.insert_tool_call(
                    conn,
                    "s",
                    {
                        "tool_use_id": "t%d" % i,
                        "ts": 10.0,
                        "tool_name": "Bash",
                        "input_summary": '{"command": "pytest -q"}',
                        "is_error": err,
                    },
                )
                self.assertEqual(cg._tests_executed_this_run(conn, "s", 1.0), err == 0, (i, err))
                conn.execute("DELETE FROM tool_calls")
            conn.close()
