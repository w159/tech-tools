"""Tests for the run quality loop (scripts/atlas_quality.py): parse, score, record, ratchet, feed."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(0, _iso_os.path.dirname(_iso_os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

import atlas_quality as Q  # noqa: E402

PYTEST_RED = """\
F....                                                                    [100%]
=================================== FAILURES ===================================
_________________________________ test_round __________________________________

    def test_round():
>       assert money.round2(1.005) == 1.01
E       assert 1.0 == 1.01

tests/test_money.py:4: AssertionError
=========================== short test summary info ============================
FAILED tests/test_money.py::test_round - assert 1.0 == 1.01
1 failed, 4 passed in 0.05s
"""
PYTEST_GREEN = "5 passed in 0.04s\n"


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


class Transcript:
    """A Claude Code transcript with main-thread Bash and Edit calls."""

    def __init__(self, path):
        self.path = Path(path)
        self.n = 0
        self.path.write_text("")

    def _add(self, rec):
        with self.path.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")

    def bash(self, command, output, exit_code=0, at=None):
        import time

        at = at or time.time()
        self.n += 1
        tid = f"t{self.n}"
        self._add({"type": "assistant", "timestamp": _iso(at), "message": {"content": [
            {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": command}}]}})
        text = (f"Exit code {exit_code}\n" if exit_code else "") + output
        self._add({"type": "user", "timestamp": _iso(at), "message": {"content": [
            {"type": "tool_result", "tool_use_id": tid, "content": text, "is_error": bool(exit_code)}]}})

    def edit(self, file_path, at=None):
        import time

        at = at or time.time()
        self.n += 1
        self._add({"type": "assistant", "timestamp": _iso(at), "message": {"content": [
            {"type": "tool_use", "id": f"t{self.n}", "name": "Edit", "input": {"file_path": file_path}}]}})


class ParseTest(unittest.TestCase):
    def test_pytest(self):
        self.assertEqual(Q.parse_counts(PYTEST_RED), {"passed": 4, "failed": 1})
        self.assertEqual(Q.parse_counts("== 2 failed, 10 passed, 1 error in 1.2s =="), {"passed": 10, "failed": 3})

    def test_unittest(self):
        self.assertEqual(Q.parse_counts("Ran 7 tests in 0.01s\n\nOK\n"), {"passed": 7, "failed": 0})
        self.assertEqual(Q.parse_counts("Ran 7 tests in 0.01s\n\nFAILED (failures=2, errors=1)\n"),
                         {"passed": 4, "failed": 3})

    def test_node_test_runner_counts(self):
        # `node --test` prints TAP when its output is a pipe and the spec form on a terminal; a cancelled test did not pass
        tap = "not ok 4 - x\n1..11\n# tests 11\n# suites 0\n# pass 9\n# fail 2\n# cancelled 0\n# skipped 0\n# todo 0\n# duration_ms 127.1\n"
        self.assertEqual(Q.parse_counts(tap), {"passed": 9, "failed": 2})
        spec = tap.replace("not ok 4 - x\n1..11\n", "").replace("# ", "\u2139 ").replace("pass 9", "pass 24").replace("fail 2", "fail 0").replace(
            "cancelled 0", "cancelled 1")
        self.assertEqual(Q.parse_counts(spec), {"passed": 24, "failed": 1})
        colour = "".join("\x1b[34m" + ln + "\x1b[39m\n" for ln in spec.splitlines())
        self.assertEqual(Q.parse_counts(colour), {"passed": 24, "failed": 1})
        two = tap + tap.replace("# pass 9", "# pass 3").replace("# fail 2", "# fail 0")  # npm workspaces: one summary each
        self.assertEqual(Q.parse_counts(two), {"passed": 3, "failed": 2}, "an earlier failure is not outweighed")
        self.assertIsNone(Q.parse_counts("# pass 9\n# a comment\n"), "a lone line is no summary")

    def test_node_lines_a_test_prints_do_not_count(self):
        block = "# tests 9\n# suites 0\n# pass 9\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n# duration_ms 1.0\n"
        self.assertEqual(Q.parse_counts(block + "FAILED t.py::t - x\n1 failed in 0.1s"), {"passed": 0, "failed": 1})
        self.assertEqual(Q.parse_counts(block + "1 skipped in 0.1s"), {"passed": 0, "failed": 0})
        self.assertEqual(Q.parse_counts(block.replace("# fail 0", "# fail 1") + "3 passed in 0.1s"), {"passed": 3, "failed": 0})
        self.assertEqual(Q.parse_counts(block + "--- FAIL: TestX (0.00s)\nFAIL\tx/y\t0.1s\n"), {"passed": 0, "failed": 1})
        one = block.replace("tests 9", "tests 1").replace("pass 9", "pass 1")
        self.assertEqual(Q.parse_counts("# pass 100\nok 1 - x\n1..1\n" + one), {"passed": 1, "failed": 0})
        none = block.replace("tests 9", "tests 0").replace("pass 9", "pass 0")
        self.assertEqual(Q.parse_counts(block + none), {"passed": 0, "failed": 0}, "the run's own block is the last")

    def test_jest_vitest_cargo_go(self):
        self.assertEqual(Q.parse_counts("Tests:       1 failed, 12 passed, 13 total\n"), {"passed": 12, "failed": 1})
        self.assertEqual(Q.parse_counts("      Tests  2 failed | 9 passed (11)\n"), {"passed": 9, "failed": 2})
        self.assertEqual(
            Q.parse_counts("test result: ok. 3 passed; 0 failed;\ntest result: FAILED. 1 passed; 2 failed;\n"),
            {"passed": 4, "failed": 2})
        self.assertEqual(Q.parse_counts("--- PASS: TestA\n--- FAIL: TestB\nFAIL\tx/y\t0.1s\n"),
                         {"passed": 1, "failed": 1})

    def test_bun(self):
        run = "a.test.ts:\n(pass) one [1.00ms]\n\n %d pass\n 38 filtered out\n %d fail\n%s 2 expect() calls\nRan 2 tests across 1 file. [183.00ms]\n"
        self.assertEqual(Q.parse_counts(run % (2, 0, "")), {"passed": 2, "failed": 0})
        self.assertEqual(Q.parse_counts(run % (5, 1, "")), {"passed": 5, "failed": 1})
        self.assertEqual(Q.parse_counts(run % (5, 0, " 1 error\n")), {"passed": 5, "failed": 1})

    def test_no_summary(self):
        self.assertIsNone(Q.parse_counts("hello world\n"))


class ScoreTest(unittest.TestCase):
    def test_score_rules(self):
        self.assertIsNone(Q.score({"code": [], "runs": 0}))
        self.assertEqual(Q.score({"code": ["a.py"], "runs": 1}), 100)
        self.assertEqual(Q.score({"code": ["a.py"], "runs": 0}), 60)
        self.assertEqual(Q.score({"code": ["a.py"], "runs": 3, "red_before": 2}), 80)
        self.assertEqual(Q.score({"code": ["a.py"], "runs": 1, "final_red": True, "blocks": 1}), 50)
        self.assertEqual(Q.score({"runs": 1, "ratchet": True, "red_before": 9, "blocks": 9}), 10)


class LoopTest(unittest.TestCase):
    SESSION = "q-sess"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        (self.root / "src").mkdir()
        self.tr = Transcript(self.root / "t.jsonl")

    def prompt(self):
        # feed() floors prompt_ts to the millisecond, so a previous prompt's call in the same millisecond would
        # count; real prompts are seconds apart.
        time.sleep(0.003)
        return Q.feed(self.root, self.SESSION)

    def stop(self, accepted=True, letters=()):
        return Q.record_stop(self.root, self.SESSION, str(self.tr.path), list(letters), accepted)

    def test_red_then_green_is_measured_and_fed_forward(self):
        self.assertEqual(self.prompt(), {"context": "", "system": ""})  # nothing measured: 0 bytes
        self.tr.edit(str(self.root / "src" / "money.py"))
        self.tr.bash("python3 -m pytest -q", PYTEST_RED, exit_code=1)
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        row = self.stop()
        self.assertEqual((row["runs"], row["red_before"], row["final_red"], row["passed"]), (2, 1, False, 5))
        self.assertEqual(row["failing"], ["tests/test_money.py::test_round"])
        self.assertEqual(row["score"], 90)
        self.assertIn("this run 90/100", Q.stop_line(self.root, row))
        self.assertEqual(Q.load(self.root)["baseline"], {"python3 -m pytest -q": {"passed": 5, "at": row["ended"]}})
        fed = self.prompt()
        self.assertIn("tests/test_money.py::test_round", fed["context"])
        self.assertIn("assert 1.0 == 1.01", fed["context"])
        self.assertIn("python3 -m pytest -q` 5 passed", fed["context"])
        self.assertLessEqual(len(fed["context"]), Q.FEED_CAP_CHARS + 120)
        self.assertIn("recent run scores 90", fed["system"])

    def test_clean_history_feeds_nothing(self):
        self.prompt()
        self.tr.edit(str(self.root / "src" / "a.py"))
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        self.assertEqual(self.stop()["score"], 100)
        fed = self.prompt()
        self.assertEqual(fed["context"], "")
        self.assertIn("recent run scores 100", fed["system"])

    def test_untested_change_names_the_known_test_command(self):
        self.prompt()
        self.tr.edit(str(self.root / "src" / "a.py"))
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        self.stop()
        self.prompt()
        self.tr.edit(str(self.root / "src" / "b.py"))
        row = self.stop()
        self.assertEqual((row["runs"], row["score"]), (0, 60))
        fed = self.prompt()
        self.assertIn("src/b.py) and ran no tests", fed["context"])
        self.assertIn("test command: `python3 -m pytest -q`", fed["context"])

    def test_docs_only_prompt_is_a_chat_row(self):
        self.prompt()
        self.tr.edit(str(self.root / "README.md"))
        row = self.stop()
        self.assertIsNone(row["score"])
        self.assertEqual(Q.stop_line(self.root, row), "")

    def test_ratchet_blocks_a_drop_and_rebaseline_clears_it(self):
        self.prompt()
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        self.stop()
        self.prompt()
        self.assertEqual(Q.ratchet_reason(self.root, self.SESSION, str(self.tr.path)), "")  # no run this prompt
        self.tr.bash("python3 -m pytest -q | tail -3", "3 passed in 0.02s\n")
        reason = Q.ratchet_reason(self.root, self.SESSION, str(self.tr.path))
        self.assertIn("(t) test ratchet", reason)
        self.assertIn("passed 3 tests; the accepted baseline for this command is 5", reason)
        Q.rebaseline(self.root)
        self.assertEqual(Q.ratchet_reason(self.root, self.SESSION, str(self.tr.path)), "")

    def test_reason_names_single_command_rebaseline_and_cli_honors_it(self):
        import contextlib
        import io
        import shlex

        self.prompt()
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        self.stop()
        st = Q.load(self.root)
        st["baseline"]["other cmd"] = {"passed": 9, "at": 1}
        Q._save(self.root, st)
        self.prompt()
        self.tr.bash("python3 -m pytest -q | tail -3", "3 passed in 0.02s\n")
        reason = Q.ratchet_reason(self.root, self.SESSION, str(self.tr.path))
        self.assertIn(f"--command {shlex.quote('python3 -m pytest -q')}", reason)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            Q.main(["rebaseline", "--root", str(self.root), "--command", "python3 -m pytest -q"])
        self.assertEqual(list(Q.load(self.root)["baseline"]), ["other cmd"])
        st = Q.load(self.root)
        st["baseline"]["python3 -m pytest -q"] = {"passed": 5, "at": 1}
        Q._save(self.root, st)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            Q.main(["rebaseline", "--root", str(self.root)])
        self.assertEqual(Q.load(self.root)["baseline"], {})
        self.assertIn("all baselines cleared", buf.getvalue())

    COMPOUND = ("python3 -m pytest -q 2>&1 | tail -1; bash scripts/gate.sh commit > gate.log 2>&1; "
                'echo "gate commit exit $?"')

    def _gate_script(self):
        (self.root / "scripts").mkdir(exist_ok=True)
        (self.root / "scripts" / "gate.sh").write_text("exit 0\n")

    def test_chained_call_files_no_count_under_the_gate_key(self):
        self._gate_script()
        self.prompt()
        self.tr.bash(self.COMPOUND, "227 passed in 3s\ngate commit exit 0\n")
        runs = Q.test_runs(str(self.tr.path), None, self.root)
        self.assertEqual(len(runs), 1)
        self.assertIsNone(runs[0]["passed"])
        self.stop()
        self.assertEqual(Q.load(self.root)["baseline"], {})
        self.assertEqual(Q.ratchet_reason(self.root, self.SESSION, str(self.tr.path)), "")

    def test_chained_call_with_a_failure_is_still_red(self):
        self._gate_script()
        self.prompt()
        self.tr.bash(self.COMPOUND, PYTEST_RED + "gate commit exit 0\n", exit_code=1)
        run = Q.test_runs(str(self.tr.path), None, self.root)[0]
        self.assertIsNone(run["passed"])
        self.assertTrue(run["red"])
        self.assertTrue(run["failed"])

    def test_single_runner_with_cd_and_filter_keeps_its_count(self):
        for cmd in ("python3 -m pytest -q", f"cd {self.root} && python3 -m pytest -q | tail -3"):
            self.tr.bash(cmd, "5 passed in 0.04s\n")
        self.assertEqual([r["passed"] for r in Q.test_runs(str(self.tr.path), None, self.root)], [5, 5])

    def test_baseline_only_rises_and_never_from_a_red_or_unaccepted_run(self):
        self.prompt()
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        self.stop()
        self.prompt()
        self.tr.bash("python3 -m pytest -q", "3 passed in 0.02s\n")
        self.stop(accepted=True)  # a loop-capped accept of a drop
        self.assertEqual(Q.load(self.root)["baseline"]["python3 -m pytest -q"]["passed"], 5)
        self.prompt()
        self.tr.bash("python3 -m pytest -q", "9 passed in 0.02s\n")
        self.stop(accepted=False)
        self.assertEqual(Q.load(self.root)["baseline"]["python3 -m pytest -q"]["passed"], 5)
        self.tr.bash("python3 -m pytest -q", "1 failed, 8 passed in 0.02s\n", exit_code=1)
        self.stop(accepted=True)
        self.assertEqual(Q.load(self.root)["baseline"]["python3 -m pytest -q"]["passed"], 5)
        self.tr.bash("python3 -m pytest -q", "9 passed in 0.02s\n")
        self.stop(accepted=True)
        self.assertEqual(Q.load(self.root)["baseline"]["python3 -m pytest -q"]["passed"], 9)

    def test_stops_in_one_prompt_update_one_row_and_count_blocks(self):
        self.prompt()
        self.tr.edit(str(self.root / "src" / "a.py"))
        self.stop(accepted=False, letters=["m"])
        self.tr.bash("python3 -m pytest -q", PYTEST_RED, exit_code=1)
        self.stop(accepted=False)
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        row = self.stop()
        rows = Q.load(self.root)["runs"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((row["blocks"], row["letters"], row["score"]), (1, ["m"], 80))
        self.assertEqual(Q.load(self.root)["tests"]["tests/test_money.py::test_round"]["fails"], 1)

    def test_switch_off_measures_and_feeds_nothing(self):
        with mock.patch.dict(os.environ, {"ATLAS_QUALITY": "off"}):
            self.assertEqual(self.prompt(), {"context": "", "system": ""})
            self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
            self.assertIsNone(self.stop())
        self.assertFalse(Q.store_path(self.root).exists())

    def test_cli_report(self):
        self.prompt()
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        self.stop()
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(Q.main(["report", "--root", str(self.root)]), 0)
        self.assertIn("baseline: `python3 -m pytest -q` 5 passed", buf.getvalue())


class GitTreeTest(unittest.TestCase):
    """Code changed through Bash is seen by a git working-tree snapshot taken at prompt start."""

    SESSION = "g-sess"

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, env=env)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(os.path.realpath(self.tmp.name))
        self.root = base / "repo"
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        (self.root / "src").mkdir()
        (self.root / "docs").mkdir()
        (self.root / "src" / "a.py").write_text("x = 1\n")
        (self.root / "README.md").write_text("hi\n")
        self.git("init", "-q")
        self.git("add", "src", "README.md")
        self.git("commit", "-q", "-m", "init")
        self.tr = Transcript(base / "t.jsonl")  # outside the work tree, as a real transcript is

    def prompt(self):
        time.sleep(0.003)  # see LoopTest.prompt
        return Q.feed(self.root, self.SESSION)

    def stop(self):
        return Q.record_stop(self.root, self.SESSION, str(self.tr.path), [], True)

    def test_bash_only_change_is_counted_and_fed(self):
        self.prompt()
        self.tr.bash("python3 -m pytest -q", PYTEST_GREEN)
        self.stop()
        self.prompt()
        with (self.root / "src" / "a.py").open("a") as fh:
            fh.write("x")
        self.tr.bash("printf 'x' >> src/a.py", "")
        row = self.stop()
        self.assertEqual((row["code"], row["runs"], row["score"]), (["src/a.py"], 0, 60))
        self.assertIn("src/a.py) and ran no tests", self.prompt()["context"])

    def test_already_dirty_and_untouched_is_not_counted(self):
        (self.root / "src" / "a.py").write_text("dirty\n")
        self.prompt()
        self.tr.bash("ls", "a.py\n")
        row = self.stop()
        self.assertEqual(row["code"], [])
        self.assertIsNone(row["score"])

    def test_docs_changes_are_not_counted(self):
        self.prompt()
        (self.root / "README.md").write_text("changed\n")
        (self.root / "docs" / "x.md").write_text("new\n")
        self.tr.bash("echo docs", "")
        self.assertEqual(self.stop()["code"], [])

    def test_commit_is_counted(self):
        self.prompt()
        (self.root / "src" / "b.py").write_text("y = 2\n")
        self.git("add", "src/b.py")
        self.git("commit", "-q", "-m", "b")
        self.tr.bash("git commit -qam b", "")
        self.assertEqual(self.stop()["code"], ["src/b.py"])

    def test_non_git_root_is_transcript_only(self):
        plain = Path(os.path.realpath(self.tmp.name)) / "plain"
        (plain / ".atlas" / ".run").mkdir(parents=True)
        self.assertIsNone(Q._tree_snapshot(plain))
        Q.feed(plain, self.SESSION)
        self.tr.bash("echo hi", "")
        row = Q.record_stop(plain, self.SESSION, str(self.tr.path), [], True)
        self.assertEqual(row["code"], [])


class RatchetEchoTest(unittest.TestCase):
    """A transcript command echoed in the (t) block reason is bounded and inert."""

    def test_long_command_is_clipped_without_newline_or_backtick(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(os.path.realpath(tmp))
            (root / ".atlas" / ".run").mkdir(parents=True)
            tr = Transcript(root / "t.jsonl")
            hostile = "python3 -m pytest -q -k 'a`b'\n" + "x" * 300  # the allowlist rejects this; clip anyway
            cmd = "python3 -m pytest -q " + "tests/x" * 50
            Q.feed(root, "echo-sess")
            tr.bash(cmd, PYTEST_GREEN)
            Q.record_stop(root, "echo-sess", str(tr.path), [], True)
            Q.feed(root, "echo-sess")
            tr.bash(cmd, PYTEST_RED, exit_code=1)
            real = Q.test_runs

            def hostile_runs(*args):
                return [dict(r, key=hostile) for r in real(*args)]

            Q.load(root)["baseline"][Q.command_key(cmd)]  # baseline exists for the real key
            for runs in (real, hostile_runs):
                with mock.patch.object(Q, "test_runs", runs):
                    if runs is hostile_runs:
                        st = Q.load(root)
                        st["baseline"][hostile] = st["baseline"][Q.command_key(cmd)]
                        Q._save(root, st)
                    reason = Q.ratchet_reason(root, "echo-sess", str(tr.path))
                self.assertTrue(reason, "ratchet did not fire")
                echoed = reason.split("test ratchet: `", 1)[1].split("` passed", 1)[0]
                self.assertLessEqual(len(echoed), 80)
                self.assertTrue(echoed.endswith("..."))
                self.assertNotIn("\n", echoed)
                self.assertNotIn("`", echoed)
                self.assertNotIn("x" * 100, reason)


class RebaselineUnknownCommandTest(unittest.TestCase):
    """F5: `rebaseline --command C` for a command with no baseline is a failure, not a silent "cleared"."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        (self.root / ".atlas" / ".run").mkdir(parents=True)

    def _cli(self, *args):
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = Q.main(["rebaseline", "--root", str(self.root), *args])
        return code, buf.getvalue()

    def test_unknown_command_exits_1_and_says_no_baseline(self):
        st = Q.load(self.root)
        st["baseline"]["python3 -m pytest -q"] = {"passed": 5, "at": 1}
        Q._save(self.root, st)
        code, out = self._cli("--command", "never ran this")
        self.assertEqual(code, 1)
        self.assertIn("no baseline", out)
        self.assertNotIn("cleared", out)
        self.assertEqual(list(Q.load(self.root)["baseline"]), ["python3 -m pytest -q"])

    def test_existing_baseline_still_exits_0_and_clears_only_it(self):
        st = Q.load(self.root)
        st["baseline"]["python3 -m pytest -q"] = {"passed": 5, "at": 1}
        st["baseline"]["other cmd"] = {"passed": 9, "at": 1}
        Q._save(self.root, st)
        code, out = self._cli("--command", "python3 -m pytest -q")
        self.assertEqual(code, 0)
        self.assertIn("cleared", out)
        self.assertEqual(list(Q.load(self.root)["baseline"]), ["other cmd"])


