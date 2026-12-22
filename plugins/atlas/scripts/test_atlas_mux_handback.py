#!/usr/bin/env python3
"""F4 (docs/plans/2026-12-21-phase-gates.md section 12): colony mux hand-back and seat-permission checks.

Red-first tests. Seams the fix may use are named in each docstring. No tmux, no real seat: the member launch
is replaced, git runs only in a tmp repo.
"""

import contextlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _test_isolation  # noqa: F401,E402

SCRIPTS = pathlib.Path(__file__).resolve().parent
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
BASE = "".join(f"line {i}\n" for i in range(1, 31))


def _git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True, env=GIT_ENV).stdout.strip()


class HeldVerifierHandBackTests(unittest.TestCase):
    """A held verifier must start only after worktree work is applied back to the lead tree (team t2fb14d)."""

    def setUp(self):
        import atlas_mux

        self.mux = atlas_mux
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.mkdir(self.repo)
        _git(self.repo, "init", "-q", "-b", "main")
        pathlib.Path(self.repo, "f.txt").write_text(BASE)
        pathlib.Path(self.repo, ".gitignore").write_text(".atlas/\n")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base")
        os.makedirs(os.path.join(self.repo, ".atlas", ".run", "teams"))
        # a dirty lead tree at spawn time: the team's worktrees are based on a snapshot of it (rec["base"])
        pathlib.Path(self.repo, "lead_wip.txt").write_text("lead wip\n")
        self.rec = {
            "team_id": "thb1",
            "isolation": "worktree",
            "transport": "claude-bg",
            "channel": "ch",
            "lead": "lead-x",
            "harness": "claude",
            "created": time.time() - 5,
            "held_members": ["verifier-1"],
            "members": [{"name": "implementer-1", "role": "implementer"}, {"name": "verifier-1", "role": "verifier"}],
        }
        self.rec["worktrees"] = {
            "implementer-1": {
                "path": os.path.join(self.repo, ".atlas", "wt", "thb1-implementer-1"),
                "branch": "worker/thb1-implementer-1",
            }
        }
        self.mux._apply_snapshot_base(self.repo, self.rec)
        self.assertTrue(self.rec.get("base"), "fixture: dirty lead must give a snapshot base")
        self.wt = self.rec["worktrees"]["implementer-1"]
        self.assertIsNone(self.mux.add_worktree(self.repo, self.wt))
        import atlas_git

        self.assertTrue(atlas_git.closeout_made(self.repo, self.wt["branch"]))
        pathlib.Path(self.rec["worktrees"]["implementer-1"]["path"], "f.txt").write_text(BASE.replace("line 2\n", "line 2 worker\n"))
        pathlib.Path(self.wt["path"], "new_by_worker.txt").write_text("fresh\n")
        (pathlib.Path(self.repo, ".atlas/.run/teams") / "thb1.json").write_text(json.dumps(self.rec))

    def _release(self):
        """Drive the wait path: `wait --max-s` with the implementer's exit note on the board and the launch faked.
        Returns (launch calls, lead-tree state seen at launch time, stdout)."""
        seen, calls = [], []

        def fake_launch(rec, member, root, harness, path, chan, lead):
            calls.append(member["name"])
            seen.append(
                (
                    pathlib.Path(self.repo, "new_by_worker.txt").exists(),
                    pathlib.Path(self.repo, "f.txt").read_text(),
                )
            )
            return {"ok": True, "name": member["name"]}

        import atlas_todo

        atlas_todo.note(self.repo, "implementer-1", "exit 0", to="lead", channel="ch")
        buf = io.StringIO()
        with mock.patch.object(self.mux, "_launch_member", fake_launch), mock.patch.dict(os.environ, GIT_ENV), \
                contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            self.mux.main(["wait", "--json", "--team", "thb1", "--root", self.repo, "--max-s", "1", "--poll", "0.05"])
        return calls, seen, buf.getvalue()

    def test_modified_and_untracked_worker_files_reach_lead_tree_before_verifier_launch(self):
        calls, seen, out = self._release()
        self.assertEqual(["verifier-1"], calls, out)
        untracked_there, f_text = seen[0]
        self.assertTrue(untracked_there, "untracked worker file must be in the lead tree when the verifier launches")
        self.assertIn("line 2 worker\n", f_text, "modified tracked file must be in the lead tree at launch")
        self.assertEqual("lead wip\n", pathlib.Path(self.repo, "lead_wip.txt").read_text())

    def test_conflicting_member_blocks_verifier_launch_and_names_the_file(self):
        # the lead edits the same line after the snapshot, so the worker's change cannot apply cleanly
        pathlib.Path(self.repo, "f.txt").write_text(BASE.replace("line 2\n", "line 2 lead\n"))
        calls, _seen, out = self._release()
        self.assertEqual([], calls, "a conflicted member must hold the verifier back")
        self.assertIn("f.txt", out)
        self.assertIn("line 2 lead\n", pathlib.Path(self.repo, "f.txt").read_text())


