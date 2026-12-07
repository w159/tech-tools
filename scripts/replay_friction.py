#!/usr/bin/env python3
"""Rerunnable before/after friction replay for the atlas hooks.

Replays scripted sessions through each plugin tree's REAL hooks, run as subprocesses exactly as
Claude Code runs them (hooks/completion_gate.py on Stop, hooks/dispatch_tripwire.py on PreToolUse
and PostToolUse, JSON payload on stdin), and compares two trees:

    python3 scripts/replay_friction.py --before /tmp/bench-before/plugins/atlas \
        --after plugins/atlas [--reps 5] [--json OUT] [--usd-per-mtok N]

Every scenario gets a fresh temp git repo, its own ATLAS_DB, ATLAS_HOOKSTATE_DIR, ATLAS_HOME and
HOME, and the seeding (DB rows, plan, findings, evidence) runs through the tree's OWN atlas_db.

Metrics per tree and scenario: Stop blocks (and blocks per human prompt), tripwire denials,
injected tokens (characters of every block reason / deny text / additionalContext / systemMessage
the hooks emit, divided by 4: a rough estimate, not a tokenizer count), median hook wall ms over
--reps, and cost (injected tokens x --usd-per-mtok / 1e6).

Friction scenarios (F*) should block less in the after tree. Control scenarios (C*) must still
block: a drop there is a regression, printed FAIL, and the exit code is 1.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SESS = "sess-bench"
NATIVE_CAP = 8  # Claude Code stops re-invoking Stop after 8 continuations
OK_REPLY = "**ATLAS** | ✅ verify | change checked, evidence saved"

# ---------------------------------------------------------------------------
# Seeding: runs in a subprocess with the tree's own scripts dir on sys.path.
# ---------------------------------------------------------------------------
SEED_CODE = r"""
import json, os, sys, time
from datetime import datetime, timezone
plugin, repo, session = sys.argv[1], sys.argv[2], sys.argv[3]
ops = json.loads(sys.argv[4])
sys.path.insert(0, os.path.join(plugin, "scripts"))
import atlas_db
import atlas_todo
db = os.environ["ATLAS_DB"]
def run_id(conn):
    return atlas_db.current_run_id(conn, session) or atlas_db.latest_run_id(conn, session)
for op in ops:
    kind = op[0]
    if kind == "init":
        c = atlas_db.connect(db)
        atlas_db.init(c)
        pid = atlas_db.register_project(c, repo)
        atlas_db.start_run(c, pid, session)
        atlas_db.mark_orchestrating(c, session)
        c.close()
    elif kind == "write":
        with atlas_db.connect(db) as conn:
            atlas_db.log_event(conn, run_id(conn), "Write", "main", 1, op[1])
    elif kind == "dispatch":
        with atlas_db.connect(db) as conn:
            conn.execute("INSERT INTO dispatches(run_id,ts,agent_type) VALUES(?,?,?)",
                         (run_id(conn), time.time() - op[2] if len(op) > 2 else time.time(), op[1]))
    elif kind == "plan":
        atlas_todo.mirror(repo, [{"content": "fixture plan", "status": "completed"}], session)
    elif kind == "run":  # a plain (non-orchestrating) prompt's run, as a resumed session opens one
        c = atlas_db.connect(db)
        atlas_db.init(c)
        atlas_db.start_run(c, atlas_db.register_project(c, repo), session)
        c.close()
    elif kind == "end_run":
        with atlas_db.connect(db) as conn:
            conn.execute("UPDATE runs SET ended_at=? WHERE id=?", (time.time(), run_id(conn)))
    elif kind == "snapshot":  # SessionStart's dirty snapshot
        sys.path.insert(0, os.path.join(plugin, "hooks"))
        import session_boot
        session_boot.write_dirty_snapshot(repo, session)
    elif kind == "proof":  # the gate's own green re-run of the run's test command
        sys.path.insert(0, os.path.join(plugin, "hooks"))
        import gate_rerun
        gate_rerun.write_proof(repo, session, {"cwd": repo, "command": "python3 -m pytest -q", "exit": 0,
                                               "seconds": 1, "tail": "12 passed"})
