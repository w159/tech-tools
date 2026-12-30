"""Shared-checkout teams: the lease table, the guard hook, spawn-team and reap wiring, and the tmux lookup."""

import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "hooks")]

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_env  # noqa: E402
import atlas_lease  # noqa: E402
import atlas_mux  # noqa: E402
import atlas_todo  # noqa: E402
import event_dispatch  # noqa: E402
import team_lease_guard as guard  # noqa: E402

GIT_ENV = dict(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


class _Repo(unittest.TestCase):
    def setUp(self):
        tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.root = os.path.join(tmp, "repo")
        os.makedirs(os.path.join(self.root, "src"))
        for n in ("a.py", "b.py", "c.py"):
            Path(self.root, "src", n).write_text(f"# {n}\n")
        for a in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "base"]):
            subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True, env=dict(os.environ, **GIT_ENV))
        self.created = time.time() - 1

    def team(self, one=(), two=()):
        """Team t1 of editors i1 and i2 with these declared paths, and a verifier v."""
        members = [{"name": "i1", "role": "implementer", "paths": list(one)}, {"name": "i2", "role": "implementer", "paths": list(two)},
                   {"name": "v", "role": "verifier"}]
        table = atlas_lease.seed(self.root, members, ["i1", "i2"])
        atlas_lease.save(self.root, "t1", table)
        Path(self.root, atlas_lease.TEAMS_REL, "t1.json").write_text(json.dumps({"team_id": "t1", "created": self.created}))
        return table["leases"]

    def age(self, rel, seconds):
        """Make `rel` untouched, and its lease unrenewed, for `seconds`."""
        table = atlas_lease.load(self.root, "t1")
        if rel in table["leases"]:
            table["leases"][rel]["at"] = time.time() - seconds
            atlas_lease.save(self.root, "t1", table)
        os.utime(Path(self.root, rel), (time.time() - seconds,) * 2)

    def check(self, who, rel):
        return atlas_lease.check(self.root, "t1", who, os.path.join(self.root, rel))

    def ask(self, who, tool, ti, **env):
        env = {"ATLAS_WORKER_NAME": who, "ATLAS_TEAM_ID": "t1", "ATLAS_PROJECT_ROOT": self.root, **env}
        return guard.decide({"tool_name": tool, "tool_input": ti, "cwd": self.root}, env)

    def edit(self, who, rel, tool="Edit"):
        return self.ask(who, tool, {"file_path": os.path.join(self.root, rel)})


