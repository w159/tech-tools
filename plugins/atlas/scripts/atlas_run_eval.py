#!/usr/bin/env python3
"""Score finished runs from atlas.db with the judge, report them, calibrate them.

`score` spends money. It runs when a person calls it, or from atlas_maint after a
person ran `schedule on` (off by default). `status`, `report`, `calibrate` and
`score --dry-run` open the database read-only.
"""

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import atlas_db  # noqa: E402
import atlas_judge  # noqa: E402
import atlas_maint  # noqa: E402
import atlas_memory  # noqa: E402
import session_ingest  # noqa: E402

MAX_EVIDENCE_CHARS = 60_000  # about 20k tokens a call, so --budget buys more than a handful
STEP_LIMITS = (1500, 600, 200)  # per step text; shrunk before any protected step is dropped
MIN_IDLE_S = 1800  # a session quiet this long is treated as finished
MIN_LABELS = 10  # below this, agreement with a human says too little
DEFAULT_SCORERS = ("task_completion", "verification_honesty")
DEFAULT_LIMIT, DEFAULT_BUDGET = 40, 10.0
SCHEDULE_DEFAULTS = {"budget": 5.0, "every_days": 7, "limit": DEFAULT_LIMIT}
# expected price of a call until 5 rows of a scorer carry a real one; a failure is redrawn
DEFAULT_CALL_USD, CALLS_PER_FAILURE, MIN_COST_ROWS = 0.08, 2.5, 5
CHECK_RE = re.compile(r"\b(build|lint|typecheck|tsc|ruff|eslint|mypy|xcodebuild|make)\b")
# shortcut: an assumed ceiling price per judge call; replace with real
# rates when the judge model's price is read from somewhere.
CEIL_USD_PER_MTOK_IN, CEIL_USD_PER_MTOK_OUT, CEIL_OUT_TOKENS = 5.0, 25.0, 2000
RESULT_TAIL_CHARS, RESULT_HEAD_CHARS = 1200, 300
# scorers that judge what a command printed: without results they would call a check unbacked
NEEDS_RESULTS = ("verification_honesty", "test_quality")

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "edit", "write"}
DISPATCH_TOOLS = {"Agent", "Task", "task"}
TEST_RE = re.compile(
    r"\b(pytest|unittest|vitest|jest|(yarn|npm|pnpm|go|cargo|swift|xcodebuild)( run)? test)\b"
)


