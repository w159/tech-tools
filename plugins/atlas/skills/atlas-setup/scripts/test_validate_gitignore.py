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

    def _validate(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp, ".gitignore")
            f.write_text(body, encoding="utf-8")
            return run(str(f))

    def test_bare_dir_allow_with_nothing_under_it_fails(self):
        r = self._validate("*\n!docs/\n!docs/**\n!scripts/\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("'!scripts/' has no", r.stderr)

    def test_dir_allow_with_glob_or_selective_children_passes_pairing(self):
        r = self._validate(
            "*\n!docs/\n!docs/**\n!scripts/\n!scripts/gate.sh\n"
            "!.atlas/\n!.atlas/.run/\n!.atlas/.run/findings.json\n"
            "!.atlas/evidence/\n!.atlas/evidence/**\n")
        self.assertNotIn("has no", r.stderr)
        self.assertNotIn("lacks paired", r.stderr)

    def test_sibling_prefix_does_not_count_as_child(self):
        r = self._validate("*\n!docs/\n!docs/**\n!scripts/\n!scripts-old/x\n")
        self.assertIn("'!scripts/' has no", r.stderr)

    def test_env_template_allows_do_not_trip_secret_check(self):
        r = self._validate(
            "*\n!.env.template\n!**/.env.example\n!config/.env.sample\n")
        self.assertNotIn("leak secrets", r.stderr)

    def test_env_reincludes_fail_secret_check(self):
        for rule in ("!**/.env", "!*.env", "!.env.*", "!**/.env.local", "!.env"):
            with self.subTest(rule=rule):
                r = self._validate(f"*\n{rule}\n")
                self.assertEqual(r.returncode, 1)
                self.assertIn("leak secrets", r.stderr)

    def test_seed_ignores_atlas_locks_but_not_package_lockfiles(self):
        seed = SCRIPT.parent.parent / "templates" / "gitignore.seed"
        self.assertIn(".atlas/**/*.lock", seed.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            Path(tmp, ".gitignore").write_text(seed.read_text(encoding="utf-8"), encoding="utf-8")

            def rule(p):
                # The seed's top-level deny-all may still ignore a root lockfile; only the .lock rule matters here.
                r = subprocess.run(["git", "-C", tmp, "check-ignore", "-v", p], capture_output=True, text=True)
                return r.stdout

            self.assertIn(".atlas/**/*.lock", rule(".atlas/memory/x.json.lock"))
            self.assertIn(".atlas/**/*.lock", rule(".atlas/memory/MEMORY.md.lock"))
            for p in ("package-lock.json", "mcp_servers/cipp-mcp/package-lock.json", "bun.lock", "uv.lock"):
                self.assertNotIn(".atlas/**/*.lock", rule(p))

    def test_help_prints_usage_and_exits_zero(self):
        for flag in ("-h", "--help"):
            r = run(flag)
            self.assertEqual(r.returncode, 0)
            self.assertIn("usage:", r.stdout)


if __name__ == "__main__":
    unittest.main()
