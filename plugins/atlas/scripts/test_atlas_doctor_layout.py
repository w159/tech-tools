import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import contextlib
import io
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))

import atlas_db
import atlas_doctor
import doctor_layout

TODAY = "2026-10-26"


def touch(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class LayoutBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.atlas_home = os.path.join(self.home, ".atlas")
        os.makedirs(self.atlas_home)
        self.repo = os.path.join(self.tmp, "work", "app")
        os.makedirs(os.path.join(self.repo, ".git"))
        patcher = mock.patch.dict(
            os.environ,
            {
                "HOME": self.home,
                "ATLAS_HOME": self.atlas_home,
                "ATLAS_DB": os.path.join(self.atlas_home, "atlas.db"),
                "CLAUDE_PROJECT_DIR": self.repo,
            },
        )
        # cwd must never be a real checkout: fix code resolves roots from it
        prev_cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, prev_cwd)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def kinds(self, root=None):
        return sorted(
            (f["kind"], os.path.relpath(f["path"], root or self.repo))
            for f in doctor_layout.check_atlas_layout(root or self.repo)
        )


class StrayDetectionTest(LayoutBase):
    def test_stray_in_subdir_is_found_and_archived_without_data_loss(self):
        touch(
            os.path.join(self.repo, "frontend", ".atlas", ".run", "channels.json"), "{}"
        )
        self.assertEqual(self.kinds(), [("stray", "frontend/.atlas")])
        moves = doctor_layout.fix_atlas_layout(
            doctor_layout.check_atlas_layout(self.repo), self.repo, today=TODAY
        )
        self.assertEqual([m["status"] for m in moves], ["moved"])
        dest = os.path.join(
            self.repo, ".atlas", "archive", f"{TODAY}_stray-atlas_frontend-atlas"
        )
        self.assertEqual(moves[0]["dest"], dest)
        self.assertTrue(os.path.exists(os.path.join(dest, ".run", "channels.json")))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "frontend", ".atlas")))

    def test_stray_that_is_its_own_project_root_archives_to_the_home_archive(self):
        # no .git anywhere: project_root(sub) is sub itself, so its default archive
        # base (sub/.atlas/archive) would sit inside the stray it is meant to move
        root = os.path.join(self.tmp, "work", "nogit")
        stray = os.path.join(root, "sub", ".atlas")
        touch(os.path.join(stray, "a"), "keep")
        found = doctor_layout.check_atlas_layout(root)
        self.assertEqual([f["kind"] for f in found], ["stray"])
        moves = doctor_layout.fix_atlas_layout(found, root, today=TODAY)
        self.assertEqual([m["status"] for m in moves], ["moved"])
        dest = os.path.join(
            self.atlas_home, "archive", f"{TODAY}_stray-atlas_sub-atlas"
        )
        self.assertEqual(moves[0]["dest"], dest)
        self.assertTrue(os.path.exists(os.path.join(dest, "a")))
        self.assertFalse(os.path.exists(stray))

    def test_fix_is_idempotent(self):
        touch(os.path.join(self.repo, "frontend", ".atlas", "a"))
        doctor_layout.fix_atlas_layout(
            doctor_layout.check_atlas_layout(self.repo), self.repo
        )
        self.assertEqual(self.kinds(), [])  # archived copy is not re-flagged
        self.assertEqual(
            doctor_layout.fix_atlas_layout(
                doctor_layout.check_atlas_layout(self.repo), self.repo
            ),
            [],
        )

    def test_collision_is_skipped_and_reported(self):
        touch(os.path.join(self.repo, "frontend", ".atlas", "a"), "stray")
        dest = os.path.join(
            self.repo, ".atlas", "archive", f"{TODAY}_stray-atlas_frontend-atlas"
        )
        touch(os.path.join(dest, "keep"), "existing")
        moves = doctor_layout.fix_atlas_layout(
            doctor_layout.check_atlas_layout(self.repo), self.repo, today=TODAY
        )
        self.assertEqual(moves[0]["status"], "skipped")
        self.assertTrue(
            os.path.exists(os.path.join(self.repo, "frontend", ".atlas", "a"))
        )
        self.assertTrue(os.path.exists(os.path.join(dest, "keep")))

    def test_move_error_is_reported_not_raised(self):
        touch(os.path.join(self.repo, "frontend", ".atlas", "a"))
        with mock.patch.object(
            doctor_layout.shutil, "move", side_effect=OSError("denied")
        ):
            moves = doctor_layout.fix_atlas_layout(
                doctor_layout.check_atlas_layout(self.repo), self.repo
            )
        self.assertEqual(moves[0]["status"], "error")
        self.assertIn("denied", moves[0]["reason"])

    def test_nested_repo_dependency_trees_and_own_atlas_are_not_strays(self):
        touch(os.path.join(self.repo, ".atlas", ".run", "x"))
        touch(os.path.join(self.repo, "node_modules", "pkg", ".atlas", "x"))
        touch(os.path.join(self.repo, ".venv-x", "lib", ".atlas", "x"))
        os.makedirs(os.path.join(self.repo, "vendor", "lib", ".git"))
        touch(os.path.join(self.repo, "vendor", "lib", ".atlas", "x"))
        self.assertEqual(self.kinds(), [])

    def test_seeded_nested_atlas_is_detected(self):
        # the observed shape: <proj>/.atlas/.run/.atlas/.run/{...}
        touch(
            os.path.join(self.repo, ".atlas", ".run", ".atlas", ".run", "channels.json")
        )
        touch(os.path.join(self.repo, ".atlas", ".run", "atlas-orchestrate.active"))
        self.assertEqual(self.kinds(), [("nested", ".atlas/.run/.atlas")])
        moves = doctor_layout.fix_atlas_layout(
            doctor_layout.check_atlas_layout(self.repo), self.repo, today=TODAY
        )
        self.assertEqual(moves[0]["status"], "moved")
        self.assertTrue(
            os.path.exists(os.path.join(moves[0]["dest"], ".run", "channels.json"))
        )
        self.assertTrue(
            os.path.exists(
                os.path.join(self.repo, ".atlas", ".run", "atlas-orchestrate.active")
            )
        )
        self.assertEqual(self.kinds(), [])

    def test_home_run_project_scope_files_move_to_home_archive(self):
        run = os.path.join(self.atlas_home, ".run")
        touch(os.path.join(run, "channels.json"), "{}")
        touch(os.path.join(run, "board", "item.json"))
        touch(os.path.join(run, "keep-me.txt"))
        found = doctor_layout.check_atlas_layout(self.repo)
        self.assertEqual(
            sorted(
                os.path.basename(f["path"]) for f in found if f["kind"] == "home_run"
            ),
            ["board", "channels.json"],
        )
        doctor_layout.fix_atlas_layout(found, self.repo, today=TODAY)
        self.assertTrue(
            os.path.exists(
                os.path.join(
                    self.atlas_home, "archive", f"{TODAY}_stray-atlas_run-channels-json"
                )
            )
        )
        self.assertTrue(os.path.exists(os.path.join(run, "keep-me.txt")))
        self.assertEqual(doctor_layout.check_atlas_layout(self.repo), [])

    def test_container_atlas_is_found_from_a_child_repo(self):
        box = os.path.join(self.tmp, "box")
        for name in ("one", "two"):
            os.makedirs(os.path.join(box, name, ".git"))
        touch(os.path.join(box, ".atlas", ".run", "inbox", "m.json"))
        found = doctor_layout.check_atlas_layout(os.path.join(box, "one"))
        self.assertEqual(
            [(f["kind"], f["path"]) for f in found],
            [("container", os.path.join(box, ".atlas"))],
        )
        moves = doctor_layout.fix_atlas_layout(
            found, os.path.join(box, "one"), today=TODAY
        )
        # an ancestor's .atlas is reported with a manual command, never moved
        self.assertEqual([m["status"] for m in moves], ["manual"])
        self.assertIn("mv ", moves[0]["reason"])
        self.assertTrue(os.path.isdir(os.path.join(box, ".atlas")))

    def test_stray_outside_root_is_never_moved_even_with_apply(self):
        other = os.path.join(self.tmp, "work", "other")
        os.makedirs(os.path.join(other, ".git"))
        touch(os.path.join(other, "pkg", ".atlas", "a"))
        found = doctor_layout.check_atlas_layout(other)
        self.assertEqual([f["kind"] for f in found], ["stray"])
        moves = doctor_layout.fix_atlas_layout(
            found, self.repo, apply=True, today=TODAY
        )
        self.assertEqual(
            [(m["status"], m["reason"]) for m in moves],
            [("skipped", "outside project")],
        )
        self.assertTrue(os.path.exists(os.path.join(other, "pkg", ".atlas", "a")))
        self.assertFalse(os.path.exists(os.path.join(other, ".atlas")))

    def test_destination_outside_project_and_home_is_refused(self):
        touch(os.path.join(self.repo, "pkg", ".atlas", "a"))
        found = doctor_layout.check_atlas_layout(self.repo)
        found[0]["archive_base"] = os.path.join(self.tmp, "elsewhere")
        moves = doctor_layout.fix_atlas_layout(found, self.repo, today=TODAY)
        self.assertEqual(moves[0]["status"], "skipped")
        self.assertTrue(os.path.exists(os.path.join(self.repo, "pkg", ".atlas", "a")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "elsewhere")))

    def test_home_run_outside_given_home_is_refused(self):
        run = os.path.join(self.tmp, "otherhome", ".atlas", ".run")
        touch(os.path.join(run, "channels.json"))
        found = doctor_layout.check_atlas_layout(
            self.repo, home=os.path.join(self.tmp, "otherhome", ".atlas")
        )
        moves = doctor_layout.fix_atlas_layout(
            found, self.repo, today=TODAY
        )  # home defaults to temp HOME
        self.assertEqual(moves[0]["status"], "skipped")
        self.assertTrue(os.path.exists(os.path.join(run, "channels.json")))

    def test_single_repo_parent_atlas_is_not_a_container(self):
        box = os.path.join(self.tmp, "solo")
        os.makedirs(os.path.join(box, "one", ".git"))
        touch(os.path.join(box, ".atlas", "x"))
        self.assertEqual(doctor_layout.check_atlas_layout(os.path.join(box, "one")), [])


