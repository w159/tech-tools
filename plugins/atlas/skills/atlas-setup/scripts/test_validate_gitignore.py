"""Tests for validate_gitignore.sh: banned-Unicode FAIL names the line; -h prints usage."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "validate_gitignore.sh"


def run(*args):
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True)


class ValidateGitignoreTests(unittest.TestCase):
    def test_banned_unicode_fail_names_the_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp, ".gitignore")
            f.write_text("*\n# ok\n# bad \u2014 dash\n", encoding="utf-8")
            r = run(str(f))
        self.assertEqual(r.returncode, 1)
        self.assertIn("banned Unicode", r.stderr)
        self.assertIn("line(s): 3", r.stderr)

    def test_help_prints_usage_and_exits_zero(self):
        for flag in ("-h", "--help"):
            r = run(flag)
            self.assertEqual(r.returncode, 0)
            self.assertIn("usage:", r.stdout)


if __name__ == "__main__":
    unittest.main()
