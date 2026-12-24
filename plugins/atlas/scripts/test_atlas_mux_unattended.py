"""Unattended integration (sweep, wait auto-reap, verifier hand-back) and `wait` on an archived team."""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import _test_isolation  # noqa: F401,E402
import atlas_mux  # noqa: E402
import test_atlas_mux_worktree_hygiene as hygiene  # noqa: E402

WORK = {"implementer-1": ("line 2\n", "line 2 A\n", True)}
VERIFIER = {"name": "verifier-1", "role": "verifier"}


class Unattended(unittest.TestCase):
    setUp = hygiene.HygieneTests.setUp
    git = hygiene.HygieneTests.git
    branches = hygiene.HygieneTests.branches
    team = hygiene.HygieneTests.team

    def record(self, rec=None):
        path = pathlib.Path(self.repo, ".atlas/.run/teams/td.json")
        if rec is not None:
            path.write_text(json.dumps(rec))
        return path

    def work_team(self, **extra):
        rec = self.team("td", WORK, created=time.time() - 9000)
        rec.update(lead="lead-x", channel="c", workdir=self.repo, **extra)
        self.record(rec)
        return rec

    def exit_note(self, name, text="exit 0"):
        atlas_mux.atlas_todo.note(self.repo, name, text, kind="exit")

    def cmd(self, *argv, live=False):
        def tmux(*args):
            if not live:
                return subprocess.CompletedProcess(args, 1, "", "")
            rows = "implementer-1\t%1" if args[0] == "list-panes" else ""
            return subprocess.CompletedProcess(args, 0, rows, "")

        buf = io.StringIO()
        panes = [{"name": "implementer-1", "dead": False}] if live else []
        with mock.patch.object(atlas_mux, "_tmux", tmux), mock.patch.object(atlas_mux, "_kill_notes"), \
                mock.patch.object(atlas_mux, "_team_panes", return_value=panes), \
                contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = atlas_mux.main([*argv, "--json", "--root", self.repo])
        return code, json.loads(buf.getvalue().strip().splitlines()[-1])

    def assert_waiting(self, rec, *words):
        head = self.git("rev-parse", "HEAD")
        out = self.cmd("reap-stale")[1]
        self.assertEqual([], out["reaped"])
        for word in words:
            self.assertIn(word, " ".join(out["notes"]))
        self.assertTrue(self.record().exists())
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        self.assertNotIn("line 2 A", pathlib.Path(self.repo, "f.txt").read_text())
        for wt in (rec.get("worktrees") or {}).values():
            self.assertTrue(os.path.isdir(wt["path"]))
            self.assertIn(wt["branch"], self.branches())

    # finding 5
    def test_sweep_waits_for_a_held_verifier(self):
        rec = self.work_team(held_members=["verifier-1"])
        rec["members"].append(VERIFIER)
        self.record(rec)
        self.exit_note("implementer-1")
        self.assert_waiting(rec, "verifier-1", "not launched", "reap --team td")

    def test_sweep_waits_for_a_held_verifier_of_a_shared_tree(self):
        rec = {"team_id": "td", "transport": "tmux", "created": time.time() - 9000, "isolation": "shared",
               "members": [VERIFIER], "held_members": ["verifier-1"]}
        self.record(rec)
        self.assert_waiting(rec, "verifier-1")

    def test_sweep_keeps_failed_and_blocked_work(self):
        rec = self.work_team()
        for text in ("exit 3", "exit 0\nSTATUS: BLOCKED"):
            self.exit_note("implementer-1", text)
            self.assert_waiting(rec, "implementer-1")

    def test_sweep_keeps_work_whose_verifier_never_reported(self):
        rec = self.work_team()
        rec["members"].append(VERIFIER)
        self.record(rec)
        self.exit_note("implementer-1")
        self.assert_waiting(rec, "verifier-1", "no report")

    # finding 6
    def test_sweep_integrates_only_into_the_starting_branch(self):
        rec = self.work_team()
        self.exit_note("implementer-1")
        self.git("checkout", "-q", "-b", "other")
        self.assert_waiting(rec, "refs/heads/main", "refs/heads/other")
        self.git("checkout", "-q", "--detach")
        self.assert_waiting(rec, "refs/heads/main")
        self.git("checkout", "-q", "main")
        self.assertEqual(["td"], self.cmd("reap-stale")[1]["reaped"])
        self.assertIn("line 2 A", pathlib.Path(self.repo, "f.txt").read_text())

    def test_sweep_keeps_work_of_a_record_without_a_starting_branch(self):
        rec = self.work_team()
        rec.pop("lead_ref", None)
        self.record(rec)
        self.exit_note("implementer-1")
        self.assert_waiting(rec, "not recorded")

    def test_wait_auto_reap_and_hand_back_leave_work_on_a_switched_branch(self):
        rec = self.work_team()
        rec["base"] = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-b", "other")
        said = atlas_mux._close_finished(self.repo, rec, [], "done", [])
        self.assertIn("refs/heads/other", said.get("kept", ""))
        self.assertFalse(atlas_mux._hand_back_before_launch(self.repo, rec, dict(rec)))
        self.assertNotIn("line 2 A", pathlib.Path(self.repo, "f.txt").read_text())
        self.assertTrue(self.record().exists())

    # finding 10
    def forget_board(self):
        shutil.rmtree(atlas_mux.atlas_todo.notes_dir(self.repo))

    def reaped_then_waited(self):
        self.assertEqual(0, self.cmd("reap", "--team", "td")[0])
        self.forget_board()
        return self.cmd("wait", "--team", "td")

    def test_archived_wait_keeps_success_and_failure(self):
        for text, outcome, code in (("exit 0\nSTATUS: DONE", "done", 0), ("exit 3", "failed", 1)):
            with self.subTest(outcome=outcome):
                self.setUp()
                self.work_team()
                self.exit_note("implementer-1", text)
                got, out = self.reaped_then_waited()
                self.assertEqual((code, outcome), (got, out["outcome"]))
                self.assertEqual(int(text.split()[1]), out["members"][0]["exit"])

    def test_archived_wait_keeps_a_timeout(self):
        self.work_team(created=time.time())  # inside its budget: the wait times out, not the member
        code, out = self.cmd("wait", "--team", "td", "--timeout", "0.1", "--poll", "0.05", live=True)
        self.assertEqual((1, "timeout"), (code, out["outcome"]))
        code, out = self.reaped_then_waited()
        self.assertEqual((1, "timeout"), (code, out["outcome"]))

    def test_a_report_after_a_wait_replaces_its_result(self):
        self.work_team(created=time.time())  # inside its budget: the wait times out, not the member
        self.cmd("wait", "--team", "td", "--timeout", "0.1", "--poll", "0.05", live=True)
        self.exit_note("implementer-1")
        code, out = self.reaped_then_waited()
        self.assertEqual((0, "done"), (code, out["outcome"]))


if __name__ == "__main__":
    unittest.main()