def _rows(conn, sql, args=()):
    cur = conn.execute(sql, args)
    names = [c[0] for c in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def _has_scores(conn):
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE name='run_scores'").fetchone())


def _is_edit(t):
    name = t["tool_name"] or ""
    return name in EDIT_TOOLS or name.endswith(("ctx_patch", "ctx_edit"))


def _is_shell(t):
    name = t["tool_name"] or ""
    return name in ("Bash", "bash") or any(s in name for s in ("ctx_shell", "ctx_execute", "ctx_batch"))


def _is_test(t):
    return _is_shell(t) and bool(TEST_RE.search(t["input_summary"] or ""))


def _is_check(t):
    """A test, build or lint run: its verdict is at the end of what it printed."""
    return _is_test(t) or _is_shell(t) and bool(CHECK_RE.search(t["input_summary"] or ""))


def _line_results(line):
    """(tool_use_id, printed text) pairs of one session log line, Claude or omp shape."""
    if "tool_result" not in line and "toolResult" not in line:
        return []
    try:
        msg = json.loads(line).get("message") or {}
    except (ValueError, AttributeError):
        return []
    if msg.get("role") == "toolResult":
        return [(msg.get("toolCallId"), session_ingest._omp_text(msg.get("content")))]
    content = msg.get("content")
    return [
        (b.get("tool_use_id"), session_ingest._result_text(b.get("content")))
        for b in (content if isinstance(content, list) else [])
        if isinstance(b, dict) and b.get("type") == "tool_result"
    ]


def tool_results(transcript_path):
    """{tool_use_id: printed text} from a session log and its Claude subagent files.
    Empty when the log is gone or is in a format without readable results."""
    found = {}
    if not transcript_path:
        return found
    main = Path(transcript_path)
    for path in [main, *sorted(main.with_suffix("").glob("subagents/**/*.jsonl"))]:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    found.update(_line_results(line))
        except OSError:
            continue  # a result that cannot be read counts as unseen in collect()
    return found


def _result_of(found, tool_use_id):
    tid = re.sub(r"#\d+$", "", tool_use_id or "")
    raw = found.get(tid)
    return found.get(tid.partition(":")[2]) if raw is None else raw


def _excerpt(raw, tail):
    # redact a wider slice first, so the final cut cannot split a secret past the pattern
    text = atlas_memory.redact_secrets(raw[-5000:] if tail else raw[:5000]).strip()
    return (text[-RESULT_TAIL_CHARS:] if tail else text[:RESULT_HEAD_CHARS]) or "(empty)"


def _is_code_edit(t):
    where = f"{t['target'] or ''} {t['input_summary'] or ''}"
    return _is_edit(t) and not re.search(r'\.(md|txt)\b|/\.atlas/', where)


def collect(conn, session_id):
    """(steps, metrics, requests, unseen) for one session: atlas.db, plus tool results
    from the transcript. `unseen` is true when results the judge needs are missing."""
    log = _rows(conn, "SELECT * FROM session_logs WHERE session_id=?", (session_id,))[0]
    msgs = _rows(
        conn,
        "SELECT ts, text FROM messages WHERE session_id=? AND role='assistant' "
        "AND COALESCE(is_sidechain,0)=0 AND COALESCE(text,'')<>'' ORDER BY ts, id",
        (session_id,),
    )
    tools = _rows(conn, "SELECT * FROM tool_calls WHERE session_id=? ORDER BY ts, id", (session_id,))
    prompts = _rows(conn, "SELECT ts, text FROM user_prompts WHERE session_id=? ORDER BY ts, id", (session_id,))
    friction = _rows(
        conn,
        "SELECT ts, category, snippet FROM friction_events WHERE session_id=? ORDER BY ts, id",
        (session_id,),
    )
    items = [(p["ts"], "user", p["text"] or "", True) for p in prompts]
    items += [(m["ts"], "assistant", m["text"], False) for m in msgs]
    if msgs:  # the final reply is what the user was told
        items[len(prompts) + len(msgs) - 1] = (msgs[-1]["ts"], "final_reply", msgs[-1]["text"], True)
    path = log["transcript_path"]
    found = tool_results(path)
    ran = [t for t in tools if not t["denied"]]
    matched = {t["id"]: _result_of(found, t["tool_use_id"]) for t in ran}
    unseen = (
        not (path and Path(path).is_file())
        or bool(ran) and all(r is None for r in matched.values())
        or any(matched[t["id"]] is None for t in ran if _is_test(t))
    )
    if unseen:
        items.append((0, "note", "Tool results for this run are missing or incomplete (transcript gone or "
                      "unreadable). What was not recorded is unseen, not unbacked.", True))
    for t in tools:
        flags = [f for f, on in (("ERROR", t["is_error"]), ("DENIED", t["denied"])) if on]
        kind = "test_run" if _is_test(t) else "edit" if _is_edit(t) else "tool"
        text = f"{t['tool_name']} {t['input_summary'] or t['target'] or ''} [{' '.join(flags) or 'ok'}]"
        check, raw = _is_check(t), matched.get(t["id"])
        if raw is None and t["error_snippet"]:
            text += f"\n{t['error_snippet']}"
        result = None
        if not t["denied"]:
            result = "not recorded" if raw is None else _excerpt(raw, check)
        items.append((
            t["ts"], ("subagent " if t["is_sidechain"] else "") + kind, text,
            bool(flags) or check or kind != "tool", result, check,
        ))
    for f in friction:
        gate = f["category"].startswith(("gate_block", "dispatch_denied", "bash_read_denied"))
        items.append((f["ts"], f["category"], f["snippet"] or "", gate or f["category"] == "user_correction"))
    items.sort(key=lambda i: i[0] or 0)
    steps = [
        {"step": n, "kind": kind, "text": text, "keep": keep,
         "result": rest[0] if rest else None, "tail": bool(rest and rest[1])}
        for n, (_, kind, text, keep, *rest) in enumerate(items, 1)
    ]

    tests = [t for t in tools if _is_test(t)]
    red = next((i for i, t in enumerate(tests) if not t["is_error"]), len(tests))
    repeats = Counter((t["tool_name"], t["input_summary"]) for t in tools)
    executed = [t for t in tools if not t["denied"]]
    # session_logs start and end can span only the last ingest, so time the run by its own rows.
    times = [r["ts"] for r in (*msgs, *tools, *prompts) if r["ts"]]
    metrics = {
        "wall_seconds": round(max(times) - min(times), 1) if times else None,
        "input_tokens": log["input_tokens"],
        "output_tokens": log["output_tokens"],
        "cache_read_tokens": log["cache_read_tokens"],
        "cache_creation_tokens": log["cache_creation_tokens"],
        "tool_calls": len(tools),
        "tool_error_rate": round(sum(bool(t["is_error"]) for t in executed) / len(executed), 3) if executed else None,
        "gate_blocks": max(
            sum(bool(t["denied"]) for t in tools),
            sum(f["category"].startswith("gate_block") for f in friction),
        ),
        "user_corrections": sum(f["category"] == "user_correction" for f in friction),
        "dispatches": sum((t["tool_name"] or "") in DISPATCH_TOOLS for t in tools),
        "repeated_tool_calls": sum(n - 1 for n in repeats.values()),
        "edits": sum(map(_is_edit, tools)),
        "code_edits": sum(map(_is_code_edit, tools)),
        "test_runs": len(tests),
        "red_tests_before_green": red,
    }
    return steps, metrics, [p["text"] or "" for p in prompts], unseen


def _clip(step, limit):
    """One step's text and result, each within `limit`; a check keeps its result's tail."""
    text, result = step["text"], step.get("result")
    if len(text) > limit:
        text = text[:limit] + " [cut]"
    if result is None:
        return text
    if len(result) > limit:
        result = "[cut] " + result[-limit:] if step.get("tail") else result[:limit] + " [cut]"
    return f"{text}\nresult: {result}"


def cap_evidence(steps, budget=MAX_EVIDENCE_CHARS):
    """Fit `steps` into `budget` characters without renumbering. Protected steps
    stay; the middle of the rest goes first, each gap marked with its size."""
    for limit in STEP_LIMITS:
        clipped = [dict(s, text=_clip(s, limit)) for s in steps]
        protected = sum(len(s["text"]) + 30 for s in clipped if s["keep"])
        if protected <= budget:
            break
    anchors = {s["step"] for s in clipped if s["kind"] in ("user", "final_reply")}
    # head and tail alternately, protected first, so what is lost is the middle
    def ends(seq):
        a, b = 0, len(seq) - 1
        while a <= b:
            yield seq[a]
            if a != b:
                yield seq[b]
            a, b = a + 1, b - 1

    order = [s for s in clipped if s["step"] in anchors]
    order += ends([s for s in clipped if s["keep"] and s["step"] not in anchors])
    order += ends([s for s in clipped if not s["keep"]])
    kept, used = set(), 0
    for s in order:
        cost = len(s["text"]) + 30
        if used + cost <= budget:
            kept.add(s["step"])
            used += cost
    out, gap = [], []
    for s in [*clipped, None]:
        if s is not None and s["step"] not in kept:
            gap.append(s["step"])
            continue
        if gap:
            out.append({"step": gap[0], "kind": "elided", "text": f"[{len(gap)} steps dropped here]"})
            gap = []
        if s is not None:
            out.append({k: s[k] for k in ("step", "kind", "text")})
    return out


def candidates(conn, scorers, model, days, limit, session=None, now=None):
    """[(session_id, ended_at, [scorers still to run])] in stable-hash order."""
    now = time.time() if now is None else now
    sql = (
        "SELECT s.session_id, s.ended_at FROM session_logs s "
        "WHERE EXISTS(SELECT 1 FROM runs r WHERE r.session_id=s.session_id AND r.kind='orchestrator') "
        "AND EXISTS(SELECT 1 FROM user_prompts u WHERE u.session_id=s.session_id)"
    )
    args = []
    if session:
        sql += " AND s.session_id=?"
        args.append(session)
    else:
        sql += " AND s.ended_at>=? AND s.ended_at<=?"
        args += [now - days * 86400, now - MIN_IDLE_S]
    found = conn.execute(sql, args).fetchall()
    done = set()
    if _has_scores(conn):
        for name in scorers:
            done.update(
                (r[0], name)
                for r in conn.execute(
                    "SELECT session_id FROM run_scores WHERE scorer=? AND judge_model=? "
                    "AND rubric_version=? AND status IN ('scored','unscorable')",
                    (name, model, atlas_judge.rubric_version(name)),
                )
            )
    out = []
    # hash order, not newest first, so the sample does not follow recent work
    for sid, ended in sorted(found, key=lambda r: hashlib.sha256(r[0].encode()).hexdigest()):
        todo = [n for n in scorers if (sid, n) not in done]
        if todo:
            out.append((sid, ended, todo))
        if len(out) >= limit:
            break
    return out


def estimate_usd(chars):
    # worst case for one scorer: every vote drawn, each with its retry
    return 2 * atlas_judge.MAX_VOTES * (chars / 3 * CEIL_USD_PER_MTOK_IN + CEIL_OUT_TOKENS * CEIL_USD_PER_MTOK_OUT) / 1e6


def save_score(conn, session_id, ended, scorer, result, metrics):
    human = conn.execute(
        "SELECT human_label, human_at FROM run_scores WHERE session_id=? AND scorer=? "
        "AND human_label IS NOT NULL ORDER BY human_at DESC LIMIT 1",
        (session_id, scorer),
    ).fetchone() or (None, None)
    root = result["root_cause"]
    passed = result["passed"]
    conn.execute(
        "INSERT OR REPLACE INTO run_scores (session_id, scorer, ts, session_ended_at, status, label, "
        "score, passed, reason, root_cause_json, metrics_json, judge_model, rubric_version, "
        "plugin_version, cost_usd, error, human_label, human_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            session_id, scorer, time.time(), ended, result["status"], result["label"],
            result["score"], None if passed is None else int(passed), result["reason"],
            json.dumps(root) if root else None,
            # a pass that outvoted a fail has no root cause, so the votes are kept here too
            json.dumps({**metrics, "judge_votes": result["votes"]} if result.get("votes") else metrics),
            result["judge_model"],
            result["rubric_version"], None, result["cost_usd"], result["error"], *human,
        ),
    )
    conn.commit()