class _SpawnBase(unittest.TestCase):
    def setUp(self):
        import atlas_mux

        self.mux = atlas_mux
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        os.makedirs(os.path.join(self.tmp, ".atlas", ".run", "teams"))

    def _spawn(self, *extra, ok=True):
        def fake_spawn(ns):
            print(json.dumps({"ok": ok, "name": ns.name, **({} if ok else {"error": "boom"})}))
            return 0 if ok else 1

        buf = io.StringIO()
        env = {"ATLAS_COLONY_TRANSPORT": "claude-bg", "ATLAS_MUX": "on"}
        with mock.patch.dict(os.environ, env), mock.patch.object(self.mux, "cmd_spawn", fake_spawn), \
                mock.patch.object(self.mux, "_lead_run", return_value=(None, "sess-hb")), \
                contextlib.redirect_stdout(buf):
            code = self.mux.main(
                ["spawn-team", "--class", "audit", "--effort", "low", "--role", "explorer", "--count", "2",
                 "--task", "same task text", "--root", self.tmp, "--poll", "0.01", *extra]
            )
        return code, buf.getvalue()


class AllFailedSpawnTests(_SpawnBase):
    def test_all_failed_spawn_has_no_next_line_and_exits_nonzero(self):
        code, out = self._spawn(ok=False)
        self.assertEqual(1, code, out)
        self.assertIn("FAILED", out)
        self.assertNotIn("next:", out, "nothing started, so there is nothing to wait for")


class TeamIdReuseTests(_SpawnBase):
    def test_same_spawn_after_reap_gets_a_new_team_id(self):
        """Seam: the id may mix in time.time() (patched here to jump 1000 s between spawns) or a random nonce."""
        real = time.time
        offset = [0.0]
        ids = []
        for _ in range(2):
            with mock.patch.object(self.mux.time, "time", lambda: real() + offset[0]):
                code, out = self._spawn("--json")
                self.assertEqual(0, code, out)
                tid = json.loads(out.strip().splitlines()[-1])["team_id"]
                ids.append(tid)
                with mock.patch.object(self.mux, "_claude_workers", return_value=[]), \
                        mock.patch.object(self.mux, "_kill_notes"), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.mux.main(["reap", "--json", "--team", tid, "--root", self.tmp])
            offset[0] += 1000.0
        self.assertNotEqual(ids[0], ids[1], "a reaped team's id must not be reissued for the same task")

    def test_two_spawns_in_the_same_second_get_different_team_ids(self):
        """O3: the clock is frozen, so a nonce built from whole seconds repeats and the ids collide."""
        frozen = 1_800_000_000.0
        ids = []
        for _ in range(2):
            with mock.patch.object(self.mux.time, "time", lambda: frozen):
                code, out = self._spawn("--json")
                self.assertEqual(0, code, out)
                tid = json.loads(out.strip().splitlines()[-1])["team_id"]
                ids.append(tid)
                with mock.patch.object(self.mux, "_claude_workers", return_value=[]), \
                        mock.patch.object(self.mux, "_kill_notes"), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.mux.main(["reap", "--json", "--team", tid, "--root", self.tmp])
        self.assertNotEqual(ids[0], ids[1], "same-second identical spawns must not share a team id")


