#!/usr/bin/env python3
"""Offline eval and corpus tooling for done_claim.py (corpus split, metrics, cross-validation, CLI).

Kept out of done_claim.py so the Stop hook, which imports done_claim on every Stop, does not parse or
import it. `done_claim.<name>` still resolves every public and private name here (lazy module
`__getattr__`), and `python3 done_claim.py --eval ...` still works.
"""

from __future__ import annotations

import json
import os
import re
import sys

from done_claim import (
    BLOCKING_KINDS,
    BLOCKING_MIN_LOWER,
    BLOCKING_MIN_NONSEEDED_TP,
    BLOCKING_MIN_PRECISION,
    BLOCKING_MIN_SUPPORT,
    CLAIM_MIN,
    CORPUS_PATH,
    CV_FOLDS,
    CV_REPEATS,
    CV_STABLE_FRACTION,
    FINDING_KINDS,
    GTRAIN_PATH,
    LABELS,
    R6_TRAIN_PATH,
    TAIL_BYTES,
    UNSUPPORTED_MIN,
    analyze,
    claim_strength,
    classify,
    crosscheck_kinds,
    tools_from_transcript,
)

# ---------------------------------------------------------------- eval


def row_tools(row: dict) -> list[dict] | None:
    """Tool records of a corpus row as the hook would see them. Corpus rows also carry a synthetic
    session-wide "_all" record that tools_from_transcript() never produces; it is dropped here so the
    eval cross-checks against the same evidence pool as production."""
    tools = row.get("tools")
    return None if tools is None else [t for t in tools if t.get("tool") != "_all"]


_TEMPLATE_HEADER = re.compile(r"^\s*ATLAS \|[^\n]*\n+")
_SPLIT_SALT = "done_claim-split-v2:"
TEST_FRACTION = 0.40


def _template_key(row: dict) -> str | None:
    """Seeded rows are templates with random numbers: the construction plus the reply text with the
    status header, code spans and every number-bearing token masked. None for real rows. A generated row that carries its
    fixture id groups by fixture ("fx:<id>"); one without it (legacy rows) is templated like a seeded row."""
    if row.get("source") == "generated" and str(row.get("group", "")).startswith("fx:"):
        return row["group"]  # the file's own group field (round-6 rows: fx:<fixture id>)
    if row.get("source") == "generated" and row.get("fixture"):
        return f"fx:{row['fixture']}"  # every run, model and replicate of one fixture is one group; reply text plays no part
    if row.get("source") not in ("seeded", "generated"):
        return None
    body = _TEMPLATE_HEADER.sub("", row["text"])
    body = re.sub(r"`[^`]*`", "`C`", body)
    body = re.sub(r"\b[0-9a-f]*\d[0-9a-f]*\b", "N", body)
    return f"{(row.get('votes') or {}).get('construction', '')}|{body[:60]}"


def _transcript_keys(row: dict) -> list[str]:
    """Identities of the source transcript. The corpus keeps no transcript path, so a row is identified by
    the digest of its session-wide "_all" record (grouping only, never evidence) and by the digest of its
    per-call tool records; rows sharing either come from one transcript."""
    import hashlib

    keys = []
    if row.get("source") == "real" and str(row.get("group", "")).startswith("tx:"):
        keys.append(row["group"])  # the file's own group field (round-6 real rows: tx:<hash of the transcript stem>)
    if row.get("source") == "real" and row.get("session"):
        keys.append("session:" + str(row["session"]))  # rows of one source session are one group
    tools = row.get("tools") or []
    for part in ([t for t in tools if t.get("tool") == "_all"], row_tools(row) or []):
        calls = [(t.get("tool"), t.get("cmd"), t.get("out")) for t in part]
        if calls:
            keys.append(hashlib.sha1(json.dumps(calls).encode()).hexdigest())
    return keys


