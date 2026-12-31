"""Telemetry miners: one function per finding kind, plus the measurement window they share.

Split out of atlas_doctor.py; behavior unchanged. Names owned by atlas_doctor.py (and any
name tests patch there) are read through `ad` at call time so patches keep working.
"""

import os
import json
import re
import time

import atlas_db
import atlas_loop


# --- self-improvement: finding miners (PHASE 2 of the /atlas-doctor skill) ----
# One function per miner, registered in MINERS. Each miner(conn, root) returns
# a list of _finding() dicts. To add a new class of defect detection: write a
# miner function, register it in MINERS -- nothing else needs to change; mine()
# fingerprints/upserts/dedupes generically for every entry in the registry.


def _finding(
    dimension,
    severity,
    title,
    detail,
    proposed_action,
    target_path,
    key,
    metric_value,
    **evidence,
):
    """One miner-produced finding, pre-fingerprint. `key` is the part of the
    fingerprint unique within this miner (e.g. a tool name, a category, or a
    fixed literal for a miner that only ever emits one instance). `metric_value`
    is the headline number remeasure() recomputes later to judge improved/
    no_change/regressed -- always a plain float/int, never a formatted string."""
    return {
        "dimension": dimension,
        "severity": severity,
        "title": title,
        "detail": detail,
        "proposed_action": proposed_action,
        "target_path": target_path,
        "key": key,
        "metric_value": metric_value,
        "evidence": evidence,
    }




def mine_memory_capture_silent_drop(conn, root):
    """Static check: memory_capture.py's write path checks atlas_memory.add()'s
    {"success": False} case (raised when MEMORY.md/PROJECT.md is at its char
    cap) but has no `else` branch -- a fact that cannot fit is silently
    dropped instead of surfacing anywhere (not even a friction_event)."""
    path = os.path.join(root, "hooks", "memory_capture.py")
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return []
    checks = len(re.findall(r'if result\.get\("success"\):', src))
    handled = len(
        # body lines start with non-blank after indent (`[ \t]+\S`), so repeats cannot overlap
        re.findall(
            r'if result\.get\("success"\):(?:\n[ \t]+\S.*|\n[ \t]*(?=\n))*?\n[ \t]*else:',
            src,
        )
    )
    missing = checks - handled
    if missing <= 0:
        return []
    return [
        _finding(
            dimension="reliability",
            severity="MED",
            title="memory_capture drops facts silently when MEMORY.md/PROJECT.md is at cap",
            detail=(
                f"{missing} call site(s) in hooks/memory_capture.py check "
                'atlas_memory.add()\'s result.get("success") but have no else '
                "branch -- when the char cap (atlas_memory.DEFAULT_MEMORY_LIMIT) "
                "is hit, the fact is discarded with no record anywhere."
            ),
            proposed_action=(
                "Add an else branch at each call site that records the drop via "
                'atlas_db.record_friction(conn, session_id, "memory_capture_dropped", '
                "snippet=fact[:80]) so a capped memory is an observable signal, not "
                "a silent loss."
            ),
            target_path="plugins/atlas/hooks/memory_capture.py",
            key="silent_drop",
            metric_value=missing,
        )
    ]




def mine_doctor_hook_stale_verdicts(conn, root, stale_days=7.0):
    """DB check: asset_verdicts should get a fresh row every SessionStart now
    that record_hook_verdict() runs there. Flags a stale table (no verdict in
    `stale_days`) the same way the pre-fix table went 27 days quiet."""
    row = conn.execute("SELECT MAX(ts) FROM asset_verdicts").fetchone()
    max_ts = row[0] if row else None
    age_days = (time.time() - max_ts) / 86400.0 if max_ts else None
    if age_days is not None and age_days <= stale_days:
        return []
    return [
        _finding(
            dimension="observability",
            severity="LOW",
            title="asset_verdicts table is stale",
            detail=(
                "No asset_verdicts row in over "
                f"{stale_days:.0f} days (age: {age_days!r})."
                " The --hook SessionStart path is the only writer that runs "
                "every session; if it stops writing, this table goes quiet again."
            ),
            proposed_action=(
                "Confirm atlas_doctor.py's --hook branch still calls "
                "record_hook_verdict() every SessionStart (fixed in this run; "
                "verify it stays wired after future edits to main())."
            ),
            target_path="plugins/atlas/scripts/atlas_doctor.py",
            key="stale_verdicts",
            metric_value=age_days if age_days is not None else 999999.0,
        )
    ]




def mine_gate_block_silences_capture(conn, root):
    """DB check: RECENT sessions with an ingested transcript (session_logs)
    but no facets row at all. The historical all-time backlog can never
    clear (sessions ingested before chronicle_facet existed will never grow
    a facet row), so only sessions from the last
    RECENT_WINDOW_DAYS count: a live capture hole keeps this fresh,
    while old backlog stops reading as a permanent regression. The
    historical root cause (stop_hook_active starving capture hooks) was
    fixed by the kind="capture" carve-out in atlas_hook_guard.should_run;
    a fresh nonzero means chronicle_facet is not running for those Stops
    (plugin absent, ATLAS_CHRONICLE off, or the circuit breaker)."""
    window = f"-{RECENT_WINDOW_DAYS} days"
    tmp_sql, tmp_args = atlas_db.lab_sessions_sql()
    # Not capture holes: transcripts under the OS temp dir (test fixtures) and
    # sessions with no user prompt (omp bridge copies, subagent and empty
    # transcripts; 452 of the 489 missing rows in 14 days). chronicle_facet
    # chronicles sessions a human drove.
    n = conn.execute(
        "SELECT COUNT(*) FROM session_logs "
        "WHERE session_id NOT IN (SELECT session_id FROM facets) "
        f"AND session_id NOT IN ({tmp_sql}) "
        "AND COALESCE(user_prompt_count,0) > 0 "
        "AND started_at > strftime('%s','now', ?)",
        (*tmp_args, window),
    ).fetchone()[0]
    if n <= 0:
        return []
    return [
        _finding(
            dimension="observability",
            severity="MED",
            title="recent sessions with no facet row despite an ingested transcript",
            detail=(
                f"{n} session(s) started within the last "
                f"{RECENT_WINDOW_DAYS} days have an ingested "
                "transcript but no matching facets row. Capture hooks are no "
                "longer silenced on blocked Stops (kind='capture' carve-out "
                "in atlas_hook_guard.should_run), so a fresh nonzero means "
                "chronicle_facet never ran for those sessions."
            ),
            proposed_action=(
                "Check whether chronicle_facet.py is wired for the agent(s) "
                "producing those sessions and that ATLAS_CHRONICLE is not "
                "off / the circuit breaker is not tripped."
            ),
            target_path="plugins/atlas/hooks/chronicle_facet.py",
            key="gate_silences_capture",
            metric_value=n,
        )
    ]




