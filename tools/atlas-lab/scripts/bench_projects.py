"""Benchmark tasks from repos other than this one: load, snapshot, copy dependencies, strip secrets, run tests.

Those tasks are private, so they live only in ~/.atlas/bench/tasks.json (keep it mode 0600) and never in this repo. The
source repo is only ever read (`git log`, `git show`, `git archive`, copying installed dependencies out). Their tests
run under sandbox-exec with no network, no inherited environment and writes limited to the snapshot.

  bench_projects.py validate --candidates F --work DIR   keep the candidates that fail before and pass after
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from fnmatch import fnmatch
from pathlib import Path

import bench_task_mining as bm

LOCAL_TASKS = Path.home() / ".atlas" / "bench" / "tasks.json"
DEFAULTS = {"repo": "self", "area": "atlas_core", "kind": "bugfix", "runner": "pytest", "workdir": ".", "deps": []}
SECRET_GLOBS = (
    ".env*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.crt", "*.cer", "*.jks", "*.keystore", "*.tfvars",
    "id_rsa*", "id_ed25519*", ".npmrc", ".pypirc", ".netrc", "credentials", "credentials*.json",
    "*service-account*.json", "*serviceaccount*.json", "secrets.json", "secrets.y*ml", "secrets.toml",
    "local.settings.json",
)
KEPT_NAMES = (".env.example",)
# installed packages ship public certificates (certifi's cacert.pem) that tests need
DEP_DIR_GLOBS = ("node_modules", ".venv*", ".git")


class SandboxUnavailable(RuntimeError):
    pass


# ---------------------------------------------------------------- task files


def load_tasks(tasks_file, extra_file=None) -> list:
    """Repo tasks plus the private local ones, defaults filled. extra_file: None = LOCAL_TASKS, "none" = off."""
    paths = [Path(tasks_file)]
    if extra_file is None:
        if LOCAL_TASKS.is_file():
            paths.append(LOCAL_TASKS)
    elif str(extra_file) != "none":
        paths.append(Path(extra_file))  # an explicit file that is missing is an error, not an empty set
    tasks, seen = [], set()
    for path in paths:
        for stored in json.loads(path.read_text())["tasks"]:
            task = {**DEFAULTS, "id": str(stored.get("commit", ""))[:8], **stored}  # mined candidates have no id
            if task["id"] in seen:
                raise ValueError(f"duplicate task id {task['id']!r} in {path}")
            seen.add(task["id"])
            tasks.append(task)
    return tasks


def task_repo(task: dict) -> Path:
    repo = task.get("repo") or "self"
    return bm.REPO if repo == "self" else Path(repo).expanduser().resolve()


# ---------------------------------------------------------------- snapshot


def snapshot(task: dict, dest: Path, overlay_files=()) -> Path:
    """The parent tree as plain files, plus `overlay_files` as of the fix. No git state in the source repo changes."""
    repo, dest = task_repo(task), Path(dest)
    dest.mkdir(parents=True)
    archive = subprocess.Popen(["git", "-C", str(repo), "archive", task["parent"]], stdout=subprocess.PIPE)
    unpack = subprocess.run(["tar", "-x", "-C", str(dest)], stdin=archive.stdout, capture_output=True, timeout=600)
    if archive.stdout:
        archive.stdout.close()
    if archive.wait(timeout=600) or unpack.returncode:
        raise RuntimeError(f"snapshot of {task['id']} failed")
    overlay(task, dest, overlay_files)
    _contain_links(dest, repo, dest)
    return dest


def overlay(task: dict, dest: Path, files) -> None:
    for rel in files:
        blob = subprocess.run(
            ["git", "-C", str(task_repo(task)), "show", f"{task['commit']}:{rel}"],
            capture_output=True, check=True, timeout=300,
        ).stdout
        target = Path(dest) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        target.write_bytes(blob)


def _contain_links(tree: Path, repo: Path, dest: Path) -> None:
    """An absolute link into the source repo would let a write in the snapshot change the owner's files."""
    for root, dirs, files in os.walk(tree):
        for name in (*dirs, *files):
            link = Path(root) / name
            if not link.is_symlink():
                continue
            target = Path(os.readlink(link))
            if target.is_absolute() and target.is_relative_to(repo):
                link.unlink()
                link.symlink_to(Path(dest) / target.relative_to(repo))


