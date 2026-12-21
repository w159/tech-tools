"""S6: self-improvement must not edit gate code unattended.

Spec docs/plans/2026-12-21-phase-gates.md S6. atlas_selffix routes a worker branch that
touched hooks/, contracts/ or scripts/atlas_phase*.py to the `review` state (a human decides)
instead of auto-verifying it. atlas_doctor.apply_fixes, atlas_lessons and atlas_trials never
write under those paths (pins: they are already safe).
"""

import os as _os
import sys as _sys

_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "scripts"))
import _test_isolation  # noqa: F401,E402

import json  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

import atlas_doctor  # noqa: E402
import atlas_lessons  # noqa: E402
import atlas_selffix as sf  # noqa: E402
import atlas_trials  # noqa: E402

GATE_PATHS = [
    "plugins/atlas/hooks/phase_gate.py",
    "plugins/atlas/hooks/completion_gate_core.py",
    "plugins/atlas/contracts/operating-contract.json",
    "plugins/atlas/scripts/atlas_phase.py",
    "plugins/atlas/scripts/atlas_phase_extra.py",
]
EXTRA_GATE_PATHS = [
    "plugins/atlas/scripts/atlas_mux.py",
    "plugins/atlas/scripts/atlas_gates.py",
    "plugins/atlas/scripts/atlas_selffix.py",
    "plugins/atlas/scripts/atlas_quality.py",
    "plugins/atlas/mod/data/ledger.ts",
]
PLAIN_PATH ="plugins/atlas/scripts/atlas_other.py"


def _is_gate_path(rel):
    rel = rel.replace("\\", "/")
    return (
        "/hooks/" in "/" + rel
        or "/contracts/" in "/" + rel
        or Path(rel).name.startswith("atlas_phase")
    )


def _snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def _changed(before, after):
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def _infra_with_diff(diff_out):
    def fake(args, cwd, timeout=120):
        if args[:2] == ["diff", "--name-only"]:
            return 0, diff_out
        if args[:2] == ["config", "core.hooksPath"]:
            return 1, ""
        raise AssertionError(args)

    with mock.patch.object(sf, "_git", fake):
        return sf._infra_paths("/top", "/wt", "br")


def test_selffix_routes_gate_paths_to_review():
    """A finding whose changed paths are gate code is held for review (never auto-dispatched)."""
    flagged = _infra_with_diff("\n".join(GATE_PATHS + [PLAIN_PATH]))
    assert flagged == GATE_PATHS, flagged  # exactly the gate paths, in diff order, not the plain one


class SelffixGateReview(unittest.TestCase):
    def test_each_gate_path_alone_is_flagged(self):
        for p in GATE_PATHS:
            with self.subTest(path=p):
                self.assertEqual(_infra_with_diff(p), [p])

    def test_files_holding_gate_logic_are_flagged(self):
        """The mux spawn check, shared gate helpers, this guard, the quality gate and the
        status ledger all hold gate logic; each goes to review."""
        for p in EXTRA_GATE_PATHS:
            with self.subTest(path=p):
                self.assertEqual(_infra_with_diff(p), [p])

    def test_plain_script_is_not_flagged(self):
        """Pin: ordinary code still auto-verifies; the guard is not a blanket review."""
        self.assertEqual(_infra_with_diff(PLAIN_PATH), [])

    def test_real_git_branch_touching_gate_code_is_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            top = Path(td) / "repo"
            top.mkdir()

            def git(*a):
                r = subprocess.run(["git", *a], cwd=top, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)

            git("init", "-q", "-b", "main")
            git("config", "user.email", "t@example.invalid")
            git("config", "user.name", "t")
            (top / "README").write_text("x\n")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            git("checkout", "-q", "-b", "fix")
            for p in GATE_PATHS + [PLAIN_PATH]:
                f = top / p
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("x\n")
            git("add", "-A")
            git("commit", "-q", "-m", "worker change")
            git("checkout", "-q", "main")
            self.assertEqual(sorted(sf._infra_paths(str(top), str(top), "fix")), sorted(GATE_PATHS))


class OtherWritersStayOutOfGateCode(unittest.TestCase):
    """Pins: these writers are already safe today; the tests keep them so."""

    def test_doctor_apply_fixes_writes_no_gate_path(self):
        with tempfile.TemporaryDirectory() as td:
            plugins = Path(td) / "plugins"
            omp = Path(td) / "omp"
            (plugins / "cache" / "mkt" / "atlas" / "1.0.0").mkdir(parents=True)
            (plugins / "cache" / "mkt" / "atlas" / "0.9.0" / "hooks").mkdir(parents=True)
            (plugins / "cache" / "mkt" / "atlas" / "0.9.0" / "hooks" / "stale.py").write_text("x\n")
            omp.mkdir()
            clone = Path(td) / "clone"  # no .git: apply_fixes skips the git steps but reads the version
            (clone / "plugins" / "atlas" / ".claude-plugin").mkdir(parents=True)
            (clone / "plugins" / "atlas" / ".claude-plugin" / "plugin.json").write_text('{"version": "1.0.0"}')
            (plugins / "known_marketplaces.json").write_text(
                json.dumps({"mkt": {"source": {"source": "github", "repo": "someone/else"}}})
            )
            ctx = {
                "expected_repo": "owner/repo",
                "mkt_name": "mkt",
                "key": "atlas@mkt",
                "reg": {"installPath": str(plugins / "cache" / "mkt" / "atlas" / "1.0.0"), "version": "1.0.0"},
                "clone": str(clone),
                "stale_assets": [],
            }
            before = _snapshot(td)
            with mock.patch.object(atlas_doctor, "PLUGINS_DIR", str(plugins)), mock.patch.object(
                atlas_doctor, "_omp_plugins_dir", lambda: str(omp)
            ), mock.patch.object(atlas_doctor, "record_maintenance", lambda *a, **k: None):
                atlas_doctor.apply_fixes(ctx, trash_stamp=1)
            changed = _changed(before, _snapshot(td))
            self.assertTrue(changed, "apply_fixes should have repointed the marketplace file")
            written = [c for c in changed if c in _snapshot(td)]  # moved-away files do not count as written
            self.assertEqual([c for c in written if _is_gate_path(c) and "trash" not in c], [], written)

    def test_lessons_write_no_gate_path(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "proj"
            rundir = Path(td) / "run"
            root.mkdir()
            rundir.mkdir()
            before = _snapshot(td)
            atlas_lessons.note_failure(rundir, "w1", "FAILED plugins/atlas/hooks/test_x.py::t - boom")
            atlas_lessons.record_shown(rundir, {"w1": ["abc"]})
            atlas_lessons._save(
                atlas_lessons.store_path(root),
                [{"id": "a1", "test": "plugins/atlas/hooks/test_x.py::t", "text": "boom"}],
            )
            changed = _changed(before, _snapshot(td))
            self.assertTrue(changed)
            self.assertEqual([c for c in changed if _is_gate_path(c)], [], changed)

    def test_trials_write_no_gate_path(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "proj"
            root.mkdir()
            before = _snapshot(td)
            atlas_trials.sync(root, [{"text": "run the full check before you claim done", "kind": "other"}])
            changed = _changed(before, _snapshot(td))
            self.assertTrue(changed)
            self.assertEqual([c for c in changed if _is_gate_path(c)], [], changed)
            for c in changed:
                self.assertTrue(c.startswith(".atlas") or c.startswith("proj/.atlas"), c)


if __name__ == "__main__":
    unittest.main()
