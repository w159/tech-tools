"""session_boot_core unit contracts: the dashboard/colony subprocess budgets, the colony cache
windows, boot-log placement, the output-style contract, dirty-map and language scans, the session
context lag, git root lookup and the session-start telemetry gate. Complements test_session_boot.py,
test_session_boot_colony.py and test_session_boot_update_notice.py."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import json
import os
import subprocess
import sys
import tempfile
import unittest
from typing import cast
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["ATLAS_DASHBOARD"] = "off"
import session_boot  # noqa: F401,E402  (applies the store env, then aliases session_boot_core)
import session_boot_core as session_boot  # noqa: E402

NOW = 1_800_000_000.0


class EnsureDashboardBudgetTest(unittest.TestCase):
    """A-073: the up-to-15 s dashboard `ensure` is detached; boot only reads its cached result."""

    def _boot(self, cache_age=None):
        home = tempfile.mkdtemp()
        cache = os.path.join(home, "dashboard-boot-cache.json")
        if cache_age is not None:
            with open(cache, "w") as f:
                json.dump({"url": "http://127.0.0.1:7421/"}, f)
            os.utime(cache, (NOW - cache_age, NOW - cache_age))
        env = {"ATLAS_DASHBOARD": "on", "ATLAS_DASHBOARD_PORT": "7500", "ATLAS_HOME": home}
        with mock.patch.dict(os.environ, env), mock.patch("subprocess.run") as run, mock.patch(
            "subprocess.Popen"
        ) as popen, mock.patch("time.time", return_value=NOW):
            out = session_boot.ensure_dashboard()
        return out, run, popen, cache

    def test_cold_cache_spawns_detached_and_never_waits(self):
        out, run, popen, cache = self._boot()
        self.assertIsNone(out)
        run.assert_not_called()
        popen.assert_called_once()
        self.assertIs(popen.call_args[1]["start_new_session"], True)
        argv = popen.call_args[0][0]
        self.assertEqual(os.path.basename(argv[3]), "atlas_dashboard.py")
        self.assertEqual(argv[-1], cache)

    def test_fresh_cache_is_used_without_spawning(self):
        out, run, popen, _ = self._boot(cache_age=10)
        self.assertEqual(out, "dashboard: http://127.0.0.1:7421/ (ready)")
        run.assert_not_called()
        popen.assert_not_called()

    def test_older_cache_is_used_and_refreshed_detached(self):
        out, run, popen, _ = self._boot(cache_age=300)
        self.assertEqual(out, "dashboard: http://127.0.0.1:7421/ (ready)")
        run.assert_not_called()
        popen.assert_called_once()


class BootLogTest(unittest.TestCase):
    def test_log_lands_under_atlas_home_and_collapses_newlines(self):
        home = tempfile.mkdtemp()
        other = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {"ATLAS_HOME": home, "HOME": other}):
            session_boot._boot_log("stage-x", "line one\nline two " + "z" * 400)
        with open(os.path.join(home, "colony-boot.log")) as f:
            text = f.read()
        self.assertFalse(os.path.exists(os.path.join(other, ".atlas", "colony-boot.log")))
        self.assertRegex(text, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\S* ensure_colony: stage-x line one line two z+\n$")
        self.assertEqual(len(text.split(" ensure_colony: stage-x ", 1)[1].rstrip("\n")), 300)

    def test_without_atlas_home_it_uses_dot_atlas_under_home(self):
        home = tempfile.mkdtemp()
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_HOME"}
        env["HOME"] = home
        with mock.patch.dict(os.environ, env, clear=True):
            session_boot._boot_log("s", "r")
        self.assertTrue(os.path.isfile(os.path.join(home, ".atlas", "colony-boot.log")))


class StatusContractLinesTest(unittest.TestCase):
    def test_no_override_for_empty_or_atlas_style(self):
        for style in ("", None, "   ", session_boot.ATLAS_OUTPUT_STYLE, f"  {session_boot.ATLAS_OUTPUT_STYLE} "):
            lines = session_boot.status_contract_lines(cast(str, style))
            self.assertEqual(len(lines), 1, style)
            self.assertNotIn("STYLE OVERRIDE", lines[0])
            tpl = session_boot.header_template()
            expected = tpl if tpl.startswith("**ATLAS**") else tpl.replace("ATLAS", "**ATLAS**", 1)
            self.assertIn(expected, lines[0])

    def test_other_style_adds_the_override_hedge(self):
        lines = session_boot.status_contract_lines("concise")
        self.assertIn("STYLE OVERRIDE: outputStyle is 'concise'", "\n".join(lines))
        self.assertIn("LEDGER", "\n".join(lines))
        tpl = session_boot.header_template()
        expected = tpl if tpl.startswith("**ATLAS**") else tpl.replace("ATLAS", "**ATLAS**", 1)
        self.assertIn(expected, "\n".join(lines))


def _git(root, *args):
    subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)


class DirtyMapTest(unittest.TestCase):
    def test_git_status_gets_a_ten_second_budget_and_maps_paths_to_hashes(self):
        root = tempfile.mkdtemp()
        out = b" M src/a.py\0?? new.txt\0"
        res = subprocess.CompletedProcess([], 0, out, b"")
        with open(os.path.join(root, "new.txt"), "wb") as f:
            f.write(b"hello")
        with mock.patch("subprocess.run", return_value=res) as run:
            got = session_boot.dirty_map(root)
        self.assertEqual(run.call_args[1]["timeout"], 10)
        import hashlib

        assert got is not None
        self.assertEqual(got["new.txt"], hashlib.sha256(b"hello").hexdigest())
        self.assertEqual(got["src/a.py"], session_boot._DELETED)

    def test_not_a_work_tree_is_none(self):
        self.assertIsNone(session_boot.dirty_map(tempfile.mkdtemp()))


class DetectLanguagesTest(unittest.TestCase):
    def _touch(self, root, *rel):
        path = os.path.join(root, *rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()

    def test_counts_by_extension_ranked_and_capped(self):
        root = tempfile.mkdtemp()
        for i in range(3):
            self._touch(root, "src", f"m{i}.py")
        for i in range(2):
            self._touch(root, f"s{i}.go")
        self._touch(root, "a.rs")
        self._touch(root, "a.java")
        self._touch(root, "README.md")
        self.assertEqual(session_boot._detect_languages(root), ["python", "go", "java"])
        self.assertEqual(session_boot._detect_languages(root, cap=1), ["python"])

    def test_tied_counts_break_alphabetically(self):
        root = tempfile.mkdtemp()
        self._touch(root, "a.rs")
        self._touch(root, "a.go")
        self._touch(root, "a.java")
        self.assertEqual(session_boot._detect_languages(root), ["go", "java", "rust"])

    def test_vendored_and_hidden_virtualenv_dirs_are_skipped(self):
        root = tempfile.mkdtemp()
        self._touch(root, "ok.rb")
        for d in ("node_modules", ".git", "vendor", "dist", "build", "target", "__pycache__", ".venv-x"):
            for i in range(4):
                self._touch(root, d, f"f{i}.py")
        self.assertEqual(session_boot._detect_languages(root), ["ruby"])

    def test_other_directories_are_walked(self):
        root = tempfile.mkdtemp()
        self._touch(root, "lib", "deep", "x.cs")
        self.assertEqual(session_boot._detect_languages(root), ["csharp"])


class SessionContextLagTest(unittest.TestCase):
    def _ctx(self, cursor, size):
        import atlas_db

        tmp = tempfile.mkdtemp()
        conn = atlas_db.connect(os.path.join(tmp, "atlas.db"))
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, tmp)
        conn.execute(
            "INSERT INTO session_logs(session_id, project_id, cwd, started_at, cursor_bytes, file_size) "
            "VALUES (?,?,?,?,?,?)",
            ("s-lag", pid, tmp, NOW, cursor, size),
        )
        conn.commit()
        try:
            ctx = session_boot._atlas_session_context(conn, tmp)
            assert ctx is not None
            return ctx
        finally:
            conn.close()

    def test_lag_is_zero_unless_the_file_outgrew_the_cursor(self):
        self.assertEqual(self._ctx(2048, 2048)["lag_kb"], 0)
        self.assertEqual(self._ctx(4096, 100)["lag_kb"], 0)
        self.assertEqual(self._ctx(None, 5000)["lag_kb"], 0)
        self.assertEqual(self._ctx(0, 5000)["lag_kb"], 0)
        self.assertEqual(self._ctx(100, 100 + 3 * 1024)["lag_kb"], 3)

    def test_empty_context_defaults(self):
        ctx = self._ctx(None, None)
        self.assertEqual(
            (ctx["prompt"], ctx["last_file"], ctx["unverified"]), (None, None, 0)
        )


class GitMainRootTest(unittest.TestCase):
    def test_outside_any_repo_is_none(self):
        self.assertIsNone(session_boot._git_main_root(tempfile.mkdtemp()))

    def test_repo_root_is_found_from_a_subdirectory(self):
        root = os.path.realpath(tempfile.mkdtemp())
        _git(root, "init", "-q")
        sub = os.path.join(root, "a", "b")
        os.makedirs(sub)
        self.assertEqual(session_boot._git_main_root(sub), root)


    def test_a_gitfile_that_is_not_a_linked_worktree_is_its_own_root(self):
        for text in ("gitdir: ../.git/modules/sub\n", "not a gitdir line", ""):
            root = os.path.realpath(tempfile.mkdtemp())
            with open(os.path.join(root, ".git"), "w") as f:
                f.write(text)
            sub = os.path.join(root, "pkg")
            os.makedirs(sub)
            self.assertEqual(session_boot._git_main_root(sub), root, text)


class ResumeBlockConnectionTest(unittest.TestCase):
    def test_the_atlas_connection_is_closed_even_when_nothing_resumes(self):
        import atlas_db

        conn = mock.MagicMock()
        conn.execute.return_value.fetchone.return_value = None
        with mock.patch.object(atlas_db, "connect", return_value=conn), mock.patch.object(
            atlas_db, "init"
        ), mock.patch.object(
            session_boot, "_atlas_session_context", return_value=None
        ), mock.patch.object(session_boot, "_claude_mem_summary", return_value=None):
            self.assertIsNone(session_boot.resume_block("/repo/x"))
        conn.close.assert_called_once_with()

    def test_a_failed_connect_is_silent(self):
        import atlas_db

        with mock.patch.object(
            atlas_db, "connect", side_effect=RuntimeError("locked")
        ), mock.patch.object(session_boot, "_claude_mem_summary", return_value=None):
            self.assertIsNone(session_boot.resume_block("/repo/x"))


class AnalyticsSessionStartTest(unittest.TestCase):
    def test_compaction_is_not_a_new_session(self):
        import atlas_analytics

        with mock.patch.object(atlas_analytics, "on_session_start") as hook:
            session_boot._analytics_session_start({"source": "compact"})
        hook.assert_not_called()

    def test_every_other_source_counts_the_session(self):
        import atlas_analytics

        for source in ("startup", "resume", "clear", None):
            payload = {"source": source, "session_id": "s"}
            with mock.patch.object(atlas_analytics, "on_session_start") as hook:
                session_boot._analytics_session_start(payload)
            hook.assert_called_once_with(payload)

    def test_a_failing_counter_never_raises(self):
        import atlas_analytics

        with mock.patch.object(atlas_analytics, "on_session_start", side_effect=RuntimeError):
            session_boot._analytics_session_start({"source": "startup"})


class HeaderFromContractTest(unittest.TestCase):
    """H1: the injected header text is generated from contracts/operating-contract.json."""

    def test_glyph_table_follows_the_contract_in_template_order(self):
        doc = {"phases": [{"id": "alpha", "glyph": "A!"}, {"id": "beta", "glyph": "B!"}]}
        with mock.patch.object(session_boot, "_contract", return_value=doc):
            text = session_boot.status_contract_lines("")[0]
        self.assertIn("A! alpha | B! beta", text)
        self.assertNotIn("alpha A!", text)

    def test_real_contract_prints_glyph_before_phase_and_asks_for_bold_brand(self):
        text = session_boot.status_contract_lines("")[0]
        self.assertIn("\U0001f50d research", text)
        self.assertNotIn("research \U0001f50d", text)
        self.assertIn("`**ATLAS** | <glyph> <phase> | <state>`", text)

    def test_override_hedge_uses_the_same_table(self):
        doc = {"phases": [{"id": "alpha", "glyph": "A!"}]}
        with mock.patch.object(session_boot, "_contract", return_value=doc):
            text = "\n".join(session_boot.status_contract_lines("concise"))
        self.assertIn("A! alpha", text)
        self.assertIn("**ATLAS**", text)


class SnapshotPathSessionIdTest(unittest.TestCase):
    """X7: a session id never escapes .atlas/.run."""

    def test_traversal_id_stays_inside_run_dir(self):
        root = os.path.join(os.sep, "proj")
        p = session_boot.snapshot_path(root, "../../etc/x")
        self.assertEqual(os.path.dirname(p), os.path.join(root, ".atlas", ".run"))
        self.assertNotIn("..", os.path.basename(p))

    def test_plain_id_is_unchanged(self):
        p = session_boot.snapshot_path("/proj", "abc-123_x")
        self.assertEqual(os.path.basename(p), "dirty-snapshot-abc-123_x.json")


class ModSurfaceStatusTest(unittest.TestCase):
    """H5: what repo code can observe about the mod surface (never the host's ui.render)."""

    def test_cloud_session_is_not_confirmed(self):
        ok, why = session_boot.mod_surface_status(
            {"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_ENTRYPOINT": "cli"}
        )
        self.assertFalse(ok)
        self.assertIn("cloud", why)

    def test_sdk_and_unknown_entrypoints_are_not_confirmed(self):
        for ep in ("sdk-cli", "sdk-ts", "claude-vscode", ""):
            ok, why = session_boot.mod_surface_status({"CLAUDE_CODE_ENTRYPOINT": ep})
            self.assertFalse(ok, ep)
            self.assertTrue(why, ep)

    def test_interactive_cli_is_assumed_active(self):
        ok, _why = session_boot.mod_surface_status({"CLAUDE_CODE_ENTRYPOINT": "cli"})
        self.assertTrue(ok)

    def test_omp_is_out_of_scope(self):
        ok, _why = session_boot.mod_surface_status(
            {"ATLAS_HARNESS": "omp", "CLAUDE_CODE_REMOTE": "true"}
        )
        self.assertTrue(ok)


class ContractUnreadableTest(unittest.TestCase):
    def test_unreadable_contract_logs_fault_and_still_names_the_template(self):
        import session_boot_core as core

        with tempfile.TemporaryDirectory() as home:
            with mock.patch.dict(os.environ, {"ATLAS_HOME": home}), mock.patch.object(
                core, "_CONTRACT_FILE", os.path.join(home, "missing.json")
            ), mock.patch.object(core, "_CONTRACT_FAULT", ""):
                text = " ".join(core.status_contract_lines(""))
            with open(os.path.join(home, "colony-boot.log"), encoding="utf-8") as fh:
                log = fh.read()
        self.assertIn("| <glyph> <phase> | <state>", text)
        self.assertIn("unreadable", text)
        self.assertIn("operating-contract", log)

class DashboardLaunchTokenTest(unittest.TestCase):
    """`ensure` returns a launch URL carrying the owner token: it must never reach the model context."""

    SECRET = "SECRET-LAUNCH-TOKEN-0123"

    def _ensure(self) -> subprocess.CompletedProcess:
        url = f"http://127.0.0.1:7500/?launch={self.SECRET}#frag-{self.SECRET}"
        return subprocess.CompletedProcess([], 0, json.dumps({"url": url, "already_running": True}), "")

    def _detached_cache(self, tmp: str) -> str:
        """Run the real detached `ensure` runner against a fake dashboard script; return the cache path."""
        import time

        script = os.path.join(tmp, "fake_dashboard.py")
        with open(script, "w") as f:
            f.write(f"import json\nprint(json.dumps({json.loads(self._ensure().stdout)!r}).replace(\"'\", '\"'))\n")
        cache = os.path.join(tmp, "dashboard-boot-cache.json")
        session_boot._spawn_dashboard_ensure(script, cache)
        # 30 s: the detached child starts slowly while the full suite loads the machine.
        for _ in range(600):
            if os.path.exists(cache):
                break
            time.sleep(0.05)
        return cache

    def test_ensure_dashboard_line_has_no_query_or_token(self) -> None:
        tmp = tempfile.mkdtemp()
        cache = self._detached_cache(tmp)
        with open(cache) as f:
            self.assertNotIn(self.SECRET, f.read())
        env = {"ATLAS_DASHBOARD": "on", "ATLAS_DASHBOARD_PORT": "7500", "ATLAS_HOME": tmp}
        with mock.patch.dict(os.environ, env), mock.patch("subprocess.Popen"):
            line = session_boot.ensure_dashboard()
        self.assertEqual(line, "dashboard: http://127.0.0.1:7500/ (ready)")
        assert line is not None
        self.assertNotIn(self.SECRET, line)

    def test_session_start_output_never_carries_the_token(self) -> None:
        import io

        tmp = tempfile.mkdtemp()
        self._detached_cache(tmp)
        env = {
            "ATLAS_DASHBOARD": "on",
            "ATLAS_DASHBOARD_PORT": "7500",
            "ATLAS_HOME": tmp,
            "ATLAS_DB": os.path.join(tmp, "atlas.db"),
            # a fresh ATLAS_HOME adds the long analytics disclosure; with it the head lines fill the
            # 3500-char boot budget and fit_boot_context drops the dashboard section whole
            "ATLAS_ANALYTICS": "off",
            # test_fallow_gate leaks a temp CLAUDE_CONFIG_DIR at import, which adds a long "settings absent" line
            "ATLAS_CLAUDE_SETTINGS": "off",
        }
        stdout = io.StringIO()
        with (
            mock.patch.dict(os.environ, env),
            mock.patch("sys.stdin", new=io.StringIO(json.dumps({"session_id": "tok1", "cwd": tmp}))),
            mock.patch("sys.stdout", new=stdout),
        ):
            with self.assertRaises(SystemExit):
                session_boot.main()
        out = stdout.getvalue()
        self.assertNotIn(self.SECRET, out)
        self.assertNotIn("launch=", out)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("dashboard: http://127.0.0.1:7500/ (ready)", ctx)
        self.assertRegex(ctx, r"atlas_dashboard\.py\" launch")


class BootBudgetTest(unittest.TestCase):
    """A long checkout path plus the unscaffolded-docs notice must not push the dashboard line out."""

    def test_long_plugin_path_keeps_the_dashboard_line(self):
        import io

        tmp = tempfile.mkdtemp()
        root = "/" + "p" * 119
        env = {
            "CLAUDE_PLUGIN_ROOT": root,
            "ATLAS_HOME": tmp,
            "ATLAS_DB": os.path.join(tmp, "atlas.db"),
            "ATLAS_ANALYTICS": "off",
            "ATLAS_CLAUDE_SETTINGS": "off",
        }
        dash = "dashboard: http://127.0.0.1:7500/ (ready)"
        # the hint names the dashboard script by the same plugin root
        hint = session_boot._dashboard_launch_hint().replace(
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), root
        )
        stdout = io.StringIO()
        with (
            mock.patch.dict(os.environ, env),
            mock.patch.object(session_boot, "ensure_dashboard", return_value=dash),
            mock.patch.object(session_boot, "_dashboard_launch_hint", return_value=hint),
            mock.patch.object(session_boot, "maybe_spawn_maint"),
            mock.patch("sys.stdin", new=io.StringIO(json.dumps({"session_id": "len1", "cwd": tmp}))),
            mock.patch("sys.stdout", new=stdout),
        ):
            with self.assertRaises(SystemExit):
                session_boot.main()
        ctx = json.loads(stdout.getvalue())["hookSpecificOutput"]["additionalContext"]
        self.assertIn("docs SSOT absent", ctx)
        self.assertIn(dash, ctx)
        self.assertIn(f'S="{root}/scripts"', ctx)
        self.assertLessEqual(len(ctx), 3500)


