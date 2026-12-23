"""Close-out keeps a branch the user asked for and still removes what atlas made for itself.

Every test drives the real pieces in the order a session does: the PreToolUse guard sees the lead's git command
(with a session transcript holding the owner's words), the command runs, then `atlas_git.py finish`. Each repo is
a throwaway clone of a throwaway bare remote; nothing touches the real repo or the network.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hooks"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_git as g  # noqa: E402
import atlas_mux  # noqa: E402
import atlas_wt  # noqa: E402
import git_guard  # noqa: E402
from test_atlas_git import GIT_ENV, commit, sh  # noqa: E402
from test_atlas_git_finish import branch_set, local_repo, worktree_paths  # noqa: E402

SID = "s-lead"
ATLAS_GIT = str(HERE / "atlas_git.py")


class Base(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(
            os.environ,
            {"ATLAS_HOME": tempfile.mkdtemp(), "CLAUDE_CODE_SESSION_ID": SID, "ATLAS_WORKER_NAME": "", **GIT_ENV},
        )
        env.start()
        self.addCleanup(env.stop)
        for k in list(os.environ):
            if k.startswith("ATLAS_GIT_"):
                del os.environ[k]
        self.repo, self.bare = local_repo(origin=True)
        (self.repo / ".git" / "info" / "exclude").write_text(".atlas/\n")
        self.transcript = self.repo.parent / (SID + ".jsonl")
        self.main = sh(self.repo, "git", "rev-parse", "main")

    def owner(self, text):
        row = {
            "type": "user",
            "sessionId": SID,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "origin": {"kind": "human"},
            "message": {"role": "user", "content": text},
        }
        with open(self.transcript, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")

    def lead(self, cmd, sid=SID, ok=True):
        """One Bash call of the lead: the guard first, then the command."""
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "session_id": sid,
            "transcript_path": str(self.transcript),
            "cwd": str(self.repo),
            "tool_input": {"command": cmd},
        }
        self.assertIsNone(git_guard.verdict(payload), cmd)
        p = subprocess.run(["bash", "-c", cmd], cwd=self.repo, capture_output=True, text=True)
        if ok:
            self.assertEqual(0, p.returncode, p.stderr)
        return p

    def finish(self, *args):
        p = subprocess.run(
            [sys.executable, ATLAS_GIT, "finish", *args], cwd=self.repo, capture_output=True, text=True
        )
        self.assertTrue(p.stdout, p.stderr)
        return p.returncode, json.loads(p.stdout)

    def git(self, *args):
        return sh(self.repo, "git", *args)

    def assert_kept(self, name, tip):
        """The branch still exists where it was and nothing of it reached main, here or on the remote."""
        self.assertIn(name, branch_set(self.repo))
        self.assertEqual(tip, self.git("rev-parse", "refs/heads/" + name))
        self.assertEqual(self.main, self.git("rev-parse", "main"))
        self.assertEqual(self.main, sh(self.bare, "git", "rev-parse", "main"))


class AskedForTests(Base):
    """The user asked for the branch: close-out leaves it alone, whatever words they used."""

    def test_a_branch_the_user_named_survives(self):
        for name, words in (
            ("feature/login", "Put this on a branch called feature/login please"),
            ("rel_2.4", "new branch: rel_2.4."),
            ("login", "do it on a login branch"),
            ("atlas/theme", "I want this in atlas/theme"),
        ):
            with self.subTest(name=name):
                self.setUp()
                self.owner(words)
                self.lead("git switch -q -c " + name)
                commit(self.repo, "f.txt")
                tip = self.git("rev-parse", "HEAD")
                code, out = self.finish()
                self.assertEqual((0, True), (code, out["ok"]), out)
                self.assert_kept(name, tip)
                self.assertEqual(name, g.current_branch(self.repo))
                self.assertEqual([], out["merged"] + out["removed"] + out["blocked"])

    def test_other_words_are_never_guessed_the_branch_is_left_and_the_question_put(self):
        switch, checkout = "git switch -q -c feature/login", "git checkout -q -b feature/login"
        branch = "git branch feature/login && git switch -q feature/login"
        for words, make in (
            ("keep it off main so I can look at it first", switch),
            ("do the login work on its own line, I'll land it later", checkout),
            ("mach das bitte getrennt vom Hauptzweig", branch),
            ("open a PR for the login fix", switch),
        ):
            with self.subTest(words=words, make=make):
                self.setUp()
                self.owner(words)
                self.lead(make)
                commit(self.repo, "f.txt")
                tip = self.git("rev-parse", "HEAD")
                code, out = self.finish()
                self.assert_kept("feature/login", tip)
                self.assertEqual(1, code)
                self.assertEqual(["feature/login"], [b["name"] for b in out["blocked"]])
                fix = out["blocked"][0]["fix"]
                self.assertIn("mark feature/login --for user", fix)
                self.lead("python3 %s mark feature/login --for user" % ATLAS_GIT)
                code, out = self.finish()
                self.assertEqual((0, ["feature/login"]), (code, out["kept"]), out)
                self.assert_kept("feature/login", tip)

    def test_the_branch_command_makes_the_users_branch_under_the_name_they_gave(self):
        self.lead("python3 %s branch Feature/Login --for user" % ATLAS_GIT)
        commit(self.repo, "f.txt")
        tip = self.git("rev-parse", "HEAD")
        code, out = self.finish()
        self.assertEqual((0, ["Feature/Login"]), (code, out["kept"]), out)
        self.assert_kept("Feature/Login", tip)

    def test_the_branch_command_without_whose_is_asked_not_deleted(self):
        out = json.loads(self.lead("python3 %s branch login" % ATLAS_GIT).stdout)
        self.assertEqual("atlas/login", out["branch"])
        self.assertIn("mark atlas/login --for user", out.get("next", ""))
        commit(self.repo, "f.txt")
        tip = self.git("rev-parse", "HEAD")
        code, _ = self.finish()
        self.assertEqual(1, code)
        self.assert_kept("atlas/login", tip)

    def test_reusing_a_users_branch_never_hands_it_to_atlas(self):
        self.lead("python3 %s branch login --for atlas && git switch -q main" % ATLAS_GIT)
        g.mark(self.repo, "atlas/login", "user")
        self.lead("python3 %s branch login --for atlas" % ATLAS_GIT)
        commit(self.repo, "f.txt")
        tip = self.git("rev-parse", "HEAD")
        self.assertEqual(0, self.finish()[0])
        self.assert_kept("atlas/login", tip)

    def test_a_users_older_branch_is_not_claimed_by_a_command_that_fails_on_it(self):
        self.git("switch", "-q", "-c", "feature/old")
        commit(self.repo, "old.txt")
        tip = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.assertNotEqual(0, self.lead("git switch -q -c feature/old", ok=False).returncode)
        code, out = self.finish()
        self.assertEqual((0, []), (code, out["merged"]), out)
        self.assert_kept("feature/old", tip)

    def test_a_name_atlas_closed_belongs_to_whoever_makes_it_next(self):
        self.lead("python3 %s branch login --for atlas" % ATLAS_GIT)
        self.assertEqual(0, self.finish()[0])
        self.assertEqual({"main"}, branch_set(self.repo))
        self.git("switch", "-q", "-c", "atlas/login")  # by hand, in the user's own terminal
        commit(self.repo, "f.txt")
        tip = self.git("rev-parse", "HEAD")
        self.assertEqual(0, self.finish()[0])
        self.assert_kept("atlas/login", tip)

    def test_only_atlas_ledger_branches_can_be_marked_as_atlas(self):
        self.git("branch", "mine")
        with self.assertRaisesRegex(g.GitError, "is the user's"):
            g.mark(self.repo, "mine", "atlas")
        with self.assertRaisesRegex(g.GitError, "protected"):
            g.mark(self.repo, "main", "atlas")
        with self.assertRaisesRegex(g.GitError, "no local branch"):
            g.mark(self.repo, "nope", "user")
        with self.assertRaisesRegex(g.GitError, "not a valid branch name"):
            g.ensure_branch(self.repo, "a b..c", whose="user")

    def test_a_users_branch_opened_in_an_atlas_worktree_only_loses_the_worktree(self):
        self.git("switch", "-q", "-c", "feature/old")
        commit(self.repo, "old.txt")
        tip = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.lead("git worktree add -q .atlas/wt/old feature/old")
        code, out = self.finish()
        self.assertEqual((0, ["feature/old"]), (code, out["kept"]), out)
        self.assert_kept("feature/old", tip)
        self.assertEqual([self.repo.resolve()], worktree_paths(self.repo))

    def test_uncommitted_work_in_that_worktree_blocks_its_removal(self):
        self.git("branch", "feature/old")
        self.lead("git worktree add -q .atlas/wt/old feature/old")
        (self.repo / ".atlas/wt/old/new.txt").write_text("x\n")
        code, out = self.finish()
        self.assertEqual(1, code)
        self.assertIn("uncommitted", out["blocked"][0]["reason"])
        self.assertTrue((self.repo / ".atlas/wt/old/new.txt").exists())

    def test_a_ledger_from_18_8_keeps_every_name_atlas_did_not_give(self):
        for name in ("feature/login", "claude/x", "atlas/own"):
            self.git("branch", name)
        ledger = self.repo / ".atlas/.run/git-ledger.json"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text(json.dumps({"branches": {"feature/login": 1, "claude/x": 1, "atlas/own": 1}}))
        code, _ = self.finish()
        self.assertEqual(0, code)
        self.assertEqual({"main", "feature/login", "claude/x"}, branch_set(self.repo))


class WorkOnAKeptBranchTests(Base):
    """Atlas's own branches for work on the user's branch go home to that branch, not to main."""

    def setUp(self):
        super().setUp()
        self.owner("work on feature/login")
        self.lead("git switch -q -c feature/login")

    def files(self, ref):
        return self.git("ls-tree", "-r", "--name-only", ref).split()

    def worker(self, name):
        wt = {"path": str(self.repo / ".atlas/wt" / name), "branch": "worker/" + name}
        self.assertIsNone(atlas_mux.add_worktree(str(self.repo), wt))
        commit(wt["path"], name + ".txt")

    def test_team_and_worktree_workers_merge_into_it(self):
        self.worker("team")  # cut before the branch has a commit of its own: git alone cannot tell it from main
        atlas_wt.cmd_add(self.repo, "wt")  # cut from main
        commit(self.repo / ".atlas/wt/wt", "wt.txt")
        commit(self.repo, "f.txt")
        code, out = self.finish()
        self.assertEqual(0, code, out)
        self.assertEqual({"main", "feature/login"}, branch_set(self.repo))
        self.assertEqual([self.repo.resolve()], worktree_paths(self.repo))
        self.assertEqual(self.main, self.git("rev-parse", "main"))
        self.assertLessEqual({"team.txt", "wt.txt", "f.txt"}, set(self.files("feature/login")))
        self.assertTrue(any("not into main" in n for n in out["note"]), out["note"])

    def test_with_the_lead_on_main_it_waits_instead_of_landing_the_branch(self):
        commit(self.repo, "f.txt")
        self.worker("team")
        self.git("switch", "-q", "main")
        code, out = self.finish()
        self.assertEqual(1, code)
        self.assertEqual("git checkout feature/login, then rerun", out["blocked"][0]["fix"])
        self.assertEqual(self.main, self.git("rev-parse", "main"))
        self.git("switch", "-q", "feature/login")
        self.assertEqual(0, self.finish()[0])
        self.assertEqual({"main", "feature/login"}, branch_set(self.repo))
        self.assertEqual(self.main, self.git("rev-parse", "main"))

    def test_an_atlas_branch_that_picked_up_its_commits_does_not_carry_them_to_main(self):
        commit(self.repo, "f.txt")
        self.git("switch", "-q", "main")
        self.lead("python3 %s branch side --for atlas" % ATLAS_GIT)
        self.git("merge", "-q", "--no-edit", "feature/login")
        commit(self.repo, "side.txt")
        code, out = self.finish()
        self.assertEqual(0, code, out)
        self.assertEqual(self.main, self.git("rev-parse", "main"))
        self.assertIn("side.txt", self.files("feature/login"))
        self.assertEqual({"main", "feature/login"}, branch_set(self.repo))

    def test_unrelated_atlas_work_still_lands_on_main(self):
        commit(self.repo, "f.txt")
        self.git("switch", "-q", "main")
        self.lead("python3 %s branch other --for atlas" % ATLAS_GIT)
        commit(self.repo, "other.txt")
        tip = self.git("rev-parse", "feature/login")
        code, out = self.finish()
        self.assertEqual((0, ["atlas/other"]), (code, out["merged"]), out)
        self.assertIn("other.txt", self.files("main"))
        self.assertNotIn("f.txt", self.files("main"))
        self.assertEqual(tip, self.git("rev-parse", "feature/login"))

    def test_a_dry_run_plans_the_same_and_changes_nothing(self):
        commit(self.repo, "f.txt")
        self.worker("team")
        before = self.git("for-each-ref")
        code, out = self.finish("--dry-run")
        self.assertEqual((0, ["worker/team"]), (code, out["merged"]), out)
        self.assertEqual(before, self.git("for-each-ref"))


class AtlasOwnTests(Base):
    """What atlas made for itself is still merged and removed: no stray branch or worktree."""

    def test_the_session_branch_and_its_workers_are_closed(self):
        self.owner("fix the login bug and commit it")
        self.lead("python3 %s branch login --for atlas" % ATLAS_GIT)
        commit(self.repo, "s.txt")
        for name in ("a", "b"):
            wt = {"path": str(self.repo / ".atlas/wt" / name), "branch": "worker/" + name}
            self.assertIsNone(atlas_mux.add_worktree(str(self.repo), wt))
            commit(wt["path"], name + ".txt")
        code, out = self.finish()
        self.assertEqual(0, code, out)
        self.assertEqual({"main"}, branch_set(self.repo))
        self.assertEqual([self.repo.resolve()], worktree_paths(self.repo))
        self.assertLessEqual({"s.txt", "a.txt", "b.txt"}, set(self.git("ls-tree", "--name-only", "main").split()))

    def test_a_plain_git_branch_atlas_says_is_its_own_is_closed(self):
        self.owner("fix the login bug and commit it")
        self.lead("git switch -q -c fix/login")
        commit(self.repo, "s.txt")
        self.assertEqual(1, self.finish()[0])
        self.lead("python3 %s mark fix/login --for atlas" % ATLAS_GIT)
        code, out = self.finish()
        self.assertEqual((0, ["fix/login"]), (code, out["merged"]), out)
        self.assertEqual({"main"}, branch_set(self.repo))

    def test_a_plain_git_worker_branch_is_closed_without_a_question(self):
        self.lead("git worktree add -q -b worker/x .atlas/wt/x")
        commit(self.repo / ".atlas/wt/x", "x.txt")
        code, out = self.finish()
        self.assertEqual((0, ["worker/x"]), (code, out["merged"]), out)
        self.assertEqual({"main"}, branch_set(self.repo))

    def test_another_sessions_open_question_does_not_block_this_one(self):
        self.lead("git branch fix/other", sid="s-other")
        code, out = self.finish()
        self.assertEqual((0, ["fix/other"]), (code, out["kept"]), out)
        self.assertTrue(any("fix/other" in n for n in out["note"]), out["note"])


class CleanTests(Base):
    """The background clean at session start (and at the branch cap) follows the same rule."""

    def test_a_requested_branch_nobody_has_used_yet_is_not_cleaned_away(self):
        self.owner("make a branch feature/later for next week")
        self.lead("git branch feature/later")
        self.git("branch", "atlas/done")
        out = g.clean(self.repo)
        self.assertEqual(["atlas/done"], out["branches_deleted"], out)
        self.assertIn("feature/later", branch_set(self.repo))

    def test_a_hand_made_branch_with_no_commits_is_not_cleaned_away(self):
        self.git("branch", "idea")  # in the user's own terminal: no guard, no ledger row
        commit(self.repo, "later.txt")  # main moves on
        self.git("branch", "feature/next")
        self.lead("python3 %s branch empty --for atlas && git switch -q main" % ATLAS_GIT)
        self.git("branch", "worktree-agent-1")
        out = g.clean(self.repo)
        self.assertEqual({"atlas/empty", "worktree-agent-1"}, set(out["branches_deleted"]), out)
        self.assertEqual({"main", "idea", "feature/next"}, branch_set(self.repo))

    def test_a_fetched_branch_that_landed_is_still_cleaned(self):
        self.git("switch", "-q", "-c", "tmp")
        commit(self.repo, "theirs.txt")
        self.git("push", "-q", "origin", "tmp:feature/theirs")
        self.git("switch", "-q", "main")
        self.git("branch", "-q", "-D", "tmp")
        self.git("fetch", "-q", "origin")
        self.git("branch", "-q", "feature/theirs", "origin/feature/theirs")
        self.git("merge", "-q", "--no-ff", "-m", "land", "feature/theirs")
        self.assertEqual(["feature/theirs"], g.clean(self.repo)["branches_deleted"])

    def test_a_requested_branch_that_landed_is_still_cleaned(self):
        self.owner("make a branch feature/done")
        self.lead("git switch -q -c feature/done")
        commit(self.repo, "f.txt")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "feature/done")
        self.assertEqual(["feature/done"], g.clean(self.repo)["branches_deleted"])

    def test_a_remote_clean_leaves_the_requested_remote_branch(self):
        self.owner("push it as claude/login")
        self.lead("git branch claude/login")
        self.git("branch", "atlas/done")
        self.git("push", "-q", "origin", "claude/login", "atlas/done")
        out = g.clean(self.repo, remote=True)
        self.assertEqual(["origin/atlas/done"], out["remote_deleted"], out)


class LedgerTests(Base):
    def test_the_ledger_stays_bounded_with_old_and_new_rows(self):
        path = self.repo / ".atlas/.run/git-ledger.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"branches": {"atlas/%d" % i: i for i in range(500)}}))
        g.note_created(self.repo, "atlas/new")
        rows = g._ledger(self.repo)
        self.assertEqual(500, len(rows))
        self.assertNotIn("atlas/0", rows)
        self.assertLess(abs(rows["atlas/new"]["at"] - time.time()), 30)


if __name__ == "__main__":
    unittest.main()
