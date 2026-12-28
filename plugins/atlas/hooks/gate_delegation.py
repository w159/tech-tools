"""Stop-gate in-flight dispatch, shell-edit, delegation and unmerged-branch checks.

Split out of completion_gate_core.py with no behavior change. Names that live in
other gate modules are read through `core`, a late-bound proxy for
completion_gate_core, so a test that patches completion_gate_core reaches every caller.
"""

from __future__ import annotations

import contextlib
import json
import os
import shlex
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

from gate_core_ref import core


_IN_FLIGHT_DISPATCH_TYPES = {"subagent", "workflow", "teammate"}


_TERMINAL_TASK_STATUSES = {"completed", "failed", "killed", "cancelled", "stopped"}


# A team record older than this never counts as in flight. `atlas_mux wait` defaults to
# a shorter timeout, so a record this old belongs to a wedged or forgotten team; the gate
# must not block a Stop for ever on it. Six hours covers a long real run.
TEAM_IN_FLIGHT_MAX_AGE_S = 6 * 3600


def _team_in_flight(root, session_id: str, now: float | None = None) -> bool:
    """True when a tmux team launched by this session still has a running member."""
    return bool(_teams_in_flight(root, session_id, now))


def _unwatched_teams(root, session_id: str) -> list:
    """In-flight tmux teams of this session with no live `atlas_mux wait` process.

    A member's exit wakes no one: a lead that stops with such a team idles until the
    user speaks (2026-11-24: four workers done at 17:02, lead idle until 18:39)."""
    try:
        import atlas_mux

        # --team-id is free text; only NAME_RE ids may be quoted in the (w) block reason.
        return [
            t
            for t in _teams_in_flight(root, session_id)
            if atlas_mux.NAME_RE.match(t) and not atlas_mux.team_watched(str(root), t)
        ]
    except Exception:  # noqa: BLE001 -- a probe failure must never block
        return []


def _unheard_note(cwd, session_id: str) -> str:
    """Teams that finished after their `wait` was killed, said once to the lead. "" on any error."""
    try:
        import atlas_paths

        # this runs after most tool calls: no marker, no board or atlas_mux import
        root = atlas_paths.project_root(cwd or None)
        if not session_id or not any((Path(root) / ".atlas" / ".run" / "teams").glob("*.waiter*")):
            return ""
        import atlas_mux
        import atlas_todo
        import worker_inbox

        if worker_inbox.is_worker_env():
            return ""

        return atlas_mux.unheard_note(str(root), atlas_todo.lead_name(session_id), session_id)
    except Exception:  # noqa: BLE001 -- a notice must never break the hook
        return ""


def _teams_in_flight(root, session_id: str, now: float | None = None) -> list:
    """Ids of the tmux teams launched by this session that still have a running member.

    Reads the record `atlas_mux wait` trusts: `.atlas/.run/teams/<id>.json` (reap
    archives it, so archived records are ignored), a live tmux session
    `atlas-<id>`, and each member's last board note (`atlas_mux._exited`, scoped to
    the record's `created`). Ignores: another session's team, a record older than
    TEAM_IN_FLIGHT_MAX_AGE_S, a dead tmux session, a team whose members all exited.
    Missing/unreadable record or any error -> no team (never fail open)."""
    found: list = []
    if not session_id:
        return found
    try:
        import atlas_mux
        import atlas_todo

        lead = atlas_todo.lead_name(session_id)
        now = time.time() if now is None else now
        for rec_path in sorted((Path(root) / atlas_mux.TEAMS_REL).glob("*.json")):
            try:
                team = json.loads(rec_path.read_text(encoding="utf-8"))
                source = team.get("source") or {}
                if team.get("lead") != lead and source.get("session") != session_id:
                    continue
                created = team.get("created")
                if not isinstance(created, (int, float)) or now - created > TEAM_IN_FLIGHT_MAX_AGE_S:
                    continue
                tid = str(team.get("team_id") or rec_path.stem)
                if team.get("transport") in ("claude-bg",):
                    continue  # no tmux session to probe
                if atlas_mux._tmux("has-session", "-t", f"={atlas_mux._session(tid)}").returncode != 0:
                    continue
                if any(
                    not atlas_mux._exited(str(root), m["name"], float(created))
                    for m in team.get("members") or []
                ):
                    found.append(tid)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                continue
    except Exception:  # noqa: BLE001 -- a probe failure must read as "not in flight"
        return []
    return found


