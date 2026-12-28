"""Finding lifecycle: MINERS registry, mine(), baselines, remeasure and the ledger.

Split out of atlas_doctor.py; behavior unchanged. Names owned by atlas_doctor.py (and any
name tests patch there) are read through `ad` at call time so patches keep working.
"""

import json
import re
import sqlite3
import time

import atlas_db
import doctor_miners
from doctor_entry import ad
from doctor_miners import RECENT_WINDOW_DAYS, WINDOWED_MINERS, mine_colony_adherence, mine_doctor_hook_stale_verdicts, mine_facet_uningested_hardcoded_zero, mine_gate_block_silences_capture, mine_gate_block_spike, mine_inline_dispatch_ratio, mine_low_cache_hit, mine_low_verifier_coverage, mine_memory_capture_silent_drop, mine_recurring_friction, mine_run_eval_root_cause, mine_tool_error_rate


MINERS = {
    "memory_capture_silent_drop": mine_memory_capture_silent_drop,
    "doctor_hook_stale_verdicts": mine_doctor_hook_stale_verdicts,
    "gate_block_silences_capture": mine_gate_block_silences_capture,
    "facet_uningested_hardcoded_zero": mine_facet_uningested_hardcoded_zero,
    "inline_dispatch_ratio_high": mine_inline_dispatch_ratio,
    "verifier_coverage_low": mine_low_verifier_coverage,
    "tool_error_rate_high": mine_tool_error_rate,
    "cache_hit_ratio_low": mine_low_cache_hit,
    "recurring_friction": mine_recurring_friction,
    "gate_block_spike": mine_gate_block_spike,
    "colony_adherence": mine_colony_adherence,
    "run_eval_root_cause": mine_run_eval_root_cause,
}




# Miners look back 14 days; after that long, every row they read postdates the fix.
APPLIED_REOPEN_DAYS = 14




def mine(conn, root=None):
    """Run every registered miner, upsert each finding (fingerprint =
    '<miner>:<key>', so re-running updates rather than duplicates), and
    return {miner_name: finding_count}."""
    root = root or ad.self_manifest()[0]
    counts = {}
    for name, fn in MINERS.items():
        try:
            found = fn(conn, root)
        except Exception as e:
            import atlas_faults

            atlas_faults.record(f"miner:{name}", e)
            counts[name] = f"error: {e}"
            continue
        emitted = set()
        for f in found:
            evidence = dict(f["evidence"])
            evidence["miner"] = name
            evidence["metric_value"] = f["metric_value"]
            fp = f"{name}:{f['key']}"
            emitted.add(fp)
            atlas_db.upsert_finding(
                conn,
                fp,
                dimension=f["dimension"],
                severity=f["severity"],
                title=f["title"],
                detail=f["detail"],
                evidence_json=json.dumps(evidence),
                proposed_action=f["proposed_action"],
                target_path=f["target_path"],
            )
            # A finding that fires again after auto-resolving is live again.
            conn.execute(
                "UPDATE findings SET status='open' WHERE fingerprint=? AND status='resolved'",
                (fp,),
            )
            # An applied fix that still fires once a whole miner window has passed
            # since it landed did not work: reopen it so --list-findings stops
            # reporting a false all-clear. applied_at is kept as history. `verified` says
            # that fix was checked, so it reopens the same way; one with no date is stale.
            conn.execute(
                "UPDATE findings SET status='open' WHERE fingerprint=? AND "
                "((status='applied' AND applied_at < ?) OR "
                "(status='verified' AND MAX(COALESCE(applied_at, 0), COALESCE(decided_at, 0)) < ?))",
                (fp, *[time.time() - APPLIED_REOPEN_DAYS * 86400] * 2),
            )
        # Close only untriaged findings whose key the miner evaluated with
        # enough data and that no longer fire. Miners that do not report
        # `evaluated` are never swept; a user's accepted/rejected/applied/
        # verified verdict is never touched (status must be 'open').
        evaluated = getattr(found, "evaluated", None) or set()
        stale = [f"{name}:{k}" for k in evaluated if f"{name}:{k}" not in emitted]
        if getattr(found, "complete", False):
            stale += [
                r[0]
                for r in conn.execute(
                    "SELECT fingerprint FROM findings WHERE fingerprint LIKE ?",
                    (f"{name}:%",),
                )
                if r[0] not in emitted
            ]
        # 'accepted' counts as untriaged-by-fix too, but never while a fix is live.
        for fp in dict.fromkeys(stale):
            conn.execute(
                "UPDATE findings SET status='resolved', decided_at=? "
                "WHERE fingerprint=? AND status IN ('open','accepted') "
                "AND COALESCE(fix_state,'none') NOT IN "
                "('queued','running','verifying','ready')",
                (time.time(), fp),
            )
        conn.commit()
        counts[name] = len(found)
    return counts




