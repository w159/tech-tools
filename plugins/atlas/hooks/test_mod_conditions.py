"""The panels name every condition of the completion gate (mod/ui/conditions.ts), under the gate's own letters and names."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import _test_isolation  # noqa: F401,E402
import completion_gate_core as core  # noqa: E402

TABLE = Path(__file__).resolve().parent.parent / "mod" / "ui" / "conditions.ts"


class ModConditions(unittest.TestCase):
    def test_the_table_matches_the_gate(self):
        rows = dict(re.findall(r"^  ([a-z]): \{ name: '([^']+)'", TABLE.read_text(encoding="utf-8"), re.M))
        self.assertEqual(rows, core._CONDITION_NAMES)


if __name__ == "__main__":
    unittest.main()
