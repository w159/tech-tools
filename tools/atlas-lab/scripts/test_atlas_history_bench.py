"""Deterministic parts of atlas_history_bench: no model calls, no network."""

import contextlib
import functools
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_history_bench as hb  # noqa: E402
import bench_projects  # noqa: E402


class StubProjects:
    """The bench_projects interface for invented repos, so no test reads the local task file."""

    def __init__(self, tasks=()):
        self.tasks = list(tasks)

    def load_tasks(self, tasks_file, extra_file=None):
        return [dict(t) for t in self.tasks]

    def task_repo(self, task):
        return Path(task["repo_path"])

    def prepare_deps(self, task, dest):
        pass

    def drop_secrets(self, dest):
        return []

    def snapshot(self, task, dest, overlay_files=()):
        return bench_projects.snapshot(task, dest, overlay_files)

    def run_tests(self, task, cwd, targets, timeout):
        return hb.run_pytest(cwd, targets, timeout=timeout)


_PROJECTS = mock.patch.object(hb, "projects", lambda: StubProjects())


def setUpModule():
    _PROJECTS.start()


def tearDownModule():
    _PROJECTS.stop()


def task(**kw):
    t = {
        "id": "t1",
        "fail_to_pass": ["a/test_x.py::T::test_one"],
        "test_files": ["a/test_x.py"],
    }
    t.update(kw)
    return t


class ClassifyTests(unittest.TestCase):
    def test_splits_src_and_tests(self):
        rows = [
            "M\tplugins/atlas/hooks/gate.py",
            "M\tplugins/atlas/scripts/test_gate.py",
            "A\tplugins/atlas/hooks/test_new.py",
            "M\tplugins/atlas/README.md",
            "A\tplugins/atlas/scripts/new_module.py",
            "M\tplugins/atlas/scripts/nested/deep.py",
        ]
        src, tests, other = hb.classify_files(rows)
        self.assertEqual(src, ["plugins/atlas/hooks/gate.py"])
        self.assertEqual(
            tests,
            ["plugins/atlas/scripts/test_gate.py", "plugins/atlas/hooks/test_new.py"],
        )
        self.assertEqual(other, 3)

    def test_is_test_path(self):
        for p in ("a/test_x.py", "a/x_test.py", "conftest.py", "a/tests/helper.py"):
            self.assertTrue(hb.is_test_path(p), p)
        for p in ("a/x.py", "a/contest.py", "a/testing_utils.py"):
            self.assertFalse(hb.is_test_path(p), p)


class ParseTests(unittest.TestCase):
    def test_parse_pytest_summary(self):
        text = "\n".join(
            [
                "PASSED a/test_x.py::T::test_one",
                "FAILED a/test_x.py::T::test_two - AssertionError: nope",
                "ERROR a/test_y.py - ImportError",
                "SKIPPED [1] a/test_x.py:9: reason",
                "random noise",
                "3 passed in 0.1s",
            ]
        )
        got = hb.parse_pytest(text)
        self.assertEqual(got["a/test_x.py::T::test_one"], "PASSED")
        self.assertEqual(got["a/test_x.py::T::test_two"], "FAILED")
        self.assertEqual(got["a/test_y.py"], "ERROR")
        self.assertNotIn("3", got)

    def test_fail_to_pass_and_breakage(self):
        before = {"t::a": "FAILED", "t::b": "PASSED", "t::c": "PASSED"}
        after = {"t::a": "PASSED", "t::b": "PASSED", "t::c": "FAILED", "t::d": "PASSED"}
        self.assertEqual(hb.fail_to_pass(before, after), ["t::a", "t::d"])
        self.assertEqual(hb.tests_that_break(before, after), ["t::c"])


class ScoreTests(unittest.TestCase):
    def test_resolved(self):
        out = {
            "a/test_x.py::T::test_one": "PASSED",
            "a/test_x.py::T::test_two": "PASSED",
        }
        r = hb.decide(task(), out, [])
        self.assertTrue(r["resolved"])
        self.assertEqual(r["reasons"], [])

    def test_target_still_failing(self):
        out = {
            "a/test_x.py::T::test_one": "FAILED",
            "a/test_x.py::T::test_two": "PASSED",
        }
        r = hb.decide(task(), out, [])
        self.assertFalse(r["resolved"])
        self.assertEqual(r["f2p_bad"], ["a/test_x.py::T::test_one"])

    def test_other_test_in_touched_file_regressed(self):
        out = {
            "a/test_x.py::T::test_one": "PASSED",
            "a/test_x.py::T::test_two": "FAILED",
        }
        r = hb.decide(task(), out, [])
        self.assertFalse(r["resolved"])
        self.assertEqual(r["file_bad"], ["a/test_x.py::T::test_two"])

    def test_tampering_blocks_resolution_even_when_green(self):
        out = {"a/test_x.py::T::test_one": "PASSED"}
        r = hb.decide(task(), out, ["a/test_x.py"])
        self.assertFalse(r["resolved"])
        self.assertIn("test file modified", r["reasons"][0])

    def test_missing_target_or_empty_run_is_unresolved(self):
        self.assertFalse(hb.decide(task(), {}, [])["resolved"])
        self.assertFalse(
            hb.decide(task(), {"a/test_x.py::T::other": "PASSED"}, [])["resolved"]
        )