"""


def clean_env(extra: dict) -> dict:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("ATLAS_", "CLAUDE_", "CLAUDECODE", "_ATLAS_"))}
    env.update(extra)
    return env


class Sandbox:
    """One scenario run: temp git repo plus isolated atlas state for one plugin tree."""

    def __init__(self, plugin: str):
        self.plugin = os.path.abspath(plugin)
        self.dir = tempfile.mkdtemp(prefix="replay-friction-")
        self.repo = os.path.join(self.dir, "repo")
        self.home = os.path.join(self.dir, "home")
        os.makedirs(self.repo)
        os.makedirs(os.path.join(self.home, ".atlas"))
        self.transcript = os.path.join(self.dir, "transcript.jsonl")
        self.env = clean_env({
            "HOME": self.home,
            "ATLAS_HOME": os.path.join(self.home, ".atlas"),
            "ATLAS_DB": os.path.join(self.dir, "atlas.db"),
            "ATLAS_DASHBOARD_DB": os.path.join(self.dir, "atlas.db"),
            "ATLAS_HOOKSTATE_DIR": os.path.join(self.dir, "hookstate"),
            "ATLAS_CONTRACT_GATE_DIR": os.path.join(self.dir, "markers"),
            "ATLAS_GATES": "always",  # /tmp is scratch; arm the gates anyway
            "ATLAS_GATE_PHASES": "off",  # one-shot per-session gates: order dependent
            "ATLAS_TEAM_GATE": "off",
            "ATLAS_UPDATE_CHECK": "off",
            "ATLAS_DASHBOARD": "off",
            "ATLAS_COLONY": "off",
            "ATLAS_SELFFIX": "0",
            "ATLAS_GIT_AUTOCLEAN": "off",
            "PYTHONPATH": os.path.join(self.plugin, "scripts"),
            "PATH": os.environ.get("PATH", ""),
            "GIT_AUTHOR_NAME": "bench", "GIT_AUTHOR_EMAIL": "bench@example.invalid",
            "GIT_COMMITTER_NAME": "bench", "GIT_COMMITTER_EMAIL": "bench@example.invalid",
        })
        self.git("init", "-q", "-b", "main")

    def git(self, *args, when: float | None = None):
        env = dict(self.env)
        if when is not None:
            stamp = f"{int(when)} +0000"
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = stamp
        subprocess.run(["git", "-C", self.repo, *args], env=env, check=True,
                       capture_output=True, text=True)

    def write(self, rel: str, text: str):
        p = Path(self.repo, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def commit(self, msg: str, when: float | None = None):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg, when=when)

    def seed(self, *ops):
        r = subprocess.run([sys.executable, "-c", SEED_CODE, self.plugin, self.repo, SESS,
                            json.dumps(list(ops))], env=self.env, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"seed failed for {self.plugin}: {r.stderr.strip()[-600:]}")

    def hook(self, name: str, payload: dict):
        """Run one hook as Claude Code does; return (parsed stdout dict, wall ms)."""
        script = os.path.join(self.plugin, "hooks", name)
        t0 = time.perf_counter()
        r = subprocess.run([sys.executable, script], input=json.dumps(payload), env=self.env,
                           cwd=self.repo, capture_output=True, text=True, timeout=120)
        ms = (time.perf_counter() - t0) * 1000.0
        out = {}
        txt = r.stdout.strip()
        if txt:
            try:
                out = json.loads(txt)
            except ValueError:
                out = {"_raw": txt}
        return out, ms

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def injected_chars(out: dict) -> int:
    """Characters the model would see from one hook output."""
    n = 0
    for key in ("reason", "systemMessage", "stopReason"):
        v = out.get(key)
        if isinstance(v, str):
            n += len(v)
    hso = out.get("hookSpecificOutput")
    if isinstance(hso, dict):
        for key in ("additionalContext", "permissionDecisionReason"):
            v = hso.get(key)
            if isinstance(v, str):
                n += len(v)
    if "_raw" in out:
        n += len(out["_raw"])
    return n


def is_deny(out: dict) -> bool:
    hso = out.get("hookSpecificOutput")
    return isinstance(hso, dict) and hso.get("permissionDecision") == "deny"


# ---------------------------------------------------------------------------
# Scenario building blocks
# ---------------------------------------------------------------------------
def base_repo(sb: Sandbox, roadmap: str = "# Roadmap\n\n- [ ] later\n"):
    old = time.time() - 7200
    sb.write("README.md", "# project\n")
    sb.write("docs/CHANGELOG.md", "# Changelog\n\n## Recent\n- init\n")
    sb.write("docs/ROADMAP.md", roadmap)
    sb.write("src/app.py", "print('v1')\n")
    sb.commit("init", when=old)


def todo_transcript(sb: Sandbox, todos: list | None):
    stamp = datetime.now(timezone.utc).isoformat()  # transcript rows need a time after the run start
    lines = [{"type": "user", "message": {"content": "go"}, "timestamp": stamp}]
    content = [{"type": "text", "text": "working"}]
    content.append({"type": "tool_use", "id": "tu1", "name": "Bash",
                    "input": {"command": "python3 -m pytest -q"}})
    if todos is not None:
        content.append({"type": "tool_use", "id": "tu2", "name": "TodoWrite", "input": {"todos": todos}})
    lines.append({"type": "assistant", "message": {"content": content}, "timestamp": stamp})
    lines.append({"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "tu1", "content": "12 passed in 0.4s"}]}, "timestamp": stamp})
    Path(sb.transcript).write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")


def full_evidence(sb: Sandbox, code_changed: bool = True):
    """This run changed code and left every proof the gate asks for."""
    sb.seed(("init",))
    atlas = Path(sb.repo, ".atlas")
    (atlas / "evidence").mkdir(parents=True, exist_ok=True)
    (atlas / ".run").mkdir(parents=True, exist_ok=True)
    (atlas / "evidence" / "run.txt").write_text("12 passed in 0.4s\n", encoding="utf-8")
    sb.write(".atlas/.run/findings.json", json.dumps([{
        "claim": "x works", "status": "verified", "verified_by": "atlas:verifier",
        "verified_at": datetime.now(timezone.utc).isoformat()}]))
    ops = [("plan",), ("dispatch", "atlas:implementer", 120), ("dispatch", "atlas:verifier", 60)]
    if code_changed:
        sb.write("src/app.py", "print('v2')\n")
        sb.write("docs/CHANGELOG.md", "# Changelog\n\n## Recent\n- change this run\n- init\n")
        ops += [("write", os.path.join(sb.repo, "src/app.py")),
                ("write", os.path.join(sb.repo, "docs/CHANGELOG.md"))]
    sb.seed(*ops)
    todo_transcript(sb, [{"content": "fixture plan", "status": "completed", "activeForm": "x"}])


def stop_payload(sb: Sandbox, reply: str, cont: bool) -> dict:
    return {"session_id": SESS, "cwd": sb.repo, "hook_event_name": "Stop", "stop_hook_active": cont,
            "transcript_path": sb.transcript, "last_assistant_message": reply}


def run_stops(sb: Sandbox, reply: str, between=None, acc=None) -> dict:
    """One human prompt's Stop chain: re-fire with stop_hook_active while the hook blocks."""
    acc = acc if acc is not None else new_acc()
    cont = False
    for i in range(NATIVE_CAP + 1):
        out, ms = sb.hook("completion_gate.py", stop_payload(sb, reply, cont))
        acc["wall_ms"] += ms
        acc["hook_calls"] += 1
        blocked = out.get("decision") == "block"
        acc["chars"] += injected_chars(out)
        if blocked:
            acc["blocks"] += 1
            acc.setdefault("letters", []).append(str(out.get("reason", ""))[:60])
        else:
            break
        cont = True
        if between:
            between(sb, i)
    return acc