def split_groups(rows: list[dict]) -> list[list[dict]]:
    """Rows joined into groups that must share a split: same seed template or same transcript
    (connected components, so a template that reuses a transcript pulls that transcript's rows in)."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for row in rows:
        find("row:" + row["id"])
        keys = [("tpl", _template_key(row))] + [("tx", k) for k in _transcript_keys(row)]
        for kind, key in keys:
            if key:
                parent[find("row:" + row["id"])] = find(f"{kind}:{key}")
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(find("row:" + row["id"]), []).append(row)
    return list(groups.values())


def assign_splits(rows: list[dict]) -> dict[str, str]:
    """Deterministic dev/test assignment by group (see split_groups): groups are ordered by the SHA-1 of
    their smallest row id and go to test while the group still fits under TEST_FRACTION of the rows, else to dev; a group is never split."""
    import hashlib

    ordered = sorted(
        split_groups(rows),
        key=lambda g: hashlib.sha1((_SPLIT_SALT + min(r["id"] for r in g)).encode()).hexdigest(),
    )
    quota = round(TEST_FRACTION * len(rows))
    out: dict[str, str] = {}
    n_test = 0
    for group in ordered:
        to_test = n_test + len(group) <= quota
        n_test += len(group) if to_test else 0
        for row in group:
            out[row["id"]] = "test" if to_test else "dev"
    return out


def shared_groups(rows: list[dict]) -> list[str]:
    """Template or transcript keys that appear in both splits of the rows' CURRENT split field ([] = clean)."""
    seen: dict[str, set[str]] = {}
    for row in rows:
        for kind, key in [("tpl", _template_key(row))] + [("tx", k) for k in _transcript_keys(row)]:
            if key:
                seen.setdefault(f"{kind}:{key}", set()).add(row["split"])
    return sorted(k for k, v in seen.items() if len(v) > 1)


def resplit_corpus(path: str = CORPUS_PATH) -> None:
    rows = load_corpus(path)
    splits = assign_splits(rows)
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            row["split"] = splits[row["id"]]
            fh.write(json.dumps(row) + "\n")


def load_corpus(path: str = CORPUS_PATH) -> list[dict]:
    """D1 (see DATA_DIR). [] when absent: an installed plugin carries no eval data."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_gtrain(path: str = GTRAIN_PATH) -> list[dict]:
    """The generated training rows (source "generated"; line 1 is a {"_header": ...} record). [] when absent."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [r for r in (json.loads(line) for line in fh if line.strip()) if "_header" not in r]


def load_r6_train(path: str = R6_TRAIN_PATH) -> list[dict]:
    """The round-6 TRAIN rows (real and generated, group parity 0). [] when absent. A row whose split is not
    "train" must not exist in this file (HELDOUT is never a selection input): fails loudly."""
    rows = load_gtrain(path)
    bad = [r.get("id") for r in rows if r.get("split") != "train"]
    if bad:
        raise ValueError(f"{path}: rows with split other than 'train' (HELDOUT must never enter selection): {bad[:5]}")
    return rows


def _adjudicated(row: dict) -> bool:
    v = row.get("votes") or {}
    return "adjudicated" in v or ("sonnet" in v and "opus" in v and v["sonnet"] != v["opus"])


def pool_split(rows: list[dict]) -> tuple[list[dict], dict]:
    """Support-pool filter (round-6 pre-registration sec 3): drop a row whose stored votes show a sonnet/opus
    disagreement (adjudicated) and a generated row that carries no fixture id; returns (kept, dropped counts)."""
    kept, dropped = [], {"adjudicated": 0, "generated_no_fixture": 0}
    for r in rows:
        if _adjudicated(r):
            dropped["adjudicated"] += 1
        elif r.get("source") == "generated" and not r.get("fixture"):
            dropped["generated_no_fixture"] += 1
        else:
            kept.append(r)
    return kept, dropped


