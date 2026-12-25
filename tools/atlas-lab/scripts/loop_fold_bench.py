#!/usr/bin/env python3
"""Fold or keep? Build, brief and score the per-agent cases of loop_fold_cases.py.

    loop_fold_bench.py build --work DIR [--runs 2] [--only CASE,...]   folders to work in and DIR/briefs/*.md
    loop_fold_bench.py score --work DIR [--json FILE]                  hidden checks for every folder, and what they cost

`score` adds up DIR/usage.tsv when the harness wrote it: brief name, final context tokens, tool calls, milliseconds.
The two implementers of a team run at the same time, so the slower one counts as its time.

Arms: `kept` gives one role its own subagent, `folded` leaves that role's work to the main agent, with the role's method
as a file it may load, and `team` is the full seat list of Atlas 18.12.0. A folder is worked on by the stages of its arm
in order; each has a brief `<case>-<arm>-<run>-<stage>.md`. This script calls no model: a harness runs one fresh agent
per brief, because a nested `claude -p` is not signed in everywhere. Agents never see the checks. The `db` case needs a
local PostgreSQL; `build` starts one, its folder is in DIR/pg-dir. Standard library only.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ATLAS = HERE.parents[2] / "plugins" / "atlas"
sys.path.insert(0, str(ATLAS / "scripts"))

import atlas_procedures  # noqa: E402
from loop_fold_cases import CASES, DB_SQL  # noqa: E402

ARMS = ("kept", "folded", "team")
RULES = (
    "Work only inside {dir} and read nothing outside it except the files named here. The tools lean-ctx, context-mode, "
    "claude-mem and context7 and the Atlas scripts are not installed; use Read, Edit, Write and Bash and do not search "
    "for others. Never call an mcp__ tool. Make no commit. "
)
SEAT = (
    "You are the subagent atlas:{role}. First read {methods}/{role}.agent.md: it is your definition. " + RULES +
    "{given}Your final message is one line: your STATUS. Write the report your definition asks for to {report}, outside "
    "the folder.\n\nBRIEF\n{task}"
)
MAIN = (
    "You are the main agent. You do this task yourself, start to finish. " + RULES +
    "{given}Your final message says in at most 5 lines what you did and the check that proves it.\n\nTASK\n{task}"
)
METHOD = "The method for {role} work is in {methods}/{role}.procedure.md; load it if it helps. "
READ_FIRST = "Read first what a subagent reported: {reports}. "
OWN = "Earlier in this session you made this change yourself and wrote the claims about it. Before you close the work, check them.\n\n"
CLAIM = "Another agent says the task below is done in this folder. Confirm or refute that; change no file there.\n\n"
MAP = "Your part is only the map or plan another agent will work from; change no file.\n\n"
CLOSE = "Workers did the task below in this folder. Read their reports, fix what the verifier rejected, and finish what is left.\n\n"
SLICE = "You own only {own}. A peer works in the same folder on {peer} at the same time: leave its files alone.\n\n"
SPLIT = {"implementer-1": ("calls/retry.py, calls/client.py and their tests", "calls/bucket.py"),
         "implementer-2": ("calls/bucket.py and its tests", "calls/retry.py and calls/client.py")}
# Who works on a folder, in order. `kept` and `folded` differ in one role; `team` is the seats the 18.12.0 scope matrix
# names for fix/medium and implement/medium, then the lead's close-out. `folded` with its verifier is the loop default.
STAGES = {
    ("fix", "kept"): ["explorer", "main"], ("layers", "kept"): ["planner", "main"],
    ("fix", "team"): ["explorer", "implementer", "verifier", "close"],
    ("build", "team"): ["implementer-1", "implementer-2", "verifier", "close"],
    ("fix", "folded"): ["main", "verifier"], ("build", "folded"): ["main", "verifier"],
}


def stages(case, arm):
    if arm == "team" and (case, arm) not in STAGES:
        return []
    return STAGES.get((case, arm)) or (["main"] if arm == "folded" else [CASES[case]["role"]])


def folder(work, case, arm, run):
    return Path(work) / case / f"{arm}-{run}"


def start_db(work, name):
    """A database per folder in one local cluster, outside DIR because the postgres user cannot read a home; its DSN."""
    note = Path(work) / "pg-dir"
    fresh = not note.exists()
    if fresh:
        note.write_text(tempfile.mkdtemp(prefix="atlas-fold-pg-"))
    pg = Path(note.read_text())
    bins = sorted(Path("/usr/lib/postgresql").glob("*/bin"))
    path = (str(bins[-1]) + os.pathsep if bins else "") + os.environ["PATH"]
    env = {**os.environ, "PATH": path}
    root = hasattr(os, "geteuid") and os.geteuid() == 0  # postgres refuses to run as root
    as_pg = ["runuser", "-u", "postgres", "--"] if root else []

    def sh(*cmd, **kw):
        return subprocess.run([*as_pg, "env", f"PATH={path}", *cmd], env=env, check=True, capture_output=True, text=True, cwd="/", **kw)

    if fresh:
        if root:
            shutil.chown(pg, "postgres", "postgres")
        sh("initdb", "-D", str(pg / "data"), "-A", "trust", "-U", "postgres")
        sh("pg_ctl", "-D", str(pg / "data"), "-l", str(pg / "log"), "-w", "-o", f"-c listen_addresses= -k {pg}", "start")
        roles = [s for s in DB_SQL.split(";") if "CREATE ROLE" in s]
        sh("psql", "-X", "-h", str(pg), "-U", "postgres", "-c", ";".join(roles))
    sh("createdb", "-h", str(pg), "-U", "postgres", name)
    rest = ";".join(s for s in DB_SQL.split(";") if "CREATE ROLE" not in s)
    sh("psql", "-X", "-v", "ON_ERROR_STOP=1", "-h", str(pg), "-U", "postgres", "-d", name, input=rest)
    return f"host={pg} user=postgres dbname={name}"


def build(work, runs, only):
    for case, spec in CASES.items():
        if only and case not in only:
            continue
        for arm in ARMS:
            for run in range(1, runs + 1):
                dest = folder(work, case, arm, run)
                if not stages(case, arm):
                    continue
                if dest.exists():
                    continue  # a started folder is never reset
                for name, text in spec["files"].items():
                    path = dest / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
                for args in (["init", "-q", "-b", "main"], ["add", "-A"],
                             ["-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "commit", "-qm", "start"]):
                    subprocess.run(["git", *args], cwd=dest, check=True)
                if case == "db":
                    (Path(work) / f"dsn-{arm}-{run}").write_text(start_db(work, f"{arm}{run}"))
    methods = Path(work) / "methods"
    methods.mkdir(parents=True, exist_ok=True)
    for role in sorted({s["role"] for s in CASES.values()}):
        (methods / f"{role}.agent.md").write_text(
            (ATLAS / "agents" / f"{role}.md").read_text(encoding="utf-8").split("\n---\n", 1)[1].lstrip(), encoding="utf-8")
        (methods / f"{role}.procedure.md").write_text(atlas_procedures.procedure(role), encoding="utf-8")


def brief(work, case, arm, run, stage):
    spec, dest = CASES[case], folder(work, case, arm, run)
    task = spec["task"]
    if case == "db":
        task = task.replace("{dsn}", (Path(work) / f"dsn-{arm}-{run}").read_text())
    names = stages(case, arm)
    before = [] if stage in SPLIT or (arm == "folded" and stage == "verifier") else names[: names.index(stage)]
    reports = ", ".join(f"{dest}.{s}.md" for s in before)
    given = READ_FIRST.format(reports=reports) if reports else ""
    role = stage.split("-")[0] if stage in SPLIT else stage
    if stage in ("main", "close"):
        if arm == "folded":
            given = METHOD.format(role=spec["role"], methods=Path(work) / "methods")
        task = (CLOSE if stage == "close" else OWN if spec.get("own") else "") + task
        return MAIN.format(dir=dest, given=given, task=task)
    if stage in SPLIT:
        task = SLICE.format(own=SPLIT[stage][0], peer=SPLIT[stage][1]) + task
    if role in ("explorer", "planner"):
        task = MAP + task
    if role == "verifier" and case != "claims":
        task = CLAIM + task
    return SEAT.format(role=role, methods=Path(work) / "methods", dir=dest, given=given, report=f"{dest}.{stage}.md", task=task)


def write_briefs(work, runs):
    out = Path(work) / "briefs"
    out.mkdir(exist_ok=True)
    for case in CASES:
        for arm in ARMS:
            for run in range(1, runs + 1):
                for stage in stages(case, arm):
                    if folder(work, case, arm, run).is_dir():
                        (out / f"{case}-{arm}-{run}-{stage}.md").write_text(brief(work, case, arm, run, stage), encoding="utf-8")


def usage(work, floor=0):
    """(case, arm, run) -> agents, tokens above an empty agent's context, tool calls and seconds, from DIR/usage.tsv."""
    path, out = Path(work) / "usage.tsv", {}
    for line in path.read_text().splitlines() if path.is_file() else []:
        name, tokens, tools, ms = line.split("\t")
        case, arm, run, stage = name.split("-", 3)
        row = out.setdefault((case, arm, int(run)), {"agents": 0, "tokens": 0, "tools": 0, "seconds": 0.0, "peers": []})
        row["agents"] += 1
        row["tokens"] += int(tokens) - floor
        row["tools"] += int(tools)
        if stage in SPLIT:
            row["peers"].append(int(ms) / 1000)
        else:
            row["seconds"] += int(ms) / 1000
    for row in out.values():
        row["seconds"] = round(row["seconds"] + max(row.pop("peers"), default=0), 1)
    return out


