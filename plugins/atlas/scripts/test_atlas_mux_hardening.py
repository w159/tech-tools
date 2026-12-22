#!/usr/bin/env python3
"""Audit batch 6a (A-032, A-062..A-068): atlas_mux bounds its workers and git calls, keeps late commits,
and does not leak tokens or secrets. No tmux, no real team: run-worker runs a shell override in a temp root."""

import argparse
import contextlib
import io
import json
import os
import subprocess
import threading
import time
import unittest
from unittest import mock

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_launch  # noqa: E402
import atlas_mux as mux  # noqa: E402
import test_atlas_mux_more as base  # noqa: E402

TmpCase = base.TmpCase


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # A killed process whose parent is gone stays a zombie until PID 1 reaps it, and some
    # container init processes never do: a zombie has stopped running, so it counts as dead.
    try:
        with open("/proc/%d/stat" % pid, encoding="utf-8") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


class WorkerRun(TmpCase):
    run_worker = base.RunWorkerInProcess.run_worker
    notes = base.RunWorkerInProcess.notes

    def _fast_budget(self):
        real = threading.Timer
        for p in (
            mock.patch.object(mux, "_worker_budget_min", return_value=1),
            mock.patch.object(mux.threading, "Timer", lambda _interval, fn: real(0.4, fn)),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_a032_budget_kills_the_group_and_posts_exit_124(self):
        self._fast_budget()
        pidfile = os.path.join(self.root, "child.pid")
        t0 = time.time()
        rc, _, _ = self.run_worker(f"sleep 8 & echo $! > {pidfile}; wait")
        self.assertLess(time.time() - t0, 6)
        self.assertEqual(rc, 124)
        self.assertEqual(self.notes()[-1]["text"].splitlines()[-1], "exit 124 [failed: over budget]")
        time.sleep(0.3)
        self.assertFalse(_alive(int(open(pidfile).read())), "grandchild must die with the group")

    def test_budget_warns_waits_out_grace_then_salvages_the_worker_diff(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        for k, v in (("user.name", "t"), ("user.email", "t@t")):
            subprocess.run(["git", "-C", self.root, "config", k, v], check=True)
        tracked = os.path.join(self.root, "a.txt")
        with open(tracked, "w") as f:
            f.write("old\n")
        subprocess.run(["git", "-C", self.root, "add", "a.txt"], check=True)
        subprocess.run(["git", "-C", self.root, "commit", "-qm", "base"], check=True)
        real = threading.Timer
        delays = []

        def timer(interval, fn):
            delays.append(interval)
            return real(0.3, fn)

        for p in (
            mock.patch.object(mux, "_worker_budget_min", return_value=1),
            mock.patch.object(mux, "_worker_grace_s", return_value=2),
            mock.patch.object(mux.threading, "Timer", timer),
        ):
            p.start()
            self.addCleanup(p.stop)
        t0 = time.time()
        # the worker edits a tracked file and an untracked one, then outlives budget + grace
        rc, _, _ = self.run_worker("echo new > a.txt; echo x > b.txt; sleep 8", cwd=self.root)
        self.assertEqual(rc, 124)
        self.assertEqual(delays, [60, 2])  # budget timer, then the grace timer
        self.assertLess(time.time() - t0, 6)
        texts = [n["text"] for n in self.notes()]
        self.assertTrue(any("2s grace" in t for t in texts), texts)
        patch = os.path.join(self.root, ".atlas", ".run", "salvage", "r1-W9.patch")
        body = open(patch).read()
        self.assertIn("+new", body)
        self.assertIn("# untracked: b.txt", body)
        self.assertIn(f"salvage patch: {patch}", texts[-1])

    def test_budget_without_grace_keeps_the_immediate_kill(self):
        self._fast_budget()
        with mock.patch.object(mux, "_worker_grace_s", return_value=0):
            rc, _, _ = self.run_worker("sleep 8")
        self.assertEqual(rc, 124)

    def test_a064_signal_handlers_installed_before_popen_and_own_session(self):
        seen = {}

        real = mux.subprocess.Popen

        def popen(argv, *a, **kw):
            if argv[:1] != ["/bin/sh"]:
                return real(argv, *a, **kw)
            seen["session"] = kw.get("start_new_session")
            raise OSError("stop here")

        with mock.patch.object(mux.subprocess, "Popen", popen):
            rc, _, installed = self.run_worker("true")
        self.assertEqual(rc, 127)
        self.assertTrue(installed, "handlers must exist before Popen runs")
        self.assertTrue(seen["session"])

    def test_a064_result_prose_with_401_is_not_a_failure(self):
        line = '{"type":"result","result":"fixed the 401 unauthorized redirect"}'
        rc, _, _ = self.run_worker(f"printf '%s\\n' '{line}'")
        self.assertEqual(rc, 0)

    def test_a064_error_event_still_fails(self):
        rc, _, _ = self.run_worker("""printf '%s\\n' '{"type":"error","message":"401 unauthorized"}'""")
        self.assertEqual(rc, 1)

    def test_a064_board_lock_timeout_still_writes_exit_line(self):
        with mock.patch.object(mux.atlas_todo, "note", side_effect=[None, TimeoutError("lock")]):
            rc, _, _ = self.run_worker("echo hi")
        self.assertEqual(rc, 0)
        log = os.path.join(self.root, ".atlas", ".run", "logs", "W9.log")
        self.assertIn("exit 0", open(log).read())


class WaitClock(TmpCase):
    def wait(self, rec, **kw):
        os.makedirs(mux._team_dir(self.root), exist_ok=True)
        mux._save_team(mux._team_dir(self.root) / f"{rec['team_id']}.json", rec)
        args = argparse.Namespace(team=rec["team_id"], root=self.root, timeout=0.0, poll=0.01, progress=0, json=True,
                                  kill_on_timeout=False)
        for k, v in kw.items():
            setattr(args, k, v)
        out = io.StringIO()
        none = subprocess.CompletedProcess([], 1, "", "")
        with mock.patch.object(mux, "_worker_budget_min", return_value=1), mock.patch.object(mux, "_team_panes", return_value=[]), \
                mock.patch.object(mux, "_tmux", return_value=none), mock.patch.object(mux, "_exited", return_value=False), \
                contextlib.redirect_stdout(out):
            mux._wait_team(args, self.root, rec)
        return json.loads(out.getvalue())

    def test_a065_default_timeout_is_budget_plus_60(self):
        self.assertIsNone(mux._parser().parse_args(["wait", "--team", "t1"]).timeout)
        rec = {"team_id": "t1", "members": [{"name": "w1"}], "transport": "claude-bg", "created": 0}
        ticks = iter(range(0, 10**6, 1000))  # a clock that jumps 1000 s per read: the loop ends after one pass
        with mock.patch.object(mux.time, "time", lambda: next(ticks)):
            out = self.wait(rec, timeout=None)
        self.assertEqual(out["timeout_s"], 120)  # budget 1 min + 60 s

    def test_a065_member_budget_starts_at_its_own_launch(self):
        now = time.time()
        rec = {"team_id": "t2", "members": [{"name": "w1"}, {"name": "v1"}], "transport": "tmux",
               "created": now - 3600, "launched": {"v1": now}}
        out = self.wait(rec)
        self.assertEqual(out["over_budget"], ["w1"])


_GIT_ENV = dict(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


class GitCalls(TmpCase):
    def git(self, *a):
        return subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True, text=True,
                              env=dict(os.environ, **_GIT_ENV)).stdout.strip()

    def repo(self):
        self.git("init", "-q", "-b", "main")
        open(os.path.join(self.root, "a.txt"), "w").write("a")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "init")

    def test_a062_git_wrapper_times_out_with_rc_124_and_no_stdin(self):
        with mock.patch.object(mux.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 1)):
            res = mux._git(["status"], self.root, timeout=1)
        self.assertEqual(res.returncode, 124)
        with mock.patch.object(mux.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            mux._git(["status"], self.root)
        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(run.call_args.kwargs["timeout"], 30)

    def test_a062_reap_worktrees_survives_git_timeouts(self):
        rec = {"worktrees": {"m": {"path": self.root, "branch": "worker/m"}}}
        with mock.patch.object(mux.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 1)):
            removed, kept = mux._reap_worktrees(self.root, rec)
        self.assertEqual(removed, [])
        self.assertEqual([k["member"] for k in kept], ["m"])

    def test_a063_late_commit_keeps_the_branch(self):
        self.repo()
        self.git("checkout", "-q", "-b", "worker/x")
        open(os.path.join(self.root, "b.txt"), "w").write("b")
        self.git("add", "b.txt")
        self.git("commit", "-q", "-m", "late")
        self.git("checkout", "-q", "main")
        rec = {"worktrees": {"m": {"path": os.path.join(self.root, "gone"), "branch": "worker/x"}}}
        with mock.patch.object(mux, "_ahead_of_others", side_effect=[0, 1]):  # clean at first look, a commit after
            removed, kept = mux._reap_worktrees(self.root, rec)
        self.assertEqual(removed, [])
        self.assertEqual(kept[0]["ahead"], 1)
        self.assertIn("worker/x", self.git("branch", "--list", "worker/x"))

    def test_a067_snapshot_leaves_secrets_out(self):
        self.repo()
        for name in (".env", "k.pem", "sub/id.key", "sub/credentials-prod.json", ".claude/settings.local.json", "keep.txt"):
            path = os.path.join(self.root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").write("x")
        tree = mux._tree_snapshot(self.root)
        names = self.git("ls-tree", "-r", "--name-only", tree).splitlines()
        self.assertIn("keep.txt", names)
        self.assertEqual([n for n in names if n.endswith((".env", ".pem", ".key")) or "credentials" in n or "settings.local" in n], [])


class WaiterAndReap(TmpCase):
    def test_a066_waiter_marker_with_a_different_start_time_is_a_reused_pid(self):
        mux._team_dir(self.root).mkdir(parents=True)
        marker = mux._waiter_path(self.root, "tw", os.getpid())
        marker.write_text(f"{os.getpid()} Sat Jan  1 00:00:00 2000")
        self.assertFalse(mux.team_watched(self.root, "tw"))
        marker.write_text(f"{os.getpid()} {mux._proc_start(os.getpid())}")
        self.assertTrue(mux.team_watched(self.root, "tw"))
        marker.write_text(str(os.getpid()))  # an older install's marker: the pid alone
        self.assertTrue(mux.team_watched(self.root, "tw"))

    def test_a066_spawn_team_saves_the_record_atomically(self):
        src = open(mux.__file__).read()
        start = src.index("def cmd_spawn_team")
        body = src[start : src.index("\ndef _load_team", start)]
        self.assertNotIn("path.write_text(json.dumps(rec", body)

    def reap(self, rec):
        os.makedirs(mux._team_dir(self.root), exist_ok=True)
        mux._save_team(mux._team_dir(self.root) / f"{rec['team_id']}.json", rec)
        tokens = os.path.join(self.root, ".atlas", ".run", "tokens")
        os.makedirs(tokens)
        leftover = os.path.join(tokens, "impl-abc.token")
        open(leftover, "w").write("secret")
        out, err = io.StringIO(), io.StringIO()
        none = subprocess.CompletedProcess([], 1, "", "")
        with mock.patch.object(mux, "_tmux", return_value=none), mock.patch.object(mux, "_kill_notes", wraps=mux._kill_notes) as kn, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            mux.main(["reap", "--json", "--team", rec["team_id"], "--root", self.root])
        return json.loads(out.getvalue().strip().splitlines()[-1]), err.getvalue(), leftover, kn

    def test_a066_a067_a068_reap_plan_token_sweep_and_held_members(self):
        rec = {"team_id": "rp", "members": [{"name": "impl", "role": "implementer"}, {"name": "ver", "role": "verifier"}],
               "transport": "claude-bg", "created": time.time(), "held_members": ["ver"],
               "worktrees": {"impl": {"path": os.path.join(self.root, "wt"), "branch": "worker/rp-impl"}}}
        with mock.patch.object(mux, "_claude_workers", return_value=[]):
            _, err, leftover, kn = self.reap(rec)
        self.assertFalse(os.path.exists(leftover), "unconsumed token file must be swept")
        self.assertEqual(kn.call_args.args[1], ["impl"], "a held member that never launched gets no exit 137")
        plan = [ln for ln in err.splitlines() if ln.startswith("reap plan:")]
        self.assertEqual(len(plan), 3)
        self.assertIn("merge worker/rp-impl", plan[0])


class GoneTargetAndLogCap(TmpCase):
    def log_path(self):
        os.makedirs(os.path.join(self.root, ".atlas", ".run", "logs"), exist_ok=True)
        return os.path.join(self.root, ".atlas", ".run", "logs", "atlas_mux.log")

    @contextlib.contextmanager
    def tmux_says(self, stderr):
        """Real `_tmux` and logging over a mocked tmux binary; no tmux server is touched."""
        res = subprocess.CompletedProcess([], 1, "", stderr)
        with mock.patch.dict(os.environ, {"ATLAS_PROJECT_ROOT": self.root}), \
                mock.patch.object(mux.atlas_paths, "_is_non_project", return_value=False), \
                mock.patch.object(mux, "_tmux_run", return_value=res) as run:
            yield run

    def test_gone_target_stops_polling_and_logs_once(self):
        log = self.log_path()
        rec = {"target": "atlas-work:todo-t1", "started_at": 1.0}
        with self.tmux_says("can't find window: todo-t1") as run:
            for _ in range(5):
                self.assertFalse(atlas_launch.launch_live(rec))
            self.assertEqual(run.call_count, 1, "a gone target is not polled again")
            self.assertFalse(atlas_launch.is_live(rec["target"]))  # another poller: asks, adds no line
            self.assertFalse(atlas_launch.launch_live({**rec, "started_at": 2.0}))  # a relaunch is probed
            self.assertEqual(run.call_count, 3)
        with open(log, encoding="utf-8") as fh:
            self.assertEqual(len(fh.readlines()), 1)

    def test_wait_ends_when_the_session_is_gone(self):
        rec = {"team_id": "tg", "members": [{"name": "w1"}], "transport": "tmux", "created": time.time()}
        os.makedirs(mux._team_dir(self.root), exist_ok=True)
        mux._save_team(mux._team_dir(self.root) / "tg.json", rec)
        self.log_path()
        args = argparse.Namespace(team="tg", root=self.root, timeout=30.0, poll=0.01, progress=0, json=True,
                                  kill_on_timeout=False)
        out, t0 = io.StringIO(), time.time()
        with self.tmux_says("no server running on /tmp/x"), contextlib.redirect_stdout(out), \
                mock.patch.object(mux, "_worker_budget_min", return_value=0), \
                mock.patch.object(mux, "_exited", return_value=False):
            mux._wait_team(args, self.root, rec)
        self.assertLess(time.time() - t0, 10, "wait kept polling a gone session")
        self.assertTrue(json.loads(out.getvalue())["members"][0]["dead_without_report"])

    def test_mux_log_rotates_at_the_size_cap(self):
        log = self.log_path()
        with self.tmux_says("boom"), mock.patch.object(mux, "MUX_LOG_MAX_BYTES", 10):
            for n in range(5):
                mux._tmux("new-session", str(n))
        for path, n in ((log, 4), (log + ".1", 3), (log + ".2", 2)):
            with open(path, encoding="utf-8") as fh:
                self.assertIn(f"new-session {n} ", fh.read())
        self.assertFalse(os.path.exists(log + ".3"))


if __name__ == "__main__":
    unittest.main()