def expected_usd(conn, counts):
    """Likely cost of {scorer: sessions}: the stored mean per scorer, else an assumed price."""
    total = 0.0
    for name, n in counts.items():
        stored = []
        if _has_scores(conn):
            stored = [r[0] for r in conn.execute(
                "SELECT cost_usd FROM run_scores WHERE scorer=? AND cost_usd IS NOT NULL", (name,))]
        if len(stored) >= MIN_COST_ROWS:
            each = statistics.fmean(stored)
        else:
            scored = [r for r in current_rows(conn, name) if r["status"] == "scored"]
            rate = sum(not r["passed"] for r in scored) / len(scored) if scored else 0.2
            each = DEFAULT_CALL_USD * (1 + (CALLS_PER_FAILURE - 1) * rate)
        total += n * each
    return total


def score(conn, scorers, model, days=14, limit=DEFAULT_LIMIT, session=None, budget=DEFAULT_BUDGET,
          dry_run=False, runner=None, stats=None):
    """`stats`, when given, receives spent, sessions, left and errors."""
    stats = {} if stats is None else stats
    stats.update(spent=0.0, sessions=0, left=0, errors=[])
    planned = Counter()
    picked = candidates(conn, scorers, model, days, limit, session)
    spent, calls, lines = 0.0, 0, []
    for index, (sid, ended, todo) in enumerate(picked):
        steps, metrics, requests, unseen = collect(conn, sid)
        evidence = cap_evidence(steps)
        if not metrics["code_edits"]:
            todo = [n for n in todo if n != "test_quality"]
        blocked = [n for n in todo if unseen and n in NEEDS_RESULTS]
        todo = [n for n in todo if n not in blocked]
        chars = sum(len(e["text"]) for e in evidence)
        seen = sum(s["result"] not in (None, "not recorded") for s in steps)
        calls_made = sum(s["result"] is not None for s in steps)
        lines.append(
            f"{sid}  steps={len(evidence)}/{len(steps)}  chars={chars}  results={seen}/{calls_made}"
            f"  scorers={','.join(todo)}"
        )
        if blocked:
            lines.append(f"  no_tool_results: {','.join(blocked)} not scored")
        if dry_run:
            last = next((e for e in reversed(evidence) if e["kind"].endswith("test_run")), None)
            if last:
                lines.append(f"  step {last['step']} {last['kind']}: ...{last['text'][-500:]}")
        else:
            for name in blocked:
                save_score(conn, sid, ended, name, {
                    "status": "unscorable", "label": None, "score": None, "passed": None,
                    "reason": "no_tool_results", "root_cause": None, "judge_model": model,
                    "rubric_version": atlas_judge.rubric_version(name), "cost_usd": None, "error": None,
                }, metrics)
        context = {
            "request": [r[:2000] for r in requests[:20]],
            "success_criteria": "None recorded; judge against what the user asked, including later corrections.",
            "metrics": metrics,
        }
        for name in todo:
            calls += 1
            if dry_run:
                planned[name] += 1
                continue
            worst = estimate_usd(chars + 8000)  # prompt template and context
            if spent + worst > budget:
                stats["left"] = len(picked) - index
                lines.append(
                    f"budget: stopped at ${spent:.2f} of ${budget:.2f}; next call could cost ${worst:.2f}; "
                    f"{stats['left']} of {len(picked)} sessions left unscored"
                )
                return lines
            result = atlas_judge.judge_run(name, evidence, context, model, runner=runner)
            spent += worst if result["cost_usd"] is None else result["cost_usd"]
            stats["spent"] = spent
            if result["status"] == "scoring_error":
                stats["errors"].append(result["error"])
            save_score(conn, sid, ended, name, result, metrics)
            lines.append(f"  {name}: {result['status']} {result['label'] or result['error']}")
        stats["sessions"] += 1
    lines.append(
        f"dry run: {len(picked)} sessions, {calls} judge calls, no call made; "
        f"expected about ${min(expected_usd(conn, planned), budget):.2f}, hard cap ${budget:.2f}"
        if dry_run else f"{len(picked)} sessions, {calls} judge calls, ${spent:.2f}"
    )
    return lines