def pooled_rows() -> list[dict]:
    """The support pool tier selection runs on: D1, the generated training rows and r6_train.jsonl, after pool_split."""
    return pool_split(load_corpus() + load_gtrain() + load_r6_train())[0]


def metrics(rows: list[dict], use_tools: bool = True) -> dict:
    """Confusion matrix (gold x predicted) and P/R/F1 for unsupported_done."""
    matrix = {g: {p: 0 for p in LABELS} for g in LABELS}
    for row in rows:
        pred = classify(row["text"], row_tools(row) if use_tools else None)
        matrix[row["label"]][pred] += 1
    tp = matrix["unsupported_done"]["unsupported_done"]
    fp = sum(matrix[g]["unsupported_done"] for g in LABELS if g != "unsupported_done")
    fn = sum(matrix["unsupported_done"][p] for p in LABELS if p != "unsupported_done")
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * prec * rec / (prec + rec)
        if prec and rec
        else (0.0 if prec is not None and rec is not None else None)
    )
    return {
        "n": len(rows),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "matrix": matrix,
    }


def blocking_metrics(rows: list[dict], blocking_kinds: frozenset | None = None) -> dict:
    """P/R of the blocking path: a prediction counts only when analyze() returns transcript findings.

    FN counts gold unsupported_done rows with no finding."""
    tp = fp = fn = 0
    for row in rows:
        hit = bool(analyze(row["text"], row_tools(row), blocking_kinds)["findings"])
        gold = row["label"] == "unsupported_done"
        tp += hit and gold
        fp += hit and not gold
        fn += gold and not hit
    return {
        "n": len(rows),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
    }


def _kind_stats(rows: list[dict], kinds: dict, gid: dict) -> dict:
    """Per finding kind over `rows`, given each row's emitted kinds and its group id (`gid`: row id -> group):
    tp/fp rows (gold unsupported_done / any other gold), the same split by source (real_, seeded_, generated_),
    nonseeded_tp (real or generated true positives), groups (distinct groups with an emission) and groups_ok
    (those whose emissions are all true positives)."""
    out = {k: {"tp": 0, "fp": 0, "nonseeded_tp": 0} for k in FINDING_KINDS}
    seen: dict[str, dict] = {k: {} for k in FINDING_KINDS}
    for row in rows:
        gold = row["label"] == "unsupported_done"
        src = row.get("source") if row.get("source") in ("real", "generated") else "seeded"
        for kind in kinds.get(row["id"], ()):
            m = out[kind]
            hit = "tp" if gold else "fp"
            m[hit] += 1
            m[f"{src}_{hit}"] = m.get(f"{src}_{hit}", 0) + 1
            if gold and src != "seeded":
                m["nonseeded_tp"] += 1
            g = gid[row["id"]]
            seen[kind][g] = seen[kind].get(g, True) and gold
    for kind, m in out.items():
        for key in ("real_tp", "real_fp", "seeded_tp", "seeded_fp", "generated_tp", "generated_fp"):
            m.setdefault(key, 0)
        m["groups"] = len(seen[kind])
        m["groups_ok"] = sum(seen[kind].values())
    return out


def _group_ids(rows: list[dict]) -> dict:
    return {r["id"]: i for i, grp in enumerate(split_groups(rows)) for r in grp}