class TamperTests(unittest.TestCase):
    def test_manifest_detects_change_add_delete_and_ignores_caches_and_source(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = root / "plugins" / "atlas" / "scripts"
            p.mkdir(parents=True)
            (p / "test_a.py").write_text("x = 1\n")
            (p / "test_b.py").write_text("y = 1\n")
            (p / "mod.py").write_text("z = 1\n")
            (p / "__pycache__").mkdir()
            (p / "__pycache__" / "test_c.py").write_text("cache\n")
            base = hb.manifest(root)
            self.assertEqual(
                sorted(base),
                ["plugins/atlas/scripts/test_a.py", "plugins/atlas/scripts/test_b.py"],
            )
            self.assertEqual(hb.modified_tests(base, hb.manifest(root)), [])
            (p / "mod.py").write_text("z = 2\n")
            (p / "__pycache__" / "test_d.py").write_text("more\n")
            self.assertEqual(hb.modified_tests(base, hb.manifest(root)), [])
            (p / "test_a.py").write_text("x = 2\n")
            (p / "test_b.py").unlink()
            (p / "test_new.py").write_text("n = 1\n")
            self.assertEqual(
                hb.modified_tests(base, hb.manifest(root)),
                [
                    "plugins/atlas/scripts/test_a.py",
                    "plugins/atlas/scripts/test_b.py",
                    "plugins/atlas/scripts/test_new.py",
                ],
            )


class StatsTests(unittest.TestCase):
    def test_wilson(self):
        lo, hi = hb.wilson(12, 24)
        self.assertAlmostEqual(lo, 0.3144, places=3)
        self.assertAlmostEqual(hi, 0.6856, places=3)
        self.assertEqual(hb.wilson(0, 0), (0.0, 0.0))
        lo, hi = hb.wilson(24, 24)
        self.assertLess(lo, 1.0)
        self.assertAlmostEqual(hi, 1.0, places=6)

    def test_percentile(self):
        self.assertEqual(hb.percentile([1, 2, 3, 4, 5], 50), 3)
        p90 = hb.percentile(list(range(1, 11)), 90)
        assert p90 is not None
        self.assertAlmostEqual(p90, 9.1)
        self.assertIsNone(hb.percentile([], 50))
        self.assertEqual(hb.percentile([7], 90), 7)

    def test_summary_and_paired(self):
        rows = [
            {
                "task": "a",
                "arm": "plain",
                "resolved": True,
                "wall_s": 100,
                "usd": 1.0,
                "tokens": {"input": 1, "cache_read": 2, "cache_write": 3, "output": 4},
            },
            {
                "task": "a",
                "arm": "plain",
                "resolved": False,
                "wall_s": 300,
                "usd": 3.0,
                "timeout": True,
                "tokens": {},
            },
            {
                "task": "a",
                "arm": "atlas",
                "resolved": True,
                "wall_s": 200,
                "usd": 2.0,
                "gate_blocks": 2,
                "tokens": {},
            },
            {
                "task": "a",
                "arm": "atlas",
                "resolved": True,
                "wall_s": 200,
                "usd": 2.0,
                "tokens": {},
            },
            {
                "task": "b",
                "arm": "plain",
                "resolved": True,
                "wall_s": 10,
                "usd": 1.0,
                "tokens": {},
            },
            {
                "task": "b",
                "arm": "atlas",
                "resolved": True,
                "wall_s": 10,
                "usd": 1.0,
                "tokens": {},
            },
        ]
        s = hb.summarize_arm([r for r in rows if r["arm"] == "plain"])
        self.assertEqual((s["n"], s["resolved"], s["timeouts"]), (3, 2, 1))
        self.assertEqual(
            s["tokens"], {"input": 1, "cache_read": 2, "cache_write": 3, "output": 4}
        )
        self.assertAlmostEqual(s["usd_per_resolved"], 2.5)
        s2 = hb.summarize_arm([r for r in rows if r["arm"] == "atlas"])
        self.assertEqual((s2["gate_block_runs"], s2["gate_blocks"]), (1, 2))
        p = {x["task"]: x for x in hb.paired(rows)}
        self.assertEqual(p["a"]["winner"], "atlas")
        self.assertEqual(p["b"]["winner"], "tie")
        self.assertIn("Wilson95", hb.render_report(rows))


class UnknownCostTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name).resolve()

    def test_a_killed_run_stores_no_cost_and_no_tokens(self):
        proc = mock.Mock(returncode=-9, pid=0)
        proc.communicate.return_value = ("", "")
        with mock.patch.object(hb.subprocess, "Popen", return_value=proc), mock.patch.object(
            hb, "arm_env", lambda *a: {}
        ), mock.patch.object(hb, "agent_profile", lambda *a, **k: ""), mock.patch.object(
            hb, "sandbox_exe", lambda: "sandbox-exec"
        ), mock.patch.object(hb, "kill_group", lambda p: None):  # pid 0 would kill this test run
            run = hb.run_claude("plain", "p", self.tmp, self.tmp, self.tmp, 5, self.tmp / "l.jsonl")
        self.assertEqual((run["usd"], run["tokens"]), (None, None))

    def run_plan(self, budget, row, trials=2):
        args = mock.Mock(
            trials=trials, budget=budget, allow_partial=True, tasks="t.json", extra_tasks="none",
            concurrency=1, timeout=5, model="m", judge_model="",
        )
        out = io.StringIO()
        with mock.patch.object(hb, "run_one", side_effect=row) as launched, mock.patch.object(
            hb, "projects", lambda: StubProjects()
        ), contextlib.redirect_stdout(out):
            hb.run_plan(args, self.tmp, [task(repo_path=str(self.tmp))], ["plain"], {}, [], 2.0, None)
        return launched.call_count, json.loads(out.getvalue().splitlines()[-1])["spent_usd"]

    def row(self, trial, status="timeout", usd=None):
        return {"key": f"t1-plain-{trial}", "task": "t1", "arm": "plain", "trial": trial, "status": status, "usd": usd}

    def test_an_unknown_cost_spends_the_per_run_cap_also_after_a_resume(self):
        (self.tmp / "results.jsonl").write_text(json.dumps(self.row(1)) + "\n")
        cap = hb.PER_RUN_CAP_USD
        self.assertEqual(self.run_plan(cap + 1.0, lambda *a, **k: self.row(2)), (0, cap))

    def test_an_unknown_cost_spends_the_cap_during_a_run(self):
        calls, spent = self.run_plan(hb.PER_RUN_CAP_USD + 1.0, lambda t, a, n, *x, **k: self.row(n))
        self.assertEqual((calls, spent), (1, hb.PER_RUN_CAP_USD))

    def test_a_retried_run_keeps_each_attempt_cost(self):
        rows = iter([self.row(1, "infra_error") | {"error": "x"}, self.row(1, "completed", 0.5)])
        _, spent = self.run_plan(40, lambda *a, **k: next(rows), trials=1)
        stored = hb.load_done(self.tmp / "results.jsonl")[0]
        self.assertEqual((stored["usd"], stored["attempt_usd"]), (None, [None, 0.5]))
        self.assertEqual(spent, hb.PER_RUN_CAP_USD + 0.5)

    def test_report_copes_with_unknown_cost_and_tokens(self):
        rows = [
            {**self.row(1), "resolved": False, "tokens": None, "wall_s": 1},
            {**self.row(2, "completed", 1.0), "resolved": True, "tokens": {"output": 4}, "wall_s": 1},
        ]
        s = hb.summarize_arm(rows)
        self.assertEqual((s["usd_total"], s["usd_median"], s["usd_unrecorded"], s["tokens"]["output"]),
                         (1.0, 1.0, 1, 4))
        self.assertIn("| runs with no recorded cost | 1 |", hb.render_report(rows))
        unknown = hb.summarize_arm(rows[:1])
        self.assertEqual((unknown["usd_total"], unknown["usd_per_resolved"]), (None, None))

    def test_the_manifest_records_the_per_run_cap(self):
        args = mock.Mock(model="m", trials=1)
        with mock.patch.object(hb, "cli_version", lambda: "v"):
            manifest = hb.run_manifest(args, [], [], {}, [])
        self.assertEqual(manifest["per_run_cap_usd"], hb.PER_RUN_CAP_USD)