NOT_REPRODUCED = "not_reproduced"


NOT_MEASURED = "not_measured"




def _finding_miner(finding):
    """Miner name recorded on a finding, or the fingerprint prefix."""
    try:
        evidence = json.loads(finding.get("evidence_json") or "{}")
    except (TypeError, ValueError):
        evidence = {}
    return evidence.get("miner") or (finding.get("fingerprint") or "").split(":", 1)[0]




def has_miner(finding):
    return _finding_miner(finding) in MINERS




# (miner, root, window) -> miner result, live only while remeasure() runs.
_MINER_RUNS = None




def _measure(conn, finding, root=None, window=None):
    """(state, value). state: 'measured' (value is the miner's current number,
    whether or not it still fires), 'not_reproduced' (the miner ran clean but
    exposes no current value for this key -- below its min-data/threshold gate),
    or 'unknown' (miner unknown/errored: skip, never guess). `window` is a
    (start, end) epoch pair forced onto windowed miners."""
    try:
        evidence = json.loads(finding.get("evidence_json") or "{}")
    except (TypeError, ValueError):
        return "unknown", None
    fn = MINERS.get(evidence.get("miner"))
    fingerprint = finding.get("fingerprint") or ""
    if not fn or ":" not in fingerprint:
        return "unknown", None
    key = fingerprint.split(":", 1)[1]
    prev = doctor_miners._MEASURE_WINDOW
    doctor_miners._MEASURE_WINDOW = window
    cache_key = (evidence.get("miner"), root, window)
    try:
        # Inside remeasure() every finding of one miner shares a single run (the
        # memory_capture miner reads and scans a source file per call).
        if _MINER_RUNS is not None and cache_key in _MINER_RUNS:
            found = _MINER_RUNS[cache_key]
        else:
            found = fn(conn, root or ad.self_manifest()[0])
            if _MINER_RUNS is not None:
                _MINER_RUNS[cache_key] = found
    except Exception as e:
        import atlas_faults

        atlas_faults.record(f"miner:{evidence.get('miner')}", e)
        return "unknown", None
    finally:
        doctor_miners._MEASURE_WINDOW = prev
    for f in found:
        if f["key"] == key:
            return "measured", f["metric_value"]
    value = (getattr(found, "values", None) or {}).get(key)
    if value is None and getattr(found, "absent_is_zero", False):
        value = 0.0
    if value is not None:
        return "measured", value
    return NOT_REPRODUCED, None




def measure_finding_metric(conn, finding, root=None, window=None):
    """Current headline metric of a finding, or None when it cannot be measured
    now (unknown/errored miner, or the miner no longer reports the key). A
    non-reproduction is NEVER scored 0.0: that read as 'improved'."""
    state, value = ad._measure(conn, finding, root, window)
    return value if state == "measured" else None




# Metrics / miner keys whose improvement direction is upward. Everything else a
# miner emits is a problem count/rate where lower is better.
HIGHER_IS_BETTER_METRICS = {"verifier_coverage", "cache_hit_ratio"}


HIGHER_IS_BETTER_KEYS = {"verifier_coverage_low", "cache_hit_ratio_low"}



# The unit each miner's metric_value is expressed in. A baseline is comparable
# only to a value in the same unit. Improvement notes carry `unit=<name>` for
# every non-raw metric; an unmarked baseline predates units and is "raw"
# (recurring_friction was a raw 14-day count before it became events per 100
# real sessions, so a raw 4 vs a per-100 4.0 is a different quantity).
RAW_UNIT = "raw"


SUPERSEDED = "superseded"


RUN_EVAL_MINER = "run_eval_root_cause"
METRIC_UNITS = {"recurring_friction": "per100_sessions", RUN_EVAL_MINER: "per100_scored"}


_UNIT_RE = re.compile(r"\bunit=(\w+)")




