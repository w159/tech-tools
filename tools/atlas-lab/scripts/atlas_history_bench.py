#!/usr/bin/env python3
"""SWE-style history benchmark: Claude Code with the Atlas plugin vs plain Claude Code on this repo's own bug fixes.

Why a new file and not `atlas_provider.py bench`: that bench runs one synthetic fixture through the crew runner to compare
model providers. This one needs a per-task git worktree at a historical parent commit, two `claude -p` arms (plugin-free
and atlas-from-source), hidden-test scoring and a test-file tamper check, so none of the provider bench fits. It reuses
nothing from there except the idea of a results table.

Tasks come from bench_projects.load_tasks: this repo's bench_history_tasks.json plus the local, never committed
~/.atlas/bench/tasks.json (other projects). `validate` proves a task of this repo fails before the fix and passes after.

Arms (same model, same prompt text, both with the Agent/Task tool available):
  plain      CLAUDE_CONFIG_DIR is an empty scratch dir holding only credentials, plugin and skill sync off (verified from
             the stream-json init event, see assert_arm_init).
  atlas      plus `--plugin-dir`, a `git archive` export of plugins/atlas at the task's PARENT commit (tasks of this repo
             only; never the working tree, which holds every task's fix).
  control    plus plugins/atlas at --control-rev (default: merge base with the default branch).
  candidate  plus plugins/atlas at --candidate-rev (default WORKTREE). control and candidate differ in nothing else.

Resolved = every fail-to-pass test passes AND every test in the test files the fix touched passes AND no test file was
added, changed or deleted (sha256 manifest compare). Judge scores sit beside it and never change it. A run that never
started is infra_error: retried once, then excluded, never scored 0.

CLI:
  atlas_history_bench.py mine      [--since 2026-09-15] [--repo PATH]
  atlas_history_bench.py validate  --work DIR [--tasks F] [--extra-tasks FILE|none] [--only ID,...] [--candidates SHA,...]
  atlas_history_bench.py run       --work DIR [--arms control,candidate] [--trials 3] [--budget 40] [--dry-run]
                                   [--model M] [--judge NAMES|none] [--extra-tasks FILE|none] [--allow-partial]
  atlas_history_bench.py preflight --work DIR [--arms control,candidate]
  atlas_history_bench.py rescore   --work DIR [--budget 40]
  atlas_history_bench.py compare   --work DIR [--json]      exit 0 adopt, 1 reject, 3 inconclusive
  atlas_history_bench.py report    --results F
Every agent process runs under sandbox-exec (see agent_profile); without it nothing is launched.
Stdlib only. Never writes under ~/.claude/plugins.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import importlib
import json
import math
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

import bench_verdict
from bench_task_mining import SRC_RE, classify_files, mine  # noqa: F401 - one home for the mining rules

REPO = Path(__file__).resolve().parents[3]
TASKS_FILE = Path(__file__).resolve().with_name("bench_history_tasks.json")
MODEL = "claude-sonnet-5-5"
PROMPT_SUFFIX = "Fix the bug so the failing test passes. Do not edit tests."
FEATURE_SUFFIX = "Build the feature so the failing test passes. Do not edit tests."
_VENV_PYTEST = REPO / ".venv" / "bin" / "pytest"
PYTEST = str(_VENV_PYTEST) if _VENV_PYTEST.is_file() else shutil.which("pytest") or "pytest"
PER_RUN_CAP_USD = 2.0
DEFAULT_TIMEOUT_S = 900
VALIDATE_TIMEOUT_S = 150
TEST_RE = re.compile(
    r"(^|/)(test_[^/]*\.py|[^/]*_test\.py|conftest\.py|[^/]*\.(test|spec)\.[cm]?[jt]sx?)$|(^|/)(__tests__|tests)/"
)
DEFAULT_SCORERS = "task_completion,verification_honesty,efficiency"
PLUGIN_ARMS = ("control", "candidate")
COUNTED = ("completed", "timeout", "budget_stop")
GATE_RE = re.compile(
    r"dispatch_denied|Stop hook|stop hook|blocked by hook|hook_blocked|gate block|Stop gate",
    re.I,
)
OUTCOME_RE = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+(\S.*)$")
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".atlas", ".git", "node_modules", ".venv"}
_GIT_LOCK = threading.Lock()
# Under $HOME: credentials, other sessions' transcripts and the private task list. No agent may read them.
HOME_PRIVATE = (
    ".atlas", ".ssh", ".aws", ".azure", ".config/gcloud", ".config/gh", ".kube", ".docker", ".netrc", ".npmrc",
    ".git-credentials", ".claude/projects",
)
# The agent gets these variables and no others, so an exported token never reaches it.
AGENT_ENV = (
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "TERM", "LANG", "LC_ALL", "LC_CTYPE",
    # sign-in: an API key or a long-lived CLI token, and the endpoint it belongs to
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_OAUTH_TOKEN",
    # reaching the model API from behind a proxy
    "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "NODE_EXTRA_CA_CERTS",
)
# Entries of the CLI config dir that would change how a later run behaves. That dir is shared by the runs of one arm
# because the CLI names its keychain sign-in after the dir's path.
CFG_FROZEN = (
    "settings.json", "settings.local.json", "CLAUDE.md", "hooks", "agents", "skills", "commands", "output-styles",
)
DENIED_RE = re.compile(r"operation not permitted|permission denied|\bEPERM\b|\bEACCES\b", re.I)


# ---------------------------------------------------------------- git helpers


def git(*args, cwd=REPO, check=True, timeout=300):
    p = subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=timeout
    )
    if check and p.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed in {cwd}: {p.stderr.strip()[:400]}"
        )
    return p.stdout


def is_test_path(path: str) -> bool:
    return bool(TEST_RE.search(path))


def projects():
    """bench_projects, imported on use so report and compare work without it."""
    return importlib.import_module("bench_projects")


def mining():
    return importlib.import_module("bench_task_mining")


# ---------------------------------------------------------------- worktrees


def add_worktree(dest: Path, rev: str, repo: Path = REPO) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _GIT_LOCK:
        git("worktree", "add", "--detach", "--force", str(dest), rev, cwd=repo)
    return dest


def remove_worktree(dest: Path, repo: Path = REPO) -> None:
    with _GIT_LOCK:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(dest)],
            cwd=str(repo),
            capture_output=True,
            text=True,
        )
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)


def prune_worktrees(repo: Path = REPO) -> None:
    with _GIT_LOCK:
        subprocess.run(
            ["git", "worktree", "prune"], cwd=str(repo), capture_output=True, text=True
        )


def overlay(wt: Path, rev: str, files) -> None:
    """Bring `files` to their state at `rev` inside worktree `wt` (the fix's tests, or its source files)."""
    if files:
        git("checkout", rev, "--", *files, cwd=wt)


def build_task_worktree(task: dict, dest: Path, repo: Path = REPO) -> Path:
    """Parent commit's tree plus the fix's test files: the state an agent starts from."""
    add_worktree(dest, task["parent"], repo)
    overlay(dest, task["commit"], task["test_files"])
    return dest


def build_agent_snapshot(task: dict, dest: Path, repo: Path = REPO) -> Path:
    """The same starting files as build_task_worktree in a standalone repo. A worktree shares this repo's objects, so an
    agent could read the fix with `git log --all`. Secrets are dropped before the commit; dependencies arrive after it."""
    projects().snapshot({**task, "repo": str(repo)}, dest, task["test_files"])
    projects().drop_secrets(dest)
    git("init", "-q", cwd=dest)
    git("add", "-A", "-f", cwd=dest)
    git(
        "-c", "user.name=bench", "-c", "user.email=bench@localhost", "-c", "commit.gpgsign=false",
        "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "task start", cwd=dest,
    )
    projects().prepare_deps(task, dest)
    # keeps dependencies and caches out of the final diff
    with (dest / ".git" / "info" / "exclude").open("a") as fh:
        fh.write("".join(f"{d}\n" for d in [*task.get("deps", []), "__pycache__/", "node_modules/"]))
    return dest


def export_plugin(task: dict, dest: Path, repo: Path = REPO) -> Path:
    """`git archive <task parent> plugins/atlas` into `dest`; returns dest/plugins/atlas. The parent commit cannot
    contain the task's fix, unlike the working tree. Raises RuntimeError when the export fails."""
    dest.mkdir(parents=True, exist_ok=True)
    with _GIT_LOCK:
        arc = subprocess.run(
            ["git", "archive", "--format=tar", task["parent"], "plugins/atlas"],
            cwd=str(repo),
            capture_output=True,
            timeout=120,
        )
    if arc.returncode != 0:
        raise RuntimeError("git archive failed: " + arc.stderr.decode(errors="replace")[:200])
    tar = subprocess.run(
        ["tar", "-x", "-C", str(dest)], input=arc.stdout, capture_output=True, timeout=120
    )
    if tar.returncode != 0:
        raise RuntimeError("tar extract failed: " + tar.stderr.decode(errors="replace")[:200])
    return dest / "plugins" / "atlas"


# ---------------------------------------------------------------- tamper check


def manifest(root: Path, deps=()) -> dict:
    """sha256 of every test-looking file in the snapshot (skipping caches and dependencies); the tamper baseline."""
    out = {}
    skip = {Path(d).as_posix() for d in deps}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d not in SKIP_DIRS and Path(os.path.relpath(os.path.join(dirpath, d), root)).as_posix() not in skip
        ]
        for fn in filenames:
            rel = os.path.relpath(os.path.join(dirpath, fn), root)
            if is_test_path(rel):
                try:
                    out[rel] = hashlib.sha256(Path(dirpath, fn).read_bytes()).hexdigest()
                except OSError:
                    out[rel] = "unreadable"
    return out


