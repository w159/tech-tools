"""scripts/gate.sh full and scripts/mcp_typecheck.sh, run in a scratch repo with every tool stubbed."""

import os
import shutil
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent


def _exe(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def _run(root: Path, *cmd: str, env=None):
    return subprocess.run(["bash", *cmd], cwd=root, env=env, capture_output=True, text=True, timeout=60,
                          stdin=subprocess.DEVNULL)


def test_full_runs_every_step_after_a_failure_and_includes_slow_lab_tests(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPTS / "gate.sh", tmp_path / "scripts")
    lab = "tools/atlas-lab/scripts/test_slow.py"
    (tmp_path / "scripts" / "gate-slow.txt").write_text(lab + "\n")
    (tmp_path / lab).parent.mkdir(parents=True)
    (tmp_path / lab).write_text("")
    for d in ("plugins/atlas", "telemetry/server"):
        (tmp_path / d).mkdir(parents=True)
    ran = tmp_path / "ran"
    # the venv python fails the first step (versions) and records what the lab step ran
    _exe(tmp_path / ".venv/bin/python",
         f'echo "$*" >> "{ran}"\ncase "$*" in *check_versions*) exit 1 ;; esac')
    for tool in ("python3", "bun", "bunx", "node", "claude"):
        _exe(tmp_path / "bin" / tool, "exit 0")
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    res = _run(tmp_path, "scripts/gate.sh", "full", env=env)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "step 'versions' failed" in res.stderr
    assert "mod-gate-live" in res.stdout and "\ntotal " in res.stdout, res.stdout
    assert "test_slow.py" in ran.read_text()


def test_mcp_typecheck_says_how_many_it_checked_and_skipped(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPTS / "mcp_typecheck.sh", tmp_path / "scripts")
    (tmp_path / "mcp_servers/b-mcp").mkdir(parents=True)
    _exe(tmp_path / "mcp_servers/a-mcp/node_modules/.bin/tsc", "exit 0")
    res = _run(tmp_path, "scripts/mcp_typecheck.sh")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "checked 1, skipped 1 of 2 servers" in res.stdout
