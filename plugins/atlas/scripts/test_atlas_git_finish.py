"""atlas_git.py close-out contract C1: leftovers() and finish().

Every test builds its own throwaway repo (`git init -b main`) under a tmp dir. Nothing touches the
real repo, the network, tmux or a GUI. Contract: .atlas/.run/briefs/2026-12-21_closeout-contract.md
"""

import io
import json
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_git as g  # noqa: E402
from test_atlas_git import GIT_ENV, commit, make_repo, sh  # noqa: E402


def local_repo(origin=False):
    """make_repo plus local identity and no signing, so commits never depend on global config."""
    repo, bare = make_repo(origin=origin)
    sh(repo, "git", "config", "user.name", "t")
    sh(repo, "git", "config", "user.email", "t@t")
    sh(repo, "git", "config", "commit.gpgsign", "false")
    return repo, bare


def add_worker(repo, slug, filename=None, merge=False):
    """Worktree under .atlas/wt/<slug> on branch worker/<slug>, optionally with a committed file."""
    wt = repo / ".atlas" / "wt" / slug
    sh(repo, "git", "worktree", "add", "-q", "-b", "worker/" + slug, str(wt), "main")
    if filename:
        commit(wt, filename, slug)
    if merge:
        sh(repo, "git", "merge", "-q", "--no-ff", "-m", "merge " + slug, "worker/" + slug)
    return wt


def snapshot(repo):
    return (
        sh(repo, "git", "for-each-ref"),
        sh(repo, "git", "worktree", "list", "--porcelain"),
        sh(repo, "git", "rev-parse", "HEAD"),
    )


def cli(repo, *args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = g.main(["--root", str(repo), "finish", "--json", *args])
    return code, json.loads(buf.getvalue())


def branch_set(repo):
    return set(sh(repo, "git", "for-each-ref", "--format=%(refname:short)", "refs/heads").split())


def worktree_paths(repo):
    out = sh(repo, "git", "worktree", "list", "--porcelain")
    return [Path(line[9:]).resolve() for line in out.splitlines() if line.startswith("worktree ")]


class Base(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"ATLAS_HOME": tempfile.mkdtemp(), **GIT_ENV})
        env.start()
        self.addCleanup(env.stop)
        for k in list(os.environ):
            if k.startswith("ATLAS_GIT_"):
                del os.environ[k]


class LeftoversTests(Base):
    def test_clean_repo_has_no_leftovers(self):
        repo, _ = local_repo()
        self.assertEqual([], g.leftovers(repo))

    def test_merged_worker_worktree_is_listed_as_merged(self):
        repo, _ = local_repo()
        wt = add_worker(repo, "m", "m.txt", merge=True)
        rows = [r for r in g.leftovers(repo) if r.get("path") and Path(r["path"]).resolve() == wt]
        self.assertTrue(rows, "no row for the worktree under .atlas/wt")
        self.assertEqual({"merged"}, {r["state"] for r in rows})
        self.assertIn("worktree", {r["kind"] for r in rows})
        self.assertTrue(all(r["reason"] for r in rows))

    def test_unmerged_worker_worktree_is_listed_as_unmerged(self):
        repo, _ = local_repo()
        wt = add_worker(repo, "u", "u.txt")
        rows = [r for r in g.leftovers(repo) if r.get("path") and Path(r["path"]).resolve() == wt]
        self.assertTrue(rows)
        self.assertEqual({"unmerged"}, {r["state"] for r in rows})

    def test_session_branch_row_when_lead_is_on_an_atlas_branch(self):
        repo, _ = local_repo()
        sh(repo, "git", "checkout", "-q", "-b", "atlas/x")
        g.note_created(repo, "atlas/x")
        commit(repo, "x.txt")
        rows = [r for r in g.leftovers(repo) if r["kind"] == "session-branch"]
        self.assertEqual(["atlas/x"], [r["name"] for r in rows])

    def test_non_agent_branch_and_foreign_worktree_are_never_listed(self):
        repo, _ = local_repo()
        sh(repo, "git", "branch", "feature/x")
        other = repo.parent / "elsewhere"
        sh(repo, "git", "worktree", "add", "-q", "-b", "feature/y", str(other), "main")
        self.assertEqual([], g.leftovers(repo))


