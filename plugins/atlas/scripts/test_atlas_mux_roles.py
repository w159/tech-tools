#!/usr/bin/env python3
"""`spawn-team --role`, `wait --max-s` and the report path in wait's brief output. No tmux, no claude."""

import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from unittest import mock

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_mux as mux  # noqa: E402

ROLES = sorted(p.stem for p in mux.atlas_resolve.AGENTS.glob("*.md"))


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = mux.main(argv)
    return code, out.getvalue(), err.getvalue()


class SpawnTeamRole(unittest.TestCase):
    def dry(self, *extra):
        with mock.patch.dict(os.environ, {"ATLAS_MUX_WORKER_CMD": "true"}):
            code, out, _ = run(["spawn-team", "--dry-run", "--json", "--root", tempfile.mkdtemp(), "--task", "x", *extra])
        return code, json.loads(out)

    def test_every_role_builds_a_one_seat_team(self):
        self.assertEqual(11, len(ROLES))
        ids = set()
        for role in ROLES:
            code, out = self.dry("--role", role)
            self.assertEqual(0, code, out)
            team = out["team"]
            self.assertEqual([role], [m["role"] for m in team["members"]])
            self.assertTrue(team["members"][0]["model"] and team["members"][0]["tools_profile"], team)
            ids.add(team["team_id"])
        self.assertEqual(len(ROLES), len(ids), "same task, different role: ids must not collide")

    def test_seat_comes_from_the_matrix_cell_else_frontmatter(self):
        want = {
            "explorer": ("audit", "low", "sonnet", "read"),
            "verifier": ("verify", "low", "sonnet", "exec"),
            "docs-curator": ("docs", "low", "sonnet", "edit"),
            "db-prober": ("db", "low", "sonnet", "read"),
            "planner": ("implement", "high", "sonnet", "read"),
            "completeness-critic": ("verify", "high", "sonnet", "read"),
            "docs-auditor": ("docs", "medium", "haiku", "read"),
            "runner": ("implement", "low", "haiku", "exec"),
        }
        for role, expected in want.items():
            team = self.dry("--role", role)[1]["team"]
            seat = team["members"][0]
            self.assertEqual(expected, (team["class"], team["effort"], seat["model"], seat["tools_profile"]), role)

    def test_class_and_effort_still_label_the_team(self):
        team = self.dry("--role", "verifier", "--class", "implement", "--effort", "medium")[1]["team"]
        self.assertEqual(("implement", "medium", ["verifier"]), (team["class"], team["effort"], [m["role"] for m in team["members"]]))

    def sliced(self):
        task = os.path.join(tempfile.mkdtemp(), "brief.md")
        with open(task, "w", encoding="utf-8") as fh:
            fh.write("shared\n## member: implementer\none\n## member: implementer-2\ntwo\n## member: implementer-3\nthree\n")
        return self.dry("--role", "implementer", "--count", "3", "--task-file", task)

    def test_count_builds_distinct_parallel_seats_of_one_role(self):
        code, out = self.sliced()
        self.assertEqual(0, code, out)
        team = out["team"]
        self.assertEqual(["implementer"] * 3, [m["role"] for m in team["members"]])
        self.assertEqual(3, len({m["name"] for m in team["members"]}), team)
        self.assertEqual(3, team["max_parallel"])

    def test_count_one_is_the_same_team_as_no_count(self):
        plain = self.dry("--role", "implementer")[1]["team"]
        one = self.dry("--role", "implementer", "--count", "1")[1]["team"]
        for team in (plain, one):
            for volatile in ("created", "workdir"):
                team.pop(volatile, None)
        self.assertEqual(plain, one)

    def test_count_without_role_exits_2_naming_the_fix(self):
        code, out = self.dry("--class", "implement", "--effort", "low", "--count", "2")
        self.assertEqual(2, code)
        self.assertIn("--role", out["error"])

    def test_count_below_one_exits_2(self):
        code, out = self.dry("--role", "implementer", "--count", "0")
        self.assertEqual(2, code)
        self.assertIn("--count", out["error"])

    def test_count_over_the_team_cap_is_refused(self):
        with mock.patch.dict(os.environ, {"ATLAS_MAX_TEAM": "2"}):
            code, out = self.dry("--role", "implementer", "--count", "3")
        self.assertEqual(2, code)
        self.assertIn("team of 3 workers exceeds the cap of 2", out["error"])

    def test_member_headings_give_each_counted_seat_its_slice(self):
        code, out = self.sliced()
        self.assertEqual(0, code, out)
        team = out["team"]
        slices = [team["member_tasks"][m["name"]] for m in team["members"]]
        for text, want in zip(slices, ("one", "two", "three")):
            self.assertIn(want, text)
        self.assertEqual(3, len(set(slices)))

    def test_unknown_role_exits_2_naming_the_roles(self):
        code, out = self.dry("--role", "nope")
        self.assertEqual(2, code)
        self.assertNotIn("\n", out["error"])
        for role in ROLES:
            self.assertIn(role, out["error"])

    def test_without_role_class_and_effort_are_required(self):
        code, out = self.dry()
        self.assertEqual(2, code)
        self.assertIn("--role", out["error"])


