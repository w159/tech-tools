"""Temp hygiene: the whole session runs with TMPDIR (and ``tempfile.tempdir``) pointed at one private directory that is
removed when the session ends, so no test fixture (mkdtemp without cleanup, a project tree holding an atlas.db) and no
product path derived from ``tempfile.gettempdir()`` (``atlas-contract-gate`` markers, ``atlas-autonames``) can pile up
in the real /tmp. Child processes inherit TMPDIR, so their temp files land in the same directory."""
import atexit
import os
import shutil
import sys
import tempfile

# Env and git isolation for every collected test, including modules that forget to import it themselves.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
import _test_isolation  # noqa: E402,F401

_REAL_TMP = tempfile.gettempdir()
SESSION_TMP = tempfile.mkdtemp(prefix="atlas-run-", dir=_REAL_TMP)
os.environ["TMPDIR"] = SESSION_TMP
tempfile.tempdir = SESSION_TMP
atexit.register(shutil.rmtree, SESSION_TMP, True)


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(SESSION_TMP, ignore_errors=True)