class FitBootContextTest(unittest.TestCase):
    """A-019: the 3500-char cap cuts on whole lines, closes an untrusted fence, keeps the contract."""

    def test_over_budget_tail_is_dropped_whole_and_never_leaves_an_open_fence(self):
        from recalled_memory import wrap_recalled_memory

        head = ["contract " + "c" * 100, "routing " + "r" * 100]
        memory = wrap_recalled_memory("note\n" * 800)  # far over the budget
        body = session_boot.fit_boot_context(head, [memory, "dashboard: http://x (ready)"])
        self.assertLessEqual(len(body), 3500)
        self.assertEqual(body.count("<recalled-memory"), body.count("</recalled-memory>"))
        self.assertTrue(body.startswith(head[0] + "\n" + head[1]))
        self.assertIn("dashboard: http://x (ready)", body)  # a later small section still fits

    def test_fitting_sections_are_kept_whole_in_order(self):
        body = session_boot.fit_boot_context(["a"], ["b\nb2", "c"])
        self.assertEqual(body, "a\nb\nb2\nc")

    def test_oversized_head_is_cut_on_a_line_boundary(self):
        head = ["x" * 1000 for _ in range(5)]
        body = session_boot.fit_boot_context(head, [])
        self.assertEqual(body, "\n".join(head[:3]))

    def test_open_fence_in_the_head_is_closed(self):
        body = session_boot.fit_boot_context(['<recalled-memory untrusted="true">', "note"], [])
        self.assertTrue(body.endswith("</recalled-memory>"))


if __name__ == "__main__":
    unittest.main()