class FinishTests(Base):
    def test_merges_workers_and_session_into_main_and_cleans_up(self):
        repo, _ = local_repo()
        add_worker(repo, "a", "a.txt")
        add_worker(repo, "b", "b.txt")
        sh(repo, "git", "checkout", "-q", "-b", "atlas/sess")
        g.note_created(repo, "atlas/sess")
        commit(repo, "sess.txt")
        code, out = cli(repo)
        self.assertEqual(0, code)
        self.assertTrue(out["ok"])
        self.assertEqual("main", out["default"])
        self.assertEqual("main", sh(repo, "git", "rev-parse", "--abbrev-ref", "HEAD"))
        self.assertEqual({"main"}, branch_set(repo))
        self.assertEqual([repo.resolve()], worktree_paths(repo))
        self.assertEqual([], g.leftovers(repo))
        files = sh(repo, "git", "ls-tree", "-r", "--name-only", "main").split()
        for f in ("a.txt", "b.txt", "sess.txt"):
            self.assertIn(f, files)

    def test_fast_forward_leaves_no_merge_commit(self):
        repo, _ = local_repo()
        add_worker(repo, "ff", "ff.txt")
        g.finish(repo)
        self.assertEqual("", sh(repo, "git", "rev-list", "--merges", "main"))
        self.assertIn("ff.txt", sh(repo, "git", "ls-tree", "-r", "--name-only", "main"))

    def test_conflict_is_blocked_untouched_and_others_still_merge(self):
        repo, _ = local_repo()
        wt = add_worker(repo, "bad")
        (wt / "a.txt").write_text("worker side\n")
        sh(wt, "git", "commit", "-qam", "worker edit")
        add_worker(repo, "ok", "ok.txt")
        (repo / "a.txt").write_text("main side\n")
        sh(repo, "git", "commit", "-qam", "main edit")
        bad_sha = sh(repo, "git", "rev-parse", "worker/bad")
        code, out = cli(repo)
        self.assertEqual(1, code)
        self.assertFalse(out["ok"])
        self.assertEqual(bad_sha, sh(repo, "git", "rev-parse", "worker/bad"))
        self.assertTrue(wt.exists())
        self.assertEqual("main side\n", (repo / "a.txt").read_text())
        merge_head = repo / ".git" / "MERGE_HEAD"
        self.assertFalse(merge_head.exists(), "merge left in progress")
        self.assertTrue(any("a.txt" in b["reason"] for b in out["blocked"]), out["blocked"])
        self.assertNotIn("worker/ok", branch_set(repo))
        self.assertIn("ok.txt", sh(repo, "git", "ls-tree", "-r", "--name-only", "main"))

    def test_dirty_lead_tree_changes_nothing_and_says_commit(self):
        repo, _ = local_repo()
        add_worker(repo, "d", "d.txt")
        (repo / "a.txt").write_text("dirty\n")
        before = snapshot(repo)
        out = g.finish(repo)
        self.assertFalse(out["ok"])
        self.assertIn("commit", " ".join(b["reason"] + b["fix"] for b in out["blocked"]).lower())
        self.assertEqual(before, snapshot(repo))

    def test_detached_head_is_blocked_and_changes_nothing(self):
        repo, _ = local_repo()
        add_worker(repo, "h", "h.txt")
        sh(repo, "git", "checkout", "-q", "--detach")
        before = snapshot(repo)
        out = g.finish(repo)
        self.assertFalse(out["ok"])
        self.assertTrue(out["blocked"])
        self.assertEqual(before, snapshot(repo))

    def test_empty_repo_is_blocked_and_changes_nothing(self):
        repo = Path(tempfile.mkdtemp()).resolve() / "empty"
        repo.mkdir()
        sh(repo, "git", "init", "-q", "-b", "main")
        out = g.finish(repo)
        self.assertFalse(out["ok"])
        self.assertTrue(out["blocked"])
        self.assertIn("no commits", out["blocked"][0]["reason"])
        self.assertEqual("", sh(repo, "git", "for-each-ref"))

    def test_untracked_work_in_merged_worktree_blocks_removal(self):
        repo, _ = local_repo()
        wt = add_worker(repo, "w", "w.txt", merge=True)
        (wt / "scratch.txt").write_text("keep me\n")
        code, out = cli(repo)
        self.assertEqual(1, code)
        self.assertTrue((wt / "scratch.txt").exists())
        self.assertIn("worker/w", branch_set(repo))
        self.assertTrue(out["blocked"])

    def test_default_branch_in_second_worktree_receives_the_merge(self):
        repo, _ = local_repo()
        sh(repo, "git", "checkout", "-q", "-b", "atlas/s")
        g.note_created(repo, "atlas/s")
        commit(repo, "s.txt")
        other = repo.parent / "main-wt"
        sh(repo, "git", "worktree", "add", "-q", str(other), "main")
        g.finish(repo)
        self.assertIn("s.txt", sh(repo, "git", "ls-tree", "-r", "--name-only", "main"))
        self.assertTrue((other / "s.txt").exists())

    def test_dry_run_changes_nothing_and_reports_the_plan(self):
        repo, _ = local_repo()
        add_worker(repo, "p", "p.txt")
        sh(repo, "git", "checkout", "-q", "-b", "atlas/s")
        g.note_created(repo, "atlas/s")
        commit(repo, "s.txt")
        before = snapshot(repo)
        code, out = cli(repo, "--dry-run")
        self.assertEqual(before, snapshot(repo))
        self.assertIn("worker/p", out["merged"])
        self.assertIn("atlas/s", out["merged"])

    def test_second_run_is_idempotent(self):
        repo, _ = local_repo()
        add_worker(repo, "i", "i.txt")
        g.finish(repo)
        code, out = cli(repo)
        self.assertEqual(0, code)
        self.assertTrue(out["ok"])
        for key in ("merged", "removed", "blocked"):
            self.assertEqual([], out[key])

    def test_never_pushes_or_fetches_and_notes_a_behind_main(self):
        repo, bare = local_repo(origin=True)
        other = repo.parent / "other-clone"
        sh(repo.parent, "git", "clone", "-q", str(bare), str(other))
        sh(other, "git", "config", "user.name", "t")
        sh(other, "git", "config", "user.email", "t@t")
        commit(other, "remote.txt")
        sh(other, "git", "push", "-q", "origin", "main")
        sh(repo, "git", "fetch", "-q", "origin")  # test setup: repo now knows main is behind
        commit(other, "later.txt")
        sh(other, "git", "push", "-q", "origin", "main")  # a fetch inside finish would see this
        add_worker(repo, "r", "r.txt")
        bare_refs = sh(bare, "git", "for-each-ref")
        tracking = sh(repo, "git", "rev-parse", "refs/remotes/origin/main")
        out = g.finish(repo)
        self.assertIn("r.txt", sh(repo, "git", "ls-tree", "-r", "--name-only", "main"))
        self.assertEqual(bare_refs, sh(bare, "git", "for-each-ref"))
        self.assertEqual(tracking, sh(repo, "git", "rev-parse", "refs/remotes/origin/main"))
        self.assertTrue(any("behind" in n.lower() for n in out["note"]), out["note"])


