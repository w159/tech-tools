#!/usr/bin/env python3
"""Count what one small fix costs with a real, signed-in Claude Code: no Atlas, then one Atlas version per git ref.

    python3 tools/atlas-lab/scripts/small_fix_bench.py --runs 3 --model claude-opus-5-6
    python3 tools/atlas-lab/scripts/small_fix_bench.py --refs plain,atlas-v17.49.0,atlas-v18.8.0,HEAD

Every run gets a fresh copy of the same two-file project with the same bug and the same prompt. Your own plugins and
settings are not loaded (`--setting-sources ""`), and Atlas keeps its state in the bench folder, not in ~/.atlas.
It uses your Claude plan or API key. Requests are the distinct assistant messages in the stream, subagents included.
A tmux team's workers are separate processes that the stream does not show: such a run is marked `team` and its
numbers are too low. Standard library only.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
PROMPT = "fix the bug in calc.py so tests pass"
CHECK = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
FILES = {
    "calc.py": "def add(a, b):\n    return a - b\n",
    "tests/test_calc.py": "import os\nimport sys\n\nsys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n"
                          "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n",
    "README.md": "# Sandbox\n",
    ".gitignore": "__pycache__/\n.atlas/\n",
    "docs/CHANGELOG.md": "# Changelog\n\n## Unreleased\n",
    "docs/ROADMAP.md": "# Roadmap\n\n- [ ] later\n",
}


def project(path):
    for name, text in FILES.items():
        full = os.path.join(path, name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)
    for args in (["init", "-q", "-b", "main"], ["add", "-A"],
                 ["-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "commit", "-qm", "init"]):
        subprocess.run(["git", *args], cwd=path, check=True)


def plugin(ref, work):
    """The Atlas plugin of a git ref, unpacked under `work`; None for `plain`."""
    if ref == "plain":
        return None
    dest = os.path.join(work, "plugin-" + ref.replace("/", "_"))
    os.makedirs(dest)
    with subprocess.Popen(["git", "archive", ref, "plugins/atlas"], cwd=REPO, stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout, mode="r|") as t:
            t.extractall(dest)
    if p.returncode:
        raise SystemExit(f"git archive {ref} failed; run `git fetch --tags` first")
    return os.path.join(dest, "plugins", "atlas")


def tally(lines):
    """Requests and tokens of a stream-json run. A message is streamed in several events: its last usage counts."""
    seen, subs, last = {}, set(), {}
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "assistant" and (ev.get("message") or {}).get("id"):
            m = ev["message"]
            seen[m["id"]] = m.get("usage") or {}
            if ev.get("parent_tool_use_id"):
                subs.add(m["id"])
        elif ev.get("type") == "result":
            last = ev
    total = lambda *keys: sum(int(u.get(k) or 0) for u in seen.values() for k in keys)  # noqa: E731
    return {"requests": len(seen), "sub": len(subs),
            "input": total("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"),
            "output": total("output_tokens"), "error": bool(last.get("is_error", True)),
            "reply": str(last.get("result") or "").strip().split("\n")[0][:70]}


def run(ref, plug, n, a, work):
    path = os.path.join(work, f"{ref.replace('/', '_')}-{n}")
    project(path)
    cmd = [a.claude, "-p", PROMPT, "--model", a.model, "--setting-sources", "", "--strict-mcp-config", "--output-format",
           "stream-json", "--verbose", "--permission-mode", "acceptEdits", "--allowedTools",
           "Bash,Read,Edit,Write,Grep,Glob,Agent,Skill,ToolSearch,TodoWrite"]
    if plug:
        cmd += ["--plugin-dir", plug]
    env = {**os.environ, "ATLAS_HOME": path + ".atlas-home", "DO_NOT_TRACK": "1"}
    start = time.time()
    with open(path + ".jsonl", "w") as out:
        subprocess.run(cmd, cwd=path, env=env, stdin=subprocess.DEVNULL, stdout=out, timeout=a.timeout, check=False)
    row = {"ref": ref, "run": n, "seconds": round(time.time() - start, 1)}
    with open(path + ".jsonl") as f:
        row.update(tally(f))
    with open(os.path.join(path, "tests", "test_calc.py")) as f:
        same = f.read() == FILES["tests/test_calc.py"]
    # an edit in the same second as the last test run leaves a stale .pyc of the same size and time
    shutil.rmtree(os.path.join(path, "__pycache__"), ignore_errors=True)
    row["fixed"] = same and subprocess.run(CHECK, cwd=path, capture_output=True).returncode == 0
    row["team"] = os.path.isdir(os.path.join(path, ".atlas", ".run", "teams"))
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--refs", default="plain,atlas-v17.49.0,atlas-v18.8.0,HEAD")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default="claude-opus-5-6")
    ap.add_argument("--claude", default="claude")
    ap.add_argument("--timeout", type=int, default=1200)
    # not under a temp folder: Atlas arms no gate there
    ap.add_argument("--work", default=os.path.expanduser("~/.cache/atlas-small-fix"))
    a = ap.parse_args(argv)
    work = os.path.join(a.work, time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(work)
    refs = a.refs.split(",")
    plugs = {r: plugin(r, work) for r in refs}
    cols = ("ref", "run", "requests", "sub", "input", "output", "seconds", "fixed", "team", "error", "reply")
    print("\t".join(cols), flush=True)
    for n in range(1, a.runs + 1):  # one round of every ref at a time, so a slow hour hits them all
        for ref in refs:
            row = run(ref, plugs[ref], n, a, work)
            print("\t".join(str(row[c]) for c in cols), flush=True)
    for p in plugs.values():
        if p:
            shutil.rmtree(os.path.dirname(os.path.dirname(p)))
    print(f"streams kept in {work}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
