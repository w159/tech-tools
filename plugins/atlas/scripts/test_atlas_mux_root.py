#!/usr/bin/env python3
"""atlas_mux._root agrees with the Stop gate's root (a linked worktree maps to the main checkout), and the
gate's (s) count ignores tmux seat rows (wave_id = team id) so only Agent/Task dispatches count."""
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "hooks"))
import _test_isolation  # noqa: F401,E402

import atlas_db  # noqa: E402
import atlas_mux  # noqa: E402
import atlas_paths  # noqa: E402
import completion_gate as _hook_entry  # noqa: E402,F401  (registers the core module)
import completion_gate_core as gate  # noqa: E402

_GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
}
SID = "s-root-test-0001"


class MuxRootTests(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        p = mock.patch.dict(os.environ, _GIT_ENV)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("ATLAS_PROJECT_ROOT", None)
        self.main = os.path.join(self.tmp, "main")
        os.mkdir(self.main)
        self.git(self.main, "init", "-q", "-b", "main")
        pathlib.Path(self.main, "f").write_text("x")
        self.git(self.main, "add", ".")
        self.git(self.main, "commit", "-q", "-m", "i")
        self.wt = os.path.join(self.tmp, "wt")
        r = self.git(self.main, "worktree", "add", "-q", self.wt, "-b", "wk")
        if r.returncode:
            self.skipTest(f"git worktree add failed: {r.stderr}")

    def git(self, cwd, *a):
        return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)

    def test_root_maps_worktree_cwd_to_main_and_gate_finds_team(self):
        cwd = os.getcwd()
        os.chdir(self.wt)
        self.addCleanup(os.chdir, cwd)
        root = atlas_mux._root(types.SimpleNamespace(root=None))
        self.assertEqual(os.path.realpath(root), self.main)
        # the record a spawn writes under _root is the one the gate's root reads
        d = atlas_mux._team_dir(root)
        d.mkdir(parents=True)
        (d / "t1.json").write_text(
            json.dumps({"team_id": "t1", "source": {"session": SID}, "members": [{"name": "a", "role": "implementer"}]})
        )
        gate_root = atlas_paths.project_root(self.wt)  # what the gate resolves from the same cwd
        recs = gate._team_records(gate_root, SID)
        self.assertEqual([r["id"] for r in recs], ["t1"])

    def test_explicit_root_in_worktree_maps_too(self):
        self.assertEqual(os.path.realpath(atlas_mux._root(types.SimpleNamespace(root=self.wt))), self.main)

    def test_plain_dir_unchanged(self):
        plain = os.path.join(self.tmp, "plain")
        os.mkdir(plain)
        self.assertEqual(atlas_mux._root(types.SimpleNamespace(root=plain)), plain)

    def _dry_run(self, cwd):
        """spawn-team --dry-run run with `cwd` as the process directory; returns the emitted JSON."""
        old = os.getcwd()
        os.chdir(cwd)
        self.addCleanup(os.chdir, old)
        args = atlas_mux._parser().parse_args(
            ["spawn-team", "--role", "explorer", "--class", "audit", "--effort", "low", "--task", "noop",
             "--dry-run", "--json"]
        )
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ATLAS_MUX_WORKER_CMD": "true"}), contextlib.redirect_stdout(buf):
            atlas_mux.cmd_spawn_team(args)
        return json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_spawn_team_from_worktree_keeps_seat_dir_and_records_under_main(self):
        out = self._dry_run(self.wt)
        self.assertEqual(os.path.realpath(out["team"]["workdir"]), self.wt)
        rec_path = pathlib.Path(out["record"])
        self.assertEqual(os.path.realpath(rec_path.parent), os.path.join(self.main, ".atlas", ".run", "teams"))
        # the gate reads that record from its own root
        rec_path.parent.mkdir(parents=True)
        rec_path.write_text(json.dumps({**out["team"], "source": {"session": SID}}))
        recs = gate._team_records(atlas_paths.project_root(self.wt), SID)
        self.assertEqual([r["id"] for r in recs], [out["team"]["team_id"]])

    def test_launch_member_passes_workdir_as_seat_cwd(self):
        rec = {"team_id": "tw1", "worktrees": {}, "workdir": self.wt, "members": []}
        member = {"name": "explorer-1", "role": "explorer"}
        seen = {}
        d = pathlib.Path(self.tmp, "teams")
        d.mkdir()
        with mock.patch.object(atlas_mux, "cmd_spawn", lambda ns: seen.update(cwd=ns.cwd, root=ns.root) or 0), \
                mock.patch.object(atlas_mux, "team_brief", return_value="b"), \
                mock.patch.object(atlas_mux, "seat_model", return_value=None):
            atlas_mux._launch_member(rec, member, self.main, "claude", d / "tw1.json", "c", "lead")
        self.assertEqual(seen, {"cwd": self.wt, "root": self.main})

    def test_pane_for_record_without_workdir_falls_back_to_state_root(self):
        # a record written before work directories were recorded has no "workdir" key
        rec = {"team_id": "told2", "worktrees": {}, "members": []}
        member = {"name": "explorer-1", "role": "explorer"}
        d = pathlib.Path(self.tmp, "teams")
        d.mkdir()
        seen = {}
        with mock.patch.object(atlas_mux, "cmd_spawn", lambda ns: seen.update(cwd=ns.cwd) or 0), \
                mock.patch.object(atlas_mux, "team_brief", return_value="b"), \
                mock.patch.object(atlas_mux, "seat_model", return_value=None):
            atlas_mux._launch_member(rec, member, self.main, "claude", d / "told2.json", "c", "lead")
        self.assertEqual(seen["cwd"], self.main)
        # the pane builder itself tolerates no cwd at all (direct call)
        panes = []
        args = types.SimpleNamespace(
            run="r1", name="w1", harness="claude", agent="implementer", prompt_file="/dev/null", model=None,
            effort=None, thinking=None, agents_dir=None, permission_mode=None, tools_profile=None,
            command_override=None, omp_extension=None, root=self.main, cwd=None, team=None, provider=None,
        )
        with mock.patch.object(atlas_mux, "transport", return_value="tmux"), \
                mock.patch.object(atlas_mux, "_open_window", lambda s, n, pane, team=None: panes.append(pane)), \
                mock.patch.object(atlas_mux, "with_token_file", lambda r, n, p: p), \
                mock.patch.object(atlas_mux, "_tier", lambda h, role, d, model, level: (model or "sonnet", level, "", None)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(atlas_mux._spawn_registered(args, self.main, None), 0)
        self.assertIn(self.main, panes[0])

    def test_wait_finds_record_that_exists_only_under_worktree(self):
        d = atlas_mux._team_dir(self.wt)
        d.mkdir(parents=True)
        (d / "told.json").write_text(json.dumps({"team_id": "told", "members": [{"name": "a", "role": "explorer"}]}))
        seen = {}
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.wt)
        with mock.patch.object(atlas_mux, "_wait_team", lambda a, root, rec: seen.update(root=root) or 0):
            rc = atlas_mux.cmd_wait(types.SimpleNamespace(root=None, team="told"))
        self.assertEqual(rc, 0)
        self.assertEqual(os.path.realpath(seen["root"]), self.wt)


class SeatRowTests(unittest.TestCase):
    def test_seat_rows_not_counted_as_inprocess(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        db = os.path.join(tmp, "a.db")
        with mock.patch.dict(os.environ, {"ATLAS_DB": db}):
            c = atlas_db.connect(db)
            atlas_db.init(c, backfill=False)
            rid = atlas_db.start_run(c, 1, SID)
            for t in ("implementer", "implementer"):
                atlas_db.log_dispatch(c, rid, t, "sonnet", "t1abc12")  # seat rows
            atlas_db.log_dispatch(c, rid, "implementer", "sonnet", "w1")  # Agent row
            atlas_db.log_dispatch(c, rid, "implementer", "sonnet")  # Agent row, no wave
            c.commit()
            c.close()
            self.assertEqual(gate._inprocess_working_dispatches(SID), 2)


if __name__ == "__main__":
    unittest.main()