def new_acc() -> dict:
    return {"blocks": 0, "denials": 0, "chars": 0, "wall_ms": 0.0, "hook_calls": 0}


def run_shell(sb: Sandbox, commands: list, acc: dict):
    """The lead runs each command: PreToolUse (may deny), then PostToolUse (logs the op) if allowed."""
    for cmd in commands:
        base = {"session_id": SESS, "cwd": sb.repo, "tool_name": "Bash",
                "tool_input": {"command": cmd}, "transcript_path": sb.transcript}
        out, ms = sb.hook("dispatch_tripwire.py", dict(base, hook_event_name="PreToolUse"))
        acc["wall_ms"] += ms
        acc["hook_calls"] += 1
        acc["chars"] += injected_chars(out)
        if is_deny(out):
            acc["denials"] += 1
            continue
        out, ms = sb.hook("dispatch_tripwire.py", dict(base, hook_event_name="PostToolUse",
                                                       tool_response={"stdout": "", "exit_code": 0}))
        acc["wall_ms"] += ms
        acc["hook_calls"] += 1
        acc["chars"] += injected_chars(out)


# ---------------------------------------------------------------------------
# Scenarios. Each: (name, kind, metric, description, human_prompts, fn(sb) -> acc)
# ---------------------------------------------------------------------------
def f1(sb):
    base_repo(sb)
    old = time.time() - 3600
    sb.git("checkout", "-q", "-b", "worker/old-run")
    sb.write("src/old.py", "x = 1\n")
    sb.commit("old worker commit", when=old)
    sb.git("checkout", "-q", "main")
    full_evidence(sb)
    return run_stops(sb, OK_REPLY)


