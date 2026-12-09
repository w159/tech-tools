#!/usr/bin/env python3
"""run-worker in a pane whose working directory was deleted (live 2026-12-09: every team worker died
at spawn with a bare FileNotFoundError because the plugin-dir probe called os.getcwd())."""

import os
import tempfile
import unittest

import _test_isolation  # noqa: F401
import atlas_mux


class DeletedCwdTests(unittest.TestCase):
    def setUp(self):
        self._prev = os.getcwd()
        self.root = tempfile.mkdtemp()
        gone = tempfile.mkdtemp()
        os.chdir(gone)
        os.rmdir(gone)

    def tearDown(self):
        os.chdir(self._prev)
        os.rmdir(self.root)

    def test_plugin_dir_probe_uses_the_run_root_not_the_cwd(self):
        with self.assertRaises(FileNotFoundError):
            os.getcwd()
        # must not raise: the root is passed through instead of falling back to os.getcwd()
        atlas_mux._claude_plugin_dir("claude", self.root)


if __name__ == "__main__":
    unittest.main()