def mine_facet_uningested_hardcoded_zero(conn, root):
    """DB check: legacy facets rows written before chronicle_facet.py NULL'd
    its deterministic columns for un-ingested sessions -- message_count NULL
    (never ingested) but one of the dependent counts still reads a fabricated
    0 rather than NULL. dispatch_count is not one: it comes from the
    dispatches table, so 0 is a real value (NULL means no run)."""
    n = conn.execute(
        "SELECT COUNT(*) FROM facets WHERE message_count IS NULL AND ("
        "edit_count=0 OR read_count=0 OR correction_count=0 OR "
        "gate_block_count=0)"
    ).fetchone()[0]
    if n <= 0:
        return []
    return [
        _finding(
            dimension="data quality",
            severity="LOW",
            title="facets rows carry fabricated 0s instead of NULL for un-ingested sessions",
            detail=(
                f"{n} facets row(s) have message_count IS NULL (never ingested) "
                "but a dependent column still reads 0 rather than NULL -- data "
                "written before chronicle_facet.py's NULL-for-un-ingested fix."
            ),
            proposed_action=(
                "One-time backfill: UPDATE facets SET edit_count=NULL, "
                "read_count=NULL, correction_count=NULL, "
                "gate_block_count=NULL WHERE message_count IS NULL. New rows are "
                "already correct as of chronicle_facet.py's ingested-flag fix."
            ),
            target_path="plugins/atlas/hooks/chronicle_facet.py",
            key="uningested_hardcoded_zero",
            metric_value=n,
        )
    ]




