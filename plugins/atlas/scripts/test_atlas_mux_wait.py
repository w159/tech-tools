"""A waiting lead is visibly alive: the pane feed records each seat's current program, `wait` prints it per running
seat, and a finished pane says it has finished and who is still running."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import _test_isolation  # noqa: F401,E402
import atlas_mux as mux  # noqa: E402
import atlas_panefeed as pf  # noqa: E402


def tool(name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": name, "input": inp}]}}


def feed_in(root, name="implementer-2"):
    logs = Path(root) / ".atlas" / ".run" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    feed = pf.Feed(name, live=False, out=io.StringIO(), calls_file=logs / f"{name}.tool.json")
    return feed, logs / f"{name}.now.json"


class Recorded(unittest.TestCase):
    def test_the_current_program_is_recorded_without_its_arguments(self):
        for cmd, program in (
            ("cd /x && python3 -m pytest -q secret_test.py", "pytest"),
            ("uv run pytest --token abc", "pytest"),
            ("TOKEN=hunter2 /usr/bin/curl https://x", "curl"),
        ):
            feed, now = feed_in(tempfile.mkdtemp())
            feed.event(tool("Bash", command=cmd))
            rec = json.loads(now.read_text())
            self.assertEqual(program, rec["tool"], cmd)
            self.assertEqual({"tool", "since", "last"}, set(rec))

    def test_a_tool_result_clears_the_current_program(self):
        feed, now = feed_in(tempfile.mkdtemp())
        feed.event(tool("mcp__lean-ctx__ctx_read", path="/secret/file"))
        self.assertEqual("ctx_read", json.loads(now.read_text())["tool"])
        feed.event({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}})
        self.assertIsNone(json.loads(now.read_text())["tool"])


def record(root, name, **rec):
    _, now = feed_in(root, name)
    now.write_text(json.dumps(rec))


class SeatLines(unittest.TestCase):
    def test_a_running_tool_shows_its_age_and_an_idle_seat_its_last_activity(self):
        root = tempfile.mkdtemp()
        record(root, "a", tool="pytest", since=1000 - 185, last=999)
        record(root, "b", tool=None, since=None, last=1000 - 40)
        rec = {"created": 1000 - 600, "launched": {"b": 1000 - 20}}
        self.assertEqual(
            ["  a 10m, running pytest, 3m", "  b 20s, last activity 40s ago", "  c 10m, no activity recorded"],
            mux._seat_lines_now(root, rec, ["a", "b", "c"], now=1000),
        )

    def test_a_held_seat_says_it_has_not_started(self):
        self.assertEqual(["  v not started"], mux._seat_lines_now(tempfile.mkdtemp(), {"held_members": ["v"]}, ["v"], now=1))


class FinishedPane(unittest.TestCase):
    REC = {"team_id": "kw", "transport": "tmux", "created": 1, "members": [{"name": n} for n in ("me", "a", "done")]}

    def text(self, rec=None, alive=("me", "a", "done"), exited=("me", "done"), code=0):
        panes = [{"name": n, "dead": False, "pid": "1"} for n in alive]
        with mock.patch.object(mux, "_team_panes", return_value=panes), \
                mock.patch.object(mux, "_exited", lambda root, n, since=None: n in exited), \
                mock.patch.object(mux.time, "time", return_value=1000):
            root = tempfile.mkdtemp()
            record(root, "a", tool="pytest", since=1000 - 185, last=999)
            return mux._closing_text(root, rec or self.REC, "me", code)

    def test_it_names_the_teammates_still_running(self):
        self.assertEqual(("finished, waiting for a (pytest, 3m)", False), self.text())

    def test_it_says_so_when_all_have_finished(self):
        self.assertEqual(("team finished, the lead is reading the reports", True), self.text(exited=("me", "a", "done")))

    def test_a_dead_pane_is_not_waited_for_and_a_held_seat_is(self):
        self.assertTrue(self.text(alive=("me",))[1])
        held = {**self.REC, "members": [*self.REC["members"], {"name": "v"}], "held_members": ["v"]}
        self.assertEqual(("finished, waiting for v (not started)", False), self.text(rec=held, alive=("me",)))

    def test_a_seat_whose_pane_has_not_opened_yet_is_waited_for(self):
        rec = {**self.REC, "members": [{"name": "me"}, {"name": "next"}], "unopened": ["next"]}
        self.assertEqual(("finished, waiting for next (not started)", False), self.text(rec=rec, alive=("me",)))

    def test_the_launch_takes_a_seat_off_the_unopened_list(self):
        root = tempfile.mkdtemp()
        path = mux._team_dir(root) / "kw.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        rec = {"team_id": "kw", "worktrees": {}, "unopened": ["a", "b"]}
        mux._save_team(path, rec)
        with mock.patch.object(mux, "_open_member", return_value={"ok": True}):
            mux._launch_member(rec, {"name": "a"}, root, "claude", path, "c", "l")
        self.assertEqual((["b"], ["b"]), (rec["unopened"], mux._load_team(root, "kw")["unopened"]))

    def test_a_failed_worker_says_failed(self):
        self.assertTrue(self.text(code=1)[0].startswith("failed, waiting for a"))

    def test_the_dead_pane_line_says_the_worker_finished(self):
        self.assertIn("this worker has finished", mux._DEAD)

    def test_linger_paints_the_last_line_and_ends_with_the_team(self):
        feed = pf.Feed("me", live=True, out=io.StringIO())
        texts = iter([("finished, waiting for a (pytest, 3m)", False), ("team finished, the lead is reading the reports", True)])
        with mock.patch.object(mux, "_load_team", return_value=self.REC), \
                mock.patch.object(mux, "_closing_text", lambda *a: next(texts)):
            mux._linger(feed, "/nowhere", "kw", "me", 0, sleep=lambda s: None)
        out = feed.out.getvalue()
        self.assertLess(out.index("waiting for a"), out.index("team finished"))

    def test_linger_ends_when_the_team_record_is_gone_and_skips_a_non_pane(self):
        for live, rec in ((True, None), (False, self.REC)):
            feed = pf.Feed("me", live=live, out=io.StringIO())
            with mock.patch.object(mux, "_load_team", return_value=rec):
                mux._linger(feed, "/nowhere", "kw", "me", 0, sleep=self.fail)


if __name__ == "__main__":
    unittest.main()