class Wait(unittest.TestCase):
    def wait(self, *extra, exited=("a",), report=None, env=None):
        created = time.time()
        rec = {"team_id": "kw", "members": [{"name": "a", "role": "r"}, {"name": "b", "role": "r"}], "created": created, "transport": "tmux"}
        note = {"owner": "a", "text": "STATUS: DONE\nexit 0", "ts": created + 1}
        if report:
            note["report_file"] = report
        with mock.patch.dict(os.environ, env or {}), \
                mock.patch.object(mux, "_load_team", return_value=rec), \
                mock.patch.object(mux, "_team_panes", return_value=[]), \
                mock.patch.object(mux, "_exited", lambda root, n, since=None: n in exited), \
                mock.patch.object(mux, "_record_wait") as record, \
                mock.patch.object(mux, "_tmux") as tmux, \
                mock.patch.object(mux.atlas_todo, "notes", return_value=[note, {**note, "owner": "b"}] if "b" in exited else [note]):
            code, out, err = run(["wait", "--team", "kw", "--root", tempfile.mkdtemp(), "--poll", "0.01", *extra])
        return code, out, err, record, tmux

    def test_max_s_on_a_running_team_prints_summary_and_progress_and_touches_nothing(self):
        code, out, err, record, tmux = self.wait("--max-s", "0.2", env={"ATLAS_WAIT_KILL": "1"})
        self.assertEqual(
            (0, "team kw: still running after 0.2s (1/2 reported)\n  b 0s, no activity recorded\nprogress: 1/2 seats reported, running: b\n", ""),
            (code, out, err))
        record.assert_not_called()
        tmux.assert_not_called()

    def test_max_s_does_not_sleep_a_whole_poll_past_the_cap(self):
        t0 = time.time()
        self.wait("--max-s", "0.1", "--poll", "5")
        self.assertLess(time.time() - t0, 2)

    def test_max_s_on_a_finished_team_behaves_as_before(self):
        code, out, _, record, _ = self.wait("--max-s", "30", exited=("a", "b"))
        self.assertEqual(0, code, out)
        self.assertTrue(out.startswith("team kw: 2/2 finished"), out)
        record.assert_called_once()

    def test_progress_default_depends_on_max_s(self):
        self.assertIsNone(mux._parser().parse_args(["wait", "--team", "t"]).progress)
        _, _, err, _, _ = self.wait("--max-s", "0.1", "--progress", "0.02")
        self.assertIn("wait kw:", err)

    def test_brief_prints_the_report_path_after_status_only_when_the_file_exists(self):
        fh = tempfile.NamedTemporaryFile(delete=False)
        fh.close()
        self.addCleanup(os.unlink, fh.name)
        _, out, _, _, _ = self.wait(exited=("a", "b"), report=fh.name)
        lines = out.splitlines()
        self.assertEqual(f"  report: {fh.name}", lines[2], out)
        self.assertTrue(lines[1].startswith("  a exit 0") and lines[1].endswith("STATUS: DONE"), out)
        _, out, _, _, _ = self.wait(exited=("a", "b"), report="/nonexistent/r.txt")
        self.assertNotIn("report:", out)


if __name__ == "__main__":
    unittest.main()