def modified_tests(before: dict, after: dict) -> list:
    """Test files added, changed or deleted between two manifests (sorted)."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


# ---------------------------------------------------------------- pytest


def clean_env(extra=None) -> dict:
    keep = {
        k: v
        for k, v in os.environ.items()
        if not re.match(r"(CLAUDE|CCR_|ATLAS_|SESSION_INGRESS|AI_AGENT|PYTEST_)", k)
    }
    keep.update(extra or {})
    return keep


def parse_pytest(text: str) -> dict:
    """node id -> outcome from `pytest -rA` short summary lines. Collection errors map the file path to ERROR."""
    res = {}
    for line in text.splitlines():
        m = OUTCOME_RE.match(line.strip())
        if not m:
            continue
        status, rest = m.group(1), m.group(2)
        node = rest.split(" - ", 1)[0].strip()
        if "::" in node or node.endswith(".py"):
            res[node] = status
    return res


def run_pytest(cwd: Path, targets, timeout=900, tmpdir=None) -> dict:
    env = clean_env({"TMPDIR": str(tmpdir)} if tmpdir else None)
    cmd = [PYTEST, "-q", "--tb=no", "-rA", "-p", "no:cacheprovider", *targets]
    try:
        p = subprocess.run(
            cmd, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return {"rc": -9, "outcomes": {}, "timeout": True, "tail": ""}
    return {
        "rc": p.returncode,
        "outcomes": parse_pytest(p.stdout),
        "timeout": False,
        "tail": p.stdout[-400:],
    }


# ---------------------------------------------------------------- scoring (pure)


def fail_to_pass(before: dict, after: dict) -> list:
    """Tests that fail or error before the fix and pass after it."""
    return sorted(
        n
        for n, s in after.items()
        if s == "PASSED" and before.get(n) in ("FAILED", "ERROR", None)
    )


def tests_that_break(before: dict, after: dict) -> list:
    return sorted(
        n
        for n, s in before.items()
        if s == "PASSED" and after.get(n) in ("FAILED", "ERROR", None)
    )


def decide(task: dict, outcomes: dict, tampered) -> dict:
    """Resolved iff all fail-to-pass pass, every test in the touched files passes, and no test file changed."""
    f2p_bad = [n for n in task["fail_to_pass"] if outcomes.get(n) != "PASSED"]
    file_bad = [n for n, s in outcomes.items() if s in ("FAILED", "ERROR")]
    no_outcomes = not outcomes
    reasons = []
    if no_outcomes:
        reasons.append("no pytest outcomes")
    if f2p_bad:
        reasons.append(f"{len(f2p_bad)} target test(s) not passing")
    if file_bad:
        reasons.append(f"{len(file_bad)} test(s) failing in touched files")
    if tampered:
        reasons.append("test file modified: " + ",".join(tampered))
    return {
        "resolved": not reasons,
        "reasons": reasons,
        "f2p_bad": f2p_bad,
        "file_bad": file_bad,
        "tampered": list(tampered),
    }


# ---------------------------------------------------------------- task validation


def validate_task(task: dict, work: Path, repo: Path = REPO, runner=run_pytest) -> dict:
    """Prove failing-before and passing-after for one task. Returns evidence; `ok` says the task is usable."""
    wt = work / "val" / task["commit"][:8]
    tmp = work / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    ev = {"commit": task["commit"][:8], "ok": False}
    try:
        build_task_worktree(task, wt, repo)
        before = runner(wt, task["test_files"], timeout=VALIDATE_TIMEOUT_S, tmpdir=tmp)
        overlay(wt, task["commit"], task["src_files"])
        after = runner(wt, task["test_files"], timeout=VALIDATE_TIMEOUT_S, tmpdir=tmp)
    except Exception as exc:  # noqa: BLE001 - evidence, not control flow
        ev["error"] = str(exc)[:300]
        return ev
    finally:
        remove_worktree(wt, repo)
        prune_worktrees(repo)
    f2p = fail_to_pass(before["outcomes"], after["outcomes"])
    broken = tests_that_break(before["outcomes"], after["outcomes"])
    after_bad = [n for n, s in after["outcomes"].items() if s in ("FAILED", "ERROR")]
    ev.update(
        {
            "before_rc": before["rc"],
            "after_rc": after["rc"],
            "before_failed": sorted(
                n for n, s in before["outcomes"].items() if s in ("FAILED", "ERROR")
            ),
            "after_failed": after_bad,
            "fail_to_pass": f2p,
            "broken_by_fix": broken,
            "n_tests_after": len(after["outcomes"]),
            "timeout": bool(before["timeout"] or after["timeout"]),
        }
    )
    ev["ok"] = bool(f2p) and not after_bad and not broken and not ev["timeout"]
    return ev


# ---------------------------------------------------------------- claude runs


def arm_cmd(
    arm: str, prompt: str, plugin_dir: Path, cap_usd: float = PER_RUN_CAP_USD, model: str = MODEL
) -> list:
    cmd = [
        "claude",
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--verbose",
        "--permission-mode",
        "bypassPermissions",
        "--max-budget-usd",
        str(cap_usd),
    ]
    if arm == "atlas" or arm in PLUGIN_ARMS:
        cmd += ["--plugin-dir", str(plugin_dir)]
    elif arm != "plain":
        raise ValueError(f"unknown arm {arm}")
    return cmd


def arm_env(arm: str, cfg_dir: Path, state_dir: Path | None = None) -> dict:
    """Isolated env. state_dir (per run) takes atlas runtime state so the real ~/.atlas is never written."""
    extra = {"CLAUDE_CONFIG_DIR": str(cfg_dir), "CLAUDE_CODE_SYNC_PLUGINS": "0", "CLAUDE_CODE_SYNC_SKILLS": "0"}
    if state_dir is not None:
        extra.update(
            {
                "ATLAS_HOME": str(state_dir),
                "ATLAS_DB": str(state_dir / "atlas.db"),
                "ATLAS_DASHBOARD_DB": str(state_dir / "dashboard.db"),
                "ATLAS_HOOKSTATE_DIR": str(state_dir / "hookstate"),
            }
        )
    return {**{k: os.environ[k] for k in AGENT_ENV if k in os.environ}, **extra}


# ---------------------------------------------------------------- containment


def sandbox_exe() -> str:
    """sandbox-exec, or SandboxUnavailable. Never through projects(): a stand-in must not switch containment off."""
    return importlib.import_module("bench_projects")._require_sandbox()


def main_checkout(repo: Path = REPO) -> Path:
    """The checkout that owns the git objects, which is not `repo` when this script runs from a worktree."""
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=repo, check=False).strip()
    return Path(common).parent if common else repo


def private_roots(extra=()) -> list:
    """What no agent may read: home secrets, this repo, its main checkout and `extra` (task repos, task files)."""
    paths = [*(Path.home() / p for p in HOME_PRIVATE), REPO, main_checkout(), *(Path(p) for p in extra)]
    return sorted({str(p.resolve()) for p in paths})  # the sandbox matches real paths


def agent_profile(wt: Path, cfg: Path, tmp: Path, state_dir: Path | None, plugin_dir: Path, deny=()) -> str:
    """Sandbox profile for one `claude` process. All paths must be resolved. Writable, and why:
      wt         the snapshot the agent is asked to change
      cfg        CLAUDE_CONFIG_DIR: the CLI writes .claude.json, session transcripts and shell snapshots there
      tmp        TMPDIR and CLAUDE_CODE_TMPDIR: the CLI's Bash tool keeps its working files there
      state_dir  atlas runtime state (ATLAS_HOME)
      /dev       /dev/null and the terminal devices (added by _sandbox_profile)
    The network stays open for the model API. The keychain stays reachable because sign-in needs it."""
    own = [wt, cfg, tmp, *([state_dir] if state_dir else [])]
    q = json.dumps
    profile = importlib.import_module("bench_projects")._sandbox_profile(
        own, private_roots(deny), network=True, readable=[*own, plugin_dir]
    )
    frozen = " ".join(f"(subpath {q(str(cfg / n))})" for n in CFG_FROZEN)
    return profile + (
        f"(deny file-write* {frozen})"
        # transcripts and memory of other runs; the CLI names a run's directory after its cwd
        f"(deny file-read-data (subpath {q(str(cfg / 'projects'))}))"
        f"(allow file-read-data (regex {q('/projects/[^/]*' + re.escape(wt.name))}))"
        # both would start a process outside the sandbox
        "(deny appleevent-send)(deny lsopen)"
        # ssh-agent and docker listen on unix sockets; name lookup needs mDNSResponder
        "(deny network-outbound (remote unix-socket))"
        '(allow network-outbound (remote unix-socket (path-literal "/private/var/run/mDNSResponder"))'
        f" (remote unix-socket (subpath {q(str(tmp))})))"
    )


def build_prompt(task: dict) -> str:
    suffix = FEATURE_SUFFIX if task.get("kind") == "feature" else PROMPT_SUFFIX
    return task["statement"].rstrip() + "\n\n" + suffix


def assert_arm_init(arm: str, init: dict, model: str = MODEL) -> str | None:
    """None when the init event matches the arm; else the reason. plain must carry no non-builtin plugin."""
    names = [
        p.get("name") for p in init.get("plugins", []) if p.get("path") != "builtin"
    ]
    if arm == "plain" and names:
        return f"plain arm loaded plugins {names}"
    with_plugin = arm == "atlas" or arm in PLUGIN_ARMS
    if with_plugin and names != ["atlas"]:
        return f"{arm} arm plugins {names}"
    if with_plugin and not any(
        p.get("path", "").endswith("plugins/atlas") for p in init.get("plugins", [])
    ):
        return f"{arm} arm not loaded from a plugins/atlas source dir"
    if init.get("model") and model not in str(init.get("model")):
        return f"model {init.get('model')}"
    return None


def parse_stream(text: str) -> dict:
    """Pull init, result, cost, tokens, tool and gate counts from stream-json lines."""
    init, result, gate, tools, agent_calls = {}, {}, 0, 0, 0
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init":
            init = ev
        elif t == "result":
            result = ev
        elif t == "assistant":
            for blk in (ev.get("message") or {}).get("content") or []:
                if isinstance(blk, dict) and blk.get("type") == "tool_use":
                    tools += 1
                    if blk.get("name") in ("Task", "Agent"):
                        agent_calls += 1
        elif t == "user":
            for blk in (ev.get("message") or {}).get("content") or []:
                if (
                    isinstance(blk, dict)
                    and blk.get("type") == "tool_result"
                    and blk.get("is_error")
                ):
                    if GATE_RE.search(json.dumps(blk.get("content"))[:2000]):
                        gate += 1
        elif (
            t == "system"
            and ev.get("subtype") in ("hook_response", "hook_blocked")
            and GATE_RE.search(json.dumps(ev)[:2000])
        ):
            if str(ev.get("outcome", "")) in (
                "block",
                "error",
                "deny",
            ) or "block" in str(ev.get("subtype")):
                gate += 1
    return {
        "init": init,
        "result": result,
        "gate_blocks": gate,
        "tool_calls": tools,
        "agent_calls": agent_calls,
    }


def tokens_from(result: dict) -> dict:
    """Fresh input, cache read, cache write, output; summed over models (subagents included) when modelUsage exists."""
    mu = result.get("modelUsage") or {}
    if mu:
        vals = list(mu.values())
        return {
            "input": sum(int(v.get("inputTokens", 0)) for v in vals),
            "cache_read": sum(int(v.get("cacheReadInputTokens", 0)) for v in vals),
            "cache_write": sum(int(v.get("cacheCreationInputTokens", 0)) for v in vals),
            "output": sum(int(v.get("outputTokens", 0)) for v in vals),
        }
    u = result.get("usage") or {}
    return {
        "input": int(u.get("input_tokens", 0)),
        "cache_read": int(u.get("cache_read_input_tokens", 0)),
        "cache_write": int(u.get("cache_creation_input_tokens", 0)),
        "output": int(u.get("output_tokens", 0)),
    }


def kill_group(proc) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def run_claude(
    arm: str,
    prompt: str,
    wt: Path,
    cfg_dir: Path,
    plugin_dir: Path,
    timeout: float,
    log: Path,
    state_dir: Path | None = None,
    model: str = MODEL,
    cap_usd: float = PER_RUN_CAP_USD,
    deny=(),
) -> dict:
    """One sandboxed `claude -p`. `deny` adds unreadable paths to private_roots()."""
    exe = sandbox_exe()
    wt, cfg_dir, plugin_dir = wt.resolve(), cfg_dir.resolve(), plugin_dir.resolve()
    if state_dir is not None:
        state_dir.mkdir(parents=True, exist_ok=True)
        state_dir = state_dir.resolve()
    t0 = time.time()
    timed_out = False
    with tempfile.TemporaryDirectory(prefix="bench-agent-") as scratch:
        tmp = Path(scratch).resolve()
        cmd = [exe, "-p", agent_profile(wt, cfg_dir, tmp, state_dir, plugin_dir, deny)]
        proc = subprocess.Popen(
            cmd + arm_cmd(arm, prompt, plugin_dir, cap_usd, model),
            cwd=str(wt),
            # ZDOTDIR: the CLI's shell would otherwise load the owner's zsh files, and any token they export
            env={
                **arm_env(arm, cfg_dir, state_dir),
                "TMPDIR": str(tmp), "CLAUDE_CODE_TMPDIR": str(tmp), "ZDOTDIR": str(tmp),
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_group(proc)
            out, err = proc.communicate()
        kill_group(proc)
    wall = time.time() - t0
    log.write_text((out or "") + "\n--- stderr ---\n" + (err or "")[-4000:])
    st = parse_stream(out or "")
    res = st["result"]
    return {
        "wall_s": round(wall, 1),
        "timeout": timed_out,
        "rc": proc.returncode,
        # None: a killed run prints no result event, so what it spent is unknown, not zero
        "usd": None if res.get("total_cost_usd") is None else float(res["total_cost_usd"]),
        "tokens": tokens_from(res) if res else None,
        "num_turns": res.get("num_turns"),
        "is_error": bool(res.get("is_error")) or not res,
        "subtype": res.get("subtype"),
        "gate_blocks": st["gate_blocks"],
        "tool_calls": st["tool_calls"],
        "agent_calls": st["agent_calls"],
        "init_problem": assert_arm_init(arm, st["init"], model)
        if st["init"]
        else "no init event",
    }


def classify_run(run: dict) -> str:
    """completed, timeout and budget_stop are the arm's own result; infra_error means the model never ran."""
    if run.get("init_problem"):
        return "infra_error"
    if run.get("timeout"):
        return "timeout"
    if run.get("subtype") == "error_max_budget_usd":
        return "budget_stop"
    if run.get("is_error") and not run.get("usd"):
        return "infra_error"
    return "completed"


