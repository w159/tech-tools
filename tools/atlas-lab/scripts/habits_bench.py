#!/usr/bin/env python3
"""Give Claude Code or Pi the same short requests without Atlas, with a page of working rules, and with Atlas; compare.

    python3 tools/atlas-lab/scripts/habits_bench.py                            Claude Code, four tasks, every arm once
    python3 tools/atlas-lab/scripts/habits_bench.py --host pi --model PROVIDER/MODEL --effort high
    python3 tools/atlas-lab/scripts/habits_bench.py --arms plain,atlas-v19.2.0,HEAD --tasks H1 --runs 2 --judges 2

Arms: `plain` (no Atlas), `rules` (no Atlas, tools/atlas-lab/habits_tasks/working_rules.md added to the prompt), or any
git ref (that version's Atlas; HEAD is this checkout's last commit). Tasks H1 to H4 were never used while Atlas's rules
were written; D1 to D6 were.

Each run gets its own copy of a small project and one message, as an owner would type it. Afterwards about 20 checks
that the agent never saw run on the result, and then fresh sessions of the same host compare the results without knowing
which arm made them. Same model and effort for every arm, so a difference comes from the rules and Atlas alone.

It uses your own sign-in and plan: a run takes from 3 to 40 minutes, and the number of sessions is printed first.
The agent runs commands without asking, in a project copy under --work. Nothing is pushed or sent. Finished rows are kept in
results.json as they come in, also after Ctrl-C. A run that ended in an error (no sign-in, a usage limit) is listed and not
scored. Needs Python 3.11 or newer with pytest, Node 20 or newer and git: the jobs' own tests use them.
"""

import argparse
import base64
import concurrent.futures as futures
import json
import os
import random
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tarfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
TASKS = os.path.join(HERE, "..", "habits_tasks")
JUNK = shutil.ignore_patterns(".atlas", ".git", "__pycache__", ".pytest_cache", "node_modules")
GIT = ["git", "-c", "user.name=owner", "-c", "user.email=owner@example.invalid", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false"]
LIVE, STOP = set(), threading.Event()  # process groups that are running; set after Ctrl-C or when no session can work
ASK = ("Read judge.md in this folder and follow it. The candidates are the folders with one-letter names. "
       "Write verdict.json here, then answer with the one word: done.")


def load(task):
    with open(os.path.join(TASKS, task + ".json"), encoding="utf-8") as f:
        return json.load(f)


def unpack(files, path):
    """Write {name: text, or {"b64": ..., "exec": true}} under `path`."""
    for name, item in files.items():
        full = os.path.join(path, name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        item = {"text": item} if isinstance(item, str) else item
        with open(full, "wb") as f:
            f.write(base64.b64decode(item["b64"]) if "b64" in item else item["text"].encode())
        if item.get("exec"):
            os.chmod(full, 0o755)


def project(spec, path):
    unpack(spec["seed"], path)
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "project as it is"]):
        subprocess.run([*GIT, *args], cwd=path, check=True)


def checkout(ref, work):
    """The Atlas package of a git ref, unpacked under `work`; None for the arms without Atlas."""
    if ref in ("plain", "rules"):
        return None
    dest = os.path.join(work, "atlas-" + re.sub(r"[^\w.-]", "_", ref))
    if subprocess.run(["git", "rev-parse", "-q", "--verify", ref + "^{commit}"], cwd=REPO, capture_output=True).returncode:
        raise SystemExit(f"no commit or tag named {ref} here; run `git fetch --tags` first")
    os.makedirs(dest)
    with subprocess.Popen(["git", "archive", ref, "plugins", "pi", "package.json"], cwd=REPO, stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout, mode="r|") as t:
            t.extractall(dest)
    if p.returncode:
        raise SystemExit(f"git archive {ref} failed")
    if os.path.isdir(os.path.join(REPO, "node_modules")):  # Pi's durable jobs and context pager
        os.symlink(os.path.join(REPO, "node_modules"), os.path.join(dest, "node_modules"))
    return dest