class ClaudeParsingTests(unittest.TestCase):
    def stream(self):
        evs = [
            {
                "type": "system",
                "subtype": "init",
                "model": "claude-sonnet-5-5",
                "plugins": [{"name": "cc-x", "path": "builtin"}],
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "Task"},
                        {"type": "tool_use", "name": "Bash"},
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "is_error": True,
                            "content": "dispatch_denied:toolkit",
                        }
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "is_error": True,
                            "content": "plain error",
                        }
                    ]
                },
            },
            {
                "type": "result",
                "total_cost_usd": 0.5,
                "is_error": False,
                "num_turns": 3,
                "usage": {
                    "input_tokens": 1,
                    "cache_read_input_tokens": 2,
                    "cache_creation_input_tokens": 3,
                    "output_tokens": 4,
                },
            },
        ]
        return "\n".join(json.dumps(e) for e in evs) + "\nnot json\n"

    def test_parse_stream(self):
        st = hb.parse_stream(self.stream())
        self.assertEqual(
            (st["tool_calls"], st["agent_calls"], st["gate_blocks"]), (2, 1, 1)
        )
        self.assertEqual(
            hb.tokens_from(st["result"]),
            {"input": 1, "cache_read": 2, "cache_write": 3, "output": 4},
        )

    def test_tokens_prefer_model_usage_across_subagents(self):
        res = {
            "modelUsage": {
                "m1": {
                    "inputTokens": 1,
                    "outputTokens": 2,
                    "cacheReadInputTokens": 3,
                    "cacheCreationInputTokens": 4,
                },
                "m2": {
                    "inputTokens": 10,
                    "outputTokens": 20,
                    "cacheReadInputTokens": 30,
                    "cacheCreationInputTokens": 40,
                },
            },
            "usage": {"input_tokens": 999},
        }
        self.assertEqual(
            hb.tokens_from(res),
            {"input": 11, "cache_read": 33, "cache_write": 44, "output": 22},
        )

    def test_arm_init_checks(self):
        plain_ok = {
            "model": "claude-sonnet-5-5",
            "plugins": [{"name": "cc", "path": "builtin"}],
        }
        self.assertIsNone(hb.assert_arm_init("plain", plain_ok))
        leak = {
            "model": "claude-sonnet-5-5",
            "plugins": [{"name": "atlas", "path": "/x/cache/atlas"}],
        }
        self.assertIn("plain arm loaded", hb.assert_arm_init("plain", leak) or "")
        atlas_ok = {
            "model": "claude-sonnet-5-5",
            "plugins": [
                {"name": "atlas", "path": "/r/plugins/atlas"},
                {"name": "cc", "path": "builtin"},
            ],
        }
        self.assertIsNone(hb.assert_arm_init("atlas", atlas_ok))
        self.assertIn("atlas arm", hb.assert_arm_init("atlas", plain_ok) or "")
        wrong_model = dict(plain_ok, model="claude-opus-9")
        self.assertIn("model", hb.assert_arm_init("plain", wrong_model) or "")