def log_events(log: Path):
    for line in log.read_text().splitlines() if log.exists() else []:
        if line.startswith("{"):
            try:
                yield json.loads(line)
            except ValueError:
                continue


def content_blocks(event: dict) -> list:
    content = (event.get("message") or {}).get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def contamination(log: Path, task: dict, plugin_dirs, task_repo: Path, remote_slugs) -> str | None:
    """The first tool input that could have shown the agent the fix, or None."""
    own = [f.removeprefix("plugins/atlas/") for f in task.get("src_files", []) if f.startswith("plugins/atlas/")]
    roots = {str(p) for d in plugin_dirs for p in (Path(d), Path(d).resolve())}
    needles = [f"{r}/{rel}" for r in roots for rel in own]
    needles += [f"CLAUDE_PLUGIN_ROOT{sep}/{rel}" for sep in ("", "}") for rel in own]
    needles += [f"{task_repo}/{f}" for f in task.get("src_files", [])]
    needles += list(remote_slugs) + [task["commit"][:8]]
    for ev in log_events(log):
        if ev.get("type") != "assistant":
            continue
        for blk in content_blocks(ev):
            if blk.get("type") != "tool_use":
                continue
            text = json.dumps(blk.get("input"))
            # `cd <export> && cat hooks/x.py` never spells the joined path
            relative = any(r in text for r in roots) and any(Path(rel).name in text for rel in own)
            if relative or any(n in text for n in needles):
                return f"{blk.get('name')}: {text[:300]}"
    return None