def metric_unit(fingerprint, conn=None, window=None):
    """Unit of the metric behind a finding fingerprint '<miner>:<key>'. A judged
    metric's unit also names its instrument (rubric version and judge model), so a
    change of either is superseded like any other unit change."""
    miner, _, key = (fingerprint or "").partition(":")
    unit = METRIC_UNITS.get(miner, RAW_UNIT)
    if miner != RUN_EVAL_MINER:
        return unit
    rows = _judged_rows(conn, key.split(":")[0], window)
    if not rows:
        return unit
    return f"{unit}_{rows[0]['rubric_version']}_{re.sub(r'\W', '_', rows[0]['judge_model'] or '')}"


def _judged_rows(conn, scorer, window=None):
    """Rows of the instrument the run-eval miner reads in `window` (default: its
    sliding one). Callers without a connection get a read-only one."""
    import atlas_run_eval  # lazy: only judged metrics need the rubrics

    if scorer not in atlas_run_eval.atlas_judge.load_scorers():
        return []
    start, end = window or (time.time() - RECENT_WINDOW_DAYS * 86400, 4e12)
    if conn is not None:
        return atlas_run_eval.current_rows(conn, scorer, start, end)
    try:
        own = atlas_run_eval._open(False)
    except (sqlite3.Error, OSError):
        return []  # no database yet: there is no instrument to name
    try:
        return atlas_run_eval.current_rows(own, scorer, start, end)
    finally:
        own.close()




def baseline_unit(note):
    m = _UNIT_RE.search(note or "")
    return m.group(1) if m else RAW_UNIT




def with_unit(note, unit):
    """`note` tagged with its metric unit (raw stays untagged)."""
    base = _UNIT_RE.sub("", note or "").strip()
    return base if unit == RAW_UNIT else f"{base} unit={unit}".strip()




DEFAULT_MEASURE_AFTER = 5  # runs before a baseline is due; the --after default


# Days each miner's metric_value looks back over. Miners absent here have no time
# window: memory_capture_silent_drop and facet_uningested_hardcoded_zero scan
# source or all rows, doctor_hook_stale_verdicts is an age,
# inline_dispatch_ratio_high and verifier_coverage_low count the last N runs,
# cache_hit_ratio_low pools every session.
METRIC_WINDOW_DAYS = {
    "recurring_friction": atlas_db.IMPROVEMENT_WINDOW_DAYS,
    "tool_error_rate_high": atlas_db.IMPROVEMENT_WINDOW_DAYS,
    "gate_block_silences_capture": RECENT_WINDOW_DAYS,
    "colony_adherence": RECENT_WINDOW_DAYS,
    "run_eval_root_cause": RECENT_WINDOW_DAYS,
    "gate_block_spike": 1,  # the value is the last-24h count
}


def _metric_window(finding, now):
    """(start, end) a metric measured at `now` looks back over, or None."""
    days = METRIC_WINDOW_DAYS.get(_finding_miner(finding))
    return (now - days * 86400, now) if days else None




def supersede_unit_mismatch(conn, imp, finding, value, window=None):
    """If `imp`'s baseline unit differs from the miner's current unit, never
    compare: retire a still-pending row as 'superseded' and record a fresh
    baseline (`value`, in the current unit) linked to the same finding. Rows
    already carrying a real verdict keep it (it was valid in its own unit).
    Returns the new improvement id, or None when units already agree."""
    unit = metric_unit(finding.get("fingerprint"), conn, window)
    if baseline_unit(imp.get("note")) == unit:
        return None
    pending = imp.get("remeasured_at") is None
    if pending:
        atlas_db.set_improvement_remeasure(conn, imp["id"], None, SUPERSEDED)
    window = window or _metric_window(finding, time.time())
    fixed = window and _finding_miner(finding) in WINDOWED_MINERS
    return atlas_db.record_improvement(
        conn,
        imp["run_id"],
        imp.get("dimension"),
        str(value),
        imp.get("target"),
        with_unit(f"re-baselined, supersedes #{imp['id']}", unit),
        finding_id=imp.get("finding_id"),
        metric=imp.get("metric"),
        baseline_value=value,
        target_value=imp.get("target_value"),
        # A NULL source row (never scheduled) would leave the fresh baseline
        # never due; fall back to the CLI's --after default.
        measure_after_runs=imp.get("measure_after_runs") or DEFAULT_MEASURE_AFTER,
        baseline_window_start=window[0] if window else None,
        baseline_window_end=window[1] if window else None,
        measurable_at=2 * window[1] - window[0] if fixed else None,
    )




