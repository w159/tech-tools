import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import completion_gate as _hook_entry  # noqa: E402,F401
import completion_gate_core as gate  # noqa: E402


class DoneClaimLoopCountTest(unittest.TestCase):
    """R055: an (r) block must not restart the (n) loop count."""

    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        patcher = mock.patch.dict(os.environ, {"ATLAS_HOOKSTATE_DIR": tmp})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_r_block_between_n_blocks_keeps_the_n_count(self):
        state = gate._block_loop_state
        self.assertEqual(state("s", ["n"], True)[0], 1)
        self.assertEqual(state("s", ["n"], True)[0], 2)
        self.assertEqual(state("s", ["r"], True)[0], 1)  # a done claim, blocked
        self.assertEqual(state("s", ["n"], True)[0], 3)  # not restarted at 1

    def test_n_count_survives_but_a_passing_stop_clears_both(self):
        state = gate._block_loop_state
        state("s", ["r"], True)
        state("s", ["r"], True)
        self.assertEqual(state("s", ["r"], True)[0], 3)
        gate._block_loop_reset("s")  # a passing Stop
        self.assertEqual(state("s", ["r"], True)[0], 1)


if __name__ == "__main__":
    unittest.main()