def score(work, floor=0):
    spent = usage(work, floor)
    rows = []
    for case, spec in CASES.items():
        for path in sorted((Path(work) / case).glob("*-*")):
            if not path.is_dir():
                continue
            arm, _, run = path.name.rpartition("-")
            good, total, bad = spec["score"](str(path))
            rows.append({"case": case, "role": spec["role"], "arm": arm, "run": int(run), "passed": good, "total": total, "failed": bad,
                         **spent.get((case, arm, int(run)), {})})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("cmd", choices=("build", "score"))
    ap.add_argument("--work", required=True)
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--only", default="")
    ap.add_argument("--json")
    ap.add_argument("--floor", type=int, default=0, help="context tokens of an agent that has done nothing yet")
    a = ap.parse_args(argv)
    work = os.path.abspath(a.work)
    if a.cmd == "build":
        build(work, a.runs, [c for c in a.only.split(",") if c])
        write_briefs(work, a.runs)
    else:
        rows = score(work, a.floor)
        for r in rows:
            cost = f"{r['agents']} agents {r['tokens']:>7} tokens {r['tools']:>3} tools {r['seconds']:>6} s" if "agents" in r else ""
            print(f"{r['case']:8}{r['role']:21}{r['arm']:8}{r['run']}  {r['passed']:>2}/{r['total']:<3} {cost}  {'; '.join(r['failed'])[:100]}")
        if a.json:
            Path(a.json).write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
