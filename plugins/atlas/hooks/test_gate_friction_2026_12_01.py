"""Regressions from the 2026-12-01 audit of live sessions (Nov 25-30): the Stop gate blocked about 0.9 times per
human prompt, mostly on letters the current run did not cause or cannot clear by itself:

- (q) worker branches left over from older runs or other sessions blocked every Stop;
- (h) ROADMAP done items that predate the run blocked every Stop;
- (h)/(i)/(j)/(q) blocked a reply that ends by asking the user a question the work waits on;
- the same letter set re-blocked to the native cap because each dispatch in a chain restarted the loop count.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

import atlas_hook_guard  # noqa: E402
import completion_gate_core as gate  # noqa: E402

_OLD = "1000000000 +0000"  # 2001: well before any run start


def _git(root, *args, date=None):
    env = dict(
        os.environ,
        GIT_AUTHOR_NAME="t",
        GIT_AUTHOR_EMAIL="t@t",
        GIT_COMMITTER_NAME="t",
        GIT_COMMITTER_EMAIL="t@t",
    )
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def _repo():
    root = Path(tempfile.mkdtemp())
    _git(root, "init", "-q", "-b", "main")
    (root / "a.txt").write_text("a\n")
    _git(root, "add", "a.txt")
    _git(root, "commit", "-q", "-m", "base", date=_OLD)
    return root


def _branch_with_commit(root, name, date=None):
    _git(root, "checkout", "-q", "-b", name)
    (root / (name.replace("/", "_") + ".txt")).write_text("x\n")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", name, date=date)
    _git(root, "checkout", "-q", "main")


class RunScopedWorkerBranchesTest(unittest.TestCase):
    """(q) counts only worker branches with commits made since this run started."""

    def setUp(self):
        self.root = _repo()
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_branch_from_an_older_run_does_not_block(self):
        _branch_with_commit(self.root, "worker/old", date=_OLD)
        self.assertEqual(gate._unmerged_worker_branches(self.root, time.time() - 60), [])

    def test_branch_with_work_from_this_run_blocks(self):
        started = time.time() - 60
        _branch_with_commit(self.root, "worker/new")
        rows = gate._unmerged_worker_branches(self.root, started)
        self.assertEqual([r["branch"] for r in rows], ["worker/new"])

    def test_without_a_run_start_every_unmerged_branch_counts(self):
        _branch_with_commit(self.root, "worker/old", date=_OLD)
        rows = gate._unmerged_worker_branches(self.root, None)
        self.assertEqual([r["branch"] for r in rows], ["worker/old"])


class RunScopedRoadmapTest(unittest.TestCase):
    """(h) blocks only on done items this run added, not on ones already committed before the run started."""

    def setUp(self):
        self.root = _repo()
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "docs").mkdir()
        self.roadmap = self.root / "docs" / "ROADMAP.md"
        self.roadmap.write_text("# Roadmap\n\n- [x] shipped long ago\n- [ ] next\n")
        _git(self.root, "add", ".")
        _git(self.root, "commit", "-q", "-m", "roadmap", date=_OLD)

    def test_done_item_that_predates_the_run_passes(self):
        self.assertTrue(gate._check_roadmap_reconciled(self.root, time.time() - 60))

    def test_done_item_added_by_this_run_blocks(self):
        self.roadmap.write_text("# Roadmap\n\n- [x] shipped long ago\n- [x] next\n")
        self.assertFalse(gate._check_roadmap_reconciled(self.root, time.time() - 60))

    def test_without_a_run_start_any_done_item_blocks(self):
        self.assertFalse(gate._check_roadmap_reconciled(self.root, None))
        self.assertFalse(gate._check_roadmap_reconciled(self.root))


class ReplyAwaitsUserTest(unittest.TestCase):
    """A reply that ends by asking the user something is not a done claim; letters the user's answer decides wait."""

    def test_question_to_the_user_is_detected(self):
        for text in (
            "**ATLAS** | ⛔ blocked | need input\n\nWhich branch should I merge first?",
            "**ATLAS** | \U0001f4cb validate | waiting\n\nDECISION NEEDED: keep the old flag or drop it? Default: keep.",
            "**ATLAS** | \U0001f4cb validate | waiting\n\nShould I push the release now?",
        ):
            self.assertTrue(gate._reply_awaits_user({"last_assistant_message": text}), text)

    def test_statements_and_mid_text_questions_are_not(self):
        for text in (
            "**ATLAS** | ✅ verify | 3/5\n\nWhy did it fail? The import was stale. Fixed and re-ran.",
            "**ATLAS** | \U0001f527 implement | 2/5\n\nRunning the suite now.",
            "**ATLAS** | \U0001f3c1 done | 5/5\n\nAll shipped. Anything else?",
            "",
        ):
            self.assertFalse(gate._reply_awaits_user({"last_assistant_message": text}), text)

    def test_sidechain_never_awaits(self):
        self.assertFalse(
            gate._reply_awaits_user({"last_assistant_message": "Which one?", "agent_id": "a1"})
        )

    def test_letters_that_wait_on_the_answer(self):
        self.assertEqual(gate._yield_to_user(["a", "h", "i", "j", "q"]), ["a"])
        self.assertEqual(gate._yield_to_user(["i"]), [])


class NoRestartInsideABlockChainTest(unittest.TestCase):
    """Inside one block chain (stop_hook_active), a dispatch between blocks no longer restarts the count for the
    identical letter set (live 440e15dc: 44 blocks in one session, ended only by the native 8-block cap)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = mock.patch.object(atlas_hook_guard, "_state_dir", return_value=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_progress_alone_does_not_restart_an_identical_chain(self):
        limit = gate._block_loop_limit()
        verdicts = [
            gate._block_loop_state("s1", ["g"], continuation=i > 0, progress=i)[1]
            for i in range(limit + 1)
        ]
        self.assertEqual(verdicts, [False] * limit + [True])

    def test_progress_still_restarts_a_fresh_turn(self):
        limit = gate._block_loop_limit()
        for i in range(limit):
            gate._block_loop_state("s3", ["g"], continuation=i > 0, progress=1)
        self.assertFalse(gate._block_loop_state("s3", ["g"], continuation=False, progress=2)[1])

    def test_a_new_letter_still_blocks(self):
        limit = gate._block_loop_limit()
        for i in range(limit + 1):
            gate._block_loop_state("s2", ["g"], continuation=i > 0, progress=i)
        self.assertFalse(gate._block_loop_state("s2", ["a"], continuation=True, progress=9)[1])


if __name__ == "__main__":
    unittest.main()
