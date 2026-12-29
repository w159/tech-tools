"""Atlas observability store. Single global SQLite SSOT for coding-agent run health.

Stdlib-only. Stores paths, tool names, counts, timestamps - never code or secrets.
Callers in hooks MUST wrap usage in try/except and fail open; this module may raise.
"""

import json
import os
import re
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlas_paths  # noqa: E402

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY, root_path TEXT UNIQUE NOT NULL,
  name TEXT, stack TEXT, first_seen REAL, last_seen REAL);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, session_id TEXT,
  started_at REAL, ended_at REAL, wall_clock_s REAL, task_summary TEXT, model TEXT,
  kind TEXT DEFAULT 'orchestrator', orchestrating INTEGER DEFAULT 0,
  used_worktrees INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, ts REAL, tool TEXT,
  context TEXT, is_inline_op INTEGER, path TEXT);
CREATE TABLE IF NOT EXISTS dispatches (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, ts REAL,
  agent_type TEXT, model TEXT, wave_id TEXT);
CREATE TABLE IF NOT EXISTS metrics (
  run_id INTEGER PRIMARY KEY, inline_ops INTEGER, dispatches INTEGER,
  parallel_waves INTEGER, in_flight_peak INTEGER, est_context_tokens INTEGER,
  recall_hits INTEGER, recall_misses INTEGER, verifier_coverage REAL,
  wall_clock_s REAL);