class LeaseTableTests(_Repo):
    def test_a_declared_path_is_its_declarers_and_a_path_two_declare_is_nobodys(self):
        leases = self.team(["src/a.py", "./src/x/", "src/c.py"], ["src/c.py", "src/b.py"])
        self.assertEqual({"src/a.py": "i1", "src/x": "i1", "src/b.py": "i2"}, {p: h["who"] for p, h in leases.items()})

    def test_atlas_state_and_outside_paths_are_never_leased(self):
        self.assertEqual({}, self.team([".atlas/x.json", "../up.py", ".git/config", "."]))
        self.assertEqual({"ok": True}, self.check("i1", ".atlas/x.json"))

    def test_first_edit_takes_a_free_file_and_a_peer_is_told_who_and_how(self):
        self.team()
        self.assertTrue(self.check("i1", "src/a.py")["ok"])
        res = self.check("i2", "src/a.py")
        self.assertFalse(res["ok"])
        self.assertIn("held by i1", res["error"])
        self.assertIn("lease --team t1 --path src/a.py --wait", res["error"])

    def test_a_file_left_alone_moves_to_the_peer_so_two_members_never_block_each_other(self):
        self.team()
        self.check("i1", "src/a.py")
        self.check("i2", "src/b.py")
        self.assertFalse(self.check("i1", "src/b.py")["ok"])
        self.assertFalse(self.check("i2", "src/a.py")["ok"])
        self.age("src/a.py", atlas_lease.IDLE_S + 1)
        self.assertEqual("i1", self.check("i2", "src/a.py")["from"])
        self.assertFalse(self.check("i1", "src/a.py")["ok"])

    def test_a_file_changed_on_disk_a_moment_ago_is_not_idle(self):
        self.team()
        self.check("i1", "src/a.py")
        self.age("src/a.py", 60)
        os.utime(Path(self.root, "src/a.py"))
        self.assertFalse(self.check("i2", "src/a.py")["ok"])

    def test_one_file_of_a_declared_directory_moves_and_the_rest_stays(self):
        self.team(["src"])
        table = atlas_lease.load(self.root, "t1")
        table["leases"]["src"]["at"] -= 60
        atlas_lease.save(self.root, "t1", table)
        self.age("src/a.py", 60)
        self.assertTrue(self.check("i2", "src/a.py")["ok"])
        self.assertFalse(self.check("i1", "src/a.py")["ok"])  # the exact file beats the directory
        self.assertFalse(self.check("i2", "src/b.py")["ok"])  # changed a moment ago

    def test_a_finished_members_files_are_free(self):
        self.team(["src/a.py"])
        self.assertFalse(self.check("i2", "src/a.py")["ok"])
        atlas_todo.note(self.root, "i1", "STATUS: DONE\nexit 0", to="lead")
        self.assertEqual("i1", self.check("i2", "src/a.py")["from"])

    def test_only_one_of_many_at_once_gets_a_file(self):
        self.team()
        got, start = [], threading.Barrier(8)

        def race(who):
            start.wait()
            got.append((who, self.check(who, "src/a.py")["ok"]))

        ts = [threading.Thread(target=race, args=(f"i{1 + n % 2}",)) for n in range(8)]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual(1, len({who for who, ok in got if ok}))

    def test_wait_returns_when_the_file_comes_free(self):
        self.team()
        self.check("i1", "src/a.py")
        with mock.patch.object(atlas_lease, "IDLE_S", 0.6):
            t = time.monotonic()
            self.assertTrue(atlas_lease.wait(self.root, "t1", "i2", "src/a.py", 5)["ok"])
        self.assertLess(time.monotonic() - t, 3)
        self.assertFalse(atlas_lease.wait(self.root, "t1", "i1", "src/a.py", 0)["ok"])

    def test_state_root_and_checkout_can_differ(self):
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        table = atlas_lease.seed(self.root, [{"name": "i1", "paths": ["src/a.py"]}, {"name": "i2"}], ["i1", "i2"])
        atlas_lease.save(other, "t1", table)
        self.assertFalse(atlas_lease.check(other, "t1", "i2", os.path.join(self.root, "src/a.py"))["ok"])

    def test_a_broken_table_lets_everyone_work(self):
        self.team()
        for text in ("{", "[]", '{"leases": 3}'):
            atlas_lease.lease_path(self.root, "t1").write_text(text)
            self.assertEqual({"ok": True}, self.check("i1", "src/a.py"))


