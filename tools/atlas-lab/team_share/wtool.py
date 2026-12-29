#!/usr/bin/env python3
"""What a team worker does to the project, each call asked of Atlas's own PreToolUse chain first, as a harness would.
wtool.py read F | edit F OLD NEW | write F (content on stdin) | sh CMD      exit 2 and the reason on a deny."""
import json, os, subprocess, sys
def ask(tool, ti):
    d = os.path.join(os.environ["BENCH_PLUGIN"], "hooks", "event_dispatch.py")
    pl = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": os.getcwd(), "tool_input": ti,
          "session_id": "bench-" + os.environ.get("ATLAS_WORKER_NAME", "x")}
    r = subprocess.run([sys.executable, d, "PreToolUse"], input=json.dumps(pl), capture_output=True, text=True)
    out = r.stdout.strip()
    if r.returncode == 2: return r.stderr.strip() or out or "denied"
    if '"deny"' in out:
        try: return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        except Exception: return out
def log(kind, ok, what):
    p = os.environ.get("BENCH_LOG")
    if p:
        import time
        with open(p, "a") as fh: fh.write(json.dumps({"t": time.time(), "who": os.environ.get("ATLAS_WORKER_NAME"), "kind": kind, "ok": ok, "what": what[:160]}) + "\n")
def main(a):
    k = a[0]
    if k == "read":
        print(open(a[1]).read(), end=""); return 0
    if k in ("edit", "write"):
        f = os.path.abspath(a[1])
        if k == "edit": ti = {"file_path": f, "old_string": a[2], "new_string": a[3]}
        else: body = sys.stdin.read(); ti = {"file_path": f, "content": body}
        why = ask("Edit" if k == "edit" else "Write", ti)
        log(k, not why, a[1] + (" DENY " + why if why else ""))
        if why: print("DENIED: " + why); return 2
        if k == "edit":
            cur = open(f).read()
            if cur.count(a[2]) != 1:
                print(f"ERROR: old_string found {cur.count(a[2])} times in {a[1]}"); log("stale", False, a[1]); return 1
            open(f, "w").write(cur.replace(a[2], a[3]))
        else:
            os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write(body)
        print("ok"); return 0
    why = ask("Bash", {"command": a[1]})
    log("sh", not why, a[1] + (" DENY " + why if why else ""))
    if why: print("DENIED: " + why); return 2
    return subprocess.run(["bash", "-c", a[1]]).returncode
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
