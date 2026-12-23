#!/usr/bin/env python3
"""Atlas slow, rare upkeep: DB retention + run-kind backfill, `.atlas/.run` cleanup.

Usage: atlas_maint.py [--project ROOT] [--dry-run] [--vacuum] [--force]
Run detached from SessionStart; it also starts scheduled run scoring when a person turned that on
(atlas_run_eval.py schedule on; off by default, ATLAS_RUN_EVAL=off stops it). Takes a non-blocking lock, throttled to once per 24 h via
<ATLAS_HOME>/maint-stamp.json. Prints a JSON summary.
"""

import argparse
import json
import os
import shutil
import stat
import sqlite3
import sys
import time
from typing import Any

INTERVAL_S = 24 * 3600
# Reclaim space automatically once the freelist is both big and a real share of the file.
VACUUM_MIN_FREE_PAGES = 25000
VACUUM_MIN_FREE_RATIO = 0.10
SWEPT_DIRS = ("logs", "inbox")
# Age alone does not bound .run/logs: a week of heavy team runs is >100 MB, all younger than the
# retention window. Over the cap the oldest logs go first; anything written in the last day is kept
# (it may belong to a live seat).
LOG_CAP_BYTES = 50 * 1024 * 1024
LOG_KEEP_S = 24 * 3600
# Sessions reclassified per transaction: keeps each write-lock hold short so
# other hooks (5 s busy timeout) are never starved by the maintenance pass.
BACKFILL_BATCH = 500


def atlas_home():
    return os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas")


def stamp_path():
    return os.path.join(atlas_home(), "maint-stamp.json")


