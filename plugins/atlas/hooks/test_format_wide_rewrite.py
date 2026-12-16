"""R070: a formatter that rewrites far more than a one-line edit is undone."""

import os
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402

import format_after_edit as F  # noqa: E402


class WideRewriteTest(unittest.TestCase):
    def _case(self, nlines):
        fd, fp = tempfile.mkstemp(suffix=".py")
        os.close(fd)
        before = b"".join(b"x=%d\n" % i for i in range(nlines))
        after = b"".join(b"x = %d\n" % i for i in range(nlines))
        with open(fp, "wb") as fh:
            fh.write(before)
        return fp, before, after

    def _run(self, nlines):
        fp, before, after = self._case(nlines)
        snap = F._read_bytes(fp)
        with open(fp, "wb") as fh:  # what the formatter did
            fh.write(after)
        F._undo_wide_rewrite(fp, snap)
        return F._read_bytes(fp), before, after

    def test_wide_rewrite_is_restored(self):
        got, before, _ = self._run(200)
        self.assertEqual(got, before)

    def test_small_rewrite_is_kept(self):
        got, _, after = self._run(5)
        self.assertEqual(got, after)

    def test_zero_limit_keeps_old_behavior(self):
        os.environ["ATLAS_FORMAT_MAX_LINES"] = "0"
        try:
            got, _, after = self._run(200)
        finally:
            del os.environ["ATLAS_FORMAT_MAX_LINES"]
        self.assertEqual(got, after)


if __name__ == "__main__":
    unittest.main()
