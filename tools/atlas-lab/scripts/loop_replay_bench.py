#!/usr/bin/env python3
"""What the hooks do to one lead that does the work itself: this tree, this tree in team mode, and an older ref.

    loop_replay_bench.py [--ref dad0a61] [--json FILE]

A fixed list of tool calls goes through the real hooks.json commands (`run_claude` in atlas_phase_rig.py: a replay with
the payloads Claude Code documents, no model and no live session). For each version it counts the lead's calls, how many a
hook refused, whether the change was finished in the main loop, and the bytes of hook text that landed in the
conversation. A refused call is not retried: the count says where the version stops the lead, not what a model does next.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_phase_rig as rig  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
_FIX = rig.SCENARIOS["small fix"]["prompts"][0][1]
_BEFORE, _AFTER = _FIX[:4], _FIX[5:]  # look, read, red run, plan | green run, verifier, changelog, done
_NEW = [rig.write(f"part{i}.py", f"from calc import add\n\n\ndef total{i}(xs):\n    out = {i}\n    for x in xs:\n        out = add(out, x)\n    return out\n",
                  f"write part{i}.py") for i in range(4)]
_LOOK = [{"label": f"read {n}", "tool": "read", "args": {"path": n}} for n in ("test_calc.py", "test_other.py", "README.md", "calc.py") * 4]
_RUN = [rig.bash(c, "run " + c[:30]) for c in ("python3 -c 'import calc'", "touch part.tmp", "rm part.tmp", "python3 -m compileall -q calc.py") * 2]

# name -> (what the prompt asks, the calls, files that must hold the finished work)
TASKS = {
    "one-line fix, 1 file": ("fix the bug in calc.py so tests pass", _FIX, ["calc.py"]),
    "change across 5 files": (
        "fix the bug in calc.py so tests pass and add the total helpers in part0.py to part3.py",
        [*_BEFORE, *_LOOK, _FIX[4], *_NEW, *_RUN, *_AFTER],
        ["calc.py", *[f"part{i}.py" for i in range(4)]],
    ),
}


def hook_bytes(rows: list) -> int:
    """UTF-8 bytes the hooks put in the conversation: context, refusal reasons, Stop messages."""
    total = 0
    for row in rows:
        dec, text, at = json.JSONDecoder(), row["why"], 0
        while (at := text.find("{", at)) >= 0:
            try:
                doc, end = dec.raw_decode(text, at)
            except ValueError:
                at += 1
                continue
            at = end
            spec = doc.get("hookSpecificOutput") or {} if isinstance(doc, dict) else {}
            said = [spec.get("additionalContext"), spec.get("permissionDecisionReason"), isinstance(doc, dict) and doc.get("reason")]
            total += sum(len(s.encode()) for s in said if isinstance(s, str))
    return total


def replay(plugin: Path, mode: str, task: str) -> dict:
    """One task under one version and mode, in this process: the rig reads its plugin path from a module global."""
    rig.PLUGIN = plugin
    prompt, steps, files = TASKS[task]
    steps = [{**s, "want": {}} for s in steps if s["tool"] != "wait"]
    with tempfile.TemporaryDirectory(prefix="loop-replay-") as tmp:
        side = rig.Side(Path(tmp) / "p", {"test_seconds": 0, "armed": True})
        if mode:
            side.env["ATLAS_MODE"] = mode
        rows = rig.run_claude(side, {"prompts": [(prompt, steps)]})
        done = [f for f in files if (side.root / f).exists() and (f != "calc.py" or (side.root / f).read_text() == rig.FIXED)]
    refused = [r for r in rows if r["denied"]]
    return {"calls": len(rows), "refused": len(refused), "refused_calls": [r["label"] for r in refused],
            "files_done": f"{len(done)}/{len(files)}", "finished": not refused, "hook_bytes": hook_bytes(rows)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ref", default="", help="also replay the plugin as it stood at this git ref")
    ap.add_argument("--json", default="")
    ap.add_argument("--one", nargs=3, metavar=("PLUGIN", "MODE", "TASK"), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.one:
        print(json.dumps(replay(Path(a.one[0]), a.one[1], a.one[2])))
        return 0
    with tempfile.TemporaryDirectory(prefix="loop-replay-ref-") as old:
        versions = []
        if a.ref:
            tar = subprocess.run(["git", "archive", a.ref, "plugins/atlas"], cwd=REPO, capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", old], input=tar, check=True)
            versions.append((a.ref, Path(old) / "plugins/atlas", ""))
        versions += [("this tree, ATLAS_MODE=team", rig.PLUGIN, "team"), ("this tree", rig.PLUGIN, "")]

        def job(v, task):
            p = subprocess.run([sys.executable, __file__, "--one", str(v[1]), v[2], task], capture_output=True, text=True)
            if p.returncode:
                raise SystemExit(f"{v[0]} / {task}: {p.stderr[-1500:]}")
            return {"version": v[0], "task": task, **json.loads(p.stdout)}

        with ThreadPoolExecutor(4) as pool:
            rows = [f.result() for f in [pool.submit(job, v, t) for t in TASKS for v in versions]]
    print(f"{'task':<24}{'version':<28}{'calls':>6}{'refused':>9}{'files done':>12}{'hook text':>11}")
    for r in rows:
        print(f"{r['task']:<24}{r['version']:<28}{r['calls']:>6}{r['refused']:>9}{r['files_done']:>12}{r['hook_bytes']:>9} B")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