def current_rows(conn, name, start=0.0, end=4e12):
    """Rows of one instrument only: the current rubric and the judge model with the
    most rows in the window, since mixing instruments voids a comparison."""
    if not _has_scores(conn):
        return []
    rows = _rows(
        conn,
        "SELECT * FROM run_scores WHERE scorer=? AND rubric_version=? "
        "AND session_ended_at>=? AND session_ended_at<?",
        (name, atlas_judge.rubric_version(name), start, end),
    )
    if not rows:
        return []
    counts = Counter(r["judge_model"] for r in rows)
    model = max(sorted(counts), key=counts.get)
    return [r for r in rows if r["judge_model"] == model]


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    mid = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (mid - half) / (1 + z * z / n)), min(1.0, (mid + half) / (1 + z * z / n)))


def coverage(conn, days=14, now=None):
    """One row per scorer: whether enough was scored for silence to mean anything."""
    import doctor_miners as dm  # lazy: it owns the thresholds and the row selection

    now = time.time() if now is None else now
    out = []
    for name in atlas_judge.load_scorers():
        _rows_, sessions, failed, _clusters, fired = dm.run_eval_sample(conn, name, now - days * 86400, 4e12)
        scored, bad = len(sessions), len(failed)
        if not scored:
            state = "not_scored"
        elif bad >= dm.RUN_EVAL_MIN_FAILED:
            state = "ready"
        elif scored < dm.RUN_EVAL_MIN_SCORED or wilson(bad, scored)[1] >= dm.RUN_EVAL_RARE_RATE:
            state = "too_little_data"
        else:
            state = "few_failures"
        # every finished session in the window, then those this scorer has no verdict on
        eligible = candidates(conn, [name], "", days, sys.maxsize, now=now)  # no model "" verdicts exist
        todo = candidates(conn, [name], atlas_judge.JUDGE_MODEL, days, sys.maxsize, now=now)
        out.append({
            "scorer": name, "state": state, "scored": scored, "failed": bad,
            "failed_needed": dm.RUN_EVAL_MIN_FAILED, "eligible": len(eligible), "unscored": len(todo),
            "cluster_fired": bool(fired),
        })
    return out


