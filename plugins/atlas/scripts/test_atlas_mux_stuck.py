"""Stuck seats: a finished seat closes, a busy one looks busy, and a lost or stranded team is reported.
No tmux server is touched: run-worker runs as a plain process over a stub command, and `_tmux` is mocked."""

import argparse
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "hooks")]
import _test_isolation  # noqa: E402,F401
import atlas_git  # noqa: E402
import atlas_mux as mux  # noqa: E402
import atlas_panefeed  # noqa: E402

RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": "STATUS: DONE\nfinal report"}
GONE = subprocess.CompletedProcess([], 1, "", "no server running on /tmp/x")


class TmpCase(unittest.TestCase):
    def setUp(self):
        mux._gone_sessions.clear()  # one test's lost session must not leak into the next
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = os.path.realpath(t.name)

    def team(self, team_id="ts", names=("w1",), **extra):
        rec = {"team_id": team_id, "members": [{"name": n, "role": "implementer"} for n in names],
               "transport": "tmux", "created": time.time() - 600, "lead": "lead-x", **extra}
        mux._team_dir(self.root).mkdir(parents=True, exist_ok=True)
        mux._save_team(mux._team_dir(self.root) / f"{team_id}.json", rec)
        return rec

    def exit_note(self, name):
        mux.atlas_todo.note(self.root, name, "STATUS: DONE\nexit 0", to="lead-x", kind="report")


class FinishedSeatCloses(TmpCase):
    """Explorer stubs A, E and F: the seat has its result but something keeps stdout open."""

    def run_stub(self, body):
        stub = os.path.join(self.root, "stub.py")
        pidfile = os.path.join(self.root, "child.pid")
        with open(stub, "w") as fh:
            fh.write("import json, subprocess, sys, time\n"
                     f"RESULT = {RESULT!r}\n"
                     "def out(o): print(json.dumps(o), flush=True)\n"
                     "def child(**kw):\n"
                     "    p = subprocess.Popen(['sleep', '40'], **kw)\n"
                     f"    open({pidfile!r}, 'w').write(str(p.pid))\n" + textwrap.dedent(body))
        prompt = os.path.join(self.root, "p.txt")
        open(prompt, "w").write("task")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ATLAS_")}
        env.update(ATLAS_MUX_WORKER_CMD=f"exec {sys.executable} {stub}", ATLAS_PROJECT_ROOT=self.root)
        t0 = time.time()
        res = subprocess.run(
            [sys.executable, os.path.join(HERE, "atlas_mux.py"), "run-worker", "--run", "r1", "--name", "w1",
             "--harness", "claude", "--agent", "implementer", "--prompt-file", prompt, "--root", self.root],
            env=env, capture_output=True, text=True, timeout=90,
        )
        took = time.time() - t0
        pid = None
        if os.path.exists(pidfile):
            pid = int(open(pidfile).read())
            self.addCleanup(self._kill, pid)
        notes = [n for n in mux.atlas_todo.notes(self.root) if n.get("owner") == "w1" and n.get("kind") == "report"]
        return res, took, pid, str(notes[-1]["text"]) if notes else ""

    @staticmethod
    def _kill(pid):
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)

    def assert_done(self, res, took, note):
        self.assertLess(took, 25, "the finished seat stayed open")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("STATUS: DONE", note)
        self.assertIn("exit 0", note)

    def test_stub_a_child_holds_stdout_and_its_group_is_ended(self):
        res, took, pid, note = self.run_stub("child()\nout(RESULT)\n")
        self.assert_done(res, took, note)
        time.sleep(0.5)
        alive = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        self.assertIn(alive[:1], ("", "Z"), "the seat's process group was left running")

    def test_stub_e_child_in_a_new_session_holds_stdout(self):
        res, took, _, note = self.run_stub("child(start_new_session=True)\nout(RESULT)\n")
        self.assert_done(res, took, note)

    def test_stub_f_cli_stays_alive_after_its_result(self):
        res, took, _, note = self.run_stub("out(RESULT)\ntime.sleep(40)\n")
        self.assert_done(res, took, note)

    def test_pending_background_work_is_not_cut(self):
        # the event shapes are from a real `claude -p` 2.1.355 run with a background Bash call
        res, _, _, note = self.run_stub("""
            out({"type": "system", "subtype": "background_tasks_changed", "tasks": [{"task_id": "b1"}]})
            out(dict(RESULT, result="STARTED"))
            time.sleep(8)
            out({"type": "system", "subtype": "background_tasks_changed", "tasks": []})
            out({"type": "system", "subtype": "init"})
            out(dict(RESULT, result="STATUS: DONE\\nsecond turn"))
        """)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("second turn", note)


