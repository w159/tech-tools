#!/usr/bin/env python3
"""atlas_env.apply_store_env: hooks read dashboard-saved knobs on every run."""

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
import atlas_env  # noqa: E402

HOOKS = SCRIPTS.parent / "hooks"


def _home(env_block=None, raw=None):
    d = tempfile.mkdtemp()
    if raw is not None:
        (Path(d) / "settings.json").write_text(raw)
    elif env_block is not None:
        (Path(d) / "settings.json").write_text(json.dumps({"env": env_block}))
    return d


class KnobOff(unittest.TestCase):
    """Same table as the knobOff describe block in omp/knobs.test.ts: both languages must agree."""

    def test_off_values_turn_the_switch_off(self):
        for v in ("off", "OFF", " off ", "0", "false", "no", "disabled", "Disabled"):
            self.assertTrue(atlas_env.knob_off("ATLAS_X", {"ATLAS_X": v}), repr(v))

    def test_unset_or_other_values_leave_it_on(self):
        self.assertFalse(atlas_env.knob_off("ATLAS_X", {}))
        for v in ("", "on", "1", "true", "yes", "force"):
            self.assertFalse(atlas_env.knob_off("ATLAS_X", {"ATLAS_X": v}), repr(v))

    def test_reads_os_environ_by_default(self):
        old = os.environ.get("ATLAS_KNOB_OFF_TEST")
        os.environ["ATLAS_KNOB_OFF_TEST"] = "OFF"
        try:
            self.assertTrue(atlas_env.knob_off("ATLAS_KNOB_OFF_TEST"))
        finally:
            if old is None:
                os.environ.pop("ATLAS_KNOB_OFF_TEST")
            else:
                os.environ["ATLAS_KNOB_OFF_TEST"] = old


class ApplyStoreEnv(unittest.TestCase):
    def test_store_value_overrides_inherited(self):
        env = {"ATLAS_HOME": _home({"ATLAS_X": "off"}), "ATLAS_X": "on", "CLAUDE_CONFIG_DIR": tempfile.mkdtemp()}
        atlas_env.apply_store_env(env)
        self.assertEqual(env["ATLAS_X"], "off")

    def test_returns_the_applied_values(self):
        env = {"ATLAS_HOME": _home({"ATLAS_X": "off", "ATLAS_N": 3})}
        self.assertEqual(atlas_env.apply_store_env(env), {"ATLAS_X": "off"})

    def test_failure_returns_empty_dict(self):
        for home in (_home(), _home(raw="{nope"), _home(raw='{"env": ["a"]}')):
            self.assertEqual(atlas_env.apply_store_env({"ATLAS_HOME": home}), {})

    def test_missing_file_is_noop(self):
        env = {"ATLAS_HOME": _home(), "ATLAS_X": "on"}
        atlas_env.apply_store_env(env)
        self.assertEqual(env["ATLAS_X"], "on")

    def test_bad_json_is_noop(self):
        env = {"ATLAS_HOME": _home(raw="{nope"), "ATLAS_X": "on"}
        atlas_env.apply_store_env(env)
        self.assertEqual(env["ATLAS_X"], "on")

    def test_non_dict_is_noop(self):
        env = {"ATLAS_HOME": _home(raw='{"env": ["a"]}'), "ATLAS_X": "on"}
        atlas_env.apply_store_env(env)
        self.assertEqual(env["ATLAS_X"], "on")

    def test_non_string_values_skipped(self):
        env = {"ATLAS_HOME": _home({"ATLAS_A": 5, "ATLAS_B": "y"}), "ATLAS_A": "1"}
        atlas_env.apply_store_env(env)
        self.assertEqual((env["ATLAS_A"], env["ATLAS_B"]), ("1", "y"))

    def test_default_home_is_dot_atlas(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, ".atlas"))
        Path(d, ".atlas", "settings.json").write_text('{"env": {"ATLAS_H": "z"}}')
        old = os.environ.get("HOME")
        os.environ["HOME"] = d
        try:
            env = {}
            atlas_env.apply_store_env(env)
        finally:
            if old is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old
        self.assertEqual(env.get("ATLAS_H"), "z")


class RealHookRun(unittest.TestCase):
    """fallow_gate on a commit: ATLAS_FALLOW=on prints a notice, off is silent."""

    def _run(self, store_env):
        home = tempfile.mkdtemp()
        atlas = os.path.join(home, ".atlas")
        os.makedirs(atlas)
        Path(atlas, "settings.json").write_text(json.dumps({"env": store_env}))
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": "git commit -m x"},
            "session_id": "s",
            "cwd": home,
        }
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": home,
            "ATLAS_HOME": atlas,
            "ATLAS_FALLOW": "on",
        }
        p = subprocess.run(
            [sys.executable, "-S", str(HOOKS / "fallow_gate.py")],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        return p.stdout + p.stderr

    def test_inherited_on_is_beaten_by_store_off(self):
        self.assertEqual(self._run({"ATLAS_FALLOW": "off"}).strip(), "")

    def test_inherited_on_without_store_still_runs(self):
        self.assertIn("fallow binary not found", self._run({}))


if __name__ == "__main__":
    unittest.main()
