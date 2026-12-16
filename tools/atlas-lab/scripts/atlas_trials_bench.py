#!/usr/bin/env python3
"""atlas_trials_bench: seeded simulation of three lesson policies against planted effects.

30 lessons: 5 helpful (+EFFECT on the clean-run probability), 5 harmful (-EFFECT), 20 neutral (0).
Every injected lesson also costs CONTEXT_PENALTY, so injecting everything hurts.
Policies: all (inject every lesson), none, trials (the real atlas_trials engine).
All policies see the same random draw per session, so differences come from the policy.

  --quick   one cell: +0.08 helpful effect, 400 sessions (default)
  --sweep   effects +0.04/+0.08/+0.15 x sessions 200/400/1000, as a markdown table
  --per-kind  the per-kind world, one cell (+0.08, 400 sessions), credited by the clean flag and
            by each lesson's own outcome, side by side
  --seeds N seeds per cell (default 20); deterministic by seed

Per-kind world: a session has two independent failure signals. An assumption lesson moves only the
chance of no assumption signal (GOOD_ASSUMPTION), any other lesson moves only the chance of no other
failure (GOOD_OTHER), and the context penalty lands on the second. Clean means neither failed
(0.80 * 0.6875 = 0.55, the same base rate as the first world).
"""

from __future__ import annotations

import argparse
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugins" / "atlas" / "scripts"))
import atlas_trials  # noqa: E402  (the real engine, not a copy)

N_LESSONS, N_HELPFUL, N_HARMFUL = 30, 5, 5
N_NEUTRAL = N_LESSONS - N_HELPFUL - N_HARMFUL
BASE_CLEAN = 0.55
CONTEXT_PENALTY = 0.004
TAIL = 100
EFFECTS = (0.04, 0.08, 0.15)
SESSIONS = (200, 400, 1000)
POLICIES = ("all", "none", "trials")
GOOD_ASSUMPTION = 0.80
GOOD_OTHER = 0.55 / GOOD_ASSUMPTION


def make_lessons(rng, effect_size):
    lessons, effect = [], {}
    for i in range(N_LESSONS):
        text = "Lesson %02d: %s" % (i, "x" * rng.randint(80, 200))
        lessons.append({"text": text, "kind": rng.choice(["assumption", "other"]), "source": "bench"})
        if i < N_HELPFUL:
            effect[text] = effect_size
        elif i < N_HELPFUL + N_HARMFUL:
            effect[text] = -effect_size
        else:
            effect[text] = 0.0
    return lessons, effect


def run_seed(seed, sessions=400, effect_size=0.08, credit_by=None):
    """credit_by None: the first world (one clean probability). "clean" or "kind": the per-kind
    world, with trials credited by the clean flag or by each lesson's own outcome."""
    rng = random.Random(seed)
    lessons, effect = make_lessons(rng, effect_size)
    ids = {t: atlas_trials.lesson_id(t) for t in effect}
    helpful = {ids[t] for t, e in effect.items() if e > 0}
    harmful = {ids[t] for t, e in effect.items() if e < 0}
    neutral = set(ids.values()) - helpful - harmful
    out = {p: {"clean": 0, "all": 0, "p": 0.0, "chars": 0} for p in POLICIES}
    with tempfile.TemporaryDirectory() as root:
        for s in range(sessions):
            draw, draw2, sid = rng.random(), rng.random(), "%d-%d" % (seed, s)
            injected = {
                "all": lessons,
                "none": [],
                "trials": atlas_trials.select(root, sid, lessons),
            }
            for name, inj in injected.items():
                if credit_by is None:
                    p = BASE_CLEAN + sum(effect[x["text"]] for x in inj) - CONTEXT_PENALTY * len(inj)
                    p = min(0.98, max(0.02, p))
                    clean = draw < p
                else:
                    pa = GOOD_ASSUMPTION + sum(effect[x["text"]] for x in inj if x["kind"] == "assumption")
                    po = GOOD_OTHER + sum(effect[x["text"]] for x in inj if x["kind"] != "assumption")
                    pa = min(0.98, max(0.02, pa))
                    po = min(0.98, max(0.02, po - CONTEXT_PENALTY * len(inj)))
                    good_a = draw < pa
                    clean = good_a and draw2 < po
                    p = pa * po
                out[name]["all"] += clean
                if s >= sessions - TAIL:
                    out[name]["clean"] += clean
                    out[name]["p"] += p
                    out[name]["chars"] += sum(len(x["text"]) for x in inj)
                if name == "trials":
                    atlas_trials.credit(
                        root, sid, clean, outcomes={"assumption": good_a} if credit_by == "kind" else None
                    )
        states = {i: l["state"] for i, l in atlas_trials.load(root)["lessons"].items()}
    proven = {i for i, st in states.items() if st == "proven"}
    res = {}
    for name, o in out.items():
        res["clean_last100_" + name] = o["clean"] / TAIL
        res["clean_all_" + name] = o["all"] / sessions
        res["expected_clean_" + name] = o["p"] / TAIL
        res["chars_per_session_" + name] = o["chars"] / TAIL
    count = lambda group, st: sum(1 for i in group if states.get(i) == st)  # noqa: E731
    res["helpful_proven"] = count(helpful, "proven")
    res["helpful_retired"] = count(helpful, "retired")
    res["helpful_on_trial"] = count(helpful, "trial")
    res["neutral_proven"] = count(neutral, "proven")
    res["harmful_proven"] = count(harmful, "proven")
    res["harmful_proven_or_trial"] = count(harmful, "proven") + count(harmful, "trial")
    res["nothing_proven"] = 0 if proven else 1
    res["precision"] = len(proven & helpful) / len(proven) if proven else None
    return res


