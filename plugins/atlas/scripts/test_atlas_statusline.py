import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_statusline as sl  # noqa: E402

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def jload(path):
    with open(path) as f:
        return json.load(f)


def full_fixture(rate_limits=True):
    d = {
        "model": {"display_name": "Claude Opus 5.5", "id": "claude-opus-5-5-20260101"},
        "workspace": {"current_dir": "/work/proj"},
        "effort": {"level": "high"},
        "cost": {
            "total_cost_usd": 10.26,
            "total_duration_ms": 134000,
            "total_lines_added": 12,
            "total_lines_removed": 3,
        },
        "context_window": {
            "context_window_size": 1_000_000,
            "total_input_tokens": 300000,
            "total_output_tokens": 91700,
            "current_usage": {
                "input_tokens": 3,
                "output_tokens": 10,
                "cache_creation_input_tokens": 10000,
                "cache_read_input_tokens": 500000,
            },
        },
    }
    if rate_limits:
        now = time.time()
        d["rate_limits"] = {
            "five_hour": {"used_percentage": 62, "resets_at": now + 4 * 3600 + 40 * 60},
            "seven_day": {
                "used_percentage": 30,
                "resets_at": now + 6 * 86400 + 15 * 3600,
            },
        }
    return d


class StatuslineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(
            os.environ, {"ATLAS_STATUSLINE_CONFIG": os.path.join(self.tmp, "none.json")}
        )
        env.start()
        self.addCleanup(env.stop)
        w = mock.patch("shutil.which", return_value=None)
        w.start()
        self.addCleanup(w.stop)

    def run_main(self, argv, stdin=""):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(sl.main(argv, io.StringIO(stdin)), 0)
        return out.getvalue()

    def rows(self, data, width=120):
        raw = self.run_main(
            ["--width", str(width), "--home", self.tmp],
            json.dumps(data) if data is not None else "",
        )
        return [ANSI.sub("", r) for r in raw.split("\n") if r != ""]

    def test_full_fixture(self):
        text = "\n".join(self.rows(full_fixture()))
        for want in (
            "proj",
            "Claude Opus 5.5",
            "high",
            "ctx",
            "51%",
            "5h",
            "7d",
            "session",
            "plan",
            "anthropic",
            "cache",
            "2m14s",
            "+12/-3 lines",
        ):
            self.assertIn(want, text)

    def test_rule_column_aligned(self):
        cols = {sl.vw(r.split("│")[0]) for r in self.rows(full_fixture()) if "│" in r}
        self.assertEqual(len(cols), 1)
        self.assertEqual(sum("│" in r for r in self.rows(full_fixture())), 3)

    def test_api_key_user(self):
        rows = self.rows(full_fixture(rate_limits=False))
        text = "\n".join(rows)
        self.assertIn("$10.26", text)
        self.assertNotIn("plan", text)
        for label in ("5h", "7d"):
            self.assertTrue(any(label in r and "--%" in r for r in rows), label)

    def test_empty_and_invalid_stdin(self):
        for stdin in ("", "not json", "[1]"):
            raw = self.run_main(["--width", "120", "--home", self.tmp], stdin)
            text = ANSI.sub("", raw)
            self.assertIn("ready", text)
            self.assertIn("--%", text)

    def test_narrow_drops_right_column(self):
        rows = self.rows(full_fixture(), width=70)
        self.assertFalse(any("│" in r for r in rows))
        self.assertTrue(any("ctx" in r for r in rows))

    def test_install_uninstall_round_trip(self):
        settings = os.path.join(self.tmp, "sub", "settings.json")
        os.makedirs(os.path.dirname(settings))
        old = {"type": "command", "command": "echo old"}
        with open(settings, "w") as f:
            json.dump({"statusLine": old, "theme": "dark"}, f)
        args = ["--settings", settings, "--home", self.tmp]
        self.assertIn("installed", self.run_main(["install"] + args))
        cfg = jload(settings)
        self.assertIn("atlas_statusline_launch.py", cfg["statusLine"]["command"])
        self.assertEqual(cfg["theme"], "dark")
        # second install must keep the first saved value
        self.run_main(["install"] + args)
        prev = os.path.join(self.tmp, ".atlas", "statusline.previous.json")
        self.assertEqual(jload(prev)["statusLine"], old)
        self.assertIn("uninstalled", self.run_main(["uninstall"] + args))
        self.assertEqual(
            jload(settings), {"statusLine": old, "theme": "dark"}
        )
        self.assertFalse(os.path.exists(prev))

    def test_uninstall_without_previous_removes_key(self):
        settings = os.path.join(self.tmp, "settings.json")
        args = ["--settings", settings, "--home", self.tmp]
        self.run_main(["install"] + args)
        self.run_main(["uninstall"] + args)
        self.assertNotIn("statusLine", jload(settings))

    def project(self, wanted, shown, age_ms=1000, raw=None, starved=None):
        proj = os.path.join(self.tmp, "proj")
        run = os.path.join(proj, ".atlas", ".run")
        os.makedirs(run, exist_ok=True)
        with open(os.path.join(run, "hud-state.json"), "w") as f:
            if raw is not None:
                f.write(raw)
            else:
                json.dump(
                    {
                        "ts": time.time() * 1000 - age_ms,
                        "maxRows": 2,
                        "wanted": wanted,
                        "shown": shown,
                        "fullscreen": True,
                        **({} if starved is None else {"starved": starved}),
                    },
                    f,
                )
        d = full_fixture()
        d["workspace"] = {"current_dir": proj}
        return d

    def test_starved_and_fresh_prints_one_row_with_ctx(self):
        rows = self.rows(self.project(8, 2))
        self.assertEqual(len(rows), 1, rows)
        self.assertIn("proj", rows[0])
        self.assertIn("Claude Opus 5.5", rows[0])
        self.assertRegex(rows[0], r"\u00b7 ctx 51%")

    def test_published_starved_flag_wins_over_shown_vs_wanted(self):
        # the loop: line compact -> HUD fits (shown == wanted) but the mod says starved at full height
        self.assertEqual(len(self.rows(self.project(8, 8, starved=True))), 1)
        self.assertGreater(len(self.rows(self.project(8, 0, starved=False))), 3)

    def test_render_writes_statusline_rows_file(self):
        data = self.project(8, 8, starved=False)
        self.rows(data)
        path = os.path.join(self.tmp, "proj", ".atlas", ".run", "statusline-rows.json")
        doc = jload(path)
        full = doc["fullRows"]
        self.assertGreater(full, 3)
        self.assertEqual(doc["rows"], full)
        self.assertLess(abs(time.time() * 1000 - doc["ts"]), 5000)
        self.assertFalse(os.path.exists(path + ".tmp"))
        self.project(8, 8, starved=True)
        self.assertEqual(len(self.rows(data)), 1)
        doc = jload(path)
        self.assertEqual((doc["rows"], doc["fullRows"]), (1, full))

    def test_git_repo_binds_before_ancestor_stray_atlas(self):
        # repo with .git and (once the hooks create it) its own .atlas/.run, under a parent with a stray .atlas
        stray = os.path.join(self.tmp, "stray")
        repo = os.path.join(stray, "repo")
        os.makedirs(os.path.join(stray, ".atlas", ".run"))
        os.makedirs(os.path.join(repo, ".git"))
        stray_rows = os.path.join(stray, ".atlas", ".run", "statusline-rows.json")
        sl.write_rows(repo, 3, 9)  # repo has no .atlas yet: must not leak into the ancestor's
        self.assertFalse(os.path.exists(stray_rows))
        os.makedirs(os.path.join(repo, ".atlas", ".run"))
        with open(os.path.join(repo, ".atlas", ".run", "hud-state.json"), "w") as f:
            json.dump({"ts": int(time.time() * 1000), "wanted": 8, "shown": 0, "starved": True}, f)
        self.assertTrue(sl.hud_starved(repo))
        sl.write_rows(repo, 3, 9)
        self.assertTrue(os.path.exists(os.path.join(repo, ".atlas", ".run", "statusline-rows.json")))
        self.assertFalse(os.path.exists(stray_rows))

    def test_no_atlas_dir_writes_nothing(self):
        self.rows(full_fixture())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".atlas")))

    def test_compact_row_clipped_to_width(self):
        for width in (40, 60, 120):
            rows = self.rows(self.project(8, 0), width=width)
            self.assertEqual(len(rows), 1, (width, rows))
            self.assertLess(sl.vw(rows[0]), width)

    def test_not_starved_prints_full_grid(self):
        rows = self.rows(self.project(8, 8))
        self.assertGreater(len(rows), 3, rows)
        self.assertFalse(any("\u00b7 ctx" in r for r in rows), rows)

    def test_stale_state_prints_full_grid(self):
        self.assertGreater(len(self.rows(self.project(8, 0, age_ms=16000))), 3)

    def test_malformed_or_missing_state_prints_full_grid(self):
        self.assertGreater(len(self.rows(self.project(8, 0, raw="{not json"))), 3)
        self.assertGreater(len(self.rows(self.project(8, 0, raw='{"ts": 1}'))), 3)
        self.assertGreater(len(self.rows(full_fixture())), 3)

    def test_install_writes_no_refresh_interval_and_keeps_user_keys(self):
        settings = os.path.join(self.tmp, "settings.json")
        with open(settings, "w") as f:
            json.dump({"statusLine": {"type": "command", "command": "x", "padding": 3, "refreshInterval": 60}}, f)
        self.run_main(["install", "--settings", settings, "--home", self.tmp])
        sl_cfg = jload(settings)["statusLine"]
        self.assertNotIn("refreshInterval", sl_cfg)
        self.assertEqual(sl_cfg["padding"], 3)
        self.assertIn("atlas_statusline_launch.py", sl_cfg["command"])


    def test_uninstall_message_names_what_happened(self):
        settings = os.path.join(self.tmp, "settings.json")
        args = ["--settings", settings, "--home", self.tmp]
        with open(settings, "w") as f:
            json.dump({"statusLine": {"type": "command", "command": "mine"}}, f)
        self.run_main(["install"] + args)
        self.assertIn("restored previous statusLine", self.run_main(["uninstall"] + args))
        self.assertEqual(jload(settings)["statusLine"]["command"], "mine")
        self.assertIn("removed statusLine", self.run_main(["uninstall"] + args))