def _clone_tree(src: Path, target: Path) -> None:
    """APFS clone, plain copy as fallback. Never a link back to the source."""
    p = subprocess.run(["cp", "-cR", str(src), str(target)], capture_output=True, timeout=900)
    if p.returncode:
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(src, target, symlinks=True)


def prepare_deps(task: dict, dest) -> None:
    """Copy the task's installed dependency directories into the snapshot."""
    repo, dest = task_repo(task), Path(dest).resolve()
    for rel in task.get("deps") or []:
        src, target = (repo / rel).resolve(), dest / rel
        if not src.is_dir():
            raise RuntimeError(f"dependency directory not installed: {rel}")
        if target.is_symlink() or target.is_file():
            target.unlink()
        elif target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        _clone_tree(src, target)
        _contain_links(target, repo, dest)
        # editable installs and console scripts name the source repo by absolute path
        for text_file in (*target.glob("lib/*/site-packages/*.pth"),
                          *target.glob("lib/*/site-packages/__editable__*.py"), *target.glob("bin/*")):
            if text_file.is_symlink() or not text_file.is_file():
                continue
            raw = text_file.read_bytes()
            if str(repo).encode() in raw and b"\0" not in raw:
                text_file.write_bytes(raw.replace(str(repo).encode(), str(dest).encode()))


def drop_secrets(dest) -> list:
    """Delete env, key, certificate and credential files; return their relative paths, never their contents."""
    dest, removed = Path(dest), []
    for root, dirs, files in os.walk(dest):
        dirs[:] = [d for d in dirs if not any(fnmatch(d, g) for g in DEP_DIR_GLOBS)]
        links = [d for d in dirs if (Path(root) / d).is_symlink()]
        for name in (*files, *links):
            if name not in KEPT_NAMES and any(fnmatch(name.lower(), g) for g in SECRET_GLOBS):
                (Path(root) / name).unlink()
                removed.append(str((Path(root) / name).relative_to(dest)))
    return sorted(removed)


# ---------------------------------------------------------------- tests


def _sandbox_profile(writable: list, unreadable: list, network: bool = False, readable=()) -> str:
    """`readable` wins over `unreadable`: later SBPL rules override earlier ones."""
    def paths(items):  # SBPL string literals quote the same way as JSON
        return " ".join(f"(subpath {json.dumps(str(p))})" for p in items)

    return (
        "(version 1)(allow default)" + ("" if network else "(deny network*)") + "(deny file-write*)"
        f"(allow file-write* {paths(writable)} (regex #\"^/dev/\"))"
        f"(deny file-read-data {paths(unreadable)})"
        + (f"(allow file-read-data {paths(readable)})" if readable else "")
    )


def _require_sandbox() -> str:
    exe = shutil.which("sandbox-exec")
    probe = (subprocess.run([exe, "-p", "(version 1)(allow default)", "/usr/bin/true"], capture_output=True, timeout=30)
             if exe else None)
    if exe is None or probe is None or probe.returncode:
        raise SandboxUnavailable("sandbox-exec is not usable here; refusing to run agents or another repo's tests unsandboxed")
    return exe


def _test_cmd(task: dict, workdir: Path, root: Path, targets: list, report: Path) -> list:
    rel = [os.path.relpath(root / t, workdir) for t in targets]
    if task["runner"] == "pytest":
        pythons = [root / d / "bin" / "python" for d in task.get("deps") or []]
        python = next((str(p) for p in pythons if p.exists()), sys.executable)
        return [python, "-m", "pytest", "-q", "--tb=no", "-rA", "-p", "no:cacheprovider", *rel]
    script = {"vitest": "vitest/vitest.mjs", "jest": "jest/bin/jest.js"}[task["runner"]]
    found = [base / "node_modules" / script for base in (workdir, root)]
    entry = next((str(p) for p in found if p.is_file()), None)
    if not entry:
        raise RuntimeError(f"{task['runner']} is not installed in the snapshot")
    if task["runner"] == "vitest":
        return ["node", entry, "run", "--reporter=json", f"--outputFile={report}", *rel]
    return ["node", entry, "--json", f"--outputFile={report}", "--runTestsByPath", *rel]


def parse_json_report(data: dict, root: Path) -> dict:
    """vitest and jest JSON report -> "file::full test name" -> pytest-style outcome."""
    names = {"passed": "PASSED", "failed": "FAILED"}
    out = {}
    for suite in data.get("testResults", []):
        rel = os.path.relpath(os.path.realpath(suite["name"]), root)
        results = suite.get("assertionResults") or []
        if not results and suite.get("status") == "failed":
            out[rel] = "ERROR"  # the file did not load
        for r in results:
            node = f"{rel}::{r.get('fullName') or r.get('title')}"
            if out.get(node) != "FAILED":  # two tests of one name: the failing one counts
                out[node] = names.get(r.get("status"), "SKIPPED")
    return out


