#!/usr/bin/env python3
"""atlas_claude_settings: check and repair the global Claude Code settings Atlas expects.

Every test works on a temp settings.json; nothing reads or writes the real ~/.claude."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_claude_settings as acs  # noqa: E402

DATA = SCRIPTS.parent / "contracts" / "claude-global-settings.json"
SCREENSHOT_DENY = [
    "EnterPlanMode", "ExitPlanMode", "DesignSync", "NotebookEdit", "SendMessage", "PushNotification",
    "RemoteTrigger", "ReportFindings", "ScheduleWakeup", "AskUserQuestion", "CronCreate", "CronDelete", "CronList",
]
SCREENSHOT_FLAGS = {
    "disableBundledSkills": True, "disableWorkflows": True, "disableRemoteControl": True,
    "disableClaudeAiConnectors": True, "disableArtifact": True,
}


def _tmp_settings(content=None):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "settings.json")
    if content is not None:
        with open(p, "w", encoding="utf-8") as f:
            f.write(content if isinstance(content, str) else json.dumps(content, indent=2))
    return p


def _backups(path):
    d = os.path.dirname(path)
    return sorted(n for n in os.listdir(d) if n.startswith("settings.json.atlas-bak-"))


class DataFileTest(unittest.TestCase):
    def test_data_file_matches_the_requested_settings(self):
        desired = acs.load_desired()
        self.assertEqual(desired["permissions"]["deny"], SCREENSHOT_DENY)
        for k, v in SCREENSHOT_FLAGS.items():
            self.assertIs(desired[k], v, k)
        self.assertEqual(json.loads(DATA.read_text())["desired"], desired)


class CheckTest(unittest.TestCase):
    def test_missing_file_is_drift_with_everything_missing(self):
        p = _tmp_settings()
        r = acs.check(p)
        self.assertEqual(r["status"], "missing")
        self.assertEqual(r["missing_deny"], SCREENSHOT_DENY)
        self.assertEqual(sorted(k for k, _, _ in r["wrong"]), sorted(SCREENSHOT_FLAGS))
        self.assertFalse(os.path.exists(p), "check must never create the file")

    def test_partial_file_lists_only_what_is_absent(self):
        p = _tmp_settings({"permissions": {"deny": ["AskUserQuestion", "CronList"]}, "disableWorkflows": True})
        r = acs.check(p)
        self.assertEqual(r["status"], "drift")
        self.assertEqual(r["missing_deny"], [t for t in SCREENSHOT_DENY if t not in ("AskUserQuestion", "CronList")])
        self.assertNotIn("disableWorkflows", [k for k, _, _ in r["wrong"]])

    def test_conflicting_value_is_reported_with_have_and_want(self):
        full = {"permissions": {"deny": list(SCREENSHOT_DENY)}, **SCREENSHOT_FLAGS, "disableArtifact": False}
        r = acs.check(_tmp_settings(full))
        self.assertEqual(r["status"], "drift")
        self.assertEqual(r["wrong"], [("disableArtifact", False, True)])
        self.assertEqual(r["missing_deny"], [])

    def test_compliant_file_is_ok(self):
        full = {"permissions": {"deny": list(reversed(SCREENSHOT_DENY))}, **SCREENSHOT_FLAGS, "theme": "dark"}
        self.assertEqual(acs.check(_tmp_settings(full))["status"], "ok")

    def test_invalid_json_is_reported_not_parsed(self):
        r = acs.check(_tmp_settings('{"permissions": {"deny": [}'))
        self.assertEqual(r["status"], "invalid")
        self.assertIn("not valid JSON", r["error"])

    def test_non_object_json_is_invalid(self):
        self.assertEqual(acs.check(_tmp_settings("[1, 2]"))["status"], "invalid")

    def test_deny_that_is_not_a_list_is_invalid(self):
        r = acs.check(_tmp_settings({"permissions": {"deny": "AskUserQuestion"}}))
        self.assertEqual(r["status"], "invalid")
        self.assertIn("permissions.deny", r["error"])


class EnsureTest(unittest.TestCase):
    def test_missing_file_is_created_with_the_desired_settings(self):
        p = _tmp_settings()
        r = acs.ensure(p)
        self.assertTrue(r["changed"])
        self.assertIsNone(r["backup"], "nothing to back up when the file did not exist")
        data = json.loads(Path(p).read_text())
        self.assertEqual(data["permissions"]["deny"], SCREENSHOT_DENY)
        for k, v in SCREENSHOT_FLAGS.items():
            self.assertIs(data[k], v)
        self.assertEqual(acs.check(p)["status"], "ok")

    def test_partial_file_merges_and_preserves_unrelated_keys_and_order(self):
        before = {
            "env": {"FOO": "1"},
            "permissions": {"allow": ["Bash(git status)"], "deny": ["Bash(rm -rf *)", "CronList"],
                            "defaultMode": "acceptEdits"},
            "statusLine": {"type": "command", "command": "x"},
            "disableWorkflows": True,
            "model": "opus",
        }
        p = _tmp_settings(before)
        r = acs.ensure(p)
        self.assertTrue(r["changed"])
        after = json.loads(Path(p).read_text())
        # unrelated keys untouched and in their original order, new keys appended
        self.assertEqual(list(after)[:5], list(before))
        self.assertEqual(after["env"], before["env"])
        self.assertEqual(after["statusLine"], before["statusLine"])
        self.assertEqual(after["model"], "opus")
        self.assertEqual(after["permissions"]["allow"], ["Bash(git status)"])
        self.assertEqual(after["permissions"]["defaultMode"], "acceptEdits")
        # existing deny entries keep their place; missing ones are appended in data-file order
        deny = after["permissions"]["deny"]
        self.assertEqual(deny[:2], ["Bash(rm -rf *)", "CronList"])
        self.assertEqual(deny[2:], [t for t in SCREENSHOT_DENY if t != "CronList"])
        self.assertEqual(len(deny), len(set(deny)))
        self.assertEqual(acs.check(p)["status"], "ok")

    def test_conflicting_value_is_overwritten_and_backed_up(self):
        p = _tmp_settings({"disableArtifact": False, "theme": "light"})
        original = Path(p).read_text()
        r = acs.ensure(p)
        self.assertTrue(r["changed"])
        self.assertIs(json.loads(Path(p).read_text())["disableArtifact"], True)
        self.assertIsNotNone(r["backup"])
        self.assertEqual(Path(r["backup"]).read_text(), original)
        self.assertIn("disableArtifact: False -> True", "\n".join(r["changes"]))

    def test_invalid_json_is_refused_and_left_byte_identical(self):
        raw = '{"permissions": {"deny": [}, // hand edit\n'
        p = _tmp_settings(raw)
        r = acs.ensure(p)
        self.assertFalse(r["changed"])
        self.assertEqual(r["status"], "invalid")
        self.assertEqual(Path(p).read_text(), raw)
        self.assertEqual(_backups(p), [])

    def test_second_run_changes_nothing(self):
        p = _tmp_settings({"theme": "dark", "permissions": {"deny": ["Bash(curl *)"]}})
        self.assertTrue(acs.ensure(p)["changed"])
        text, mtime, backups = Path(p).read_text(), os.stat(p).st_mtime_ns, _backups(p)
        r2 = acs.ensure(p)
        self.assertFalse(r2["changed"])
        self.assertEqual(r2["changes"], [])
        self.assertEqual(Path(p).read_text(), text)
        self.assertEqual(os.stat(p).st_mtime_ns, mtime, "an idempotent run must not rewrite the file")
        self.assertEqual(_backups(p), backups, "no backup on a no-op run")

    def test_dry_run_reports_but_writes_nothing(self):
        p = _tmp_settings({"theme": "dark"})
        raw = Path(p).read_text()
        r = acs.ensure(p, dry_run=True)
        self.assertTrue(r["changed"])
        self.assertEqual(Path(p).read_text(), raw)
        self.assertEqual(_backups(p), [])

    def test_symlinked_settings_are_written_through_the_link(self):
        p = _tmp_settings({"theme": "dark"})
        link_dir = tempfile.mkdtemp()
        link = os.path.join(link_dir, "settings.json")
        os.symlink(p, link)
        acs.ensure(link)
        self.assertTrue(os.path.islink(link), "the symlink must survive the atomic write")
        self.assertEqual(acs.check(p)["status"], "ok")

    def test_no_temp_files_left_behind(self):
        p = _tmp_settings({"theme": "dark"})
        acs.ensure(p)
        leftovers = [n for n in os.listdir(os.path.dirname(p)) if "atlas-tmp" in n]
        self.assertEqual(leftovers, [])

    def test_null_permissions_and_null_deny_are_repaired(self):
        for content in ({"theme": "dark", "permissions": None}, {"theme": "dark", "permissions": {"deny": None}}):
            p = _tmp_settings(content)
            self.assertEqual(acs.check(p)["status"], "drift")
            r = acs.ensure(p)
            self.assertTrue(r["changed"], content)
            self.assertEqual(r["status"], "ok")
            self.assertEqual(acs.check(p)["status"], "ok")
            self.assertEqual(json.loads(Path(p).read_text())["theme"], "dark")

    def test_concurrent_write_between_parse_and_replace_is_not_clobbered(self):
        p = _tmp_settings({"theme": "dark"})
        concurrent = '{"theme": "light", "other": 1}\n'
        real = acs._merge

        def racing(*a, **k):
            real(*a, **k)
            Path(p).write_text(concurrent)

        acs._merge = racing
        try:
            r = acs.ensure(p)
        finally:
            acs._merge = real
        self.assertEqual(r["status"], "invalid")
        self.assertIn("changed while Atlas was merging", r["error"])
        self.assertFalse(r["changed"])
        self.assertEqual(Path(p).read_text(), concurrent)
        self.assertEqual(_backups(p), [])

    def test_write_during_backup_leaves_no_backup(self):
        p = _tmp_settings({"theme": "dark"})
        concurrent = '{"theme": "light"}\n'
        real = acs._backup

        def racing(path):
            b = real(path)
            Path(p).write_text(concurrent)
            return b

        acs._backup = racing
        try:
            r = acs.ensure(p)
        finally:
            acs._backup = real
        self.assertEqual(r["status"], "invalid")
        self.assertEqual(Path(p).read_text(), concurrent)
        self.assertEqual(_backups(p), [])

    def test_read_only_file_is_refused(self):
        p = _tmp_settings({"theme": "dark"})
        raw = Path(p).read_text()
        os.chmod(p, 0o444)
        r = acs.ensure(p)
        self.assertEqual(r["status"], "invalid")
        self.assertIn("read-only", r["error"])
        self.assertIn(p, r["error"])
        self.assertEqual(Path(p).read_text(), raw)
        self.assertEqual(os.stat(p).st_mode & 0o777, 0o444)
        self.assertEqual(_backups(p), [])
        self.assertEqual(sorted(os.listdir(os.path.dirname(p))), ["settings.json"])

    def test_nan_is_refused_byte_identical(self):
        p = _tmp_settings('{"x": NaN}')
        raw = Path(p).read_bytes()
        r = acs.ensure(p)
        self.assertEqual(r["status"], "invalid")
        self.assertEqual(Path(p).read_bytes(), raw)
        self.assertEqual(_backups(p), [])


class DenyAdaptTest(unittest.TestCase):
    def test_effective_deny_reads_user_and_project_files(self):
        user = _tmp_settings({"permissions": {"deny": ["AskUserQuestion"]}})
        proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(proj, ".claude"))
        Path(proj, ".claude", "settings.local.json").write_text(json.dumps({"permissions": {"deny": ["CronCreate"]}}))
        got = acs.effective_denied_tools(user, proj)
        self.assertIn("AskUserQuestion", got)
        self.assertIn("CronCreate", got)

    def test_scoped_rules_do_not_count_as_a_removed_tool(self):
        user = _tmp_settings({"permissions": {"deny": ["SendMessage(lead)", "Bash(rm *)"]}})
        self.assertEqual(acs.effective_denied_tools(user, tempfile.mkdtemp()), set())

    def test_adapt_line_names_each_fallback(self):
        user = _tmp_settings({"permissions": {"deny": SCREENSHOT_DENY}, **SCREENSHOT_FLAGS})
        line = acs.adapt_line(user, tempfile.mkdtemp())
        self.assertIn("DECISION NEEDED:", line)
        self.assertIn("/loop", line)
        self.assertIn("atlas_todo.py note", line)
        self.assertIn("spawn-team", line)
        self.assertLess(len(line.encode()), 600, "boot output is capped at 3500 bytes")

    def test_adapt_line_is_empty_when_nothing_relevant_is_denied(self):
        self.assertEqual(acs.adapt_line(_tmp_settings({"theme": "dark"}), tempfile.mkdtemp()), "")


class BootLineTest(unittest.TestCase):
    def test_boot_line_reports_drift_without_writing(self):
        p = _tmp_settings({"theme": "dark"})
        raw = Path(p).read_text()
        line = acs.boot_line(p)
        self.assertIn("13 deny", line)
        self.assertIn("5 flag", line)
        self.assertIn("--fix", line)
        self.assertEqual(Path(p).read_text(), raw)

    def test_boot_line_is_empty_when_compliant(self):
        p = _tmp_settings({"permissions": {"deny": SCREENSHOT_DENY}, **SCREENSHOT_FLAGS})
        self.assertEqual(acs.boot_line(p), "")

    def test_boot_line_names_invalid_json(self):
        self.assertIn("not valid JSON", acs.boot_line(_tmp_settings("{nope")))

    def test_off_switch_silences_the_boot_line(self):
        p = _tmp_settings({"theme": "dark"})
        self.assertEqual(acs.boot_line(p, env={"ATLAS_CLAUDE_SETTINGS": "off"}), "")


class CliTest(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / "atlas_claude_settings.py"), *args],
                              capture_output=True, text=True, timeout=60)

    def test_check_exit_codes(self):
        drift = _tmp_settings({"theme": "dark"})
        self.assertEqual(self._run("check", "--settings", drift).returncode, 1)
        bad = _tmp_settings("{nope")
        self.assertEqual(self._run("check", "--settings", bad).returncode, 2)
        acs.ensure(drift)
        self.assertEqual(self._run("check", "--settings", drift).returncode, 0)

    def test_ensure_then_check_is_clean(self):
        p = _tmp_settings({"theme": "dark"})
        r = self._run("ensure", "--settings", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("backed up", r.stdout)
        self.assertEqual(self._run("check", "--settings", p).returncode, 0)
        again = self._run("ensure", "--settings", p)
        self.assertIn("no change", again.stdout)

    def test_ensure_on_invalid_json_fails(self):
        r = self._run("ensure", "--settings", _tmp_settings("{nope"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("not valid JSON", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
