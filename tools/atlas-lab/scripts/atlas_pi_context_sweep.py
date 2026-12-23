#!/usr/bin/env python3
"""What billion-context costs and saves on Pi, by job length: real Pi, scripted model, counted requests.

Every job reads N files of about 2,800 tokens. `total` is the sum of all request sizes in tokens (JSON bytes / 4) and
`cost` weighs them as a provider with a prompt cache does: 0.1 for the part a request shares with the one before it,
1.25 for the rest. The model folds whenever it is asked to, so the numbers show the mechanism, not a model's judgement.

  python3 atlas_pi_context_sweep.py --pi <path to pi> [--jobs 4,20,40] [--modes off,on,auto,auto:30000]

Standard library only.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil

import atlas_pi_rig as rig


def wire(body: dict) -> str:
    """The request in the order a prompt cache reads it: tools, then messages."""
    return json.dumps(body.get("tools")) + "".join(json.dumps([m.get("role"), m.get("content"), m.get("tool_calls")]) for m in body["messages"])


def measure(pi: str, mode: str, steps: int) -> dict:
    name, _, at = mode.partition(":")
    machine = rig.Rig(pi, {"ATLAS_GATES": "off", "ATLAS_BILLION_CONTEXT": name, **({"ATLAS_BILLION_CONTEXT_AT": at} if at else {})})
    try:
        reply, state = rig.long_job(machine, steps, rig.text("done"))
        model = rig.Model({"": [reply]}, window=400_000)
        machine.run("read them all", model)
        total = cost = largest = 0.0
        before = ""
        for request in model.requests:
            text = wire(request["body"])
            shared = len(os.path.commonprefix([before, text]))
            before, largest = text, max(largest, len(text) / 4)
            total += len(text) / 4
            cost += (0.1 * shared + 1.25 * (len(text) - shared)) / 4
        return {"mode": mode, "steps": steps, "finished": state["reads"] == steps + 1, "folds": state["folds"], "largest": round(largest), "total": round(total), "cost": round(cost)}
    finally:
        machine.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pi", default=shutil.which("pi"))
    ap.add_argument("--jobs", default="4,20,40", help="job lengths in file reads")
    ap.add_argument("--modes", default="off,on,auto", help="ATLAS_BILLION_CONTEXT values, `auto:N` joins at N tokens")
    a = ap.parse_args()
    if not a.pi:
        ap.error("no pi binary (use --pi)")
    work = [(os.path.abspath(a.pi), mode, int(n)) for n in a.jobs.split(",") for mode in a.modes.split(",")]
    print("| reads | mode | folds | largest request | all requests | cache-weighted |\n|---|---|---|---|---|---|")
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for r in pool.map(lambda job: measure(*job), work):
            print(f"| {r['steps']}{'' if r['finished'] else ' (unfinished)'} | {r['mode']} | {r['folds']} | {r['largest']:,} | {r['total']:,} | {r['cost']:,} |", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