CREATE TABLE IF NOT EXISTS improvements (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, ts REAL,
  dimension TEXT, baseline TEXT, target TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS asset_verdicts (
  id INTEGER PRIMARY KEY, project_id INTEGER, ts REAL,
  kind TEXT, key TEXT, tags TEXT, verdict TEXT, est_tokens INTEGER,
  applied INTEGER DEFAULT 0, restored INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_asset_verdicts_key ON asset_verdicts(kind, key);

-- Chronicle/insights layer: one qualitative record per session (facets),
-- categorized friction finer-grained than `signals`, and doctor-produced
-- findings that the user accepts, rejects, or applies.
CREATE TABLE IF NOT EXISTS facets (
  session_id TEXT PRIMARY KEY, project_id INTEGER, created_at REAL,
  -- deterministic, filled by the Stop hook from existing tables:
  message_count INTEGER, user_prompt_count INTEGER, tool_call_count INTEGER,
  error_count INTEGER, dispatch_count INTEGER, verifier_coverage REAL,
  wall_clock_s REAL, edit_count INTEGER, read_count INTEGER,
  gate_block_count INTEGER, correction_count INTEGER,
  -- LLM-enriched later by the doctor; NULL means pending:
  enriched_at REAL, underlying_goal TEXT, outcome TEXT, session_type TEXT,
  primary_success TEXT, friction_detail TEXT, brief_summary TEXT,
  goal_categories_json TEXT, friction_counts_json TEXT,
  user_satisfaction TEXT, claude_helpfulness TEXT);
CREATE INDEX IF NOT EXISTS ix_facets_enriched_at ON facets(enriched_at);
CREATE INDEX IF NOT EXISTS ix_facets_created_at ON facets(created_at);
CREATE TABLE IF NOT EXISTS friction_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, category TEXT,
  weight REAL, snippet TEXT, ts REAL, role TEXT, gate_letter TEXT, tool_name TEXT);
CREATE INDEX IF NOT EXISTS ix_friction_events_category_ts ON friction_events(category, ts);
CREATE INDEX IF NOT EXISTS ix_friction_events_session ON friction_events(session_id);
CREATE TABLE IF NOT EXISTS findings (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at REAL, dimension TEXT,
  severity TEXT, title TEXT, detail TEXT, evidence_json TEXT,
  proposed_action TEXT, target_path TEXT,
  status TEXT DEFAULT 'open',
  decided_at REAL, applied_at REAL, fingerprint TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS ix_findings_status_created ON findings(status, created_at);

-- Session-log mirror: the rich transcript forensics layer. Populated by the
-- ingest hook (Stop/SubagentStop/SessionEnd/PreCompact) and the backfill CLI,
-- which parse the on-disk jsonl transcripts Claude Code already writes. This is
-- what lets sextant see WHICH tools/skills/mcp/agents ran, the real token/cache
-- cost, repeated user requests, and behavioral signals (assumption admissions,
-- user corrections) that never reach the sparse `events` table.
CREATE TABLE IF NOT EXISTS session_logs (
  id INTEGER PRIMARY KEY,
  session_id TEXT UNIQUE NOT NULL,
  project_id INTEGER,
  transcript_path TEXT, cwd TEXT, git_branch TEXT, model TEXT,
  agent TEXT DEFAULT 'claude',
  started_at REAL, ended_at REAL,
  message_count INTEGER DEFAULT 0, user_prompt_count INTEGER DEFAULT 0,
  tool_call_count INTEGER DEFAULT 0, error_count INTEGER DEFAULT 0,
  input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0,
  cache_read_tokens INTEGER DEFAULT 0, cache_creation_tokens INTEGER DEFAULT 0,
  cursor_bytes INTEGER DEFAULT 0, cursor_lines INTEGER DEFAULT 0,
  file_size INTEGER DEFAULT 0, file_mtime REAL, last_ingest_at REAL);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL,
  uuid TEXT, parent_uuid TEXT, ts REAL, role TEXT,
  is_sidechain INTEGER DEFAULT 0, model TEXT, thinking TEXT, text TEXT,
  input_tokens INTEGER, output_tokens INTEGER,
  cache_read_tokens INTEGER, cache_creation_tokens INTEGER, service_tier TEXT);
CREATE INDEX IF NOT EXISTS ix_messages_session ON messages(session_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_messages_uuid ON messages(uuid);
CREATE TABLE IF NOT EXISTS tool_calls (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, message_uuid TEXT, ts REAL,
  is_sidechain INTEGER DEFAULT 0, tool_use_id TEXT, tool_name TEXT,
  kind TEXT, target TEXT, server TEXT,
  input_summary TEXT, input_bytes INTEGER DEFAULT 0,
  is_error INTEGER, result_bytes INTEGER DEFAULT 0, denied INTEGER DEFAULT 0,
  error_snippet TEXT);
CREATE INDEX IF NOT EXISTS ix_tool_calls_session ON tool_calls(session_id);
CREATE INDEX IF NOT EXISTS ix_tool_calls_kind ON tool_calls(kind, target);
CREATE UNIQUE INDEX IF NOT EXISTS ix_tool_calls_tuid ON tool_calls(tool_use_id);
CREATE TABLE IF NOT EXISTS user_prompts (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, uuid TEXT, ts REAL,
  text TEXT, char_len INTEGER, norm TEXT);
CREATE INDEX IF NOT EXISTS ix_user_prompts_session ON user_prompts(session_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_user_prompts_uuid ON user_prompts(uuid);
CREATE INDEX IF NOT EXISTS ix_user_prompts_norm ON user_prompts(norm);
CREATE TABLE IF NOT EXISTS signals (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, message_uuid TEXT, ts REAL,
  signal_type TEXT, weight REAL DEFAULT 1.0, snippet TEXT);
CREATE INDEX IF NOT EXISTS ix_signals_session ON signals(session_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_signals_dedupe ON signals(message_uuid, signal_type);

-- Per-(session, transcript file) ingest cursor + the row keys that file
-- contributed (session_ingest.py). Subagent transcripts share their main
-- session's id, so cursors cannot live on session_logs alone.
CREATE TABLE IF NOT EXISTS ingest_files (
  session_id TEXT NOT NULL, path TEXT NOT NULL,
  cursor_bytes INTEGER NOT NULL DEFAULT 0, size INTEGER,
  row_keys TEXT, updated_at REAL, PRIMARY KEY(session_id, path));

-- LLM judge results, one per (session, scorer, instrument). human_label is the
-- calibration answer and survives a re-score (atlas_run_eval.py).
CREATE TABLE IF NOT EXISTS run_scores (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, scorer TEXT NOT NULL,
  ts REAL, session_ended_at REAL, status TEXT, label TEXT, score REAL,
  passed INTEGER, reason TEXT, root_cause_json TEXT, metrics_json TEXT,
  judge_model TEXT, rubric_version TEXT, plugin_version TEXT, cost_usd REAL,
  error TEXT, human_label TEXT, human_at REAL,
  UNIQUE(session_id, scorer, judge_model, rubric_version));
CREATE INDEX IF NOT EXISTS ix_run_scores_ended ON run_scores(session_ended_at);

-- Per-turn judgments (no writer since model scoring was removed). One row per
-- (session, assistant message, judgment); kind is noul|score|choice|metric.
CREATE TABLE IF NOT EXISTS turn_scores (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, message_uuid TEXT NOT NULL,
  ts REAL, judgment TEXT NOT NULL, kind TEXT, value REAL, label TEXT,
  confidence REAL, model TEXT, scored_at REAL, input_tokens INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS ix_turn_scores_key ON turn_scores(session_id, message_uuid, judgment);
CREATE INDEX IF NOT EXISTS ix_turn_scores_ts ON turn_scores(ts);

-- Lookup indexes the dashboard, miners and prune scans were full-scanning.
CREATE INDEX IF NOT EXISTS ix_events_run ON events(run_id);
CREATE INDEX IF NOT EXISTS ix_runs_session_started ON runs(session_id, started_at);
CREATE INDEX IF NOT EXISTS ix_messages_ts ON messages(ts);
CREATE INDEX IF NOT EXISTS ix_dispatches_run ON dispatches(run_id);
CREATE INDEX IF NOT EXISTS ix_tool_calls_ts ON tool_calls(ts);
"""


def atlas_home():
    """The one resolver for atlas state: ATLAS_HOME, else ~/.atlas."""
    return os.environ.get("ATLAS_HOME") or os.path.join(
        os.path.expanduser("~"), ".atlas"
    )


def db_path():
    return os.environ.get("ATLAS_DB") or os.path.join(atlas_home(), "atlas.db")


# Bump when init() gains DDL or a migration. A DB whose PRAGMA user_version is
# at least this skips all of it, so the per-tool-call hook pays one pragma read
# instead of ~30 CREATE IF NOT EXISTS statements and a dozen failing ALTERs.
SCHEMA_VERSION = 6

# Length of an improvement's before and after measurement windows (days).
IMPROVEMENT_WINDOW_DAYS = 14


def connect(path=None):
    path = path or db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # timeout= already installs the 5s busy handler; a PRAGMA busy_timeout is redundant.
    conn = sqlite3.connect(path, timeout=5.0)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def ensure_ingest_files(conn):
    """Create `ingest_files` on a connection that predates it, using the one DDL
    in SCHEMA. Cheap (no run backfill), so the per-transcript ingest path can
    call it on caller-supplied connections."""
    start = SCHEMA.index("CREATE TABLE IF NOT EXISTS ingest_files")
    conn.execute(SCHEMA[start : SCHEMA.index(";", start) + 1])


def _schema_current(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION


def _migrate_wave_id_text(conn):
    """dispatches.wave_id was INTEGER, but atlas_mux stores TEXT team ids in it.
    Rebuild the table with TEXT affinity, keeping every row (ints become '3').
    Fresh DBs already get TEXT from SCHEMA, so this is a no-op there."""
    cols = {
        r[1]: (r[2] or "").upper()
        for r in conn.execute("PRAGMA table_info(dispatches)")
    }
    if cols.get("wave_id") == "TEXT":
        return
    conn.executescript(
        "BEGIN;"
        "CREATE TABLE dispatches_new (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, ts REAL,"
        " agent_type TEXT, model TEXT, wave_id TEXT);"
        "INSERT INTO dispatches_new(id,run_id,ts,agent_type,model,wave_id)"
        " SELECT id,run_id,ts,agent_type,model,wave_id FROM dispatches;"
        "DROP TABLE dispatches;"
        "ALTER TABLE dispatches_new RENAME TO dispatches;"
        "COMMIT;"
    )


# (table, column, declaration) added after the table's first release. Fresh DBs
# get them from SCHEMA. friction_events role/gate_letter/tool_name have no
# DEFAULT, so pre-existing rows stay NULL.
_ADDED_COLUMNS = (
    ("runs", "kind", "TEXT DEFAULT 'orchestrator'"),
    ("runs", "orchestrating", "INTEGER DEFAULT 0"),
    ("runs", "used_worktrees", "INTEGER DEFAULT 0"),
    ("session_logs", "agent", "TEXT DEFAULT 'claude'"),
    ("tool_calls", "denied", "INTEGER DEFAULT 0"),
    ("tool_calls", "error_snippet", "TEXT"),
    ("improvements", "finding_id", "INTEGER"),
    ("improvements", "metric", "TEXT"),
    ("improvements", "baseline_value", "REAL"),
    ("improvements", "target_value", "REAL"),
    ("improvements", "measure_after_runs", "INTEGER"),
    ("improvements", "remeasured_at", "REAL"),
    ("improvements", "remeasured_value", "REAL"),
    ("improvements", "verdict", "TEXT"),
    ("improvements", "baseline_window_start", "REAL"),
    ("improvements", "baseline_window_end", "REAL"),
    ("improvements", "measurable_at", "REAL"),
    ("improvements", "remeasure_window_start", "REAL"),
    ("improvements", "remeasure_window_end", "REAL"),
    ("improvements", "verdict_reason", "TEXT"),
    ("findings", "fix_state", "TEXT DEFAULT 'none'"),
    ("findings", "fix_branch", "TEXT"),
    ("findings", "fix_worktree", "TEXT"),
    ("findings", "fix_target", "TEXT"),
    ("findings", "fix_log", "TEXT"),
    ("findings", "fix_attempts", "INTEGER DEFAULT 0"),
    ("findings", "fix_updated_at", "REAL"),
    ("friction_events", "role", "TEXT"),
    ("friction_events", "gate_letter", "TEXT"),
    ("friction_events", "tool_name", "TEXT"),
)


def _add_column(conn, table, column, decl):
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        conn.commit()
    except sqlite3.OperationalError as exc:
        # "duplicate column name" is the success path; anything else (e.g.
        # "database is locked") must stop init before user_version is stamped.
        if "duplicate column name" not in str(exc).lower():
            raise


def init(conn, backfill=True):
    """Create/migrate the schema. When PRAGMA user_version already matches, only
    the run-kind backfill can run (hooks that fire per tool call pass
    backfill=False: it scans `messages`, and only ingest changes its inputs)."""
    if _schema_current(conn):
        if backfill:
            backfill_run_kinds(conn, since=_recent_cutoff())
        return
    conn.executescript(SCHEMA)
    conn.commit()
    # Rows written before fixed windows were stored: the baseline was a sliding
    # window ending when it was recorded, so recompute the fixed window from that
    # recorded time (rows with a verdict are history). Runs once, in the call that
    # adds the columns.
    windows_missing = "baseline_window_start" not in {
        r[1] for r in conn.execute("PRAGMA table_info(improvements)")
    }
    # Idempotent column migrations for DBs created before a column existed. Fresh
    # DBs already have every column from SCHEMA. Only "duplicate column name" is
    # the success path; any other error (a locked DB) propagates so user_version
    # is never stamped over a half-applied migration.
    for _table, _col, _decl in _ADDED_COLUMNS:
        _add_column(conn, _table, _col, _decl)
    if windows_missing:
        conn.execute(
            "UPDATE improvements SET baseline_window_start=ts-?, "
            "baseline_window_end=ts, measurable_at=ts+? "
            "WHERE verdict IS NULL AND baseline_value IS NOT NULL "
            "AND ts IS NOT NULL",
            (IMPROVEMENT_WINDOW_DAYS * 86400, IMPROVEMENT_WINDOW_DAYS * 86400),
        )
        conn.commit()
    _migrate_wave_id_text(conn)
    # the table rebuild above drops dispatches' indexes; recreate it
    conn.execute("CREATE INDEX IF NOT EXISTS ix_dispatches_run ON dispatches(run_id)")
    conn.execute(
        f"PRAGMA user_version={SCHEMA_VERSION}"
    )  # int literal: pragmas take no params
    conn.commit()
    if backfill:
        backfill_run_kinds(conn, since=_recent_cutoff())


RECENT_BACKFILL_S = 2 * 86400


def _recent_cutoff(now=None):
    return (time.time() if now is None else now) - RECENT_BACKFILL_S


def backfill_run_kinds(conn, since=None):
    """Classify runs by message thread visibility: 'worker' when the session has
    messages but none non-sidechain, 'orchestrator' when it has any non-sidechain
    message. Sessions without messages are left alone. Idempotent. `since`
    (epoch seconds; runs.started_at is REAL epoch) restricts to runs started at
    or after it and uses ix_messages_session; None is the full maintenance pass."""
    if since is None:
        sub_where, run_where, args = "", "", ()
    else:
        sub_where = (
            " WHERE session_id IN (SELECT session_id FROM runs WHERE started_at >= ?)"
        )
        run_where = " AND started_at >= ?"
        args = (since, since)
    conn.execute(
        "UPDATE runs SET kind='worker' WHERE session_id IN ("
        "  SELECT session_id FROM messages" + sub_where +
        "  GROUP BY session_id HAVING COUNT(*) >= 1"
        "  AND SUM(CASE WHEN is_sidechain=0 THEN 1 ELSE 0 END) = 0)" + run_where,
        args,
    )
    conn.execute(
        "UPDATE runs SET kind='orchestrator' WHERE session_id IN ("
        "  SELECT session_id FROM messages" + sub_where +
        "  GROUP BY session_id"
        "  HAVING SUM(CASE WHEN is_sidechain=0 THEN 1 ELSE 0 END) >= 1)" + run_where,
        args,
    )
    conn.commit()


# table -> its time column. Every unbounded table with a time column is here;
# metrics (no time column; keyed by run) and findings (the user's triage ledger)
# are kept. session_logs/ingest_files age on last activity, not session start.
PRUNE_TABLES = {
    "messages": "ts",
    "tool_calls": "ts",
    "user_prompts": "ts",
    "turn_scores": "ts",
    "signals": "ts",
    "events": "ts",
    "dispatches": "ts",
    "friction_events": "ts",
    "runs": "started_at",
    "facets": "created_at",
    "session_logs": "last_ingest_at",
    "ingest_files": "updated_at",
}
PRUNE_BATCH = 20000


def retention_days(default=90):
    v = (os.environ.get("ATLAS_DB_RETENTION_DAYS") or "").strip().lower()
    if not v:
        return default
    if v in ("0", "off", "false", "no"):
        return 0
    try:
        return max(0, int(float(v)))
    except ValueError:
        return default


def prune_old(conn, days):
    """Delete raw rows older than `days` from the heavy mirror tables, in batches.
    Summary tables are kept. Returns {table: rows_deleted}; days<=0 is a no-op."""
    counts = {}
    if not days or days <= 0:
        return counts
    cutoff = time.time() - days * 86400
    iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(cutoff))
    have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for t, tcol in PRUNE_TABLES.items():
        if t not in have:
            continue
        cols = {r[1]: (r[2] or "").upper() for r in conn.execute("PRAGMA table_info(%s)" % t)}
        if tcol not in cols:
            continue
        if cols[tcol] in ("TEXT", "VARCHAR", "DATETIME"):
            cond = (
                "CASE WHEN typeof(%s)='text' AND %s GLOB '[0-9][0-9][0-9][0-9]-*' "
                "THEN %s < ? ELSE CAST(%s AS REAL) < ? END" % (tcol, tcol, tcol, tcol)
            )
            args = (iso, cutoff)
        else:
            cond = "%s < ?" % tcol
            args = (cutoff,)
        n = 0
        while True:
            cur = conn.execute(
                "DELETE FROM %s WHERE rowid IN (SELECT rowid FROM %s "
                "WHERE %s IS NOT NULL AND %s LIMIT %d)" % (t, t, tcol, cond, PRUNE_BATCH),
                args,
            )
            conn.commit()
            n += cur.rowcount
            if cur.rowcount < PRUNE_BATCH:
                break
        counts[t] = n
    return counts


def vacuum(conn):
    conn.commit()
    conn.execute("VACUUM")


def not_a_project_root(path, conn=None):
    """True for exactly $HOME, ~/Downloads and the bare temp roots (/tmp, system temp dir).
    Children (e.g. ~/Downloads/clippy) are real projects; write guards stop the junk.

    With `conn` (registration), a directory under a temp root is also rejected when that ledger
    is a durable one; a ledger that itself lives under a temp root (tests, sandboxes) takes it."""
    if not path:
        return False
    real = os.path.realpath(path)
    home = os.path.realpath(os.path.expanduser("~"))
    if real in (home, os.path.join(home, "Downloads")):
        return True
    temps = {
        os.path.realpath(t) for t in ("/tmp", "/var/folders", tempfile.gettempdir())
    }  # noqa: S108  # literal temp roots are the point
    if real in temps:
        return True
    if conn is None or not _under_any(real, temps):
        return False
    ledger = conn.execute("PRAGMA database_list").fetchone()[2]  # "" for :memory:
    return bool(ledger) and not _under_any(os.path.realpath(ledger), temps)


_PROJECT_MARKERS = (
    ".git",
    ".claude",
    ".atlas",
    "package.json",
    "pyproject.toml",
    "Cargo.toml",
    "go.mod",
    "CLAUDE.md",
    "AGENTS.md",
)


def is_existing_project(path):
    """True when `path` already carries a project marker (.git, .atlas, package.json ...) and is not
    a non-project root. Hooks use it before creating .atlas/ so a plain directory is never turned
    into a project (.atlas is itself a marker, so a stray write arms gates and channels there)."""
    if not path or not_a_project_root(path):
        return False
    return any(os.path.exists(os.path.join(path, m)) for m in _PROJECT_MARKERS)


def register_project(conn, root_path, name=None, stack=None):
    """Register a project root; returns its id, or None (no-op) for non-project roots."""
    if not_a_project_root(root_path, conn):
        return None
    now = time.time()
    conn.execute(
        "INSERT INTO projects(root_path,name,stack,first_seen,last_seen) "
        "VALUES(?,?,?,?,?) ON CONFLICT(root_path) DO UPDATE SET last_seen=?, "
        "name=COALESCE(?,name), stack=COALESCE(?,stack)",
        (root_path, name, stack, now, now, now, name, stack),
    )
    conn.commit()
    return conn.execute(
        "SELECT id FROM projects WHERE root_path=?", (root_path,)
    ).fetchone()[0]


def start_run(conn, project_id, session_id, task_summary=None, model=None):
    """Open a run for the session, or return the id of the one already open.

    The existence check and the insert are ONE statement, so concurrent callers
    (omp fires `begin` from session_start and before_agent_start as separate
    processes) cannot both insert: SQLite serializes writers, and the loser's
    NOT EXISTS sees the winner's row. A finalized run (ended_at set) does not
    block a new one."""
    cur = conn.execute(
        "INSERT INTO runs(project_id,session_id,started_at,task_summary,model) "
        "SELECT ?,?,?,?,? WHERE NOT EXISTS "
        "(SELECT 1 FROM runs WHERE session_id=? AND ended_at IS NULL)",
        (project_id, session_id, time.time(), task_summary, model, session_id),
    )
    conn.commit()
    if cur.rowcount == 1:
        return cur.lastrowid
    return current_run_id(conn, session_id)


def current_run_id(conn, session_id):
    row = conn.execute(
        "SELECT id FROM runs WHERE session_id=? AND ended_at IS NULL "
        "ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    return row[0] if row else None


def latest_run_id(conn, session_id):
    """Most recent run for a session, open OR closed. Unlike current_run_id this
    still resolves after the Stop hook has finalized the run, so the post-ingest
    metric derivation can attach to it regardless of hook ordering."""
    row = conn.execute(
        "SELECT id FROM runs WHERE session_id=? ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    return row[0] if row else None


def mark_orchestrating(conn, session_id, cwd=None):
    """Flag this session's run as a real atlas orchestration run. Idempotent.
    Creates a run if none exists yet (e.g. the boot hook has not fired).
    Optionally writes an advisory sentinel under <cwd>/.atlas/.run/."""
    rid = current_run_id(conn, session_id) or latest_run_id(conn, session_id)
    if rid is None:
        base = atlas_paths.project_root(cwd)
        pid = register_project(conn, base, os.path.basename(base))
        if pid is None:
            return None
        rid = start_run(conn, pid, session_id)
    conn.execute("UPDATE runs SET orchestrating=1 WHERE id=?", (rid,))
    conn.commit()
    if cwd:
        _write_orchestration_sentinel(cwd)
    return rid


def mark_used_worktrees(conn, session_id):
    """Record that this run dispatched an agent with isolation="worktree".

    Scoping the gate's worktree check to this flag is the whole point: a gate
    that blocks on any tree `git worktree list` reports would fire on the user's
    own long-lived trees, and a gate with false positives is one people learn to
    ignore. No-op when there is no run yet."""
    rid = current_run_id(conn, session_id) or latest_run_id(conn, session_id)
    if rid is None:
        return None
    conn.execute("UPDATE runs SET used_worktrees=1 WHERE id=?", (rid,))
    conn.commit()
    return rid


def run_used_worktrees(conn, session_id):
    """True when this session's current-or-latest run dispatched an isolated writer."""
    rid = current_run_id(conn, session_id) or latest_run_id(conn, session_id)
    if rid is None:
        return False
    row = conn.execute("SELECT used_worktrees FROM runs WHERE id=?", (rid,)).fetchone()
    return bool(row and row[0])


def reopen_run(conn, session_id):
    """Open the session's last run again, for a turn that goes on after a refused Stop. Its id, or None without a run."""
    rid = latest_run_id(conn, session_id)
    if rid is not None:
        conn.execute("UPDATE runs SET ended_at=NULL WHERE id=?", (rid,))
        conn.commit()
    return rid


def is_orchestrating(conn, session_id):
    """True when this session's current-or-latest run is flagged orchestrating."""
    rid = current_run_id(conn, session_id) or latest_run_id(conn, session_id)
    if rid is None:
        return False
    row = conn.execute("SELECT orchestrating FROM runs WHERE id=?", (rid,)).fetchone()
    return bool(row and row[0])


def _project_root_for_sentinel(cwd):
    """Project root for runtime state: delegates to atlas_paths so the sentinel
    lands next to the board and findings, never in a subdirectory."""
    return atlas_paths.project_root(cwd)


def _write_orchestration_sentinel(cwd):
    """Advisory only. Never read for gating; a stale file must not enable a gate."""
    try:
        root = _project_root_for_sentinel(cwd)
        if not is_existing_project(root):
            return
        run_dir = os.path.join(root, ".atlas", ".run")
        os.makedirs(run_dir, exist_ok=True)
        with open(os.path.join(run_dir, "atlas-orchestrate.active"), "w") as f:
            f.write(str(time.time()))
    except Exception:
        pass  # sentinel is best-effort


def current_or_last_run_id(conn, session_id):
    """Active run if one exists (ended_at IS NULL), otherwise the most recent
    run for this session regardless of ended_at. Returns None only when the
    session has no run at all. Use this when a dispatch may arrive after
    finalize_run has closed the run -- the finalized row is still the right
    target for attribution."""
    row = conn.execute(
        "SELECT id FROM runs WHERE session_id=? AND ended_at IS NULL "
        "ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    if row:
        return row[0]
    row = conn.execute(
        "SELECT id FROM runs WHERE session_id=? ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    return row[0] if row else None


def log_event(conn, run_id, tool, context, is_inline_op, path=None):
    cur = conn.execute(
        "INSERT INTO events(run_id,ts,tool,context,is_inline_op,path) "
        "VALUES(?,?,?,?,?,?)",
        (run_id, time.time(), tool, context, int(is_inline_op), path),
    )
    conn.commit()
    return cur.lastrowid


DEFAULT_AGENT_TYPE = "general-purpose"
_AGENT_KEYS = ("subagent_type", "agent", "agent_type", "type")


def resolve_agent_type(tinput, default=DEFAULT_AGENT_TYPE):
    """Real agent name of a Task/Agent dispatch input. Claude uses
    `subagent_type`; omp/other shapes use `agent`/`agent_type`/`type`, at the top
    level or on the first batched `tasks[]` item that names one. A blank value
    is skipped, never recorded; `default` only when the dispatch names none (a
    genuine default Task)."""
    if not isinstance(tinput, dict):
        return default
    items = [tinput] + [i for i in (tinput.get("tasks") or []) if isinstance(i, dict)]
    for item in items:
        for k in _AGENT_KEYS:
            v = item.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return default


_MODEL_FAMILIES = ("opus", "sonnet", "haiku")
WAVE_GAP_S = (
    10.0  # spawns further apart than this start a new wave
)


def normalize_model(model):
    """Alias family of a model id, so one model is one value in `dispatches.model`:
    `anthropic/claude-sonnet-5-5:medium` -> `sonnet`. A provider prefix and a
    `:thinking` suffix are dropped; an id with no known family is kept as given
    (minus those two decorations), and blank stays None."""
    m = (model or "").strip()
    if not m:
        return None
    bare = m.rsplit("/", 1)[-1].split(":", 1)[0].lower()
    return next((f for f in _MODEL_FAMILIES if f in bare), bare or None)


def next_wave_id(conn, run_id, now=None):
    """Wave id for an Agent/Task dispatch: the previous dispatch's wave when it
    landed within WAVE_GAP_S (same spawn burst, as the band counts waves), else
    the run's next `w<n>`. Team waves keep the id atlas_mux gave them."""
    now = time.time() if now is None else now
    last = conn.execute(
        "SELECT ts, wave_id FROM dispatches WHERE run_id=? ORDER BY id DESC LIMIT 1",
        (run_id,),
    ).fetchone()
    if last and last[1] and now - (last[0] or 0) <= WAVE_GAP_S:
        return str(last[1])
    n = conn.execute(
        "SELECT COUNT(DISTINCT wave_id) FROM dispatches WHERE run_id=? AND wave_id LIKE 'w%'",
        (run_id,),
    ).fetchone()[0]
    return f"w{n + 1}"


def canonical_agent_type(agent_type):
    """One spelling per role: claude reports `atlas:implementer`, omp reports
    `implementer`. A leading `atlas:` is dropped; other plugin prefixes stay."""
    t = (agent_type or "").strip()
    return t[len("atlas:") :] if t.startswith("atlas:") else t


def log_dispatch(conn, run_id, agent_type, model=None, wave_id=None):
    """Record one dispatch. A blank agent_type (an unnamed default Task) is
    stored as DEFAULT_AGENT_TYPE, never ''; `atlas:` is stripped
    (canonical_agent_type). The model is stored as its alias family
    (normalize_model)."""
    agent_type = canonical_agent_type(agent_type) or DEFAULT_AGENT_TYPE
    conn.execute(
        "INSERT INTO dispatches(run_id,ts,agent_type,model,wave_id) VALUES(?,?,?,?,?)",
        (
            run_id,
            time.time(),
            agent_type,
            normalize_model(model),
            None if wave_id is None else str(wave_id),
        ),
    )
    eid = log_event(conn, run_id, agent_type, "main", 0)
    return eid


def record_recall(conn, run_id, hit):
    """Record a memory-recall outcome from the engine Orient step. hit=True increments
    recall_hits (the memory lookup returned a usable lesson); hit=False increments
    recall_misses (the lookup ran but returned nothing usable). Creates the run's metrics
    row if absent. Touches only the recall columns - the derive_run_metrics upsert omits
    them - so recall survives every mirror-refresh derive cycle."""
    col = "recall_hits" if hit else "recall_misses"
    # `col` is one of two fixed internal literals, never user input - safe to interpolate.
    conn.execute(
        "INSERT INTO metrics(run_id,%s) VALUES(?,1) "
        "ON CONFLICT(run_id) DO UPDATE SET %s=COALESCE(%s,0)+1" % (col, col, col),
        (run_id,),
    )
    conn.commit()


# A URI-scheme path (`agent://Foo` IRC messages, `xd://tool` device calls,
# `proc://`, `local://`, `artifact://`, `mcp://`, ...) is a harness message
# routed through a Write/Edit tool call, not a file. It is never target code, so
# the tripwire, the inline-op counter and the completion gate all share this one
# notion. `://` is required: a Windows drive path (`C:\repo\a.py`) has no `//`.
from atlas_lazyre import lre  # noqa: E402
_URI_PATH = lre(r"^[A-Za-z][A-Za-z0-9+.-]*://")


def is_uri_path(path):
    """True when `path` is a URI (`scheme://...`), not a filesystem path."""
    return bool(path) and _URI_PATH.match(str(path)) is not None


PROMPT_BOUNDARY_TOOL = "UserPrompt"


def mark_prompt_boundary(conn, session_id):
    """Record a user-prompt boundary for the session's run. It is a non-inline event
    (is_inline_op=0), the same marker a dispatch leaves, so both inline-op counters
    below restart at each user prompt: the threshold polices drift within one turn,
    not across a whole session. No run yet -> nothing to reset, returns None."""
    rid = current_or_last_run_id(conn, session_id)
    if rid is None:
        return None
    return log_event(conn, rid, PROMPT_BOUNDARY_TOOL, "main", 0)


def inline_ops_since_last_dispatch(conn, run_id):
    last = conn.execute(
        "SELECT COALESCE(MAX(id),0) FROM events WHERE run_id=? AND is_inline_op=0",
        (run_id,),
    ).fetchone()[0]
    return conn.execute(
        "SELECT COUNT(*) FROM events WHERE run_id=? AND is_inline_op=1 AND id>?",
        (run_id, last),
    ).fetchone()[0]


def unsanctioned_inline_ops_since_last_dispatch(conn, run_id):
    """inline_ops_since_last_dispatch, minus the orchestrator's sanctioned writes.

    The tripwire's deny tier exists to stop an orchestrator from doing the WORK
    inline. But the completion gate explicitly requires the orchestrator to write
    docs/ and .atlas/ records itself at closeout -- counting those against the
    inline budget would deny the very remediation the gate just ordered.

    Excluded: Edit/Write/MultiEdit/NotebookEdit whose path is under docs/ or
    .atlas/, or is a URI (`agent://`, `xd://`, ...: IRC and device calls the
    harness routes through a Write, which are not file edits). NOT excluded: any
    op with no path (all Bash), because 'unknown path' is the largest inline
    surface there is and exempting it would empty the counter.
    """
    last = conn.execute(
        "SELECT COALESCE(MAX(id),0) FROM events WHERE run_id=? AND is_inline_op=0",
        (run_id,),
    ).fetchone()[0]
    return conn.execute(
        "SELECT COUNT(*) FROM events WHERE run_id=? AND is_inline_op=1 AND id>? "
        "AND NOT (tool IN ('Edit','Write','MultiEdit','NotebookEdit') AND path IS NOT NULL AND ("
        "  path LIKE 'docs/%' OR path LIKE '%/docs/%'"
        "  OR path LIKE '.atlas/%' OR path LIKE '%/.atlas/%'"
        "  OR path LIKE '%://%'))",
        (run_id, last),
    ).fetchone()[0]


READ_OP = 2  # events.is_inline_op for a lead's read-only call: counted apart from edits, never a dispatch marker


def read_ops_since_last_dispatch(conn, run_id):
    """Read-only inline calls (is_inline_op=READ_OP) since the last dispatch or prompt boundary."""
    last = conn.execute(
        "SELECT COALESCE(MAX(id),0) FROM events WHERE run_id=? AND is_inline_op=0",
        (run_id,),
    ).fetchone()[0]
    return conn.execute(
        "SELECT COUNT(*) FROM events WHERE run_id=? AND is_inline_op=? AND id>?",
        (run_id, READ_OP, last),
    ).fetchone()[0]


ORCHESTRATOR_IDLE_S = 86400


def reap_stale_worker_runs(conn, now=None, idle_s=3600, orchestrator_idle_s=ORCHESTRATOR_IDLE_S):
    """Close runs nothing finalized. Subagent sessions never fire the orchestrator Stop hook
    (the only finalize_run caller), so a worker run stays open forever; an orchestrator whose
    session died without a Stop does too. Runs carry no pid, so "dead" means no event or message
    for idle_s (workers) or orchestrator_idle_s (orchestrators, default 24h: a lead may sit idle
    for hours and still Stop, and finalize_run simply overwrites ended_at). ended_at is the
    last activity, not now. Returns rows closed."""
    now = time.time() if now is None else now
    before = conn.total_changes
    conn.execute(
        "WITH a AS (SELECT r.id, r.started_at, COALESCE(r.kind,'orchestrator')='worker' AS w, "
        "MAX(r.started_at, "
        "COALESCE((SELECT MAX(ts) FROM events WHERE run_id=r.id),0), "
        "COALESCE((SELECT MAX(ts) FROM messages WHERE session_id=r.session_id),0)) AS last "
        "FROM runs r WHERE r.ended_at IS NULL AND r.started_at IS NOT NULL) "
        "UPDATE runs SET ended_at=(SELECT last FROM a WHERE a.id=runs.id), "
        "wall_clock_s=COALESCE(wall_clock_s,(SELECT last-started_at FROM a WHERE a.id=runs.id)) "
        "WHERE id IN (SELECT id FROM a WHERE last<CASE WHEN w THEN ? ELSE ? END)",
        (now - idle_s, now - orchestrator_idle_s),
    )
    conn.commit()
    return conn.total_changes - before


def finalize_run(conn, run_id, wall_clock_s=None):
    # Default the wall clock to the run's own elapsed time. Callers (the Stop
    # hook) rarely have a precomputed duration, and a NULL here is why
    # wall_clock_s was empty on every historical run.
    if wall_clock_s is None:
        started = conn.execute(
            "SELECT started_at FROM runs WHERE id=?", (run_id,)
        ).fetchone()
        if started and started[0] is not None:
            wall_clock_s = max(0.0, time.time() - started[0])
    inline = conn.execute(
        "SELECT COUNT(*) FROM events WHERE run_id=? AND is_inline_op=1",
        (run_id,),
    ).fetchone()[0]
    disp = conn.execute(
        "SELECT COUNT(*) FROM dispatches WHERE run_id=?", (run_id,)
    ).fetchone()[0]
    conn.execute(
        "UPDATE runs SET ended_at=?, wall_clock_s=? WHERE id=?",
        (time.time(), wall_clock_s, run_id),
    )
    conn.execute(
        "INSERT INTO metrics(run_id,inline_ops,dispatches,wall_clock_s) "
        "VALUES(?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET inline_ops=?, "
        "dispatches=?, wall_clock_s=?",
        (run_id, inline, disp, wall_clock_s, inline, disp, wall_clock_s),
    )
    conn.commit()


def run_metrics(conn, run_id):
    cur = conn.execute("SELECT * FROM metrics WHERE run_id=?", (run_id,))
    row = cur.fetchone()
    if not row:
        return {}
    cols = [c[0] for c in cur.description]
    return dict(zip(cols, row))


def is_shipping_agent(agent_type):
    """True for dispatch agent_types that ship code changes (Law 5 implementers).

    Covers the canonical atlas:implementer plus the generalist/bare types an
    orchestrator can dispatch to ship code: general-purpose, fork, and a bare
    'Agent'. Read-only/analysis types (explorer, planner, docs-curator,
    completeness-critic, Code Reviewer, etc.) are NOT shipping agents -- only
    true implementers count, so an orchestrator cannot escape the verifier gate
    by dispatching a generalist instead of atlas:implementer.
    """
    if not agent_type:
        return False
    t = agent_type.lower()
    if "implementer" in t:
        return True
    return t in {"general-purpose", "fork", "agent"}


def _coverage_counts(agent_types):
    """(implementers, verifiers) among agent_types (iterable of strings, one per
    dispatch). Matching is case-insensitive on the canonical type:
      implementer-class: contains 'implementer' (atlas:implementer and
                         domain-prefixed specialists). Generalists (general-purpose,
                         fork, Agent, Explore, Plan, ...) and read-only roles
                         (explorer, planner, verifier, critics, docs-*) ship
                         nothing the verifier gate can pair, so they stay out of
                         the denominator.
      verifier-class:    contains 'verifier' or 'validator'."""
    impl = ver = 0
    for a in agent_types:
        t = canonical_agent_type(a).lower()
        if "implementer" in t:
            impl += 1
        elif "verifier" in t or "validator" in t:
            ver += 1
    return impl, ver


# events.tool for a `verified` finding (atlas_finding.py): work verified by a test run has no verifier dispatch
VERIFIED_EVENT = "finding:verified"


def _run_coverage_counts(conn, where="", args=()):
    """(implementers, verifications) for the runs matched by `where` (a WHERE clause
    on run_id; "" = every run). Implementers and verifier dispatches come from
    `dispatches`, whose agent_type is recorded at dispatch time (the reliable source;
    tool_calls targets suffer a ~99% key-mismatch against real agent names). Each
    finding verified in a run adds one verification, however often it is re-stamped."""
    impl, ver = _coverage_counts(
        a for (a,) in conn.execute("SELECT agent_type FROM dispatches" + where, args)
    )
    ver += conn.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT run_id, context FROM events%s %s tool=?)"
        % (where, "AND" if where else "WHERE"),
        (*args, VERIFIED_EVENT),
    ).fetchone()[0]
    return impl, ver


def verifier_coverage(conn, runs_sql=None, args=()):
    """THE verifier-coverage number: (verifier-class dispatches + verified findings)
    / implementer-class dispatches, pooled over the runs selected by `runs_sql` (a SELECT of run ids,
    e.g. "SELECT id FROM runs WHERE ..."; None = every run), capped at 1.0.
    None when there is no implementer-class dispatch (nothing shipped, coverage not
    applicable). Dispatch types are canonicalized, so rows written before the
    `atlas:` prefix was stripped still count."""
    where = " WHERE run_id IN (%s)" % runs_sql if runs_sql else ""
    impl, ver = _run_coverage_counts(conn, where, args)
    return min(1.0, ver / impl) if impl else None


def run_started_at(conn, run_id):
    """Epoch seconds the run began, or None. The completion gate uses this to ask
    whether a findings.json verdict was written during THIS run rather than
    inherited from an earlier one."""
    try:
        row = conn.execute(
            "SELECT started_at FROM runs WHERE id=?", (run_id,)
        ).fetchone()
        return row[0] if row else None
    except Exception:
        return None


def unpaired_implementer_dispatches(conn, run_id):
    """Implementer dispatches beyond the verifier dispatches available to check them
    for a run: max(0, implementers - verifiers). The completion gate consumes this to
    flag shipping work that never got an independent verification pass. Unlike the
    coverage metric this still counts generalists (is_shipping_agent), so an
    orchestrator cannot dodge the gate by dispatching general-purpose."""
    rows = [a for (a,) in conn.execute("SELECT agent_type FROM dispatches WHERE run_id=?", (run_id,))]
    impl = sum(1 for a in rows if is_shipping_agent(canonical_agent_type(a)))
    _, ver = _coverage_counts(rows)
    return max(0, impl - ver)


_WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# SQL filter on tool_calls: a call that errored or was denied changed no file. NULL (result not ingested
# yet) still counts.
TOOK_EFFECT = "COALESCE(is_error,0)=0 AND COALESCE(denied,0)=0"


def run_changed_paths(conn, run_id):
    """File paths this run's OWN activity actually wrote -- the completion gate's
    run-scoped replacement for diffing the whole working tree, which cannot tell
    a file this run touched from one left dirty by an earlier session.

    Combines two existing signals rather than inventing a new one:
      - `events`: Edit/Write/MultiEdit/NotebookEdit ops on the main thread, logged by
        dispatch_tripwire's PostToolUse hook with a clean `path` column.
      - `tool_calls`: the same tool names from ANY thread (including dispatched
        subagents' sidechain work, which dispatch_tripwire never sees since it
        only fires on the main session's own tool calls), scoped to this run's
        session and its [started_at, ended_at] window, with the path recovered
        from the scrubbed `input_summary` JSON written at transcript-ingest time.

    Returns a de-duplicated list of path strings. Fails open to [] on any DB
    error -- callers must treat "unknown" the same as "nothing changed" so a
    read failure here can never turn into a false block.
    """
    try:
        row = conn.execute(
            "SELECT session_id, started_at, ended_at FROM runs WHERE id=?",
            (run_id,),
        ).fetchone()
        if not row:
            return []
        session_id, started_at, ended_at = row
        paths = set()
        placeholders = ",".join("?" for _ in _WRITE_TOOLS)
        for (path,) in conn.execute(
            "SELECT DISTINCT path FROM events WHERE run_id=? AND tool IN "
            f"({placeholders}) AND path IS NOT NULL",
            (run_id, *_WRITE_TOOLS),
        ):
            if path and not is_uri_path(path):
                paths.add(path)
        if session_id:
            end = ended_at if ended_at is not None else time.time()
            start = started_at or 0
            rows = conn.execute(
                "SELECT input_summary FROM tool_calls WHERE session_id=? "
                f"AND tool_name IN ({placeholders}) AND ts>=? AND ts<=? AND {TOOK_EFFECT}",
                (session_id, *_WRITE_TOOLS, start, end),
            ).fetchall()
            for (summary,) in rows:
                if not summary:
                    continue
                try:
                    file_path = json.loads(summary).get("file_path")
                except Exception:
                    continue
                if file_path and not is_uri_path(file_path):
                    paths.add(file_path)
        return list(paths)
    except Exception:
        return []


def derive_run_metrics(conn, run_id, session_id, window_s=10.0):
    """Compute the run-health columns that no live hook can fill, from the
    transcript mirror, and write them onto the metrics row. Fills the columns
    that were previously always NULL:

      est_context_tokens - peak orchestrator context = max(input+cache_read) over
                           main-thread (non-sidechain) messages this session.
      verifier_coverage  - (verifier-type dispatches + verified findings) /
                           implementer-type dispatches (_run_coverage_counts),
                           capped at 1.0; None when zero implementer dispatches
                           (no shipping change = coverage not applicable).
      parallel_waves     - count of dispatch clusters (>=2 agent dispatches inside
                           a `window_s` window). Approximate - timestamp-based.
      in_flight_peak     - max agent dispatches inside any `window_s` window.
      wall_clock_s       - session span from the mirror, if not already set.

    recall_hits / recall_misses are intentionally NOT derived: deciding whether a
    memory result was actually usable is a semantic judgment, not a count. They
    stay NULL and are filled by the sextant skill when it reads the messages.
    Returns the computed dict."""
    peak = conn.execute(
        "SELECT MAX(COALESCE(input_tokens,0)+COALESCE(cache_read_tokens,0)) "
        "FROM messages WHERE session_id=? AND is_sidechain=0",
        (session_id,),
    ).fetchone()[0]
    impl, ver = _run_coverage_counts(conn, " WHERE run_id=?", (run_id,))
    coverage = min(1.0, ver / impl) if impl else None  # == verifier_coverage for one run
    ts = [
        r[0]
        for r in conn.execute(
            "SELECT ts FROM tool_calls WHERE session_id=? AND kind='agent' "
            "AND ts IS NOT NULL ORDER BY ts",
            (session_id,),
        ).fetchall()
    ]
    in_flight_peak, parallel_waves = _dispatch_waves(ts, window_s)
    span = conn.execute(
        "SELECT ended_at-started_at FROM session_logs WHERE session_id=? "
        "AND started_at IS NOT NULL AND ended_at IS NOT NULL",
        (session_id,),
    ).fetchone()
    wall = span[0] if span else None
    # finalize_run's dispatches count is a one-shot snapshot taken at the first
    # Stop hook; dispatches landing in later turns of the same session (via the
    # dispatch_tripwire last-run fallback) never reach it. Recompute here so the
    # metrics row reflects every dispatch row ingested by the time this runs.
    disp = conn.execute(
        "SELECT COUNT(*) FROM dispatches WHERE run_id=?", (run_id,)
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO metrics(run_id,est_context_tokens,parallel_waves,"
        "in_flight_peak,verifier_coverage,wall_clock_s,dispatches) VALUES(?,?,?,?,?,?,?) "
        "ON CONFLICT(run_id) DO UPDATE SET est_context_tokens=excluded.est_context_tokens,"
        "parallel_waves=excluded.parallel_waves,in_flight_peak=excluded.in_flight_peak,"
        "verifier_coverage=excluded.verifier_coverage,"
        # finalize_run's elapsed time is authoritative; the transcript-span value
        # derived here only fills a wall_clock that finalize never set (e.g. a
        # backfill-only session). Existing value wins, so derive never clobbers it.
        "wall_clock_s=COALESCE(wall_clock_s,excluded.wall_clock_s),"
        "dispatches=excluded.dispatches",
        (run_id, peak, parallel_waves, in_flight_peak, coverage, wall, disp),
    )
    # Classify run kind from message thread visibility. Only act when at least
    # one message is ingested; sessions with no messages stay 'orchestrator'.
    total_msgs = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE session_id=?",
        (session_id,),
    ).fetchone()[0]
    if total_msgs >= 1:
        main_msgs = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE session_id=? AND is_sidechain=0",
            (session_id,),
        ).fetchone()[0]
        kind = "worker" if main_msgs == 0 else "orchestrator"
        conn.execute("UPDATE runs SET kind=? WHERE id=?", (kind, run_id))
    conn.commit()
    return {
        "est_context_tokens": peak,
        "verifier_coverage": coverage,
        "parallel_waves": parallel_waves,
        "in_flight_peak": in_flight_peak,
        "wall_clock_s": wall,
    }


def _dispatch_waves(sorted_ts, window_s):
    """(in_flight_peak, parallel_waves) from sorted dispatch timestamps using a
    sliding window. A wave is a window holding >=2 dispatches."""
    if not sorted_ts:
        return 0, 0
    peak, waves, j = 1, 0, 0
    counted = [False] * len(sorted_ts)
    for i in range(len(sorted_ts)):
        while sorted_ts[i] - sorted_ts[j] > window_s:
            j += 1
        size = i - j + 1
        peak = max(peak, size)
        if size >= 2 and not counted[j]:
            waves += 1
            for k in range(j, i + 1):
                counted[k] = True
    return peak, waves


IMPROVEMENT_REMEASURE_COLUMNS = (
    "finding_id",
    "metric",
    "baseline_value",
    "target_value",
    "measure_after_runs",
    "remeasured_at",
    "remeasured_value",
    "verdict",
    "baseline_window_start",
    "baseline_window_end",
    "measurable_at",
    "remeasure_window_start",
    "remeasure_window_end",
    "verdict_reason",
)


def record_improvement(conn, run_id, dimension, baseline, target, note, **fields):
    """Log one improvement note for a run. Optional keyword fields
    (IMPROVEMENT_REMEASURE_COLUMNS) link it to a finding and track a later
    remeasure; every one defaults to NULL when omitted, so pre-existing call
    sites are unaffected."""
    extra_vals = [fields.get(c) for c in IMPROVEMENT_REMEASURE_COLUMNS]
    cur = conn.execute(
        "INSERT INTO improvements(run_id,ts,dimension,baseline,target,note,"
        + ",".join(IMPROVEMENT_REMEASURE_COLUMNS)
        + ") VALUES(?,?,?,?,?,?,"
        + ",".join("?" for _ in IMPROVEMENT_REMEASURE_COLUMNS)
        + ")",
        (
            run_id,
            fields["ts"] if fields.get("ts") is not None else time.time(),
            dimension,
            baseline,
            target,
            note,
            *extra_vals,
        ),
    )
    conn.commit()
    return cur.lastrowid


def pending_remeasures(conn, limit=50):
    """Improvements flagged for remeasurement (measure_after_runs set) that
    have not yet been remeasured, oldest first. Thin selection only --
    deciding whether enough runs have elapsed since is the doctor's job."""
    return _rows(
        conn.execute(
            "SELECT * FROM improvements WHERE measure_after_runs IS NOT NULL "
            "AND remeasured_at IS NULL ORDER BY ts ASC LIMIT ?",
            (limit,),
        )
    )


def close_unmeasurable_improvements(conn, older_than_days=30, now=None):
    """Mark verdict-less improvements that can never be remeasured (no metric or
    no baseline_value) and are older than `older_than_days` as 'unmeasurable'.
    Returns the row count."""
    now = time.time() if now is None else now
    cur = conn.execute(
        "UPDATE improvements SET verdict='unmeasurable', remeasured_at=?, "
        "verdict_reason=CASE WHEN metric IS NULL THEN 'legacy row: no metric recorded' "
        "ELSE 'no baseline value recorded' END "
        "WHERE verdict IS NULL AND (metric IS NULL OR baseline_value IS NULL) AND ts < ?",
        (now, now - older_than_days * 86400),
    )
    conn.commit()
    return cur.rowcount


def set_improvement_remeasure(
    conn,
    improvement_id,
    remeasured_value,
    verdict,
    remeasured_at=None,
    window_start=None,
    window_end=None,
    reason=None,
):
    """Record a remeasurement's result: the fresh metric value, the
    improved|no_change|regressed verdict, and when it was taken (defaults to
    now). This is what turns a baseline into an actually-measured outcome.
    `window_start`/`window_end` record the after-window the value came from."""
    conn.execute(
        "UPDATE improvements SET remeasured_value=?, verdict=?, remeasured_at=?, "
        "remeasure_window_start=?, remeasure_window_end=?, "
        "verdict_reason=? WHERE id=?",
        (
            remeasured_value,
            verdict,
            remeasured_at if remeasured_at is not None else time.time(),
            window_start,
            window_end,
            reason,
            improvement_id,
        ),
    )
    conn.commit()


# --- chronicle/insights: facets, friction, findings ---------------------------

FACET_COLUMNS = (
    "project_id",
    "created_at",
    "message_count",
    "user_prompt_count",
    "tool_call_count",
    "error_count",
    "dispatch_count",
    "verifier_coverage",
    "wall_clock_s",
    "edit_count",
    "read_count",
    "gate_block_count",
    "correction_count",
    "enriched_at",
    "underlying_goal",
    "outcome",
    "session_type",
    "primary_success",
    "friction_detail",
    "brief_summary",
    "goal_categories_json",
    "friction_counts_json",
    "user_satisfaction",
    "claude_helpfulness",
)


TURN_SCORE_COLUMNS = (
    "ts",
    "kind",
    "value",
    "label",
    "confidence",
    "model",
    "scored_at",
    "input_tokens",
)


def upsert_turn_score(conn, session_id, message_uuid, judgment, **fields):
    """Insert or replace one turn judgment, idempotent on
    (session_id, message_uuid, judgment). Unknown fields are ignored."""
    fields.setdefault("scored_at", time.time())
    vals = [fields.get(c) for c in TURN_SCORE_COLUMNS]
    conn.execute(
        "INSERT INTO turn_scores(session_id,message_uuid,judgment,"
        + ",".join(TURN_SCORE_COLUMNS)
        + ") VALUES(?,?,?,"
        + ",".join("?" for _ in TURN_SCORE_COLUMNS)
        + ") ON CONFLICT(session_id,message_uuid,judgment) DO UPDATE SET "
        + ",".join(f"{c}=excluded.{c}" for c in TURN_SCORE_COLUMNS),
        (session_id, message_uuid, judgment, *vals),
    )
    conn.commit()


# One spelling per `facets.outcome` meaning, applied at write time by
# `atlas_doctor.py --enrich-facet`. Keys are the older spellings.
OUTCOMES = ("success", "partial", "failed", "blocked", "unclear", "uningested")
_OUTCOME_SYNONYMS = {
    "achieved": "success",
    "fully_achieved": "success",
    "mostly_achieved": "partial",
    "partially_achieved": "partial",
    "not_achieved": "failed",
    "unknown": "unclear",
}


def canonical_outcome(value):
    """The OUTCOMES member for `value`, or None when it is not a known outcome."""
    v = str(value).strip().lower()
    v = _OUTCOME_SYNONYMS.get(v, v)
    return v if v in OUTCOMES else None


def upsert_facet(conn, session_id, **fields):
    """Insert or update the per-session qualitative facet row. Only keys
    passed in `fields` are written; absent keys keep their stored value
    (COALESCE), matching upsert_session_log's semantics. `created_at` is
    set to now only on INSERT; on UPDATE it keeps the stored value unless
    the caller passes one explicitly."""
    supplied = fields.get("created_at")
    fields["created_at"] = supplied if supplied is not None else time.time()
    vals = [fields.get(c) for c in FACET_COLUMNS]
    conn.execute(
        "INSERT INTO facets(session_id," + ",".join(FACET_COLUMNS) + ") "
        "VALUES(?," + ",".join("?" for _ in FACET_COLUMNS) + ") "
        "ON CONFLICT(session_id) DO UPDATE SET "
        + ",".join(
            "created_at=COALESCE(?,created_at)"
            if c == "created_at"
            else f"{c}=COALESCE(excluded.{c},{c})"
            for c in FACET_COLUMNS
        ),
        (session_id, *vals, supplied),
    )
    conn.commit()


def pending_facets(conn, limit=50):
    """Facets rows not yet LLM-enriched (enriched_at IS NULL), oldest first --
    the doctor's work queue."""
    return _rows(
        conn.execute(
            "SELECT * FROM facets WHERE enriched_at IS NULL "
            "ORDER BY created_at ASC LIMIT ?",
            (limit,),
        )
    )


def record_friction(
    conn, session_id, category, weight=1.0, snippet=None, ts=None,
    *, role=None, gate_letter=None, tool_name=None,
):
    """Log one categorized friction event for a session."""
    cur = conn.execute(
        "INSERT INTO friction_events(session_id,category,weight,snippet,ts,"
        "role,gate_letter,tool_name) VALUES(?,?,?,?,?,?,?,?)",
        (session_id, category, weight, snippet,
         ts if ts is not None else time.time(), role, gate_letter, tool_name),
    )
    conn.commit()
    return cur.lastrowid


FINDING_COLUMNS = (
    "created_at",
    "dimension",
    "severity",
    "title",
    "detail",
    "evidence_json",
    "proposed_action",
    "target_path",
    "status",
    "decided_at",
    "applied_at",
)


def upsert_finding(conn, fingerprint, **fields):
    """Insert a new finding, or update the existing one sharing `fingerprint`
    so re-running the doctor refreshes a finding instead of duplicating it.
    `created_at` defaults to now and `status` defaults to 'open' on first
    insert. On conflict, `status` and `created_at` are decision/provenance
    fields and are NEVER overwritten: a re-mine refreshes the evidence but
    must not clobber the user's accepted/rejected/applied verdict (that
    clobber is what reset decided findings back to open on every doctor run).
    Returns the finding id."""
    fields.setdefault("created_at", time.time())
    fields.setdefault("status", "open")
    vals = [fields.get(c) for c in FINDING_COLUMNS]
    update_cols = [c for c in FINDING_COLUMNS if c not in ("status", "created_at")]
    conn.execute(
        "INSERT INTO findings(fingerprint," + ",".join(FINDING_COLUMNS) + ") "
        "VALUES(?," + ",".join("?" for _ in FINDING_COLUMNS) + ") "
        "ON CONFLICT(fingerprint) DO UPDATE SET "
        + ",".join(f"{c}=COALESCE(excluded.{c},{c})" for c in update_cols),
        (fingerprint, *vals),
    )
    conn.commit()
    return conn.execute(
        "SELECT id FROM findings WHERE fingerprint=?", (fingerprint,)
    ).fetchone()[0]


# Every value a writer stores: the doctor CLI, selffix and the dashboard
# (wontfix is its own state there; resolved is read back as fixed).
FINDING_STATUSES = ("open", "accepted", "rejected", "applied", "verified", "regressed", "wontfix", "resolved")


def set_finding_status(conn, finding_id, status, decided_at=None, applied_at=None):
    """Transition a finding's status (one of FINDING_STATUSES). decided_at/applied_at are only overwritten when a
    caller passes them explicitly. ValueError for an unknown status; returns
    False when no finding has that id (nothing was updated)."""
    if status not in FINDING_STATUSES:
        raise ValueError(
            "unknown finding status %r (expected one of %s)" % (status, ", ".join(FINDING_STATUSES))
        )
    cur = conn.execute(
        "UPDATE findings SET status=?, "
        "decided_at=COALESCE(?,decided_at), applied_at=COALESCE(?,applied_at) "
        "WHERE id=?",
        (status, decided_at, applied_at, finding_id),
    )
    conn.commit()
    return cur.rowcount > 0


def get_finding(conn, finding_id):
    """One findings row by id, or None. Dict keyed by column name."""
    rows = _rows(conn.execute("SELECT * FROM findings WHERE id=?", (finding_id,)))
    return rows[0] if rows else None


def list_findings(conn, status=None, limit=100):
    """Findings, most recent first, optionally filtered by status."""
    if status:
        return _rows(
            conn.execute(
                "SELECT * FROM findings WHERE status=? "
                "ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            )
        )
    return _rows(
        conn.execute(
            "SELECT * FROM findings ORDER BY created_at DESC LIMIT ?", (limit,)
        )
    )


TREND_COLUMNS = (
    "run_id",
    "root_path",
    "inline_ops",
    "dispatches",
    "parallel_waves",
    "in_flight_peak",
    "est_context_tokens",
    "recall_hits",
    "recall_misses",
    "verifier_coverage",
    "wall_clock_s",
)


def trends(conn, limit=20):
    """Cross-run/cross-project rows over the FULL metric set. The skill's Trends
    table compares dimensions like verifier_coverage and parallel_waves, so every
    derived column is returned here - not just the three the live hooks write."""
    rows = conn.execute(
        "SELECT r.id, p.root_path, m.inline_ops, m.dispatches, m.parallel_waves, "
        "m.in_flight_peak, m.est_context_tokens, m.recall_hits, m.recall_misses, "
        "m.verifier_coverage, m.wall_clock_s "
        "FROM runs r JOIN projects p ON p.id=r.project_id "
        "LEFT JOIN metrics m ON m.run_id=r.id "
        "WHERE COALESCE(r.kind,'orchestrator')='orchestrator' "
        "ORDER BY r.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(zip(TREND_COLUMNS, r)) for r in rows]


# --- asset/context audit (the context-cost lens) ------------------------------


def record_asset_verdicts(conn, project_id, assets):
    """Persist this run's non-keep verdicts. `assets` are dicts from
    asset_audit (kind, key, tags, verdict, est_tokens). Idempotent per
    (project, kind, key): the latest verdict replaces the prior one."""
    now = time.time()
    for a in assets:
        if a.get("verdict") == "keep":
            continue
        conn.execute(
            # IS, not =: register_project returns None for $HOME/temp roots, and
            # `project_id=NULL` never matches, so those rows piled up unreplaced.
            "DELETE FROM asset_verdicts WHERE project_id IS ? AND kind=? AND key=? "
            "AND applied=0 AND restored=0",
            (project_id, a["kind"], a["key"]),
        )
        conn.execute(
            "INSERT INTO asset_verdicts"
            "(project_id,ts,kind,key,tags,verdict,est_tokens) VALUES(?,?,?,?,?,?,?)",
            (
                project_id,
                now,
                a["kind"],
                a["key"],
                ",".join(a.get("tags", [])),
                a["verdict"],
                a.get("est_tokens", 0),
            ),
        )
    conn.commit()


def mark_asset_applied(conn, kind, key):
    conn.execute(
        "UPDATE asset_verdicts SET applied=1 WHERE kind=? AND key=?", (kind, key)
    )
    conn.commit()


def note_asset_restore(conn, kind, key):
    """A restore is the learning signal: a flag the user reversed = false
    positive. Future audits suppress it via suppressed_assets()."""
    conn.execute(
        "UPDATE asset_verdicts SET restored=1 WHERE kind=? AND key=?", (kind, key)
    )
    conn.commit()


def suppressed_assets(conn):
    """Set of (kind, key) the user has restored before; never re-flag them."""
    rows = conn.execute(
        "SELECT DISTINCT kind, key FROM asset_verdicts WHERE restored=1"
    ).fetchall()
    return {(k, v) for k, v in rows}


def asset_audit_summary(conn):
    """Cross-run learning view: counts by verdict + false-positive rate."""
    total = conn.execute("SELECT COUNT(*) FROM asset_verdicts").fetchone()[0]
    restored = conn.execute(
        "SELECT COUNT(*) FROM asset_verdicts WHERE restored=1"
    ).fetchone()[0]
    applied = conn.execute(
        "SELECT COUNT(*) FROM asset_verdicts WHERE applied=1"
    ).fetchone()[0]
    return {
        "verdicts": total,
        "applied": applied,
        "restored": restored,
        "false_positive_rate": round(restored / applied, 3) if applied else 0.0,
    }


# --- session-log mirror: write path (used by the ingest hook + backfill) ------


def session_cursor(conn, session_id):
    """Return (cursor_bytes, file_size) for incremental ingest. (0, 0) if new."""
    row = conn.execute(
        "SELECT cursor_bytes, file_size FROM session_logs WHERE session_id=?",
        (session_id,),
    ).fetchone()
    return (row[0], row[1]) if row else (0, 0)


def upsert_session_log(conn, session_id, agent=None, **fields):
    """Insert or update the per-session meta row. Only the keys passed in
    `fields` are written; absent keys keep their stored value (COALESCE).

    `agent` is handled separately from the COALESCE columns: it is written into
    the row only when a caller passes a non-None value. That is deliberate - a
    caller with nothing to say (the claude hook path, via
    session_ingest.harness_agent() returning None) omits it, so on a fresh
    insert the column is omitted and its SCHEMA DEFAULT 'claude' governs,
    rather than an inserted NULL clobbering the default. The omp hook path
    passes 'omp' (read from ATLAS_HARNESS), and the codex/omp backfill adapters
    pass their own name, so those rows land the correct value."""
    cols = (
        "project_id",
        "transcript_path",
        "cwd",
        "git_branch",
        "model",
        "started_at",
        "ended_at",
        "cursor_bytes",
        "cursor_lines",
        "file_size",
        "file_mtime",
        "last_ingest_at",
    )
    insert_cols: list[str] = list(cols)
    insert_vals = [fields.get(c) for c in cols]
    update_cols: list[str] = list(cols)
    if agent is not None:
        insert_cols.append("agent")
        insert_vals.append(agent)
        update_cols.append("agent")
    conn.execute(
        "INSERT INTO session_logs(session_id," + ",".join(insert_cols) + ") "
        "VALUES(?," + ",".join("?" for _ in insert_cols) + ") "
        "ON CONFLICT(session_id) DO UPDATE SET "
        + ",".join(f"{c}=COALESCE(excluded.{c},{c})" for c in update_cols),
        (session_id, *insert_vals),
    )
    conn.commit()


def insert_message(conn, session_id, m):
    """Idempotent on uuid. `m` is a dict of message fields."""
    conn.execute(
        "INSERT OR IGNORE INTO messages(session_id,uuid,parent_uuid,ts,role,"
        "is_sidechain,model,thinking,text,input_tokens,output_tokens,"
        "cache_read_tokens,cache_creation_tokens,service_tier) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            session_id,
            m.get("uuid"),
            m.get("parent_uuid"),
            m.get("ts"),
            m.get("role"),
            int(m.get("is_sidechain", 0)),
            m.get("model"),
            m.get("thinking"),
            m.get("text"),
            m.get("input_tokens"),
            m.get("output_tokens"),
            m.get("cache_read_tokens"),
            m.get("cache_creation_tokens"),
            m.get("service_tier"),
        ),
    )


def insert_tool_call(conn, session_id, t):
    """Idempotent on tool_use_id."""
    conn.execute(
        "INSERT OR IGNORE INTO tool_calls(session_id,message_uuid,ts,is_sidechain,"
        "tool_use_id,tool_name,kind,target,server,input_summary,input_bytes,"
        "is_error,result_bytes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            session_id,
            t.get("message_uuid"),
            t.get("ts"),
            int(t.get("is_sidechain", 0)),
            t.get("tool_use_id"),
            t.get("tool_name"),
            t.get("kind"),
            t.get("target"),
            t.get("server"),
            t.get("input_summary"),
            t.get("input_bytes"),
            t.get("is_error"),
            t.get("result_bytes"),
        ),
    )


# Result-text prefixes of a call that an atlas hook (Claude Code) or the omp
# extension blocked before it ran: grep/glob + exploration-shell denies
# ("Atlas enforcement:"), the recall gate ("[atlas gate]"), and the omp
# extension's dispatch/edit denies ("DENY - ...", which a Task dispatch surfaces
# as "Task execution failed: DENY - ...").
# Claude Code prefixes a hook denial with "PreToolUse:<Tool> hook error: ".
DENY_MARKERS = (
    "Atlas enforcement:",
    "[atlas gate]",
    "DENY (phase gate) - ",
    "DENY - ",
    "Task execution failed: DENY",
    # Other policy blocks; each is a start-of-text phrase, never a loose substring.
    "ROUTE - ",
    "atlas git policy:",
    "fallow-gate: blocked",
    "[context-mode]",
    "context-mode:",
    "Permission for this action was denied by the Claude Code",
    # No verdict means the call never ran: a block, not a tool failure.
    "The server-side auto mode classifier gave no verdict",
    "fallow plugin gate: blocked",
    # Claude Code's own pre-run permission checks: the command never ran.
    "This command requires approval",
    "This Bash command contains multiple operations. The following part",
    "This command changes directory before running a version-control command",
    "A variable in this command can't be checked before it runs",
    "A variable in braces in this command can't be checked before it runs",
    "Quoted text in this command can't be checked before it runs",
    "A pipeline in this command can't be checked before it runs",
    "Contains brace with quote character",
    "Brace expansion",
)
# The bracket names the hook: "[command hook 2]:" or the hook's script path,
# e.g. '["/x/fallow/1.3.4"/hooks/fallow-gate.sh]:'.
_HOOK_ERROR_PREFIX = lre(
    r"^\s*PreToolUse:\S+ hook error:\s*(?:\[[^\]\n]*\]:\s*)?"
)

# error_snippet cap: long enough to carry a gate/exception reason, short enough
# to keep one row per failed call bounded.
ERROR_SNIPPET_CAP = 500


def is_denied_result(text):
    """True when a tool_result's text is an atlas deny, not a real tool failure."""
    if not text:
        return False
    return _HOOK_ERROR_PREFIX.sub("", text, count=1).lstrip().startswith(DENY_MARKERS)


def error_snippet_of(text, cap=ERROR_SNIPPET_CAP):
    """Whitespace-collapsed, capped head of an error result's text, or None.

    A Python traceback over the cap keeps its head (first 200 chars) plus its tail
    (the last File frame and exception line, up to 300 chars, trimmed so the pair
    fits the cap) joined by ' ... ': the head alone would cut off the exception."""
    if not text:
        return None
    clean = " ".join(text.split())
    if clean.startswith("Traceback") and len(clean) > cap:
        head, sep = clean[:200], " ... "
        tail = clean[-min(300, cap - len(head) - len(sep)) :]
        return head + sep + tail
    return clean[:cap] or None


def update_tool_result(conn, tool_use_id, is_error, result_bytes, text=None):
    """Join a tool_result back onto its tool_use row (results arrive in the
    next message, sometimes a later ingest batch). Idempotent. `text` is the
    result text, used to flag a hook/extension denial and, for a real failure,
    to keep an `error_snippet`; a pass without text (codex results carry none)
    leaves an existing flag and snippet untouched."""
    if text is None:
        conn.execute(
            "UPDATE tool_calls SET is_error=?, result_bytes=? WHERE tool_use_id=?",
            (is_error, result_bytes, tool_use_id),
        )
        return
    denied = is_denied_result(text)
    # A denial keeps its text too: error_snippet on a denied row names the gate
    # that fired, which is what makes a deny-heavy tool diagnosable.
    snippet = error_snippet_of(text) if (is_error or denied) else None
    conn.execute(
        "UPDATE tool_calls SET is_error=?, result_bytes=?, denied=?, error_snippet=? "
        "WHERE tool_use_id=?",
        (is_error, result_bytes, 1 if denied else 0, snippet, tool_use_id),
    )


ERROR_CLASSES = (
    "deny",
    "model_misuse",
    "environment",
    "user_code",
    "tool_fault",
    "unknown",
)

_MODEL_MISUSE = lre(
    r"(without (first )?read|has not been read|must (first )?read|read (it|the file) first"
    r"|file has been modified|modified since (it was )?read|stale|hash mismatch"
    r"|hashline|anchor|no (such )?(line|match)|(old_string|old_text).*(not found|unique|multiple)"
    r"|found \d+ matches|invalid (arguments?|input|params?|parameters?)|validation (error|failed)"
    r"|inputvalidationerror|missing (a )?required|required (parameter|argument|field)"
    r"|is required|unexpected (keyword|parameter|argument)|schema"
    r"|nothing to wait for|fact-forcing gate|edit rejected for|input header must be|retryable"
    r"|invalid args for|content is required|does not accept"
    r"|no preceding hunk header|close enough match|found \d+ occurrences"
    r"|did not answer|path escapes project root|refusing to scan|none of the requested paths"
    r"|unknown key|queries array limited|invalid (regex|glob|read mode)"
    r"|prior computer\{|no read_page tree|missing phase name|invalid todo"
    r"|expects an? (options|json args) object|no such tool available|selector only supports"
    r"|is writable only|while in plan mode|detected a file-write command"
    r"|string to replace not found|not found in (the )?file"
    r"|use the write tool|write tool to create"
    r"|`put [^`]*` (?:rejected|resolved|could not resolve|promises)|`-` rows are not valid"
    r"|a register `put`|edit appeared successful|eisdir|is a directory|is not a directory"
    r"|invalid range|no such tool: xd://|unknown (?:agent|skill|daemon)\b|requires an output id"
    r"|failed to execute json query|is not valid json|sqlite (?:limit|query parameters)"
    r"|must be a json object|refuses the redirect|selector must be a string"
    r"|not supported on the \w+ backend|takes \(key, options\)|cannot load xd://"
    r"|requires user consent|missing items for|no active project|is not a function"
    r"|added as a read-only root|rule=\"[\w-]+\" path=|cannot combine query extraction)",
    re.I,
)
_ENVIRONMENT = lre(
    r"(exit code|exited with|non-?zero|command failed|enoent|no such file|not found"
    r"|does not exist|permission|eacces|denied by user|timed? ?out|timeout|etimedout"
    r"|econnr|connection (refused|reset|closed)|network|dns|unreachable|mcp error"
    r"|not connected|transport|aborted|interrupted|user rejected|doesn't want to proceed"
    r"|rate limit|(?:http|status(?: code)?|error)[ :]+(?:40[0-9]|50[0-9])\b"
    r"|\b(?:40[0-9]|50[0-9]) (?:bad gateway|not found|forbidden|unauthorized|service unavailable|gateway time-?out|internal server error)"
    r"|skipped due to|tool execution failed|lock contention|worker api"
    r"|missing_credentials|\[exit:[1-9]|blocked by security policy|is busy"
    r"|tmux pane|temporarily unavailable|no verdict|was denied or failed"
    r"|previous omp process exited|(?:was|were|input was) cancelled|cancelled by the user"
    r"|session closed|detached frame|cannot find module|auth check: failed"
    r"|unknown tool from js runtime|multiple windows match|is not alive"
    r"|\beperm\b|operation not permitted|withheld by the context gateway|chroma|fetch failed|claude_mem_runtime|fell back|falling back)",
    re.I,
)
_ATLAS_FRAME = r'File "[^"\n]*(?:plugins/atlas/|/\.(?:claude|omp)/[^"\n]*atlas[^"\n/]*/)[^"\n]*\.py"'
_TOOL_FAULT = lre(
    r"(?:Traceback \(most recent call last\)[\s\S]*?" + _ATLAS_FRAME + r"|hook error:)",
    re.I,
)
_TOOL_FAULT_SCRIPT = lre(
    r"can't open file '([^']*scripts/atlas_[^']*\.py)'", re.I
)
# A failed run of the user's own code (eval cell, shell one-liner, ctx_execute) is a
# traceback or a bare `XError:` line that names no atlas frame (_TOOL_FAULT ran first).
_CODE_TOOL = lre(r"(?:^|__|_)(?:bash|shell|eval|execute|execute_file)$", re.I)
_USER_CODE = lre(
    r"\s*(?:Traceback \(most recent call last\)"
    r"|(?:Syntax|Type|Reference|Range|Value|Key|Name|Attribute|Import|Index|Assertion"
    r"|ModuleNotFound|ZeroDivision|FileNotFound)Error\b)"
)
# An error-flagged result whose text says the call recovered (e.g. claude-mem
# falling back to SQLite when Chroma is down): not a tool failure.
_RECOVERED = lre(
    r"(?:fell|falling|falls) back to|fallback (?:succeeded|used|result)", re.I
)


def is_recovered_error(snippet):
    return bool(snippet and _RECOVERED.search(snippet))


# error_snippet_of keeps only the head, so a shell result that fills the whole cap
# with plain output and no failure marker is a command that printed a lot and then
# exited non-zero: the marker sat in the cut tail.
_SHELL_TOOL = lre(r"(?:^|__|_)(?:bash|shell)$", re.I)


def classify_error(tool_name, snippet, denied):
    """Bucket a failed tool call into ERROR_CLASSES. Precedence: deny (flag or
    DENY_MARKERS text) > tool_fault (atlas script crash) > model_misuse >
    environment > unknown (empty or unmatched)."""
    if denied or is_denied_result(snippet):
        return "deny"
    if not snippet or not snippet.strip():
        return "unknown"
    miss = _TOOL_FAULT_SCRIPT.search(snippet)
    # A script path that is gone from disk is a stale install, not an atlas bug.
    if miss and not os.path.exists(miss.group(1)):
        return "environment"
    if _TOOL_FAULT.search(snippet) or miss:
        return "tool_fault"
    # error_snippet_of caps at 500 chars, so the atlas frame may be cut off a
    # Bash traceback; a leading Traceback naming atlas is still an atlas crash.
    if (
        (tool_name or "").lower() == "bash"
        and snippet.lstrip().startswith("Traceback")
        and ("atlas_" in snippet or "plugins/atlas" in snippet)
    ):
        return "tool_fault"
    if _CODE_TOOL.search(tool_name or "") and _USER_CODE.match(snippet):
        return "user_code"
    if _MODEL_MISUSE.search(snippet):
        return "model_misuse"
    if _ENVIRONMENT.search(snippet):
        return "environment"
    if (
        _SHELL_TOOL.search(tool_name or "")
        and len(snippet) >= ERROR_SNIPPET_CAP
        and not snippet.lstrip().startswith("Traceback")
    ):
        return "environment"
    return "unknown"


def insert_user_prompt(conn, session_id, p):
    conn.execute(
        "INSERT OR IGNORE INTO user_prompts(session_id,uuid,ts,text,char_len,norm) "
        "VALUES(?,?,?,?,?,?)",
        (
            session_id,
            p.get("uuid"),
            p.get("ts"),
            p.get("text"),
            p.get("char_len"),
            p.get("norm"),
        ),
    )


def insert_signal(conn, session_id, s):
    """Idempotent per (message_uuid, signal_type)."""
    conn.execute(
        "INSERT OR IGNORE INTO signals(session_id,message_uuid,ts,signal_type,"
        "weight,snippet) VALUES(?,?,?,?,?,?)",
        (
            session_id,
            s.get("message_uuid"),
            s.get("ts"),
            s.get("signal_type"),
            s.get("weight", 1.0),
            s.get("snippet"),
        ),
    )


def refresh_session_aggregates(conn, session_id):
    """Recompute counts/token totals from child rows. Idempotent regardless of
    how many times a transcript was (re-)ingested, so cursor resets never
    double-count."""
    conn.execute(
        "UPDATE session_logs SET "
        "message_count=(SELECT COUNT(*) FROM messages WHERE session_id=:s),"
        "user_prompt_count=(SELECT COUNT(*) FROM user_prompts WHERE session_id=:s),"
        "tool_call_count=(SELECT COUNT(*) FROM tool_calls WHERE session_id=:s),"
        "error_count=(SELECT COUNT(*) FROM tool_calls WHERE session_id=:s AND is_error=1),"
        "input_tokens=(SELECT COALESCE(SUM(input_tokens),0) FROM messages WHERE session_id=:s),"
        "output_tokens=(SELECT COALESCE(SUM(output_tokens),0) FROM messages WHERE session_id=:s),"
        "cache_read_tokens=(SELECT COALESCE(SUM(cache_read_tokens),0) FROM messages WHERE session_id=:s),"
        "cache_creation_tokens=(SELECT COALESCE(SUM(cache_creation_tokens),0) FROM messages WHERE session_id=:s) "
        "WHERE session_id=:s",
        {"s": session_id},
    )
    conn.commit()


def reset_session_rows(conn, session_id):
    """Drop a session's child rows so a from-scratch re-ingest is clean
    (used when a transcript was truncated/rewritten under the cursor)."""
    for tbl in _SESSION_CHILD_TABLES:
        conn.execute(f"DELETE FROM {tbl} WHERE session_id=?", (session_id,))
    conn.commit()


# Path fragment identifying claude-mem observer transcripts. Kept in lockstep
# with session_ingest.SYNTHETIC_SESSION_MARKERS (no import: session_ingest
# depends on this module, not the reverse).
OBSERVER_SESSION_MARKER = ".claude-mem/observer-sessions"


# Session-keyed tables, derived from PRUNE_TABLES so prune_old, purge_observer_sessions
# and purge_tmp_sessions share one list. Run-keyed tables and session_logs itself are
# handled separately by each purge.
_SESSION_CHILD_TABLES = tuple(
    t for t in PRUNE_TABLES if t not in ("events", "dispatches", "runs", "session_logs")
)


def purge_observer_sessions(conn):
    """One-shot cleanup of synthetic observer-session rows that the ingest-side
    exclusion now prevents going forward. Deletes every session_logs row whose
    transcript_path or cwd is under an observer-sessions directory, plus that
    session's child rows in messages/tool_calls/user_prompts/signals (all keyed
    on session_id; no FK constraints). Touches ONLY the mirror tables - never
    runs, dispatches, events, metrics, improvements, or asset_verdicts.
    Returns a dict of per-table deleted counts."""
    like = f"%{OBSERVER_SESSION_MARKER}%"
    sids = [
        r[0]
        for r in conn.execute(
            "SELECT session_id FROM session_logs "
            "WHERE transcript_path LIKE ? OR cwd LIKE ?",
            (like, like),
        ).fetchall()
    ]
    counts = {t: 0 for t in _SESSION_CHILD_TABLES}
    counts["session_logs"] = 0
    if not sids:
        return counts
    placeholders = ",".join("?" for _ in sids)
    for tbl in _SESSION_CHILD_TABLES:
        cur = conn.execute(
            f"DELETE FROM {tbl} WHERE session_id IN ({placeholders})", sids
        )
        counts[tbl] = cur.rowcount
    cur = conn.execute(
        f"DELETE FROM session_logs WHERE session_id IN ({placeholders})", sids
    )
    counts["session_logs"] = cur.rowcount
    conn.commit()
    return counts


_RUN_CHILD_TABLES = ("events", "dispatches", "metrics")


def os_tmp_roots():
    import tempfile

    return {tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir())}


def _under_any(path, roots):
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def is_tmp_path(path):
    """True when `path` (as given or resolved) lies under the OS temp dir."""
    roots = os_tmp_roots()
    return _under_any(str(path), roots) or _under_any(
        os.path.realpath(str(path)), roots
    )


def tmp_sessions_sql():
    """(subquery, args) selecting session_ids whose transcript lives under the OS
    temp dir: test/benchmark fixtures, never real usage. Use as
    `session_id NOT IN (<subquery>)` so fixture leakage cannot skew a miner."""
    likes = [
        r.rstrip("/").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        + "/%"
        for r in sorted(os_tmp_roots())
    ]
    return (
        "SELECT session_id FROM session_logs WHERE "
        + " OR ".join("transcript_path LIKE ? ESCAPE '\\'" for _ in likes),
        likes,
    )


def lab_sessions_sql():
    """tmp_sessions_sql plus sessions that ran in a temp folder but keep their transcript under ~/.claude."""
    sub, args = tmp_sessions_sql()
    roots = ("/tmp/%", "/private/tmp/%", "/var/folders/%", "/private/var/folders/%")
    return sub + " OR cwd LIKE ?" * len(roots), [*args, *roots]


def purge_tmp_sessions(conn, apply=False, tmp_roots=None):
    """One-off cleanup of test/benchmark leakage: remove every session whose
    transcript_path lies under the OS temp dir (default tempfile.gettempdir()
    and its realpath), with its child rows and its runs (+ their events,
    dispatches, metrics). Dry-run by default: nothing is deleted unless
    apply=True. Returns {table: rows} (rows that WOULD be / WERE deleted)."""
    roots = tmp_roots or os_tmp_roots()
    sids = [
        sid
        for sid, p in conn.execute(
            "SELECT session_id, transcript_path FROM session_logs "
            "WHERE transcript_path IS NOT NULL"
        ).fetchall()
        if _under_any(p, roots)
    ]
    counts = {"session_logs": len(sids)}
    if not sids:
        return counts
    have = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    # one temp table of ids keeps every statement well under SQLite's variable cap
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS _purge_sids(sid TEXT PRIMARY KEY)")
    conn.execute("DELETE FROM _purge_sids")
    conn.executemany("INSERT INTO _purge_sids VALUES(?)", [(s,) for s in sids])
    if "runs" in have:
        conn.execute(
            "CREATE TEMP TABLE IF NOT EXISTS _purge_runs(rid INTEGER PRIMARY KEY)"
        )
        conn.execute("DELETE FROM _purge_runs")
        conn.execute(
            "INSERT INTO _purge_runs SELECT id FROM runs WHERE session_id IN "
            "(SELECT sid FROM _purge_sids)"
        )
        for t in _RUN_CHILD_TABLES:
            if t in have:
                col = "run_id"
                counts[t] = conn.execute(
                    f"SELECT COUNT(*) FROM {t} WHERE {col} IN (SELECT rid FROM _purge_runs)"
                ).fetchone()[0]
        counts["runs"] = conn.execute("SELECT COUNT(*) FROM _purge_runs").fetchone()[0]
    for t in _SESSION_CHILD_TABLES:
        if t in have:
            counts[t] = conn.execute(
                f"SELECT COUNT(*) FROM {t} WHERE session_id IN (SELECT sid FROM _purge_sids)"
            ).fetchone()[0]
    if apply:
        if "runs" in have:
            for t in _RUN_CHILD_TABLES:
                if t in have:
                    conn.execute(
                        f"DELETE FROM {t} WHERE run_id IN (SELECT rid FROM _purge_runs)"
                    )
            conn.execute("DELETE FROM runs WHERE id IN (SELECT rid FROM _purge_runs)")
        for t in _SESSION_CHILD_TABLES:
            if t in have:
                conn.execute(
                    f"DELETE FROM {t} WHERE session_id IN (SELECT sid FROM _purge_sids)"
                )
        conn.execute(
            "DELETE FROM session_logs WHERE session_id IN (SELECT sid FROM _purge_sids)"
        )
        conn.commit()
    conn.execute("DROP TABLE IF EXISTS _purge_sids")
    conn.execute("DROP TABLE IF EXISTS _purge_runs")
    return counts


# --- session-log mirror: read path (the sextant session-forensics lens) -------


def _rows(cur):
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def tool_usage(
    conn, kind=None, project_id=None, since=None, exclude_tmp=False, until=None
):
    """Per-target usage rollup: calls, errors, sessions touched, total input
    bytes. Filter by kind (builtin|skill|mcp|agent|command) and/or project.

    `errors` counts every is_error row (unchanged, other readers depend on it);
    `denied` counts calls an atlas gate blocked before they ran, and
    `real_errors` is the errors that were NOT gate denials -- the number a
    reliability check should use, since a gate denial is a redirect, not a tool
    failure."""
    q = (
        "SELECT t.kind, t.target, t.server, COUNT(*) AS calls,"
        " SUM(COALESCE(t.is_error,0)) AS errors,"
        " SUM(COALESCE(t.denied,0)) AS denied,"
        " SUM(CASE WHEN COALESCE(t.is_error,0)=1 AND COALESCE(t.denied,0)=0"
        " THEN 1 ELSE 0 END) AS real_errors,"
        " COUNT(DISTINCT t.session_id) AS sessions,"
        " SUM(COALESCE(t.input_bytes,0)) AS input_bytes "
        "FROM tool_calls t "
    )
    where, args = [], []
    if project_id is not None:
        q += "JOIN session_logs s ON s.session_id=t.session_id "
        where.append("s.project_id=?")
        args.append(project_id)
    if kind:
        where.append("t.kind=?")
        args.append(kind)
    if since is not None:
        where.append("t.ts >= ?")
        args.append(since)
    if until is not None:
        where.append("t.ts < ?")
        args.append(until)
    if exclude_tmp:
        # test/benchmark sessions (transcript under the OS temp dir) are not usage
        likes = [
            r.rstrip("/").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            + "/%"
            for r in sorted(os_tmp_roots())
        ]
        where.append(
            "t.session_id NOT IN (SELECT session_id FROM session_logs WHERE "
            + " OR ".join("transcript_path LIKE ? ESCAPE '\\'" for _ in likes)
            + ")"
        )
        args.extend(likes)
    if where:
        q += "WHERE " + " AND ".join(where) + " "
    q += "GROUP BY t.kind, t.target, t.server ORDER BY calls DESC"
    return _rows(conn.execute(q, args))


def top_error_snippets(conn, kind, target, limit=3, since=None, until=None):
    """Most frequent error texts for one tool target (gate denials excluded),
    as [{"snippet", "count"}]. Rows ingested before error_snippet existed have
    no text and are skipped, so an empty list means "no text captured", not
    "no errors". `since` (epoch) restricts to recent calls."""
    return _rows(
        conn.execute(
            "SELECT error_snippet AS snippet, COUNT(*) AS count FROM tool_calls "
            "WHERE kind IS ? AND target IS ? AND COALESCE(is_error,0)=1 "
            "AND COALESCE(denied,0)=0 AND error_snippet IS NOT NULL "
            "AND (? IS NULL OR ts >= ?) AND (? IS NULL OR ts < ?) "
            "GROUP BY error_snippet ORDER BY count DESC, error_snippet LIMIT ?",
            (kind, target, since, since, until, until, limit),
        )
    )


def context_tool_health(conn, agent=None):
    """Cache efficiency + the context/memory/code-nav stack's call and error
    rates. Low cache-read share or a high error rate on context-mode,
    claude-mem, ponytail, or lean-ctx means the context-protection
    layer is not actually helping. `agent` ('claude', 'codex', ...) scopes both
    the token totals and the tool rows to that harness; None blends them."""
    sess_f = " WHERE agent=?" if agent else ""
    args = (agent,) if agent else ()
    tok = conn.execute(
        "SELECT COALESCE(SUM(cache_read_tokens),0), COALESCE(SUM(input_tokens),0),"
        " COALESCE(SUM(cache_creation_tokens),0), COALESCE(SUM(output_tokens),0) "
        "FROM session_logs" + sess_f,
        args,
    ).fetchone()
    cache_read, inp, cache_create, out = tok
    denom = (cache_read or 0) + (inp or 0)
    rows = _rows(
        conn.execute(
            "SELECT server, COUNT(*) AS calls, SUM(COALESCE(is_error,0)) AS errors,"
            " COUNT(DISTINCT session_id) AS sessions FROM tool_calls "
            "WHERE kind='mcp' AND server IN "
            "('context-mode','claude-mem','ponytail','lean-ctx') "
            + (
                "AND session_id IN (SELECT session_id FROM session_logs WHERE agent=?) "
                if agent
                else ""
            )
            + "GROUP BY server",
            args,
        )
    )
    return {
        "cache_read_tokens": cache_read,
        "fresh_input_tokens": inp,
        "cache_hit_ratio": round(cache_read / denom, 3) if denom else 0.0,
        "cache_creation_tokens": cache_create,
        "output_tokens": out,
        "context_tools": {r["server"]: r for r in rows},
    }


def signal_rollup(conn, signal_type=None, limit=50):
    """Behavioral signals (assumption_admission, user_correction, ...) with
    their session and a snippet, most recent first. This surfaces the
    agent-penny class of issue without re-reading any transcript."""
    q = (
        "SELECT g.signal_type, g.session_id, p.root_path, g.ts, g.snippet "
        "FROM signals g LEFT JOIN session_logs s ON s.session_id=g.session_id "
        "LEFT JOIN projects p ON p.id=s.project_id "
    )
    args = []
    if signal_type:
        q += "WHERE g.signal_type=? "
        args.append(signal_type)
    q += "ORDER BY g.ts DESC LIMIT ?"
    args.append(limit)
    return _rows(conn.execute(q, args))


def signal_counts(conn):
    """Count of each signal type, plus how many distinct projects show it."""
    return _rows(
        conn.execute(
            "SELECT g.signal_type, COUNT(*) AS n,"
            " COUNT(DISTINCT s.project_id) AS projects "
            "FROM signals g LEFT JOIN session_logs s ON s.session_id=g.session_id "
            "GROUP BY g.signal_type ORDER BY n DESC"
        )
    )


def repeated_prompts(conn, min_count=3, limit=30):
    """Normalized user prompts that recur across sessions - the repetitive-task
    signal. A high count means a workflow that should become a skill/command or
    a CLAUDE.md rule, not a re-typed request."""
    return _rows(
        conn.execute(
            "SELECT norm, COUNT(*) AS n, COUNT(DISTINCT session_id) AS sessions,"
            " MIN(text) AS sample FROM user_prompts "
            "WHERE norm IS NOT NULL AND LENGTH(norm)>=12 "
            "GROUP BY norm HAVING n>=? ORDER BY n DESC LIMIT ?",
            (min_count, limit),
        )
    )


def idle_assets(conn, kind, known_keys):
    """Of the assets present this environment (`known_keys`), which were never
    invoked in any ingested session. Feeds the 'remove/relocate unused' lens."""
    used = {
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT target FROM tool_calls WHERE kind=?", (kind,)
        ).fetchall()
    }
    return sorted(k for k in known_keys if k not in used)


def wave_cost_rollup(conn, run_id):
    """Per-wave cost ledger for one run: dispatch count plus the token usage of
    the run's session messages inside the wave's window. A window runs from the
    wave's first dispatch to the next wave's first dispatch (the last wave runs
    open ended); messages before the first wave are not attributed."""
    sid = conn.execute("SELECT session_id FROM runs WHERE id=?", (run_id,)).fetchone()
    waves = conn.execute(
        "SELECT wave_id, MIN(ts) AS t0, COUNT(*) AS n FROM dispatches "
        "WHERE run_id=? AND wave_id IS NOT NULL GROUP BY wave_id ORDER BY t0",
        (run_id,),
    ).fetchall()
    out = []
    for i, (wave_id, t0, n) in enumerate(waves):
        t1 = waves[i + 1][1] if i + 1 < len(waves) else None
        row = (0, 0, 0, 0)
        if sid and sid[0]:
            row = conn.execute(
                "SELECT COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0),"
                " COALESCE(SUM(cache_read_tokens),0), COALESCE(SUM(cache_creation_tokens),0)"
                " FROM messages WHERE session_id=? AND ts>=? AND (? IS NULL OR ts<?)",
                (sid[0], t0, t1, t1),
            ).fetchone()
        out.append(
            {
                "wave_id": wave_id,
                "dispatches": n,
                "input_tokens": row[0],
                "output_tokens": row[1],
                "cache_read_tokens": row[2],
                "cache_creation_tokens": row[3],
            }
        )
    return out


def arm_precision(conn):
    """Real-world false-arm rate of the orchestration classifier: runs flagged
    orchestrating that never logged a dispatch, over all flagged runs.
    false_arm_rate is None when no run was armed."""
    armed, false_arms = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(NOT EXISTS (SELECT 1 FROM dispatches d"
        " WHERE d.run_id = r.id)), 0) FROM runs r WHERE r.orchestrating = 1"
    ).fetchone()
    return {
        "armed": armed,
        "false_arms": false_arms,
        "false_arm_rate": false_arms / armed if armed else None,
    }


def error_clusters(conn, limit=20):
    """Real tool errors (gate denials excluded) clustered by tool and error
    snippet, most frequent first."""
    return _rows(
        conn.execute(
            "SELECT tool_name, error_snippet, COUNT(*) AS n,"
            " COUNT(DISTINCT session_id) AS sessions FROM tool_calls "
            "WHERE COALESCE(is_error,0)=1 AND COALESCE(denied,0)=0 "
            "AND error_snippet IS NOT NULL "
            "GROUP BY tool_name, error_snippet ORDER BY n DESC, tool_name LIMIT ?",
            (limit,),
        )
    )


def friction_rank(conn, limit=20):
    """friction_events grouped by category, heaviest total weight first: the
    ranking query the hook-friction consolidation pass starts from."""
    return _rows(
        conn.execute(
            "SELECT category, COUNT(*) AS n, SUM(weight) AS weight,"
            " COUNT(DISTINCT session_id) AS sessions FROM friction_events "
            "GROUP BY category ORDER BY weight DESC, n DESC LIMIT ?",
            (limit,),
        )
    )


if __name__ == "__main__":
    import sys as _sys

    _USAGE = (
        "Usage: atlas_db.py "
        "[mark-orchestrating <session> [cwd]|purge-observer-sessions|"
        "record-recall <session> hit|miss]"
    )

    if len(_sys.argv) >= 2 and _sys.argv[1] in ("--help", "-h", "help"):
        print(_USAGE)

    elif len(_sys.argv) >= 3 and _sys.argv[1] == "mark-orchestrating":
        _session = _sys.argv[2]
        _cwd = _sys.argv[3] if len(_sys.argv) >= 4 else os.getcwd()
        _c = connect()
        init(_c)
        _rid = mark_orchestrating(_c, _session, _cwd)
        print("orchestrating run %s for session %s" % (_rid, _session))

    elif len(_sys.argv) >= 2 and _sys.argv[1] == "purge-observer-sessions":
        import json as _json

        _c = connect()
        init(_c)
        _counts = purge_observer_sessions(_c)
        print(_json.dumps(_counts, indent=2))

    elif len(_sys.argv) >= 4 and _sys.argv[1] == "record-recall":
        _session = _sys.argv[2]
        _outcome = _sys.argv[3]  # must be exactly "hit" or "miss"
        if _outcome not in ("hit", "miss"):
            # Reject anything else rather than silently counting it as a miss, so an
            # improvised outcome word can't pollute recall_misses.
            print(
                "recall outcome must be 'hit' or 'miss', got %r; not recorded"
                % _outcome
            )
            _sys.exit(2)
        else:
            _c = connect()
            init(_c)
            _rid = current_run_id(_c, _session) or latest_run_id(_c, _session)
            if _rid is None:
                print("no run for session %s; recall not recorded" % _session)
            else:
                record_recall(_c, _rid, _outcome == "hit")
                print("recorded recall %s for run %s" % (_outcome, _rid))

    else:
        print(_USAGE, file=_sys.stderr)
        _sys.exit(2)
