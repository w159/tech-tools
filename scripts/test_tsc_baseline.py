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


def test_known_fails_a_new_error_even_when_the_count_did_not_rise():
    known = "pi/a.ts: error TS2345: old\n"
    ok, msg = tb.check_known("pi/a.ts(9,1): error TS2345: old\n", known)
    assert ok, msg  # the line number may move
    ok, msg = tb.check_known("pi/a.ts(1,1): error TS2322: new\n", known)
    assert not ok and "pi/a.ts(1,1): error TS2322: new" in msg


def test_known_fails_a_second_copy_of_a_known_error():
    text = "pi/a.ts(1,1): error TS2345: old\npi/a.ts(2,1): error TS2345: old\n"
    ok, _ = tb.check_known(text, "pi/a.ts: error TS2345: old\n")
    assert not ok


def test_known_ignores_where_the_installed_types_live():
    known = tb.normalize('pi/a.ts(1,1): error TS2345: import("/x/releases/1/node_modules/p/i").A')
    ok, msg = tb.check_known('pi/a.ts(1,1): error TS2345: import("/y/releases/2/node_modules/p/i").A\n', known)
    assert ok, msg
