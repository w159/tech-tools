"""Shared-checkout teams: lease table, worker guard, spawn-team wiring, stray sweep, tmux lookup (17.56)."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hooks"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_env  # noqa: E402
import atlas_lease  # noqa: E402
import atlas_mux  # noqa: E402
import team_lease_guard  # noqa: E402

GIT_ENV = dict(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
NEVER = lambda _owner: False  # noqa: E731


def _git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True,
                          env=dict(os.environ, **GIT_ENV)).stdout.strip()


def _members(*specs):
    return [{"name": n, "role": r, "paths": list(p)} for n, r, p in specs]


class _Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.root, "src"))
        for n in ("a.py", "b.py", "c.py"):
            Path(self.root, "src", n).write_text(f"# {n}\n")
        _git(self.root, "init", "-q", "-b", "main")
        _git(self.root, "add", ".")
        _git(self.root, "commit", "-q", "-m", "base")

    def team(self, members=None):
        members = members or _members(("i1", "implementer", ["src/a.py"]), ("i2", "implementer", ["src/b.py"]),
                                      ("v1", "verifier", []))
        return atlas_lease.init_team(self.root, "t1", members)


class LeaseTableTests(_Repo):
    def test_plan_seeds_declared_paths_first_declarer_wins(self):
        p = atlas_lease.plan(_members(("i1", "implementer", ["src/a.py", "./src/x/"]),
                                      ("i2", "implementer", ["src/a.py", "src/b.py"]), ("v", "verifier", ["src/c.py"])))
        self.assertEqual(["i1", "i2"], p["editors"])
        self.assertEqual({"src/a.py": "i1", "src/x/": "i1", "src/b.py": "i2"}, p["leases"])
        self.assertEqual([{"path": "src/a.py", "owners": ["i1", "i2"]}], p["contested"])

    def test_atlas_state_and_outside_paths_are_never_leased(self):
        p = atlas_lease.plan(_members(("i1", "implementer", [".atlas/x.json", "../up.py", ".git/config"])))
        self.assertEqual({}, p["leases"])

    def test_peer_file_denied_with_owner_and_handoff_command(self):
        self.team()
        ok, reason, _ = atlas_lease.check_edit(self.root, "t1", "i2", os.path.join(self.root, "src/a.py"), NEVER)
        self.assertFalse(ok)
        self.assertIn("leased to i1", reason)
        self.assertIn("lease claim --team t1 --path src/a.py", reason)

    def test_own_file_allowed_and_unleased_file_is_taken_on_first_edit(self):
        self.team()
        self.assertTrue(atlas_lease.check_edit(self.root, "t1", "i1", "src/a.py", NEVER)[0])
        self.assertTrue(atlas_lease.check_edit(self.root, "t1", "i2", os.path.join(self.root, "src/c.py"), NEVER)[0])
        self.assertEqual("i2", atlas_lease.owner_of(atlas_lease.load(self.root, "t1"), "src/c.py"))
        self.assertFalse(atlas_lease.check_edit(self.root, "t1", "i1", "src/c.py", NEVER)[0])

    def test_read_only_member_never_takes_a_lease(self):
        self.team()
        self.assertTrue(atlas_lease.check_edit(self.root, "t1", "v1", "src/c.py", NEVER)[0])
        self.assertIsNone(atlas_lease.owner_of(atlas_lease.load(self.root, "t1"), "src/c.py"))

    def test_finished_owner_releases_its_files(self):
        self.team()
        ok, why, _ = atlas_lease.check_edit(self.root, "t1", "i2", "src/a.py", lambda o: o == "i1")
        self.assertTrue(ok)
        self.assertIn("moved to i2", why)

    def test_directory_lease_covers_files_under_it(self):
        self.team(_members(("i1", "implementer", ["src/"]), ("i2", "implementer", ["docs"])))
        self.assertFalse(atlas_lease.check_edit(self.root, "t1", "i2", "src/new.py", NEVER)[0])

    def test_give_and_claim(self):
        self.team()
        self.assertFalse(atlas_lease.give(self.root, "t1", "i2", "src/a.py", "i2")["ok"])
        self.assertTrue(atlas_lease.give(self.root, "t1", "i1", "src/a.py", "i2")["ok"])
        self.assertTrue(atlas_lease.check_edit(self.root, "t1", "i2", "src/a.py", NEVER)[0])
        self.assertFalse(atlas_lease.claim(self.root, "t1", "i1", "src/a.py", NEVER)["ok"])
        self.assertTrue(atlas_lease.claim(self.root, "t1", "i1", "src/a.py", NEVER, force=True)["ok"])

    def test_no_table_means_no_restriction(self):
        self.assertTrue(atlas_lease.check_edit(self.root, "nope", "i1", "src/a.py", NEVER)[0])
        self.assertFalse(atlas_lease.claim(self.root, "nope", "i1", "src/a.py", NEVER)["ok"])

    def test_remove_deletes_table_and_lock(self):
        self.team()
        atlas_lease.check_edit(self.root, "t1", "i1", "src/a.py", NEVER)
        self.assertTrue(atlas_lease.remove(self.root, "t1"))
        self.assertEqual([], list(atlas_lease.lease_path(self.root, "t1").parent.iterdir()))

    def test_table_is_not_globbed_as_a_team_record(self):
        self.team()
        self.assertEqual([], list((Path(self.root) / atlas_lease.TEAMS_REL).glob("*.json")))

    def test_brief_line_is_one_short_line(self):
        self.team()
        line = atlas_lease.brief_line(atlas_lease.load(self.root, "t1"), "i2", "t1")
        self.assertNotIn("\n", line)
        self.assertIn("yours src/b.py", line)
        self.assertIn("i1: src/a.py", line)
        self.assertLess(len(line), 420)


class GuardTests(_Repo):
    def env(self, who="i2", **kw):
        return dict({"ATLAS_WORKER_NAME": who, "ATLAS_TEAM_ID": "t1", "ATLAS_PROJECT_ROOT": self.root}, **kw)

    def payload(self, tool, **ti):
        return {"tool_name": tool, "tool_input": ti, "cwd": self.root}

    def test_edit_of_peer_file_denied(self):
        self.team()
        reason = team_lease_guard.decide(self.payload("Edit", file_path="src/a.py"), self.env())
        self.assertIn("leased to i1", reason)

    def test_edit_of_own_or_new_file_allowed(self):
        self.team()
        self.assertIsNone(team_lease_guard.decide(self.payload("Write", file_path=f"{self.root}/src/b.py"), self.env()))
        self.assertIsNone(team_lease_guard.decide(self.payload("Edit", file_path="src/new.py"), self.env()))

    def test_ctx_patch_uses_path(self):
        self.team()
        self.assertTrue(team_lease_guard.decide(self.payload("mcp__lean-ctx__ctx_patch", path="src/a.py"), self.env()))

    def test_bash_write_onto_peer_file_denied(self):
        self.team()
        self.assertTrue(team_lease_guard.decide(self.payload("Bash", command="echo x > src/a.py"), self.env()))
        self.assertIsNone(team_lease_guard.decide(self.payload("Bash", command="cat src/a.py"), self.env()))

    def test_inactive_for_lead_crew_and_unleased_teams(self):
        self.team()
        p = self.payload("Edit", file_path="src/a.py")
        self.assertIsNone(team_lease_guard.decide(p, {"ATLAS_PROJECT_ROOT": self.root}))
        self.assertIsNone(team_lease_guard.decide(p, self.env(ATLAS_CREW_WORKER="1")))
        self.assertIsNone(team_lease_guard.decide(p, self.env(ATLAS_TEAM_ID="other")))

    def test_main_prints_deny_json(self):
        self.team()
        raw = json.dumps(self.payload("Edit", file_path="src/a.py"))
        out = io.StringIO()
        with mock.patch.dict(os.environ, self.env()), mock.patch("sys.stdin", io.StringIO(raw)), \
                contextlib.redirect_stdout(out):
            self.assertEqual(0, team_lease_guard.main())
        self.assertEqual("deny", json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"])

    def test_bound_in_the_dispatcher_for_edits_and_bash(self):
        import event_dispatch

        for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "mcp__lean-ctx__ctx_patch"):
            self.assertIn("team_lease_guard", event_dispatch.select("PreToolUse", tool, harness="claude"), tool)
        self.assertNotIn("team_lease_guard", event_dispatch.select("PreToolUse", "Read", harness="claude"))


SPLIT = "## member: implementer\nPATHS: src/a.py\nwork a\n## member: implementer-2\nwork b\n"


class SpawnTeamWiringTests(_Repo):
    def test_auto_isolation_is_shared_with_a_lease_plan_and_no_worktrees(self):
        tf = os.path.join(self.tmp, "task.md")
        Path(tf).write_text(SPLIT)
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ATLAS_ISOLATION": "", "ATLAS_MUX_WORKER_CMD": "true"}), \
                contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "implement", "--effort", "medium",
                                   "--task-file", tf, "--paths", "src", "--root", self.root, "--dry-run"])
        self.assertEqual(0, code)
        team = json.loads(buf.getvalue().splitlines()[-1])["team"]
        self.assertEqual("shared", team["isolation"])
        self.assertEqual({}, team["worktrees"])
        self.assertIn("src/a.py", team["lease_plan"]["leases"])

    def test_brief_carries_the_lease_line_for_editors_only(self):
        members = _members(("i1", "implementer", ["src/a.py"]), ("i2", "implementer", []), ("v1", "verifier", []))
        self.team(members)
        rec = {"team_id": "t1", "members": members, "file_scope": ["src"], "task": "t", "lease_plan": {},
               "worktrees": {}}
        self.assertIn("Shared checkout, no worktree", atlas_mux.team_brief(rec, members[1], self.root, "c", "lead"))
        self.assertNotIn("Shared checkout", atlas_mux.team_brief(rec, members[2], self.root, "c", "lead"))

    def test_worker_env_names_the_team_only_when_it_has_leases(self):
        self.assertEqual({}, atlas_mux._lease_env(self.root, "t1"))
        self.team()
        self.assertEqual({"ATLAS_TEAM_ID": "t1"}, atlas_mux._lease_env(self.root, "t1"))

    def test_lease_subcommand(self):
        self.team()

        def run(*a):
            buf = io.StringIO()
            with mock.patch.dict(os.environ, {"ATLAS_WORKER_NAME": ""}), contextlib.redirect_stdout(buf):
                code = atlas_mux.main(["lease", *a, "--team", "t1", "--root", self.root])
            return code, json.loads(buf.getvalue().splitlines()[-1])

        code, out = run("list")
        self.assertEqual((0, "i1"), (code, out["leases"]["src/a.py"]))
        self.assertEqual(1, run("give", "--path", "src/a.py", "--to", "i2", "--as", "i2")[0])
        self.assertEqual(0, run("give", "--path", "src/a.py", "--to", "i2", "--as", "i1")[0])
        self.assertEqual(0, run("claim", "--path", "src/a.py", "--force")[0])  # the lead may override
        self.assertEqual("lead", run("list")[1]["leases"]["src/a.py"])


class StraySweepTests(_Repo):
    def _wt(self, name, old=True):
        path = os.path.join(self.root, ".atlas", "wt", name)
        _git(self.root, "worktree", "add", "-q", "-b", f"worker/{name}", path)
        if old:
            past = time.time() - 3600
            os.utime(path, (past, past))
        return path

    def test_removes_idle_strays_keeps_work_and_live_teams(self):
        idle = self._wt("tdead-implementer-1")
        busy = self._wt("tdead-implementer-2")
        Path(busy, "src", "a.py").write_text("# edited\n")
        _git(busy, "commit", "-qam", "unique work")
        live = self._wt("tlive-implementer-1")
        fresh = self._wt("tfresh-implementer-1", old=False)
        teams = Path(self.root) / atlas_mux.TEAMS_REL
        teams.mkdir(parents=True, exist_ok=True)
        (teams / "tlive.json").write_text("{}")
        _git(self.root, "branch", "worker/tgone-implementer-1")  # no worktree, nothing unique
        out = atlas_mux._sweep_strays(self.root)
        self.assertEqual(sorted(["worker/tdead-implementer-1", "worker/tgone-implementer-1"]), sorted(out["removed"]))
        self.assertEqual(["worker/tdead-implementer-2"], [k["branch"] for k in out["kept"]])
        self.assertFalse(os.path.isdir(idle))
        branches = _git(self.root, "branch", "--format=%(refname:short)").split()
        for b in ("worker/tdead-implementer-2", "worker/tlive-implementer-1", "worker/tfresh-implementer-1", "main"):
            self.assertIn(b, branches)
        self.assertTrue(os.path.isdir(live) and os.path.isdir(fresh))

    def test_off_switch_and_plain_dir(self):
        self._wt("tdead-implementer-1")
        with mock.patch.dict(os.environ, {"ATLAS_STRAY_SWEEP": "off"}):
            self.assertEqual({"removed": [], "kept": []}, atlas_mux._sweep_strays(self.root))
        self.assertEqual({"removed": [], "kept": []}, atlas_mux._sweep_strays(self.tmp))


class FindTmuxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bin = os.path.join(self.tmp, "bin")
        os.mkdir(self.bin)
        self.empty = os.path.join(self.tmp, "empty")
        os.mkdir(self.empty)

    def test_finds_tmux_off_path_and_puts_its_dir_on_path(self):
        fake = os.path.join(self.bin, "tmux")
        Path(fake).write_text("#!/bin/sh\n")
        os.chmod(fake, 0o755)
        with mock.patch.dict(os.environ, {"PATH": self.empty, "ATLAS_TMUX_BIN": fake}):
            self.assertEqual(fake, atlas_env.find_tmux())
            self.assertTrue(os.environ["PATH"].startswith(self.bin + os.pathsep))

    def test_none_when_nowhere(self):
        with mock.patch.dict(os.environ, {"PATH": self.empty, "ATLAS_TMUX_BIN": ""}), \
                mock.patch.object(atlas_env, "TMUX_DIRS", ()):
            self.assertIsNone(atlas_env.find_tmux())

    def test_a_stubbed_which_owns_the_answer(self):
        with mock.patch("shutil.which", lambda *_a, **_k: None):
            self.assertIsNone(atlas_env.find_tmux())
            self.assertEqual("claude-bg", atlas_mux.transport() if not os.environ.get("ATLAS_COLONY_TRANSPORT") else "claude-bg")


if __name__ == "__main__":
    unittest.main()