def _supersede_stale_units(conn, root=None):
    """Re-baseline the latest improvement of every finding whose stored unit no
    longer matches its miner. Returns report rows (id, finding_id, baseline_unit,
    verdict, rebaselined_as, rebaselined_value)."""
    out = []
    for imp in atlas_db._rows(
        conn.execute(
            "SELECT * FROM improvements WHERE finding_id IS NOT NULL AND id IN "
            "(SELECT MAX(id) FROM improvements WHERE finding_id IS NOT NULL "
            "GROUP BY finding_id)"
        )
    ):
        finding = atlas_db.get_finding(conn, imp["finding_id"])
        if finding is None:
            continue
        if baseline_unit(imp.get("note")) == metric_unit(finding.get("fingerprint"), conn):
            continue
        state, value = ad._measure(conn, finding, root=root)
        if state != "measured":
            continue  # nothing comparable to baseline with; leave it
        new_id = supersede_unit_mismatch(conn, imp, finding, value)
        row = atlas_db._rows(
            conn.execute("SELECT * FROM improvements WHERE id=?", (imp["id"],))
        )[0]
        out.append(
            dict(
                row,
                old_unit=baseline_unit(imp.get("note")),
                new_unit=metric_unit(finding.get("fingerprint"), conn),
                rebaselined_as=new_id,
                rebaselined_value=value,
            )
        )
    return out




def remeasure_verdict(baseline, value, higher=False):
    """improved|no_change|regressed|no_baseline. Changes inside a noise band
    (max 0.01, 2% of baseline) are no_change, not float-equality artifacts."""
    if baseline is None:
        return "no_baseline"
    if abs(value - baseline) <= max(0.01, 0.02 * abs(baseline)):
        return "no_change"
    return "improved" if (value > baseline) == bool(higher) else "regressed"




def record_baseline(
    conn, finding_id, metric, target, run_id=0, after=DEFAULT_MEASURE_AFTER,
    note=None, root=None, now=None,
):
    """Record an improvement baseline for a finding. Returns (id, state):
    'baseline' (a measured baseline row, with its before-window stored when the
    metric has one), 'not_measured' (the finding's metric has no miner: the row
    is recorded as not_measured at once, never left pending), or
    (None, 'not_reproducible') when the miner cannot reproduce a value now."""
    now = time.time() if now is None else now
    finding = atlas_db.get_finding(conn, finding_id)
    if finding is None:
        return None, "no_finding"
    if not has_miner(finding):
        imp_id = atlas_db.record_improvement(
            conn, run_id, finding["dimension"], None, str(target), note,
            finding_id=finding_id, metric=metric, target_value=target,
            ts=now, remeasured_at=now, verdict=NOT_MEASURED,
            verdict_reason=f"no miner for {metric}",
        )
        return imp_id, NOT_MEASURED
    win_len = atlas_db.IMPROVEMENT_WINDOW_DAYS * 86400
    window = _metric_window(finding, now)
    fixed = window if _finding_miner(finding) in WINDOWED_MINERS else None
    value = ad.measure_finding_metric(conn, finding, root or ad.self_manifest()[0], fixed)
    if value is None:
        return None, "not_reproducible"
    imp_id = atlas_db.record_improvement(
        conn, run_id, finding["dimension"], str(value), str(target),
        with_unit(note, metric_unit(finding.get("fingerprint"), conn, fixed)),
        finding_id=finding_id, metric=metric, baseline_value=value,
        target_value=target, measure_after_runs=after, ts=now,
        baseline_window_start=window[0] if window else None,
        baseline_window_end=window[1] if window else None,
        measurable_at=now + win_len if fixed else None,
    )
    return imp_id, "baseline"




def remeasure(conn, root=None, now=None):
    """For every improvement due for remeasurement, recompute its metric and
    record improved|no_change|regressed|not_reproduced|no_baseline|not_measured.
    A row with a stored baseline window is measured against the window of the
    same length that starts where the baseline window ended, and only once that
    after-window has fully elapsed (before that it stays pending). Rows without
    a window keep the old rule (measure_after_runs runs elapsed). A finding
    the miner can no longer measure is 'not_reproduced' with a NULL value
    (never a fabricated 0.0); one with no miner at all is 'not_measured'.
    Direction: HIGHER_IS_BETTER_* improve by increasing."""
    global _MINER_RUNS
    now = time.time() if now is None else now
    _MINER_RUNS = {}
    try:
        return _remeasure_pending(conn, root, now)
    finally:
        _MINER_RUNS = None