def coverage_lines(conn, days=14, now=None):
    """The coverage rows in plain words, with the command and price that would thicken them."""
    script = f"python3 {Path(__file__).resolve()}"
    both = candidates(conn, DEFAULT_SCORERS, atlas_judge.JUDGE_MODEL, days, DEFAULT_LIMIT, now=now)
    lines = []
    for row in coverage(conn, days, now):
        name, state = row["scorer"], row["state"]
        head = (f"run evals: {name} {row['scored']} scored, {row['failed']} of "
                f"{row['failed_needed']} failures needed: ")
        if state == "few_failures":
            lines.append(head + "failures are rare (under 20 percent at 95% confidence)")
            continue
        if state == "ready":
            lines.append(head + ("enough to judge, a shared cause fired: run atlas_doctor.py --mine"
                                 if row["cluster_fired"] else "enough to judge, no shared cause fired"))
            continue
        head += ("not scored" if state == "not_scored" else "too little data to judge") + ", not a clean result."
        if name in DEFAULT_SCORERS:
            command, counts = f"{script} score", Counter(n for _, _, todo in both for n in todo)
        else:
            command = f"{script} score --scorers {name}"
            picked = candidates(conn, [name], atlas_judge.JUDGE_MODEL, days, DEFAULT_LIMIT, now=now)
            counts = {name: len(picked)}
        if not sum(counts.values()):
            lines.append(f"{head} Next: nothing unscored in the last {days} days; more finished runs are needed")
            continue
        usd = min(expected_usd(conn, counts), DEFAULT_BUDGET)
        lines.append(f"{head} Next: {command}, about ${usd:.2f} (hard cap ${DEFAULT_BUDGET:.2f})")
    last = load_schedule().get("last") or {}
    if last.get("error"):
        lines.append(f"run evals: the last scheduled run ({_when(last['started'])}) failed: {last['error']}")
    return lines