class BusyPane(unittest.TestCase):
    def feed(self):
        return atlas_panefeed.Feed("w", "implementer", "t", "c", "p", out=io.StringIO(), live=False)

    def test_status_names_the_running_tool_its_time_and_the_last_activity(self):
        now = [1000.0]
        with mock.patch.object(atlas_panefeed.time, "time", lambda: now[0]):
            feed = self.feed()
            feed.event({"type": "assistant", "message": {"id": "m", "content": [
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "pytest -q"}}]}})
            now[0] += 125
            busy = feed._status(160)
            feed.event({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}})
            now[0] += 45
            after = feed._status(160)
        self.assertIn("Bash pytest -q 2m05s", busy)
        self.assertNotIn("pytest", after)
        self.assertIn("last activity 45s ago", after)


class WaitBudget(TmpCase):
    def wait(self, age_s):
        rec = self.team(launched={"w1": time.time() - age_s})
        args = argparse.Namespace(team="ts", root=self.root, timeout=0.0, poll=0.01, progress=0, json=True,
                                  kill_on_timeout=False)
        out, calls = io.StringIO(), []

        def tmux(*a):
            calls.append(a)
            return subprocess.CompletedProcess(a, 0, "w1\t%1\n" if a[0] == "list-panes" else "", "")

        env = {"ATLAS_WORKER_BUDGET_MIN": "1", "ATLAS_WORKER_GRACE_S": "120"}
        with mock.patch.dict(os.environ, env), mock.patch.object(mux, "_tmux", tmux), \
                mock.patch.object(mux, "_team_panes", return_value=[]), contextlib.redirect_stdout(out):
            mux._wait_team(args, self.root, rec)
        return json.loads(out.getvalue()), [c for c in calls if c[0] == "kill-pane"]

    def test_the_grace_period_is_not_cut(self):
        out, killed = self.wait(age_s=100)
        self.assertEqual((out.get("over_budget"), killed), (None, []))

    def test_past_budget_grace_and_margin_the_pane_is_closed(self):
        out, killed = self.wait(age_s=60 + 120 + 40)
        self.assertEqual(out["over_budget"], ["w1"])
        self.assertEqual(len(killed), 1)


class KilledWait(TmpCase):
    def dead_marker(self):
        p = subprocess.Popen(["true"])
        p.wait()
        marker = mux._waiter_path(self.root, "ts", p.pid)
        marker.write_text(f"{p.pid} Sat Jan  1 00:00:00 2000")
        return marker

    def test_the_lead_is_told_once_with_the_wait_command(self):
        self.team()
        marker = self.dead_marker()
        self.assertEqual(mux.unheard_note(self.root, "lead-x"), "", "still running: nothing to say yet")
        self.exit_note("w1")
        self.assertEqual(mux.unheard_note(self.root, "someone-else"), "")
        said = mux.unheard_note(self.root, "lead-x")
        self.assertIn("finished and nobody was told", said)
        self.assertIn("atlas_mux.py wait --team ts", said)
        self.assertFalse(marker.exists())
        self.assertEqual(mux.unheard_note(self.root, "lead-x"), "")

    def test_an_interrupted_wait_keeps_its_marker_and_a_finished_one_clears_stale_ones(self):
        self.team()
        args = argparse.Namespace(team="ts", root=self.root)
        with mock.patch.object(mux, "_wait_team", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            mux.cmd_wait(args)
        self.assertTrue(mux._waiter_path(self.root, "ts", os.getpid()).exists())
        stale = self.dead_marker()
        with mock.patch.object(mux, "_wait_team", return_value=0):
            mux.cmd_wait(args)
        self.assertFalse(stale.exists())
        self.assertEqual(list(mux._team_dir(self.root).glob("ts.waiter*")), [])

    def test_the_lead_hook_delivers_it(self):
        import atlas_todo
        import dispatch_tripwire_core as tripwire

        self.team(lead=atlas_todo.lead_name("sess-1"))
        self.dead_marker()
        self.exit_note("w1")
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Read", "tool_input": {}, "session_id": "sess-1",
                   "cwd": self.root}
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), mock.patch.object(tripwire, "_run"), \
                mock.patch.dict(os.environ, {"ATLAS_PROJECT_ROOT": self.root, "ATLAS_WORKER_NAME": ""}), \
                contextlib.redirect_stdout(out):
            tripwire.main()
        self.assertIn("nobody was told", out.getvalue())