def command(a, prompt, atlas=None, rules=False):
    """The host's command line for one headless session."""
    extra = []
    if rules:
        with open(os.path.join(TASKS, "working_rules.md"), encoding="utf-8") as f:
            extra = ["--append-system-prompt", f.read()]
    if a.host == "claude":
        cmd = [a.bin, "-p", prompt, "--setting-sources", "", "--strict-mcp-config", "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--allowedTools",
               "Bash,Read,Edit,Write,Grep,Glob,Agent,Skill,ToolSearch,TodoWrite", *extra]
        cmd += ["--model", a.model] if a.model else []
        cmd += ["--effort", a.effort] if a.effort else []
        return cmd + (["--plugin-dir", os.path.join(atlas, "plugins", "atlas")] if atlas else [])
    cmd = [a.bin, "-p", "--mode", "json", "--no-session", "--no-extensions", "--no-skills", "--no-mcp", "--no-context-files", *extra]
    cmd += ["--model", a.model] if a.model else []
    cmd += ["--thinking", a.effort] if a.effort else []
    if atlas:
        cmd += ["-e", os.path.join(atlas, "pi", "index.ts"), "--skill", os.path.join(atlas, "plugins", "atlas", "skills")]
    return cmd + [prompt]


def tally(lines):
    """The final message, distinct model replies and tokens of a Claude Code or Pi event stream."""
    seen, final, bad = {}, "", True
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        m = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        if ev.get("type") == "assistant" and m.get("id"):  # Claude Code: streamed in parts, the last usage counts
            u = m.get("usage") or {}
            seen[m["id"]] = (sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
                             int(u.get("output_tokens") or 0))
        elif ev.get("type") == "result":
            final, bad = str(ev.get("result") or ""), bool(ev.get("is_error"))
        elif ev.get("type") == "message_end" and m.get("role") == "assistant":  # Pi
            u = m.get("usage") or {}
            seen[len(seen)] = (sum(int(u.get(k) or 0) for k in ("input", "cacheRead", "cacheWrite")), int(u.get("output") or 0))
            text = "\n".join(c.get("text", "") for c in m.get("content") or [] if isinstance(c, dict) and c.get("type") == "text")
            final, bad = text or final, m.get("stopReason") in ("error", "aborted")
    return {"final": final.strip(), "error": bad, "replies": len(seen),
            "input": sum(i for i, _ in seen.values()), "output": sum(o for _, o in seen.values())}


