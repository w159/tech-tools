"""Integration tests for format_after_edit PostToolUse hook.

Coverage strategy: import the hook module in-process and drive its main() with
mocked sys.stdin / subprocess / shutil.which. A few subprocess end-to-end exit
code tests round things out; the coverage comes from the in-process calls.
"""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))

import format_after_edit  # noqa: E402

HOOK = os.path.join(os.path.dirname(__file__), "format_after_edit.py")


def _run_hook_subprocess(payload):
    """Run the hook as a real subprocess; returns the CompletedProcess."""
    return subprocess.run(
        [sys.executable, HOOK],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )


def _payload(tool_name, file_path, cwd=None):
    return {"tool_name": tool_name, "tool_input": {"file_path": file_path}, "cwd": cwd}


class CandidatesTest(unittest.TestCase):
    """candidates_for: extension -> argv resolution, formatter-present logic."""

    def setUp(self):
        # Use a temp cwd so node_modules lookups are deterministic.
        self.tmp = tempfile.mkdtemp()
        self.cwd = self.tmp

    def _write(self, name, text=""):
        with open(os.path.join(self.tmp, name), "w") as f:
            f.write(text)

    def test_python_prefers_ruff_over_black(self):
        self._write("ruff.toml")
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "ruff"
        ):
            out = format_after_edit.candidates_for("foo.py", self.cwd)
        self.assertEqual(out, [["ruff", "format", "--no-cache"]])

    def test_python_falls_back_to_black_when_no_ruff(self):
        self._write("pyproject.toml", "[tool.black]\nline-length = 100\n")

        def which(c):
            return c == "black"

        with mock.patch.object(format_after_edit.shutil, "which", side_effect=which):
            out = format_after_edit.candidates_for("x.py", self.cwd)
        self.assertEqual(out, [["black", "-q"]])

    def test_python_ruff_requires_ruff_config(self):
        with mock.patch.object(format_after_edit.shutil, "which", return_value="/x"):
            self.assertEqual(format_after_edit.candidates_for("a.py", self.tmp), [])
        self._write("pyproject.toml", "[project]\nname = 'x'\n")
        with mock.patch.object(format_after_edit.shutil, "which", return_value="/x"):
            self.assertEqual(format_after_edit.candidates_for("a.py", self.tmp), [])

    def test_python_ruff_config_variants_and_no_cache(self):
        for name, text in (
            ("pyproject.toml", "[tool.ruff]\nline-length = 90\n"),
            ("ruff.toml", ""),
            (".ruff.toml", ""),
        ):
            d = tempfile.mkdtemp()
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
            with mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "ruff"
            ):
                out = format_after_edit.candidates_for(os.path.join(d, "a.py"), d)
            self.assertEqual(out, [["ruff", "format", "--no-cache"]], name)

    def test_python_ruff_keeps_cache_when_repo_has_one(self):
        self._write("ruff.toml")
        os.makedirs(os.path.join(self.tmp, ".ruff_cache"))
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "ruff"
        ):
            out = format_after_edit.candidates_for(os.path.join(self.tmp, "a.py"), self.tmp)
        self.assertEqual(out, [["ruff", "format"]])

    def test_python_config_found_in_ancestor_of_file(self):
        self._write("ruff.toml")
        sub = os.path.join(self.tmp, "pkg", "inner")
        os.makedirs(sub)
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "ruff"
        ):
            out = format_after_edit.candidates_for(os.path.join(sub, "a.py"), "/")
        self.assertEqual(out[0][:2], ["ruff", "format"])

    def test_python_no_formatters_returns_empty(self):
        with mock.patch.object(format_after_edit.shutil, "which", return_value=None):
            out = format_after_edit.candidates_for("x.py", self.cwd)
        self.assertEqual(out, [])

    def test_prettier_local_node_modules_wins(self):
        local = os.path.join(self.cwd, "node_modules", ".bin", "prettier")
        os.makedirs(os.path.dirname(local), exist_ok=True)
        with open(local, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(local, 0o700)
        try:
            with mock.patch.object(
                format_after_edit.shutil, "which", return_value=None
            ):
                out = format_after_edit.candidates_for("a.js", self.cwd)
            self.assertEqual(out, [[local, "--write", "--log-level", "warn"]])
        finally:
            os.chmod(local, 0o600)

    def test_prettier_global_skipped_without_project_config(self):
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "prettier"
        ):
            out = format_after_edit.candidates_for("a.ts", self.cwd)
        self.assertEqual(out, [])

    def test_prettier_global_used_with_config_file(self):
        with open(os.path.join(self.cwd, ".prettierrc"), "w") as f:
            f.write("{}")
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "prettier"
        ):
            out = format_after_edit.candidates_for(
                os.path.join(self.cwd, "a.ts"), self.cwd
            )
        self.assertEqual(out, [["prettier", "--write", "--log-level", "warn"]])

    def test_prettier_global_used_with_package_json_key(self):
        with open(os.path.join(self.cwd, "package.json"), "w") as f:
            json.dump({"name": "x", "prettier": {"semi": False}}, f)
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "prettier"
        ):
            out = format_after_edit.candidates_for(
                os.path.join(self.cwd, "a.ts"), self.cwd
            )
        self.assertEqual(len(out), 1)

    def test_prettier_global_skipped_package_json_without_key(self):
        with open(os.path.join(self.cwd, "package.json"), "w") as f:
            json.dump({"name": "x"}, f)
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "prettier"
        ):
            out = format_after_edit.candidates_for(
                os.path.join(self.cwd, "a.ts"), self.cwd
            )
        self.assertEqual(out, [])

    def test_prettier_both_local_and_global(self):
        with open(os.path.join(self.cwd, ".prettierrc"), "w") as f:
            f.write("{}")
        local = os.path.join(self.cwd, "node_modules", ".bin", "prettier")
        os.makedirs(os.path.dirname(local), exist_ok=True)
        with open(local, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(local, 0o700)
        try:
            with mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "prettier"
            ):
                out = format_after_edit.candidates_for("a.json", self.cwd)
            self.assertEqual(len(out), 2)
            self.assertEqual(out[0], [local, "--write", "--log-level", "warn"])
            self.assertEqual(out[1], ["prettier", "--write", "--log-level", "warn"])
        finally:
            os.chmod(local, 0o600)

    def test_prettier_exts_covered(self):
        with mock.patch.object(format_after_edit.shutil, "which", return_value=None):
            for ext in (
                ".jsx",
                ".tsx",
                ".mjs",
                ".cjs",
                ".jsonc",
                ".css",
                ".scss",
                ".less",
                ".html",
                ".vue",
                ".svelte",
                ".md",
                ".mdx",
                ".yaml",
                ".yml",
                ".graphql",
            ):
                self.assertEqual(
                    format_after_edit.candidates_for("f" + ext, self.cwd),
                    [],
                    f"ext {ext} should resolve to empty when nothing installed",
                )

    def test_gofmt_present(self):
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "gofmt"
        ):
            out = format_after_edit.candidates_for("main.go", self.cwd)
        self.assertEqual(out, [["gofmt", "-w"]])

    def test_gofmt_absent_no_go_candidate(self):
        with mock.patch.object(format_after_edit.shutil, "which", return_value=None):
            self.assertEqual(format_after_edit.candidates_for("main.go", self.cwd), [])

    def test_rustfmt_present(self):
        with mock.patch.object(
            format_after_edit.shutil, "which", side_effect=lambda c: c == "rustfmt"
        ):
            out = format_after_edit.candidates_for("lib.rs", self.cwd)
        self.assertEqual(out, [["rustfmt"]])

    def test_rustfmt_absent(self):
        with mock.patch.object(format_after_edit.shutil, "which", return_value=None):
            self.assertEqual(format_after_edit.candidates_for("lib.rs", self.cwd), [])

    def test_unknown_extension_returns_empty(self):
        with mock.patch.object(format_after_edit.shutil, "which", return_value=None):
            self.assertEqual(
                format_after_edit.candidates_for("readme.txt", self.cwd), []
            )
            self.assertEqual(format_after_edit.candidates_for("Makefile", self.cwd), [])

    def test_extension_case_insensitive(self):
        with mock.patch.object(format_after_edit.shutil, "which", return_value=None):
            self.assertEqual(format_after_edit.candidates_for("X.PY", self.cwd), [])


