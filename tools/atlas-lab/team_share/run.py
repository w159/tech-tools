#!/usr/bin/env python3
"""run.py ARM=PLUGIN_DIR ... OUT.json [--runs N] [--jobs substr] : spawn-team -> wait -> reap over real tmux with scripted members."""
import json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from jobs import JOBS, TASK
def sh(c, cwd, env=None, t=200): return subprocess.run(c, cwd=cwd, env=env, capture_output=True, text=True, timeout=t)
def setup(job, plugin, live=None):
    base = Path(tempfile.mkdtemp(prefix="tb-")); root = base / "p"; root.mkdir()
    for f, s in job["files"].items(): (root / f).parent.mkdir(parents=True, exist_ok=True); (root / f).write_text(s)
    (root / ".gitignore").write_text("__pycache__/\n.atlas/\n")
    home = base / "home"; home.mkdir(); (home / ".gitconfig").write_text("[user]\n name=b\n email=b@b\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ATLAS_", "CLAUDE", "TMUX", "BENCH_"))}
    env.update(HOME=str(home), ATLAS_HOME=str(home / ".atlas"), TMUX_TMPDIR=str(base), ATLAS_TELEMETRY="off", BENCH_PLUGIN=str(plugin), CLAUDE_PLUGIN_ROOT=str(plugin),
               BENCH_JOB=str(base / "job.json"), BENCH_LOG=str(base / "log.jsonl"), PYTHONDONTWRITEBYTECODE="1",
               ATLAS_MUX_WORKER_CMD=f"{sys.executable} {HERE/'worker.py'}")
    (base / "job.json").write_text(json.dumps(job)); (base / "log.jsonl").write_text(""); (base / "task.md").write_text(job.get("task") or TASK)
    if live: env["BENCH_LIVE"] = str(live)
    carry = " ".join(f"{k}={env[k]}" for k in ("BENCH_PATIENCE","BENCH_PLUGIN","BENCH_JOB","BENCH_LOG","BENCH_LIVE","PYTHONDONTWRITEBYTECODE","HOME","TMUX_TMPDIR") if k in env)
    env["ATLAS_MUX_WORKER_CMD"] = f"env {carry} {sys.executable} {HERE/'worker.py'}"  # the pane's env is scrubbed
    for c in (["git","init","-qb","main"],["git","add","-A"],["git","commit","-qm","init"]): sh(c, root, env)
    for f, s in job.get("dirty", {}).items(): (root / f).write_text(s)
    return base, root, env
def state(root, env):
    w = sh(["git","worktree","list","--porcelain"], root, env).stdout.count("worktree ") - 1
    b = [x for x in sh(["git","branch","--format=%(refname:short)"], root, env).stdout.split() if x != "main"]
    return w, b
def spawn(base, root, env, plugin, team=()):
    r = sh([sys.executable, str(plugin/"scripts/atlas_mux.py"), "spawn-team","--class","implement","--effort","medium",*team,"--task-file",str(base/"task.md"),"--root",str(root),"--json"], root, env)
    return json.loads(r.stdout.strip().splitlines()[-1]), len(r.stdout)
def finish(base, root, env, plugin, tid, t0, limit=70, arm="", name=""):
    mux = str(plugin/"scripts/atlas_mux.py"); pw = 0; pb = set(); by = 0; res = {}
    while time.monotonic() - t0 < limit:
        w, b = state(root, env); pw = max(pw, w); pb |= set(b)
        r = sh([sys.executable, mux, "wait","--team",tid,"--max-s","4","--json"], root, env); by += len(r.stdout)
        try: res = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception: res = {"raw": r.stdout[-300:] + r.stderr[-300:]}
        if res.get("outcome") in ("done","failed","blocked","partial") or (res.get("outcome") and res.get("outcome") not in ("running","timeout")): break
    wall = time.monotonic() - t0
    auto = "team reaped" in str(res.get("reaped"))
    rp = sh([sys.executable, mux, "reap","--team",tid,"--json"], root, env); by += len(rp.stdout)
    t = sh([sys.executable,"-B","-m","unittest","discover","-s","tests"], root, env)
    ran = int((re.search(r"Ran (\d+)", t.stderr) or [0,0])[1]); bad = sum(int(x) for x in re.findall(r"(?:failures|errors)=(\d+)", t.stderr))
    w, b = state(root, env)
    logs = [json.loads(l) for l in (base/"log.jsonl").read_text().splitlines()]
    v = [l["ok"] for l in logs if l["kind"] == "verify"]
    return dict(arm=arm, job=name, outcome=res.get("outcome"), wall=round(wall,1), tests=f"{ran-bad}/{ran}", passed=t.returncode==0,
        peak_wt=pw, branches=len(pb), left_wt=w, left_br=len(b), verifier=(v[-1] if v else None), denies=sum(not l["ok"] and "DENY" in l["what"] for l in logs),
        auto_reaped=auto, lead_bytes=by, members={m["name"][:14]: (m.get("last_status") or m.get("exit")) for m in res.get("members", [])}, log=logs)
def one(a):
    arm, plugin, name, i = a
    mode = "shared" if arm.startswith("shared") else None
    job = JOBS[name]; base, root, env = setup(job, plugin); mode and env.update(ATLAS_ISOLATION=mode); t0 = time.monotonic()
    try:
        rec, by = spawn(base, root, env, plugin, job.get("team", ()))
        if not rec.get("ok"): return dict(arm=arm, job=name, error=rec)
        out = finish(base, root, env, plugin, rec["team_id"], t0, arm=arm, name=name)
        out["isolation"] = rec["isolation"]; out["lead_bytes"] += by; return out
    except Exception as e: return dict(arm=arm, job=name, error=repr(e))
    finally:
        sh(["tmux","kill-server"], root, env); shutil.rmtree(base, ignore_errors=True)
if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda k, d: a[a.index(k)+1] if k in a else d
    runs = int(opt("--runs","1")); pick = opt("--jobs",""); arms = [x.split("=",1) for x in a if "=" in x and not x.startswith("--")]
    todo = [(k, Path(p), n, i) for i in range(runs) for n in JOBS if pick in n for k, p in arms]
    with ThreadPoolExecutor(int(opt("--par","4"))) as ex: rows = list(ex.map(one, todo))
    Path([x for x in a if x.endswith(".json")][0]).write_text(json.dumps(rows, indent=1))
    for r in rows: print(f"{r['arm'][:14]:<14} {r['job'][:42]:<42}", r.get("error") or f"tests {r['tests']} verifier-saw-pass {r['verifier']} wall {r['wall']}s copies {r['peak_wt']} left {r['left_wt']}/{r['left_br']} denies {r['denies']} {r['outcome']} {r['isolation']}")
