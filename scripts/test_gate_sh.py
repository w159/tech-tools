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


def _run(root: Path, *cmd: str, env=None, stdin=""):
    return subprocess.run(["bash", *cmd], cwd=root, env=env, capture_output=True, text=True, timeout=60, input=stdin)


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


def _push_repo(tmp_path, refs="", **tools):
    """A scratch repo where every tool is stubbed to pass, except the given ones; returns the
    result of `gate.sh push` with `refs`, the lines git hands a pre-push hook, on stdin."""
    (tmp_path / "scripts").mkdir()
    for name in ("gate.sh", "mcp_typecheck.sh", "tsc_baseline.py", "tsc-baseline.txt"):
        shutil.copy(SCRIPTS / name, tmp_path / "scripts")
    (tmp_path / "scripts/gate-slow.txt").write_text("")
    for d in ("plugins/atlas/hooks", "plugins/atlas/scripts", "telemetry/server", "tools/atlas-lab", "mcp_servers/a-mcp"):
        (tmp_path / d).mkdir(parents=True)
    _exe(tmp_path / ".venv/bin/python", "exit 0")
    # python3 is stubbed only for the mod gate; the baseline check and the rest run for real
    real = shutil.which("python3")
    mod_gate = tools.pop("mod_gate", "exit 0")
    _exe(tmp_path / "bin/python3", f'case "$*" in *atlas_mod_gate*) {mod_gate} ;; *) exec {real} "$@" ;; esac')
    for tool in ("bun", "bunx", "node", "claude"):
        _exe(tmp_path / "bin" / tool, tools.get(tool, "exit 0"))
    # an installed Pi, so that the result does not depend on whether this machine has one
    for package in ("@earendil-works/pi-coding-agent", "@earendil-works/pi-tui", "typebox", "@types/node"):
        (tmp_path / "npm/node_modules" / package).mkdir(parents=True)
    cli = tmp_path / "npm/node_modules/@earendil-works/pi-coding-agent/dist/cli.js"
    _exe(cli, "exit 0")
    (tmp_path / "bin/pi").symlink_to(cli)
    if tools.get("mcp_tsc"):
        _exe(tmp_path / "mcp_servers/a-mcp/node_modules/.bin/tsc", tools["mcp_tsc"])
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    return _run(tmp_path, "scripts/gate.sh", "push", env=env, stdin=refs)


def test_push_passes_and_names_connectors_it_could_not_typecheck(tmp_path):
    res = _push_repo(tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "NOT RUN, so not checked: mcp-tsc\n" in res.stdout
    assert "checked 0, skipped 1 of 1 servers" in res.stdout


def test_push_with_every_step_run_says_nothing_about_not_run(tmp_path):
    res = _push_repo(tmp_path, mcp_tsc="exit 0")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "NOT RUN" not in res.stdout


def test_push_fails_on_a_connector_type_error(tmp_path):
    res = _push_repo(tmp_path, mcp_tsc="echo 'a.ts(1,1): error TS2322: x'; exit 2")
    assert res.returncode == 1
    assert "step 'mcp-tsc' failed" in res.stderr


def test_push_fails_on_one_type_error_and_prints_it(tmp_path):
    res = _push_repo(tmp_path, bunx="echo 'mod/a.ts(1,1): error TS2322: x'; exit 2")
    assert res.returncode == 1
    assert "step 'tsc-relative-imports' failed" in res.stderr
    assert "mod/a.ts(1,1): error TS2322: x" in res.stdout


def test_push_fails_when_tsc_never_ran(tmp_path):
    """bunx exits 1 with no `error TS` line when it cannot fetch TypeScript: zero errors counted is not a pass."""
    res = _push_repo(tmp_path, bunx="echo 'error: ConnectionRefused downloading typescript'; exit 1")
    assert res.returncode == 1
    assert "tsc did not run (exit 1)" in res.stdout


ZERO, ONE, TWO = "0" * 40, "1" * 40, "2" * 40
DELETE = f"(delete) {ZERO} refs/heads/old {ONE}\n"


def test_a_push_that_only_deletes_runs_nothing(tmp_path):
    """2026-12-29: deleting three merged branches was refused because a test failed in the owner's terminal."""
    res = _push_repo(tmp_path, refs=DELETE + DELETE.replace("old", "older"), bun="echo broken; exit 1")
    assert res.returncode == 0, res.stdout + res.stderr
    assert res.stdout == "gate: only deletes 2 remote ref(s), no code to check\n"


def test_a_deletion_beside_code_checks_everything(tmp_path):
    changed, new = f"refs/heads/a {TWO} refs/heads/a {ONE}\n", f"refs/heads/a {TWO} refs/heads/a {ZERO}\n"
    for i, refs in enumerate((DELETE + changed, new + DELETE)):
        (tmp_path / str(i)).mkdir()
        res = _push_repo(tmp_path / str(i), refs=refs, bun="echo broken; exit 1")
        assert res.returncode == 1
        assert "step 'bun-pi' failed" in res.stderr
        assert "attribution" in res.stdout and "root-pytest" in res.stdout


def test_no_ref_line_checks_everything(tmp_path):
    res = _push_repo(tmp_path, bun="echo broken; exit 1")
    assert res.returncode == 1
    assert "step 'bun-pi' failed" in res.stderr


OFF = ("FAIL live claude plugin test: exit 1: claude plugin test: hooks modules are turned off here "
       "(disableAllHooks, allowManagedHooksOnly or a policy)")


def test_mods_turned_off_is_not_run_and_still_blocks(tmp_path):
    res = _push_repo(tmp_path, mod_gate=f"echo '{OFF}'; exit 1")
    assert res.returncode == 1
    assert "step 'mod-gate-live' did not run here" in res.stderr and "failed" not in res.stderr
    assert "NOT RUN, so not checked: mcp-tsc mod-gate-live" in res.stdout


def test_a_mod_defect_beside_mods_turned_off_is_a_failure(tmp_path):
    res = _push_repo(tmp_path, mod_gate=f"echo 'FAIL smoke bundle register.ts: bun build exit 1'; echo '{OFF}'; exit 1")
    assert res.returncode == 1
    assert "step 'mod-gate-live' failed" in res.stderr


def test_a_failed_live_load_is_a_failure(tmp_path):
    res = _push_repo(tmp_path, mod_gate="echo 'FAIL live claude plugin test: exit 1: hooks module did not load'; exit 1")
    assert res.returncode == 1
    assert "step 'mod-gate-live' failed" in res.stderr