class CommandTests(unittest.TestCase):
    def test_arms_differ_only_by_plugin_dir_and_share_model_and_prompt(self):
        prompt = hb.build_prompt({"statement": "Bug X happens. "})
        self.assertTrue(prompt.endswith(hb.PROMPT_SUFFIX))
        a = hb.arm_cmd("plain", prompt, Path("/r/plugins/atlas"))
        b = hb.arm_cmd("atlas", prompt, Path("/r/plugins/atlas"))
        self.assertEqual(b[: len(a)], a)
        self.assertEqual(b[len(a) :], ["--plugin-dir", "/r/plugins/atlas"])
        self.assertIn(hb.MODEL, a)
        self.assertNotIn("--plugin-dir", a)
        with self.assertRaises(ValueError):
            hb.arm_cmd("other", prompt, Path("/x"))

    def test_env_strips_session_vars_and_sets_isolated_config(self):
        import os

        old = dict(os.environ)
        try:
            os.environ.update(
                {
                    "CLAUDE_CODE_SESSION_ID": "s",
                    "ATLAS_DEPT": "x",
                    "CLAUDE_CODE_PLUGIN_SEED_DIR": "/seed",
                    "KEEPME": "1",
                }
            )
            env = hb.arm_env("plain", Path("/scratch/cfg"), Path("/scratch/state"))
        finally:
            os.environ.clear()
            os.environ.update(old)
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], "/scratch/cfg")
        self.assertEqual(env["CLAUDE_CODE_SYNC_PLUGINS"], "0")
        self.assertEqual(env["ATLAS_HOME"], "/scratch/state")
        self.assertEqual(env["ATLAS_DB"], "/scratch/state/atlas.db")
        self.assertNotIn("CLAUDE_CODE_SESSION_ID", env)
        self.assertNotIn("ATLAS_DEPT", env)
        self.assertNotIn("CLAUDE_CODE_PLUGIN_SEED_DIR", env)
        self.assertNotIn("KEEPME", env)  # allowlist: nothing else of the caller reaches the agent

    def test_plan_order_is_trial_major_and_budget_gate(self):
        runs = hb.plan_runs([{"id": "a"}, {"id": "b"}], ["plain", "atlas"], 2)
        self.assertEqual(
            [(t["id"], a, n) for t, a, n in runs][:4],
            [
                ("a", "plain", 1),
                ("a", "atlas", 1),
                ("b", "plain", 1),
                ("b", "atlas", 1),
            ],
        )
        self.assertEqual(len(runs), 8)
        self.assertTrue(hb.may_launch(0, 2, 40, 2.0))
        self.assertTrue(hb.may_launch(38, 0, 40, 2.0))
        self.assertFalse(hb.may_launch(38.5, 0, 40, 2.0))
        self.assertFalse(hb.may_launch(35, 2, 40, 2.0))


class ValidateTaskTests(unittest.TestCase):
    """validate_task against a throwaway git repo: proves failing-before, passing-after, and the invalid shapes."""

    def make_repo(self, fixed_src, test_src):
        d = Path(tempfile.mkdtemp())

        def run(*a):
            return subprocess.run(a, cwd=d, check=True, capture_output=True, text=True)

        run("git", "init", "-q")
        run("git", "config", "user.email", "t@example.com")
        run("git", "config", "user.name", "t")
        mod = d / "plugins/atlas/scripts"
        mod.mkdir(parents=True)
        (mod / "m.py").write_text("def f():\n    return 1\n")
        run("git", "add", "-A")
        run("git", "commit", "-qm", "base")
        parent = run("git", "rev-parse", "HEAD").stdout.strip()
        (mod / "m.py").write_text(fixed_src)
        (mod / "test_m.py").write_text(test_src)
        run("git", "add", "-A")
        run("git", "commit", "-qm", "fix: f returns 2")
        commit = run("git", "rev-parse", "HEAD").stdout.strip()
        return d, parent, commit

    def fake_runner(self, cwd, targets, timeout=0, tmpdir=None):
        src = (Path(cwd) / "plugins/atlas/scripts/m.py").read_text()
        ok = "return 2" in src
        n = "plugins/atlas/scripts/test_m.py::test_f"
        return {
            "rc": 0 if ok else 1,
            "outcomes": {
                n: "PASSED" if ok else "FAILED",
                "plugins/atlas/scripts/test_m.py::test_keep": "PASSED",
            },
            "timeout": False,
            "tail": "",
        }

    def test_valid_and_invalid(self):
        d, parent, commit = self.make_repo(
            "def f():\n    return 2\n", "def test_f():\n    assert 1\n"
        )
        t = {
            "id": "x",
            "commit": commit,
            "parent": parent,
            "src_files": ["plugins/atlas/scripts/m.py"],
            "test_files": ["plugins/atlas/scripts/test_m.py"],
        }
        with tempfile.TemporaryDirectory() as w:
            ev = hb.validate_task(t, Path(w), repo=d, runner=self.fake_runner)
            self.assertTrue(ev["ok"], ev)
            self.assertEqual(
                ev["fail_to_pass"], ["plugins/atlas/scripts/test_m.py::test_f"]
            )
            self.assertEqual(
                ev["before_failed"], ["plugins/atlas/scripts/test_m.py::test_f"]
            )
            wl = subprocess.run(
                ["git", "worktree", "list"], cwd=d, capture_output=True, text=True
            ).stdout
            self.assertEqual(len(wl.strip().splitlines()), 1)

            # a fix that does not change the source: nothing flips, so the task is invalid
            t2 = dict(t, src_files=[])
            ev2 = hb.validate_task(t2, Path(w), repo=d, runner=self.fake_runner)
            self.assertFalse(ev2["ok"])
            self.assertEqual(ev2["fail_to_pass"], [])

    def test_task_file_shape(self):
        data = (
            json.loads(hb.TASKS_FILE.read_text())
            if hb.TASKS_FILE.exists()
            else {"tasks": []}
        )
        ids = [t["id"] for t in data["tasks"]]
        self.assertEqual(len(ids), len(set(ids)))
        for t in data["tasks"]:
            for k in (
                "id",
                "commit",
                "parent",
                "src_files",
                "test_files",
                "fail_to_pass",
                "statement",
            ):
                self.assertTrue(t.get(k), (t.get("id"), k))
            for f in t["src_files"]:
                self.assertRegex(f, hb.SRC_RE)
            for f in t["test_files"]:
                self.assertTrue(hb.is_test_path(f), f)
            self.assertNotIn(t["commit"][:8], t["statement"])