def run_tests(task: dict, cwd, targets, timeout=900) -> dict:
    """Same shape as atlas_history_bench.run_pytest. `cwd` is the snapshot root, targets are relative to it."""
    import atlas_history_bench as hb  # lazy: it imports this module

    if (task.get("repo") or "self") == "self":
        return hb.run_pytest(Path(cwd), targets, timeout=timeout)
    sandbox = _require_sandbox()
    root = Path(cwd).resolve()
    wd = task.get("workdir") or "."
    with tempfile.TemporaryDirectory(prefix="bench-run-") as tmp:
        scratch = Path(tmp).resolve()
        (scratch / "home").mkdir()
        report = scratch / "report.json"
        env = {
            "PATH": os.environ.get("PATH", ""), "LANG": os.environ.get("LANG", "en_US.UTF-8"),
            "TMPDIR": str(scratch), "HOME": str(scratch / "home"), "CI": "1",
        }
        profile = _sandbox_profile([root, scratch], [task_repo(task)])
        cmd = [sandbox, "-p", profile, *_test_cmd(task, root / wd, root, list(targets), report)]
        proc = subprocess.Popen(cmd, cwd=str(root / wd), env=env, stdin=subprocess.DEVNULL, start_new_session=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        try:
            output = proc.communicate(timeout=timeout)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            return {"rc": -9, "outcomes": {}, "timeout": True, "tail": ""}
        if task["runner"] == "pytest":
            prefix = "" if wd == "." else wd + "/"
            outcomes = {prefix + k: v for k, v in hb.parse_pytest(output).items()}
        else:
            outcomes = parse_json_report(json.loads(report.read_text()), root) if report.is_file() else {}
    return {"rc": proc.returncode, "outcomes": outcomes, "timeout": False, "tail": output[-400:]}


# ---------------------------------------------------------------- validation


def validate(task: dict, work: Path, timeout=300) -> dict:
    """The history bench rule for another repo's task: fails before, passes after, breaks nothing."""
    import atlas_history_bench as hb

    task = {**DEFAULTS, **task}
    ev = {"id": task["id"], "ok": False}
    dest = Path(work).resolve() / "val" / task["id"]
    try:
        snapshot(task, dest, task["test_files"])
        drop_secrets(dest)
        prepare_deps(task, dest)
        before = run_tests(task, dest, task["test_files"], timeout)
        overlay(task, dest, task["src_files"])
        after = run_tests(task, dest, task["test_files"], timeout)
    except SandboxUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - evidence, not control flow
        ev["error"] = str(exc)[:300]
        return ev
    finally:
        shutil.rmtree(dest, ignore_errors=True)
    bad = sorted(n for n, s in after["outcomes"].items() if s in ("FAILED", "ERROR"))
    ev.update(
        fail_to_pass=hb.fail_to_pass(before["outcomes"], after["outcomes"]),
        before_failed=sorted(n for n, s in before["outcomes"].items() if s in ("FAILED", "ERROR")),
        after_failed=bad,
        broken_by_fix=hb.tests_that_break(before["outcomes"], after["outcomes"]),
        n_tests_after=len(after["outcomes"]),
        timeout=before["timeout"] or after["timeout"],
        tail=after["tail"],
    )
    ev["ok"] = bool(ev["fail_to_pass"]) and not bad and not ev["broken_by_fix"] and not ev["timeout"]
    return ev


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("--candidates", required=True, help="JSON {tasks: [...]} or a list")
    v.add_argument("--work", required=True)
    args = ap.parse_args(argv)
    data = json.loads(Path(args.candidates).read_text())
    results = []
    for task in data["tasks"] if isinstance(data, dict) else data:
        ev = validate(task, Path(args.work))
        results.append(ev)
        print(json.dumps({"id": ev["id"], "ok": ev["ok"], "f2p": len(ev.get("fail_to_pass", [])),
                          "after_failed": len(ev.get("after_failed", [])), "err": ev.get("error", "")[:150]}),
              flush=True)
    Path(args.work).mkdir(parents=True, exist_ok=True)
    (Path(args.work) / "validation.json").write_text(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
