"""State upkeep: trash capping, telemetry purge, hook verdicts, fault log and maintenance record.

Split out of atlas_doctor.py; behavior unchanged. Names owned by atlas_doctor.py (and any
name tests patch there) are read through `ad` at call time so patches keep working.
"""

import contextlib
import os
import shutil
from datetime import datetime, timezone

import atlas_db
import atlas_paths
from doctor_entry import ad


# --- fixes (SET) ---

# --- maintenance caps (keep the plugin's own footprint bounded across runs) ---
# Per-run trash dirs (apply_fixes quarantines stale assets into one) grow
# forever without a cap; keep the N newest and prune the rest.
TRASH_PREFIX = ".trash-atlas-setup-"
TRASH_KEEP = 5
# atlas.db telemetry tables trimmed oldest-first when a row grows past the cap.
# metrics PK is run_id; every other listed table has an id PK used for ordering.
# `facets` and `findings` are deliberately NOT listed here -- they are atlas's
# long memory (per-session chronicle, cross-session findings ledger), not
# per-event telemetry, so they stay uncapped.
TELEMETRY_TABLES = (
    "runs",
    "events",
    "dispatches",
    "metrics",
    "improvements",
    "signals",
    "friction_events",
)
TELEMETRY_ROW_CAP = 5000


def cap_trash_dirs(plugins_dir, keep=TRASH_KEEP):
    """Remove the oldest per-run trash dirs beyond `keep`, newest kept.

    Trash dirs are named f"{TRASH_PREFIX}{stamp}"; stamps are compared
    numerically when possible (so 200 sorts after 99), falling back to
    lexicographic for any non-numeric suffix. Returns the count removed."""
    if not os.path.isdir(plugins_dir):
        return 0

    def stamp_key(name):
        s = name[len(TRASH_PREFIX) :]
        try:
            return (0, int(s), "")
        except ValueError:
            return (1, 0, s)

    dirs = sorted(
        (d for d in os.listdir(plugins_dir) if d.startswith(TRASH_PREFIX)),
        key=stamp_key,
    )
    removed = 0
    while len(dirs) > keep:
        shutil.rmtree(os.path.join(plugins_dir, dirs.pop(0)), ignore_errors=True)
        removed += 1
    return removed




def purge_telemetry(db_path=None, row_cap=TELEMETRY_ROW_CAP):
    """Trim atlas_db telemetry tables to `row_cap` rows, oldest first.

    Returns {table: {before, after, dropped}} for every table that exists.
    Tables absent from the DB are skipped silently so this is safe to run
    against a fresh or partially-migrated schema."""
    import sqlite3

    path = db_path or atlas_db.db_path()
    if not os.path.exists(path):
        return {}
    # metrics has no id column; its PK run_id is the ordering key.
    order_col = {"metrics": "run_id"}
    conn = sqlite3.connect(path, timeout=5.0)
    try:
        summary = {}
        for table in TELEMETRY_TABLES:
            try:
                before = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.OperationalError:
                continue  # table absent
            col = order_col.get(table, "id")
            try:
                conn.execute(
                    f"DELETE FROM {table} WHERE {col} NOT IN ("
                    f"SELECT {col} FROM {table} ORDER BY {col} DESC LIMIT ?)",
                    (row_cap,),
                )
            except sqlite3.OperationalError:
                continue  # column absent / schema mismatch
            after = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            summary[table] = {
                "before": before,
                "after": after,
                "dropped": before - after,
            }
        conn.commit()
        return summary
    finally:
        conn.close()




def record_hook_verdict(plugin_name, failed, root_path=None):
    """Persist the --hook path's health verdict to asset_verdicts.

    Before this, --hook only ever printed a warning; it never wrote to the
    DB, which is why asset_verdicts went stale (no row in 27 days) even
    though this hook runs every SessionStart. record_asset_verdicts()
    replaces (not accumulates) the prior non-applied/non-restored row for
    this (project, kind, key), so this stays one row per project rather
    than growing unbounded across sessions.

    Fast + fail-open: any error here must never block a SessionStart hook."""
    import sqlite3

    conn = None
    try:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        project_id = atlas_db.register_project(
            conn, atlas_paths.project_root(root_path or os.getcwd())
        )
        atlas_db.record_asset_verdicts(
            conn,
            project_id,
            [
                {
                    "kind": "plugin_health",
                    "key": plugin_name,
                    "tags": [],
                    "verdict": "unhealthy" if failed else "healthy",
                    "est_tokens": 0,
                }
            ],
        )
    except (sqlite3.Error, OSError, ValueError) as e:  # fail-open, but leave a trace
        ad._record_fault("record_hook_verdict", e)
    finally:
        if conn is not None:
            conn.close()




def _record_fault(hook, err):
    try:
        import atlas_faults

        atlas_faults.record(hook, err)
    except Exception:  # the fault log is best effort; it must not break the caller
        pass




@contextlib.contextmanager
def _state_lock():
    """Exclusive advisory lock around a doctor-state.json read-modify-write.
    ponytail: POSIX flock only; without fcntl (Windows) the write stays unlocked."""
    try:
        import fcntl
    except ImportError:
        yield
        return
    os.makedirs(os.path.dirname(ad.STATE_PATH), exist_ok=True)
    with open(ad.STATE_PATH + ".lock", "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)




def record_maintenance(action, details=None):
    """Append a maintenance log entry to doctor-state.json under a lock.

    The entry always carries a UTC timestamp and `action`; callers pass any
    before/after sizes or row counts in `details`. A corrupt state file is a
    fault: it is left untouched (not overwritten) and the entry is returned
    unsaved, so a purge or fix that already ran does not crash on bookkeeping."""
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), "action": action}
    if details:
        entry.update(details)
    with _state_lock():
        try:
            state = ad._load_json(ad.STATE_PATH) if os.path.exists(ad.STATE_PATH) else {}
            if not isinstance(state, dict):
                raise ValueError("doctor-state.json is not an object")
        except (ValueError, OSError) as e:
            ad._record_fault("record_maintenance", e)
            return entry
        state.setdefault("maintenance_log", []).append(entry)
        ad._save_json(ad.STATE_PATH, state)
    return entry