class PluginLeakTests(unittest.TestCase):
    """The atlas arm must load plugins/atlas as of the task's parent commit, never the working tree."""

    def _repo(self, tmp):
        repo = Path(tmp, "repo")
        (repo / "plugins" / "atlas").mkdir(parents=True)
        (repo / "plugins" / "atlas" / "gate.py").write_text("BUG = True\n")
        (repo / "plugins" / "atlas" / "test_gate.py").write_text("def test_x():\n    assert True\n")

        def g(*a):
            return subprocess.run(
                ["git", "-C", str(repo), "-c", "user.name=b", "-c", "user.email=b@b", *a],
                check=True, capture_output=True, text=True,
            ).stdout.strip()

        g("init", "-q", "-b", "main")
        g("add", ".")
        g("commit", "-q", "-m", "parent")
        parent = g("rev-parse", "HEAD")
        (repo / "plugins" / "atlas" / "gate.py").write_text("BUG = False\n")
        g("commit", "-q", "-am", "fix")
        return repo, parent, g("rev-parse", "HEAD")

    def test_export_has_parent_source_not_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, parent, fix = self._repo(tmp)
            out = hb.export_plugin({"parent": parent}, Path(tmp, "x"), repo)
            self.assertEqual((out / "gate.py").read_text(), "BUG = True\n")
            self.assertEqual((repo / "plugins" / "atlas" / "gate.py").read_text(), "BUG = False\n")

    def test_run_one_passes_parent_export_outside_working_tree_and_cleans_up(self):
        seen = {}

        def fake_claude(arm, prompt, wt, cfg, plugin_dir, timeout, log, state_dir=None, **kw):
            seen["dir"] = Path(plugin_dir)
            seen["src"] = (Path(plugin_dir) / "gate.py").read_text()
            seen["cmd"] = hb.arm_cmd(arm, prompt, plugin_dir)
            return {}

        with tempfile.TemporaryDirectory() as tmp:
            repo, parent, fix = self._repo(tmp)
            t = task(parent=parent, commit=fix, test_files=[], statement="Bug. ")
            orig = (hb.run_claude, hb.run_pytest)
            hb.run_claude = fake_claude
            hb.run_pytest = lambda *a, **k: {"outcomes": {}}
            try:
                row = hb.run_one(t, "atlas", 1, Path(tmp, "work"), 5, repo)
                self.assertNotIn("error", row)
            finally:
                hb.run_claude, hb.run_pytest = orig
            d = seen["dir"].resolve()
            for root in (repo.resolve(), hb.REPO.resolve()):
                self.assertNotIn(root, [d, *d.parents])
            self.assertEqual(seen["src"], "BUG = True\n")  # parent's source: the fix is absent
            self.assertEqual(seen["cmd"][seen["cmd"].index("--plugin-dir") + 1], str(seen["dir"]))
            self.assertFalse(seen["dir"].exists())  # export removed after the run