def mine_inline_dispatch_ratio(conn, root, threshold=5.0, limit=50):
    """Behavioral check: average inline_ops/dispatches ratio across recent
    orchestrator runs. High = the dispatch discipline is being bypassed
    ("too small to delegate") rather than fanning out to subagents. ATLAS_MODE=team only: in the main loop a
    high ratio is the design."""
    if not atlas_loop.team_mode():
        return []
    rows = conn.execute(
        "SELECT m.inline_ops, m.dispatches FROM metrics m "
        "JOIN runs r ON r.id = m.run_id "
        "WHERE COALESCE(r.kind,'orchestrator')='orchestrator' AND m.dispatches>0 "
        "ORDER BY r.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    # NULL inline_ops (rows written before the column was derived) are not zero
    ratios = [io / d for io, d in rows if d and io is not None]
    if not ratios:
        return []
    avg_ratio = sum(ratios) / len(ratios)
    if avg_ratio <= threshold:
        out = MinerResult()
        out.values["inline_dispatch_ratio"] = avg_ratio
        return out
    return [
        _finding(
            dimension="orchestration discipline",
            severity="MED",
            title="high inline-op-to-dispatch ratio across recent runs",
            detail=(
                f"Average inline_ops/dispatches over the last {len(ratios)} "
                f"orchestrator run(s) is {avg_ratio:.1f} (threshold {threshold})."
            ),
            proposed_action=(
                "Tighten the dispatch-tripwire threshold or the operating "
                "contract's dispatch rule so more work routes to subagents "
                "instead of running inline in the orchestrator's own context."
            ),
            target_path="plugins/atlas/hooks/dispatch_tripwire.py",
            key="inline_dispatch_ratio",
            metric_value=avg_ratio,
        )
    ]




def mine_low_verifier_coverage(conn, root, threshold=0.7, limit=50):
    """Behavioral check: average verifier_coverage across recent orchestrator
    runs. Below threshold means changes are shipping without an independent
    verifier checking them (engine law 5)."""
    # Pooled over the last `limit` orchestrator runs by the one coverage function
    # (generalists excluded; runs with no implementer dispatch add nothing).
    avg = atlas_db.verifier_coverage(
        conn,
        "SELECT id FROM runs WHERE COALESCE(kind,'orchestrator')='orchestrator' "
        "ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    if avg is None or avg >= threshold:
        out = MinerResult()
        # Runs without one implementer dispatch leave nothing unverified, so an old finding closes.
        if avg is not None or conn.execute(
            "SELECT 1 FROM runs WHERE COALESCE(kind,'orchestrator')='orchestrator' LIMIT 1"
        ).fetchone():
            out.evaluated.add("verifier_coverage_low")
        if avg is not None:
            out.values["verifier_coverage_low"] = avg
        return out
    return [
        _finding(
            dimension="verification discipline",
            severity="HIGH",
            title="low average verifier coverage across recent runs",
            detail=(
                f"Verifier coverage over the last {limit} "
                f"orchestrator run(s) is {avg:.2f} (threshold {threshold}), "
                "counting each verifier dispatch or verified finding."
            ),
            proposed_action=(
                "Audit recent shipping-agent dispatches lacking a paired "
                "verifier dispatch or verified finding; tighten the completion gate's "
                "unpaired_implementer_dispatches check if it is not already "
                "blocking on this."
            ),
            target_path="plugins/atlas/hooks/completion_gate.py",
            key="verifier_coverage_low",
            metric_value=avg,
        )
    ]




_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")




class _FindingList(list):
    """A miner's findings plus `evaluated`: keys it judged with enough data.
    mine() auto-resolves open findings whose key was evaluated but no longer fires."""

    def __init__(self, *a):
        super().__init__(*a)
        self.evaluated = set()
        self.values = {}
        # True: the miner judged its whole population, so any untriaged
        # finding of this miner it no longer emits (renamed/dropped keys) is stale.
        self.complete = False




def _norm_tool_target(target):
    """'lean_ctx.ctx_patch' -> 'lean-ctx.ctx_patch': the server part of an MCP
    target is spelled both ways depending on harness; they are one tool."""
    server, dot, tool = (target or "?").partition(".")
    return server.lower().replace("_", "-") + dot + tool




# Sample floor: a rate over a handful of calls from one session is noise, not a
# tool defect (3/7 explorer calls from one session while the fleet ran 37/742).
TOOL_ERROR_MIN_CALLS = 20  # executed (non-denied) calls


TOOL_ERROR_MIN_ERROR_SESSIONS = 2  # distinct sessions contributing real errors




def mine_tool_error_rate(
    conn,
    root,
    threshold=0.2,
    min_calls=TOOL_ERROR_MIN_CALLS,
    window_days=None,
    min_error_sessions=TOOL_ERROR_MIN_ERROR_SESSIONS,
):
    """Behavioral check: per-tool error rate from the tool_calls mirror. One
    finding per tool crossing the threshold, so each can be triaged (and
    remeasured) independently.

    TOOL_ERROR_THRESHOLD_OVERRIDES carves out tools whose counted "errors"
    are largely expected control flow rather than defects: Write's
    read-before-edit gate rejecting a blind write, ctx_patch's stale-anchor
    CONFLICT that routes the caller through a re-read, and WebFetch's
    site-side failures. Their threshold is raised so normal re-reading flow
    does not pollute the findings list; a genuine defect on these tools can
    still surface by exceeding the higher bar."""
    overrides = {
        "Write": 0.35,
        "lean-ctx.ctx_patch": 0.55,
        "WebFetch": 0.60,
    }
    out = _FindingList()
    out.complete = True
    # Collapse spelling variants (lean_ctx vs lean-ctx) and drop connector
    # tools named by a bare UUID: the id carries no readable name to act on.
    agg = {}
    # Recent window, test sessions excluded: an all-time rate barely moves when a
    # tool is fixed, so improvement was unmeasurable (and tmp sessions skewed it).
    since, until = _window_bounds(window_days)
    # The user's own failing code, calls that recovered (claude-mem falling back
    # when Chroma is down) and MCP server outages are not defects of the tool.
    tmp_sql, tmp_args = atlas_db.lab_sessions_sql()
    excluded = {}
    err_sessions = {}
    for kind, tgt, tool, snip, sid, n in conn.execute(
        "SELECT kind, target, tool_name, error_snippet, session_id, COUNT(*) FROM tool_calls "
        "WHERE COALESCE(is_error,0)=1 AND COALESCE(denied,0)=0 AND ts >= ? AND ts < ? "
        f"AND COALESCE(session_id,'') NOT IN ({tmp_sql}) GROUP BY 1,2,3,4,5",
        (since, until, *tmp_args),
    ):
        cls = atlas_db.classify_error(tool, snip, False)
        key = (kind, _norm_tool_target(tgt))
        if (
            atlas_db.is_recovered_error(snip)
            or cls == "user_code"
            or (cls in ("environment", "model_misuse") and kind == "mcp")
        ):
            excluded[key] = excluded.get(key, 0) + n
        else:
            err_sessions.setdefault(key, set()).add(sid)
    for r in atlas_db.tool_usage(conn, since=since, until=until, exclude_tmp=True):
        target = _norm_tool_target(r.get("target"))
        if r.get("kind") == "mcp" and _UUID_RE.match(target.split(".", 1)[0]):
            continue
        a = agg.setdefault(
            (r.get("kind"), target),
            {"calls": 0, "denied": 0, "errors": 0, "raw": []},
        )
        a["calls"] += r.get("calls") or 0
        a["denied"] += r.get("denied") or 0
        a["errors"] += r.get("real_errors") or 0
        a["raw"].append(r.get("target"))
    for (kind, target), a in agg.items():
        # Gate denials (denied=1) are atlas's own redirects (e.g. the lean-ctx
        # Grep/Glob block), not tool failures: the call never ran. They are
        # removed from BOTH the error numerator and the call population, so the
        # gate's own volume can neither inflate the rate nor dilute a genuinely
        # failing tool's rate. A tool that was only ever blocked is skipped.
        denied = a["denied"]
        errors = max(a["errors"] - excluded.get((kind, target), 0), 0)
        calls = a["calls"] - denied
        if (
            calls < min_calls
            or len(err_sessions.get((kind, target), ())) < min_error_sessions
        ):
            continue
        rate = errors / calls
        out.values[f"{kind}:{target}"] = rate
        tool_threshold = overrides.get(target, threshold)
        # Evaluated with enough data: mine() resolves an open finding for this
        # key when the rate is back under threshold.
        out.evaluated.add(f"{kind}:{target}")
        if rate <= tool_threshold:
            continue
        snippets = []
        for raw in a["raw"]:
            snippets += atlas_db.top_error_snippets(conn, kind, raw, since=since, until=until)
        snippets = sorted(snippets, key=lambda s: -s["count"])[:3]
        detail = (
            f"{errors}/{calls} executed calls to {target} errored "
            f"({rate:.0%}, threshold {tool_threshold:.0%}; {denied} gate-denied "
            "calls excluded)."
        )
        if snippets:
            detail += " Top errors: " + "; ".join(
                f"{s['count']}x {s['snippet'][:120]}" for s in snippets
            )
        out.append(
            _finding(
                dimension="tool reliability",
                severity="MED",
                title=f"high error rate on {kind}:{target}",
                detail=detail,
                proposed_action=(
                    f"Investigate recurring failures calling {target}; check "
                    "for a wrong argument shape, a missing precondition check, "
                    "or a wrapper that should retry/back off."
                ),
                target_path=target,
                key=f"{kind}:{target}",
                metric_value=rate,
                calls=calls,
                errors=errors,
                denied=denied,
                top_errors=snippets,
            )
        )
    return out




CACHE_HIT_MIN = 0.5


# Guard so a thin DB (a handful of sessions, or a codex-only history that
# undercounts cache reads) cannot fire the miner on noise.
CACHE_HIT_MIN_TOKENS = 100_000




def mine_low_cache_hit(conn, root):
    """Behavioral check: the context-protection layer must actually help.
    atlas_db.context_tool_health() computes the session cache-read share, but
    nothing in the doctor's report path surfaced it -- the ratio lived only in
    the manual audit lens. A low cache_hit_ratio on a non-trivial token base
    means the trio (claude-mem/context-mode/ponytail) is configured but the
    cache is not being hit; surface it as a remeasurable finding (the ratio is
    the baseline the self-telemetry lens already prescribes)."""
    health = atlas_db.context_tool_health(conn)
    denom = (health["cache_read_tokens"] or 0) + (health["fresh_input_tokens"] or 0)
    if denom < CACHE_HIT_MIN_TOKENS:
        return []
    ratio = health["cache_hit_ratio"]
    if ratio >= CACHE_HIT_MIN:
        out = MinerResult()
        out.values["cache_hit_ratio_low"] = ratio
        return out
    return [
        _finding(
            dimension="context efficiency",
            severity="MED",
            title=f"cache hit ratio {ratio:.0%} below {CACHE_HIT_MIN:.0%}",
            detail=(
                f"cache_read_tokens={health['cache_read_tokens']} vs "
                f"fresh_input_tokens={health['fresh_input_tokens']} "
                f"(cache_hit_ratio={ratio}). Low cache-read share means the "
                "context-protection layer is not actually helping."
            ),
            proposed_action=(
                "Check whether claude-mem/context-mode/ponytail calls are "
                "actually being issued (context_tool_health.context_tools); "
                "if they are absent, the protection is configured but unused - "
                "propose a CLAUDE.md nudge or a hook with this ratio as the "
                "baseline."
            ),
            target_path="plugins/atlas/scripts/atlas_db.py",
            key="cache_hit_ratio_low",
            metric_value=ratio,
            cache_read_tokens=health["cache_read_tokens"],
            fresh_input_tokens=health["fresh_input_tokens"],
        )
    ]




def gate_block_spike(conn, now=None):
    """Read-only: gate_block friction in the last 24h vs the prior daily mean.
    One spike rule, shared with mine_gate_block_spike: more than GATE_SPIKE_RATIO (1.5x)
    the GATE_SPIKE_HISTORY_DAYS (14-day) daily mean AND at least GATE_SPIKE_MIN_COUNT
    (5) rows. Printed by --mine only; never part of mine() findings or counts. SELECTs only."""
    # ponytail: one 24h window for gate_block only, no per-category windows
    # or auto-tuning; add them if a second category needs it
    now = time.time() if now is None else now
    tmp_sql, tmp_args = atlas_db.lab_sessions_sql()

    def count(lo, hi):
        return conn.execute(
            "SELECT COUNT(*) FROM friction_events WHERE category='gate_block' "
            f"AND ts > ? AND ts <= ? AND COALESCE(session_id,'') NOT IN ({tmp_sql})",
            (lo, hi, *tmp_args),
        ).fetchone()[0]

    last = count(now - 86400, now)
    days = GATE_SPIKE_HISTORY_DAYS
    mean = count(now - (days + 1) * 86400, now - 86400) / float(days)
    return {
        "last_24h": last,
        "prior_daily_mean": mean,
        "spike": last >= GATE_SPIKE_MIN_COUNT and last > GATE_SPIKE_RATIO * mean,
    }




def mine_recurring_friction(conn, root, min_count=3):
    """Behavioral check: friction_events categories (user_correction,
    assumption_admission, error_report, ...) recurring often enough to be a
    pattern rather than a one-off.

    Windowed to RECENT_WINDOW_DAYS on purpose. A lifetime count can only grow,
    so an improvement baseline taken from it can never be met however well the
    underlying behavior improves - the same defect the missing-facets miner
    had. Recent recurrence is the actionable signal; history stays in the DB.
    """
    w_start, w_end = _window_bounds()
    tmp_sql, tmp_args = atlas_db.lab_sessions_sql()
    rows = conn.execute(
        "SELECT category, COUNT(*) AS n FROM friction_events "
        "WHERE ts >= ? AND ts < ? "
        f"AND COALESCE(session_id,'') NOT IN ({tmp_sql}) "
        "GROUP BY category ORDER BY n DESC",
        (w_start, w_end, *tmp_args),
    ).fetchall()
    # Raw sliding-window counts track activity volume, not behaviour (a burst of
    # sessions inflated one 55 -> 97). Metric = events per 100 user-driven
    # sessions (subagent/bridge transcripts have no user prompt and are not
    # the sessions these gates fire in).
    sessions = conn.execute(
        "SELECT COUNT(*) FROM session_logs WHERE started_at >= ? AND started_at < ? "
        f"AND session_id NOT IN ({tmp_sql}) AND COALESCE(user_prompt_count,0) > 0",
        (w_start, w_end, *tmp_args),
    ).fetchone()[0]

    def per100(n):
        return n * 100.0 / max(sessions, 1)

    out = MinerResult()
    out.absent_is_zero = True  # a category with no rows in the window IS 0
    out.values = {c: per100(n) for c, n in rows}
    for category, n in rows:
        if n < min_count:
            continue
        out.append(
            _finding(
                dimension="behavioral friction",
                severity="MED" if n >= min_count * 2 else "LOW",
                title=f"recurring {category} friction ({n}x in {RECENT_WINDOW_DAYS}d)",
                detail=(
                    f"{n} friction_events row(s) categorized '{category}' in the "
                    f"last {RECENT_WINDOW_DAYS} days ({per100(n):.1f} per 100 sessions)."
                ),
                proposed_action=(
                    f"Read the recent snippets for category='{category}' "
                    "(atlas_db.signal_rollup or friction_events directly) and "
                    "turn the recurring pattern into a CLAUDE.md rule, a hook "
                    "guard, or a skill fix -- whichever closes the gap."
                ),
                target_path="CLAUDE.md",
                key=category,
                metric_value=per100(n),
                count=n,
                sessions=sessions,
            )
        )
    return out




# Gate blocks: completion-gate and dispatch-tripwire friction categories.
GATE_SPIKE_RATIO = 1.5  # last-24h count must exceed this x the 14-day daily average


GATE_SPIKE_MIN_COUNT = 5  # ...and reach this many blocks, so a quiet gate is not noise


GATE_SPIKE_HISTORY_DAYS = 14




def mine_gate_block_spike(
    conn, root, ratio=GATE_SPIKE_RATIO, min_count=GATE_SPIKE_MIN_COUNT
):
    """ALERT ONLY. A gate (friction category gate_block, gate_block_loop or
    dispatch_denied:<code>) whose blocks in the last 24 h exceed `ratio` x its
    daily average over the preceding 14 days (and reach `min_count`) gets a
    finding whose proposed action is human review. This miner reads
    friction_events and writes nothing else: it never edits gate config."""
    tmp_sql, tmp_args = atlas_db.lab_sessions_sql()
    rows = conn.execute(
        "SELECT category, "
        "SUM(ts > strftime('%s','now','-1 day')) AS recent, "
        "SUM(ts <= strftime('%s','now','-1 day')) AS history "
        "FROM friction_events "
        "WHERE (category IN ('gate_block','gate_block_loop') "
        "OR category LIKE 'dispatch_denied:%') "
        "AND ts > strftime('%s','now', ?) "
        f"AND COALESCE(session_id,'') NOT IN ({tmp_sql}) "
        "GROUP BY category",
        (f"-{GATE_SPIKE_HISTORY_DAYS + 1} days", *tmp_args),
    ).fetchall()
    out = MinerResult()
    out.absent_is_zero = True
    for category, recent, history in rows:
        recent, history = recent or 0, history or 0
        avg = history / float(GATE_SPIKE_HISTORY_DAYS)
        out.evaluated.add(category)
        out.values[category] = recent
        if recent < min_count or recent <= ratio * avg:
            continue
        out.append(
            _finding(
                dimension="gate friction",
                severity="MED",
                title=f"{category} blocks spiked ({recent} in 24h vs {avg:.1f}/day avg)",
                detail=(
                    f"{recent} '{category}' friction row(s) in the last 24 hours "
                    f"against a {GATE_SPIKE_HISTORY_DAYS}-day daily average of "
                    f"{avg:.1f} (threshold {ratio}x, minimum {min_count}). "
                    "Alert only: no gate configuration was changed."
                ),
                proposed_action="human review",
                target_path="plugins/atlas/hooks",
                key=category,
                metric_value=recent,
                recent_24h=recent,
                daily_average=round(avg, 2),
            )
        )
    return out





# --- colony adherence (lean-ctx/context-mode usage + dispatch discipline) ---
# Thresholds: native_reader_share is measured where LOWER is better (the
# lean-ctx/CLAUDE.md contract wants native Grep/Glob/Read/Bash routed through
# ctx_*), delegation_rate where HIGHER is better. A finding uses a single
# remeasure-friendly metric_value, so it emits violation DEPTH (share over the
# cap plus the delegation deficit), which is always lower-is-better.
COLONY_NATIVE_SHARE_MAX = 0.5  # fire when the native reader share exceeds this


COLONY_DELEGATION_MIN = 0.8  # fire when the delegation rate is below this


# below COLONY_MIN_SESSIONS in the window the miner is silent: "not known to
# be broken" must not read as "fixed".
COLONY_MIN_SESSIONS = 5


# session_ingest.summarize_input() caps input_summary at 500 chars, so a
# capped summary can hide the `name` argument of a dispatch.
COLONY_INPUT_SUMMARY_CAP = 500



_COLONY_EDIT_TOOLS = {
    "Edit",
    "Write",
    "MultiEdit",
    "NotebookEdit",
    "edit",
    "write",
}


_COLONY_DISPATCH_TOOLS = {"Agent", "Task", "task"}


_COLONY_NATIVE_READERS = {
    "claude-code": ("Read", "Grep", "Glob", "Bash"),
    "omp": ("read", "grep", "glob", "bash"),
}


# Named-dispatch contract for omp/colony agents: the task tool takes `name`.
_COLONY_NAME_RE = re.compile(
    r"""(?:"name"\s*:\s*["']?([^"'\n]{1,128})["']?|[\s:]name\s*[=:]\s*["']?"""
    r"""([A-Za-z0-9_.\-]{2,64})["']?)"""
)


_COLONY_NAMES_RE = re.compile(r'"names":\s*"\[(.*?)\]"')



# Internal/URI-ish targets are tool plumbing, not repo edits; a write to
# agent://... or xd://mcp__... never counts toward the delegation denominator.
_COLONY_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:(?://|\\\\|_)")




_UUIDV7_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$"
)




def _colony_classify_harness(session_names, session_id=None):
    """claude-code vs omp from EACH SESSION's tool-name casing (the one
    property both telemetry paths preserve). Claude Code names its bare
    builtins Capitalized (Bash, Read, Agent, ToolSearch); omp names the same
    tools lowercase (bash, read, task, write) and records ctx_* builtins
    lowercase. MCP tool names are always lowercase on both sides
    (mcp__lean-ctx__ctx_search), so mcp__ rows carry no casing evidence and
    are ignored for classification, as are sessions whose window rows are all
    mcp rows (None). Sessions mixing evidence skew claude-code only if they
    show a Capitalized bare name (omp never emits one). Note: codex sessions
    also use lowercase names and are measured inside the omp class; they read
    through the same enforcement surfaces.

    A UUIDv7 session id (third group starts with 7) is omp's id scheme (Claude
    Code mints v4), so it decides first: omp sessions that log Capitalized
    Read/Bash were being counted as claude-code (533 of 580 in 14 days).

    Returns 'claude-code', 'omp', or None (unclassifiable)."""
    names = [n for n in session_names if n and not n.startswith("mcp__")]
    if names and _UUIDV7_RE.match(session_id or ""):
        return "omp"
    if any(n[:1].isupper() for n in names):
        return "claude-code"
    if names:
        return "omp"
    return None




def _colony_is_doc_path(path):
    """docs/ and .atlas/ targets are the orchestrator's own closeout writes
    (same carve-out as atlas_db.unsanctioned_inline_ops_since_last_dispatch:
    LIKE 'docs/%' OR '%/docs/%' OR '.atlas/%' OR '%/.atlas/%')."""
    if not path:
        return False
    p = path.replace("\\", "/")
    return p.startswith(("docs/", ".atlas/")) or "/docs/" in p or "/.atlas/" in p




def _colony_recover_path(tool_name, summary):
    """Pull a file path out of a (possibly truncated) input_summary.

    Claude Code Edit/Write carry file_path; omp write carries a bare `path`
    key; omp edit embeds the target in the patch header `[path#ANCHOR]`. None
    means the row shows no filesystem target at all (internal-URI callers
    return the URI instead, so _is_colony_repo_edit can reject it)."""
    if not summary:
        return None
    m = re.search(r'"file_path"\s*:\s*"([^"\n]+)"', summary)
    if m:
        return m.group(1)
    m = re.search(r'\{"path"\s*:\s*"([^"\n]+)"', summary)
    if m:
        return m.group(1)
    m = re.search(r"\[([^\[\]\n]+?)#[A-Za-z0-9]+\]", summary)
    if m:
        return m.group(1)
    return None




def _colony_is_repo_edit(tool_name, summary):
    """Is this edit/write row a non-docs REPO edit? Unknown-path rows count
    as edits (the same unknown-path-is-work rule the tripwire uses); writes
    to URIs (agent://, xd://...) and docs/.atlas/ targets do not."""
    if summary is None:
        return False  # only reachable with adversarial seeds; not an edit
    path = _colony_recover_path(tool_name, summary)
    if path is not None and _COLONY_URI_SCHEME_RE.match(path):
        return False
    return not (path is not None and _colony_is_doc_path(path))




# `lean-ctx -c '<cmd>'` runs <cmd> through lean-ctx's compressing shell: the
# Claude Code rewrite hook (updatedInput) and agents both produce it, and the
# transcript keeps the command as written, so a Bash/bash row whose command
# starts with it already travelled the ctx route.
_COLONY_LEAN_WRAP_RE = re.compile(r"^\s*(?:\S*/)?lean-ctx\s+-c\b")




def _colony_command(summary):
    """The bash `command` string from an input_summary, '' when none shows."""
    if not summary:
        return ""
    m = re.search(r'"command"\s*:\s*"((?:[^"\\]|\\.)*)', summary)
    if not m:
        return ""
    return m.group(1).replace('\\"', '"').replace("\\'", "'")




def _colony_is_ctx_call(tool_name, summary):
    """Any of the reachable ctx forms:
    1. an MCP call to lean-ctx or context-mode (mcp__lean-ctx__ctx_search,
       mcp__plugin_context-mode_context-mode__ctx_execute, ...),
    2. a bare builtin ctx_* name (omp records `ctx_search`/`ctx_read` as
       builtins once the MCP server's tools are reachable directly),
    3. an omp `write` into the eval harness to reach a ctx_* tool device
       (input_summary paths at xd://mcp__lean_ctx_... or
       xd://mcp__context_mode_...),
    4. a native shell tool whose command is wrapped in `lean-ctx -c`."""
    if tool_name.startswith("mcp__"):
        return "lean-ctx" in tool_name or "context-mode" in tool_name
    if tool_name.startswith("ctx_"):
        return True
    if tool_name == "write" and summary:
        return "xd://mcp__lean_ctx" in summary or "xd://mcp__context_mode" in summary
    if tool_name in ("Bash", "bash"):
        return bool(_COLONY_LEAN_WRAP_RE.match(_colony_command(summary)))
    return False




# Shell writes that change a repo file: `sed -i`, `tee <file>`, and `>`/`>>`
# redirects. Same idea as omp/delegation.ts's git-snapshot gate, but read from
# the command text because the miner only has the transcript.
_COLONY_SED_INPLACE_RE = re.compile(r"\bsed\b[^|;&]*?\s-[A-Za-z]*i")


_COLONY_TEE_RE = re.compile(r"\btee\b((?:\s+-[A-Za-z]+)*)\s+([^\s|;&<>]+)")


_COLONY_REDIRECT_RE = re.compile(r"(?<![&0-9<>])(?<!\d)>>?\s*([^\s|;&<>()]+)")




def _colony_write_target_is_repo(path):
    """A shell write target that counts as a repo edit: not a device/fd, not
    scratch space, not docs/.atlas closeout writes."""
    path = path.strip("'\"")
    if not path or path.startswith(("&", "/dev/", "/tmp/", "/private/tmp/", "/var/")):
        return False
    if path.startswith(("$TMPDIR", "${TMPDIR")):
        return False
    return not _colony_is_doc_path(path)




def _colony_is_shell_edit(command):
    """Does this bash command edit a non-docs repo file through the shell?"""
    if not command:
        return False
    command = re.sub(r"^\s*(?:\S*/)?lean-ctx\s+-c\s+", "", command)
    sed = _COLONY_SED_INPLACE_RE.search(command)
    if sed:
        # sed -i edits its last file operand; take the final word of the sed
        # segment. No visible operand (truncated summary) counts as an edit.
        seg = re.split(r"[|;&]", command[sed.start() :])[0]
        words = [w.strip("'\"") for w in seg.split() if not w.startswith("-")]
        operand = words[-1] if len(words) > 2 else None
        return True if operand is None else _colony_write_target_is_repo(operand)
    for m in _COLONY_TEE_RE.finditer(command):
        if _colony_write_target_is_repo(m.group(2)):
            return True
    for m in _COLONY_REDIRECT_RE.finditer(command):
        if _colony_write_target_is_repo(m.group(1)):
            return True
    return False




def _colony_named_dispatch_stats(rows):
    """(rate, text) over dispatch input_summaries: a dispatch is 'named' when
    its visible summary carries a non-empty `name` (token or JSON key),
    'uncounted' when NULL, or visible-only-truncated (>= cap, so the name
    argument could hide beyond the cap), or 'not named' when the summary is
    short enough to be complete and shows no name token. Rate is
    named/(named + not named); any uncountable row makes the summary carry
    the caveat, and zero countable rows report 'unknown', never 0."""
    named = not_named = uncountable = 0
    for summary in rows:
        s = (summary or "").strip()
        batch = _COLONY_NAMES_RE.search(s)
        if batch:
            # Batched omp `task`: ingest lifts per-item names into `names`
            # (first key, so it survives the cap). Named only if every item is.
            entries = re.findall(r'\\"(.*?)\\"', batch.group(1))
            if entries and all(e.strip() for e in entries):
                named += 1
            else:
                not_named += 1
            continue
        m = _COLONY_NAME_RE.search(s)
        val = (m.group(1) if m and m.group(1) else None) or (
            m.group(2) if m and m.group(2) else None
        )
        if val:
            named += 1
        elif not s or len(s) >= COLONY_INPUT_SUMMARY_CAP:
            uncountable += 1
        else:
            not_named += 1
    determinable = named + not_named
    rate = (named / determinable) if determinable else None
    total = named + not_named + uncountable
    if total == 0:
        text = "no dispatches"
    elif determinable == 0:
        text = (
            f"unknown ({total} dispatch summary/ies NULL or truncated, "
            "so a name argument cannot be ruled in or out)"
        )
    else:
        text = f"{named}/{determinable} named"
        if uncountable:
            text += f" ({uncountable} more with NULL/truncated summaries excluded)"
    return rate, text




def mine_colony_adherence(conn, root, window_days=None, min_sessions=None):
    """Behavioral check: is the colony contract actually binding per harness?

    Three measurements over main-thread (is_sidechain=0) tool_calls in the
    recency window, each session classified claude-code vs omp by tool-name
    casing (see _colony_classify_harness):
      native_reader_share -- native Read/Grep/Glob/Bash against the ctx_*
        routes that should have carried them (lean-ctx/context-mode MCP,
        bare ctx_* builtins, omp writes into xd://mcp tools). The CLAUDE.md
        lean-ctx contract forbids native Grep/Glob in docs/ projects; the
        share must sit at COLONY_NATIVE_SHARE_MAX or below.
      delegation_rate -- of LEAD sessions (runs.orchestrating=1, kind
        orchestrator) that edited non-docs repo files, the share that also
        dispatched (Agent/Task/task, a dispatches row, or spawn-team).
      named_dispatch_rate -- dispatches whose input_summary carries a
        non-empty `name`, informative only (it never fires a finding;
        truncated summaries report 'unknown' rather than 0).
    One finding per harness when native_reader_share > 0.5 or
    delegation_rate < 0.8, naming the enforcement surface for that harness
    (claude-code: dispatch_tripwire + completion_gate; omp: whether the
    plugins/atlas/omp extension is loaded). Silent under COLONY_MIN_SESSIONS
    sessions of that harness in the window."""
    window_days = window_days or RECENT_WINDOW_DAYS
    min_sessions = min_sessions if min_sessions is not None else COLONY_MIN_SESSIONS
    rows = conn.execute(
        "SELECT session_id, tool_name, input_summary FROM tool_calls "
        "WHERE is_sidechain=0 AND ts > strftime('%s','now', ?) "
        "AND tool_name IS NOT NULL AND COALESCE(denied,0)=0 "
        # Zero-prompt session_logs rows are worker/subagent transcripts that
        # cannot dispatch (464 of ~540 non-delegating omp edit sessions in 14
        # days); holding them to the lead contract inflated the shortfall.
        "AND session_id NOT IN (SELECT session_id FROM session_logs "
        "WHERE COALESCE(user_prompt_count,0)=0)",
        (f"-{window_days} days",),
    ).fetchall()
    sessions = {}
    for sid, tool_name, summary in rows:
        s = sessions.setdefault(sid, {"names": [], "rows": []})
        s["names"].append(tool_name)
        s["rows"].append((tool_name, summary))

    # Delegation is a lead contract: tmux/subagent workers never dispatch.
    leads = {
        r[0]
        for r in conn.execute(
            "SELECT session_id FROM runs WHERE orchestrating=1 "
            "AND COALESCE(kind,'orchestrator')='orchestrator'"
        )
    }
    # Dispatches that leave no Agent/Task tool_call (tmux spawn-team, hook rows).
    recorded_dispatchers = {
        r[0]
        for r in conn.execute(
            "SELECT r.session_id FROM runs r JOIN dispatches d ON d.run_id=r.id "
            "UNION SELECT r.session_id FROM runs r JOIN events e ON e.run_id=r.id "
            "WHERE e.tool='atlas_mux:spawn-team'"
        )
    }

    per = {}
    for sid, s in sessions.items():
        harness = _colony_classify_harness(s["names"], sid)
        if harness is None:
            continue  # mcp-only session: no casing evidence, not measured
        agg = per.setdefault(
            harness,
            {
                "sessions": 0,
                "native": 0,
                "ctx": 0,
                "repo_edit_sids": set(),
                "dispatch_sids": set(),
                "dispatch_summaries": [],
                "main_edits": 0,
                "shell_edits": 0,
                "worker_edit_sids": set(),
            },
        )
        agg["sessions"] += 1
        if sid in recorded_dispatchers:
            agg["dispatch_sids"].add(sid)
        for tool_name, summary in s["rows"]:
            if _colony_is_ctx_call(tool_name, summary):
                agg["ctx"] += 1
            elif tool_name in _COLONY_NATIVE_READERS[harness]:
                agg["native"] += 1
            is_edit = tool_name in _COLONY_EDIT_TOOLS and _colony_is_repo_edit(
                tool_name, summary
            )
            is_shell_edit = tool_name in ("Bash", "bash") and _colony_is_shell_edit(
                _colony_command(summary)
            )
            if (is_edit or is_shell_edit) and sid not in leads:
                agg["worker_edit_sids"].add(sid)
            elif is_edit or is_shell_edit:
                agg["repo_edit_sids"].add(sid)
                agg["main_edits"] += 1
                agg["shell_edits"] += 1 if is_shell_edit else 0
            if tool_name in _COLONY_DISPATCH_TOOLS:
                agg["dispatch_sids"].add(sid)
                agg["dispatch_summaries"].append(summary)

    out = MinerResult()
    for harness, agg in per.items():
        n = agg["sessions"]
        if n < min_sessions:
            continue  # not measured: too little data is not "fixed"
        denom = len(agg["repo_edit_sids"])
        delegated = len(agg["repo_edit_sids"] & agg["dispatch_sids"])
        delegation_rate = (delegated / denom) if denom else None
        reader_denom = agg["native"] + agg["ctx"]
        native_share = (agg["native"] / reader_denom) if reader_denom else None
        named_rate, named_text = _colony_named_dispatch_stats(agg["dispatch_summaries"])
        out.evaluated.add(harness)
        excess = 0.0
        if native_share is not None and native_share > COLONY_NATIVE_SHARE_MAX:
            excess += native_share - COLONY_NATIVE_SHARE_MAX
        # the main loop edits code itself, so only ATLAS_MODE=team holds a lead to a delegation rate
        if atlas_loop.team_mode() and delegation_rate is not None and delegation_rate < COLONY_DELEGATION_MIN:
            excess += COLONY_DELEGATION_MIN - delegation_rate
        if excess <= 0:
            # Measured and within contract: only a quiet-window note rides in
            # evidence; mine() keeps or resolves open findings via `evaluated`.
            continue
        if harness == "omp":
            surface = (
                "Confirm the plugins/atlas/omp extension is loaded "
                "(plugins/atlas/omp/index.ts gates native grep/glob on "
                "lean-ctx/context-mode being reachable) and that colony "
                "dispatches stay named."
            )
            target = "plugins/atlas/omp/index.ts"
        else:
            surface = (
                "Check the native-Grep/Glob deny in "
                "plugins/atlas/hooks/dispatch_tripwire.py and the dispatch/"
                "completion enforcement in plugins/atlas/hooks/completion_gate.py."
            )
            target = "plugins/atlas/hooks/dispatch_tripwire.py"
        detail = (
            f"{harness}: native_reader_share="
            f"{'n/a' if native_share is None else f'{native_share:g}'} "
            f"({agg['native']}/{reader_denom} reader-route calls), "
            f"delegation_rate="
            f"{'n/a' if delegation_rate is None else f'{delegation_rate:g}'} "
            f"({delegated}/{denom} lead non-docs edit sessions dispatched; "
            f"{agg['main_edits']} main-thread edit(s), "
            f"{agg['shell_edits']} via shell; "
            f"{len(agg['worker_edit_sids'])} worker edit session(s) left out), "
            f"named_dispatch_rate={named_text} "
            f"({n} sessions in the last {window_days} days)."
        )
        out.append(
            _finding(
                dimension="colony adherence",
                severity="MED" if excess >= 0.3 else "LOW",
                title=(
                    f"{harness} sessions run native readers / dispatch "
                    "outside the colony contract"
                ),
                detail=detail,
                proposed_action=surface,
                target_path=target,
                key=harness,
                metric_value=excess,
                native_reader_share=native_share,
                delegation_rate=delegation_rate,
                named_dispatch_rate=named_rate
                if named_rate is not None
                else named_text,
                native_calls=agg["native"],
                ctx_calls=agg["ctx"],
                sessions=n,
                main_thread_edits=agg["main_edits"],
                shell_edits=agg["shell_edits"],
                edit_sessions=denom,
            )
        )
    return out




# How far back the recency-windowed miners look (missing-facets backlog,
# recurring friction). Lifetime counts can only grow, so a baseline taken from
# one can never be met however well the behavior improves.
RECENT_WINDOW_DAYS = 14



# A fixed (start, end) epoch window forced onto the windowed miners while a
# baseline or remeasure runs; None means "the last RECENT_WINDOW_DAYS up to now".
_MEASURE_WINDOW = None


_FAR_FUTURE = 4e12


# Below this many failed runs one odd run can steer a patch (Warp suggests 10).
RUN_EVAL_MIN_FAILED = 10
# A cause seen in fewer distinct sessions than this is an anecdote, not a pattern.
RUN_EVAL_MIN_CLUSTER = 3
# Fewer scored sessions than this cannot show that a cluster went away.
RUN_EVAL_MIN_SCORED = 10
# Fewer failures than the minimum only mean "failures are rare" once the 95% upper bound is under this.
RUN_EVAL_RARE_RATE = 0.2


def run_eval_sample(conn, scorer, start, end):
    """(scored rows, sessions, failed rows, clusters, fired clusters) of one scorer in a window.
    The miner and atlas_run_eval.coverage both read this, so the two cannot drift."""
    import atlas_run_eval  # lazy: only the run evals need the judge's rubrics

    rows = [r for r in atlas_run_eval.current_rows(conn, scorer, start, end) if r["status"] == "scored"]
    sessions = {r["session_id"] for r in rows}
    failed = [r for r in rows if not r["passed"]]
    clusters = {}
    for r in failed:
        if r["root_cause_json"]:
            rc = json.loads(r["root_cause_json"])
            clusters.setdefault((rc["category"], rc["component"]), {})[r["session_id"]] = rc
    fired = {}
    if len(sessions) >= RUN_EVAL_MIN_SCORED and len(failed) >= RUN_EVAL_MIN_FAILED:
        fired = {
            k: cases for k, cases in clusters.items()
            if k[0] != "unknown" and k[1] != "none" and len(cases) >= RUN_EVAL_MIN_CLUSTER
        }
    return rows, sessions, failed, clusters, fired


def mine_run_eval_root_cause(conn, root):
    """Judge results: failing sessions clustered by (scorer, category, component),
    per 100 sessions that scorer scored in the window."""
    import atlas_run_eval  # lazy: only this miner needs the judge's rubrics

    result = MinerResult()
    start, end = _window_bounds()
    for scorer in atlas_run_eval.atlas_judge.load_scorers():
        rows, sessions, failed, clusters, fired = run_eval_sample(conn, scorer, start, end)
        if len(sessions) < RUN_EVAL_MIN_SCORED:
            continue
        # every key ever seen gets a value, so a vanished cluster remeasures as 0
        for (raw,) in conn.execute(
            "SELECT root_cause_json FROM run_scores WHERE scorer=? AND root_cause_json IS NOT NULL", (scorer,)
        ):
            rc = json.loads(raw)
            key = f"{scorer}:{rc['category']}:{rc['component']}"
            hit = clusters.get((rc["category"], rc["component"]), {})
            result.values[key] = 100.0 * len(hit) / len(sessions)
            result.evaluated.add(key)
        if not fired:
            continue
        low, high = atlas_run_eval.wilson(len(rows) - len(failed), len(rows))
        state = atlas_run_eval.calibration(conn, scorer)["state"]
        for (category, component), cases in fired.items():
            ranked = sorted(cases.items(), key=lambda c: -c[1]["confidence"])
            top = ranked[0][1]
            key = f"{scorer}:{category}:{component}"
            value = result.values[key]
            targets = [c.get("target_path") for c in cases.values() if c.get("target_path")]
            alts = "; ".join(f"{a['cause']}: {a['why_not']}" for a in top["alternatives_ruled_out"])
            result.append(
                _finding(
                    "behavior",
                    "medium",
                    f"{scorer} fails from {category} in {component} ({len(cases)} sessions)",
                    f"Pass rate {(len(rows) - len(failed)) / len(rows):.0%} [{low:.0%}, {high:.0%}] "
                    f"over n={len(rows)}; {len(cases)} failing sessions in this cluster. "
                    f"Causal chain (most confident case): {' <- '.join(top['causal_chain'])}. "
                    f"Ruled out: {alts}. Judge is {state}.",
                    f"{top['counterfactual']} Expected effect: fewer than {value:.1f} "
                    f"failing sessions per 100 scored.",
                    max(sorted(targets), key=targets.count) if targets else None,
                    key,
                    value,
                    sessions=[s for s, _ in ranked],
                    quotes=[dict(q, session_id=s) for s, c in ranked[:3] for q in c["quotes"]],
                )
            )
    return result


# Miners whose metric honors _MEASURE_WINDOW. Others keep a sliding window, so
# no fixed window is stored for them.
WINDOWED_MINERS = {"recurring_friction", "tool_error_rate_high", "run_eval_root_cause"}




def _window_bounds(window_days=None):
    """(start, end) epoch bounds, half-open [start, end), for a windowed miner."""
    if _MEASURE_WINDOW is not None:
        return _MEASURE_WINDOW
    return time.time() - (window_days or RECENT_WINDOW_DAYS) * 86400, _FAR_FUTURE




class MinerResult(list):
    """Findings list that also carries `evaluated`: the keys the miner had
    enough data to judge this run. mine() auto-resolves an open finding only
    when its key was evaluated and did not fire, so a quiet or thin window is
    never mistaken for a fix. Miners returning a plain list are never swept."""

    def __init__(self, *a):
        super().__init__(*a)
        self.evaluated = set()
        self.values = {}  # key -> current metric even when below threshold
        self.absent_is_zero = False  # a key with no value means a true count of 0