class GuardTests(_Repo):
    def test_edit_tools_and_ctx_patch_to_a_peers_file(self):
        self.team(["src/a.py"])
        for tool, key in (("Edit", "file_path"), ("Write", "file_path"), ("NotebookEdit", "notebook_path"), ("edit", "path"),
                          ("mcp__lean-ctx__ctx_patch", "path")):
            self.assertIn("held by i1", self.ask("i2", tool, {key: "src/a.py"}) or "", tool)
        self.assertIsNone(self.edit("i1", "src/a.py"))
        self.assertIsNone(self.edit("i2", "src/new.py", "Write"))

    def test_whole_file_write_after_a_move_is_sent_back_to_read_once(self):
        self.team()
        self.edit("i1", "src/a.py")
        self.age("src/a.py", 60)
        self.assertIn("Read it again", self.edit("i2", "src/a.py", "Write"))
        self.assertIsNone(self.edit("i2", "src/a.py", "Write"))

    def test_shell_write_to_a_peers_file(self):
        self.team(["src/a.py"])
        for cmd in ("echo x > src/a.py", "sed -i s/a/b/ src/a.py", "cp src/b.py src/a.py"):
            self.assertIn("held by i1", self.ask("i2", "Bash", {"command": cmd}) or "", cmd)
            self.assertIn("held by i1", self.ask("i2", "mcp__lean-ctx__ctx_shell", {"command": cmd}) or "", cmd)
        for cmd in ("cat src/a.py", "python3 -m pytest src/a.py", "echo x > src/b.py"):
            self.assertIsNone(self.ask("i2", "Bash", {"command": cmd}), cmd)

    def test_git_that_wipes_unsaved_work_is_refused(self):
        self.team(["src/a.py"], ["src/b.py"])
        for cmd in ("git stash", "git stash -u", "git stash push -m x", "git reset --hard", "git reset --hard HEAD~1", "git clean -fd",
                    "git checkout -- .", "git checkout .", "git checkout main", "git switch main", "git restore .", "git restore src/a.py",
                    "git checkout -- src/b.py src/a.py", "cd src && git stash", "git -C src checkout -- a.py", "bash -c 'git stash'"):
            self.assertIn("unsaved work", self.ask("i2", "Bash", {"command": cmd}) or "", cmd)
        for cmd in ("git status", "git diff", "git stash list", "git show HEAD:src/a.py", "git reset", "git restore --staged src/a.py",
                    "git clean -n", "git clean -nfd", "git checkout -- src/b.py", "git restore src/b.py", "git log -- src/a.py", "echo git stash"):
            self.assertIsNone(self.ask("i2", "Bash", {"command": cmd}), cmd)

    def test_only_seats_of_a_leased_team_are_touched(self):
        self.team(["src/a.py"])
        ti = {"file_path": os.path.join(self.root, "src/a.py")}
        self.assertIsNone(self.ask("", "Edit", ti))
        self.assertIsNone(self.ask("i2", "Edit", ti, ATLAS_CREW_WORKER="1"))
        self.assertIsNone(self.ask("i2", "Edit", ti, ATLAS_TEAM_ID="other"))

    def test_the_real_dispatcher_denies(self):
        self.team(["src/a.py"])
        env = dict(os.environ, ATLAS_WORKER_NAME="i2", ATLAS_TEAM_ID="t1", ATLAS_PROJECT_ROOT=self.root)
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "s", "cwd": self.root,
                   "tool_input": {"file_path": os.path.join(self.root, "src/a.py"), "old_string": "#", "new_string": "##"}}
        out = subprocess.run([sys.executable, event_dispatch.__file__, "PreToolUse"], input=json.dumps(payload), capture_output=True,
                             text=True, env=env, cwd=self.root).stdout
        self.assertIn('"deny"', out)
        self.assertIn("held by i1", out)