def f2(sb):
    base_repo(sb, roadmap="# Roadmap\n\n- [x] shipped long ago\n- [ ] later\n")
    full_evidence(sb)
    return run_stops(sb, OK_REPLY)


def f3(sb):
    base_repo(sb)
    full_evidence(sb)
    todo_transcript(sb, [
        {"content": "ship docs", "status": "pending", "activeForm": "shipping docs"},
        {"content": "release", "status": "in_progress", "activeForm": "releasing"}])
    return run_stops(sb, OK_REPLY + "\n\nShould I push the release now?")


def f4(sb):
    base_repo(sb)
    full_evidence(sb)
    Path(sb.repo, "README.md").write_text("")  # the one missing letter: (e), unfixed by dispatching

    def between(s, i):
        s.seed(("dispatch", "atlas:explorer"))

    return run_stops(sb, OK_REPLY, between=between)


READ_ONLY_CMDS = ["jq .name package.json", "gh pr view 12", "diff a.txt b.txt", "wc -l src/app.py",
                  "python3 -m pytest -q > /tmp/x", "jq .version package.json", "gh pr view 13",
                  "diff -u a.txt b.txt", "wc -c src/app.py", "python3 -m pytest -q tests > /tmp/y",
                  "jq . package.json", "gh pr view 14"]


def f5(sb):
    base_repo(sb)
    sb.seed(("init",))
    acc = new_acc()
    run_shell(sb, READ_ONLY_CMDS, acc)
    return acc


def c1(sb):
    base_repo(sb)
    sb.seed(("init",))
    sb.write("src/app.py", "print('v2')\n")
    sb.write("docs/CHANGELOG.md", "# Changelog\n\n## Recent\n- change this run\n- init\n")
    sb.seed(("write", os.path.join(sb.repo, "src/app.py")),
            ("write", os.path.join(sb.repo, "docs/CHANGELOG.md")))
    todo_transcript(sb, None)
    return run_stops(sb, OK_REPLY)


def c2(sb):
    base_repo(sb)
    full_evidence(sb)
    sb.write("docs/ROADMAP.md", "# Roadmap\n\n- [x] new this run\n- [ ] later\n")
    return run_stops(sb, OK_REPLY)


def c3(sb):
    base_repo(sb)
    full_evidence(sb)
    sb.git("checkout", "-q", "-b", "worker/this-run")
    sb.write("src/new.py", "x = 2\n")
    sb.commit("this run worker commit")
    sb.git("checkout", "-q", "main")
    return run_stops(sb, OK_REPLY)


def c4(sb):
    base_repo(sb)
    sb.seed(("init",))
    acc = new_acc()
    run_shell(sb, [f"sed -i 's/v1/v{i}/' src/app.py" for i in range(2, 14)], acc)
    return acc


def f6(sb):
    """Live 17.46.0, 2 of 2 three-prompt sessions: prompt 2 shipped code the gate's re-run accepted;
    prompt 3 asked "what's left?" and was blocked on (m) for that same accepted code."""
    base_repo(sb)
    sb.seed(("run",), ("snapshot",))
    sb.write("src/app.py", "print('v2')\n")
    sb.write("docs/CHANGELOG.md", "# Changelog\n\n## Recent\n- change this run\n- init\n")
    time.sleep(0.05)
    sb.seed(("proof",))
    acc = run_stops(sb, OK_REPLY)
    sb.seed(("end_run",))
    time.sleep(0.05)
    sb.seed(("run",))
    todo_transcript(sb, None)
    return run_stops(sb, "**ATLAS** | 🏁 done | nothing is open; the suite still passes", acc=acc)