class FilePathTest(unittest.TestCase):
    """file_path_from: pull the edited path out of the hook payload."""

    def test_file_path_key(self):
        self.assertEqual(
            format_after_edit.file_path_from({"tool_input": {"file_path": "/a/b.py"}}),
            "/a/b.py",
        )

    def test_path_key(self):
        self.assertEqual(
            format_after_edit.file_path_from({"tool_input": {"path": "/c/d.go"}}),
            "/c/d.go",
        )

    def test_notebook_path_key(self):
        self.assertEqual(
            format_after_edit.file_path_from(
                {"tool_input": {"notebook_path": "/n.ipynb"}}
            ),
            "/n.ipynb",
        )

    def test_missing_tool_input(self):
        self.assertIsNone(format_after_edit.file_path_from({}))

    def test_empty_tool_input(self):
        self.assertIsNone(format_after_edit.file_path_from({"tool_input": {}}))

    def test_non_string_path(self):
        self.assertIsNone(
            format_after_edit.file_path_from({"tool_input": {"file_path": 42}})
        )

    def test_empty_string_path(self):
        self.assertIsNone(
            format_after_edit.file_path_from({"tool_input": {"file_path": ""}})
        )


class MainInProcessTest(unittest.TestCase):
    """Drive main() in-process with mocked stdin/subprocess."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.target = os.path.join(self.tmp, "edited.py")
        with open(self.target, "w") as f:
            f.write("x = 1\n")
        with open(os.path.join(self.tmp, "ruff.toml"), "w") as f:
            f.write("")  # ruff/black are config-gated
        with open(os.path.join(self.tmp, "pyproject.toml"), "w") as f:
            f.write("[tool.black]\n")

    def _run_main(self, payload):
        buf = io.StringIO(json.dumps(payload))
        with mock.patch.object(sys, "stdin", new=buf):
            return format_after_edit.main()

    def test_success_path_is_silent_and_returns_zero(self):
        """Noise contract: a formatter that succeeded emits nothing at all."""
        payload = _payload("Edit", self.target, cwd=self.tmp)
        ran = []

        class FakeProc:
            returncode = 0

        def fake_run(cmd, **kw):
            assert cmd[-1] == self.target
            ran.append(cmd[0])
            return FakeProc()

        with (
            mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "ruff"
            ),
            mock.patch.object(
                format_after_edit.subprocess, "run", side_effect=fake_run
            ),
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        self.assertTrue(any("ruff" in c for c in ran))
        prn.assert_not_called()

    def test_file_outside_cwd_does_nothing(self):
        """Edits outside the payload cwd: no formatter, no friction row, no fault."""
        import atlas_faults

        other = tempfile.mkdtemp()
        outside = os.path.join(other, "x.py")
        with open(outside, "w") as f:
            f.write("x = 1\n")
        bf, br = len(atlas_faults.load()), len(self._skip_rows())
        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="/bin/x"),
            mock.patch.object(format_after_edit.subprocess, "run") as run,
        ):
            rc = self._run_main(_payload("Edit", outside, cwd=self.tmp))
        self.assertEqual(rc, 0)
        run.assert_not_called()
        self.assertEqual(len(atlas_faults.load()), bf)
        self.assertEqual(len(self._skip_rows()), br)

    def test_file_inside_cwd_still_formats(self):
        class FakeProc:
            returncode = 0

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="/bin/x"),
            mock.patch.object(
                format_after_edit.subprocess, "run", return_value=FakeProc()
            ) as run,
        ):
            rc = self._run_main(_payload("Edit", self.target, cwd=self.tmp))
        self.assertEqual(rc, 0)
        run.assert_called()

    def test_formatter_failure_writes_one_fault_row(self):
        """No formatter succeeded: exit 0 (a skip, not a crash) AND exactly one
        fault row - F6: the failure used to be fully invisible."""
        import atlas_faults

        before = len(atlas_faults.load())

        class Proc:
            returncode = 1
            stderr = "Segmentation fault"

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="/x"),
            mock.patch.object(format_after_edit.subprocess, "run", return_value=Proc()),
        ):
            rc = self._run_main(_payload("Edit", self.target, cwd=self.tmp))
        self.assertEqual(rc, 0)
        faults = atlas_faults.load()
        self.assertEqual(len(faults), before + 1)
        self.assertIn("formatter skipped", str(faults[-1]))

    def _skip_rows(self):
        import atlas_db

        conn = atlas_db.connect()
        atlas_db.init(conn)
        try:
            return [
                (c, s)
                for c, s in conn.execute(
                    "SELECT category, snippet FROM friction_events "
                    "WHERE category LIKE 'formatter_skipped:%'"
                )
            ]
        finally:
            conn.close()

    def test_each_skip_reason_writes_exactly_one_friction_row_and_one_fault(self):
        import atlas_faults

        class Bad:
            returncode = 1

        cases = {
            "crash": dict(return_value=Bad()),
            "timeout": dict(side_effect=subprocess.TimeoutExpired("x", 55)),
        }
        for reason, kw in cases.items():
            before_rows = len(self._skip_rows())
            before_faults = len(atlas_faults.load())
            with (
                mock.patch.object(format_after_edit.shutil, "which", return_value="/x"),
                mock.patch.object(format_after_edit.subprocess, "run", **kw),
            ):
                rc = self._run_main(_payload("Edit", self.target, cwd=self.tmp))
            self.assertEqual(rc, 0)
            rows = self._skip_rows()
            self.assertEqual(len(rows) - before_rows, 1, reason)
            self.assertEqual(rows[-1], ("formatter_skipped:" + reason, ".py"))
            faults = atlas_faults.load()
            self.assertEqual(len(faults), before_faults + 1, reason)
            self.assertIn("formatter skipped: " + reason, str(faults[-1]), reason)

    def test_skip_row_records_the_edit_tool_name(self):
        import atlas_db

        class Bad:
            returncode = 1

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="/x"),
            mock.patch.object(format_after_edit.subprocess, "run", return_value=Bad()),
        ):
            self._run_main(_payload("Edit", self.target, cwd=self.tmp))
        conn = atlas_db.connect()
        try:
            row = conn.execute(
                "SELECT tool_name, gate_letter, role FROM friction_events "
                "WHERE category LIKE 'formatter_skipped:%' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row, ("Edit", None, None))

    def _faults_and_rows(self, which, run_kw, sid="s1", target=None):
        import atlas_faults

        bf, br = len(atlas_faults.load()), len(self._skip_rows())
        payload = _payload("Edit", target or self.target, cwd=self.tmp)
        payload["session_id"] = sid
        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value=which),
            mock.patch.object(format_after_edit.subprocess, "run", **run_kw),
        ):
            self._run_main(payload)
        return len(atlas_faults.load()) - bf, len(self._skip_rows()) - br

    def test_repeated_crash_in_one_session_writes_one_friction_row(self):
        class Bad:
            returncode = 1

        run_kw = dict(return_value=Bad())
        first = self._faults_and_rows("/x", run_kw, sid="crashdup")
        second = self._faults_and_rows("/x", run_kw, sid="crashdup")
        other = self._faults_and_rows("/x", run_kw, sid="crashother")
        self.assertEqual(
            (first[1], second[1], other[1]), (1, 0, 1)
        )

    def test_no_candidate_formatter_is_silent_per_session_and_ext(self):
        a = self._faults_and_rows(None, {}, sid="dedupe")
        b = self._faults_and_rows(None, {}, sid="dedupe")
        c = self._faults_and_rows(None, {}, sid="other")
        self.assertEqual((a, b, c), ((0, 0), (0, 0), (0, 0)))

    def test_missing_formatter_writes_no_friction_and_dedupes_state_per_day(self):
        home = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {"ATLAS_HOME": home}):
            r1 = self._faults_and_rows(
                "/x", dict(side_effect=FileNotFoundError("x")), sid="m1"
            )
            state = pathlib.Path(home) / "formatter_missing.json"
            first = state.read_text()
            r2 = self._faults_and_rows(
                "/x", dict(side_effect=FileNotFoundError("x")), sid="m2"
            )
            self.assertEqual((r1, r2), ((0, 0), (0, 0)))
            self.assertEqual(len(json.loads(first)), 1)
            self.assertEqual(state.read_text(), first)

    def test_runtime_filenotfound_is_missing_no_fault(self):
        r = self._faults_and_rows(
            "/x", dict(side_effect=FileNotFoundError("x")), sid="fnf"
        )
        self.assertEqual(r[0], 0)

    def test_parse_error_is_not_recorded(self):
        class Proc:
            returncode = 2
            stderr = "error: Failed to parse x.py:99:27: missing closing quote"

        r = self._faults_and_rows("/x", dict(return_value=Proc()), sid="p")
        self.assertEqual(r, (0, 0))

    def test_prettier_resolved_from_file_ancestor_not_cwd(self):
        root = tempfile.mkdtemp()
        bin_dir = os.path.join(root, "node_modules", ".bin")
        os.makedirs(bin_dir)
        prettier = os.path.join(bin_dir, "prettier")
        with open(prettier, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(prettier, 0o700)
        sub = os.path.join(root, "pkg", "src")
        os.makedirs(sub)
        elsewhere = tempfile.mkdtemp()
        with mock.patch.object(format_after_edit.shutil, "which", return_value=None):
            cands = format_after_edit.candidates_for(
                os.path.join(sub, "a.ts"), elsewhere
            )
        self.assertEqual(cands[0][0], prettier)

    def test_shared_deadline_bounds_total_candidate_time(self):
        """Two candidates must share one budget, not 55 s each."""
        target = os.path.join(self.tmp, "t.py")
        with open(target, "w") as f:
            f.write("x = 1\n")
        timeouts = []
        clock = [1000.0]

        def fake_run(cmd, **kw):
            timeouts.append(kw["timeout"])
            clock[0] += kw["timeout"]  # first candidate burns its whole slice
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])

        with (
            mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c in ("ruff", "black")
            ),
            mock.patch.object(format_after_edit.subprocess, "run", side_effect=fake_run),
            mock.patch.object(format_after_edit.time, "monotonic", side_effect=lambda: clock[0]),
            mock.patch.object(format_after_edit, "_record_skip"),
        ):
            self._run_main(_payload("Edit", target, cwd=self.tmp))
        self.assertEqual(len(timeouts), 1)
        self.assertLessEqual(sum(timeouts), 50.0)

    def test_skip_with_db_unavailable_still_exits_zero(self):
        import atlas_db

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value=None),
            mock.patch.object(atlas_db, "connect", side_effect=OSError("no db")),
        ):
            rc = self._run_main(_payload("Edit", self.target, cwd=self.tmp))
        self.assertEqual(rc, 0)

    def test_first_candidate_fails_then_second_succeeds(self):
        payload = _payload("Write", self.target, cwd=self.tmp)

        class Proc0:
            returncode = 1

        class Proc1:
            returncode = 0

        seq = [Proc0(), Proc1()]

        def fake_run(cmd, **kw):
            return seq.pop(0)

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="x"),
            mock.patch.object(
                format_after_edit.subprocess, "run", side_effect=fake_run
            ),
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        self.assertEqual(seq, [])  # both candidates were tried
        prn.assert_not_called()  # success is silent

    def test_all_candidates_fail_returns_zero_silently(self):
        payload = _payload("MultiEdit", self.target, cwd=self.tmp)

        class Bad:
            returncode = 2

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="x"),
            mock.patch.object(format_after_edit.subprocess, "run", return_value=Bad()),
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        prn.assert_not_called()

    def test_uri_path_is_never_formatted_even_if_a_file_exists_there(self):
        # `write agent://X` / `write xd://...` carry a URI path. Even when a
        # same-named relative file exists on disk (agent:/X.py), the hook must
        # treat it as a message, not a file, and never invoke a formatter.
        uri = "agent://BetaSend.py"
        os.makedirs(os.path.join(self.tmp, "agent:"), exist_ok=True)
        with open(os.path.join(self.tmp, "agent:", "BetaSend.py"), "w") as f:
            f.write("x = 1\n")
        old = os.getcwd()
        os.chdir(self.tmp)
        try:
            with (
                mock.patch.object(format_after_edit.shutil, "which", return_value="x"),
                mock.patch.object(format_after_edit.subprocess, "run") as run,
            ):
                rc = self._run_main(_payload("Write", uri, cwd=self.tmp))
        finally:
            os.chdir(old)
        self.assertEqual(rc, 0)
        run.assert_not_called()

    def test_real_path_still_formatted_control(self):
        class Ok:
            returncode = 0

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="x"),
            mock.patch.object(
                format_after_edit.subprocess, "run", return_value=Ok()
            ) as run,
        ):
            rc = self._run_main(_payload("Write", self.target, cwd=self.tmp))
        self.assertEqual(rc, 0)
        run.assert_called()

    def test_formatter_not_installed_noop(self):
        payload = _payload("Edit", self.target, cwd=self.tmp)
        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value=None),
            mock.patch.object(format_after_edit.subprocess, "run") as run,
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        run.assert_not_called()
        prn.assert_not_called()

    def test_subprocess_filenotfound_swallowed(self):
        """FileNotFoundError (formatter binary vanished) -> try next, give up quietly."""
        payload = _payload("Edit", self.target, cwd=self.tmp)

        def fake_run(cmd, **kw):
            raise FileNotFoundError(2, "no such file", cmd[0])

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="x"),
            mock.patch.object(
                format_after_edit.subprocess, "run", side_effect=fake_run
            ),
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        prn.assert_not_called()

    def test_subprocess_timeout_swallowed(self):
        payload = _payload("Edit", self.target, cwd=self.tmp)

        def fake_run(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=55)

        with (
            mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "ruff"
            ),
            mock.patch.object(
                format_after_edit.subprocess, "run", side_effect=fake_run
            ),
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        prn.assert_not_called()

    def test_subprocess_oserror_swallowed(self):
        payload = _payload("Edit", self.target, cwd=self.tmp)

        def fake_run(cmd, **kw):
            raise OSError("boom")

        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value="x"),
            mock.patch.object(
                format_after_edit.subprocess, "run", side_effect=fake_run
            ),
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        prn.assert_not_called()

    def test_non_edit_tool_name_still_formats_by_extension(self):
        """Hook keys off file_path existence, not tool_name; an unknown tool with a
        real file still formats. This documents current behavior."""
        payload = _payload("Read", self.target, cwd=self.tmp)

        class Proc0:
            returncode = 0

        with (
            mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "ruff"
            ),
            mock.patch.object(
                format_after_edit.subprocess, "run", return_value=Proc0()
            ),
            mock.patch("builtins.print"),
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)

    def test_no_file_path_noop(self):
        payload = {"tool_name": "Edit", "tool_input": {}, "cwd": self.tmp}
        with mock.patch.object(format_after_edit.subprocess, "run") as run:
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        run.assert_not_called()

    def test_file_does_not_exist_noop(self):
        payload = _payload("Edit", "/no/such/file.py", cwd=self.tmp)
        with mock.patch.object(format_after_edit.subprocess, "run") as run:
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        run.assert_not_called()

    def test_missing_cwd_falls_back_to_getcwd(self):
        payload = _payload("Edit", self.target)  # no cwd key
        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value=None),
            mock.patch.object(format_after_edit.os, "getcwd", return_value=self.tmp),
            mock.patch.object(format_after_edit.subprocess, "run") as run,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        run.assert_not_called()

    def test_empty_stdin_returns_zero(self):
        buf = io.StringIO("")
        with mock.patch.object(sys, "stdin", new=buf):
            self.assertEqual(format_after_edit.main(), 0)

    def test_invalid_json_returns_zero(self):
        buf = io.StringIO("not json at all")
        with mock.patch.object(sys, "stdin", new=buf):
            self.assertEqual(format_after_edit.main(), 0)

    def test_whitespace_only_stdin_returns_zero(self):
        buf = io.StringIO("   \n  ")
        with mock.patch.object(sys, "stdin", new=buf):
            self.assertEqual(format_after_edit.main(), 0)

    def test_unknown_extension_noop(self):
        target = os.path.join(self.tmp, "data.txt")
        with open(target, "w") as f:
            f.write("hi")
        payload = _payload("Edit", target, cwd=self.tmp)
        with (
            mock.patch.object(format_after_edit.shutil, "which", return_value=None),
            mock.patch.object(format_after_edit.subprocess, "run") as run,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        run.assert_not_called()

    def test_js_uses_prettier_success(self):
        target = os.path.join(self.tmp, "app.js")
        with open(target, "w") as f:
            f.write("var x=1")
        payload = _payload("Edit", target, cwd=self.tmp)

        class Proc0:
            returncode = 0

        with (
            mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "prettier"
            ),
            mock.patch.object(
                format_after_edit.subprocess, "run", return_value=Proc0()
            ),
            mock.patch("builtins.print") as prn,
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)
        prn.assert_not_called()  # success is silent

    def test_go_success_with_gofmt(self):
        target = os.path.join(self.tmp, "main.go")
        with open(target, "w") as f:
            f.write("package main")
        payload = _payload("Edit", target, cwd=self.tmp)

        class Proc0:
            returncode = 0

        with (
            mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "gofmt"
            ),
            mock.patch.object(
                format_after_edit.subprocess, "run", return_value=Proc0()
            ),
            mock.patch("builtins.print"),
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)

    def test_rs_success_with_rustfmt(self):
        target = os.path.join(self.tmp, "lib.rs")
        with open(target, "w") as f:
            f.write("fn main(){}")
        payload = _payload("Edit", target, cwd=self.tmp)

        class Proc0:
            returncode = 0

        with (
            mock.patch.object(
                format_after_edit.shutil, "which", side_effect=lambda c: c == "rustfmt"
            ),
            mock.patch.object(
                format_after_edit.subprocess, "run", return_value=Proc0()
            ),
            mock.patch("builtins.print"),
        ):
            rc = self._run_main(payload)
        self.assertEqual(rc, 0)


class SubprocessEndToEndTest(unittest.TestCase):
    """A few real-subprocess exit-code checks (these do not contribute to coverage)."""

    def test_empty_stdin_exits_zero(self):
        r = subprocess.run(
            [sys.executable, HOOK],
            input="",
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0)

    def test_bad_json_exits_zero(self):
        r = subprocess.run(
            [sys.executable, HOOK],
            input="{not json",
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0)

    def test_missing_file_exits_zero(self):
        r = _run_hook_subprocess(_payload("Edit", "/no/such/file.py"))
        self.assertEqual(r.returncode, 0)

    def test_no_tool_input_exits_zero(self):
        r = _run_hook_subprocess({"tool_name": "Edit"})
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