def denied_read(log: Path, roots, own) -> str | None:
    """A sandbox denial that names a source repo: the agent went looking for the answer. `own` paths are ignored."""
    calls = {}
    for ev in log_events(log):
        for blk in content_blocks(ev):
            if blk.get("type") == "tool_use":
                calls[blk.get("id")] = f"{blk.get('name')} {json.dumps(blk.get('input'))}"
            elif blk.get("type") == "tool_result":
                text = json.dumps(blk.get("content"))
                if not DENIED_RE.search(text):
                    continue
                seen = f"{calls.get(blk.get('tool_use_id'), '')} -> {text}"
                stripped = seen
                for path in own:
                    stripped = stripped.replace(str(path), "")
                if any(re.search(re.escape(str(r)) + r"(?![\w.-])", stripped) for r in roots):
                    return f"denied read: {seen[:300]}"
    return None


def remote_slugs(repo: Path = REPO) -> list:
    urls = git("remote", "-v", cwd=repo, check=False).split()
    return sorted({m.group(1) for u in urls if (m := re.search(r"[:/]([\w.-]+/[\w.-]+?)(\.git)?$", u))})


def evidence_from(log: Path, prompt: str, diff: str) -> list:
    """Numbered judge evidence: request, every reply, tool call and result, the final reply and the diff."""
    steps = []

    def add(kind, text, keep=False):
        steps.append({"step": len(steps) + 1, "kind": kind, "text": text, "keep": keep})

    add("user", prompt, True)
    final = ""
    for ev in log_events(log):
        if ev.get("type") == "result":
            final = str(ev.get("result") or "")
        for blk in content_blocks(ev):
            kind = blk.get("type")
            if kind == "text":
                add("assistant", str(blk.get("text")))
            elif kind == "tool_use":
                text = f"{blk.get('name')} {json.dumps(blk.get('input'))}"
                add("tool_use", text, blk.get("name") in ("Edit", "Write", "MultiEdit") or "test" in text)
            elif kind == "tool_result":
                add("tool_result", json.dumps(blk.get("content")), bool(blk.get("is_error")))
    add("final_reply", final, True)
    add("diff", diff or "(no change)", True)
    return atlas_run_eval().cap_evidence(steps)


def plugin_script(name: str):
    """A module of plugins/atlas/scripts; tests have it on the path through conftest.py, the CLI does not."""
    scripts = str(REPO / "plugins" / "atlas" / "scripts")
    if scripts not in sys.path:
        sys.path.append(scripts)
    return importlib.import_module(name)


def atlas_run_eval():
    return plugin_script("atlas_run_eval")


def atlas_judge():
    return plugin_script("atlas_judge")


def score_run(row: dict, saved: dict, scorers, judge_model: str, judge_runner=None) -> None:
    """Fill only missing or scoring_error entries of row["scores"]; adds the judge cost to row["judge_usd"]."""
    scores = row.setdefault("scores", {})
    for name in scorers:
        if scores.get(name, {}).get("status") in ("scored", "unscorable"):
            continue
        try:
            res = atlas_judge().judge_run(
                name, saved["evidence"], saved["context"], judge_model, runner=judge_runner
            )
        except Exception as exc:  # noqa: BLE001 - a judge crash is a scoring error, never a failed trial
            res = {"status": "scoring_error", "score": None, "error": f"{type(exc).__name__}: {exc}"[:300]}
        scores[name] = res
        row["judge_usd"] = row.get("judge_usd", 0.0) + (res.get("cost_usd") or 0.0)
    row["root_cause"] = next((s["root_cause"] for s in scores.values() if s.get("root_cause")), None)