class CloseoutOwnershipTests(Base):
    """Close-out only owns worker/ and atlas/ branches, ledger entries and .atlas/wt worktrees."""

    def test_unrecorded_user_branches_are_not_listed_merged_or_deleted(self):
        repo, _ = local_repo()
        for name in ("claude/mine", "worktree-agent-x"):
            sh(repo, "git", "branch", name)
            sh(repo, "git", "update-ref", "refs/heads/" + name, sh(repo, "git", "rev-parse", "main"))
        sh(repo, "git", "checkout", "-q", "claude/mine")
        commit(repo, "mine.txt")
        sh(repo, "git", "checkout", "-q", "main")
        self.assertEqual([], g.leftovers(repo))
        out = g.finish(repo)
        self.assertTrue(out["ok"], out)
        self.assertEqual([], out["merged"])
        self.assertEqual([], out["removed"])
        self.assertTrue({"claude/mine", "worktree-agent-x"} <= branch_set(repo))
        self.assertNotIn("mine.txt", sh(repo, "git", "ls-tree", "-r", "--name-only", "main"))

    def test_same_names_recorded_in_the_ledger_are_closed_out(self):
        repo, _ = local_repo()
        for name in ("claude/mine", "worktree-agent-x"):
            sh(repo, "git", "branch", name)
            g.note_created(repo, name)
        sh(repo, "git", "checkout", "-q", "claude/mine")
        commit(repo, "mine.txt")
        sh(repo, "git", "checkout", "-q", "main")
        self.assertEqual({"claude/mine", "worktree-agent-x"}, {r["name"] for r in g.leftovers(repo)})
        out = g.finish(repo)
        self.assertTrue(out["ok"], out)
        self.assertEqual({"main"}, branch_set(repo))
        self.assertIn("mine.txt", sh(repo, "git", "ls-tree", "-r", "--name-only", "main"))


