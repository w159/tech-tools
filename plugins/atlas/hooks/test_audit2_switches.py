"""ATLAS_MANDATES is read case-insensitively and trimmed, like the other atlas switches."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
SCRIPTS = PLUGIN / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(HERE))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import atlas_env  # noqa: E402


class MandatesSwitchTests(unittest.TestCase):
    # Off switches now go through atlas_env.knob_off; pin the behavior, not the source text.
    def test_knob_off_normalizes_case_space_and_zero(self):
        for value in ("OFF", " off ", "0", "False"):
            self.assertTrue(atlas_env.knob_off("ATLAS_MANDATES", {"ATLAS_MANDATES": value}), value)
        for value in ("", "on", "1"):
            self.assertFalse(atlas_env.knob_off("ATLAS_MANDATES", {"ATLAS_MANDATES": value}), value)

    def test_consumers_read_the_switch_through_knob_off(self):
        for name in ("recall_gate.py", "session_boot_core.py"):
            src = (HERE / name).read_text()
            self.assertIn('knob_off("ATLAS_MANDATES")', src, name)


if __name__ == "__main__":
    unittest.main()