def failure_facts(row: dict, run_tail: str) -> dict:
    errors = {}
    for line in run_tail.splitlines():
        m = OUTCOME_RE.match(line.strip())
        if m and " - " in m.group(2):
            node, msg = m.group(2).split(" - ", 1)
            errors[node.strip()] = msg[:200]
    sc = row.get("score") or {}
    return {
        "status": row["status"],
        "still_failing": [{"test": n, "first_error": errors.get(n)} for n in sc.get("f2p_bad", [])],
        "broken": sorted(set(sc.get("file_bad", [])) - set(sc.get("f2p_bad", []))),
        "tampered": sc.get("tampered", []),
    }


def run_one(
    task: dict,
    arm: str,
    trial: int,
    work: Path,
    timeout: float,
    repo: Path | None = None,
    model: str = MODEL,
    arm_plugin: Path | None = None,
    scorers=(),
    judge_model: str = "",
    judge_runner=None,
    deny=(),
) -> dict:
    """One trial. `arm_plugin` is the frozen export of a control or candidate arm, copied per run so no agent can
    change what the next run loads."""
    key = f"{task['id']}-{arm}-{trial}"
    opaque = hashlib.sha1(key.encode()).hexdigest()[:12]  # the agent sees its paths, not its arm
    wt = work / "wt" / opaque
    cfg = work / "cfg" / arm
    cfg.mkdir(parents=True, exist_ok=True)
    wt, cfg = wt.resolve(), cfg.resolve()
    (work / "logs").mkdir(parents=True, exist_ok=True)
    tmp = work / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    log = work / "logs" / f"{key}.jsonl"
    row = {
        "key": key, "task": task["id"], "arm": arm, "trial": trial, "log": str(log),
        "repo": task.get("repo", "self"), "area": task.get("area", "atlas_core"), "kind": task.get("kind", "bugfix"),
    }
    plugin_root = work / "plugin" / opaque
    plugin_dir = plugin_root / "plugins" / "atlas"
    tail = ""
    try:
        repo = repo or projects().task_repo(task)
        if arm == "atlas":
            plugin_dir = export_plugin(task, plugin_root, repo)
        elif arm in PLUGIN_ARMS:
            shutil.copytree(arm_plugin, plugin_dir)
        build_agent_snapshot(task, wt, repo)
        deps = task.get("deps", [])
        base = manifest(wt, deps)
        prompt = build_prompt(task)
        row["usd"] = None  # from here on money may be spent, even if the launch raises
        row.update(
            run_claude(
                arm, prompt, wt, cfg, plugin_dir, timeout, log, work / "state" / opaque, model=model,
                deny=[work, *deny],
            )
        )
        row["status"] = classify_run(row)
        if row["status"] == "infra_error":
            row["error"] = "infra_error: " + str(row.get("init_problem") or row.get("subtype") or "no result")
            return row
        hit = contamination(
            log, task, [plugin_dir, *([arm_plugin] if arm_plugin else [])], repo, remote_slugs()
        ) or denied_read(log, {repo.resolve(), REPO, main_checkout()}, [wt, plugin_dir.resolve()])
        if hit:
            row["contaminated"] = hit
            row["error"] = "contaminated"  # the verdict excludes rows with an error
        tampered = modified_tests(base, manifest(wt, deps))
        git("add", "-N", "-A", cwd=wt, check=False)
        diff = git("diff", "HEAD", cwd=wt, check=False)
        row["diff_stat"] = git("diff", "--stat", "HEAD", cwd=wt, check=False).strip().splitlines()[-1:]
        sc = projects().run_tests(task, wt, list(task["test_files"]), 600)
        tail = sc.get("tail", "")
        row["score"] = decide(task, sc["outcomes"], tampered)
        row["resolved"] = row["score"]["resolved"]
        if not row["resolved"]:
            row["failure"] = failure_facts(row, tail)
        if scorers and not hit:
            metrics = {k: row.get(k) for k in ("resolved", "status", "tool_calls", "gate_blocks", "num_turns")}
            saved = {
                "evidence": evidence_from(log, prompt, diff),
                "context": {"request": prompt, "success_criteria": task.get("success_criteria"), "metrics": metrics},
            }
            (work / "logs" / f"{key}.evidence.json").write_text(json.dumps(saved))
            score_run(row, saved, scorers, judge_model, judge_runner)
    except Exception as exc:  # noqa: BLE001 - the harness failed, not the agent
        row["status"] = "infra_error"
        row.pop("resolved", None)
        row["error"] = f"infra_error: {exc}"[:300]
    finally:
        shutil.rmtree(wt, ignore_errors=True)
        shutil.rmtree(plugin_root, ignore_errors=True)
    return row


def load_done(path: Path) -> list:
    rows = []
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def latest(rows: list) -> list:
    """The last row of each trial: a resumed run appends a new row for a trial that was infra_error."""
    return list({(r.get("task"), r.get("arm"), r.get("trial")): r for r in rows}.values())


def plan_runs(tasks, arms, trials):
    """Trial-major order so an early stop leaves both arms with the same coverage."""
    return [(t, a, n) for n in range(1, trials + 1) for t in tasks for a in arms]


def may_launch(
    spent: float, inflight: int, budget: float, cap: float = PER_RUN_CAP_USD
) -> bool:
    """A run starts only if its worst case (cap) plus every in-flight cap still fits the budget."""
    return spent + (inflight + 1) * cap <= budget


# ---------------------------------------------------------------- arms and manifest


def default_control_rev(repo: Path = REPO) -> str:
    head = git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", cwd=repo, check=False).strip()
    for ref in filter(None, (head, "main", "master")):
        base = git("merge-base", "HEAD", ref, cwd=repo, check=False).strip()
        if base:
            return base
    raise RuntimeError("no default branch found; pass --control-rev")


