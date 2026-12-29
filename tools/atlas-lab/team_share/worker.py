#!/usr/bin/env python3
"""Scripted team member: runs its action list, waits and retries on a deny, tests its work, reports.
With BENCH_LIVE set it hands the brief to a real model outside and prints that model's report instead."""
import json, os, signal, subprocess, sys, time
name, root = os.environ["ATLAS_WORKER_NAME"], os.environ["ATLAS_PROJECT_ROOT"]
wt = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wtool.py")
rec = json.load(open(max((os.path.join(root, ".atlas/.run/teams", f) for f in os.listdir(os.path.join(root, ".atlas/.run/teams")) if f.endswith(".json")), key=os.path.getmtime)))
role = next(m["role"] for m in rec["members"] if m["name"] == name)
eds = [m["name"] for m in rec["members"] if m["role"] == "implementer"]
def out(status, ev):
    print(json.dumps({"type": "result", "result": f"STATUS: {status}\nDELIVERABLE: edits\nEVIDENCE: {ev}\nNEXT: -"})); sys.exit(0)
def test():
    r = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-q", "-s", "tests"], capture_output=True, text=True)
    return r.returncode == 0, r.stderr[-200:]
if os.environ.get("BENCH_LIVE") and role == "implementer":
    box = os.path.join(os.environ["BENCH_LIVE"], name); os.makedirs(box, exist_ok=True)
    prompt = os.path.join(root, ".atlas/.run/teams", f"{rec['team_id']}-{name}.prompt")
    env = {k: v for k, v in os.environ.items() if k.startswith(("ATLAS_", "BENCH_", "TMUX_TMPDIR", "HOME", "CLAUDE_PLUGIN"))}
    open(box + "/env.sh", "w").write("".join(f"export {k}={json.dumps(v)}\n" for k, v in env.items()) + f"cd {json.dumps(os.getcwd())}\n")
    open(box + "/brief.md", "w").write(open(prompt).read() if os.path.exists(prompt) else " ".join(sys.argv[1:]))
    open(box + "/ready", "w").write("1")
    while not os.path.exists(box + "/report.md"): time.sleep(0.5)
    time.sleep(0.3); print(json.dumps({"type": "result", "result": open(box + "/report.md").read()})); sys.exit(0)
if role != "implementer":
    ok, tail = test(); open(os.environ["BENCH_LOG"], "a").write(json.dumps({"t": time.time(), "who": "verifier", "kind": "verify", "ok": ok, "what": tail}) + "\n")
    out("DONE" if ok else "DONE_WITH_CONCERNS", f"combined tests {'pass' if ok else 'fail'} in {os.getcwd()}")
job = json.load(open(os.environ["BENCH_JOB"]))
acts = job["workers"][eds.index(name)]
patience = float(os.environ.get("BENCH_PATIENCE", "40"))
blocked = []; seen = {}
for a in acts:
    if a[0] == "sleep": time.sleep(a[1]); continue
    if a[0] == "die": os.killpg(0, signal.SIGKILL)
    if a[0] == "until": # wait for a file text (a peer's function), bounded
        t = time.time()
        while time.time() - t < 12 and not (os.path.exists(a[1]) and a[2] in open(a[1]).read()): time.sleep(.3)
        continue
    if a[0] == "slurp": seen[a[1]] = open(a[1]).read(); continue
    if a[0] == "killpane": subprocess.run(["tmux", "kill-pane", "-t", os.environ["TMUX_PANE"]]); time.sleep(5)
    if a[0] == "rewrite":  # write the version read earlier; on a refusal read again, as the message says
        t = time.time()
        while time.time() - t < patience:
            r = subprocess.run([sys.executable, wt, "write", a[1]], input=seen[a[1]].replace(a[2], a[3]), capture_output=True, text=True)
            if r.returncode != 2: break
            time.sleep(.5); seen[a[1]] = open(a[1]).read()
        else: blocked.append(a[1])
        continue
    argv = [sys.executable, wt, *a[:3]] if a[0] != "write" else [sys.executable, wt, "write", a[1]]
    if a[0] == "edit": argv = [sys.executable, wt, "edit", *a[1:4]]
    t = time.time()
    while True:
        r = subprocess.run(argv, input=a[2] if a[0] == "write" else None, capture_output=True, text=True)
        if r.returncode != 2 or a[0] == "sh" or time.time() - t > patience: break
        time.sleep(.5)
    if r.returncode and a[0] != "sh": blocked.append(f"{a[1]}: {r.stdout.strip()[:120]}")
    time.sleep(.2)
if blocked: out("BLOCKED", "; ".join(blocked))
ok, tail = test()
out("DONE", f"own tests {'pass' if ok else 'fail'}")