class CloseoutEdgeTests(Base):
    def test_untracked_file_that_main_tracks_blocks_before_any_merge(self):
        repo, _ = local_repo()
        add_worker(repo, "w", "w.txt")
        commit(repo, "u.txt", "tracked on main")
        sh(repo, "git", "checkout", "-q", "-b", "atlas/s", "main~1")
        g.note_created(repo, "atlas/s")
        commit(repo, "s.txt")
        (repo / "u.txt").write_text("untracked here\n")
        before = snapshot(repo)
        code, out = cli(repo)
        self.assertEqual(1, code)
        self.assertFalse(out["ok"])
        self.assertTrue(any("u.txt" in b["reason"] for b in out["blocked"]), out["blocked"])
        self.assertEqual(before, snapshot(repo))
        self.assertEqual("untracked here\n", (repo / "u.txt").read_text())
        self.assertEqual("atlas/s", sh(repo, "git", "rev-parse", "--abbrev-ref", "HEAD"))

    def test_branch_name_starting_with_a_dash_is_merged_and_removed(self):
        repo, _ = local_repo()
        sh(repo, "git", "checkout", "-q", "-b", "tmp")
        commit(repo, "d.txt")
        sh(repo, "git", "update-ref", "refs/heads/-dash", "tmp")
        sh(repo, "git", "checkout", "-q", "main")
        sh(repo, "git", "branch", "-D", "tmp")
        g.note_created(repo, "-dash")
        code, out = cli(repo)
        self.assertEqual(0, code, out)
        self.assertEqual({"main"}, branch_set(repo))
        self.assertIn("d.txt", sh(repo, "git", "ls-tree", "-r", "--name-only", "main"))

    def test_default_branch_in_other_worktree_says_what_remains_and_rerun_completes(self):
        repo, _ = local_repo()
        add_worker(repo, "k", "k.txt")
        sh(repo, "git", "checkout", "-q", "-b", "atlas/s")
        g.note_created(repo, "atlas/s")
        commit(repo, "s.txt")
        other = repo.parent / "main-wt"
        sh(repo, "git", "worktree", "add", "-q", str(other), "main")
        code, out = cli(repo)
        self.assertEqual(1, code)
        self.assertEqual({"worker/k", "atlas/s"}, set(out["merged"]))
        row = next(b for b in out["blocked"] if b["name"] == "atlas/s")
        text = row["reason"] + " " + row["fix"]
        self.assertIn(str(other), text)
        self.assertIn("rerun", row["fix"])
        self.assertIn("switch", row["fix"])
        self.assertIn("remove", row["fix"])
        self.assertIn("stays", row["reason"])
        self.assertIn("main", text)
        self.assertIn("atlas/s", branch_set(repo))
        sh(other, "git", "checkout", "-q", "--detach")
        code, out = cli(repo)
        self.assertEqual(0, code, out)
        self.assertEqual({"main"}, branch_set(repo))


