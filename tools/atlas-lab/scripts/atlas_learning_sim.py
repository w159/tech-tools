#!/usr/bin/env python3
"""Two questions about the learning loop that need thousands of sessions, answered with its own decision code.

  decide   How often is a rule kept that does nothing, and how often one that works? How many sessions does it take?
  improve  Does the loop get better at writing rules? Failures arrive one after another; each is solved when a rule is
           kept. The same world runs twice: with the record of which way of writing was kept before, and without it.

No Pi and no model run here: whether a session fails is drawn by chance at the rates printed. The verdicts and the
choice of the next way are atlas_learn's own functions. The worlds are assumptions; the last one says what happens
when the assumption behind `improve` (wording matters) is false.

  python3 atlas_learning_sim.py [--runs N] [--json OUT]
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/atlas/scripts"))
import atlas_learn as learn  # noqa: E402

RATES = [(0.9, 0.9), (0.5, 0.5), (0.1, 0.1), (0.0, 0.9), (0.1, 0.9), (0.2, 0.8), (0.3, 0.7), (0.4, 0.6), (0.9, 0.5)]
FAILS = 0.9  # how often a session makes the mistake without a rule
WORLDS = {  # how often the model follows a rule written each way
    "one way works": {"fact": 0.1, "order": 0.9, "moment": 0.3},
    "all ways work": {"fact": 0.9, "order": 0.9, "moment": 0.9},
    "no way works": {"fact": 0.0, "order": 0.0, "moment": 0.0},
}
FAILURES = 20


def trial(rng: random.Random, with_it: float, without: float) -> tuple[str, int, int]:
    """(kept or dropped, sessions, mistakes made meanwhile) of one rule, judged by the real verdict."""
    rule = {"state": "trial", "on": {}, "off": {}}
    n = mistakes = 0
    while True:
        verdict = learn._verdict(rule)
        if verdict:
            return verdict[0], n, mistakes
        n += 1
        arm = "on" if rng.random() < 0.5 else "off"
        failed = rng.random() < (with_it if arm == "on" else without)
        mistakes += failed
        rule[arm][str(n)] = [int(failed), 0]


def decide(job) -> dict:
    (with_it, without), runs = job
    rng = random.Random(f"{with_it}/{without}")
    done = [trial(rng, with_it, without) for _ in range(runs)]
    return {"with": with_it, "without": without, "kept": sum(d[0] == "kept" for d in done) / runs, "sessions": statistics.median(d[1] for d in done)}


def improve(job) -> dict:
    """Mean sessions per failure, by its place in the queue, with and without the record."""
    world, runs = job
    out = {}
    for remembers in (True, False):
        spent = [[] for _ in range(FAILURES)]
        solved = 0
        for run in range(runs):
            rng = random.Random(f"{world}{run}")
            seen = {m: {"kept": 0, "dropped": 0} for m in learn.METHODS}
            blank = {m: {"kept": 0, "dropped": 0} for m in learn.METHODS}
            for i in range(FAILURES):
                left, total = list(learn.TEMPLATES), 0
                while left:
                    way = learn._pick_method(seen if remembers else blank, f"{run}:{i}:{len(left)}", left)
                    left.remove(way)
                    state, n, _ = trial(rng, FAILS * (1 - WORLDS[world][way]), FAILS)
                    total += n
                    seen[way][state] += 1
                    if state == "kept":
                        solved += 1
                        break
                spent[i].append(total)
        out["with the record" if remembers else "without it"] = {"first 3": round(statistics.mean(x for s in spent[:3] for x in s), 1), "last 10": round(statistics.mean(x for s in spent[-10:] for x in s), 1),
                                                                "solved": round(solved / runs / FAILURES, 3)}
    return {"world": world, **out}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=2000)
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    with concurrent.futures.ProcessPoolExecutor() as pool:
        decided = pool.map(decide, [(r, a.runs) for r in RATES])
        improved = pool.map(improve, [(w, max(1, a.runs // 10)) for w in WORLDS])
        decided, improved = list(decided), list(improved)
    print("fails with it / without it   kept    median sessions")
    for d in decided:
        print(f"{d['with']:>13} / {d['without']:<11}  {d['kept']:>6.1%}  {d['sessions']:>6g}")
    print("\nsessions per failure            first 3   last 10   solved")
    for w in improved:
        for name in ("with the record", "without it"):
            r = w[name]
            print(f"{w['world']:<14} {name:<16} {r['first 3']:>7}  {r['last 10']:>8}  {r['solved']:>7.1%}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"runs": a.runs, "decide": decided, "improve": improved}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