class TeamWiringTests(_Repo):
    def _spawn(self, *extra, **env):
        args = atlas_mux._parser().parse_args(
            ["spawn-team", "--class", "implement", "--effort", "medium", "--root", self.root, "--json", "--team-id", "t7",
             "--task", "do\n## member: implementer\nPATHS: src/a.py\nx\n## member: implementer-2\ny\n## member: verifier\nz", *extra])
        seen = []

        def launch(rec, member, *_a, **_k):
            seen.append((member["name"], atlas_mux.team_brief(rec, member, self.root, "c", "lead"), atlas_mux._lease_env(self.root, "t7")))
            return {"ok": True}

        clean = {k: v for k, v in os.environ.items() if k not in ("ATLAS_ISOLATION", "ATLAS_COLONY_TRANSPORT")}
        with mock.patch.dict(os.environ, {**clean, "ATLAS_MUX_WORKER_CMD": "true", "ATLAS_COLONY_TRANSPORT": "claude-bg", **env}, clear=True), \
                mock.patch.object(atlas_mux, "_launch_member", launch), mock.patch.object(atlas_mux, "supervise", lambda rec, spawn, *_a, **_k: [
                    {"name": m["name"], **spawn(m)} for m in rec["members"] if m["role"] == "implementer"]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0, atlas_mux.cmd_spawn_team(args), out.getvalue())
        return json.loads(out.getvalue().strip().splitlines()[-1]), seen

    def test_two_editors_share_the_checkout_with_leases_until_reap(self):
        out, seen = self._spawn()
        self.assertEqual(("shared", {}), (out["isolation"], out["worktrees"]))
        table = atlas_lease.load(self.root, "t7")
        first = seen[0][0]
        self.assertEqual({"src/a.py": first}, {p: h["who"] for p, h in table["leases"].items()})
        self.assertIn("Yours: src/a.py", seen[0][1])
        self.assertIn(f"Held: src/a.py ({first})", seen[1][1])
        self.assertEqual({"ATLAS_TEAM_ID": "t7"}, seen[0][2])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(atlas_mux, "_claude_workers", lambda *_a: []):
            atlas_mux.cmd_reap(argparse.Namespace(team="t7", root=self.root, json=True))
        self.assertIsNone(atlas_lease.load(self.root, "t7"))

    def test_worktrees_and_one_at_a_time_need_no_leases(self):
        out, seen = self._spawn(ATLAS_ISOLATION="worktree")
        self.assertEqual("worktree", out["isolation"])
        self.assertIsNone(atlas_lease.load(self.root, "t7"))
        self.assertNotIn("one checkout", seen[0][1])
        shutil.rmtree(os.path.join(self.root, ".atlas", ".run"))
        self._spawn("--sequential")
        self.assertIsNone(atlas_lease.load(self.root, "t7"))

    def test_lease_command(self):
        self.team()
        self.check("i1", "src/a.py")

        def run(who, *argv):
            with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": who}), contextlib.redirect_stdout(io.StringIO()) as out:
                rc = atlas_mux.main(["lease", "--team", "t1", "--root", self.root, *argv])
            return rc, json.loads(out.getvalue())

        self.assertEqual("i1", run("", )[1]["leases"]["src/a.py"]["who"])
        self.assertEqual(1, run("i2", "--path", "src/a.py")[0])
        self.age("src/a.py", 60)
        rc, out = run("i2", "--path", "src/a.py", "--wait", "1")
        self.assertEqual(0, rc)
        self.assertIn("read it again", out["next"])
        self.assertEqual(2, run("v", "--path", "src/a.py")[0])


class FindTmuxTests(unittest.TestCase):
    def setUp(self):
        self.empty, self.bin = (tempfile.mkdtemp() for _ in range(2))
        for d in (self.empty, self.bin):
            self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        self.fake = Path(self.bin, "tmux")
        self.fake.write_text("#!/bin/sh\n")
        self.fake.chmod(0o755)

    def find(self, dirs=(), **env):
        with mock.patch.dict(os.environ, {"PATH": self.empty, "ATLAS_TMUX_BIN": "", **env}), mock.patch.object(atlas_env, "TMUX_DIRS", dirs):
            return atlas_env.find_tmux(), os.environ["PATH"]

    def test_found_off_path_and_put_on_path(self):
        for kw in ({"dirs": (self.bin,)}, {"ATLAS_TMUX_BIN": str(self.fake)}):
            hit, path = self.find(**kw)
            self.assertEqual(str(self.fake), hit)
            self.assertTrue(path.startswith(self.bin + os.pathsep))

    def test_none_when_nowhere_or_when_a_test_stubs_which(self):
        self.assertIsNone(self.find()[0])
        self.assertIsNone(self.find(dirs=(self.bin,), ATLAS_TMUX_BIN="off")[0])
        with mock.patch("shutil.which", lambda *_a, **_k: None):
            self.assertIsNone(atlas_env.find_tmux())


if __name__ == "__main__":
    unittest.main()