class CodeToolChainedCommandsTest(unittest.TestCase):
    """Pin: a ctx_execute / ctx_batch_execute call whose commands share one combined output files no pass count."""

    CTX_EXECUTE = "mcp__plugin_context-mode_context-mode__ctx_execute"
    CTX_BATCH = "mcp__plugin_context-mode_context-mode__ctx_batch_execute"
    OUTPUT = "Ran 7 tests in 0.01s\n\nOK\nRan 3 tests in 0.01s\n\nOK\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        self.path = self.root / "t.jsonl"

    def _call(self, name, tool_input):
        ts = _iso(time.time())
        recs = [
            {"type": "assistant", "timestamp": ts, "message": {"content": [
                {"type": "tool_use", "id": "c1", "name": name, "input": tool_input}]}},
            {"type": "user", "timestamp": ts, "message": {"content": [
                {"type": "tool_result", "tool_use_id": "c1", "content": self.OUTPUT, "is_error": False}]}},
        ]
        self.path.write_text("".join(json.dumps(r) + "\n" for r in recs))
        return Q.test_runs(str(self.path), None, self.root)

    def _assert_no_count(self, runs):
        self.assertTrue(runs)
        self.assertEqual([r["passed"] for r in runs], [None] * len(runs))

    def test_ctx_execute_semicolon_chain_files_no_count(self):
        code = "python3 -m unittest a; python3 -m unittest b"
        self._assert_no_count(self._call(self.CTX_EXECUTE, {"language": "shell", "code": code}))

    def test_ctx_execute_and_chain_files_no_count(self):
        code = "python3 -m unittest a && python3 -m unittest b"
        self._assert_no_count(self._call(self.CTX_EXECUTE, {"language": "shell", "code": code}))

    def test_ctx_batch_execute_two_commands_file_no_count(self):
        cmds = [{"label": "a", "command": "python3 -m unittest a"}, {"label": "b", "command": "python3 -m unittest b"}]
        self._assert_no_count(self._call(self.CTX_BATCH, {"commands": cmds}))


if __name__ == "__main__":
    unittest.main()