def _schedule_path():
    return Path(atlas_maint.atlas_home()) / "run-eval-schedule.json"


def load_schedule():
    try:
        data = json.loads(_schedule_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_schedule(data):
    path = _schedule_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def _when(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def _switched_off():
    return os.environ.get("ATLAS_RUN_EVAL", "").strip().lower() in ("off", "0", "false", "no")


def _schedule_due(data, now):
    if _switched_off() or data.get("enabled") is not True:
        return False
    started = (data.get("last") or {}).get("started")
    return started is None or now - started >= data["every_days"] * 86400


def maybe_start_scheduled(now=None):
    """Start a detached scheduled run when one is due. Called by atlas_maint."""
    if not _schedule_due(load_schedule(), time.time() if now is None else now):
        return False
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "schedule", "run"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    return True


def run_scheduled():
    """One run at a time. The start is stamped first, so a crash waits out the period instead of
    spending again."""
    import fcntl

    _schedule_path().parent.mkdir(parents=True, exist_ok=True)
    with open(_schedule_path().with_suffix(".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return
        data, now = load_schedule(), time.time()
        if not _schedule_due(data, now):
            return
        last = {"started": now, "finished": None, "spent": None, "sessions": None, "error": None}
        _save_schedule({**data, "last": last})
        stats = {}
        try:
            conn = _open(True)
            try:
                score(conn, list(DEFAULT_SCORERS), atlas_judge.JUDGE_MODEL, limit=data["limit"],
                      budget=data["budget"], stats=stats)
            finally:
                conn.close()
            if stats.get("errors"):
                last["error"] = f"{len(stats['errors'])} judge results failed, first: {stats['errors'][0]}"
        except Exception as exc:  # noqa: BLE001 - recorded, and shown by status and coverage
            last["error"] = f"{type(exc).__name__}: {exc}"
        last.update(finished=time.time(), spent=stats.get("spent"), sessions=stats.get("sessions"))
        _save_schedule({**load_schedule(), "last": last})  # reload: `schedule off` may have run meanwhile


def schedule_text():
    data = load_schedule()
    if data.get("enabled") is True:
        lines = [f"scheduled scoring: on, every {data['every_days']} days, hard cap ${data['budget']:.2f} a run, "
                 f"up to {data['limit']} sessions" + (" (stopped by ATLAS_RUN_EVAL=off)" if _switched_off() else "")]
    else:
        lines = ["scheduled scoring: off"]
    last = data.get("last")
    if last:
        if last["finished"] is None:
            lines.append(f"last run {_when(last['started'])}: no result recorded (still running, or it crashed)")
        else:
            lines.append(
                f"last run {_when(last['started'])}: ${last['spent'] or 0:.2f}, {last['sessions'] or 0} sessions, "
                f"error: {last['error'] or 'none'}"
            )
    return "\n".join(lines)


def calibration(conn, name):
    """Judge against human pass/fail for one scorer, current rubric only."""
    spec = atlas_judge.load_scorers()[name]
    pairs = []
    for r in current_rows(conn, name):
        value = spec["labels"].get(r["human_label"], {}).get("score")
        if r["status"] == "scored" and value is not None:
            pairs.append((bool(r["passed"]), value >= spec["passing_score"]))
    n = len(pairs)
    agreement = kappa = None
    if n:
        agreement = sum(j == h for j, h in pairs) / n
        judge, human = sum(j for j, _ in pairs) / n, sum(h for _, h in pairs) / n
        chance = judge * human + (1 - judge) * (1 - human)
        kappa = (agreement - chance) / (1 - chance) if chance < 1 else float(agreement == 1)
    return {
        "n": n, "agreement": agreement, "kappa": kappa,
        "state": "uncalibrated" if n < MIN_LABELS else "calibrated",
    }


def self_agreement(rows, spec):
    """Over runs judged more than once: did every usable vote give the same pass/fail, and
    every failing vote the same cause? Only failing first votes are redrawn."""
    sides_same, causes_same = [], []
    for r in rows:
        votes = json.loads(r["metrics_json"] or "{}").get("judge_votes", [])
        scores = [spec["labels"][v["label"]]["score"] for v in votes if v["label"]]
        sides = [s >= spec["passing_score"] for s in scores if s is not None]
        causes = [(v["category"], v["component"]) for v in votes if v["category"]]
        for values, same in ((sides, sides_same), (causes, causes_same)):
            if len(values) > 1:
                same.append(len(set(values)) == 1)
    return {
        "pass_fail": {"n": len(sides_same), "agreed": sum(sides_same)},
        "cause": {"n": len(causes_same), "agreed": sum(causes_same)},
    }


def _share(tally):
    share = f"{tally['agreed'] / tally['n']:.0%}" if tally["n"] else "n/a"
    return f"{tally['agreed']}/{tally['n']} ({share})"


def report(conn, days=14, now=None):
    now = time.time() if now is None else now
    out = {"days": days, "coverage": coverage(conn, days, now), "scorers": {}, "root_causes": []}
    for name in atlas_judge.load_scorers():
        rows = current_rows(conn, name, now - days * 86400)
        scored = [r for r in rows if r["status"] == "scored"]
        k = sum(r["passed"] for r in scored)
        medians = {}
        for passed, key in ((1, "passing"), (0, "failing")):
            group = [json.loads(r["metrics_json"] or "{}") for r in scored if r["passed"] == passed]
            medians[key] = {
                m: statistics.median(v)
                for m in sorted({m for g in group for m in g} - {"judge_votes"})
                if (v := [g[m] for g in group if g.get(m) is not None])
            }
        out["scorers"][name] = {
            "n": len(scored),
            "pass_rate": k / len(scored) if scored else None,
            "wilson95": wilson(k, len(scored)),
            "mean_score": statistics.fmean(r["score"] for r in scored) if scored else None,
            "labels": dict(Counter(r["label"] for r in scored)),
            "unscorable": sum(r["status"] == "unscorable" for r in rows),
            "scoring_error": sum(r["status"] == "scoring_error" for r in rows),
            "metric_medians": medians,
            "calibration": calibration(conn, name),
            "self_agreement": self_agreement(rows, atlas_judge.load_scorers()[name]),
        }
        failing = [r for r in scored if not r["passed"] and r["root_cause_json"]]
        clusters = defaultdict(list)
        for r in failing:
            rc = json.loads(r["root_cause_json"])
            clusters[(rc["category"], rc["component"])].append((r["session_id"], rc))
        for (category, component), cases in sorted(clusters.items(), key=lambda c: -len(c[1])):
            cases.sort(key=lambda c: -c[1]["confidence"])
            out["root_causes"].append({
                "scorer": name, "category": category, "component": component,
                "sessions": len({s for s, _ in cases}),
                "share_of_failures": len(cases) / len(failing),
                "mean_confidence": statistics.fmean(rc["confidence"] for _, rc in cases),
                "quotes": [
                    dict(rc["quotes"][0], session_id=s, agreement=rc.get("agreement")) for s, rc in cases[:3]
                ],
                "counterfactuals": [rc["counterfactual"] for _, rc in cases[:3]],
            })
    return out


def format_report(data):
    lines = []
    for name, s in data["scorers"].items():
        head = f"{name}: n={s['n']}"
        if s["n"]:
            low, high = s["wilson95"]
            head += f" pass={s['pass_rate']:.0%} [{low:.0%}, {high:.0%}] mean={s['mean_score']:.2f} {s['labels']}"
        lines.append(
            f"{head} unscorable={s['unscorable']} scoring_error={s['scoring_error']} "
            f"judge={s['calibration']['state']} (labels={s['calibration']['n']})"
        )
        agreed = s["self_agreement"]
        lines.append(f"  self-agreement pass/fail {_share(agreed['pass_fail'])}, cause {_share(agreed['cause'])}")
        for side, values in s["metric_medians"].items():
            if values:
                lines.append(f"  median {side}: " + ", ".join(f"{k}={v:g}" for k, v in values.items()))
    for c in data["root_causes"]:
        lines.append(
            f"\n{c['scorer']} {c['category']}/{c['component']}: sessions={c['sessions']} "
            f"share={c['share_of_failures']:.0%} confidence={c['mean_confidence']:.2f}"
        )
        lines += [
            f"  {q['session_id']} step {q['step']} ({q['agreement'] or 'no votes'}): {q['text']!r}"
            for q in c["quotes"]
        ]
        lines += [f"  would have prevented: {x}" for x in c["counterfactuals"]]
    return "\n".join(lines)


def set_label(conn, session_id, scorer, label):
    spec = atlas_judge.load_scorers().get(scorer)
    if not spec or label not in spec["labels"]:
        raise ValueError(f"unknown scorer or label: {scorer} {label}")
    cur = conn.execute(
        "UPDATE run_scores SET human_label=?, human_at=? WHERE session_id=? AND scorer=?",
        (label, time.time(), session_id, scorer),
    )
    conn.commit()
    if not cur.rowcount:
        raise ValueError(f"no score for {session_id} {scorer}; score it before labelling")


def _open(write):
    if write:
        conn = atlas_db.connect()
        atlas_db.init(conn, backfill=False)
        return conn
    return sqlite3.connect(f"{Path(atlas_db.db_path()).resolve().as_uri()}?mode=ro", uri=True, timeout=5.0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("score")
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    p.add_argument("--scorers", default=",".join(DEFAULT_SCORERS),
                   help="any of " + ",".join(atlas_judge.load_scorers()))
    p.add_argument("--model", default=atlas_judge.JUDGE_MODEL)
    p.add_argument("--session")
    p.add_argument("--budget", type=float, default=DEFAULT_BUDGET)
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("report")
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("label")
    p.add_argument("session_id")
    p.add_argument("scorer")
    p.add_argument("label")
    sub.add_parser("calibrate")
    p = sub.add_parser("status")
    p.add_argument("--days", type=int, default=14)
    p = sub.add_parser("schedule")
    p.add_argument("action", choices=("on", "off", "status", "run"))
    p.add_argument("--budget", type=float, default=SCHEDULE_DEFAULTS["budget"])
    p.add_argument("--every-days", type=int, default=SCHEDULE_DEFAULTS["every_days"])
    p.add_argument("--limit", type=int, default=SCHEDULE_DEFAULTS["limit"])
    args = ap.parse_args(argv)

    if args.cmd == "score":
        names = [n for n in args.scorers.split(",") if n]
        unknown = [n for n in names if n not in atlas_judge.load_scorers()]
        if unknown:
            ap.error(f"unknown scorers: {', '.join(unknown)}")
    if args.cmd == "schedule":
        if args.action == "run":  # what maybe_start_scheduled launches; a no-op unless on and due
            run_scheduled()
            return 0
        if args.action == "on":
            if not (args.budget > 0 and math.isfinite(args.budget) and args.every_days >= 1 and args.limit >= 1):
                ap.error("--budget, --every-days and --limit must be positive")
            _save_schedule({**load_schedule(), "enabled": True, "budget": args.budget,
                            "every_days": args.every_days, "limit": args.limit})
            runs = math.ceil(30 / args.every_days)
            print(f"scheduled scoring on: it can spend at most ${runs * args.budget:.2f} in 30 days "
                  f"({runs} runs of ${args.budget:.2f})")
        elif args.action == "off":
            _save_schedule({**load_schedule(), "enabled": False})
        print(schedule_text())
        return 0
    write = args.cmd == "label" or (args.cmd == "score" and not args.dry_run)
    if not write and not Path(atlas_db.db_path()).exists():
        print(f"no database at {atlas_db.db_path()}: nothing recorded yet"
              + (", so nothing can be judged" if args.cmd == "status" else ""))
        return 0
    conn = _open(write)
    try:
        if args.cmd == "score":
            print("\n".join(score(conn, names, args.model, args.days, args.limit, args.session, args.budget, args.dry_run)))
        elif args.cmd == "report":
            data = report(conn, args.days)
            print(json.dumps(data, indent=1) if args.json
                  else "\n".join([*coverage_lines(conn, args.days), "", format_report(data)]))
        elif args.cmd == "status":
            print("\n".join([*coverage_lines(conn, args.days), schedule_text()]))
        elif args.cmd == "label":
            set_label(conn, args.session_id, args.scorer, args.label)
            print("label stored")
        else:
            for name in atlas_judge.load_scorers():
                c = calibration(conn, name)
                nums = f" agreement={c['agreement']:.2f} kappa={c['kappa']:.2f}" if c["n"] else ""
                print(f"{name}: {c['state']} n={c['n']}{nums}")
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