class PureHelperTests(unittest.TestCase):
    def test_cell_widths(self):
        self.assertEqual((sl.cw("a"), sl.cw("日"), sl.cw("\u200b"), sl.cw("\u0301")), (1, 2, 0, 0))
        self.assertEqual(sl.vw("\x1b[31m日本a\x1b[0m"), 5)

    def test_cost_formatting_boundaries(self):
        self.assertEqual(
            [sl.fmt_cost(c) for c in (0, 0.001, 0.0099, 0.01, 1.234, 99.999, 100, 123.9)],
            ["$0.00", "<$0.01", "<$0.01", "$0.01", "$1.23", "$100.00", "$100", "$123"],
        )

    def test_percent_color_thresholds(self):
        self.assertEqual([sl.pct_color(p) for p in (0, 50, 51, 75, 76, 100)],
                         [sl.GREEN, sl.GREEN, sl.YELLOW, sl.YELLOW, sl.RED, sl.RED])

    def test_context_color_thresholds(self):
        self.assertEqual([sl.ctx_color(p) for p in (0, 60, 61, 85, 86, 100)],
                         [sl.GREEN, sl.GREEN, sl.YELLOW, sl.YELLOW, sl.RED, sl.RED])

    def test_heat_color_interpolates_between_adjacent_stops(self):
        def rgb(esc):
            return tuple(int(v) for v in re.findall(r"\d+", esc)[-3:])

        self.assertEqual(rgb(sl.heat_color(0.0)), sl.HEAT[0])
        # f=0.5 sits at x=1.5: halfway between stops 1 and 2
        a, b = sl.HEAT[1], sl.HEAT[2]
        want = tuple(round(a[k] + (b[k] - a[k]) * 0.5) for k in range(3))
        self.assertEqual(rgb(sl.heat_color(0.5)), want)
        self.assertEqual(rgb(sl.heat_color(5.0)), rgb(sl.heat_color(0.9999)))
        self.assertEqual(rgb(sl.heat_color(-1)), sl.HEAT[0])