class StrandedTeam(TmpCase):
    def test_reported_with_resume_and_reap_and_nothing_removed(self):
        self.team(names=("w1", "w2"))
        self.exit_note("w1")
        with mock.patch.object(mux, "_tmux", return_value=GONE):
            said = mux.stranded_note(self.root)
        for part in ("ts", "w2", "reap --team ts", "ts-w2.prompt"):
            self.assertIn(part, said)
        self.assertNotIn("w1,", said)
        self.assertTrue((mux._team_dir(self.root) / "ts.json").exists())

    def test_quiet_when_every_member_reported_or_the_session_lives(self):
        self.team()
        with mock.patch.object(mux, "_tmux", return_value=subprocess.CompletedProcess([], 0, "", "")):
            self.assertEqual(mux.stranded_note(self.root), "")
        self.exit_note("w1")
        with mock.patch.object(mux, "_tmux", return_value=GONE):
            self.assertEqual(mux.stranded_note(self.root), "")

    def test_wait_says_how_at_once_and_launches_no_held_member(self):
        rec = self.team(names=("w1", "v1"), held_members=["v1"])
        args = argparse.Namespace(team="ts", root=self.root, timeout=30.0, poll=0.01, progress=0, json=True,
                                  kill_on_timeout=False)
        out, t0 = io.StringIO(), time.time()
        with mock.patch.object(mux, "_tmux", return_value=GONE), mock.patch.object(mux, "_launch_member") as launch, \
                contextlib.redirect_stdout(out):
            mux._wait_team(args, self.root, rec)
        self.assertLess(time.time() - t0, 10)
        launch.assert_not_called()
        self.assertIn("reap --team ts", json.loads(out.getvalue())["stranded"])

    def test_session_start_reports_it_and_does_not_reap(self):
        import session_boot_core as boot

        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.team()
        with mock.patch.object(mux, "_tmux", return_value=GONE), mock.patch("subprocess.Popen") as popen:
            said = boot.git_hygiene_boot(self.root)
        self.assertIn("reap --team ts", said or "")
        self.assertNotIn("reap-stale", [a for c in popen.call_args_list for a in c.args[0]])


class WorktreeCap(TmpCase):
    def test_spawn_team_refuses_before_launching_anything(self):
        git = ["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "i"], check=True)
        task = os.path.join(self.root, "task.md")
        open(task, "w").write("".join(f"## member: implementer-{i}\nslice {i}\n" for i in range(1, 6)))
        out = io.StringIO()
        env = {"ATLAS_MUX_WORKER_CMD": "true", "ATLAS_ISOLATION": "worktree", "ATLAS_PROJECT_ROOT": self.root}
        with mock.patch.dict(os.environ, env), mock.patch.object(mux, "supervise") as supervise, \
                mock.patch.object(mux, "_tmux") as tmux, mock.patch.object(mux, "_sweep_orphan_session", return_value=None), \
                contextlib.redirect_stdout(out):
            code = mux.main(["spawn-team", "--role", "implementer", "--count", "5", "--task-file", task, "--root", self.root,
                             "--json"])
        res = json.loads(out.getvalue().strip().splitlines()[-1])
        cap = atlas_git.load_policy(self.root)["max_worktrees"]
        self.assertEqual((code, res["ok"]), (1, False), res)
        supervise.assert_not_called()
        for part in ("5 worktrees", f"cap {cap}", "max_worktrees"):
            self.assertIn(part, res["error"])
        self.assertEqual(list(mux._team_dir(self.root).glob("*.json")), [])


if __name__ == "__main__":
    unittest.main()
