"""Finished tmux teams close by themselves: `wait` reaps a clean one, the mid-session sweep takes the rest.
Real tmux on the private server _test_isolation sets up."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import _test_isolation  # noqa: F401,E402
import atlas_mux as mux  # noqa: E402

HOOKS = Path(__file__).resolve().parent.parent / "hooks"


@unittest.skipUnless(shutil.which("tmux"), "tmux not on PATH")
class AutoReap(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.team = f"ar{os.getpid()}{self.id()[-6:].replace('_', '')}"
        self.addCleanup(self.run_, "tmux", "kill-session", "-t", f"atlas-{self.team}")

    def run_(self, *argv, stub="echo 'STATUS: DONE'", **kw):
        env = {**os.environ, "ATLAS_COLONY_TRANSPORT": "tmux", "ATLAS_MUX": "tmux", "ATLAS_PROJECT_ROOT": self.root,
               "ATLAS_MUX_WORKER_CMD": stub}
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL, **kw)

    def mux(self, verb, *extra, **kw):
        return self.run_(sys.executable, mux.__file__, verb, "--team", self.team, "--root", self.root, *extra, **kw)

    def spawn(self, stub="echo 'STATUS: DONE'", extra=()):
        brief = Path(self.root, "brief.md")
        brief.write_text("stub\n")
        res = self.mux("spawn-team", "--class", "implement", "--effort", "low", "--role", "implementer",
                       "--task-file", str(brief), "--poll", "0.2", *extra, stub=stub)
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)

    def alive(self):
        return self.run_("tmux", "has-session", "-t", f"=atlas-{self.team}").returncode == 0

    def record(self):
        return Path(self.root, ".atlas/.run/teams", f"{self.team}.json")

    def wait(self):
        return self.mux("wait", "--poll", "0.2", "--timeout", "60")

    def test_wait_reaps_a_clean_team_and_wait_and_reap_still_work(self):
        self.spawn()
        res = self.wait()
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIn("team reaped, session closed", res.stdout)
        self.assertFalse(self.alive(), "session left behind")
        self.assertFalse(self.record().exists())
        again = self.wait()
        self.assertEqual(0, again.returncode, again.stdout + again.stderr)
        self.assertIn("1/1 finished", again.stdout)
        self.assertIn("STATUS: DONE", again.stdout)
        self.assertIn("report: ", again.stdout)
        self.assertEqual(0, self.mux("reap").returncode)

    def test_wait_keeps_a_failed_team_and_says_why(self):
        self.spawn(stub="sleep 2; exit 3")
        res = self.wait()
        self.assertEqual(1, res.returncode, res.stdout + res.stderr)
        self.assertIn("team kept (failed or never reported: implementer-", res.stdout)
        self.assertTrue(self.alive() and self.record().exists())

    def test_attempts_team_keeps_its_record_and_loses_its_panes(self):
        self.spawn(extra=("--attempts", "2"))
        res = self.wait()
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        self.assertIn("best-of-N", res.stdout)
        self.assertFalse(self.alive())
        self.assertTrue(self.record().exists())

    def test_the_sweep_leaves_a_team_with_a_live_pane_alone(self):
        go = Path(self.root, "go")
        self.spawn(stub=f"while [ ! -f {shlex.quote(str(go))} ]; do sleep 0.1; done; echo 'STATUS: DONE'")
        self.addCleanup(go.touch)
        self.age_record()
        self.assertEqual(0, self.run_(sys.executable, mux.__file__, "reap-stale", "--mid-session", "--root", self.root).returncode)
        self.assertTrue(self.alive() and self.record().exists())

    def age_record(self):
        rec = json.loads(self.record().read_text())
        rec["created"] -= 600
        self.record().write_text(json.dumps(rec))

    def sweep_now(self):
        """reap-stale in this process with the clock 6 minutes on: past the clean delay, under the 30 minute one."""
        real = time.time
        with mock.patch.object(mux.time, "time", lambda: real() + 6 * 60), \
                mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            self.assertEqual(0, mux.main(["reap-stale", "--mid-session", "--root", self.root]))

    def until_dead(self):
        end = time.monotonic() + 30
        while self.run_("tmux", "list-panes", "-s", "-t", f"atlas-{self.team}", "-F", "#{pane_dead}").stdout.strip() != "1":
            self.assertLess(time.monotonic(), end, "pane never died")
            time.sleep(0.2)

    def test_the_sweep_closes_a_reported_team_nobody_waits_for_after_five_minutes(self):
        self.spawn()
        self.until_dead()
        self.sweep_now()
        self.assertFalse(self.alive())
        self.assertFalse(self.record().exists())

    def test_a_dead_pane_without_a_time_of_death_goes_by_the_last_note(self):
        """tmux 3.4 under load leaves #{pane_dead_time} empty for good; such a team was never closed."""
        rec = {"team_id": "t", "created": 100.0, "members": [{"name": "a"}]}
        tmux = mock.Mock(return_value=mock.Mock(returncode=0, stdout="1\t\n"))
        with mock.patch.object(mux, "_tmux", tmux), mock.patch.object(mux.time, "time", lambda: 1000.0), mock.patch.object(mux, "team_watched", return_value=False):
            for ts, closed in ((900.0, False), (200.0, True), (None, False)):
                notes = [{"owner": "a", "ts": ts, "text": "STATUS: DONE\nexited 0"}] if ts else []
                with mock.patch.object(mux.atlas_todo, "notes", return_value=notes), mock.patch.object(mux, "_exited", return_value=True), mock.patch.object(mux, "_all_reported_ok", return_value=True):
                    self.assertEqual(mux._finished_dead(self.root, rec), closed, ts)

    def test_the_sweep_keeps_a_failed_team_for_thirty_minutes(self):
        self.spawn(stub="sleep 2; exit 3")
        self.until_dead()
        self.sweep_now()
        self.assertTrue(self.alive() and self.record().exists())

    def test_stop_hook_starts_the_sweep_only_when_records_exist(self):
        sys.path.insert(0, str(HOOKS))
        import stop_tail

        with mock.patch.object(mux, "sweep_teams") as sweep, mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ATLAS_WORKER_NAME", None)
            stop_tail._sweep_teams(json.dumps({"cwd": self.root}))
            sweep.assert_not_called()
            self.record().parent.mkdir(parents=True)
            self.record().write_text("{}")
            stop_tail._sweep_teams(json.dumps({"cwd": self.root}))
            sweep.assert_called_once()


if __name__ == "__main__":
    unittest.main()