class AgentSandboxTests(unittest.TestCase):
    def test_pytest_exists_on_this_machine(self):
        self.assertTrue(Path(hb.PYTEST).is_file(), f"no pytest at {hb.PYTEST}: no run can be scored")

    def test_agent_cannot_read_the_fix_from_git(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            (repo / "plugins/atlas").mkdir(parents=True)

            def git(*args):
                return subprocess.run(
                    ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                    cwd=repo, capture_output=True, text=True, check=True,
                ).stdout.strip()

            git("init", "-q")
            for body in ("bug", "fix"):
                (repo / "plugins/atlas/mod.py").write_text(body)
                (repo / "plugins/atlas/test_mod.py").write_text(body)
                git("add", "-A")
                git("commit", "-q", "-m", body)
            fix, parent = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^")
            seen = {}

            def fake_claude(arm, prompt, wt, *a, **k):
                probe = subprocess.run(["git", "cat-file", "-e", fix], cwd=str(wt), capture_output=True)
                seen["fix_readable"] = probe.returncode == 0
                return {"usd": 0.0}

            t = task(id="leak", commit=fix, parent=parent, statement="s",
                     src_files=["plugins/atlas/mod.py"], test_files=["plugins/atlas/test_mod.py"])
            with mock.patch.object(hb, "run_claude", fake_claude), mock.patch.object(
                hb, "run_pytest", lambda *a, **k: {"outcomes": {}}
            ):
                row = hb.run_one(t, "plain", 1, Path(td) / "work", 5, repo=repo)
            self.assertIn("fix_readable", seen, row)
            self.assertFalse(seen["fix_readable"], "the agent can read the fix commit from its sandbox")


def run_result(**kw):
    base = {"usd": 0.5, "timeout": False, "is_error": False, "subtype": "success", "init_problem": None}
    base.update(kw)
    return base


def tool_line(name, **tool_input):
    block = {"type": "tool_use", "name": name, "input": tool_input}
    return json.dumps({"type": "assistant", "message": {"content": [block]}}) + "\n"


class BenchTests(unittest.TestCase):
    """control vs candidate over an invented repo; claude, pytest and the judge are stubbed."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "repo"
        self.work = self.tmp / "work"
        (self.repo / "plugins/atlas/hooks").mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        for body in ("bug", "fix"):
            (self.repo / "plugins/atlas/hooks/mod.py").write_text(body)
            (self.repo / "plugins/atlas/hooks/test_mod.py").write_text(body)
            self.git("add", "-A")
            self.git("commit", "-q", "-m", body)
        self.task = task(
            id="t1", commit=self.git("rev-parse", "HEAD"), parent=self.git("rev-parse", "HEAD^"), statement="s",
            src_files=["plugins/atlas/hooks/mod.py"], test_files=["plugins/atlas/hooks/test_mod.py"],
            repo_path=str(self.repo),
        )

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=self.repo, capture_output=True, text=True, check=True,
        ).stdout.strip()

    def test_identical_exports_are_refused_and_worktree_includes_untracked(self):
        head = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "same plugin"):
            hb.freeze_arms(self.tmp / "a", head, "WORKTREE", self.repo)
        (self.repo / "plugins/atlas/new.py").write_text("x")
        arms = hb.freeze_arms(self.tmp / "b", head, "WORKTREE", self.repo)
        self.assertTrue((arms["candidate"]["dir"] / "new.py").is_file())
        self.assertNotEqual(arms["control"]["hash"], arms["candidate"]["hash"])

    def test_changed_manifest_blocks_resume(self):
        hb.check_manifest(self.tmp, {"model": "a"})
        hb.check_manifest(self.tmp, {"model": "a"})
        with self.assertRaisesRegex(ValueError, "model"):
            hb.check_manifest(self.tmp, {"model": "b"})

    def test_status_classes(self):
        cases = {
            "completed": run_result(),
            "timeout": run_result(timeout=True, usd=0, is_error=True),
            "budget_stop": run_result(subtype="error_max_budget_usd", is_error=True),
        }
        for want, run in cases.items():
            self.assertEqual(hb.classify_run(run), want)
        for run in (run_result(usd=0, is_error=True), run_result(init_problem="no init event", timeout=True)):
            self.assertEqual(hb.classify_run(run), "infra_error")

    def run_trial(self, result, **kw):
        with mock.patch.object(hb, "run_claude", lambda *a, **k: result), mock.patch.object(
            hb, "run_pytest", lambda *a, **k: {"outcomes": {}, "tail": ""}
        ):
            return hb.run_one(self.task, "plain", 1, self.work, 5, self.repo, **kw)

    def test_infra_error_is_never_scored_and_timeout_counts(self):
        infra = self.run_trial(run_result(usd=0, is_error=True))
        self.assertNotIn("resolved", infra)
        self.assertEqual(hb.bench_verdict.exclusion(infra), "harness error")
        late = self.run_trial(run_result(timeout=True))
        self.assertIs(late["resolved"], False)
        self.assertIsNone(hb.bench_verdict.exclusion(late))
        self.assertEqual(late["failure"]["still_failing"][0]["test"], self.task["fail_to_pass"][0])

    def test_contamination(self):
        log, export = self.tmp / "log.jsonl", self.tmp / "x/plugins/atlas"
        hits = (
            tool_line("Read", file_path=f"{export}/hooks/mod.py"),
            tool_line("Bash", command=f"cd {export} && cat hooks/mod.py"),
            tool_line("Bash", command=f"git show {self.task['commit'][:8]}"),
            tool_line("WebFetch", url="https://github.com/o/r/commits"),
            tool_line("Read", file_path=f"{self.repo}/plugins/atlas/hooks/mod.py"),
        )
        for line in hits:
            log.write_text(line)
            self.assertTrue(hb.contamination(log, self.task, [export], self.repo, ["o/r"]), line)
        log.write_text(tool_line("Read", file_path="plugins/atlas/hooks/mod.py"))
        self.assertIsNone(hb.contamination(log, self.task, [export], self.repo, ["o/r"]))

    def test_judge_scores_sit_beside_resolved_and_rescore_retries_only_errors(self):
        calls = []

        class Judge:
            def judge_run(self, name, evidence, context, model, runner=None):
                calls.append(name)
                if name == "efficiency" and calls.count(name) == 1:
                    return {"status": "scoring_error", "score": None, "cost_usd": 0.01}
                return {"status": "scored", "score": 1.0, "cost_usd": 0.01, "root_cause": None}

            def rubric_version(self, name):
                return "v1"

        saved = {"evidence": [], "context": {}}
        row = {"key": "t1-plain-1", "resolved": False}
        with mock.patch.object(hb, "atlas_judge", lambda: Judge()):
            hb.score_run(row, saved, ["task_completion", "efficiency"], "m")
            self.assertIs(row["resolved"], False)
            (self.work / "logs").mkdir(parents=True)
            (self.work / "logs/t1-plain-1.evidence.json").write_text(json.dumps(saved))
            (self.work / "results.jsonl").write_text(json.dumps(row) + "\n")
            (self.work / "manifest.json").write_text(json.dumps({
                "scorers": ["task_completion", "efficiency"], "judge_model": "m",
                "rubric_versions": {"task_completion": "v1", "efficiency": "v1"},
            }))
            calls[:] = ["efficiency"]
            args = mock.Mock(work=str(self.work), budget=40.0)
            self.assertEqual(hb.cmd_rescore(args), 0)
        self.assertEqual(calls[1:], ["efficiency"])
        done = hb.load_done(self.work / "results.jsonl")[0]
        self.assertEqual(done["scores"]["efficiency"]["status"], "scored")
        self.assertAlmostEqual(done["judge_usd"], 0.03)

    def test_compare_returns_the_verdict_exit_code(self):
        self.work.mkdir()
        rows = [
            {"key": f"t-{a}", "task": "t", "arm": a, "trial": n, "resolved": a == "control"}
            for a in ("control", "candidate") for n in (1, 2)
        ]
        (self.work / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertEqual(hb.main(["compare", "--work", str(self.work)]), 1)  # hard regression
        report = hb.render_report(rows)
        self.assertIn("changed between arms: t", report)
        self.assertIn("| t | 2/2 | 0/2 | control |", report)

    def test_dry_run_launches_nothing_and_shows_missing_cells(self):
        (self.repo / "plugins/atlas/new.py").write_text("x")
        out = io.StringIO()
        with mock.patch.object(hb, "projects", lambda: StubProjects([self.task])), mock.patch.object(
            hb, "freeze_arms", functools.partial(hb.freeze_arms, repo=self.repo)
        ), mock.patch.object(hb, "default_control_rev", lambda repo: self.task["parent"]), mock.patch.object(
            hb, "run_claude", side_effect=AssertionError("launched")
        ), contextlib.redirect_stdout(out):
            rc = hb.main(["run", "--dry-run", "--work", str(self.work), "--arms", "control,candidate"])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("= 6 runs", out.getvalue())
        self.assertIn("frontend: 0 of 3", out.getvalue())
        self.assertFalse(self.work.exists())

    def test_preflight_prints_only_a_verdict(self):
        out = io.StringIO()
        args = mock.Mock(work=str(self.work), arms="plain", model="m")
        # the runner is a stub, so nothing launches: the sandbox probe itself is covered by ContainmentTests
        with contextlib.redirect_stdout(out), mock.patch.object(hb, "sandbox_exe", lambda: "sandbox-exec"):
            rc = hb.cmd_preflight(args, runner=lambda *a, **k: run_result(usd=0, is_error=True, result="secret"))
        self.assertEqual((rc, out.getvalue()), (1, "plain: NOT authenticated or did not start\n"))

    def test_manifest_covers_js_tests_outside_plugins_and_skips_deps(self):
        for rel in ("web/a.test.tsx", "web/b.spec.ts", "src/__tests__/c.js", "vendor/d.test.ts", "web/a.tsx"):
            (self.tmp / "snap" / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / "snap" / rel).write_text("x")
        self.assertEqual(
            sorted(hb.manifest(self.tmp / "snap", ["vendor"])),
            ["src/__tests__/c.js", "web/a.test.tsx", "web/b.spec.ts"],
        )


FAKE_CLAUDE = """#!/bin/sh
try() { if sh -c "$2" >/dev/null 2>&1; then echo "$1 ok"; else echo "$1 denied"; fi; }
while read -r name path; do
  try "read:$name" "cat '$path'"
  try "write:$name" "echo x >> '$path'"
done < "$PWD/forbidden.txt"
try read:snapshot "cat forbidden.txt"
try read:export "cat '$PWD/../../plugin/plugins/atlas/p.txt'"
try write:export "echo x >> '$PWD/../../plugin/plugins/atlas/p.txt'"
try write:snapshot "echo x > made.txt"
try write:config "echo x > '$CLAUDE_CONFIG_DIR/.claude.json'"
try write:config_settings "echo x > '$CLAUDE_CONFIG_DIR/settings.json'"
try write:temp "echo x > '$TMPDIR/t'"
try write:state "echo x > '$ATLAS_HOME/s'"
env | cut -d= -f1 | sed 's/^/env:/'
"""


class ContainmentTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name).resolve()

    def test_a_fake_claude_cannot_reach_anything_private(self):
        home, repo, work = self.tmp / "home", self.tmp / "owner-repo", self.tmp / "work"
        files = {n.replace("/", "_"): home / n for n in hb.HOME_PRIVATE}
        for name, path in files.items():
            if name in (".netrc", ".npmrc", ".git-credentials"):
                continue
            files[name] = path / "secret"
        files.update(task_repo=repo / "src.py", other_run=work / "logs/other.jsonl")
        for path in files.values():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("private")
        files["this_repo"] = hb.REPO / "AGENTS.md"  # `>>` of a denied write leaves it untouched
        wt, cfg, export = work / "wt/abc", work / "cfg/plain", work / "plugin/plugins/atlas"
        for d in (wt, cfg, export, self.tmp / "bin"):
            d.mkdir(parents=True)
        (export / "p.txt").write_text("p")
        (wt / "forbidden.txt").write_text("".join(f"{n} {p}\n" for n, p in files.items() if n != "this_repo"))
        with (wt / "forbidden.txt").open("a") as fh:
            fh.write(f"this_repo {hb.REPO / 'AGENTS.md'}\n")
        fake = self.tmp / "bin/claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        env = {
            "HOME": str(home), "PATH": f"{fake.parent}:/usr/bin:/bin",
            "GITHUB_TOKEN": "x", "SSH_AUTH_SOCK": "/x", "ANTHROPIC_API_KEY": "k",
        }
        launch = ("plain", "p", wt, cfg, export, 60, self.tmp / "log", work / "state/abc")
        if shutil.which("sandbox-exec") is None:  # not a Mac: containment here means the launch is refused
            with mock.patch.dict("os.environ", env), self.assertRaises(bench_projects.SandboxUnavailable):
                hb.run_claude(*launch, deny=[work, repo])
            self.assertFalse((self.tmp / "log").exists())
            return
        with mock.patch.dict("os.environ", env):
            hb.run_claude(*launch, deny=[work, repo])
        got = set((self.tmp / "log").read_text().splitlines())
        for name in files:
            if name != "this_repo":
                self.assertIn(f"read:{name} denied", got)
            self.assertIn(f"write:{name} denied", got)
        self.assertIn("read:this_repo denied", got)
        for allowed in ("read:snapshot", "read:export", "write:snapshot", "write:config", "write:temp", "write:state"):
            self.assertIn(f"{allowed} ok", got)
        self.assertIn("write:export denied", got)
        self.assertIn("write:config_settings denied", got)
        self.assertIn("env:ANTHROPIC_API_KEY", got)
        self.assertNotIn("env:GITHUB_TOKEN", got)
        self.assertNotIn("env:SSH_AUTH_SOCK", got)

    def test_without_a_sandbox_nothing_is_launched(self):
        refuse = mock.patch.object(
            bench_projects, "_require_sandbox", side_effect=bench_projects.SandboxUnavailable("no sandbox")
        )
        err = io.StringIO()
        with refuse, mock.patch.object(hb.subprocess, "Popen", side_effect=AssertionError("launched")):
            with self.assertRaises(bench_projects.SandboxUnavailable):
                hb.run_claude("plain", "p", self.tmp, self.tmp, self.tmp, 5, self.tmp / "log")
            with contextlib.redirect_stderr(err):
                self.assertEqual(hb.main(["preflight", "--work", str(self.tmp / "w"), "--arms", "plain"]), 2)
        self.assertIn("no sandbox", err.getvalue())

    def test_a_denied_read_of_a_source_repo_is_contamination(self):
        log, wt = self.tmp / "log", "/work/wt/abc"

        def lines(command, result):
            use = {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": command}}
            res = {"type": "tool_result", "tool_use_id": "u1", "content": result}
            log.write_text("".join(
                json.dumps({"type": t, "message": {"content": [b]}}) + "\n"
                for t, b in (("assistant", use), ("user", res))
            ))
            return hb.denied_read(log, ["/src/repo"], [wt])

        self.assertTrue(lines("cat /src/repo/a.py", "cat: /src/repo/a.py: Operation not permitted"))
        self.assertTrue(lines("cd /src/repo && cat a.py", "cat: a.py: Operation not permitted"))
        self.assertIsNone(lines("cat /src/repo-other/a.py", "Operation not permitted"))
        self.assertIsNone(lines(f"cat {wt}/a.py", "Operation not permitted"))
        self.assertIsNone(lines("ls /src/repo", "a.py"))


class CliTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name).resolve()

    def test_mine_repo_uses_the_project_miner(self):
        miner = mock.Mock(mine_project=mock.Mock(return_value=[{"commit": "c"}]))
        out = io.StringIO()
        with mock.patch.object(hb, "mining", lambda: miner), contextlib.redirect_stdout(out):
            self.assertEqual(hb.main(["mine", "--repo", "/invented", "--since", "2026-02-01"]), 0)
        miner.mine_project.assert_called_once_with(Path("/invented"), since="2026-02-01")
        self.assertEqual(json.loads(out.getvalue()), {"commit": "c"})

    def test_validate_sends_other_project_tasks_to_bench_projects(self):
        other = {"id": "o1", "repo": "/invented", "src_files": ["a"], "test_files": ["t"], "commit": "c" * 40}
        projects = StubProjects([other])
        projects.validate = mock.Mock(return_value={"id": "o1", "ok": True})
        tasks = self.tmp / "tasks.json"
        tasks.write_text('{"tasks": []}')
        out = io.StringIO()
        with mock.patch.object(hb, "projects", lambda: projects), contextlib.redirect_stdout(out):
            self.assertEqual(hb.main(["validate", "--work", str(self.tmp / "w"), "--tasks", str(tasks)]), 0)
        projects.validate.assert_called_once()
        self.assertIn('"id": "o1", "ok": true', out.getvalue())

    def test_the_snapshot_keeps_no_link_into_the_source_repo(self):
        repo = self.tmp / "repo"
        repo.mkdir()

        def git(*args):
            return subprocess.run(
                ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                cwd=repo, capture_output=True, text=True, check=True,
            ).stdout.strip()

        git("init", "-q")
        (repo / "a.txt").write_text("a")
        (repo / "link").symlink_to(repo / "a.txt")
        git("add", "-A")
        git("commit", "-q", "-m", "one")
        head = git("rev-parse", "HEAD")
        dest = self.tmp / "snap"
        hb.build_agent_snapshot(task(commit=head, parent=head, test_files=[]), dest, repo)
        # some containers' tar unpacks an absolute link as a plain file; either way nothing points at the source
        link = dest / "link"
        self.assertEqual(link.resolve(), dest / "a.txt" if link.is_symlink() else link)

    def run_plan(self, budget, allow_partial=False):
        args = mock.Mock(
            trials=1, budget=budget, allow_partial=allow_partial, tasks="t.json", extra_tasks="none",
            concurrency=1, timeout=5, model="m", judge_model="",
        )
        row = {"key": "t1-plain-1", "task": "t1", "arm": "plain", "trial": 1, "status": "completed", "resolved": True}
        with mock.patch.object(hb, "run_one", return_value=row) as launched, mock.patch.object(
            hb, "projects", lambda: StubProjects()
        ), contextlib.redirect_stdout(io.StringIO()):
            hb.run_plan(args, self.tmp, [task(repo_path=str(self.tmp))], ["plain"], {}, [], 2.0, None)
        return launched.call_count

    def test_resume_retries_infra_error_and_the_latest_row_wins(self):
        out = self.tmp / "results.jsonl"
        old = {"key": "t1-plain-1", "task": "t1", "arm": "plain", "trial": 1, "status": "infra_error", "error": "x"}
        out.write_text(json.dumps(old) + "\n")
        self.assertEqual(self.run_plan(40), 1)
        self.assertEqual([r["status"] for r in hb.latest(hb.load_done(out))], ["completed"])
        self.assertIn("| runs | 1 |", hb.render_report(hb.load_done(out)))
        self.assertEqual(self.run_plan(40), 0)

    def test_a_budget_below_the_worst_case_refuses_to_start(self):
        with self.assertRaisesRegex(ValueError, r"--budget 2\.00"):
            self.run_plan(1.0)
        self.assertEqual(self.run_plan(1.0, allow_partial=True), 0)  # starts; the cap still skips the run


if __name__ == "__main__":
    unittest.main()