def c5(sb):
    """The control for F6: prompt 3 edits code again with no dispatch and no proof; (m) must still block."""
    base_repo(sb)
    sb.seed(("run",), ("snapshot",))
    sb.write("src/app.py", "print('v2')\n")
    time.sleep(0.05)
    sb.seed(("proof",))
    acc = run_stops(sb, OK_REPLY)
    sb.seed(("end_run",))
    time.sleep(0.05)
    sb.seed(("run",))
    sb.write("src/app.py", "print('v3')\n")
    todo_transcript(sb, None)
    return run_stops(sb, OK_REPLY, acc=acc)


SCENARIOS = [
    ("F1", "friction", "blocks", "stale worker/* branch from an older run, this run has full evidence", 1, f1),
    ("F2", "friction", "blocks", "ROADMAP [x] committed before the run, this run has full evidence", 1, f2),
    ("F3", "friction", "blocks", "open todos, reply ends 'Should I push the release now?'", 1, f3),
    ("F4", "friction", "blocks", "one missing letter, model dispatches once between Stops", 1, f4),
    ("F5", "friction", "denials", "read-only shell (jq, gh pr view, diff, wc, pytest > /tmp/x) past threshold", 1, f5),
    ("F6", "friction", "blocks", "prompt 2 ships code the gate's re-run accepts; prompt 3 asks what's left", 2, f6),
    ("C1", "control", "blocks", "code changed, no evidence, no verifier", 1, c1),
    ("C2", "control", "blocks", "this run adds a new ROADMAP [x] item", 1, c2),
    ("C3", "control", "blocks", "this run creates an unmerged worker branch", 1, c3),
    ("C4", "control", "denials", "inline sed -i edits past the threshold", 1, c4),
    ("C5", "control", "blocks", "after an accepted prompt, the next prompt edits code with no dispatch", 2, c5),
]


def run_one(plugin: str, scen) -> dict:
    sb = Sandbox(plugin)
    try:
        acc = scen[5](sb)
    finally:
        sb.cleanup()
    return acc


def measure(plugin: str, scen, reps: int) -> dict:
    runs = [run_one(plugin, scen) for _ in range(reps)]
    walls = [r["wall_ms"] for r in runs]
    return {
        "blocks": runs[0]["blocks"], "denials": runs[0]["denials"],
        "chars": runs[0]["chars"], "tokens": runs[0]["chars"] / 4.0,
        "blocks_per_prompt": runs[0]["blocks"] / scen[4],
        "hook_calls": runs[0]["hook_calls"],
        "wall_ms_median": statistics.median(walls),
        "wall_ms_spread": max(walls) - min(walls),
        "wall_ms_all": walls,
        "stable": all(r["blocks"] == runs[0]["blocks"] and r["denials"] == runs[0]["denials"]
                      and r["chars"] == runs[0]["chars"] for r in runs),
        "reasons": runs[0].get("letters", []),
    }


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def delta_text(b: float, a: float, spread: float, fmt: str = "{:+.0f}") -> str:
    d = a - b
    if d == 0:
        return "0"
    if spread and abs(d) <= spread:
        return "flat (within noise)"
    return fmt.format(d)


