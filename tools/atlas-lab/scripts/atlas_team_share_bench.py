#!/usr/bin/env python3
"""Deterministic tmux team bench: one 2-implementer + verifier team on a small git fixture, through the real
spawn-team -> wait -> reap path (tmux transport, run-worker, board notes), with a scripted worker in place of
the model (ATLAS_MUX_WORKER_CMD). The scripted worker asks atlas's own PreToolUse hook chain
(hooks/event_dispatch.py) before every edit, as a Claude worker's Edit call would, and on a deny waits and
retries until the owner finishes (the lease then moves). Set TSB_DEADLINE to cap the wait loop (default 240 s).

Measures per run: wall seconds spawn->reap, tmux panes used, worktrees and branches created (peak and left after
reap), edits landed in the lead checkout, edits lost or left on a branch, bytes the lead read from spawn/wait/reap,
and worker brief size (chars; ~chars/4 tokens). Usage: atlas_team_share_bench.py PLUGIN_DIR OUT_JSON [--runs N]."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PLUGIN = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2])
RUNS = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 3
MUX = PLUGIN / "scripts" / "atlas_mux.py"
DISPATCH = PLUGIN / "hooks" / "event_dispatch.py"

STUB = r'''
import json, os, subprocess, sys, time
from pathlib import Path
name = os.environ["ATLAS_WORKER_NAME"]; root = os.environ["ATLAS_PROJECT_ROOT"]
cwd = os.getcwd()
teams = sorted(Path(root, ".atlas/.run/teams").glob("*.json"), key=lambda p: p.stat().st_mtime)
rec = json.loads(teams[-1].read_text())
task = rec["member_tasks"].get(name, "")
paths = []
for line in task.splitlines():
    if line.startswith("FILES:"):
        paths = [p.strip() for p in line[6:].split(",") if p.strip()]
landed, denied = [], []
for p in paths:
    full = os.path.join(cwd, p)
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "bench-" + name, "cwd": cwd,
               "tool_input": {"file_path": full, "old_string": "x", "new_string": "y"}}
    r = subprocess.run([sys.executable, DISPATCH, "PreToolUse"], input=json.dumps(payload), capture_output=True,
                       text=True, cwd=cwd, env=os.environ)
    out = r.stdout.strip()
    deny = r.returncode == 2 or '"deny"' in out
    tries = 0
    while deny and tries < 60:  # peer holds the file: wait for it to finish, then the lease moves to us
        time.sleep(0.5); tries += 1
        r = subprocess.run([sys.executable, DISPATCH, "PreToolUse"], input=json.dumps(payload), capture_output=True,
                           text=True, cwd=cwd, env=os.environ)
        out = r.stdout.strip(); deny = r.returncode == 2 or '"deny"' in out
    if deny:
        denied.append(p)
        continue
    if tries:
        denied.append(p + ":waited%d" % tries)
    time.sleep(0.3)  # think time per edit
    with open(full, "a") as fh:
        fh.write(f"# edited by {name}\n")
    landed.append(p)
time.sleep(1.0)
print(json.dumps({"type": "result", "result": f"STATUS: DONE\nFILES_CHANGED: {', '.join(landed) or '-'}\nEVIDENCE: denied={denied}\nDELIVERABLE: edits\nNEXT: -"}))
'''


def sh(cmd, cwd, env=None, check=False):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=check)


def fixture(base: Path) -> Path:
    root = base / "fx"
    (root / "src").mkdir(parents=True)
    for i in range(1, 5):
        (root / "src" / f"m{i}.py").write_text(f"def f{i}():\n    return {i}\n")
    (root / "src" / "registry.py").write_text("REG = []\n")
    sh(["git", "init", "-q", "-b", "main"], root)
    sh(["git", "add", "-A"], root)
    sh(["git", "-c", "user.name=b", "-c", "user.email=b@b", "commit", "-qm", "init"], root)
    return root


# Two editors with disjoint files plus one file both need (registry.py): the contended case teams hit.
TASK = """Register each module in src/registry.py and mark it edited.
## member: implementer
FILES: src/m1.py, src/m2.py, src/registry.py
## member: implementer-2
FILES: src/m3.py, src/m4.py, src/registry.py
## member: verifier
Check the edits.
"""


def git_state(root: Path):
    wts = [l for l in sh(["git", "worktree", "list", "--porcelain"], root).stdout.splitlines() if l.startswith("worktree ")]
    brs = [b.strip() for b in sh(["git", "branch", "--format=%(refname:short)"], root).stdout.splitlines() if b.strip()]
    return len(wts) - 1, [b for b in brs if b != "main"]


def one_run(warm: bool) -> dict:
    base = Path(tempfile.mkdtemp(prefix="tsb-"))
    root = fixture(base)
    stub = base / "stub.py"
    stub.write_text(STUB.replace("DISPATCH", repr(str(DISPATCH))))
    tf = base / "task.md"
    tf.write_text(TASK)
    sock = f"tsb{os.getpid()}{int(time.time()*1000)%100000}"
    env = dict(os.environ, ATLAS_MUX_WORKER_CMD=f"{sys.executable} {stub}", TMUX_TMPDIR=str(base),
               ATLAS_WORKER_BUDGET_MIN="5", ATLAS_TELEMETRY="off")
    env.pop("TMUX", None)
    env.pop("ATLAS_WORKER_NAME", None)
    if warm:
        sh(["tmux", "new-session", "-d", "-s", "warmup"], root, env)
    peak_wt, peak_br = 0, set()
    lead_bytes = 0
    t0 = time.monotonic()
    r = sh([sys.executable, str(MUX), "spawn-team", "--class", "implement", "--effort", "medium", "--paths", "src",
            "--task-file", str(tf), "--root", str(root), "--json"], root, env)
    lead_bytes += len(r.stdout) + len(r.stderr)
    try:
        team = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"error": (r.stdout + r.stderr)[-600:]}
    rec = team.get("team") or team
    tid = rec.get("team_id")
    transport = rec.get("transport")
    deadline = time.monotonic() + float(os.environ.get("TSB_DEADLINE","240"))
    last_wait = ''
    while time.monotonic() < deadline:
        w, b = git_state(root)
        peak_wt, peak_br = max(peak_wt, w), peak_br | set(b)
        wr = sh([sys.executable, str(MUX), "wait", "--team", tid, "--max-s", "3", "--json"], root, env)
        lead_bytes += len(wr.stdout) + len(wr.stderr)
        last_wait = wr.stdout
        if '"outcome": "done"' in wr.stdout or '"outcome": "failed"' in wr.stdout:
            break
    w, b = git_state(root)
    peak_wt, peak_br = max(peak_wt, w), peak_br | set(b)
    prompts = list((root / ".atlas" / ".run" / "teams").glob(f"{tid}-*.prompt"))
    brief_chars = sum(len(p.read_text()) for p in prompts)
    nbriefs = len(prompts)
    import re as _re
    waited = []
    for rf in (root / ".atlas" / ".run" / "board" / "reports").glob("*.txt"):
        waited += _re.findall(r"EVIDENCE: denied=(\[.*?\])", rf.read_text())
    rp = sh([sys.executable, str(MUX), "reap", "--team", tid], root, env)
    lead_bytes += len(rp.stdout) + len(rp.stderr)
    wall = time.monotonic() - t0
    left_wt, left_br = git_state(root)
    marks = {}
    for i in range(1, 5):
        marks[f"m{i}"] = (root / "src" / f"m{i}.py").read_text().count("# edited by")
    reg = (root / "src" / "registry.py").read_text().count("# edited by")
    # an edit that is only on a kept worker branch is not in the lead checkout
    in_lead = sum(marks.values()) + reg
    sh(["tmux", "kill-server"], root, env)
    out = {
        "warm": warm, "team": tid, "transport": transport, "isolation": rec.get("isolation"),
        "wall_s": round(wall, 2), "worktrees_peak": peak_wt, "branches_created": len(peak_br),
        "worktrees_left": left_wt, "branches_left": len(left_br), "edits_in_lead": in_lead,
        "registry_edits": reg, "module_edits": sum(marks.values()), "lead_bytes": lead_bytes,
        "brief_chars": brief_chars, "briefs": nbriefs, "handoffs": waited, "reap_tail": rp.stdout.strip()[-300:],
    }
    shutil.rmtree(base, ignore_errors=True)
    return out


def main():
    rows = []
    for i in range(RUNS):
        for warm in (False, True):
            rows.append(one_run(warm))
            print(json.dumps(rows[-1]), flush=True)
    OUT.write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