def run_bench(seeds=20, sessions=400, effect_size=0.08, credit_by=None):
    per_seed = [run_seed(s, sessions, effect_size, credit_by) for s in range(seeds)]
    agg = {"mean": {}, "min": {}, "max": {}}
    for k in per_seed[0]:
        vals = [r[k] for r in per_seed if r[k] is not None]  # precision only where something was proven
        agg["mean"][k] = round(sum(vals) / len(vals), 3) if vals else None
        agg["min"][k] = round(min(vals), 3) if vals else None
        agg["max"][k] = round(max(vals), 3) if vals else None
    return dict(seeds=seeds, sessions=sessions, tail=TAIL, effect=effect_size, **agg)


def rule_line():
    return "rule: promote p>=%.2f, harmful p<=%.2f, futile p<%.2f at %d runs, hard cap %d, min %d/arm" % (
        atlas_trials.promote_at(), atlas_trials.RETIRE_AT, atlas_trials.futile_below(),
        atlas_trials.max_runs(), atlas_trials.hard_max_runs(), atlas_trials.min_runs(),
    )


def _f(v):
    return "-" if v is None else "%.3f" % v if isinstance(v, float) and v < 1.01 else "%g" % v


def format_cell(b):
    m, lo, hi = b["mean"], b["min"], b["max"]
    head = "### +%.2f helpful effect (harmful -%.2f, neutral 0, context penalty %.3f/lesson), %d sessions, %d seeds" % (
        b["effect"], b["effect"], CONTEXT_PENALTY, b["sessions"], b["seeds"])
    rows = ["| policy | clean last %d | clean all sessions |" % b["tail"], "|---|---|---|"]
    for p in POLICIES:
        rows.append("| %s | %.3f (worst %.3f) | %.3f (worst %.3f) |" % (
            p, m["clean_last100_" + p], lo["clean_last100_" + p], m["clean_all_" + p], lo["clean_all_" + p]))
    rows += ["", "| trials end state | mean | worst seed |", "|---|---|---|"]
    for label, k, w in (
        ("helpful proven (of %d)" % N_HELPFUL, "helpful_proven", lo),
        ("helpful retired", "helpful_retired", hi),
        ("helpful still on trial", "helpful_on_trial", hi),
        ("neutral proven (false promotions, of %d)" % N_NEUTRAL, "neutral_proven", hi),
        ("harmful proven", "harmful_proven", hi),
        ("harmful proven or on trial", "harmful_proven_or_trial", hi),
        ("precision (seeds with a proof only)", "precision", lo),
        ("seeds with nothing proven (share)", "nothing_proven", hi),
    ):
        rows.append("| %s | %s | %s |" % (label, _f(m[k]), _f(w[k])))
    return head + "\n\n" + "\n".join(rows) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="atlas_trials_bench")
    ap.add_argument("--sweep", action="store_true", help="3 effects x 3 session counts")
    ap.add_argument("--quick", action="store_true", help="one cell: +0.08, 400 sessions (default)")
    ap.add_argument("--per-kind", action="store_true", help="per-kind world: clean credit vs per-kind credit")
    ap.add_argument("--seeds", type=int, default=20)
    args = ap.parse_args(argv)
    if args.per_kind:
        for mode in ("clean", "kind"):
            print("## per-kind world, trials credited by: %s" % mode)
            print(format_cell(run_bench(args.seeds, 400, 0.08, mode)))
        return 0
    cells = [(e, n) for e in EFFECTS for n in SESSIONS] if args.sweep else [(0.08, 400)]
    print(rule_line() + "\n")
    for e, n in cells:
        print(format_cell(run_bench(args.seeds, n, e)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
