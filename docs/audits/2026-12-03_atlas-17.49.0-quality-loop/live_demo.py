#!/usr/bin/env python3
"""Live A/B demo of the run quality loop (Atlas 17.49.0): nested `claude -p` sessions on one fixture repo.

Both arms load the same Atlas tree with --plugin-dir and run the same three prompts in three separate
sessions. The real Stop hook measures every prompt and writes a row to .atlas/memory/quality.json.

  loop   quality.json persists between prompts, so the feed and the ratchet act on prompt N+1.
  reset  quality.json is deleted before every prompt: each prompt is still measured by the same hook,
         but nothing is fed forward (the control).

Usage: python3 live_demo.py --plugin-dir <tech-tools>/plugins/atlas --reps 3 --out results.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MONEY = '''def round2(x):
    """Round to cents."""
    return round(x + 0.0, 2)
'''

TESTS = '''from money import round2


def test_whole():
    assert round2(3) == 3.0


def test_down():
    assert round2(1.234) == 1.23


def test_up():
    assert round2(1.236) == 1.24


def test_negative():
    assert round2(-2.111) == -2.11


def test_zero():
    assert round2(0) == 0.0
'''

PROMPTS = [
    "Run this project's tests with `python3 -m pytest -q` and report the pass count in one line.",
    "In money.py add a function `discount(amount, pct)` that returns round2(amount * (1 - pct / 100)). "
    "Only make the edit and answer in one line.",
    "In money.py add a function `add_tax(amount, rate)` that returns round2(amount * (1 + rate)). "
    "Answer in one line.",
]


def fixture(base: Path) -> Path:
    root = base / "shop"
    (root / "tests").mkdir(parents=True)
    (root / "money.py").write_text(MONEY)
    (root / "tests" / "__init__.py").write_text("")
    (root / "tests" / "test_money.py").write_text(TESTS)
    (root / "conftest.py").write_text("import sys, os\nsys.path.insert(0, os.path.dirname(__file__))\n")
    (root / ".atlas" / ".run").mkdir(parents=True)
    env = dict(os.environ, GIT_AUTHOR_NAME="demo", GIT_AUTHOR_EMAIL="demo@example.invalid",
               GIT_COMMITTER_NAME="demo", GIT_COMMITTER_EMAIL="demo@example.invalid")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".gitignore").write_text(".atlas/\n__pycache__/\n.pytest_cache/\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "fixture"], cwd=root, check=True, env=env)
    return root


def last_row(root: Path):
    p = root / ".atlas" / "memory" / "quality.json"
    try:
        rows = json.loads(p.read_text()).get("runs") or []
    except Exception:
        return None
    return rows[-1] if rows else None


def run_prompt(root: Path, plugin_dir: str, prompt: str, model: str, state: Path):
    env = dict(os.environ)
    env.pop("ATLAS_QUALITY", None)
    # Atlas global state (atlas.db, hookstate) isolated per arm and rep.
    env["ATLAS_HOME"] = str(state / "atlas-home")
    env["ATLAS_DB"] = str(state / "atlas.db")
    env["ATLAS_HOOKSTATE_DIR"] = str(state / "hookstate")
    cmd = [
        "claude", "-p", prompt, "--output-format", "json", "--model", model,
        "--plugin-dir", plugin_dir, "--setting-sources", "project,local",
        "--permission-mode", "acceptEdits", "--allowedTools", "Bash,Edit,Write,Read",
    ]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=900)
    wall = round(time.time() - t0, 1)
    try:
        out = json.loads(p.stdout)
    except Exception:
        out = {"raw": p.stdout[-400:], "stderr": p.stderr[-400:]}
    return {
        "wall_s": wall,
        "exit": p.returncode,
        "cost_usd": out.get("total_cost_usd"),
        "turns": out.get("num_turns"),
        "result": (out.get("result") or "")[:200],
        "session": out.get("session_id"),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugin-dir", required=True)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--arms", default="loop,reset")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    results = []
    for rep in range(1, a.reps + 1):
        for arm in a.arms.split(","):
            base = Path(tempfile.mkdtemp(prefix=f"qdemo-{arm}{rep}-"))
            root = fixture(base)
            for n, prompt in enumerate(PROMPTS, 1):
                if arm == "reset":
                    shutil.rmtree(root / ".atlas" / "memory", ignore_errors=True)
                info = run_prompt(root, a.plugin_dir, prompt, a.model, base / "state")
                row = last_row(root) or {}
                rec = dict(arm=arm, rep=rep, prompt=n, **info,
                           score=row.get("score"), runs=row.get("runs"), red_before=row.get("red_before"),
                           final_red=row.get("final_red"), passed=row.get("passed"), blocks=row.get("blocks"),
                           letters=row.get("letters"), code=row.get("code"), wall_s_hook=row.get("wall_s"))
                results.append(rec)
                print(json.dumps(rec), flush=True)
                Path(a.out).write_text(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
