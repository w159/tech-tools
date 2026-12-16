#!/usr/bin/env python3
"""atlas_irc tail: NO_COLOR (no-color.org) keeps ESC out of the output even on a TTY."""

import contextlib
import io
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import _test_isolation  # noqa: F401
import atlas_irc

ROW = {"seq": 1, "from": "lead", "to": "#chan", "ts": 0, "text": "hi"}


class _Tty(io.StringIO):
    def isatty(self):
        return True


class NoColorTailTests(unittest.TestCase):
    def _tail(self, env):
        out = _Tty()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            os.environ, env, clear=False
        ), mock.patch.object(atlas_irc, "history", return_value=[ROW]), mock.patch.object(
            atlas_irc, "_dir", return_value=tmp
        ), contextlib.redirect_stdout(out):
            atlas_irc.cmd_tail(SimpleNamespace(dir=tmp, once=True))
        return out.getvalue()

    def test_no_color_prints_no_escape(self):
        self.assertNotIn("\x1b", self._tail({"NO_COLOR": "1"}))

    def test_color_on_a_tty_without_no_color_has_escapes(self):
        os.environ.pop("NO_COLOR", None)
        with mock.patch.dict(os.environ, {"NO_COLOR": ""}):
            self.assertIn("\x1b", self._tail({}))


if __name__ == "__main__":
    unittest.main()
