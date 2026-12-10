"""Project layout checks and fixes, and history redaction.

Split out of atlas_doctor.py; behavior unchanged. Names owned by atlas_doctor.py (and any
name tests patch there) are read through `ad` at call time so patches keep working.
"""

import os

import atlas_db
import atlas_paths
import doctor_layout
from doctor_behaviour_checks import _ro_conn
from doctor_plugin_checks import fix_command


def _project_dir():
    # SessionStart runs in the project cwd; CLAUDE_PROJECT_DIR wins when set.
    return atlas_paths.project_root(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())




def layout_checks(root):
    """Read-only warn-severity results: misplaced .atlas, docs naming, and the
    project-identity counts. Never writes."""
    out = []

    def add(cid, ok, detail, severity="warn"):
        out.append({"check": cid, "ok": ok, "detail": detail, "severity": severity})

    # A non-project root (HOME, Downloads, temp) is never walked and --fix
    # refuses it: report both checks as not applicable, never as passed or
    # as needing a --fix.
    refusal = doctor_layout.layout_refusal(root)
    if refusal:
        add("atlas-layout", True, f"not applicable (n/a): {refusal}")
        add("docs-naming", True, f"not applicable (n/a): {refusal}")
    else:
        found = doctor_layout.check_atlas_layout(root)
        # containers are the one kind --fix never moves (doctor_layout.fix_atlas_layout)
        containers = sum(1 for f in found if f["kind"] == "container")
        manual = "a container folder is not moved: run the `mv` command --fix prints"
        if not containers:
            how = "--fix archives, never deletes"
        elif containers == len(found):
            how = manual
        else:
            how = f"--fix archives, never deletes; {manual}"
        add(
            "atlas-layout",
            not found,
            "all runtime state is at the project root"
            if not found
            else f"{len(found)} misplaced ({how}):\n      "
            + "\n      ".join(doctor_layout.layout_summary(found)),
        )
        bad, naming_err = doctor_layout.docs_naming_status(root)
        if naming_err:
            add("docs-naming", False, f"docs naming lint could not run: {naming_err}", severity="warn")
        else:
            add(
                "docs-naming",
                not bad,
                "docs names conform"
                if not bad
                else f"{len(bad)} file(s) need renaming; run {fix_command()}",
            )
    missing, tagged = doctor_layout.project_memory_status(root)
    add(
        "project-memory",
        not (missing or tagged),
        f"{missing} terminal finding(s) without a .atlas/findings record, "
        f"{tagged} global memory entr(ies) tagged with this project"
        + (" (--fix migrates)" if missing or tagged else ""),
    )
    db = atlas_db.db_path()
    conn = _ro_conn(db) if os.path.exists(db) else None
    if conn is None:
        add("project-identity", True, "no atlas.db to inspect")
        return out
    try:
        counts, rows = doctor_layout.check_project_identity(conn)
        repairable = len(doctor_layout.repairable_identity_rows(conn, rows))
    except Exception as e:  # missing table on a very old DB
        add("project-identity", False, f"cannot inspect project identity: {e}", severity="warn")
        return out
    finally:
        conn.close()
    idle = counts["git_subdir"] + counts["inside_atlas"] - repairable
    add(
        "project-identity",
        not repairable,
        f"{counts['git_subdir']} git-subdir, {counts['inside_atlas']} inside-.atlas, "
        f"{counts['worktree_temp']} worktree/temp, "
        f"{counts['missing']} missing-on-disk project row(s); "
        + (f"{repairable} repairable (--fix re-points runs/facets), " if repairable else "")
        + f"{idle} with nothing to re-point",
    )
    return out




def hook_layout_notes(cwd):
    """SessionStart: report (never fix) .atlas layout, docs naming and project
    memory; only --fix moves anything. Returns printable lines; empty when clean.
    All notes share one line and one trailing `run <cmd>` (the hook prints it
    into the model context, so repeating the command three times is waste)."""
    lines = []
    try:
        line = doctor_layout.hook_layout(cwd, fix_hint=False)
        if line:
            lines.append(line)
        # --fix refuses a non-project root, so never advise it there
        refused = doctor_layout.layout_refusal(atlas_paths.project_root(cwd))
        n = 0 if refused else len(doctor_layout.docs_naming_violations(cwd))
        if n:
            lines.append(
                f"docs naming: {n} files need renaming"
            )
        miss, tagged = doctor_layout.project_memory_status(cwd)
        if miss or tagged:
            lines.append(
                f"project memory: {miss} finding(s) unrecorded, {tagged} global "
                f"memory entr(ies) to migrate"
            )
    except Exception as e:  # a hook never breaks the session
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
    return [f"{'; '.join(lines)}; run {fix_command()}"] if lines else []




