"""A real two-seat team in tmux with stub seats: the first pane names the seat still running, `wait` returns when both
finish, and `reap` leaves no process of either."""

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import _test_isolation  # noqa: F401,E402
import atlas_mux as mux  # noqa: E402


# Whichever seat starts first finishes once both panes run (a seat that ends before the next pane opens sees no one to
# wait for); the other waits for the test to release it.
STUB = """echo $$ >> {root}/pids
mkdir -p {root}/up; touch {root}/up/$$
if mkdir {root}/first 2>/dev/null; then echo "$ATLAS_WORKER_NAME" > {root}/first/name
while [ $(ls {root}/up | wc -l) -lt 2 ]; do sleep 0.1; done
else sleep 60 & echo $! >> {root}/pids; while [ ! -f {root}/go ]; do sleep 0.1; done; kill $!
fi
echo 'STATUS: DONE'"""


@unittest.skipUnless(shutil.which("tmux"), "tmux not on PATH")
class LiveTwoSeats(unittest.TestCase):
    """Real panes on the private tmux server _test_isolation set up, never the user's default."""

    def mux(self, *argv):
        return [sys.executable, mux.__file__, *argv, "--team", "ktwo", "--root", self.root]

    def until(self, check, what):
        end = time.monotonic() + 30
        while not (value := check()):
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.2)
        return value

    def test_first_pane_says_who_runs_wait_returns_and_reap_leaves_nothing(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        env = {**os.environ, "ATLAS_COLONY_TRANSPORT": "tmux", "ATLAS_MUX": "tmux", "ATLAS_PROJECT_ROOT": self.root,
               "ATLAS_MUX_WORKER_CMD": STUB.format(root=shlex.quote(self.root))}

        def run(*argv):
            return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)

        self.addCleanup(run, "tmux", "kill-session", "-t", "atlas-ktwo")
        brief = Path(self.root, "brief.md")
        brief.write_text("## member: implementer-1\nstub one\n## member: implementer-2\nstub two\n")
        res = run(*self.mux("spawn-team", "--class", "implement", "--effort", "low", "--role", "implementer",
                            "--count", "2", "--task-file", str(brief), "--poll", "0.2"))
        self.assertEqual(0, res.returncode, res.stdout + res.stderr)
        panes = run("tmux", "list-panes", "-s", "-t", "atlas-ktwo", "-F", "#{pane_id} #{pane_pid} #{pane_title}").stdout
        rows = [line.split() for line in panes.splitlines() if "[implementer]" in line]
        self.assertEqual(2, len(rows), panes)
        marker = Path(self.root, "first", "name")
        done = self.until(lambda: marker.exists() and marker.read_text().strip(), "no seat started")
        first = next(r[0] for r in rows if r[2] == done)
        second = next(r[2] for r in rows if r[2] != done)

        def text():
            return run("tmux", "capture-pane", "-p", "-J", "-t", first).stdout

        self.until(lambda: f"finished, waiting for {second}" in text(), "first pane never named the running seat")
        waiter = subprocess.Popen(self.mux("wait", "--max-s", "50"), env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(waiter.kill)
        time.sleep(1)
        self.assertIsNone(waiter.poll(), "wait returned while a seat was still running")
        Path(self.root, "go").touch()
        out = waiter.communicate(timeout=40)[0]
        self.assertEqual(0, waiter.returncode, out)
        self.assertIn("2/2 finished", out)
        self.assertIn("team reaped, session closed", out)
        self.assertNotEqual(0, run("tmux", "has-session", "-t", "=atlas-ktwo").returncode, "wait left the session open")

        pids = [int(p) for p in Path(self.root, "pids").read_text().split()] + [int(r[1]) for r in rows]
        self.assertEqual(0, run(*self.mux("reap")).returncode)

        def left():
            ps = run("ps", "-axo", "pid=,stat=,command=").stdout.splitlines()
            return [line for line in ps if (p := line.split(None, 2)) and not p[1].startswith("Z")
                    and (int(p[0]) in pids or self.root in line)]

        self.until(lambda: not left(), f"reap left processes: {left()}")


if __name__ == "__main__":
    unittest.main()