def _has_in_flight_dispatch(data: dict, root=None) -> bool:
    """True when the Stop payload's `background_tasks` lists a dispatched
    subagent/workflow/teammate that has not reached a terminal status.

    Per the hooks docs (Stop input `background_tasks`: id, type, status,
    description, agent_type), each entry's `type` distinguishes a dispatched
    task from a long-running shell or monitor job. Only subagent/workflow/
    teammate count here: a `shell` or `monitor` task is probed by
    `_has_running_background_job`, which silences the gate only under a
    non-`done` header. A turn with dispatched work
    still in flight is not a completion claim, so the gate stays silent
    rather than blocking (and re-blocking) on every Stop of a wave.
    Absent/malformed `background_tasks` -> no suppression (current
    behavior)."""
    tasks = data.get("background_tasks")
    for task in tasks if isinstance(tasks, list) else []:
        if not isinstance(task, dict):
            continue
        if str(task.get("type", "")).lower() not in _IN_FLIGHT_DISPATCH_TYPES:
            continue
        if str(task.get("status", "")).lower() not in _TERMINAL_TASK_STATUSES:
            return True
    # tmux team members are processes, not Stop-payload tasks: ask the team record.
    return root is not None and _team_in_flight(root, str(data.get("session_id") or ""))


def _has_running_background_job(data: dict) -> bool:
    """True when `background_tasks` lists a non-terminal `shell` or `monitor`
    task. The gate yields to it under a non-`done` status header, or when
    open todos (i) are the only failing letter."""
    tasks = data.get("background_tasks")
    return any(
        isinstance(t, dict)
        and str(t.get("type", "")).lower() in ("shell", "monitor")
        and str(t.get("status", "")).lower() not in _TERMINAL_TASK_STATUSES
        for t in (tasks if isinstance(tasks, list) else [])
    )


def _shell_changed_code(root, session_id: str) -> list:
    """Target-code paths (absolute) a shell command changed this session, minus
    files another session's agents wrote in this shared worktree. The union
    partner of the Write/Edit tool events for (a)-(l). Fail open ([])."""
    try:
        import atlas_scope

        # a name ending in "/" is a nested repository or worktree, not a file
        rels = [p for p in _shell_dirty_edits(root, session_id) if not p.endswith("/")]
        if not rels:
            return []
        paths = [
            p
            for p in (_abs_path(r, root) for r in rels)
            if atlas_scope.is_target_code(p, str(root)) and core._target_exists(p, root)
        ]
        if not paths:
            return []
        import atlas_db

        conn = atlas_db.connect()
        try:
            rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
                conn, session_id
            )
            started = atlas_db.run_started_at(conn, rid) if rid is not None else None
            theirs = (
                _other_session_writes(conn, session_id, started, root)
                if started is not None
                else set()
            )
        finally:
            conn.close()
        return [p for p in paths if p not in theirs]
    except Exception:
        return []