def load_stamp():
    try:
        with open(stamp_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_stamp(stamp):
    path = stamp_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(stamp, fh)
    os.replace(tmp, path)


def run_retention_days():
    raw = (os.environ.get("ATLAS_RUN_RETENTION_DAYS") or "14").strip().lower()
    if raw in ("off", "false", "no"):
        return 0
    try:
        return max(0, int(float(raw)))
    except ValueError:
        return 14


def due(last, now):
    try:
        return not 0 <= now - float(last) < INTERVAL_S
    except (TypeError, ValueError):
        return True


def _backfill_chunk(conn, sids):
    """Same classification as atlas_db.backfill_run_kinds, for one slice of sessions.
    Commits before returning so the write lock is released between slices."""
    marks = ",".join("?" * len(sids))
    n = 0
    for kind, having in (
        ("worker", "SUM(CASE WHEN is_sidechain=0 THEN 1 ELSE 0 END) = 0"),
        ("orchestrator", "SUM(CASE WHEN is_sidechain=0 THEN 1 ELSE 0 END) >= 1"),
    ):
        n += conn.execute(
            "UPDATE runs SET kind=? WHERE session_id IN ("
            "SELECT session_id FROM messages WHERE session_id IN (%s) "
            "GROUP BY session_id HAVING %s)" % (marks, having),
            (kind, *sids),
        ).rowcount
    conn.commit()
    return n


def _backfill_batched(conn):
    sids = [r[0] for r in conn.execute("SELECT DISTINCT session_id FROM messages")]
    conn.commit()  # end the read snapshot before writing
    n = 0
    for i in range(0, len(sids), BACKFILL_BATCH):
        n += _backfill_chunk(conn, sids[i : i + BACKFILL_BATCH])
    return n


def _denied_backfill_batched(conn, atlas_db):
    """Flag tool_calls ingested before is_denied_result was widened. Only ever sets
    denied=1; the snippet is a head of the result text, enough for start-of-text markers."""
    # ponytail: no progress marker, so each pass rescans is_error=1 AND denied=0 rows
    # (keyset-paged by id); ceiling is the count of real tool errors, fine to ~1M rows.
    n = 0
    last = 0
    while True:
        rows = conn.execute(
            "SELECT id, error_snippet FROM tool_calls WHERE id > ? AND is_error = 1 "
            "AND denied = 0 AND error_snippet IS NOT NULL ORDER BY id LIMIT ?",
            (last, BACKFILL_BATCH),
        ).fetchall()
        conn.commit()  # end the read snapshot before writing
        if not rows:
            return n
        last = rows[-1][0]
        ids = [(r[0],) for r in rows if atlas_db.is_denied_result(r[1])]
        if ids:
            conn.executemany("UPDATE tool_calls SET denied = 1 WHERE id = ? AND denied = 0", ids)
            n += len(ids)
        conn.commit()


def _db_part(dry_run, vacuum, min_free_pages=None, min_free_ratio=None) -> dict[str, Any]:
    min_free_pages = VACUUM_MIN_FREE_PAGES if min_free_pages is None else min_free_pages
    min_free_ratio = VACUUM_MIN_FREE_RATIO if min_free_ratio is None else min_free_ratio
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import atlas_db

    if dry_run:
        return {"skipped": "dry-run"}
    conn = atlas_db.connect()
    try:
        atlas_db.init(conn)
        out: dict[str, Any] = {"pruned": atlas_db.prune_old(conn, atlas_db.retention_days())}
        # One-time, idempotent: facets written before the Stop hook learned to emit
        # NULL carry fabricated 0s. message_count IS NULL marks a row never ingested.
        # dispatch_count is left alone: it comes from the dispatches table, so 0 is real.
        out["facets_nulled"] = conn.execute(
            "UPDATE facets SET edit_count=NULL, read_count=NULL, correction_count=NULL, "
            "gate_block_count=NULL WHERE message_count IS NULL AND "
            "(edit_count=0 OR read_count=0 OR correction_count=0 OR gate_block_count=0)"
        ).rowcount
        out["backfilled"] = _backfill_batched(conn)
        out["improvements_closed"] = atlas_db.close_unmeasurable_improvements(conn)
        conn.commit()
        try:  # earlier steps are committed; a lock or full disk here must not fail upkeep
            out["denied_backfilled"] = _denied_backfill_batched(conn, atlas_db)
        except sqlite3.OperationalError as e:
            conn.rollback()
            out["denied_backfill_error"] = str(e)
        free = conn.execute("PRAGMA freelist_count").fetchone()[0]
        total = conn.execute("PRAGMA page_count").fetchone()[0] or 1
        if vacuum or (free >= min_free_pages and free / total >= min_free_ratio):
            out["freelist_pages"] = free
            try:
                atlas_db.vacuum(conn)
                out["vacuumed"] = True
            except sqlite3.OperationalError as e:  # locked or full disk must not fail upkeep
                out["vacuumed"] = False
                out["vacuum_error"] = str(e)
        return out
    finally:
        conn.close()


def _record_fault(hook, exc):
    """Make a detached run's failure visible in the fault log; never fails upkeep."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import atlas_faults

        atlas_faults.record(hook, exc)
    except Exception:  # noqa: BLE001
        pass


def _prune_status_caches():
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import atlas_status_segment

        return atlas_status_segment._prune_caches(None, atlas_dir=atlas_home())
    except Exception:  # noqa: BLE001
        return 0


def _size(path):
    try:
        return os.lstat(path).st_size
    except OSError:
        return 0


def _sweep_files(base, cutoff, dry_run, summary):
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
                if not stat.S_ISREG(st.st_mode) or st.st_mtime >= cutoff:
                    continue
                if not dry_run:
                    os.remove(path)
            except OSError:
                continue
            summary["files"] += 1
            summary["bytes"] += st.st_size


def _atlas_db():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import atlas_db

    return atlas_db


def _cap_logs(base, cutoff, now, dry_run, summary):
    """Remove the oldest logs until `base` fits LOG_CAP_BYTES. Files older than `cutoff` belong to
    the age sweep and are ignored here, so a dry run does not count them twice."""
    files = []
    for dirpath, _dirnames, filenames in os.walk(base, followlinks=False):
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and st.st_mtime >= cutoff:
                files.append((st.st_mtime, st.st_size, path))
    total = sum(size for _m, size, _p in files)
    for mtime, size, path in sorted(files):
        if total <= LOG_CAP_BYTES or mtime >= now - LOG_KEEP_S:
            break
        if not dry_run:
            try:
                os.remove(path)
            except OSError:
                continue
        total -= size
        summary["files"] += 1
        summary["bytes"] += size


def _newest_mtime(path):
    newest = None
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        for name in filenames:
            try:
                m = os.lstat(os.path.join(dirpath, name)).st_mtime
                newest = m if newest is None else max(newest, m)
            except OSError:
                pass
    return os.lstat(path).st_mtime if newest is None else newest


def clean_project(root, dry_run=False, now=None):
    """Delete old files in .run/logs, .run/inbox and stale .run/crew/<id> dirs. Returns a summary dict."""
    now = time.time() if now is None else now
    real = os.path.realpath(root)
    if real == os.sep or _atlas_db().not_a_project_root(real):
        return {"refused": "not a project root"}
    run = os.path.join(real, ".atlas", ".run")
    if os.path.islink(os.path.join(real, ".atlas")) or os.path.islink(run) or not os.path.isdir(run):
        return {"refused": "no .atlas/.run"}
    days = run_retention_days()
    if not days:
        return {"skipped": "retention disabled"}
    cutoff = now - days * 86400
    summary = {"files": 0, "bytes": 0, "crew_dirs": 0}
    for sub in SWEPT_DIRS:
        base = os.path.join(run, sub)
        if os.path.isdir(base) and not os.path.islink(base):
            _sweep_files(base, cutoff, dry_run, summary)
            if sub == "logs":
                _cap_logs(base, cutoff, now, dry_run, summary)
    crew = os.path.join(run, "crew")
    if os.path.isdir(crew) and not os.path.islink(crew):
        for name in os.listdir(crew):
            path = os.path.join(crew, name)
            try:
                if os.path.islink(path) or not os.path.isdir(path) or _newest_mtime(path) >= cutoff:
                    continue
                freed = 0
                for dp, _dn, fns in os.walk(path, followlinks=False):
                    freed += sum(_size(os.path.join(dp, f)) for f in fns)
                if not dry_run:
                    shutil.rmtree(path)
            except OSError:
                continue
            summary["crew_dirs"] += 1
            summary["bytes"] += freed
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--project")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--vacuum", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    try:
        import fcntl
    except ImportError:
        print(json.dumps({"skipped": "no fcntl"}))
        return 0
    os.makedirs(atlas_home(), exist_ok=True)
    lock = open(os.path.join(atlas_home(), "maint.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(json.dumps({"locked": True}))
        return 0
    try:
        now = time.time()
        stamp = load_stamp()
        projects = stamp.get("projects")
        if not isinstance(projects, dict):
            projects = {}
        stamp["projects"] = projects
        result = {"dry_run": args.dry_run}
        if args.force or due(stamp.get("db"), now):
            try:
                result["db"] = _db_part(args.dry_run, args.vacuum)
                if not args.dry_run:
                    stamp["db"] = now
            except Exception as exc:  # noqa: BLE001
                result["db"] = {"error": repr(exc)}
                _record_fault("atlas_maint.db", exc)
        else:
            result["db"] = {"skipped": "fresh"}
        if not args.dry_run:
            result["caches_pruned"] = _prune_status_caches()
            dead = [
                k for k in projects
                if not os.path.isdir(k) or _atlas_db().not_a_project_root(k)
            ]
            for k in dead:
                del projects[k]
            result["projects_dropped"] = len(dead)
        if args.project:
            key = os.path.realpath(args.project)
            if args.force or due(projects.get(key), now):
                result["project"] = clean_project(key, args.dry_run, now)
                if not args.dry_run and "refused" not in result["project"]:
                    projects[key] = now
            else:
                result["project"] = {"skipped": "fresh"}
        if not args.dry_run:
            save_stamp(stamp)
            try:
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import atlas_run_eval

                if atlas_run_eval.maybe_start_scheduled(now):
                    result["run_eval"] = "started"
            except Exception as exc:  # noqa: BLE001
                _record_fault("atlas_maint.run_eval", exc)
        print(json.dumps(result))
        return 0
    finally:
        lock.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        sys.exit(0)