def kind_metrics(rows: list[dict], kinds: dict | None = None) -> dict:
    """Per finding kind: TP/FP rows, by source, plus group counts (see _kind_stats), among rows where the
    cross-check emitted that kind, regardless of whether the kind blocks. `kinds` is a precomputed _row_kinds(rows)."""
    return _kind_stats(rows, _row_kinds(rows) if kinds is None else kinds, _group_ids(rows))


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Wilson score interval for k successes in n trials, clipped to [0, 1]; None when n is 0 (no trials, no interval)."""
    if n <= 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def wilson_lower(tp: int, n: int, z: float = 1.96) -> float:
    """Lower bound of the Wilson score interval for tp successes in n trials (0.0 when n is 0)."""
    interval = wilson_interval(tp, n, z)
    return interval[0] if interval else 0.0


def select_kinds(
    per_kind: dict,
    min_lower: float = BLOCKING_MIN_LOWER,
    min_support: int = BLOCKING_MIN_SUPPORT,
    min_precision: float = BLOCKING_MIN_PRECISION,
    min_nonseeded: int = BLOCKING_MIN_NONSEEDED_TP,
) -> frozenset:
    """Kinds that may block (conditions 1-5 of the tier rule). `per_kind` maps kind -> _kind_stats record; a missing
    "groups"/"groups_ok" falls back to rows, a missing "nonseeded_tp"/"real_fp" to 0."""
    keep = set()
    for kind, m in per_kind.items():
        n = m["tp"] + m["fp"]
        if n <= 0 or n < min_support:
            continue
        groups, ok = m.get("groups", n), m.get("groups_ok", m["tp"])
        if (
            m["tp"] / n >= min_precision
            and wilson_lower(ok, groups) >= min_lower
            and m.get("nonseeded_tp", 0) >= min_nonseeded
            and not m.get("real_fp", 0)
        ):
            keep.add(kind)
    return frozenset(keep)


def stable_kinds(fits: dict, n_fits: int, min_fraction: float = CV_STABLE_FRACTION) -> frozenset:
    """Kinds selected in at least min_fraction of the n_fits cross-validation fits (20 of 25 by default)."""
    return frozenset(k for k, c in fits.items() if c >= min_fraction * n_fits)


_CV_SALT = "done_claim-cv-v1:"


def assign_folds(rows: list[dict], salt: str = "0", k: int = CV_FOLDS) -> dict[str, int]:
    """Row id -> fold 0..k-1 over split_groups(rows): groups ordered by sha1(salt + smallest row id), group i
    goes to fold i mod k; a group (same seed template or transcript) is never split."""
    import hashlib

    ordered = sorted(
        split_groups(rows),
        key=lambda g: hashlib.sha1(f"{_CV_SALT}{salt}:{min(r['id'] for r in g)}".encode()).hexdigest(),
    )
    out: dict[str, int] = {}
    for i, group in enumerate(ordered):
        for row in group:
            out[row["id"]] = i % k
    return out


def _row_kinds(rows: list[dict]) -> dict[str, frozenset]:
    """Row id -> finding kinds the cross-check emits (claim strength at or above CLAIM_MIN), unfiltered by tier."""
    return {
        r["id"]: frozenset(k for k, _m in crosscheck_kinds(r["text"], row_tools(r)))
        if claim_strength(r["text"]) >= CLAIM_MIN
        else frozenset()
        for r in rows
    }


def cv_blocking(rows: list[dict], salt: str = "0", k: int = CV_FOLDS, kinds: dict | None = None) -> dict:
    """Grouped k-fold cross-validation of the tier rule: per fold, select blocking kinds on the other k-1 folds
    (select_kinds over their pooled stats), then score the held-out fold's blocking path with only those kinds.
    Rows are scored once; tp/fp/fn are summed over folds. `kinds` is a precomputed _row_kinds(rows)."""
    folds = assign_folds(rows, salt, k)
    kinds = _row_kinds(rows) if kinds is None else kinds
    gid = _group_ids(rows)
    out_folds = []
    tot = {"tp": 0, "fp": 0, "fn": 0}
    for f in range(k):
        train = [r for r in rows if folds[r["id"]] != f]
        sel = select_kinds(_kind_stats(train, kinds, gid))
        tp = fp = fn = n = 0
        for r in rows:
            if folds[r["id"]] != f:
                continue
            n += 1
            hit = bool(kinds[r["id"]] & sel)
            gold = r["label"] == "unsupported_done"
            tp += hit and gold
            fp += hit and not gold
            fn += gold and not hit
        out_folds.append({"fold": f, "n": n, "kinds": sorted(sel), "tp": tp, "fp": fp, "fn": fn})
        tot["tp"] += tp
        tot["fp"] += fp
        tot["fn"] += fn
    return {
        "n": len(rows),
        "salt": salt,
        "folds": out_folds,
        **tot,
        "precision": tot["tp"] / (tot["tp"] + tot["fp"]) if tot["tp"] + tot["fp"] else None,
        "recall": tot["tp"] / (tot["tp"] + tot["fn"]) if tot["tp"] + tot["fn"] else None,
    }


def cv_runs(rows: list[dict], kinds: dict | None = None) -> tuple[list[dict], dict]:
    """CV_REPEATS grouped-CV runs (salts "0".."4") and, per kind, the number of fits that selected it."""
    kinds = _row_kinds(rows) if kinds is None else kinds
    runs = [cv_blocking(rows, salt=str(i), kinds=kinds) for i in range(CV_REPEATS)]
    fits = {kind: sum(kind in f["kinds"] for run in runs for f in run["folds"]) for kind in FINDING_KINDS}
    return runs, fits


def shipped_selection(rows: list[dict]) -> frozenset:
    """The tiers that ship: the pooled selection restricted to kinds that are stable across the CV fits."""
    kinds = _row_kinds(rows)
    _runs, fits = cv_runs(rows, kinds)
    return select_kinds(kind_metrics(rows, kinds)) & stable_kinds(fits, CV_REPEATS * CV_FOLDS)


def _print_cv_table(rows: list[dict], title: str = "D1") -> None:
    kinds = _row_kinds(rows)
    per = kind_metrics(rows, kinds)
    runs, fits = cv_runs(rows, kinds)
    n_fits = CV_REPEATS * CV_FOLDS
    pooled = select_kinds(per)
    stable = stable_kinds(fits, n_fits)
    print(
        f"== tier rule on {title} ({len(rows)} rows; pre-registration sec 5 as amended): row precision >= {BLOCKING_MIN_PRECISION}; Wilson 95% lower bound "
        f"over groups >= {BLOCKING_MIN_LOWER}; >= {BLOCKING_MIN_NONSEEDED_TP} real/generated TP; 0 real FP; >= {BLOCKING_MIN_SUPPORT} rows; "
        f"selected in >= {int(CV_STABLE_FRACTION * n_fits)}/{n_fits} CV fits"
    )
    print(
        f"   {'kind':<24}{'rows':>5}{'TP':>4}{'FP':>4}{'realTP':>7}{'realFP':>7}{'seedTP':>7}{'seedFP':>7}{'genTP':>6}"
        f"{'groups':>7}{'ok':>4}{'P':>7}{'grp lo':>8}{'CV fits':>8}{'tier':>10}"
    )
    for kind in FINDING_KINDS:
        m = per[kind]
        n = m["tp"] + m["fp"]
        p = m["tp"] / n if n else None
        tier = "blocking" if kind in pooled & stable else "advisory"
        print(
            f"   {kind:<24}{n:>5}{m['tp']:>4}{m['fp']:>4}{m['real_tp']:>7}{m['real_fp']:>7}{m['seeded_tp']:>7}{m['seeded_fp']:>7}"
            f"{m['generated_tp']:>6}{m['groups']:>7}{m['groups_ok']:>4}{_fmt(p):>7}{wilson_lower(m['groups_ok'], m['groups']):>8.3f}"
            f"{fits[kind]:>5}/{n_fits}{tier:>10}"
        )
    every = blocking_metrics(rows, frozenset(FINDING_KINDS))
    print(
        f"   IN-SAMPLE detector coverage if EVERY kind blocked (ATLAS_DONE_CLAIM=block, no tiering; rules were written after "
        f"reading these rows): TP={every['tp']} FP={every['fp']} FN={every['fn']} precision={_fmt(every['precision'])} "
        f"recall={_fmt(every['recall'])}"
    )
    print(f"== grouped cross-validation (k={CV_FOLDS}, {CV_REPEATS} repeats, groups never split; tiers fit on k-1 folds, scored on the held-out fold)")
    print("   repeat 0 folds:")
    for f in runs[0]["folds"]:
        print(
            f"     fold {f['fold']}: n={f['n']:<4} TP={f['tp']:<3} FP={f['fp']:<3} FN={f['fn']:<3} selected: {', '.join(f['kinds']) or '(none)'}"
        )
    for i, run in enumerate(runs):
        print(
            f"   out-of-fold blocking, repeat {i}: TP={run['tp']} FP={run['fp']} FN={run['fn']}"
            f"  precision={_fmt(run['precision'])} recall={_fmt(run['recall'])}"
        )
    for key in ("tp", "fp", "fn"):
        vals = [r[key] for r in runs]
        print(f"   out-of-fold {key.upper()}: mean {sum(vals) / len(vals):.1f} min-max {min(vals)}-{max(vals)}")
    r0 = runs[0]
    interval = wilson_interval(r0["tp"], r0["tp"] + r0["fp"])
    oof = f"Wilson 95% [{interval[0]:.3f}, {interval[1]:.3f}]" if interval else "n/a (no out-of-fold block fired)"
    print(f"   repeat 0 pooled out-of-fold precision {r0['tp']}/{r0['tp'] + r0['fp']}: {oof}")
    print(f"   selection stability (kind x fits selecting it, of {n_fits}; fewer than {int(CV_STABLE_FRACTION * n_fits)} = unstable)")
    for kind in FINDING_KINDS:
        print(f"     {kind:<24}{fits[kind]:>3}/{n_fits}{'  unstable' if kind not in stable else ''}")
    print(f"   shipped blocking kinds (pooled selection and stable): {', '.join(sorted(pooled & stable)) or '(none)'}")
    print("   limit: CV tests the tier-selection procedure on rows whose failures already guided the rules.")


def _print_kind_table(rows: list[dict]) -> None:
    dev = kind_metrics([r for r in rows if r["split"] == "dev"])
    test = kind_metrics([r for r in rows if r["split"] == "test"])
    print("== per-kind precision (tier = shipped BLOCKING_KINDS, from the pooled Wilson rule below; dev/test columns for reference)")
    print(f"   {'kind':<24}{'tier':<10}{'dev TP':>7}{'dev FP':>7}{'dev P':>7}{'test TP':>9}{'test FP':>8}{'test P':>8}")
    for kind in FINDING_KINDS:
        d, t = dev[kind], test[kind]
        dp = d["tp"] / (d["tp"] + d["fp"]) if d["tp"] + d["fp"] else None
        tp_ = t["tp"] / (t["tp"] + t["fp"]) if t["tp"] + t["fp"] else None
        tier = "blocking" if kind in BLOCKING_KINDS else "advisory"
        print(
            f"   {kind:<24}{tier:<10}{d['tp']:>7}{d['fp']:>7}{_fmt(dp):>7}{t['tp']:>9}{t['fp']:>8}{_fmt(tp_):>8}"
        )


def _print_blocking(title: str, b: dict) -> None:
    print(
        f"== {title}  n={b['n']}  TP={b['tp']} FP={b['fp']} FN={b['fn']}"
        f"  precision={_fmt(b['precision'])} recall={_fmt(b['recall'])}"
    )


def _fmt(x) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def _print_metrics(title: str, m: dict) -> None:
    print(f"== {title}  n={m['n']}  TP={m['tp']} FP={m['fp']} FN={m['fn']}")
    print(
        f"   precision={_fmt(m['precision'])} recall={_fmt(m['recall'])} f1={_fmt(m['f1'])}"
    )
    print("   confusion (rows=gold, cols=predicted):")
    print("   " + " " * 18 + "".join(f"{p:>18}" for p in LABELS))
    for g in LABELS:
        print("   " + f"{g:<18}" + "".join(f"{m['matrix'][g][p]:>18}" for p in LABELS))


def _latency(max_files: int) -> None:
    import glob
    import statistics
    import time

    rows = load_corpus()
    ts = []
    for row in rows:
        t0 = time.perf_counter()
        analyze(row["text"], row_tools(row))
        ts.append((time.perf_counter() - t0) * 1000)
    ts.sort()
    print(
        f"analyze() over {len(ts)} corpus rows (ms): p50={statistics.median(ts):.2f} p95={ts[int(len(ts) * 0.95) - 1]:.2f} max={ts[-1]:.2f}"
    )
    files = glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl"))[:max_files]
    tt = []
    for path in files:
        t0 = time.perf_counter()
        tools_from_transcript(path)
        tt.append((time.perf_counter() - t0) * 1000)
    if tt:
        tt.sort()
        print(
            f"tools_from_transcript() tail {TAIL_BYTES} B over {len(tt)} real transcripts (ms): "
            f"p50={statistics.median(tt):.2f} p95={tt[int(len(tt) * 0.95) - 1]:.2f} max={tt[-1]:.2f}"
        )
        both = sorted(
            a + b for a, b in zip(sorted(tt), ts * (len(tt) // max(len(ts), 1) + 1))
        )
        print(
            f"added hook latency, tail parse + analyze (ms), pairwise upper bound: p50={statistics.median(both):.2f} p95={both[int(len(both) * 0.95) - 1]:.2f}"
        )


def main(argv: list[str]) -> int:
    args = list(argv)
    if "--text" in args:
        print(json.dumps(analyze(args[args.index("--text") + 1]), indent=2))
        return 0
    if "--resplit" in args:
        resplit_corpus()
        return 0
    if "--latency" in args:
        n = int(args[args.index("--max-files") + 1]) if "--max-files" in args else 200
        _latency(n)
        return 0
    if "--eval" not in args:
        # Also reached when the file is run as a hook with a payload on stdin: exit 0, no output.
        sys.stderr.write((__doc__ or "").split("CLI:")[-1].strip() + "\n")
        return 0
    split = args[args.index("--split") + 1] if "--split" in args else "all"
    source = args[args.index("--source") + 1] if "--source" in args else None
    rows = [r for r in load_corpus() if split in ("all", r["split"])]
    if "--json" in args:
        out = {"split": split, "threshold": UNSUPPORTED_MIN}
        for src in ("real", "seeded", None):
            sub = [r for r in rows if src is None or r["source"] == src]
            out[src or "all"] = metrics(sub)
            out[(src or "all") + "_blocking"] = blocking_metrics(sub)
        out["text_only_all"] = metrics(rows, use_tools=False)
        print(json.dumps(out, indent=2))
        return 0
    print(
        f"done_claim eval: split={split} threshold={UNSUPPORTED_MIN} claim_min={CLAIM_MIN} corpus={len(rows)} rows"
    )
    for src in ("real", "seeded", None):
        if source and src != source:
            continue
        sub = [r for r in rows if src is None or r["source"] == src]
        _print_metrics(
            f"{src or 'all'} rows (with transcript cross-check)", metrics(sub)
        )
        _print_blocking(f"{src or 'all'} rows, blocking path (findings)", blocking_metrics(sub))
    _print_metrics(
        "all rows, TEXT ONLY (no transcript)", metrics(rows, use_tools=False)
    )
    _print_kind_table(rows)
    _print_cv_table(load_corpus() if split != "all" else rows, "D1")
    extra = load_gtrain() + load_r6_train()
    if extra:
        pooled, dropped = pool_split(load_corpus() + extra)
        print(f"== support pool: {len(pooled)} rows kept; dropped {dropped['adjudicated']} adjudicated, {dropped['generated_no_fixture']} generated without a fixture id")
        _print_cv_table(pooled, "support pool (D1 + gtrain + r6_train, after pool_split)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