def _code_elsewhere_in_git(root, session_id: str) -> list | None:
    """Code this session may have written that `_shell_changed_code` does not report: a deleted or reverted file, a
    commit made since SessionStart that a branch or a reflog still names (detached, reset, stashed), or dirt in another
    worktree. Another session's work in this repository counts too, which only keeps the stricter path; checking out
    older commits does not. None when a git work tree cannot be judged (no snapshot, git error). Not seen: files git
    ignores, anything outside this repository, and a detached commit whose worktree is gone."""
    import subprocess

    import atlas_scope
    import session_boot_core

    top = atlas_scope.project_root(str(root))
    if not os.path.exists(os.path.join(top, ".git")):
        return []  # not a git work tree: nothing to compare
    try:
        with open(session_boot_core.snapshot_path(root, session_id), encoding="utf-8") as fh:
            snap = json.load(fh)
        before, now, dirt_now = snap["git"], session_boot_core.git_state(root), session_boot_core.dirty_map(root)
        if now is None or dirt_now is None:
            return None
        if None in now["worktrees"].values():
            return None
        out = []
        for tree, dirt in now["worktrees"].items():
            old = before["worktrees"].get(tree) or {}
            out += [os.path.join(tree, p) for p in {*dirt, *old} if dirt.get(p) != old.get(p)]
        log = subprocess.run(["git", "log", "--cc", "-z", "--name-only", "--no-renames", "--format=",
                              f"--since-as-filter=@{int(before['at'])}", "--branches", "--reflog", "--not", *before["tips"]],
                             cwd=str(root), capture_output=True, timeout=10, check=True).stdout
        seen = [r.strip("\n") for r in log.decode("utf-8", "replace").split("\0") if r.strip("\n")]
        # a name ending in "/" is a nested repository or worktree, not a file
        seen += [p for p in core._shell_dirty_edits(root, session_id) if not p.endswith("/") and not core._target_exists(p, root)]
        seen += [p for p in snap["paths"] if p not in dirt_now]  # dirt from before the session that it threw away
        return out + [p for p in (_abs_path(r, top) for r in seen) if atlas_scope.is_target_code(p, str(root))]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        return None


def _shell_dirty_edits(root, session_id: str) -> list:
    """Non-docs paths that are dirty now but absent from, or changed since, the
    SessionStart snapshot (hooks/session_boot.py write_dirty_snapshot): code a
    main thread wrote through the shell, which no Write/Edit event records.
    Pre-existing dirt left untouched hashes the same and is not counted.
    Fail open ([]) on no root, no/corrupt snapshot, git error."""
    if root is None or not session_id:
        return []
    key = (str(root), session_id)
    if core._SHELL_MEMO is not None and key in core._SHELL_MEMO:
        return core._SHELL_MEMO[key]
    out = _shell_dirty_edits_uncached(root, session_id)
    if core._SHELL_MEMO is not None:
        core._SHELL_MEMO[key] = out
    return out


def _accepted_path(root, session_id: str) -> str:
    import session_boot

    return session_boot.snapshot_path(root, session_id)[: -len(".json")] + ".accepted.json"


def _accept_ledger(root, session_id: str) -> None:
    """The ledger: on an allowed Stop, record the dirty map the gate just accepted.
    The next prompt's shell-dirt diff starts from here, so accepted work is not
    re-flagged on a later Stop ('what's left?' blocked on code already passed).
    Best-effort: a failed write only leaves the SessionStart baseline in force."""
    if root is None or not session_id:
        return
    try:
        import session_boot

        now = session_boot.dirty_map(root)
        if now is None:
            return
        target = _accepted_path(root, session_id)
        if not os.path.isdir(os.path.dirname(target)):
            return  # no SessionStart snapshot dir: nothing to rebase
        tmp = target + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"session": session_id, "at": time.time(), "paths": now}, fh)
        os.replace(tmp, target)
    except Exception:  # noqa: BLE001, S110 -- the ledger never changes a verdict
        pass


def _shell_dirty_edits_uncached(root, session_id: str) -> list:
    try:
        import session_boot_core as session_boot

        with open(session_boot.snapshot_path(root, session_id), encoding="utf-8") as fh:
            before = json.load(fh)["paths"]
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            with open(_accepted_path(root, session_id), encoding="utf-8") as fh:
                accepted = json.load(fh)["paths"]
            if isinstance(accepted, dict):
                before = accepted
        now = session_boot.dirty_map(root)
        if not isinstance(before, dict) or now is None:
            return []
        return sorted(p for p, h in now.items() if before.get(p) != h)
    except Exception:
        return []


def _abs_path(p: str, root) -> str:
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(str(root or ""), p))


def _other_session_writes(conn, session_id: str, since, root) -> set:
    """Absolute paths that OTHER sessions' tool_calls (any is_sidechain) wrote
    since `since`. Fail open: empty set on any error."""
    out = set()
    try:
        import atlas_db

        for (summary,) in conn.execute(
            "SELECT input_summary FROM tool_calls WHERE session_id<>? AND ts>=? "
            "AND LOWER(tool_name) IN ('write','edit','multiedit','notebookedit') "
            f"AND {atlas_db.TOOK_EFFECT}",
            (session_id, since),
        ):
            d = json.loads(summary or "{}")
            p = d.get("file_path") or d.get("path")
            if isinstance(p, str) and p:
                out.add(_abs_path(p, root))
    except Exception:
        return set()
    return out