class TermWidth(unittest.TestCase):
    def _env(self):
        return mock.patch.dict(os.environ, {}, clear=False)

    def test_arg_wins(self):
        self.assertEqual(sl.term_width(77), 77)

    def test_columns_env(self):
        with mock.patch.dict(os.environ, {"COLUMNS": "91"}):
            self.assertEqual(sl.term_width(None), 91)

    def test_stderr_fallback_when_columns_unset(self):
        env = {k: v for k, v in os.environ.items() if k != "COLUMNS"}
        calls = []

        def gts(fd):
            calls.append(fd)
            return os.terminal_size((80, 24))

        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(os, "get_terminal_size", gts):
            self.assertEqual(sl.term_width(None), 80)
        self.assertEqual(calls, [2])

    def test_dev_tty_fallback_when_stderr_not_a_tty(self):
        env = {k: v for k, v in os.environ.items() if k != "COLUMNS"}
        opened, closed = [], []

        def gts(fd):
            if fd == 2:
                raise OSError("not a tty")
            return os.terminal_size((66, 24))

        def fake_open(path, flags, *a, **k):
            opened.append((path, flags))
            return 99

        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(os, "get_terminal_size", gts), \
                mock.patch.object(os, "open", fake_open), \
                mock.patch.object(os, "close", closed.append):
            self.assertEqual(sl.term_width(None), 66)
        self.assertEqual(opened, [("/dev/tty", os.O_RDONLY)])
        self.assertEqual(closed, [99])

    def test_default_120_when_nothing_answers(self):
        env = {k: v for k, v in os.environ.items() if k != "COLUMNS"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(os, "get_terminal_size", side_effect=OSError), \
                mock.patch.object(os, "open", side_effect=OSError):
            self.assertEqual(sl.term_width(None), 120)


class FallowOffRenderPath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.bindir = os.path.join(self.tmp, "bin")
        os.makedirs(self.bindir)
        stub = os.path.join(self.bindir, "fallow")
        with open(stub, "w") as f:
            f.write('#!/bin/sh\nsleep 2\necho "fallow impact: 3 findings"\n')
        os.chmod(stub, 0o700)
        patcher = mock.patch.dict(os.environ, {"PATH": self.bindir + os.pathsep + os.environ["PATH"]})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.a = os.path.join(self.tmp, "a")
        self.b = os.path.join(self.tmp, "b")
        os.makedirs(self.a)
        os.makedirs(self.b)

    def test_cold_cwds_never_block_and_segment_appears_after_refresh(self):
        for cwd in (self.a, self.b):
            t = time.time()
            self.assertEqual(sl.fallow_line(cwd, self.home), "")
            self.assertLess(time.time() - t, 1.0)
        deadline = time.time() + 15
        got = {}
        while time.time() < deadline and len(got) < 2:
            for cwd in (self.a, self.b):
                line = sl.fallow_line(cwd, self.home)
                if line:
                    got[cwd] = line
            time.sleep(0.2)
        self.assertEqual(got, {self.a: "fallow impact: 3 findings", self.b: "fallow impact: 3 findings"})

    def test_refresh_fallow_cli_writes_per_cwd_cache(self):
        sl.main(["--refresh-fallow", self.a, "--home", self.home])
        self.assertEqual(sl.fallow_line(self.a, self.home), "fallow impact: 3 findings")


class FullscreenCompactTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for k, v in (("ATLAS_STATUSLINE_CONFIG", os.path.join(self.tmp, "none.json")),):
            p = mock.patch.dict(os.environ, {k: v})
            p.start()
            self.addCleanup(p.stop)
        for k in ("CLAUDE_CODE_NO_FLICKER", "CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN"):
            os.environ.pop(k, None)
        w = mock.patch("shutil.which", return_value=None)
        w.start()
        self.addCleanup(w.stop)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".git"))
        os.makedirs(os.path.join(self.proj, ".atlas", ".run"))
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, ".claude"))

    def tui(self, val):
        with open(os.path.join(self.home, ".claude", "settings.json"), "w") as f:
            json.dump({"tui": val}, f)

    def rows(self):
        d = full_fixture()
        d["workspace"] = {"current_dir": self.proj}
        with mock.patch("atlas_status_segment.subprocess.Popen"):
            return sl.render(d, 160, self.home)

    def test_fullscreen_prints_two_colored_rows_header_first(self):
        self.tui("fullscreen")
        rows = self.rows()
        self.assertEqual(len(rows), 2, rows)
        self.assertIn("proj", ANSI.sub("", rows[0]))
        self.assertTrue(ANSI.sub("", rows[1]).startswith("atlas  "))
        self.assertIn("gates", rows[1])
        self.assertIn("\x1b[", rows[0] + rows[1])

    def test_default_renderer_output_unchanged(self):
        self.tui("default")
        self.assertGreater(len(self.rows()), 3)

    def test_env_no_flicker_forces_fullscreen(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_NO_FLICKER": "1"}):
            self.assertEqual(len(self.rows()), 2)


if __name__ == "__main__":
    unittest.main()


class SaveIsAtomic(unittest.TestCase):
    def test_failed_replace_keeps_old_file_and_leaves_no_temp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "settings.json")
        with open(path, "w") as f:
            f.write('{"old": true}')
        os.chmod(path, 0o640)
        with mock.patch.object(sl.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                sl._save(path, {"new": True})
        with open(path) as f:
            self.assertEqual(f.read(), '{"old": true}')
        self.assertEqual(os.listdir(tmp), ["settings.json"])

    def test_save_preserves_existing_mode(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "settings.json")
        with open(path, "w") as f:
            f.write("{}")
        os.chmod(path, 0o640)
        sl._save(path, {"a": 1})
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o640)
        self.assertEqual(sl._load(path), {"a": 1})
        self.assertEqual(os.listdir(tmp), ["settings.json"])


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = os.path.join(self.tmp, "claude")
        self.plugins = os.path.join(self.cfg, "plugins")
        os.makedirs(self.plugins)
        self.launcher = sl.write_launcher(os.path.join(self.tmp, "ah"))

    def script(self, root, text='import sys; print("ran", sys.stdin.read().strip())\n'):
        p = os.path.join(root, "scripts", "atlas_statusline.py")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        return root

    def run_l(self, stdin="hi"):
        import subprocess

        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.cfg)
        r = subprocess.run([sys.executable, self.launcher], input=stdin, capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0)
        return r.stdout

    def test_write_launcher_idempotent_and_mode(self):
        before = os.stat(self.launcher).st_mtime_ns
        self.assertEqual(sl.write_launcher(os.path.join(self.tmp, "ah")), self.launcher)
        self.assertEqual(os.stat(self.launcher).st_mtime_ns, before)
        self.assertEqual(os.stat(self.launcher).st_mode & 0o777, 0o644)

    def test_picks_newest_installed_version(self):
        old = self.script(os.path.join(self.tmp, "v1"), 'print("old")\n')
        new = self.script(os.path.join(self.tmp, "v2"), 'print("new")\n')
        with open(os.path.join(self.plugins, "installed_plugins.json"), "w") as f:
            json.dump({"plugins": {"atlas@tt": [{"version": "1.9.0", "installPath": old}, {"version": "1.10.0", "installPath": new}],
                                   "other@tt": [{"version": "99.0.0", "installPath": old}]}}, f)
        self.assertEqual(self.run_l().strip(), "new")

    def test_falls_back_to_cache_glob(self):
        for v in ("2.0.0", "10.0.0"):
            self.script(os.path.join(self.plugins, "cache", "mk", "atlas", v), 'print("%s")\n' % v)
        self.assertEqual(self.run_l().strip(), "10.0.0")

    def test_prints_nothing_when_nothing_installed(self):
        self.assertEqual(self.run_l(), "")

    def test_passes_stdin_through(self):
        root = self.script(os.path.join(self.tmp, "v1"))
        with open(os.path.join(self.plugins, "installed_plugins.json"), "w") as f:
            json.dump({"plugins": {"atlas@tt": [{"version": "1.0.0", "installPath": root}]}}, f)
        self.assertEqual(self.run_l("payload").strip(), "ran payload")