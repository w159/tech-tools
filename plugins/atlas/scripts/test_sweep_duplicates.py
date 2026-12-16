"""Sweep historical-duplicate detection and the contributor reply kit."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _test_isolation  # noqa: E402,F401
import sweep_duplicates  # noqa: E402

ITEMS = {
    "gh-12": {"title": "Hook crashes on raw control characters in payload", "status": "closed", "fix_ref": "PR #40"},
    "gh-20": {"title": "Dashboard port already in use", "status": "open"},
}


class DuplicateTest(unittest.TestCase):
    def test_finds_reworded_duplicate(self):
        hits = sweep_duplicates.find_duplicates("Hook crash: control characters in the payload", ITEMS)
        self.assertEqual([h["id"] for h in hits], ["gh-12"])

    def test_unrelated_title_has_no_match(self):
        self.assertEqual(sweep_duplicates.find_duplicates("Add dark theme to statusline", ITEMS), [])

    def test_exclude_self_id(self):
        hits = sweep_duplicates.find_duplicates("Dashboard port already in use", ITEMS, exclude="gh-20")
        self.assertEqual(hits, [])

    def test_reply_names_prior_item_and_fix(self):
        hit = sweep_duplicates.find_duplicates("Hook crash: control characters in the payload", ITEMS)[0]
        text = sweep_duplicates.reply_for("alice", hit)
        self.assertIn("@alice", text)
        self.assertIn("gh-12", text)
        self.assertIn("PR #40", text)

    def test_reply_for_open_duplicate_has_no_fix_claim(self):
        hit = {"id": "gh-20", "status": "open", "score": 1.0}
        self.assertNotIn("fixed", sweep_duplicates.reply_for("bob", hit))


class SweepSkillWiringTest(unittest.TestCase):
    def test_run_phases_calls_the_duplicate_check(self):
        doc = Path(__file__).resolve().parents[1] / "skills/atlas-brainstorm/references/sweep/run-phases.md"
        self.assertIn("sweep_duplicates.py", doc.read_text())

    def test_cli_prints_reply_for_a_duplicate(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            state = Path(d, "state.json")
            state.write_text(json.dumps({"items": ITEMS}))
            import contextlib
            import io

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = sweep_duplicates.main(["--state", str(state), "--title", "Hook crash: control characters in the payload", "--author", "al"])
        out = json.loads(buf.getvalue())
        self.assertEqual(rc, 0)
        self.assertIn("gh-12", out["reply"])


if __name__ == "__main__":
    unittest.main()