def _missing_delegation(session_id: str, transcript_path: str = "", root=None) -> list:
    """(m) Main-thread code writes with no dispatch; fail open on any error.

    Returns the non-docs file paths that triggered the condition (F9: the
    block names them), or [] when there is no delegation block. Unlike the
    other code gates, sidechain writes and inherited git dirt do
    not establish a main-thread change. Current-turn dispatches are read
    directly before Stop-time transcript ingestion has caught up. Code written
    through the shell counts too when `root` has a SessionStart dirty snapshot.

    `transcript_path` is the harness-supplied transcript path, opened READ-ONLY
    (pi-lens path-traversal flags on these opens are deliberate: the hook only
    reads what the harness handed it, and fails open on any read error).
    """
    if "/subagents/" in transcript_path.replace("\\", "/"):
        return []
    # An atlas_mux tmux worker is itself the dispatched implementer (a
    # main-thread `claude -p --agent` session); demanding a dispatch from it
    # only makes it overwrite its report. Same marker as worker_inbox.
    if (os.environ.get("ATLAS_WORKER_NAME") or "").strip():
        return []
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return []
        started = atlas_db.run_started_at(conn, rid)
        if started is None:
            return []
        paths = [
            row[0]
            for row in conn.execute(
                "SELECT path FROM events WHERE run_id=? AND context='main' "
                "AND tool IN ('Write','Edit','MultiEdit','NotebookEdit') AND path IS NOT NULL",
                (rid,),
            )
        ]
        for (summary,) in conn.execute(
            "SELECT input_summary FROM tool_calls WHERE session_id=? AND ts>=? "
            "AND is_sidechain=0 AND tool_name IN ('Write','Edit','MultiEdit','NotebookEdit') "
            f"AND {atlas_db.TOOK_EFFECT}",
            (session_id, started),
        ):
            paths.append(json.loads(summary or "{}").get("file_path") or "")
        exempt = core._delegation_exempt()
        if exempt is None:
            return []  # contract unreadable: fail open, never block
        dirs, exts = exempt
        run_code = [p for p in paths if p and core._is_delegation_code(p, dirs, exts, root)]
        shell_code = _shell_dirty_edits(root, session_id)
        if shell_code:
            # Dirt another session's agents wrote in this shared worktree is not ours.
            theirs = _other_session_writes(conn, session_id, started, root)
            shell_code = [p for p in shell_code if _abs_path(p, root) not in theirs]

        def _live(ps):
            # URI-shaped records (agent:// IRC, xd:// devices) are not files: drop
            # them before the existence check so they can neither block nor be
            # named in the (m) clause. F2 (refuted-phantom class): a recorded path
            # can be gone by block time, so re-verify existence.
            return [p for p in ps if not core.is_uri_path(p) and core._target_exists(p, root)]

        run_code, shell_code = _live(run_code), _live(shell_code)
        if not core._nondocs_changed(run_code + shell_code):
            return []

        # Dispatch tool names are case-insensitive: Claude says Task/Agent, omp says `task`.
        # Shell dirt is diffed against the SessionStart snapshot, so it is
        # SESSION-scoped: a dispatch in an earlier run of this session covers it.
        # Write/Edit records are run-scoped: they need a dispatch in this run.
        def _dispatched(session_wide):
            since = 0 if session_wide else started
            run_ids = (
                [
                    r[0]
                    for r in conn.execute(
                        "SELECT id FROM runs WHERE session_id=?", (session_id,)
                    )
                ]
                if session_wide
                else [rid]
            )
            for run_id in run_ids:
                if conn.execute(
                    "SELECT 1 FROM dispatches WHERE run_id=? LIMIT 1", (run_id,)
                ).fetchone():
                    return True
                if conn.execute(
                    "SELECT 1 FROM events WHERE run_id=? AND context='main' "
                    "AND LOWER(tool) IN ('task','agent') LIMIT 1",
                    (run_id,),
                ).fetchone():
                    return True
            if conn.execute(
                "SELECT 1 FROM tool_calls WHERE session_id=? AND ts>=? "
                "AND is_sidechain=0 AND LOWER(tool_name) IN ('task','agent') "
                f"AND {atlas_db.TOOK_EFFECT} LIMIT 1",
                (session_id, since),
            ).fetchone():
                return True
            return any(when >= since for when in _transcript_dispatch_times())
        # (m) scans the transcript once per Stop, not once per _dispatched call.
        _times: list = []

        def _transcript_dispatch_times():
            if _times or not transcript_path:
                return _times[1:]
            _times.append(None)  # sentinel: scanned, so an empty result is not re-scanned
            calls, refused = [], set()  # a dispatch a hook refused never ran, so it checked nothing
            try:
                with open(transcript_path, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue  # a torn or non-JSON line must not abort the gate
                        if not isinstance(rec, dict) or rec.get("isSidechain"):
                            continue
                        when = core._parse_iso_epoch(rec.get("timestamp"))
                        if when is None:
                            continue
                        msg = rec.get("message")
                        content = (msg.get("content") if isinstance(msg, dict) else None) or []
                        if isinstance(msg, dict) and msg.get("role") == "toolResult" and msg.get("isError"):
                            refused.add(msg.get("toolCallId"))  # omp
                        for b in content if isinstance(content, list) else ():
                            if not isinstance(b, dict):
                                continue
                            # Claude: type tool_use; omp: type toolCall (same `name` field).
                            if b.get("type") in {"tool_use", "toolCall"} and str(b.get("name") or "").lower() in {"task", "agent"}:
                                calls.append((b.get("id"), when))
                            elif b.get("type") == "tool_result" and b.get("is_error"):
                                refused.add(b.get("tool_use_id"))
                _times.extend(when for cid, when in calls if cid is None or cid not in refused)
            except OSError:
                _times.clear()  # unreadable: leave the outer fail-open to decide, rescan next call
                raise
            return _times[1:]

        if shell_code and _dispatched(True):
            shell_code = []
        if run_code and _dispatched(False):
            run_code = []
        # One file per absolute path: events log it relative, tool_calls
        # absolute, and every edit of it is another row.
        seen, out = set(), []
        for p in run_code + shell_code:
            key = _abs_path(p, root)
            if key not in seen:
                seen.add(key)
                out.append(p)
        return out
    except Exception:
        return []
    finally:
        if conn is not None:
            conn.close()


def _row_touched_since(root: Path, row: dict, started: float) -> bool:
    """True when the worker row has a commit ahead of HEAD made at/after
    `started` (-1s slack), or is dirty with a file modified then. Any git
    error keeps the row (returns True)."""
    cutoff = started - 1
    try:
        p = subprocess.run(
            ["git", "-C", str(root), "log", "--format=%ct", f"HEAD..{row['branch']}"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if p.returncode != 0:
            return True
        if any(float(t) >= cutoff for t in p.stdout.split()):
            return True
        if not row.get("dirty"):
            return False
        wt = row.get("worktree")
        if not wt:
            return True
        s = subprocess.run(
            ["git", "-C", str(wt), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if s.returncode != 0:
            return True
        for ln in s.stdout.splitlines():
            name = ln[3:].split(" -> ")[-1].strip().strip('"')
            try:
                if (Path(wt) / name).stat().st_mtime >= cutoff:
                    return True
            except OSError:
                continue
        return False
    except Exception:  # noqa: BLE001 -- keep the row
        return True


def _unmerged_worker_branches(root: Path, started=None, session: str = "") -> list:
    """(q) Rows from `atlas_wt.py status` for worker/* branches with commits not
    yet merged or a dirty worktree. With a numeric `started`, only rows with
    work from this run count. With a `session`, only branches of members of
    this session's teams count (another session's or a stale branch never
    blocks). ATLAS_WT_GATE=off disables; fail-open."""
    if core._switch_off("ATLAS_WT_GATE"):
        return []
    try:
        mine = None
        if session:
            mine = set()
            for rec in core._team_records(root, session, started):
                mine |= set(rec["members"])
            if not mine:
                return []
        p = subprocess.run(
            [sys.executable, str(core._WT_SCRIPT), "--root", str(root), "status"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if p.returncode != 0:
            return []
        rows = [r for r in json.loads(p.stdout) if not r["merged"] or r["dirty"]]
        if mine is not None:
            rows = [r for r in rows if r.get("agent") in mine]
        if isinstance(started, (int, float)) and not isinstance(started, bool):
            rows = [r for r in rows if _row_touched_since(root, r, started)]
        return rows
    except Exception:  # noqa: BLE001 -- fail open
        return []


def _unmerged_reason_part(rows: list) -> str:
    names = ", ".join(
        f"{r['branch']} (+{r['ahead']}{', dirty' if r['dirty'] else ''})" for r in rows
    )
    return (
        f"  (q) Unmerged worker branches: {names}.\n"
        f'  -> python3 "{core._WT_SCRIPT}" merge {rows[0].get("agent") or rows[0]["branch"].removeprefix("worker/")}'
    )


def _safe_name(text: str, limit: int = 80) -> str:
    """A branch or worktree name made safe to echo in a Stop reason. Git allows U+2028, U+0085
    and U+202E in a ref name, so besides newlines and backticks every control, format and line
    separator character goes; at most `limit` characters."""
    text = "".join(" " if c.isspace() else c for c in str(text).replace("`", ""))
    text = "".join(c for c in text if not unicodedata.category(c).startswith("C"))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def _closeout_reason(data: dict, root: Path, session: str = "") -> str:
    """(y) Close-out: the reply header says `done` while agent-made branches or worktrees are
    still open (atlas_git.leftovers), or while nobody has said whether a branch this session made
    was the owner's ask (atlas_git.unsaid). Returns the block text, or "" for any other header, a
    worker seat, a sidechain, a root that is not a git repo, no leftovers, ATLAS_WT_GATE=off
    or any error (fail open). Same loop cap as (q)."""
    try:
        if core._switch_off("ATLAS_WT_GATE") or core._is_worker_session():
            return ""
        if core._payload_is_sidechain(data):
            return ""
        m = core.parse_status_header(str(data.get("last_assistant_message") or ""))
        if not m or m.group(1).strip().lower() != "done":
            return ""
        scripts = str(Path(core._WT_SCRIPT).parent)
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import atlas_git  # the one place that knows what "agent-made" means

        rows = atlas_git.leftovers(root)
        asked = atlas_git.unsaid(root, session)
        question = ""
        if asked:
            name = asked[0] if _safe_name(asked[0]) == asked[0] else "<branch>"
            more = f" (then the same for {', '.join(_safe_name(b) for b in asked[1:5])})" if len(asked) > 1 else ""
            question = f"  (y) Branch {_safe_name(asked[0])}: {atlas_git.say_whose(name)}{more}"
        if not rows:
            return question
        shown = "; ".join(
            f"{_safe_name(r.get('name', ''))} ({r.get('kind', '?')}, {r.get('state', '?')})"
            for r in rows[:5]
        )
        more = f", and {len(rows) - 5} more" if len(rows) > 5 else ""
        fix = "python3 " + shlex.quote(str(Path(scripts) / "atlas_git.py")) + " finish"
        # Uncommitted tracked work cannot be committed by the lead without the owner's ask,
        # so finish would refuse: send the owner the decision instead of a loop.
        dirty = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        head = f"  (y) Agent-made branches or worktrees are still open: {shown}{more}.\n"
        text = (question + "\n" if question else "") + head + (
            f"  -> {fix}  (merges them home locally and removes them; a branch the user asked for stays as it is)."
        )
        if dirty:
            return text + (
                "\n  `finish` will refuse while tracked files have uncommitted changes, and only the "
                "owner can decide to commit them: ask under `DECISION NEEDED:` and use a header other than `done`."
            )
        return text + (
            "\n  If it reports a conflict, ask under `DECISION NEEDED:` and use a header other than `done`."
        )
    except Exception:  # noqa: BLE001 -- fail open
        return ""