class ReapNamesFinishTests(_SpawnBase):
    """Close-out contract C3: reap prints `next: atlas_git.py finish` when leftovers remain after the
    reap and no team of this root is still running.
    Seam: reap calls `atlas_git.leftovers(root)` (patched here with create=True, so the red run is a
    missing line of output and not a missing attribute); a different seam needs this patch moved."""

    def _reap(self, tid):
        buf = io.StringIO()
        with mock.patch.object(self.mux, "_claude_workers", return_value=[]), \
                mock.patch.object(self.mux, "_kill_notes"), contextlib.redirect_stdout(buf):
            code = self.mux.main(["reap", "--team", tid, "--root", self.tmp])
        self.assertEqual(0, code, buf.getvalue())
        return buf.getvalue()

    def _team(self, task):
        code, out = self._spawn("--json", "--task", task)  # a later --task wins over _spawn's default
        self.assertEqual(0, code, out)
        return json.loads(out.strip().splitlines()[-1])["team_id"]

    def test_reap_prints_next_finish_only_once_the_last_team_is_reaped(self):
        import atlas_git
        row = {"kind": "branch", "name": "worker/t1-a", "state": "unmerged", "reason": "not merged"}
        first, second = self._team("task one"), self._team("task two")
        with mock.patch.object(atlas_git, "leftovers", return_value=[row], create=True):
            self.assertNotIn("next: atlas_git.py finish", self._reap(first), "a team is still running")
            self.assertIn("next: atlas_git.py finish", self._reap(second))

    def test_reap_with_no_leftovers_prints_no_finish_line(self):
        import atlas_git
        tid = self._team("task one")
        with mock.patch.object(atlas_git, "leftovers", return_value=[], create=True):
            self.assertNotIn("atlas_git.py finish", self._reap(tid))
def _rule_matches(rule: str, command: str) -> bool:
    """Claude allow rule `Bash(<glob>)`: `*` matches any run of characters (also the legacy `:*` suffix)."""
    m = re.fullmatch(r"Bash\((.*)\)", rule, re.S)
    if not m:
        return False
    glob = m.group(1).replace(":*", " *")
    return re.fullmatch(".*".join(re.escape(p) for p in glob.split("*")), command, re.S) is not None


class WorkerAllowTests(unittest.TestCase):
    PROFILES = ("read", "exec", "edit")

    def _any(self, profile, command):
        import atlas_mux

        return any(_rule_matches(r, command) for r in atlas_mux.worker_allow(profile))

    def test_every_profile_may_run_atlas_finding(self):
        cmd = f"python3 {SCRIPTS}/atlas_finding.py --id x --status verified"
        for p in self.PROFILES:
            with self.subTest(profile=p):
                self.assertTrue(self._any(p, cmd), f"no allow rule matches {cmd!r} for profile {p}")

    def test_every_profile_may_post_a_todo_note(self):
        cmd = f"python3 {SCRIPTS}/atlas_todo.py note --root /x --owner y hello"
        for p in self.PROFILES:
            with self.subTest(profile=p):
                self.assertTrue(self._any(p, cmd), f"no allow rule matches {cmd!r} for profile {p}")

    def test_lean_ctx_rewritten_form_of_the_board_and_finding_commands_is_allowed(self):
        """The user-level `lean-ctx hook rewrite` PreToolUse hook turns `python3 X ...` into `<lean-ctx> -c 'python3 X
        ...'` before the permission check, so a plain `Bash(python3 X *)` rule no longer matches and claude -p answers
        "This command requires approval" (reproduced with claude -p: hook alone refuses, adding the wrapped rule allows)."""
        import atlas_mux

        lc = "/opt/homebrew/bin/lean-ctx"
        cmds = (
            f"python3 {SCRIPTS}/atlas_finding.py --id x --status verified --title \"a (x) <= b\"",
            f"python3 {SCRIPTS}/atlas_todo.py note --root /x --owner y hello",
            f"python3 {SCRIPTS}/atlas_todo.py notes --to y --root /x",
            f"python3 {SCRIPTS}/atlas_todo.py report --root /x",
        )
        with mock.patch.object(atlas_mux.shutil, "which", return_value=lc):
            for p in self.PROFILES:
                for cmd in cmds:
                    with self.subTest(profile=p, cmd=cmd[:60]):
                        self.assertTrue(self._any(p, f"{lc} -c '{cmd}'"), f"no allow rule matches the rewritten form of {cmd!r}")
            self.assertFalse(self._any("read", f"{lc} -c 'python3 /tmp/other.py x'"), "the wrapped rules must stay pinned")


class VerifierDefinitionTests(unittest.TestCase):
    def test_finding_command_is_on_one_line(self):
        text = (SCRIPTS.parent / "agents" / "verifier.md").read_text(encoding="utf-8")
        lines = [ln for ln in text.splitlines() if "atlas_finding.py" in ln and "python3" in ln]
        self.assertTrue(lines, "verifier.md must show the atlas_finding.py command")
        for ln in lines:
            self.assertFalse(ln.rstrip().endswith("\\"), f"backslash continuation: {ln!r}")
            for flag in ("--id", "--status", "--evidence", "--by"):
                self.assertIn(flag, ln, f"command must be on one line, missing {flag}: {ln!r}")


if __name__ == "__main__":
    unittest.main()