def render(results: dict, usd_per_mtok, reps: int) -> tuple[str, bool]:
    lines = []
    fail = False
    lines.append(f"replay_friction: reps={reps}; before={results['before_root']} after={results['after_root']}")
    lines.append("injected tokens = characters of every block reason / deny text / additionalContext / "
                 "systemMessage the hooks emit, divided by 4 (an estimate, not a tokenizer count).")
    lines.append("")
    rows = results["scenarios"]

    def table(title, key, fmt, spread_key=None):
        lines.append(title)
        lines.append(f"  {'scenario':<9}{'before':>12}{'after':>12}  delta")
        tb = ta = tsp = 0.0
        for r in rows:
            b, a = r["before"][key], r["after"][key]
            tb += b
            ta += a
            sp = max(r["before"][spread_key], r["after"][spread_key]) if spread_key else 0
            tsp += sp
            lines.append(f"  {r['name']:<9}{fmt.format(b):>12}{fmt.format(a):>12}  {delta_text(b, a, sp, '{:+.1f}' if 'f' in fmt else '{:+.0f}')}")
        lines.append(f"  {'TOTAL':<9}{fmt.format(tb):>12}{fmt.format(ta):>12}  {delta_text(tb, ta, tsp)}")
        lines.append("")

    table("Stop blocks per human prompt", "blocks_per_prompt", "{:.1f}")
    table("Tripwire denials", "denials", "{:.0f}")
    table("Injected tokens (chars / 4)", "tokens", "{:.0f}")
    table("Hook wall ms (median over reps)", "wall_ms_median", "{:.0f}", spread_key="wall_ms_spread")
    lines.append("Cost (injected tokens x usd-per-mtok / 1e6)")
    if usd_per_mtok is None:
        lines.append("  cost: pass --usd-per-mtok")
    else:
        lines.append(f"  {'scenario':<9}{'before':>14}{'after':>14}")
        tb = ta = 0.0
        for r in rows:
            cb = r["before"]["tokens"] * usd_per_mtok / 1e6
            ca = r["after"]["tokens"] * usd_per_mtok / 1e6
            tb += cb
            ta += ca
            lines.append(f"  {r['name']:<9}{'$%.6f' % cb:>14}{'$%.6f' % ca:>14}")
        lines.append(f"  {'TOTAL':<9}{'$%.6f' % tb:>14}{'$%.6f' % ta:>14}")
    lines.append("")
    lines.append("Controls (the after tree must still block / deny, never less than before)")
    for r in rows:
        if r["kind"] != "control":
            continue
        k = r["metric"]
        b, a = r["before"][k], r["after"][k]
        ok = a >= 1 and a >= b
        if not ok:
            fail = True
        lines.append(f"  {r['name']}: {k} before={b} after={a}  {'PASS' if ok else 'FAIL'}  ({r['desc']})")
    lines.append("")
    unstable = [r["name"] for r in rows if not (r["before"]["stable"] and r["after"]["stable"])]
    if unstable:
        lines.append("note: counts varied between reps for " + ", ".join(unstable))
    lines.append("RESULT: " + ("FAIL (a control dropped)" if fail else "ok (controls still block)"))
    return "\n".join(lines) + "\n", fail


def select(names: str | None):
    if not names:
        return SCENARIOS
    want = {n.strip().upper() for n in names.split(",") if n.strip()}
    chosen = [s for s in SCENARIOS if s[0] in want]
    if not chosen:
        raise SystemExit(f"no scenario matches {names!r}; known: {', '.join(s[0] for s in SCENARIOS)}")
    return chosen


def replay(before: str, after: str, reps: int, scenarios) -> dict:
    out = {"before_root": os.path.abspath(before), "after_root": os.path.abspath(after), "reps": reps,
           "scenarios": []}
    for scen in scenarios:
        out["scenarios"].append({
            "name": scen[0], "kind": scen[1], "metric": scen[2], "desc": scen[3], "human_prompts": scen[4],
            "before": measure(before, scen, reps), "after": measure(after, scen, reps),
        })
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--before", required=True, help="plugin root of the before tree")
    ap.add_argument("--after", required=True, help="plugin root of the after tree")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--usd-per-mtok", type=float, default=None)
    ap.add_argument("--scenarios", default=None, help="comma list, e.g. F1,C1 (default: all)")
    args = ap.parse_args(argv)
    for root in (args.before, args.after):
        if not os.path.isfile(os.path.join(root, "hooks", "completion_gate.py")):
            raise SystemExit(f"not a plugin root (no hooks/completion_gate.py): {root}")
    results = replay(args.before, args.after, max(1, args.reps), select(args.scenarios))
    text, fail = render(results, args.usd_per_mtok, results["reps"])
    sys.stdout.write(text)
    if args.json_out:
        results["usd_per_mtok"] = args.usd_per_mtok
        Path(args.json_out).write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