def _remeasure_pending(conn, root, now):
    updated = _supersede_stale_units(conn, root)
    for imp in atlas_db.pending_remeasures(conn):
        finding = (
            atlas_db.get_finding(conn, imp["finding_id"]) if imp["finding_id"] else None
        )
        if finding is None:
            continue  # nothing to remeasure against
        done = remeasure_one(conn, imp, finding, root, now)
        if done:
            updated.append(done)
    return updated


def _remeasure_judged(conn, imp, finding, root, window, sliding):
    """Checks that come before a judged metric may be compared. None: compare.
    False: stay pending. A row: the instrument changed, so it is superseded."""
    fingerprint = finding.get("fingerprint") or ""
    rows = _judged_rows(conn, fingerprint.split(":")[1], window)
    # too few scored sessions cannot show a fall to zero; more may be scored later
    if len({r["session_id"] for r in rows if r["status"] == "scored"}) < doctor_miners.RUN_EVAL_MIN_SCORED:
        return False
    if baseline_unit(imp.get("note")) == metric_unit(fingerprint, conn, window):
        return None
    state, value = ad._measure(conn, finding, root=root, window=sliding)
    if state != "measured":
        return False
    supersede_unit_mismatch(conn, imp, finding, value, sliding)
    return dict(imp, remeasured_value=None, verdict=SUPERSEDED, verdict_reason=None)


def remeasure_one(conn, imp, finding, root=None, now=None):
    """Measure one improvement row against `finding` and store the verdict, its
    window and reason. The CLI and the dashboard both judge through here.
    Returns the updated row, or None when it is not due or cannot be measured."""
    now = time.time() if now is None else now
    if not has_miner(finding):
        reason = f"no miner for {imp.get('metric') or _finding_miner(finding)}"
        atlas_db.set_improvement_remeasure(
            conn, imp["id"], None, NOT_MEASURED, now, reason=reason
        )
        return dict(imp, remeasured_value=None, verdict=NOT_MEASURED,
                    remeasured_at=now, verdict_reason=reason)
    sliding = _metric_window(finding, now)
    window = None  # forced onto the miner; only WINDOWED_MINERS honor it
    b_start, b_end = imp.get("baseline_window_start"), imp.get("baseline_window_end")
    if (
        b_start is not None
        and b_end is not None
        and _finding_miner(finding) in WINDOWED_MINERS
    ):
        length = b_end - b_start
        if now < (imp.get("measurable_at") or b_end + length):
            return None  # after-window has not fully elapsed: pending
        window = (b_end, b_end + length)
    else:
        runs_since = conn.execute(
            "SELECT COUNT(*) FROM runs WHERE started_at > ?", (imp["ts"],)
        ).fetchone()[0]
        if runs_since < (imp["measure_after_runs"] or 0):
            return None  # not due yet
        if _finding_miner(finding) in WINDOWED_MINERS:
            window = sliding
    if _finding_miner(finding) == RUN_EVAL_MINER:
        superseded = _remeasure_judged(conn, imp, finding, root, window, sliding)
        if superseded is not None:
            return superseded or None
    state, value = ad._measure(conn, finding, root=root, window=window)
    if state == "unknown":
        return None  # leave pending rather than guess
    reason = None
    if state == NOT_REPRODUCED:
        verdict = NOT_REPRODUCED
        reason = (
            f"miner {_finding_miner(finding)} ran but reported no value for this "
            "finding (under its data or threshold gate, or the key is gone)"
        )
    else:
        key = (finding.get("fingerprint") or "").split(":", 1)[-1]
        higher = (imp.get("metric") or "") in HIGHER_IS_BETTER_METRICS or (
            key in HIGHER_IS_BETTER_KEYS
        )
        verdict = remeasure_verdict(imp.get("baseline_value"), value, higher)
        if verdict == "regressed":
            reason = (
                f"{imp.get('metric') or key} went from {imp['baseline_value']:.3g} "
                f"to {value:.3g} ({'higher' if higher else 'lower'} is better)"
            )
    remeasured_at = now
    stored = window or sliding
    atlas_db.set_improvement_remeasure(
        conn, imp["id"], value, verdict, remeasured_at,
        window_start=stored[0] if stored else None,
        window_end=stored[1] if stored else None,
        reason=reason,
    )
    return dict(
        imp, remeasured_value=value, verdict=verdict, remeasured_at=remeasured_at,
        remeasure_window_start=stored[0] if stored else None,
        remeasure_window_end=stored[1] if stored else None,
        verdict_reason=reason,
    )


