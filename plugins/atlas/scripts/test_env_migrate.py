"""R135: migrate_credentials.py moves pluginConfigs options into ~/.config/atlas/atlas.env."""
import _test_isolation  # noqa: F401  (must be first)
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ENV_DIR = Path(__file__).resolve().parent.parent.parent / "armada" / "mcp" / "_env"
SCRIPT = ENV_DIR / "migrate_credentials.py"


class MigrateCredentials(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        (self.home / ".claude").mkdir()
        cfg = {"pluginConfigs": {"armada@tech-tools": {"options": {
            "auvik_api_key": "SECRET-KEY", "auvik_username": "bob", "auvik_region": ""}}}}
        (self.home / ".claude" / "settings.json").write_text(json.dumps(cfg))
        self.envfile = self.home / ".config" / "atlas" / "atlas.env"

    def run_script(self, *args):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home)}
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=env,
                              capture_output=True, text=True, timeout=30)

    def test_dry_run_writes_nothing_and_hides_values(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.envfile.exists())
        self.assertIn("AUVIK_API_KEY", r.stdout)
        self.assertNotIn("SECRET-KEY", r.stdout + r.stderr)

    def test_apply_writes_chmod_600_and_skips_blank_and_existing(self):
        self.envfile.parent.mkdir(parents=True)
        self.envfile.write_text("AUVIK_USERNAME=keep\n")
        r = self.run_script("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = self.envfile.read_text()
        self.assertIn("AUVIK_API_KEY=SECRET-KEY", text)
        self.assertIn("AUVIK_USERNAME=keep", text)
        self.assertNotIn("AUVIK_USERNAME=bob", text)
        self.assertNotIn("AUVIK_REGION", text)
        self.assertEqual(stat.S_IMODE(self.envfile.stat().st_mode), 0o600)
        self.assertNotIn("SECRET-KEY", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
