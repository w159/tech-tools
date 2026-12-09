"""Lab test config: plugin modules resolve from plugins/atlas, env and temp isolation match the plugin suites."""
import atexit
import os
import shutil
import sys
import tempfile

PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "plugins", "atlas")
for _d in ("hooks", "scripts"):
    sys.path.insert(0, os.path.join(PLUGIN, _d))
import _test_isolation  # noqa: E402,F401

SESSION_TMP = tempfile.mkdtemp(prefix="atlas-lab-run-", dir=tempfile.gettempdir())
os.environ["TMPDIR"] = SESSION_TMP
tempfile.tempdir = SESSION_TMP
atexit.register(shutil.rmtree, SESSION_TMP, True)


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(SESSION_TMP, ignore_errors=True)
