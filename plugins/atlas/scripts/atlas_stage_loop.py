#!/usr/bin/env python3
"""Headless per-stage loop: run a stage's steps in one `claude -p` session; when the session ends with
`context_limit_exceeded`, split the steps in halves and run each half in a fresh session.

Pure stdlib. CLI: atlas_stage_loop.py STEP [STEP ...]  (prints one JSON result; exit 0 only when done)
A step that overflows alone is reported as blocked, never retried.
"""

import json
import subprocess
import sys

MARKER = "context_limit_exceeded"


def claude_runner(steps):
    """Run the steps as one headless Claude session; (returncode, combined output)."""
    prompt = "Do these steps in order, then stop:\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    p = subprocess.run(["claude", "-p", prompt], capture_output=True, text=True, timeout=3600)
    return p.returncode, p.stdout + p.stderr


def run_stage(steps, runner=claude_runner):
    """{status: done|failed|blocked, blocked: [steps that overflow alone], output}. Splits only on the marker."""
    rc, out = runner(steps)
    if rc == 0:
        return {"status": "done", "blocked": [], "output": out}
    if MARKER not in out:
        return {"status": "failed", "blocked": [], "output": out}
    if len(steps) == 1:
        return {"status": "blocked", "blocked": list(steps), "output": out}
    mid = len(steps) // 2
    left = run_stage(steps[:mid], runner)
    if left["status"] == "failed":
        return left
    right = run_stage(steps[mid:], runner)
    blocked = left["blocked"] + right["blocked"]
    status = right["status"] if right["status"] == "failed" else ("blocked" if blocked else "done")
    return {"status": status, "blocked": blocked, "output": left["output"] + right["output"]}


def main(argv):
    if argv in (["-h"], ["--help"]):
        print((__doc__ or "").strip())
        print("\nusage: atlas_stage_loop.py STEP [STEP ...]")
        return 0
    if not argv:
        print("usage: atlas_stage_loop.py STEP [STEP ...]", file=sys.stderr)
        return 2
    res = run_stage(argv)
    print(json.dumps({k: res[k] for k in ("status", "blocked")}))
    return 0 if res["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