class SuiteIsolationTest(unittest.TestCase):
    """Running the doctor suites from inside a project whose ancestor holds a
    container .atlas must leave that ancestor, and the project, untouched."""

    def test_doctor_suites_leave_ancestor_sentinel_and_project_alone(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for name in ("one", "two"):
            os.makedirs(os.path.join(tmp, name, ".git"))
        sentinel = os.path.join(tmp, ".atlas", ".run", "sentinel.json")
        touch(sentinel, "keep")
        touch(os.path.join(tmp, "one", "sub", ".atlas", "stray.json"), "keep")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ATLAS_")}
        env.pop("CLAUDE_PROJECT_DIR", None)
        env.pop("_ATLAS_TEST_ISOLATED_ROOT", None)
        env["PYTHONPATH"] = os.path.dirname(os.path.abspath(__file__))
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "test_atlas_doctor",
                "test_atlas_doctor_layout.StrayDetectionTest",
            ],
            cwd=os.path.join(tmp, "one", "sub"),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertEqual(open(sentinel).read(), "keep")
        self.assertTrue(
            os.path.exists(os.path.join(tmp, "one", "sub", ".atlas", "stray.json"))
        )
        self.assertFalse(os.path.exists(os.path.join(tmp, "one", ".atlas")))


class HookTest(LayoutBase):
    def hook(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            for line in atlas_doctor.hook_layout_notes(self.repo):
                print(line)
        return buf.getvalue()

    def test_clean_project_is_silent(self):
        with mock.patch.object(
            doctor_layout, "docs_naming_violations", return_value=[]
        ):
            self.assertEqual(self.hook(), "")

    def test_all_notes_share_one_line_and_one_fix_command(self):
        touch(os.path.join(self.repo, "frontend", ".atlas", ".run", "c.json"), "{}")
        with mock.patch.object(
            doctor_layout, "docs_naming_violations", return_value=[("a", "b")] * 3
        ), mock.patch.object(
            doctor_layout, "project_memory_status", return_value=(2, 1)
        ):
            out = self.hook()
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertEqual(out.count("--fix"), 1)
        for note in ("atlas layout:", "docs naming:", "project memory:"):
            self.assertIn(note, out)
        self.assertTrue(out.strip().endswith(atlas_doctor.fix_command()))

    def test_single_note_keeps_its_fix_command(self):
        with mock.patch.object(
            doctor_layout, "docs_naming_violations", return_value=[("a", "b")]
        ), mock.patch.object(
            doctor_layout, "project_memory_status", return_value=(0, 0)
        ):
            out = self.hook().strip()
        self.assertEqual(
            out, f"docs naming: 1 files need renaming; run {atlas_doctor.fix_command()}"
        )

    def _quiet_hook(self):
        with mock.patch.object(
            doctor_layout, "docs_naming_violations", return_value=[]
        ):
            return self.hook()

    def _no_moves(self):
        boom = OSError("hook must not move files")
        return (
            mock.patch.object(doctor_layout.shutil, "move", side_effect=boom),
            mock.patch.object(os, "rename", side_effect=boom),
            mock.patch.object(os, "replace", side_effect=boom),
        )

    def test_stray_is_reported_with_its_path_and_never_moved(self):
        stray = os.path.join(self.repo, "plugins", "x", ".atlas", ".run", "todos.json.lock")
        touch(stray)
        a, b, c = self._no_moves()
        with a, b, c:
            out = self._quiet_hook()
        self.assertEqual(
            out,
            "atlas layout: 1 misplaced .atlas path(s): "
            f"plugins/x/.atlas; run {doctor_layout._fix_command()}\n",
        )
        self.assertTrue(os.path.exists(stray))

    def test_report_lists_at_most_five_paths_then_plus_n_more(self):
        for i in range(7):
            touch(os.path.join(self.repo, f"p{i}", ".atlas", "a"))
        out = self._quiet_hook()
        self.assertIn("7 misplaced", out)
        self.assertIn("p0/.atlas, p1/.atlas, p2/.atlas, p3/.atlas, p4/.atlas", out)
        self.assertIn(f" (+2 more); run {doctor_layout._fix_command()}", out)
        self.assertTrue(os.path.isabs(doctor_layout._fix_command().split()[1].strip("'\"")))
        self.assertNotIn("p5/.atlas", out)

    def test_home_run_project_files_are_reported_not_moved(self):
        run = os.path.join(self.atlas_home, ".run")
        touch(os.path.join(run, "findings.json"), "{}")
        a, b, c = self._no_moves()
        with a, b, c:
            out = self._quiet_hook()
        self.assertIn("misplaced", out)
        self.assertIn("findings.json", out)
        self.assertTrue(os.path.exists(os.path.join(run, "findings.json")))
        self.assertFalse(os.path.exists(os.path.join(self.atlas_home, "archive")))

    def test_cwd_equal_to_home_does_no_walk_and_reports_nothing(self):
        touch(os.path.join(self.home, "proj", ".atlas", "a"))
        with mock.patch.object(
            doctor_layout, "check_atlas_layout", side_effect=AssertionError("walked")
        ):
            self.assertEqual(doctor_layout.hook_layout(self.home), "")

    def test_non_git_project_with_real_nested_data_is_reported_not_moved(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(os.path.join(plain, ".atlas"))
        data = os.path.join(plain, "sub", ".atlas", "evidence", "e1.md")
        touch(data)
        a, b, c = self._no_moves()
        with a, b, c:
            line = doctor_layout.hook_layout(plain)
        self.assertIn("sub/.atlas", line)
        self.assertTrue(os.path.exists(data))

    def test_fix_still_moves_the_stray_and_reports_source_and_destination(self):
        touch(os.path.join(self.repo, "frontend", ".atlas", "a"))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            atlas_doctor.fix_layout_all(self.repo)
        out = buf.getvalue()
        self.assertIn(
            f"FIX: layout moved: {os.path.join(self.repo, 'frontend', '.atlas')} -> "
            f"{os.path.join(self.repo, '.atlas', 'archive')}",
            out,
        )
        self.assertFalse(os.path.exists(os.path.join(self.repo, "frontend", ".atlas")))

    def test_docs_naming_is_reported_not_fixed_in_hook(self):
        with (
            mock.patch.object(
                doctor_layout, "docs_naming_violations", return_value=[("a", "b")] * 3
            ),
            mock.patch.object(doctor_layout, "fix_docs_naming") as fix,
        ):
            out = self.hook()
        self.assertEqual(
            out,
            "docs naming: 3 files need renaming; run "
            + shlex.join(["python3", os.path.abspath(atlas_doctor.__file__), "--fix"])
            + "\n",
        )
        fix.assert_not_called()


class SurvivorPinsTest(LayoutBase):
    """Mutation-survivor pins for doctor_layout helpers."""

    def test_atlas_home_prefers_env_then_dot_atlas_under_home(self):
        self.assertEqual(doctor_layout.atlas_home(), self.atlas_home)
        with mock.patch.dict(os.environ):
            os.environ.pop("ATLAS_HOME")
            self.assertEqual(
                doctor_layout.atlas_home(), os.path.join(self.home, ".atlas")
            )

    def test_layout_summary_lists_kind_and_path(self):
        found = [
            {"kind": "stray", "path": "/p/a/.atlas"},
            {"kind": "nested", "path": "/p/.atlas/.run/.atlas"},
        ]
        self.assertEqual(
            doctor_layout.layout_summary(found),
            ["stray: /p/a/.atlas", "nested: /p/.atlas/.run/.atlas"],
        )
        self.assertEqual(doctor_layout.layout_summary([]), [])

    def test_nested_repo_does_not_stop_the_walk_of_later_siblings(self):
        touch(os.path.join(self.repo, "later", ".atlas", "a"))
        walk = [
            (self.repo, ["inner", "later"], []),
            (os.path.join(self.repo, "inner"), [], [".git"]),
            (os.path.join(self.repo, "later"), [".atlas"], []),
        ]
        with mock.patch.object(doctor_layout.os, "walk", side_effect=lambda *_a, **_k: iter(walk)):
            found = doctor_layout.check_atlas_layout(self.repo)
        self.assertEqual(
            [(f["kind"], os.path.relpath(f["path"], self.repo)) for f in found],
            [("stray", "later/.atlas")],
        )

    def _deep(self, depth):
        parts = ["abcdefghij"[i] for i in range(depth)]
        touch(os.path.join(self.repo, ".atlas", *parts, ".atlas", "x"))
        return os.path.join(*parts, ".atlas")

    def test_nested_scan_reaches_depth_six_but_not_seven(self):
        six = self._deep(6)
        self.assertEqual(self.kinds(), [("nested", os.path.join(".atlas", six))])
        shutil.rmtree(os.path.join(self.repo, ".atlas", "a"))
        self._deep(7)
        self.assertEqual(self.kinds(), [])

    def test_fix_project_memory_backfills_with_apply_true(self):
        import atlas_finding

        with (
            mock.patch.object(
                atlas_finding, "backfill_findings", return_value={"wrote": 2}
            ) as bf,
            mock.patch("atlas_memory.migrate_global_to_projects", create=True),
        ):
            out = doctor_layout.fix_project_memory(self.repo)
        bf.assert_called_once_with(self.repo, apply=True)
        self.assertEqual(out[0], "findings records: {'wrote': 2}")

    def test_fix_docs_naming_returns_the_moved_pairs_and_rewrites_references(self):
        import lint_docs_names

        moved = [("docs/Old.md", "docs/old.md")]
        with (
            mock.patch.object(lint_docs_names, "all_artifact_paths", return_value=[]),
            mock.patch.object(lint_docs_names, "violations", return_value=["v"]),
            mock.patch.object(lint_docs_names, "plan_renames", return_value="plan"),
            mock.patch.object(lint_docs_names, "apply_renames", return_value=moved) as ar,
            mock.patch.object(lint_docs_names, "rewrite_references") as rr,
        ):
            got = doctor_layout.fix_docs_naming(self.repo)
        self.assertEqual(got, moved)
        self.assertEqual(ar.call_args.args[1], "plan")
        self.assertEqual(rr.call_args.args[1], moved)


class MutationHardeningTest(LayoutBase):
    def test_container_scan_skips_pruned_children_and_keeps_counting(self):
        box = os.path.join(self.tmp, "box")
        for name in (".aa", "node_modules", ".venv-x"):
            os.makedirs(os.path.join(box, name))
        os.makedirs(os.path.join(box, "r1", ".git"))
        os.makedirs(os.path.join(box, "r2", ".git"))
        real = os.scandir

        class Sorted:
            def __init__(self, path):
                self.cm = real(path)

            def __enter__(self):
                return iter(sorted(self.cm.__enter__(), key=lambda e: e.name))

            def __exit__(self, *a):
                return self.cm.__exit__(*a)

        with mock.patch.object(doctor_layout.os, "scandir", Sorted):
            self.assertTrue(doctor_layout._is_container(box))

    def test_project_memory_status_counts_each_tagged_entry_once(self):
        import atlas_finding
        import atlas_memory

        name = os.path.basename(os.path.abspath(self.repo))
        entries = {
            "memory": [f"[{name}] a", "[other] b", f"[{name}] c"],
            "project": [f"[{name}] d"],
        }
        with (
            mock.patch.object(
                atlas_finding, "missing_records", return_value=4
            ),
            mock.patch.object(
                atlas_memory, "get_entries", side_effect=lambda t: entries[t]
            ),
            mock.patch.object(
                atlas_memory,
                "tag_of",
                side_effect=lambda e: e[1 : e.index("]")],
            ),
        ):
            self.assertEqual(doctor_layout.project_memory_status(self.repo), (4, 3))

    def test_fix_project_memory_passes_apply_only_when_supported(self):
        import atlas_finding
        import atlas_memory

        seen = {}

        def with_apply(home, db_path, apply=False, only_root=None):
            seen["kw"] = (home, db_path, apply, only_root)
            return "ran"

        def without_apply(home, db_path):
            seen["plain"] = (home, db_path)
            return "ran2"

        with mock.patch.object(
            atlas_finding, "backfill_findings", return_value={}
        ):
            with mock.patch.object(
                atlas_memory, "migrate_global_to_projects", with_apply, create=True
            ):
                out = doctor_layout.fix_project_memory(self.repo)
            self.assertEqual(out[-1], "memory migration: ran")
            self.assertIs(seen["kw"][2], True)
            self.assertEqual(seen["kw"][3], self.repo)
            with mock.patch.object(
                atlas_memory, "migrate_global_to_projects", without_apply, create=True
            ):
                out = doctor_layout.fix_project_memory(self.repo)
            self.assertEqual(out[-1], "memory migration: ran2")

class HonestFixWarningTest(LayoutBase):
    """A warning must not promise a repair that --fix does not make."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(doctor_layout, "_TEMP_PREFIXES", ())
        patcher.start()
        self.addCleanup(patcher.stop)

    def detail(self, check, found=None):
        with mock.patch.object(
            doctor_layout, "docs_naming_violations", return_value=[]
        ):
            if found is None:
                rows = atlas_doctor.layout_checks(self.repo)
            else:
                with mock.patch.object(
                    doctor_layout, "check_atlas_layout", return_value=found
                ):
                    rows = atlas_doctor.layout_checks(self.repo)
        return {r["check"]: r for r in rows}[check]

    def finding(self, kind):
        path = os.path.join(self.tmp, kind, ".atlas")
        return {"kind": kind, "path": path, "rel": kind, "archive_base": self.tmp}

    def test_container_warning_names_the_manual_step(self):
        text = self.detail("atlas-layout", [self.finding("container")])["detail"]
        self.assertNotIn("--fix archives", text)
        self.assertIn("`mv`", text)
        mixed = self.detail(
            "atlas-layout", [self.finding("container"), self.finding("stray")]
        )["detail"]
        self.assertIn("--fix archives, never deletes", mixed)
        self.assertIn("`mv`", mixed)
        plain = self.detail("atlas-layout", [self.finding("stray")])["detail"]
        self.assertIn("--fix archives, never deletes", plain)
        self.assertNotIn("`mv`", plain)

    def test_stamp_entries_are_not_counted_as_migratable(self):
        import atlas_finding
        import atlas_memory

        name = os.path.basename(os.path.abspath(self.repo))
        entries = {
            "memory": [f"[{name}] a", f"[{name}] recorded by dashboard remeasure"],
            "project": [f"[{name}] re-baselined, supersedes #3"],
        }
        with (
            mock.patch.object(atlas_finding, "missing_records", return_value=0),
            mock.patch.object(
                atlas_memory, "get_entries", side_effect=lambda t: entries[t]
            ),
        ):
            self.assertEqual(doctor_layout.project_memory_status(self.repo), (0, 1))

    def test_migration_line_has_counts_and_no_memory_text(self):
        import atlas_finding
        import atlas_memory

        def migrate(apply=False):
            return {
                "moves": {"/r": [("MEMORY.md", "SECRET-a"), ("MEMORY.md", "SECRET-b")]},
                "stamps": [("MEMORY.md", "SECRET-s")],
                "left": [
                    ("SECRET-1", "no project tag"),
                    ("SECRET-2", "ambiguous project"),
                    ("SECRET-3", "unknown project x"),
                    ("SECRET-4", "unknown project y"),
                    ("SECRET-b", "project write failed"),
                ],
                "applied": apply,
            }

        with (
            mock.patch.object(atlas_finding, "backfill_findings", return_value={}),
            mock.patch.object(atlas_memory, "migrate_global_to_projects", migrate),
        ):
            out = doctor_layout.fix_project_memory(self.repo)
        self.assertEqual(
            out[-1],
            "memory migration: moved 1, stamped 1, left 5 (1 no project tag, "
            "1 ambiguous project, 2 unknown project, 1 project write failed)",
        )
        self.assertNotIn("SECRET", "".join(out))

    def rows(self, owning):
        conn = atlas_db.connect()
        atlas_db.init(conn)
        self.addCleanup(conn.close)
        atlas_db.register_project(conn, self.repo)
        for name in ("frontend", "backend"):
            path = os.path.join(self.repo, name)
            os.makedirs(path)
            pid = atlas_db.register_project(conn, path)
            if name in owning:
                conn.execute(
                    "INSERT INTO runs(project_id,session_id,started_at) VALUES(?,?,1)",
                    (pid, name),
                )
        conn.commit()

    def fix(self):
        buf = io.StringIO()
        with (
            contextlib.redirect_stdout(buf),
            mock.patch.object(atlas_doctor.doctor_layout, "layout_refusal", return_value="x"),
        ):
            atlas_doctor.fix_layout_all(self.repo)
        return buf.getvalue()

    def test_rows_that_own_nothing_do_not_warn(self):
        self.rows(owning=())
        row = self.detail("project-identity")
        self.assertTrue(row["ok"], row)
        self.assertIn("2 with nothing to re-point", row["detail"])
        self.assertNotIn("--fix", row["detail"])
        self.assertIn(
            "FIX: project identity: rows re-pointed 0, nothing to re-point 2\n",
            self.fix(),
        )

    def test_only_owning_rows_count_as_repairable(self):
        self.rows(owning=("frontend",))
        row = self.detail("project-identity")
        self.assertFalse(row["ok"], row)
        self.assertIn("1 repairable (--fix re-points runs/facets)", row["detail"])
        out = self.fix()
        self.assertIn("FIX: project row " + os.path.join(self.repo, "frontend"), out)
        self.assertIn("rows re-pointed 1, nothing to re-point 1\n", out)
        self.assertTrue(self.detail("project-identity")["ok"])


class ProjectIdentityTest(LayoutBase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(doctor_layout, "_TEMP_PREFIXES", ())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.conn = atlas_db.connect()
        atlas_db.init(self.conn)
        self.addCleanup(self.conn.close)

    def test_classification_and_repoint_with_backup(self):
        sub = os.path.join(self.repo, "frontend")
        os.makedirs(sub)
        run_dir = os.path.join(self.repo, ".atlas", ".run")
        os.makedirs(run_dir)
        gone = os.path.join(self.tmp, "gone")
        wt = os.path.join(self.tmp, "x", "worktrees", "a")
        ids = {
            name: atlas_db.register_project(self.conn, p)
            for name, p in (
                ("root", self.repo),
                ("sub", sub),
                ("atlas", run_dir),
                ("gone", gone),
                ("wt", wt),
            )
        }
        for name in ("sub", "atlas", "gone"):
            self.conn.execute(
                "INSERT INTO runs(project_id,session_id,started_at) VALUES(?,?,1)",
                (ids[name], "s-" + name),
            )
        self.conn.execute(
            "INSERT INTO facets(session_id,project_id,created_at) VALUES('f-sub',?,1)",
            (ids["sub"],),
        )
        self.conn.commit()

        counts, _ = doctor_layout.check_project_identity(self.conn)
        self.assertEqual(
            counts,
            {"git_subdir": 1, "inside_atlas": 1, "worktree_temp": 1, "missing": 1},
        )

        changed = doctor_layout.fix_project_identity(self.conn, atlas_db.db_path())
        self.assertEqual(sorted(p for p, _ in changed), sorted([sub, run_dir]))
        pid = lambda sql: self.conn.execute(sql).fetchone()[0]  # noqa: E731
        self.assertEqual(
            pid("SELECT project_id FROM runs WHERE session_id='s-sub'"), ids["root"]
        )
        self.assertEqual(
            pid("SELECT project_id FROM runs WHERE session_id='s-atlas'"), ids["root"]
        )
        self.assertEqual(
            pid("SELECT project_id FROM runs WHERE session_id='s-gone'"), ids["gone"]
        )
        self.assertEqual(
            pid("SELECT project_id FROM facets WHERE session_id='f-sub'"), ids["root"]
        )
        backups = os.listdir(os.path.join(self.atlas_home, "backups"))
        self.assertEqual(len(backups), 1)
        self.assertTrue(backups[0].startswith("atlas-") and backups[0].endswith(".db"))
        # second run: nothing left to re-point, no second backup
        self.assertEqual(
            doctor_layout.fix_project_identity(self.conn, atlas_db.db_path()), []
        )

    def test_check_is_read_only(self):
        atlas_db.register_project(self.conn, os.path.join(self.repo, "frontend"))
        before = self.conn.total_changes
        doctor_layout.check_project_identity(self.conn)
        self.assertEqual(self.conn.total_changes, before)


class GitWorktreeGuardTest(LayoutBase):
    """A repo that tracks .atlas/ and keeps linked worktrees in .atlas/wt/."""

    def git(self, *args, cwd=None):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=cwd or self.repo,
            check=True,
            capture_output=True,
        )

    def setUp(self):
        super().setUp()
        shutil.rmtree(os.path.join(self.repo, ".git"))  # replace the fake .git
        self.git("init", "-q")
        touch(os.path.join(self.repo, ".atlas", "keep.txt"))
        self.git("add", "-A")
        self.git("commit", "-qm", "init")
        self.wt = os.path.join(self.repo, ".atlas", "wt", "w1")
        self.git("worktree", "add", "-q", self.wt, "-b", "w1")

    def test_worktree_own_atlas_is_not_moved_from_main_root(self):
        self.assertTrue(os.path.isdir(os.path.join(self.wt, ".atlas")))
        self.assertEqual(self.kinds(), [])

    def test_worktree_own_atlas_is_not_moved_from_worktree_root(self):
        self.assertEqual(self.kinds(self.wt), [])

    def test_untracked_stray_is_still_archived(self):
        touch(os.path.join(self.repo, "plugins", "x", ".atlas", "a"))
        self.assertEqual(self.kinds(), [("stray", "plugins/x/.atlas")])
        moves = doctor_layout.fix_atlas_layout(
            doctor_layout.check_atlas_layout(self.repo), self.repo, today=TODAY
        )
        self.assertEqual([m["status"] for m in moves], ["moved"])

    def test_dir_with_tracked_files_is_never_moved(self):
        touch(os.path.join(self.repo, "plugins", "y", ".atlas", "t"))
        self.git("add", "-f", "plugins/y/.atlas/t")
        self.assertEqual(self.kinds(), [])


class ReportPathsTest(LayoutBase):
    """The SessionStart line goes into the model context: no absolute home
    path, project strays first, at most five paths."""

    def line(self):
        return doctor_layout.hook_layout(self.repo)

    def seed_home_run(self):
        run = os.path.join(self.atlas_home, ".run")
        for name in ("board", "findings.json", "todos.json"):
            touch(os.path.join(run, name, "x") if name == "board" else os.path.join(run, name))

    def test_home_run_paths_print_with_tilde_never_the_absolute_home(self):
        self.seed_home_run()
        touch(os.path.join(self.repo, "sub", ".atlas", "a"))
        line = self.line()
        self.assertNotIn(self.home, line)
        self.assertNotIn(os.path.realpath(self.home), line)
        self.assertIn("~/.atlas/.run/findings.json", line)

    def test_project_strays_are_listed_before_home_run_files(self):
        self.seed_home_run()
        touch(os.path.join(self.repo, "sub", ".atlas", "a"))
        self.assertIn(
            "4 misplaced .atlas path(s): sub/.atlas, ~/.atlas/.run/board, "
            "~/.atlas/.run/findings.json, ~/.atlas/.run/todos.json; run",
            self.line(),
        )

    def test_home_run_files_do_not_push_project_strays_past_the_cap(self):
        self.seed_home_run()
        for i in range(4):
            touch(os.path.join(self.repo, f"p{i}", ".atlas", "a"))
        self.assertIn(
            "7 misplaced .atlas path(s): p0/.atlas, p1/.atlas, p2/.atlas, "
            "p3/.atlas, ~/.atlas/.run/board (+2 more); run",
            self.line(),
        )


class NonProjectRootTest(LayoutBase):
    """Layout repair never runs with HOME (or another non-project root) as the
    project: the walk would treat every project below it as a stray."""

    def setUp(self):
        super().setUp()
        self.data = os.path.join(self.home, "Documents", "notes", ".atlas", "a")
        touch(self.data)

    def test_check_does_not_walk_a_non_project_root(self):
        with mock.patch.object(
            doctor_layout.os, "walk", side_effect=AssertionError("walked")
        ):
            self.assertEqual(doctor_layout.check_atlas_layout(self.home), [])

    def test_fix_refuses_findings_handed_in_for_a_non_project_root(self):
        finding = {
            "kind": "stray",
            "path": os.path.dirname(self.data),
            "root": self.home,
            "archive_base": os.path.join(self.atlas_home, "archive"),
            "rel": "Documents/notes/.atlas",
        }
        moves = doctor_layout.fix_atlas_layout([finding], self.home, today=TODAY)
        self.assertEqual([m["status"] for m in moves], ["skipped"])
        self.assertIn("run it from inside a project", moves[0]["reason"])
        self.assertTrue(os.path.exists(self.data))

    def test_fix_entry_prints_one_refusal_line_and_touches_nothing(self):
        buf = io.StringIO()
        with (
            contextlib.redirect_stdout(buf),
            mock.patch.object(doctor_layout, "fix_docs_naming") as docs,
            mock.patch.object(doctor_layout, "fix_project_memory") as memory,
        ):
            atlas_doctor.fix_layout_all(self.home)
        self.assertEqual(
            buf.getvalue(),
            "FIX: layout repair skipped: ~ is a home, Downloads or temp folder, "
            "not a project; run it from inside a project\n",
        )
        docs.assert_not_called()
        memory.assert_not_called()
        self.assertTrue(os.path.exists(self.data))

    REFUSAL = (
        "not applicable (n/a): ~ is a home, Downloads or temp folder, "
        "not a project; run it from inside a project"
    )

    def test_checks_at_a_non_project_root_are_not_applicable_not_passed(self):
        # the tree is never walked, so "all runtime state is at the project
        # root" would be a claim about nothing; --fix refuses this root too
        with mock.patch.object(
            doctor_layout, "docs_naming_violations", return_value=[("a", "b")] * 2
        ):
            rows = {r["check"]: r for r in atlas_doctor.layout_checks(self.home)}
        for cid in ("atlas-layout", "docs-naming"):
            self.assertEqual((cid, rows[cid]["detail"]), (cid, self.REFUSAL))
            self.assertTrue(atlas_doctor._not_applicable(rows[cid]), cid)

    def test_hook_at_a_non_project_root_never_advises_a_fix_that_refuses(self):
        with mock.patch.object(
            doctor_layout, "docs_naming_violations", return_value=[("a", "b")] * 2
        ):
            lines = atlas_doctor.hook_layout_notes(self.home)
        self.assertEqual([ln for ln in lines if "docs naming" in ln or "layout" in ln], [])

    def test_destination_is_never_inside_the_source_being_moved(self):
        # a non-git project: the stray's own folder resolves as its project
        # root, so its archive would sit inside the directory being moved
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(os.path.join(plain, ".atlas"))
        data = os.path.join(plain, "sub", ".atlas", "evidence", "e1.md")
        touch(data)
        found = doctor_layout.check_atlas_layout(plain)
        self.assertEqual([f["kind"] for f in found], ["stray"])
        # check_atlas_layout now picks the home archive for this case; a finding
        # built by hand with an archive base inside the stray must still be refused
        found[0]["archive_base"] = os.path.join(plain, "sub", ".atlas", "archive")
        with mock.patch.object(doctor_layout.shutil, "move") as move:
            moves = doctor_layout.fix_atlas_layout(found, plain, today=TODAY)
        move.assert_not_called()
        self.assertEqual(
            [(m["status"], m["reason"]) for m in moves],
            [("skipped", "archive destination is inside the source")],
        )
        self.assertTrue(os.path.exists(data))


class PartialMoveTest(LayoutBase):
    def test_copy_failing_midway_leaves_source_whole_and_no_partial_archive(self):
        import errno

        src = os.path.join(self.repo, "frontend", ".atlas")
        touch(os.path.join(src, "a"), "one")
        touch(os.path.join(src, "b"), "two")
        real_copyfile = shutil.copyfile
        copied = []

        def copyfile(s, d, **kw):
            if copied:
                raise OSError("disk full")
            copied.append(s)
            return real_copyfile(s, d, **kw)

        with (
            mock.patch.object(os, "rename", side_effect=OSError(errno.EXDEV, "xdev")),
            mock.patch.object(shutil, "copyfile", copyfile),
        ):
            moves = doctor_layout.fix_atlas_layout(
                doctor_layout.check_atlas_layout(self.repo), self.repo, today=TODAY
            )
        self.assertEqual(len(copied), 1)  # the copy really started
        self.assertEqual(moves[0]["status"], "error")
        self.assertEqual(sorted(os.listdir(src)), ["a", "b"])
        self.assertFalse(os.path.lexists(moves[0]["dest"]))


if __name__ == "__main__":
    unittest.main()