def _day(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts)) if ts is not None else "?"




def ledger_counts(conn):
    """Verdict counts of the improvement ledger. Rows still waiting on a window
    or run count are `pending`; not_measured is never folded into the others."""
    c = dict(improved=0, regressed=0, no_change=0, unmeasurable=0, not_measured=0, pending=0, other=0)
    for (v,) in conn.execute("SELECT verdict FROM improvements"):
        if v is None:
            c["pending"] += 1
        elif v in c:
            c[v] += 1
        else:
            c["other"] += 1
    return c




def backfill_unmeasurable_reasons(conn):
    """Give every unmeasurable, regressed or not_reproduced row without a reason
    one built from its stored values; only verdict_reason is written, so
    re-running changes nothing. Returns the row count."""
    n = conn.execute(
        "UPDATE improvements SET verdict_reason=CASE WHEN metric IS NULL "
        "THEN 'legacy row: no metric recorded' ELSE 'no baseline value recorded' END "
        "WHERE verdict='unmeasurable' AND COALESCE(verdict_reason,'')=''"
    ).rowcount
    rows = atlas_db._rows(
        conn.execute(
            "SELECT i.*, f.fingerprint FROM improvements i LEFT JOIN findings f "
            "ON f.id=i.finding_id WHERE i.verdict IN ('regressed','not_reproduced') "
            "AND COALESCE(i.verdict_reason,'')=''"
        )
    )
    for r in rows:
        conn.execute(
            "UPDATE improvements SET verdict_reason=? WHERE id=?",
            (_stored_reason(r), r["id"]),
        )
    conn.commit()
    return n + len(rows)


def _stored_reason(r):
    """Reason for a judged row that stored none, from the row's own values."""
    def num(v):
        return f"{v:.3g}" if isinstance(v, float) else "none" if v is None else str(v)

    b0, b1 = r.get("baseline_window_start"), r.get("baseline_window_end")
    a0, a1 = r.get("remeasure_window_start"), r.get("remeasure_window_end")
    windows = (
        "windows not recorded (pre-2026-12-14)"
        if b0 is None and a0 is None
        else f"before {_day(b0)}..{_day(b1)}, after {_day(a0)}..{_day(a1)}"
    )
    if r["verdict"] == NOT_REPRODUCED:
        return (
            f"miner reported no value on remeasure; baseline "
            f"{num(r.get('baseline_value'))}; {windows}"
        )
    higher = (r.get("metric") or "") in HIGHER_IS_BETTER_METRICS or (
        (r.get("fingerprint") or "").split(":", 1)[-1] in HIGHER_IS_BETTER_KEYS
    )
    return (
        f"remeasured {num(r.get('remeasured_value'))} vs baseline "
        f"{num(r.get('baseline_value'))}, target {'higher' if higher else 'lower'}; {windows}"
    )


def format_ledger(conn):
    """Summary line, unmeasurable rows counted by reason, plus, per regressed
    row, the metric, both windows and both values so a reader can check the
    verdict."""
    c = ledger_counts(conn)
    lines = [
        f"ledger: improved {c['improved']} / regressed {c['regressed']} / "
        f"no change {c['no_change']} / unmeasurable {c['unmeasurable']} / "
        f"not-measured {c['not_measured']} (pending {c['pending']})"
    ]
    for reason, n in conn.execute(
        "SELECT COALESCE(NULLIF(verdict_reason,''),'no reason stored'), COUNT(*) "
        "FROM improvements WHERE verdict='unmeasurable' GROUP BY 1 ORDER BY 2 DESC, 1"
    ):
        lines.append(f"  unmeasurable {n}: {reason}")
    for r in atlas_db._rows(
        conn.execute("SELECT * FROM improvements WHERE verdict='regressed' ORDER BY id")
    ):
        def win(a, b):
            return f"{_day(a)}..{_day(b)}" if a is not None else "sliding (not stored)"

        def num(v):
            # raw floats read as 0.35454545454545455; 3 significant digits is enough to check a verdict
            return f"{v:.3g}" if isinstance(v, float) else v

        lines.append(
            f"  regressed #{r['id']} {r.get('metric')}: "
            f"before {win(r.get('baseline_window_start'), r.get('baseline_window_end'))} "
            f"= {num(r.get('baseline_value'))}; "
            f"after {win(r.get('remeasure_window_start'), r.get('remeasure_window_end'))} "
            f"= {num(r.get('remeasured_value'))}"
        )
    return "\n".join(lines)