class FinishSafetyTests(Base):
    """finish must never destroy work it did not create."""

    def test_ignored_file_keeps_the_worktree(self):
        repo, _ = local_repo()
        commit(repo, ".gitignore", "secret.env\n")
        wt = add_worker(repo, "ig", "ig.txt", merge=True)
        (wt / "secret.env").write_text("keep me\n")
        out = g.finish(repo)
        self.assertFalse(out["ok"], out)
        self.assertTrue((wt / "secret.env").exists(), "ignored file was deleted")
        self.assertIn("ignored", out["blocked"][0]["reason"])

    def test_hand_made_atlas_and_worker_branches_are_left_alone(self):
        repo, _ = local_repo()
        for name in ("atlas/mine", "worker/mine"):
            sh(repo, "git", "branch", name)
        self.assertEqual([], g.leftovers(repo))
        out = g.finish(repo)
        self.assertEqual([], out["removed"])
        self.assertTrue({"atlas/mine", "worker/mine"} <= branch_set(repo))

    def test_ref_name_with_unicode_line_separator_stays_whole(self):
        repo, _ = local_repo()
        name = "worker/x\u2028y"
        sh(repo, "git", "branch", name)
        g.note_created(repo, name)
        self.assertEqual([name], [r["name"] for r in g.leftovers(repo)])

    def test_failed_branch_delete_is_not_reported_removed(self):
        repo, _ = local_repo()
        sh(repo, "git", "worktree", "add", "-q", "-b", "atlas/held", str(repo.parent / "held"), "main")
        g.note_created(repo, "atlas/held")
        out = g.finish(repo)
        self.assertNotIn("branch atlas/held", out["removed"])
        self.assertIn("atlas/held", [b["name"] for b in out["blocked"]])
        self.assertFalse(out["ok"])

    def test_failed_checkout_refuses_and_changes_nothing(self):
        repo, _ = local_repo()
        add_worker(repo, "c", "c.txt")
        sh(repo, "git", "checkout", "-q", "-b", "atlas/s")
        g.note_created(repo, "atlas/s")
        commit(repo, "s.txt")
        (repo / ".git" / "index.lock").write_text("")
        before = snapshot(repo)
        with self.assertRaisesRegex(g.GitError, "checkout"):
            g.finish(repo)
        self.assertEqual(before, snapshot(repo))

    def test_finish_never_changes_a_remote_ref(self):
        repo, bare = local_repo(origin=True)
        add_worker(repo, "r", "r.txt")
        sh(repo, "git", "push", "-q", "origin", "worker/r")
        before = sh(bare, "git", "for-each-ref")
        out = g.finish(repo)
        self.assertTrue(out["ok"], out)
        self.assertEqual(before, sh(bare, "git", "for-each-ref"))


class AllowGateTests(Base):
    """`allow` needs the approval the PreToolUse guard signs once it read the owner's go-ahead."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": ""})
        env.start()
        self.addCleanup(env.stop)

    def approve(self, sid):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
        import owner_answer

        owner_answer.record_approval(sid, "main")

    def allow(self, repo, *extra):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            code = g.main(["--root", str(repo), "allow", "main", "--reason", "user said so", *extra])
        return code, err.getvalue()

    def test_allow_refuses_without_a_go_ahead(self):
        repo, _ = local_repo()
        code, err = self.allow(repo, "--session", "nobody")
        self.assertEqual(1, code)
        self.assertIn("ask the owner", err)
        self.assertIsNone(g.active_grant(repo, "main"))

    def test_allow_grants_for_the_session_the_owner_approved(self):
        repo, _ = local_repo()
        self.approve("env-sid")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "env-sid"}):
            self.assertEqual(1, self.allow(repo, "--session", "arg-sid")[0])
            self.assertEqual(0, self.allow(repo)[0])
        self.assertIsNotNone(g.active_grant(repo, "main"))

    def test_allow_finds_a_pi_session(self):
        repo, _ = local_repo()
        self.approve("pi-sid")
        none = {"CLAUDE_CODE_SESSION_ID": "", "CLAUDE_SESSION_ID": "", "ATLAS_SESSION_ID": "", "PI_SESSION_ID": "pi-sid"}
        with mock.patch.dict(os.environ, none):
            self.assertEqual(0, self.allow(repo)[0])

    def test_protected_deny_text_says_how_to_get_the_grant(self):
        repo, _ = local_repo()
        pol = dict(g.load_policy(repo), on_protected="deny")
        v = g.check_action(repo, "commit", branch="main", policy=pol)
        self.assertIn("ask the owner", v["reason"])
        self.assertIn("allow main", v["reason"])


if __name__ == "__main__":
    unittest.main()
