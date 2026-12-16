import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import tsc_baseline as tb

OUT = "a.ts(1,1): error TS2307: x\nb.ts(2,2): error TS7006: y\nnote line\n"


class TscBaseline(unittest.TestCase):
    def test_count(self):
        self.assertEqual(tb.count_errors(OUT), 2)

    def test_rise_fails_and_equal_passes(self):
        self.assertFalse(tb.check(OUT, 1)[0])
        self.assertTrue(tb.check(OUT, 2)[0])

    def test_baseline_file_is_an_int(self):
        self.assertGreaterEqual(int(tb.BASELINE.read_text().strip()), 0)


if __name__ == "__main__":
    unittest.main()
