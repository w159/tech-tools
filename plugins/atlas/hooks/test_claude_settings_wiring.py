"""Global Claude settings check wired into SessionStart boot (report only) and `atlas_doctor.py --fix` (repair)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HOOKS)
SCRIPTS = os.path.join(PLUGIN, "scripts")
sys.path.insert(0, SCRIPTS)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_claude_settings as acs  # noqa: E402


class WiringTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="atlas-cs-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.cfg = os.path.join(self.tmp, "cfg")
        self.proj = os.path.join(self.tmp, "proj")
        for d in (self.home, self.cfg, self.proj):
            os.makedirs(d)
        subprocess.run(["git", "-C", self.proj, "init", "-q"], check=True)
        self.settings = os.path.join(self.cfg, "settings.json")
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_CLAUDE_SETTINGS"}
        env.update(HOME=self.home, CLAUDE_CONFIG_DIR=self.cfg, ATLAS_HOME=os.path.join(self.home, ".atlas"),
                   ATLAS_DB=os.path.join(self.home, "atlas.db"), CLAUDE_PLUGIN_ROOT=PLUGIN)
        env.pop("ATLAS_HARNESS", None)
        self.env = env

    def _write(self, data):
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _boot(self):
        payload = json.dumps({"session_id": "s-cs", "cwd": self.proj, "hook_event_name": "SessionStart",
                              "source": "startup"})
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "session_boot.py")], input=payload, text=True,
                           env=self.env, capture_output=True, timeout=60, check=False)
        return r.stdout

    def test_boot_reports_drift_and_never_writes(self):
        self._write({"theme": "dark"})
        with open(self.settings, "rb") as f:
            before = f.read()
        out = self._boot()
        self.assertIn("Claude settings drift", out)
        with open(self.settings, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual([n for n in os.listdir(self.cfg) if n.startswith("settings")], ["settings.json"])

    def test_boot_compliant_has_adapt_line_and_no_drift(self):
        self._write(acs.load_desired())
        out = self._boot()
        self.assertIn("DECISION NEEDED:", out)
        self.assertNotIn("Claude settings drift", out)
        ctx = json.loads(out).get("hookSpecificOutput", {}).get("additionalContext", "") if out.strip() else ""
        self.assertLess(len(ctx.encode()), 3500 + 200)

    def test_doctor_fix_merges_and_keeps_other_keys(self):
        self._write({"theme": "dark", "permissions": {"deny": ["Bash(rm *)"]}})
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "atlas_doctor.py"), "--fix"], cwd=self.proj,
                           env=self.env, text=True, capture_output=True, timeout=300, check=False)
        self.assertIn("FIX: claude-settings:", r.stdout, r.stdout[-800:] + r.stderr[-500:])
        self.assertEqual(acs.check(self.settings)["status"], "ok")
        with open(self.settings, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["theme"], "dark")
        self.assertIn("Bash(rm *)", data["permissions"]["deny"])


if __name__ == "__main__":
    unittest.main()
