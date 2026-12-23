"""Control vs candidate verdict over atlas_history_bench result rows. Pure and seeded; no model, no network.

Row fields read: task, arm, trial, resolved, usd, attempt_usd, wall_s, tokens.output, gate_blocks, error, init_problem, is_error,
timeout and, when present, scores = {scorer: number | {"status", "score"} | None}. `resolved` comes from the tests
alone; a scorer can never raise it. Coverage reads area, kind and repo (missing = atlas_core, bugfix, self).

Areas weigh the same in every delta, so many tasks of one area cannot hide a loss in another.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

DRAWS = 10_000
MIN_TASKS = 10  # fewer paired tasks cannot support a bootstrap over tasks
MIN_REPS = 3  # one or two repetitions cannot tell a flaky task from a changed one
MAX_EXCLUDED = 0.20  # past this the surviving rows are not a fair sample of the arm
MARGIN = 0.05  # largest drop in resolved rate an adopted change may still hide
HARD_MIN_REPS = 2
MIN_CELL = 3  # paired tasks before a cell counts as covered, or an area can reject on its own
MIN_REPOS = 2
CELLS = {"frontend": ("frontend",), "database": ("database",), "atlas_core or backend": ("atlas_core", "backend")}
TRAITS = {"area": "atlas_core", "kind": "bugfix", "repo": "self"}
EXIT_CODES = {"adopt": 0, "reject": 1, "inconclusive": 3}


def exclusion(row: dict):
    """Why this row is not a measurement, or None."""
    if row.get("error"):
        return "harness error"
    if row.get("init_problem"):
        return "arm init problem"
    if not isinstance(row.get("resolved"), bool):
        return "no resolved value"
    # an API or auth failure: the model never ran. A timeout is the arm's own result and stays.
    if row.get("is_error") and not row.get("timeout") and not row.get("usd"):
        return "model never ran"
    return None


def _score(value):
    if isinstance(value, dict):
        value = value.get("score") if value.get("status", "scored") == "scored" else None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def attempt_costs(row: dict) -> list:
    """Agent USD of each attempt behind a row, None where not recorded. No `usd` key: nothing was launched."""
    return row.get("attempt_usd") or [row.get("usd", 0.0)]


def manifest_cap(work: Path):
    """The per-run USD cap the work dir was run with, or None."""
    path = Path(work) / "manifest.json"
    return json.loads(path.read_text()).get("per_run_cap_usd") if path.exists() else None


def metrics(row: dict) -> dict:
    """name -> value. A missing value is left out, never zero."""
    usd = row.get("usd") or None  # 0.0 means no result event reported a cost
    out = {
        "resolved": float(row["resolved"]),
        "usd": usd,
        "wall_s": row.get("wall_s"),
        "output_tokens": (row.get("tokens") or {}).get("output") if usd else None,
        "gate_blocks": row.get("gate_blocks"),
    }
    for name, value in (row.get("scores") or {}).items():
        out[f"score:{name}"] = _score(value)
    return {k: v for k, v in out.items() if v is not None}


def percentile(ordered: list, q: float) -> float:
    pos = (len(ordered) - 1) * q / 100.0
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def bootstrap(strata: list, seed: int = 0, draws: int = DRAWS):
    """95% interval of the mean of the strata means, resampling TASKS within each stratum (one stratum per area).

    Tasks, not runs: repetitions of one task are not independent.
    """
    if not strata:
        return None, None
    rng = random.Random(seed)
    means = sorted(_mean([_mean(rng.choices(d, k=len(d))) for d in strata]) for _ in range(draws))
    return percentile(means, 2.5), percentile(means, 97.5)


def _mean(vals):
    return sum(vals) / len(vals)


def _compare_metric(name: str, arms: list, tasks: list, areas: dict, seed: int, draws: int) -> dict:
    """arms = [control, candidate], each task -> [metric dicts]. Only tasks with a value in both arms are paired."""
    strata, runs, used = defaultdict(list), [0, 0], 0
    for t in tasks:
        vals = [[m[name] for m in arm.get(t, []) if name in m] for arm in arms]
        if not all(vals):
            continue
        runs = [n + len(v) for n, v in zip(runs, vals)]
        strata[areas[t]].append((_mean(vals[0]), _mean(vals[1])))
        used += 1

    def weighted(pick):
        return _mean([_mean([pick(p) for p in pairs]) for pairs in strata.values()]) if strata else None

    lo, hi = bootstrap([[b - a for a, b in strata[k]] for k in sorted(strata)], seed, draws)
    return {
        "control": weighted(lambda p: p[0]),
        "candidate": weighted(lambda p: p[1]),
        "control_n": runs[0],
        "candidate_n": runs[1],
        "tasks": used,
        "delta": weighted(lambda p: p[1] - p[0]),
        "lo": lo,
        "hi": hi,
    }


def coverage_gaps(paired: list, traits: dict) -> dict:
    """cell -> "have/need" for every cell an adopt still lacks."""
    have = {cell: sum(traits[t]["area"] in areas for t in paired) for cell, areas in CELLS.items()}
    have["feature"] = sum(traits[t]["kind"] == "feature" for t in paired)
    gaps = {cell: f"{n}/{MIN_CELL}" for cell, n in have.items() if n < MIN_CELL}
    repos = len({traits[t]["repo"] for t in paired})
    if repos < MIN_REPOS:
        gaps["repos"] = f"{repos}/{MIN_REPOS}"
    return gaps


def compare(rows: list, control: str = "control", candidate: str = "candidate", seed: int = 0, draws: int = DRAWS,
            per_run_cap_usd: float | None = None) -> dict:
    names = (control, candidate)
    valid = [defaultdict(list), defaultdict(list)]
    attempts = [defaultdict(int), defaultdict(int)]
    excluded = [defaultdict(int), defaultdict(int)]
    total = [0, 0]
    traits = {}
    # worst case for the candidate: an unrecorded cost is the cap in its arm and 0 in the control arm
    stand_in = (0.0, per_run_cap_usd)
    unbounded = False
    for row in rows:
        if row.get("arm") not in names:
            continue
        i = names.index(row["arm"])
        total[i] += 1
        attempts[i][row["task"]] += 1
        traits.setdefault(row["task"], {k: row.get(k) or default for k, default in TRAITS.items()})
        why = exclusion(row)
        if why:
            excluded[i][why] += 1
        else:
            found = metrics(row)
            costs = attempt_costs(row)
            if stand_in[i] is None and not all(costs):
                unbounded = True
            else:
                found["usd_worst"] = sum(usd or stand_in[i] for usd in costs)
            valid[i][row["task"]].append(found)

    paired = sorted(set(valid[0]) & set(valid[1]))
    metric_names = {k for arm in valid for runs in arm.values() for m in runs for k in m}
    order = ["resolved", *sorted(k for k in metric_names if k.startswith("score:")),
             "usd", "wall_s", "output_tokens", "gate_blocks"]
    areas = {t: traits[t]["area"] for t in paired}
    table = {k: _compare_metric(k, valid, paired, areas, seed, draws) for k in order}
    for i, arm in enumerate(("control", "candidate")):
        table["usd"][f"{arm}_unrecorded"] = sum("usd" not in m for t in paired for m in valid[i].get(t, []))
    worst = _compare_metric("usd_worst", valid, paired, areas, seed, draws)
    by = {
        trait: {
            value: _compare_metric("resolved", valid, [t for t in paired if traits[t][trait] == value], areas, seed,
                                   draws)
            for value in sorted({traits[t][trait] for t in paired})
        }
        for trait in ("area", "kind")
    }
    lost = [k for k, m in by["area"].items() if m["tasks"] >= MIN_CELL and m["hi"] < 0]

    per_task, hard = [], []
    for t in sorted(set(attempts[0]) | set(attempts[1])):
        res = [[m["resolved"] for m in arm.get(t, [])] for arm in valid]
        per_task.append({"task": t, "control": [int(sum(res[0])), len(res[0])],
                         "candidate": [int(sum(res[1])), len(res[1])]})
        if min(len(res[0]), len(res[1])) >= HARD_MIN_REPS and all(res[0]) and not any(res[1]):
            hard.append(t)

    rates = [sum(excluded[i].values()) / total[i] if total[i] else 0.0 for i in (0, 1)]
    reps = min((arm[t] for arm in attempts for t in paired), default=0)
    short = []
    if len(paired) < MIN_TASKS:
        short.append(f"only {len(paired)} paired tasks (need {MIN_TASKS})")
    if reps < MIN_REPS:
        short.append(f"only {reps} repetitions on some task (need {MIN_REPS})")
    for i in (0, 1):
        if rates[i] > MAX_EXCLUDED:
            short.append(f"{rates[i]:.0%} of {names[i]} rows excluded (limit {MAX_EXCLUDED:.0%})")

    res, usd = table["resolved"], table["usd"]
    if hard:
        verdict, reasons = "reject", [f"hard regression: {', '.join(hard)}"]
    elif lost:
        verdict, reasons = "reject", [f"{k}: resolved delta upper bound {by['area'][k]['hi']:+.3f} is below 0"
                                      for k in lost]
    elif short:
        verdict, reasons = "inconclusive", short
    elif res["hi"] < 0:
        verdict, reasons = "reject", [f"resolved delta upper bound {res['hi']:+.3f} is below 0"]
    elif res["lo"] > -MARGIN and res["lo"] > 0:
        verdict, reasons = "adopt", [f"resolved delta lower bound {res['lo']:+.3f} is above 0"]
    elif res["lo"] > -MARGIN and not unbounded and worst["hi"] is not None and worst["hi"] < 0:
        verdict, reasons = "adopt", [f"cheaper (USD delta upper bound {worst['hi']:+.3f}) without losing resolved"]
    elif res["lo"] <= -MARGIN:
        verdict, reasons = "inconclusive", [f"resolved delta lower bound {res['lo']:+.3f} allows a drop past {MARGIN}"]
    elif usd["hi"] is not None and usd["hi"] < 0:
        verdict, reasons = "inconclusive", ["cost gain does not hold once unrecorded costs are counted at their worst"]
    else:
        verdict, reasons = "inconclusive", ["no gain shown in resolved rate or cost"]
    missing = coverage_gaps(paired, traits)
    in_scope = None
    if verdict == "adopt" and missing:
        held = [k for k, m in by["area"].items() if m["tasks"] >= MIN_CELL]
        in_scope = {"verdict": "adopt", "areas": held, "reasons": reasons}
        verdict = "inconclusive"
        reasons = [f"narrow_coverage: {', '.join(f'{k} {v}' for k, v in missing.items())}; "
                   f"holds only for: {', '.join(held) or 'no area'}"]
    return {
        "verdict": verdict,
        "missing_coverage": missing,
        "in_scope_result": in_scope,
        "by_area": by["area"],
        "by_kind": by["kind"],
        "reasons": reasons,
        "half_width": (res["hi"] - res["lo"]) / 2 if res["lo"] is not None else None,
        "paired_tasks": len(paired),
        "repetitions": reps,
        "hard_regressions": hard,
        "rows": {names[i]: {"total": total[i], "excluded": dict(excluded[i])} for i in (0, 1)},
        "arms": {"control": control, "candidate": candidate},
        "seed": seed,
        "draws": draws,
        "metrics": table,
        "per_task": per_task,
    }


def exit_code(result: dict) -> int:
    return EXIT_CODES[result["verdict"]]


def render(result: dict) -> str:
    def f(v, signed=False):
        return "-" if v is None else f"{v:+.3f}" if signed else f"{v:.3f}"

    a, b = result["arms"]["control"], result["arms"]["candidate"]
    lines = [
        f"| metric | {a} (n runs) | {b} (n runs) | delta | 95% interval | n tasks |",
        "|---|---|---|---|---|---|",
    ]
    def n(m, arm):
        lost = m.get(f"{arm}_unrecorded")
        return f"{m[f'{arm}_n']}, {lost} with no recorded cost" if lost else str(m[f"{arm}_n"])

    for name, m in result["metrics"].items():
        lines.append(
            f"| {name} | {f(m['control'])} ({n(m, 'control')}) | {f(m['candidate'])} ({n(m, 'candidate')}) "
            f"| {f(m['delta'], True)} | [{f(m['lo'], True)}, {f(m['hi'], True)}] | {m['tasks']} |"
        )
    for trait in ("area", "kind"):
        lines += ["", f"| {trait} | {a} resolved | {b} resolved | delta | 95% interval | n tasks |",
                  "|---|---|---|---|---|---|"]
        for name, m in result[f"by_{trait}"].items():
            lines.append(f"| {name} | {f(m['control'])} | {f(m['candidate'])} | {f(m['delta'], True)} "
                         f"| [{f(m['lo'], True)}, {f(m['hi'], True)}] | {m['tasks']} |")
    lines += ["", f"| task | {a} resolved/n | {b} resolved/n |", "|---|---|---|"]
    for t in result["per_task"]:
        lines.append(f"| {t['task']} | {'/'.join(map(str, t['control']))} | {'/'.join(map(str, t['candidate']))} |")
    lines.append("")
    for arm, info in result["rows"].items():
        why = ", ".join(f"{k}: {v}" for k, v in info["excluded"].items()) or "none"
        lines.append(f"{arm}: n={info['total']} rows, excluded {sum(info['excluded'].values())} ({why})")
    lines.append(f"verdict: {result['verdict']}: {'; '.join(result['reasons'])}")
    half = result["half_width"]
    lines.append(
        f"resolved interval half-width: {f(half)} over n={result['paired_tasks']} paired tasks; "
        "a smaller effect than this was not detectable in this run"
        if half is not None
        else "resolved interval half-width: none, no paired task"
    )
    return "\n".join(lines)
