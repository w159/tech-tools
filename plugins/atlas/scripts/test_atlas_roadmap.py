"""Tests for atlas_roadmap.py reconcile (moves done ROADMAP items to CHANGELOG)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "atlas_roadmap.py"
sys.path.insert(0, str(HERE.parent / "hooks"))
import completion_gate_core as gate  # noqa: E402

ROADMAP = """# Roadmap

## Now
- [x] Ship the widget
- [ ] Build the gadget
- [done] Fix the thing

Wire the sprocket
status: done

| Item | Status |
|------|--------|
| Alpha | done |
| Beta | planned |

## Later
- keep me
"""


def run(root, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "reconcile", "--root", str(root), *args],
        capture_output=True, text=True,
    )


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "docs").mkdir()
        self.rm = self.root / "docs" / "ROADMAP.md"
        self.cl = self.root / "docs" / "CHANGELOG.md"
        self.rm.write_text(ROADMAP, encoding="utf-8")
        self.cl.write_text("# Changelog\n\n## old\n- earlier\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_moves_done_items(self):
        self.assertFalse(gate._check_roadmap_reconciled(self.root))
        r = run(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("4 moved", r.stdout)
        rm = self.rm.read_text(encoding="utf-8")
        self.assertNotIn("Ship the widget", rm)
        self.assertNotIn("Alpha", rm)
        self.assertNotIn("status: done", rm)
        for keep in ("# Roadmap", "## Now", "Build the gadget", "Beta", "keep me", "| Item | Status |"):
            self.assertIn(keep, rm)
        cl = self.cl.read_text(encoding="utf-8")
        self.assertTrue(cl.startswith("# Changelog\n"))
        self.assertLess(cl.index("Ship the widget"), cl.index("## old"))
        self.assertIn("- Ship the widget (moved from ROADMAP)", cl)
        self.assertIn("- Fix the thing (moved from ROADMAP)", cl)
        self.assertIn("- Wire the sprocket (moved from ROADMAP)", cl)
        self.assertIn("Alpha", cl)
        self.assertNotIn("[x]", cl)
        self.assertTrue(gate._check_roadmap_reconciled(self.root))
        self.assertTrue(gate._check_changelog(self.root))

    def test_idempotent(self):
        run(self.root)
        rm, cl = self.rm.read_text(), self.cl.read_text()
        r = run(self.root)
        self.assertEqual(r.returncode, 0)
        self.assertIn("0 moved", r.stdout)
        self.assertEqual(rm, self.rm.read_text())
        self.assertEqual(cl, self.cl.read_text())

    def test_dry_run_writes_nothing(self):
        r = run(self.root, "--dry-run")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Ship the widget", r.stdout)
        self.assertEqual(self.rm.read_text(), ROADMAP)
        self.assertNotIn("moved from ROADMAP", self.cl.read_text())

    def test_json(self):
        r = run(self.root, "--json", "--dry-run")
        data = json.loads(r.stdout)
        self.assertEqual(data["moved"], 4)

    def test_missing_roadmap(self):
        self.rm.unlink()
        r = run(self.root)
        self.assertEqual(r.returncode, 0)
        self.assertIn("0 moved", r.stdout)

    def test_creates_missing_changelog(self):
        self.cl.unlink()
        r = run(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(moved from ROADMAP)", self.cl.read_text())


if __name__ == "__main__":
    unittest.main()