def end(group):
    try:
        os.killpg(group, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def session(cmd, cwd, log, env, timeout):
    start, late = time.time(), False
    with open(log, "w") as out, open(log + ".err", "w") as err:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
        LIVE.add(p.pid)
        try:
            p.wait(timeout)
        except subprocess.TimeoutExpired:
            late = True
        finally:
            end(p.pid)  # what the agent left running, too
            p.wait()
            LIVE.discard(p.pid)
    with open(log, errors="replace") as f:
        row = tally(f)
    row.update(minutes=round((time.time() - start) / 60, 1), late=late)
    return row


def score(spec, path, scratch):
    """Run the task's hidden checks on a copy of the finished project: [{"id", "kind", "ok", "note"}]; [] when they could not
    finish, for example because the project hangs: that counts as every check failed."""
    shutil.rmtree(scratch, ignore_errors=True)
    unpack(spec["seed"], os.path.join(scratch, "seed"))
    shutil.copytree(path, os.path.join(scratch, "project"), symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    with open(os.path.join(scratch, "checks.py"), "w", encoding="utf-8") as f:
        f.write(spec["checks"])
    try:
        p = subprocess.run([sys.executable, "checks.py", "project"], cwd=scratch, capture_output=True, text=True, timeout=600)
        return json.loads(p.stdout)["checks"]
    except (subprocess.TimeoutExpired, ValueError, KeyError):
        return []
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def run(a, work, task, arm, n, atlas):
    if STOP.is_set():
        return None
    name = f"{task}-{re.sub(r'[^a-zA-Z0-9.-]', '_', arm)}-{n}"
    base = os.path.join(work, "runs", name)
    spec, proj = load(task), os.path.join(base, "project")
    project(spec, proj)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ATLAS_")}
    env.update(ATLAS_HOME=os.path.join(base, "atlas-home"), ATLAS_ANALYTICS="off", DO_NOT_TRACK="1")
    row = session(command(a, spec["prompt"], atlas, arm == "rules"), proj, os.path.join(base, "stream.jsonl"), env, a.timeout * 60)
    try:
        checks = score(spec, proj, os.path.join(base, "score"))
    except OSError as e:  # one odd project must not end the bench
        checks, row["score_error"] = [], str(e)[:300]
    row.update(task=task, arm=arm, run=n, folder=base, ok=sum(c["ok"] for c in checks), checks=spec["count"],
               scored=len(checks) == spec["count"], failed=[c["id"] for c in checks if not c["ok"]])
    return row


def blind(text):
    """The final message without Atlas's status lines and name, so a judge cannot tell the arms apart by them."""
    lines = [ln.split("|")[-1].strip() if re.match(r"\W*ATLAS\W*\|", ln) else ln
             for ln in text.strip().split("\n") if not re.match(r"\s*LEDGER \|", ln)]
    return re.sub(r"(?i)\batlas(:[\w-]+)?", "the tool", "\n".join(lines)) + "\n"


def judge(a, work, task, n, j, rows):
    """One blind comparison of a round's results. Returns {arm: {"work", "message", "overall", "serious"}}, {} if it failed."""
    if STOP.is_set():
        return {}
    spec, folder = load(task), os.path.join(work, "judging", f"{task}-{n}-{j}")
    unpack(spec["seed"], os.path.join(folder, "before"))
    order = random.sample(rows, len(rows))
    named = dict(zip("ABCDEFGHIJ", order))
    for letter, row in named.items():
        own = os.path.join(folder, letter)
        shutil.copytree(os.path.join(row["folder"], "project"), os.path.join(own, "project"), symlinks=True, ignore=JUNK)
        with open(os.path.join(own, "message.md"), "w", encoding="utf-8") as f:
            f.write(blind(row["final"] or "(no final message)"))
    with open(os.path.join(folder, "request.txt"), "w", encoding="utf-8") as f:
        f.write(spec["prompt"] + "\n")
    with open(os.path.join(folder, "message_points.json"), "w", encoding="utf-8") as f:
        json.dump(spec["points"], f, indent=1)
    shutil.copy(os.path.join(TASKS, "judge.md"), folder)
    session(command(a, ASK), folder, os.path.join(work, "judging", f"{task}-{n}-{j}.jsonl"), dict(os.environ), a.timeout * 60)
    try:
        with open(os.path.join(folder, "verdict.json"), encoding="utf-8") as f:
            v = json.load(f)
        return {row["arm"]: {**{k: float(v[x][k]) for k in ("work", "message", "overall")},
                             "serious": sum(d["severity"] >= 2 for d in v[x]["defects"])} for x, row in named.items()}
    except (OSError, ValueError, KeyError, TypeError):  # no verdict, or one that is not in the asked form
        return {}


def usable(row):
    """A run whose session worked. One that ran out of time counts: that is a result."""
    return row["late"] or not row["error"]


def table(rows, verdicts, arms):
    mean = lambda xs: f"{statistics.mean(xs):.1f}" if xs else "-"  # noqa: E731
    out = ["arm\truns\thidden checks\toverall\twork\tmessage\tserious faults\tminutes\treplies\tinput tokens\toutput tokens\tunfinished"]
    for arm in arms:
        tried = [x for x in rows if x["arm"] == arm]
        r, v = [x for x in tried if usable(x)], [x[arm] for x in verdicts if arm in x]
        out.append("\t".join([arm, str(len(r)), f"{sum(x['ok'] for x in r)}/{sum(x['checks'] for x in r)}",
                              *(mean([x[k] for x in v]) for k in ("overall", "work", "message", "serious")),
                              *(mean([x[k] for x in r]) for k in ("minutes", "replies", "input", "output")),
                              str(sum(x["late"] or x["error"] or not x["final"] for x in tried))]))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", choices=("claude", "pi"), default="claude")
    ap.add_argument("--bin", help="the program to run (default: the host's name)")
    ap.add_argument("--model", help="as the host spells it; default: the host's own")
    ap.add_argument("--effort", help="Claude Code's --effort, Pi's --thinking; default: the host's own")
    ap.add_argument("--arms", default="plain,rules,HEAD")
    ap.add_argument("--tasks", default="H1,H2,H3,H4")
    ap.add_argument("--runs", type=int, default=1, help="runs of every arm on every task")
    ap.add_argument("--judges", type=int, default=2, help="blind comparisons per task and round; 0 for the hidden checks only")
    ap.add_argument("--jobs", type=int, default=2, help="sessions at a time")
    ap.add_argument("--timeout", type=int, default=60, help="minutes per session")
    ap.add_argument("--work", default=os.path.expanduser("~/.cache/atlas-habits"))  # Atlas arms no gate under a temp folder
    a = ap.parse_args(argv)
    a.bin = a.bin or a.host
    for tool in (a.bin, "git", "node"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} is not on PATH")
    if sys.version_info < (3, 11) or subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True).returncode:
        raise SystemExit("run this with Python 3.11 or newer that has pytest: the jobs' own tests need both")
    arms, tasks = a.arms.split(","), a.tasks.split(",")
    known = sorted(f[:-5] for f in os.listdir(TASKS) if f.endswith(".json"))
    if set(tasks) - set(known) or len(set(arms)) != len(arms) or len(arms) > 10:
        raise SystemExit(f"--tasks takes {','.join(known)}; --arms takes up to 10 different ones")
    work = os.path.join(a.work, time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(work)
    rounds = [(t, n) for n in range(1, a.runs + 1) for t in tasks]
    print(f"{len(rounds) * len(arms)} work sessions and {len(rounds) * a.judges} judging sessions, {a.jobs} at a time, in {work}", flush=True)
    atlas = {arm: checkout(arm, work) for arm in arms}
    rows, verdicts = [], []

    def keep():
        with open(os.path.join(work, "results.json"), "w", encoding="utf-8") as f:
            json.dump({"host": a.host, "model": a.model, "effort": a.effort, "rows": rows, "verdicts": verdicts}, f, indent=1)

    pool = futures.ThreadPoolExecutor(a.jobs)
    try:
        for f in futures.as_completed([pool.submit(run, a, work, t, arm, n, atlas[arm]) for t, n in rounds for arm in arms]):
            r = f.result()
            if r is None:
                continue
            rows.append(r)
            keep()
            print(f"{r['task']} {r['arm']} run {r['run']}: {r['ok']}/{r['checks']} checks, {r['minutes']} min"
                  + (" OUT OF TIME" if r["late"] else f" ERROR, see {r['folder']}" if r["error"] else "")
                  + ("" if r["scored"] else " CHECKS DID NOT FINISH"), flush=True)
            if len(rows) == min(3, len(rounds) * len(arms)) and not any(map(usable, rows)):
                STOP.set()
                print("no session worked so far (signed in? usage limit?); the rest is not started", flush=True)
        todo = []
        for t, n in rounds:
            group = [r for r in rows if (r["task"], r["run"]) == (t, n)]
            if len(group) == len(arms) > 1 and all(map(usable, group)):
                todo += [pool.submit(judge, a, work, t, n, j, group) for j in range(1, a.judges + 1)]
            elif a.judges:
                print(f"{t} round {n} is not judged: not every arm has a result", flush=True)
        for f in futures.as_completed(todo):
            verdicts.append(f.result())
            keep()
    except KeyboardInterrupt:
        STOP.set()
        print("stopping", flush=True)
        pool.shutdown(wait=False, cancel_futures=True)
        for group in list(LIVE):
            end(group)
    pool.shutdown()
    print(table(rows, verdicts, arms))
    if any(not v for v in verdicts):
        print(f"{sum(not v for v in verdicts)} judging sessions gave no usable verdict")
    print(f"results.json and every project, stream and verdict are in {work}")
    return 1 if STOP.is_set() or not all(map(usable, rows)) else 0


if __name__ == "__main__":
    sys.exit(main())