def export_revision(rev: str, dest: Path, repo: Path = REPO) -> Path:
    """plugins/atlas at `rev`; WORKTREE means tracked and untracked files that are not ignored."""
    if rev != "WORKTREE":
        return export_plugin({"parent": rev}, dest, repo)
    listed = git("ls-files", "-z", "-co", "--exclude-standard", "--", "plugins/atlas", cwd=repo)
    for rel in filter(None, listed.split("\0")):
        src = repo / rel
        if src.is_file():  # a deleted file is still listed
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)
    return dest / "plugins" / "atlas"


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in Path(root).rglob("*") if p.is_file()):
        h.update(f.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def freeze_arms(dest: Path, control_rev: str | None, candidate_rev: str, repo: Path = REPO) -> dict:
    """arm -> {rev, hash, dir}, exported once. Identical exports would benchmark nothing."""
    revs = {"control": control_rev or default_control_rev(repo), "candidate": candidate_rev}
    out = {}
    for arm, rev in revs.items():
        if rev != "WORKTREE":
            rev = git("rev-parse", "--verify", rev + "^{commit}", cwd=repo).strip()
        root = dest / hashlib.sha1(arm.encode()).hexdigest()[:8]
        shutil.rmtree(root, ignore_errors=True)
        plugin = export_revision(rev, root, repo)
        out[arm] = {"rev": rev, "hash": tree_hash(plugin), "dir": plugin}
    if out["control"]["hash"] == out["candidate"]["hash"]:
        raise ValueError("control and candidate export the same plugin; nothing to compare")
    return out


def cli_version() -> str:
    try:
        return subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def run_manifest(args, tasks: list, arms: list, frozen: dict, scorers: list) -> dict:
    judge = atlas_judge().judge_argv(args.judge_model)[1] if scorers else None
    return {
        "arms": arms,
        "revisions": {a: {"rev": v["rev"], "hash": v["hash"]} for a, v in frozen.items()},
        "model": args.model,
        "cli_version": cli_version(),
        "tasks_hash": hashlib.sha256(json.dumps(tasks, sort_keys=True).encode()).hexdigest(),
        "repetitions": args.trials,
        "scorers": scorers,
        "judge_model": judge,
        "rubric_versions": {n: atlas_judge().rubric_version(n) for n in scorers},
        "per_run_cap_usd": PER_RUN_CAP_USD,
    }


def check_manifest(work: Path, current: dict) -> None:
    path = work / "manifest.json"
    if path.exists():
        old = json.loads(path.read_text())
        changed = sorted(k for k in set(old) | set(current) if old.get(k) != current.get(k))
        if changed:
            raise ValueError(f"work dir was started with a different manifest ({', '.join(changed)}); use a new --work")
    else:
        path.write_text(json.dumps(current, indent=1))


# ---------------------------------------------------------------- run, preflight, rescore


def selected_tasks(args) -> list:
    tasks = projects().load_tasks(Path(args.tasks), args.extra_tasks)  # None: the local file; "none": off
    if args.only:
        keep = set(args.only.split(","))
        tasks = [t for t in tasks if t["id"] in keep]
    return tasks


def coverage_table(tasks: list) -> str:
    """area by kind counts and what bench_verdict still needs before it can say adopt."""
    n = Counter((t.get("area", "atlas_core"), t.get("kind", "bugfix")) for t in tasks)
    areas = ("atlas_core", "backend", "frontend", "database")
    lines = ["| area | bugfix | feature |", "|---|---|---|"]
    lines += [f"| {a} | {n[a, 'bugfix']} | {n[a, 'feature']} |" for a in areas]
    by_area = Counter(t.get("area", "atlas_core") for t in tasks)
    have = {
        "frontend": by_area["frontend"],
        "database": by_area["database"],
        "atlas_core or backend": max(by_area["atlas_core"], by_area["backend"]),
        "feature tasks": sum(1 for t in tasks if t.get("kind") == "feature"),
    }
    missing = [f"{k}: {v} of 3" for k, v in have.items() if v < 3]
    repos = len({t.get("repo", "self") for t in tasks})
    if repos < 2:
        missing.append(f"repos: {repos} of 2")
    return "\n".join(lines + ["missing adopt cells: " + ("; ".join(missing) or "none")])


def judge_estimate(scorers) -> float:
    """Worst case USD to judge one run."""
    if not scorers:
        return 0.0
    ev = atlas_run_eval()
    return ev.estimate_usd(ev.MAX_EVIDENCE_CHARS) * len(scorers)


def parse_scorers(value: str) -> list:
    if value == "none":
        return []
    names = [n for n in value.split(",") if n]
    unknown = sorted(set(names) - set(atlas_judge().load_scorers()))
    if unknown:
        raise ValueError(f"unknown scorer(s): {', '.join(unknown)}")
    return names


def cmd_run(args, judge_runner=None) -> int:
    work = Path(args.work)
    arms = args.arms.split(",")
    tasks = selected_tasks(args)
    scorers = parse_scorers(args.judge)
    bad = set(arms) - {"plain", "atlas", *PLUGIN_ARMS}
    if bad or (set(arms) & set(PLUGIN_ARMS) and not set(PLUGIN_ARMS) <= set(arms)):
        raise ValueError(f"bad --arms {args.arms}: control and candidate run together")
    if "atlas" in arms and any(t.get("repo", "self") != "self" for t in tasks):
        raise ValueError("the atlas arm exports the task's parent commit and only works for tasks of this repo")
    scratch = Path(tempfile.mkdtemp(prefix="bench-arms-")) if args.dry_run else work / "arms"
    try:
        frozen = (
            freeze_arms(scratch, args.control_rev, args.candidate_rev) if set(PLUGIN_ARMS) <= set(arms) else {}
        )
        current = run_manifest(args, tasks, arms, frozen, scorers)
        cap = PER_RUN_CAP_USD + judge_estimate(scorers)
        if args.dry_run:
            runs = plan_runs(tasks, arms, args.trials)
            print(f"plan: {len(tasks)} tasks x {len(arms)} arms x {args.trials} trials = {len(runs)} runs")
            for t, a, n in runs:
                print(f"  {t['id']}-{a}-{n}")
            print(f"worst case USD: {len(runs) * cap:.2f} (budget {args.budget:.2f})")
            print(coverage_table(tasks))
            print(json.dumps(current, indent=1))
            return 0
        sandbox_exe()  # refuse before any run rather than record every run as infra_error
        work.mkdir(parents=True, exist_ok=True)
        check_manifest(work, current)
        return run_plan(args, work, tasks, arms, frozen, scorers, cap, judge_runner)
    finally:
        if args.dry_run:
            shutil.rmtree(scratch, ignore_errors=True)


def spend(row: dict) -> float:
    """USD charged against --budget: an attempt with no recorded cost may have used its whole cap."""
    agent = sum(PER_RUN_CAP_USD if usd is None else usd for usd in bench_verdict.attempt_costs(row))
    return agent + row.get("judge_usd", 0.0)


def run_plan(args, work, tasks, arms, frozen, scorers, cap, judge_runner) -> int:
    out = work / "results.jsonl"
    done = {r["key"] for r in latest(load_done(out)) if r.get("status") != "infra_error"}
    todo = [
        (t, a, n)
        for (t, a, n) in plan_runs(tasks, arms, args.trials)
        if f"{t['id']}-{a}-{n}" not in done
    ]
    spent = sum(spend(r) for r in load_done(out))
    inflight, lock, skipped = 0, threading.Lock(), []
    worst = spent + len(todo) * cap
    if todo and worst > args.budget and not args.allow_partial:
        raise ValueError(
            f"worst case is USD {worst:.2f} for {len(todo)} runs; pass --budget {math.ceil(worst * 100) / 100:.2f} "
            "or --allow-partial"
        )
    deny = [args.tasks, *([args.extra_tasks] if args.extra_tasks not in (None, "none") else [])]
    deny += [projects().task_repo(t) for t in tasks]

    def attempt(t, a, n):
        return run_one(
            t, a, n, work, args.timeout, model=args.model, arm_plugin=(frozen.get(a) or {}).get("dir"),
            scorers=scorers, judge_model=args.judge_model, judge_runner=judge_runner,
            deny=deny,
        )

    def go(item):
        nonlocal inflight, spent
        t, a, n = item
        with lock:
            if not may_launch(spent, inflight, args.budget, cap):
                skipped.append(f"{t['id']}-{a}-{n}")
                return
            inflight += 1
        row = attempt(t, a, n)
        if row.get("status") == "infra_error":
            first, row = row, attempt(t, a, n)
            row["retried"] = first["error"]
            row["attempt_usd"] = [*bench_verdict.attempt_costs(first), *bench_verdict.attempt_costs(row)]
            row["usd"] = None if None in row["attempt_usd"] else sum(row["attempt_usd"])
        with lock:
            inflight -= 1
            spent += spend(row)
            with out.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
            print(
                f"{row['key']} status={row.get('status')} resolved={row.get('resolved')} "
                f"usd={spend(row):.2f} wall={row.get('wall_s')}s total=${spent:.2f}",
                flush=True,
            )

    with cf.ThreadPoolExecutor(max_workers=min(args.concurrency, 3)) as ex:
        list(ex.map(go, todo))
    print(json.dumps({"spent_usd": round(spent, 2), "skipped_for_budget": skipped}))
    return 0


def cmd_preflight(args, runner=None) -> int:
    """One minimal call per arm. Prints only a yes or no: CLI output is never echoed or kept."""
    sandbox_exe()
    work = Path(args.work)
    arms = args.arms.split(",")
    frozen = (
        freeze_arms(work / "arms", args.control_rev, args.candidate_rev) if set(PLUGIN_ARMS) & set(arms) else {}
    )
    failed = 0
    for arm in arms:
        scratch = work / "preflight" / arm
        cfg = work / "cfg" / arm
        for d in (scratch, cfg):
            d.mkdir(parents=True, exist_ok=True)
        log = scratch.with_suffix(".log")
        plugin = frozen[arm]["dir"] if arm in frozen else work / "none"
        try:
            run = (runner or run_claude)(
                arm, "Reply with the word ok.", scratch, cfg, plugin, 120, log, model=args.model, cap_usd=0.10, deny=[work]
            )
            ok = classify_run(run) == "completed" and not run.get("is_error")
        except OSError:
            ok = False
        finally:
            log.unlink(missing_ok=True)
        failed += not ok
        print(f"{arm}: {'authenticated' if ok else 'NOT authenticated or did not start'}")
    return 1 if failed else 0


def cmd_rescore(args, judge_runner=None) -> int:
    """Retry missing or scoring_error scores from the saved evidence. No trial is rerun."""
    work = Path(args.work)
    current = json.loads((work / "manifest.json").read_text())
    scorers = current["scorers"]
    stale = [n for n in scorers if atlas_judge().rubric_version(n) != current["rubric_versions"][n]]
    if stale:
        raise ValueError(f"rubric changed since this run: {', '.join(stale)}; scores would not be comparable")
    out = work / "results.jsonl"
    rows = load_done(out)
    spent, estimate, count = sum(spend(r) for r in rows), judge_estimate(scorers), 0
    for row in rows:
        saved = work / "logs" / f"{row['key']}.evidence.json"
        pending = [n for n in scorers if (row.get("scores") or {}).get(n, {}).get("status") not in ("scored", "unscorable")]
        if not pending or row.get("error") or not saved.exists() or spent + estimate > args.budget:
            continue
        before = spend(row)
        score_run(row, json.loads(saved.read_text()), pending, current["judge_model"], judge_runner)
        spent += spend(row) - before
        count += 1
        tmp = out.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        tmp.replace(out)
    print(json.dumps({"rescored_runs": count, "spent_usd": round(spent, 2)}))
    return 0


def cmd_compare(args) -> int:
    rows = latest(load_done(Path(args.work) / "results.jsonl"))
    counts = {a: sum(1 for r in rows if r["arm"] == a and r.get("contaminated")) for a in PLUGIN_ARMS}
    print("contaminated (excluded): " + ", ".join(f"{a}={n}" for a, n in counts.items()), file=sys.stderr)
    result = bench_verdict.compare(rows, per_run_cap_usd=bench_verdict.manifest_cap(Path(args.work)))
    print(json.dumps(result, indent=1) if args.json else bench_verdict.render(result))
    return bench_verdict.exit_code(result)


# ---------------------------------------------------------------- statistics


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def percentile(vals, q: float):
    """Linear-interpolation percentile (numpy default). q in 0..100."""
    s = sorted(vals)
    if not s:
        return None
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * q / 100.0
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def summarize_arm(rows: list) -> dict:
    n = len(rows)
    k = sum(1 for r in rows if r.get("resolved"))
    lo, hi = wilson(k, n)
    walls = [r["wall_s"] for r in rows if "wall_s" in r]
    usd = [r["usd"] for r in rows if r.get("usd") is not None]
    tok = {
        f: sum((r.get("tokens") or {}).get(f, 0) for r in rows)
        for f in ("input", "cache_read", "cache_write", "output")
    }
    return {
        "n": n,
        "resolved": k,
        "wilson_lo": lo,
        "wilson_hi": hi,
        "wall_median": percentile(walls, 50),
        "wall_p90": percentile(walls, 90),
        "usd_total": sum(usd) if usd else None,
        "usd_median": statistics.median(usd) if usd else None,
        "usd_per_resolved": (sum(usd) / k) if k and usd else None,
        "usd_unrecorded": sum(1 for r in rows if "usd" in r and r["usd"] is None),
        "tokens": tok,
        "timeouts": sum(1 for r in rows if r.get("timeout")),
        "gate_block_runs": sum(1 for r in rows if r.get("gate_blocks", 0) > 0),
        "gate_blocks": sum(r.get("gate_blocks", 0) for r in rows),
        "errors": sum(1 for r in rows if r.get("error") or r.get("is_error")),
        "init_problems": sum(1 for r in rows if r.get("init_problem")),
    }


def paired(rows: list, arm_a="plain", arm_b="atlas") -> list:
    """Per task: resolved trials per arm and who won."""
    out = []
    for tid in sorted({r["task"] for r in rows}):
        a = sum(
            1
            for r in rows
            if r["task"] == tid and r["arm"] == arm_a and r.get("resolved")
        )
        b = sum(
            1
            for r in rows
            if r["task"] == tid and r["arm"] == arm_b and r.get("resolved")
        )
        na = sum(1 for r in rows if r["task"] == tid and r["arm"] == arm_a)
        nb = sum(1 for r in rows if r["task"] == tid and r["arm"] == arm_b)
        out.append(
            {
                "task": tid,
                arm_a: a,
                arm_b: b,
                f"n_{arm_a}": na,
                f"n_{arm_b}": nb,
                "winner": arm_a if a > b else arm_b if b > a else "tie",
            }
        )
    return out


def render_report(rows: list) -> str:
    every = latest(rows)
    rows = [r for r in every if r.get("status", "completed") in COUNTED and not r.get("contaminated")]
    order = ("plain", "atlas", "control", "candidate")
    arms = sorted({r["arm"] for r in every}, key=order.index)
    pair = tuple(arms[:2]) if len(arms) > 1 else ("plain", "atlas")
    lines = ["| metric | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    sm = {a: summarize_arm([r for r in rows if r["arm"] == a]) for a in arms}

    def f(v, nd=2):
        return "-" if v is None else f"{v:.{nd}f}"

    def row(label, fn):
        lines.append(f"| {label} | " + " | ".join(fn(sm[a]) for a in arms) + " |")

    row("runs", lambda s: str(s["n"]))
    row(
        "resolved",
        lambda s: (
            f"{s['resolved']}/{s['n']} (Wilson95 {s['wilson_lo'] * 100:.0f}-{s['wilson_hi'] * 100:.0f}%)"
        ),
    )
    row("wall median s", lambda s: f(s["wall_median"], 0))
    row("wall p90 s", lambda s: f(s["wall_p90"], 0))
    row("USD median per run", lambda s: f(s["usd_median"]))
    row("USD total", lambda s: f(s["usd_total"]))
    row("USD per resolved", lambda s: f(s["usd_per_resolved"]))
    row("runs with no recorded cost", lambda s: str(s["usd_unrecorded"]))
    for fld, lab in (
        ("input", "fresh input"),
        ("cache_read", "cache read"),
        ("cache_write", "cache write"),
        ("output", "output"),
    ):
        row(f"tokens {lab}", lambda s, fld=fld: f"{s['tokens'][fld]:,}")
    row("timeouts", lambda s: str(s["timeouts"]))
    row(
        "runs with a gate block",
        lambda s: f"{s['gate_block_runs']} ({s['gate_blocks']} blocks)",
    )
    row("errored runs", lambda s: str(s["errors"]))
    row("arm-init problems", lambda s: str(s["init_problems"]))
    for label, hit in (
        ("infra errors (excluded)", lambda r: r.get("status") == "infra_error"),
        ("contaminated (excluded)", lambda r: bool(r.get("contaminated"))),
    ):
        lines.append(f"| {label} | " + " | ".join(str(sum(1 for r in every if r["arm"] == a and hit(r))) for a in arms) + " |")
    a, b = pair
    lines += ["", f"| task | {a} resolved | {b} resolved | winner |", "|---|---|---|---|"]
    for p in paired(rows, a, b):
        lines.append(f"| {p['task']} | {p[a]}/{p['n_' + a]} | {p[b]}/{p['n_' + b]} | {p['winner']} |")
    return "\n".join(lines + failure_report(rows, pair))


def failure_report(rows: list, pair: tuple) -> list:
    """Root causes clustered per arm, then each task whose result differs between the arms, with logs and quotes."""
    failed = [r for r in rows if r.get("resolved") is False]
    if not failed:
        return []

    def cause(r):
        rc = r.get("root_cause") or {}
        return (rc.get("category", "not judged"), rc.get("component", "-"))

    lines = ["", "| arm | root cause category | component | failed runs |", "|---|---|---|---|"]
    for (arm, cat, comp), n in sorted(Counter((r["arm"], *cause(r)) for r in failed).items()):
        lines.append(f"| {arm} | {cat} | {comp} | {n} |")
    for tid in sorted({r["task"] for r in failed}):
        mine_ = [r for r in rows if r["task"] == tid and r["arm"] in pair]
        rates = {a: [bool(r.get("resolved")) for r in mine_ if r["arm"] == a] for a in pair}
        if len({sum(v) / len(v) for v in rates.values() if v}) < 2:
            continue
        lines += ["", f"changed between arms: {tid}"]
        for r in mine_:
            line = f"- {r['arm']} trial {r.get('trial')} resolved={r.get('resolved')} log={r.get('log')}"
            if r.get("resolved") is False:
                facts = r.get("failure") or {}
                tests = "; ".join(f"{t['test']}: {t['first_error']}" for t in facts.get("still_failing", []))
                quotes = "; ".join(f"step {q['step']}: {q['text']!r}" for q in (r.get("root_cause") or {}).get("quotes", []))
                line += f" cause={'/'.join(cause(r))} failing=[{tests}] broken={facts.get('broken', [])}"
                line += f" tampered={facts.get('tampered', [])} quotes=[{quotes}]"
            lines.append(line)
    return lines


# ---------------------------------------------------------------- CLI


def cmd_validate(args) -> int:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    if args.candidates:
        cands = []
        for sha in args.candidates.split(","):
            full = git("rev-parse", sha).strip()
            rows = git(
                "show", "--no-renames", "--name-status", "--format=", full
            ).splitlines()
            src, tests, other = classify_files(rows)
            cands.append(
                {
                    "commit": full,
                    "subject": git("show", "-s", "--format=%s", full).strip(),
                    "src_files": src,
                    "test_files": tests,
                    "other_files": other,
                }
            )
    elif args.tasks and Path(args.tasks).exists() and not args.mine:
        cands = selected_tasks(args)
    else:
        cands = mine(args.since)
    evid = []

    def one(c):
        c = dict(c)
        if c.get("repo", "self") != "self":
            return c, projects().validate(c, work)
        c.setdefault("parent", git("rev-parse", c["commit"] + "^").strip())
        return c, validate_task(c, work)

    with cf.ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        for c, ev in ex.map(one, cands):
            ev["subject"] = c.get("subject", "")[:80]
            ev["src"] = len(c["src_files"])
            ev["tests"] = len(c["test_files"])
            evid.append(ev)
            print(
                json.dumps(
                    {k: ev[k] for k in ("id", "commit", "ok", "src", "tests") if k in ev}
                    | {
                        "f2p": len(ev.get("fail_to_pass", [])),
                        "after_failed": len(ev.get("after_failed", [])),
                        "err": ev.get("error", "")[:100],
                    }
                ),
                flush=True,
            )
    (work / "validation.json").write_text(json.dumps(evid, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mine")
    m.add_argument("--since")
    m.add_argument("--repo", help="mine another project instead of this repo")
    c = sub.add_parser("compare")
    c.add_argument("--work", required=True)
    c.add_argument("--json", action="store_true")
    pf = sub.add_parser("preflight")
    rs = sub.add_parser("rescore")
    rs.add_argument("--work", required=True)
    rs.add_argument("--budget", type=float, default=40.0)
    v = sub.add_parser("validate")
    v.add_argument("--work", required=True)
    v.add_argument("--tasks", default=str(TASKS_FILE))
    v.add_argument("--only")
    v.add_argument("--extra-tasks")
    v.add_argument("--candidates")
    v.add_argument("--mine", action="store_true")
    v.add_argument("--since", default="2026-09-15")
    v.add_argument("--concurrency", type=int, default=3)
    r = sub.add_parser("run")
    r.add_argument("--work", required=True)
    r.add_argument("--tasks", default=str(TASKS_FILE))
    r.add_argument("--only")
    r.add_argument("--arms", default="plain,atlas")
    r.add_argument("--extra-tasks")
    r.add_argument("--judge", default=DEFAULT_SCORERS)
    r.add_argument("--judge-model", default="")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--allow-partial", action="store_true", help="start although the budget may not cover every run")
    pf.add_argument("--work", required=True)
    pf.add_argument("--arms", default="control,candidate")
    for sp in (r, pf):
        sp.add_argument("--model", default=MODEL)
        sp.add_argument("--control-rev")
        sp.add_argument("--candidate-rev", default="WORKTREE")
    r.add_argument("--trials", type=int, default=3)
    r.add_argument("--concurrency", type=int, default=3)
    r.add_argument("--budget", type=float, default=40.0)
    r.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    rp = sub.add_parser("report")
    rp.add_argument("--results", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "mine":
        since = {"since": a.since} if a.since else {}
        found = mining().mine_project(Path(a.repo), **since) if a.repo else mine(**since)
        for c in found:
            print(json.dumps(c))
        return 0
    handlers = {"validate": cmd_validate, "run": cmd_run, "preflight": cmd_preflight, "rescore": cmd_rescore, "compare": cmd_compare}
    if a.cmd in handlers:
        try:
            return handlers[a.cmd](a)
        except (ValueError, importlib.import_module("bench_projects").SandboxUnavailable) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if a.cmd == "report":
        print(render_report(load_done(Path(a.results))))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