def _fix_project_layout(root):
    for m in doctor_layout.fix_atlas_layout(
        doctor_layout.check_atlas_layout(root), root
    ):
        print(
            f"FIX: layout {m['status']}: {m['src']} -> {m['dest']} {m['reason']}".rstrip()
        )
    try:
        for old, new in doctor_layout.fix_docs_naming(root):
            print(f"FIX: docs rename: {old} -> {new}")
    except Exception as e:
        print(f"FIX: docs rename failed: {e}")
    try:
        for line in doctor_layout.fix_project_memory(root):
            print(f"FIX: {line}")
    except Exception as e:
        print(f"FIX: project memory failed: {e}")




def fix_layout_all(root):
    """--fix: archive stray .atlas, apply docs renames, re-point project rows.
    The project-scoped repairs are skipped, with the reason, when `root` is
    HOME or another non-project folder."""
    refusal = doctor_layout.layout_refusal(root)
    if refusal:
        print(f"FIX: layout repair skipped: {refusal}")
    else:
        _fix_project_layout(root)
    db = atlas_db.db_path()
    if os.path.exists(db):
        conn = atlas_db.connect()
        try:
            counts, _rows = doctor_layout.check_project_identity(conn)
            changed = doctor_layout.fix_project_identity(conn, db)
            for old, new in changed:
                print(f"FIX: project row {old} -> {new}")
            idle = counts["git_subdir"] + counts["inside_atlas"] - len(changed)
            print(
                f"FIX: project identity: rows re-pointed {len(changed)}, "
                f"nothing to re-point {idle}"
            )
        finally:
            conn.close()




# (table, column) pairs holding free text that may carry a secret or NPI. Paths
# that act as identity (session_logs.transcript_path) are deliberately absent.
REDACT_COLUMNS = (
    ("messages", "text"),
    ("messages", "thinking"),
    ("user_prompts", "text"),
    ("user_prompts", "norm"),
    ("tool_calls", "input_summary"),
    ("tool_calls", "error_snippet"),
    ("tool_calls", "target"),
    ("session_logs", "cwd"),
    ("session_logs", "git_branch"),
)


REDACT_MEMORY_TARGETS = ("memory", "project")  # MEMORY.md and PROJECT.md




def redact_history(conn, apply=False, batch=500):
    """Run atlas_memory.redact_secrets over text already stored in atlas.db and
    the memory files. Dry run unless apply=True. Each batch is one transaction
    (rolled back on error); rows are only written when redaction changes them,
    so a second run is a no-op. Returns {"table.column": rows_changed,
    "memory.entries": entries_changed}."""
    import atlas_memory

    counts = {}
    for table, column in REDACT_COLUMNS:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            continue
        changed, last = 0, 0
        while True:
            rows = conn.execute(
                f"SELECT rowid, {column} FROM {table} "
                f"WHERE rowid > ? AND {column} IS NOT NULL ORDER BY rowid LIMIT ?",
                (last, batch),
            ).fetchall()
            if not rows:
                break
            last = rows[-1][0]
            updates = [
                (new, rid)
                for rid, old in rows
                if isinstance(old, str)
                and (new := atlas_memory.redact_secrets(old)) != old
            ]
            changed += len(updates)
            if apply and updates:
                try:
                    conn.execute("BEGIN")
                    conn.executemany(
                        f"UPDATE {table} SET {column}=? WHERE rowid=?", updates
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
        counts[f"{table}.{column}"] = changed

    entries_changed = 0
    for target in REDACT_MEMORY_TARGETS:
        path = atlas_memory._path_for(target)
        if not path.is_file():
            continue
        with atlas_memory._file_lock(path):
            entries = atlas_memory._read_file(path)
            fixed = [atlas_memory.redact_secrets(e) for e in entries]
            n = sum(1 for a, b in zip(entries, fixed) if a != b)
            entries_changed += n
            if apply and n:
                atlas_memory._write_file(path, fixed)
    counts["memory.entries"] = entries_changed
    return counts
