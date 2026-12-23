#!/usr/bin/env python3
"""Durable todo board shared by the orchestrator, its subagents, and the dashboard.

Board file: <project>/.atlas/.run/todos.json

Three writers share one store:
  - hooks/todo_capture.py mirrors every TodoWrite call (PostToolUse), so the
    session's live plan is on disk without the orchestrator doing anything.
  - The orchestrator uses the CLI (`set`/`add`) when TodoWrite is unavailable
    (Claude Code auto mode drops it) -- the completion gate and the dashboard
    read the same board.
  - Subagents `claim` items before working on them and `complete` them with
    evidence, which is what lets parallel waves share one visible plan.

Item shape:
  {"id": "tab12cd34", "content": str, "status": pending|in_progress|completed,
   "owner": str|None, "claimed_at": float|None, "origin": session|carried|manual,
   "session_id": str|None, "created_at": float, "updated_at": float,
   "evidence": str|None, "completed_at": float|None, "archived": bool,
   "phase": <one of contracts/operating-contract.json todoPhases>}

`phase` is optional and present only when valid: an item whose phase is unknown
or unset simply has no `phase` key (never null, never an error). It comes from
an explicit `phase` field or, failing that, the content prefix `[<phase>] `
(for example `[verify] run the suites`), which is how Claude TodoWrite items
carry it.

Origin semantics:
  session  -- written by (or mirrored from) the orchestrating session; a TodoWrite
             mirror or `set` replaces exactly these items for that session.
  carried  -- unfinished items session_boot carried into the current session.
  manual   -- added from the dashboard/CLI by a human; TodoWrite mirrors never
              touch them, and the completion gate does not count them.

Stdlib only. Same fcntl/msvcrt lock pattern as atlas_memory.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlas_paths  # noqa: E402
from atlas_memory import LockTimeout, _file_lock as _raw_file_lock  # noqa: E402

STATUSES = ("pending", "in_progress", "completed", "blocked")
_KEEP_ORIGINS = (
    "manual",
    "advisor",
)  # never mirrored away or carried over; sweep() ages advisor notes out
_ADVISOR_TTL_S = 2 * 3600
_CARRY_MAX_AGE_S = 86400  # older than this at boot: archived, not carried
_CARRY_MAX_CARRIES = 2  # already carried this many times: archived
_CARRY_FRESH_S = 2 * 3600  # touched this recently: a live session's item, never expired
_ARCHIVE_AGE_S = 7 * 86400  # archived longer than this: moved out of todos.json
LEAD_IDLE_TTL_S = 2 * 3600  # idle lead channel without exit_code (crashed session)
BOARD_DIR = ".atlas/.run"
BOARD_NAME = "todos.json"
_CLAIM_STALE_S = 30 * 60  # a claim older than this can be taken over
CONTRACT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "contracts",
    "operating-contract.json",
)
_PHASE_PREFIX = re.compile(r"^\[([A-Za-z]+)\]\s")
_todo_phases_cache: Optional[tuple] = None


def todo_phases() -> tuple:
    """The phase ids an item may carry: contracts/operating-contract.json
    `todoPhases`, in contract order. An unreadable or malformed contract yields
    () so no item gets a phase (fail open: phases are presentation)."""
    global _todo_phases_cache
    if _todo_phases_cache is None:
        try:
            with open(CONTRACT_PATH, "r", encoding="utf-8") as fh:
                raw = json.load(fh).get("todoPhases")
            ok = isinstance(raw, list) and all(isinstance(p, str) for p in raw)
            _todo_phases_cache = tuple(raw) if ok else ()
        except (OSError, ValueError, AttributeError):
            _todo_phases_cache = ()
    return _todo_phases_cache


def _norm_phase(phase: Any) -> Optional[str]:
    """`phase` as a contract phase id, else None (unknown is absent, not an error)."""
    if not isinstance(phase, str):
        return None
    p = phase.strip().lower()
    return p if p in todo_phases() else None


def _entry_phase(entry: Any) -> Optional[str]:
    """Phase of one imported todo entry: its explicit `phase` key when that is a
    contract phase, else the `[<phase>] ` prefix of its content, else None."""
    if not isinstance(entry, dict):
        return None
    explicit = _norm_phase(entry.get("phase"))
    if explicit:
        return explicit
    m = _PHASE_PREFIX.match(str(entry.get("content") or "").strip())
    return _norm_phase(m.group(1)) if m else None


# --- root + path ---------------------------------------------------------------


def _worktree_main_root(worktree: str) -> Optional[str]:
    """Kept for callers/tests; the logic lives in atlas_paths."""
    return atlas_paths.worktree_main_root(worktree)


def find_root(start: Optional[str] = None) -> str:
    """Project root for `start` (default cwd); see atlas_paths.project_root."""
    return atlas_paths.project_root(start)


def _resolve_base(root: Optional[str] = None) -> str:
    """Root resolution for board paths: an explicit root, then
    ATLAS_PROJECT_ROOT, then find_root(). Explicit values are sanitized (cut at
    any `.atlas` component) and a linked-worktree base (`.git` file) maps to the
    main repo root so workers share the lead's board."""
    given = root or os.environ.get("ATLAS_PROJECT_ROOT")
    base = atlas_paths.sanitize(given) if given else find_root()
    if os.path.isfile(os.path.join(base, ".git")):
        main_root = _worktree_main_root(base)
        if main_root:
            return main_root
    return base


def _state_root_ok(base: str) -> bool:
    """False when `base` is HOME/Downloads/a bare temp root, is missing, or its nearest state
    dir is unwritable: board writers then skip quietly instead of creating .atlas there or
    raising PermissionError. Any other writable dir (a fresh repo, a scratch root) passes."""
    import atlas_db

    if not base or not os.path.isdir(base) or atlas_db.not_a_project_root(base):
        return False
    probe = base
    for sub in (".atlas", ".atlas/.run"):
        cand = os.path.join(base, sub)
        if os.path.isdir(cand):
            probe = cand
    return os.access(probe, os.W_OK | os.X_OK)


@contextlib.contextmanager
def _file_lock(path: Path, timeout: Optional[float] = None):
    """atlas_memory._file_lock, except under a stray/unwritable root: no lock file (and no
    mkdir) is created, the body runs unlocked and its save() is a no-op."""
    parts = Path(path).parts
    if ".atlas" in parts:
        base = str(Path(*parts[: parts.index(".atlas")]))
        if not _state_root_ok(base):
            yield
            return
    with _raw_file_lock(path, timeout):
        yield


def board_path(root: Optional[str] = None) -> Path:
    return Path(_resolve_base(root)) / BOARD_DIR / BOARD_NAME


def empty_board(root: str) -> dict:
    return {"version": 1, "root": str(root), "updated_at": time.time(), "items": []}


def load(root: Optional[str] = None) -> dict:
    """Read-only load: an unusable board reads as empty and is left alone."""
    board, _corrupt = _read_state(root)
    return board


def _read_state(root: Optional[str]) -> tuple:
    """Return (board, corrupt). `corrupt` is True only when todos.json EXISTS
    but is unreadable or not a board-shaped mapping; a missing file is not
    corrupt. Read-only callers ignore the flag; writers use it to quarantine
    the file instead of silently saving an empty board over it."""
    path = board_path(root)
    project_root = str(path.parent.parent.parent)
    if not path.exists():
        return empty_board(project_root), False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return empty_board(project_root), True
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return empty_board(project_root), True
    return data, False


def _quarantine_corrupt(root: Optional[str]) -> Optional[str]:
    """Writers only (caller holds the board lock): move an unparseable
    todos.json aside so nothing is silently erased. Returns the archived
    name, or None if there was nothing to move."""
    path = board_path(root)
    if not path.exists():
        return None
    dest = path.with_name(f"{path.name}.corrupt-{time.time_ns()}")
    try:
        os.replace(path, dest)
    except OSError:
        return None
    return dest.name


def _locked_load(root: Optional[str]) -> dict:
    """Writer-side load (caller holds the board lock): if the board file is
    corrupt, archive it to todos.json.corrupt-<ts> before any mutation/save
    and record the event on the notes channel."""
    board, corrupt = _read_state(root)
    if not corrupt:
        return board
    moved = _quarantine_corrupt(root)
    if moved:
        try:
            note(
                root,
                "board",
                f"todos.json was corrupt; preserved as {moved}; board reset",
                to="all",
            )
        except OSError:
            pass  # best-effort record; the archived file is the real safety
    return board


_CHECKOUT = Path(__file__).resolve().parents[3]  # the source checkout this script lives in


def _refuse_test_write_to_checkout(path: Path) -> None:
    """A test (marker set by scripts/_test_isolation) must never write the board of the checkout it runs from:
    that is the live project board (phantom plan rows once blocked the completion gate)."""
    if os.environ.get("_ATLAS_TEST_ISOLATED_ROOT") and path.resolve().is_relative_to(_CHECKOUT):
        raise RuntimeError(f"test isolation: refusing to write the real project board {path}; use a temp project root")


def save(root: Optional[str], board: dict) -> None:
    path = board_path(root)
    _refuse_test_write_to_checkout(path)
    if not _state_root_ok(str(path.parent.parent.parent)):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    board["version"] = 1
    board["root"] = str(path.parent.parent.parent)
    board["updated_at"] = time.time()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(board, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# --- helpers -------------------------------------------------------------------


def _now() -> float:
    return time.time()


def _new_id() -> str:
    return "t" + uuid.uuid4().hex[:8]


def _norm_status(status: Any) -> str:
    s = str(status or "pending").lower()
    return s if s in STATUSES else "pending"


def _active(items: List[dict]) -> List[dict]:
    return [i for i in items if not i.get("archived")]


def _for_session(items: List[dict], session_id: Optional[str]) -> List[dict]:
    if session_id:
        return [i for i in _active(items) if i.get("session_id") == session_id]
    return _active(items)


def open_items(board: dict, session_id: Optional[str]) -> List[dict]:
    """THE open-work rule: the rows Stop counts as `N open todo item(s)`. Active, not a
    human's manual note, stamped with this session, not completed, and not a carried row
    this session never updated. The completion gate
    (hooks/completion_gate_core._board_open_todos), the gates rows and `counts()["open"]`
    all read it, so no surface can call open work done."""
    return [
        i
        for i in _active(board.get("items", []))
        if i.get("origin") != "manual"
        and i.get("session_id") == session_id
        and i.get("status") != "completed"
        # carry_over leaves updated_at alone, so a later one means this session took it up
        and not (
            i.get("origin") == "carried"
            and i.get("carried_at")
            and float(i.get("updated_at") or 0) <= float(i["carried_at"])
        )
    ]


def plan_evidence(board: dict, session_id: Optional[str]) -> Tuple[int, int]:
    """(done rows carrying evidence, done rows) over the plan the mod counts (mod/data/todos.ts
    planBasis): this session's own rows (stamped with it or with none), no dispatch rows, advisor
    notes, stubs or still-open carried rows. The `Evidence captured` gates row and the core tab's
    `evidence n of m` both state this."""
    done = [
        i
        for i in _active(board.get("items", []))
        if i.get("origin") not in ("dispatch", "advisor")
        and (i.get("origin") != "carried" or i.get("status") == "completed")
        and str(i.get("content") or "").strip().lower() not in ("", "placeholder")
        and (
            not session_id
            or not i.get("session_id")
            or i.get("session_id") == session_id
        )
        and i.get("status") == "completed"
    ]
    return sum(1 for i in done if str(i.get("evidence") or "").strip()), len(done)


def run_dispatch_count(session_id: Optional[str]) -> Optional[int]:
    """Dispatches of this session's current-or-latest run, from the DB `dispatches`
    table (the source completion_gate_core._run_dispatch_count reads). None when
    there is no session, no run or the DB cannot be read."""
    if not session_id:
        return None
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return None
        return conn.execute(
            "SELECT COUNT(*) FROM dispatches WHERE run_id=?", (rid,)
        ).fetchone()[0]
    except Exception:
        return None
    finally:
        if conn is not None:
            conn.close()


def counts(board: dict, session_id: Optional[str] = None) -> dict:
    """needed / remaining / complete for the board (or one session's slice)."""
    items = _for_session(board.get("items", []), session_id)
    done = sum(1 for i in items if i.get("status") == "completed")
    total = len(items)
    board_dispatches = sum(1 for i in items if i.get("origin") == "dispatch")
    plan = total - board_dispatches
    # The tally says what the run did, not what the board still holds: board rows are
    # session-filtered and pruned, so a run with 84 dispatches read "0 dispatches".
    run_total = run_dispatch_count(session_id)
    dispatches = board_dispatches if run_total is None else max(run_total, board_dispatches)
    # Stop's own open count (open_items); only meaningful for a session slice.
    open_now = len(open_items(board, session_id)) if session_id else total - done
    # Plain words, the Board tab's split: `5 items, 3 dispatch rows`, never the 8-row total read as a plan.
    base = (
        f"{plan} items, {dispatches} dispatch row{'' if dispatches == 1 else 's'}"
        if dispatches
        else f"{total} items"
    )
    return {
        # first key: the line a lead reads (critique 19: "8/8 board items complete" against a 5-item plan)
        "summary": f"{base}; {open_now} open"
        if open_now
        else (f"{base}; all done" if total else base),
        "needed": total,
        # `needed` (and the Stop gate's open count) stays strict over every item; the split says how many are the lead's plan
        # and how many are hook-added dispatch rows, which the Board tab folds into their plan rows.
        "plan": plan,
        "dispatches": dispatches,
        "open": open_now,
        "remaining": total - done,
        "complete": done,
        "claimed": sum(
            1 for i in items if i.get("status") == "in_progress" and i.get("owner")
        ),
    }


def _touch(item: dict) -> None:
    item["updated_at"] = _now()


# --- writers (all lock, read, mutate, save) ------------------------------------


def mirror(
    root: Optional[str], todos: List[dict], session_id: str, origin: str = "session"
) -> dict:
    """Replace THIS session's plan with a fresh TodoWrite-style list.

    TodoWrite rewrites the whole list every call, so `todos` IS current state
    for `session_id`. Items keep their id/owner/claim when the content matches
    (so a subagent claim survives a mirror). Two classes of item are never
    touched: manual items (a human's notes), and items belonging to ANOTHER
    session -- concurrent terminals share one project board, so a mirror that
    dropped them would wipe a parallel run's plan and any work carried over
    from a previous session. Returns counts for this session's slice.
    """
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        old = [
            i
            for i in board["items"]
            if i.get("session_id") == session_id
            and i.get("origin") not in _KEEP_ORIGINS
        ]
        manual = [i for i in board["items"] if i.get("origin") in _KEEP_ORIGINS]
        others = [
            i
            for i in board["items"]
            if i.get("origin") not in _KEEP_ORIGINS
            and i.get("session_id") != session_id
        ]
        by_content = {i.get("content"): i for i in old}

        fresh = []
        for entry in todos or []:
            content = str((entry or {}).get("content") or "").strip()
            if not content:
                continue
            prior = by_content.get(content)
            status = _norm_status((entry or {}).get("status"))
            if (
                prior
                and prior.get("status") == "completed"
                and str(prior.get("evidence") or "").strip()
            ):
                # Completion is monotonic: a worker's completed-with-evidence
                # state cannot be reverted by the lead's next TodoWrite.
                status = "completed"
            elif (
                prior
                and prior.get("owner")
                and prior.get("status") == "in_progress"
                and status == "pending"
            ):
                # A live worker claim is never reopened by a stale lead plan.
                status = "in_progress"
            item = {
                "id": prior["id"] if prior else _new_id(),
                "content": content,
                "status": status,
                "owner": prior.get("owner") if prior else None,
                "claimed_at": prior.get("claimed_at") if prior else None,
                "origin": origin,
                "session_id": session_id,
                "created_at": prior.get("created_at") if prior else _now(),
                "updated_at": _now(),
                "evidence": prior.get("evidence") if prior else None,
                "completed_at": prior.get("completed_at") if prior else None,
                "archived": False,
            }
            phase = _entry_phase(entry)
            if phase:
                item["phase"] = phase
            fresh.append(item)
        board["items"] = manual + others + fresh
        board["last_session_id"] = session_id
        save(root, board)
        return counts(board, session_id)


_WORK_STATE_STATUSES = {
    "todo": "pending",
    "doing": "in_progress",
    "done": "completed",
    "dropped": "completed",
}


def upsert_work_state(
    root: Optional[str], list_name: str, fields: dict, session_id: str
) -> dict:
    """Mirror one incremental Codex work-state task without replacing its list."""
    if not isinstance(fields, dict):
        return {"ok": False, "error": "list_and_task_required"}
    list_name = str(list_name or "").strip()
    task = str(fields.get("task") or "").strip()
    if not list_name or not task:
        return {"ok": False, "error": "list_and_task_required"}
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        item = next(
            (
                existing
                for existing in board["items"]
                if existing.get("session_id") == session_id
                and existing.get("origin") == "codex-work-state"
                and existing.get("work_state_list") == list_name
                and existing.get("work_state_task") == task
            ),
            None,
        )
        now = _now()
        if item is None:
            item = {
                "id": _new_id(),
                "content": task,
                "status": "pending",
                "owner": None,
                "claimed_at": None,
                "origin": "codex-work-state",
                "session_id": session_id,
                "created_at": now,
                "updated_at": now,
                "evidence": None,
                "completed_at": None,
                "archived": False,
                "work_state_list": list_name,
                "work_state_task": task,
                "work_state_status": "todo",
            }
            board["items"].append(item)

        raw_status = fields.get("status")
        if raw_status in _WORK_STATE_STATUSES:
            item["work_state_status"] = raw_status
            item["status"] = _WORK_STATE_STATUSES[raw_status]
            item["completed_at"] = now if item["status"] == "completed" else None
        for key in ("details", "evidence", "work_product"):
            if key not in fields:
                continue
            if fields[key] is None:
                item.pop(key, None)
            else:
                item[key] = fields[key]
        item["updated_at"] = now
        board["last_session_id"] = session_id
        save(root, board)
        return {"ok": True, "item": item, "counts": counts(board, session_id)}


def add(
    root: Optional[str],
    content: str,
    session_id: Optional[str] = None,
    origin: str = "manual",
    status: str = "pending",
    unique: bool = False,
    phase: Optional[str] = None,
    owner: Optional[str] = None,
    channel: Optional[str] = None,
    role: Optional[str] = None,
) -> dict:
    content = (content or "").strip()
    if not content:
        return {"ok": False, "error": "content_required"}
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        if unique:
            # Idempotent add: one item per (session, exact content) whatever its
            # status or archived flag. Replayed advisor notes (omp re-sends the
            # whole history after a restart) must not re-open a closed item.
            for existing in board["items"]:
                if (
                    existing.get("session_id") == session_id
                    and existing.get("content") == content
                ):
                    return {
                        "ok": True,
                        "duplicate": True,
                        "item": existing,
                        "counts": counts(board, session_id),
                    }
        if content.startswith("advisor[") and origin == "manual":
            origin = "advisor"
        item = {
            "id": _new_id(),
            "content": content,
            "status": _norm_status(status),
            "owner": (str(owner).strip() or None) if owner else None,
            "claimed_at": None,
            "origin": origin,
            "session_id": session_id,
            "created_at": _now(),
            "updated_at": _now(),
            "evidence": None,
            "completed_at": None,
            "archived": False,
        }
        norm = _norm_phase(phase)
        if norm:
            item["phase"] = norm
        if channel:
            item["channel"] = str(channel).strip()
        if role:
            item["role"] = str(role).strip()
        board["items"].append(item)
        save(root, board)
        return {"ok": True, "item": item, "counts": counts(board, session_id)}


def scaffold(
    root: Optional[str],
    task: str,
    session_id: Optional[str] = None,
    phases: Optional[List[str]] = None,
    origin: str = "session",
) -> dict:
    """Add one `[<phase>] <task>` item per phase (default: every contract
    todoPhase, in contract order) so a plan is phased from its first turn.

    Idempotent per (session, content): each item goes through add(unique=True),
    so a second run adds nothing and never reopens a closed item. Phase ids that
    are not contract phases are skipped, not errors. Returns the items (new or
    existing) in phase order plus how many were created."""
    task = (task or "").strip()
    if not task:
        return {"ok": False, "error": "task_required"}
    wanted = list(todo_phases()) if phases is None else phases
    chosen: List[str] = []
    for raw in wanted:
        p = _norm_phase(raw)
        if p and p not in chosen:
            chosen.append(p)
    items: List[dict] = []
    created = 0
    for p in chosen:
        res = add(
            root,
            f"[{p}] {task}",
            session_id=session_id,
            origin=origin,
            unique=True,
            phase=p,
        )
        if not res.get("ok"):
            return res
        if not res.get("duplicate"):
            created += 1
        items.append(res["item"])
    return {
        "ok": True,
        "created": created,
        "items": items,
        "counts": counts(load(root), session_id),
    }


def _find(board: dict, item_id: str) -> Optional[dict]:
    for item in board.get("items", []):
        if item.get("id") == item_id:
            return item
    return None


def claim(root: Optional[str], item_id: str, owner: str, force: bool = False) -> dict:
    owner = (owner or "").strip()
    if not owner:
        return {"ok": False, "error": "owner_required"}
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        item = _find(board, item_id)
        if item is None:
            return {"ok": False, "error": "not_found", "id": item_id}
        if item.get("status") == "completed":
            return {"ok": False, "error": "already_completed", "id": item_id}
        holder = item.get("owner")
        stale = holder and (
            _now() - float(item.get("claimed_at") or 0) > _CLAIM_STALE_S
        )
        if holder and holder != owner and not force and not stale:
            return {"ok": False, "error": "claimed_by_other", "claimed_by": holder}
        item["owner"] = owner
        item["claimed_at"] = _now()
        item["status"] = "in_progress"
        item["origin"] = item.get("origin") or "session"
        _touch(item)
        save(root, board)
        return {"ok": True, "item": item, "counts": counts(board)}


def set_status(
    root: Optional[str],
    item_id: str,
    status: str,
    owner: Optional[str] = None,
    evidence: str = "",
) -> dict:
    status = _norm_status(status)
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        item = _find(board, item_id)
        if item is None:
            return {"ok": False, "error": "not_found", "id": item_id}
        if owner and item.get("owner") and item["owner"] != owner:
            return {
                "ok": False,
                "error": "not_claim_owner",
                "claimed_by": item["owner"],
            }
        item["status"] = status
        if status == "completed":
            item["completed_at"] = _now()
            if evidence:
                item["evidence"] = evidence
        else:
            item["completed_at"] = None
            if status == "blocked" and evidence:
                item["evidence"] = evidence
        _touch(item)
        save(root, board)
        return {"ok": True, "item": item, "counts": counts(board)}


def archive_item(root: Optional[str], item_id: str, reason: str) -> dict:
    """Archive one unfinished item (restorable); used when its worker ended without a valid report."""
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        item = _find(board, item_id)
        if item is None:
            return {"ok": False, "error": "not_found", "id": item_id}
        item["archived"], item["archived_reason"], item["archived_at"] = (
            True,
            reason,
            _now(),
        )
        save(root, board)
        return {"ok": True, "item": item}


def edit(root: Optional[str], item_id: str, content: str) -> dict:
    content = (content or "").strip()
    if not content:
        return {"ok": False, "error": "content_required"}
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        item = _find(board, item_id)
        if item is None:
            return {"ok": False, "error": "not_found", "id": item_id}
        item["content"] = content
        _touch(item)
        save(root, board)
        return {"ok": True, "item": item, "counts": counts(board)}


def remove(root: Optional[str], item_id: str) -> dict:
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        before = len(board["items"])
        board["items"] = [i for i in board["items"] if i.get("id") != item_id]
        if len(board["items"]) == before:
            return {"ok": False, "error": "not_found", "id": item_id}
        save(root, board)
        return {"ok": True, "counts": counts(board)}


def _stale_foreign(
    item: dict, session_id: str, now: float, launches: Dict[Any, bool]
) -> bool:
    """An open row of another session (or of none) created longer than
    _ARCHIVE_AGE_S ago: dead backlog the boot pass moves out of todos.json.
    _KEEP_ORIGINS rows keep their own lifecycle; a live launch is never moved."""
    if item.get("status") == "completed" or item.get("session_id") == session_id:
        return False
    if item.get("origin") in _KEEP_ORIGINS or (
        item.get("launch") and launches.get(item.get("id"), True)
    ):
        return False
    born = float(item.get("created_at") or item.get("updated_at") or now)
    return now - born > _ARCHIVE_AGE_S


def _write_aside(root: Optional[str], items: List[dict]) -> None:
    """Append archived rows to .atlas/.run/archive/todos-<YYYY-MM>.jsonl (by
    archive month): the one aside file, so a moved row is never erased."""
    adir = board_path(root).parent / "archive"
    adir.mkdir(parents=True, exist_ok=True)
    for item in items:
        at = float(item.get("archived_at") or item.get("updated_at") or 0)
        month = time.strftime("%Y-%m", time.localtime(at))
        with open(adir / f"todos-{month}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(item) + "\n")


def _live_lead_tags(root: Optional[str], session_id: str) -> set:
    """`lead-<sid6>` names whose harness process is still running and is not this session's own (after
    /clear the same process has a new id, so its old rows are still carried)."""
    leads = {}
    for chan in _reg_read(root)["channels"].values():
        if chan.get("kind") == "lead" and isinstance(chan.get("lead_pid"), int):
            leads[chan.get("lead")] = chan["lead_pid"]
    mine = leads.get(f"lead-{session_id[:6]}")
    out = set()
    for name, pid in leads.items():
        if pid != mine:
            try:
                os.kill(pid, 0)
            except OSError:
                continue
            out.add(name)
    return out


def carry_over(root: Optional[str], session_id: str) -> dict:
    """New session: archive old completed items, hand unfinished ones to the
    new session as origin=carried. Returns what moved."""
    launches = _probe_launches(root)  # outside the lock: tmux probes can be slow
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        carried = archived = 0
        now = _now()
        # Old foreign open rows leave the board for the aside file first: carry_expired only
        # flagged them in place and rotate_archive runs from the CLI `carry` alone, so rows
        # stamped `session_id: "contract"` (hooks/test_atlas_contract.py booting
        # session_boot.py against the real repo) or "" (a boot with no session id) piled up
        # into a 2 MB board. Nothing is erased: rotate_archive's jsonl keeps them.
        stale = [
            i for i in board.get("items", []) if _stale_foreign(i, session_id, now, launches)
        ]
        if stale:
            for item in stale:
                if not item.get("archived"):
                    item["archived"] = True
                    item["archived_reason"] = "stale_foreign"
                    item["archived_at"] = now
            _write_aside(root, stale)
            gone = {id(i) for i in stale}
            board["items"] = [i for i in board.get("items", []) if id(i) not in gone]
        now = _now()
        live = _live_lead_tags(root, session_id)
        # a boot that names no session cannot own rows: re-stamping them to "" emptied the lead's plan
        for item in board.get("items", []) if session_id else []:
            if (
                item.get("archived")
                or item.get("origin") in _KEEP_ORIGINS
                or item.get("session_id") == session_id
                or f"lead-{str(item.get('session_id') or '')[:6]}" in live
            ):
                continue
            if item.get("status") == "completed":
                item["archived"] = True
                archived += 1
            elif (
                not (item.get("launch") and launches.get(item.get("id"), True))
                and (
                    # a recently updated item is live work (reap ticks pass another
                    # session id): carry it on, never expire it
                    now - float(item.get("updated_at") or 0) >= _CARRY_FRESH_S
                )
                and (
                    now - float(item.get("created_at") or item.get("updated_at") or now)
                    > _CARRY_MAX_AGE_S
                    or int(item.get("carries") or 0) >= _CARRY_MAX_CARRIES
                )
            ):
                # stale backlog from dead sessions: archive (restorable), never re-surface
                item["archived"] = True
                item["archived_reason"] = "carry_expired"
                item["archived_at"] = now
                archived += 1
            else:
                item["origin"] = "carried"
                item["carries"] = int(item.get("carries") or 0) + 1
                item["carried_at"] = now
                item["session_id"] = session_id
                if not item.get("launch"):  # a dashboard-launched agent keeps its claim
                    item["owner"] = None
                    item["claimed_at"] = None
                    item["status"] = "pending"
                # no _touch: carrying must not reset the sweep() staleness clock
                carried += 1
        if carried or archived or stale:
            save(root, board)
        return {
            "ok": True,
            "carried": carried,
            "archived": archived, "moved": len(stale),
            "counts": counts(board, session_id),
        }


def rotate_archive(root: Optional[str], max_age_s: float = _ARCHIVE_AGE_S) -> int:
    """Move items archived longer than max_age_s into
    .atlas/.run/archive/todos-<YYYY-MM>.jsonl (by archive month) so todos.json
    stays small. Returns how many moved."""
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        now = _now()
        keep, old = [], []
        for item in board.get("items", []):
            at = float(item.get("archived_at") or item.get("updated_at") or 0)
            (old if item.get("archived") and now - at > max_age_s else keep).append(
                item
            )
        if not old:
            return 0
        _write_aside(root, old)
        board["items"] = keep
        save(root, board)
        return len(old)


def restore(root: Optional[str], item_id: str) -> dict:
    """Unarchive one item (any prior status) back to pending."""
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        item = _find(board, item_id)
        if item is None:
            return {"ok": False, "error": "not_found", "id": item_id}
        item["archived"] = False
        item.pop("archived_reason", None)
        item.pop("archived_at", None)
        item["status"] = "pending"
        item["completed_at"] = None
        item["owner"] = None
        item["claimed_at"] = None
        item.pop("launch", None)
        _touch(item)
        save(root, board)
        return {"ok": True, "item": item, "counts": counts(board)}


def _launch_live(item: dict) -> bool:
    rec = item.get("launch") or {}
    if not rec.get("target"):
        return False
    import atlas_launch  # lazy: atlas_launch -> atlas_mux -> atlas_todo

    live = atlas_launch.launch_live(rec)
    return live is None or bool(live)  # None = unknown (probe timed out): never reap on it


def launch_finished(item: dict) -> bool:
    """A finished or archived item keeps its `launch` record as history; its worker is
    never probed again (each probe is a tmux call, and dead rows were probed forever)."""
    return bool(item.get("archived")) or item.get("status") in ("completed", "dropped")


def _probe_launches(root: Optional[str]) -> Dict[Any, bool]:
    """Liveness of every launched item, probed BEFORE the board lock is taken (tmux can be
    slow). Callers apply it under the lock; an item missing from it (added since) counts as live."""
    return {
        i["id"]: not launch_finished(i) and _launch_live(i)
        for i in load(root).get("items", [])
        if i.get("launch") and i.get("id")
    }


def sweep(root: Optional[str], ttl_s: int = 86400) -> int:
    """Archive (recoverable via restore) unfinished items that are stale, advisor notes of an ended session,
    and duplicate content. An item with a live launch is never swept. Returns how many were archived."""
    if not is_project(root):  # the lock below would create .atlas/.run
        return 0
    # Every probe (tmux pane, `ps`) runs before the board lock: a slow probe must not make
    # other board writers time out. The lock only applies the results; whatever was not probed
    # (an item or member added meanwhile) counts as live, so it is never archived on a guess.
    launches = _probe_launches(root)
    reg = _reg_read(root)
    owners = {
        _sanitize_owner(i["owner"]) for i in load(root).get("items", []) if i.get("owner")
    }
    pid_ok: Dict[Any, bool] = {
        (m["pid"], m.get("pid_start")): pid_matches(m["pid"], m.get("pid_start"))
        for chan in reg["channels"].values()
        for m in chan["members"]
        if m.get("pid") and m["name"] in owners and "exit_code" not in m
    }
    with _file_lock(board_path(root)):
        board = _locked_load(root)
        now = _now()
        newest = board.get("last_session_id")

        def alive(item: dict) -> bool:
            return bool(item.get("launch")) and launches.get(item["id"], True)

        def archive(item: dict, reason: str) -> None:
            item["archived"] = True
            item["archived_reason"] = reason
            item["archived_at"] = now

        def is_advisor(i: dict) -> bool:
            return i.get("origin") == "advisor" or str(i.get("content", "")).startswith(
                "advisor["
            )

        def owner_live(i: dict) -> bool:
            """A manual item survives while its owner is a live channel member (no exit, pid matches
            or channel active within ttl); only an owned item whose owner is gone is swept by age."""
            o = i.get("owner")
            if not o:
                return False
            if reg.get("unreadable"):  # cannot tell whether the owner is live: keep the item
                return True
            for chan in reg["channels"].values():
                for m in chan["members"]:
                    if m["name"] != _sanitize_owner(o) or "exit_code" in m:
                        continue
                    if m.get("pid") and pid_ok.get((m["pid"], m.get("pid_start")), True):
                        return True
                    if now - float(chan.get("last_activity") or 0) <= ttl_s:
                        return True
            return False

        open_items = [
            i
            for i in _active(board["items"])
            if i.get("status") != "completed"
            and (
                i.get("origin") != "manual"
                or is_advisor(i)
                or (
                    i.get("owner")
                    and now - float(i.get("updated_at") or 0) > ttl_s
                    and not owner_live(i)
                )
            )
        ]
        n = 0
        keep = []
        for i in open_items:
            age = now - float(i.get("updated_at") or 0)
            if alive(i):
                continue
            if (
                age > ttl_s and i.get("status") != "blocked"
            ):  # blocked = visible unfinished work
                archive(i, "stale")
            elif (
                is_advisor(i) and i.get("session_id") != newest and age > _ADVISOR_TTL_S
            ):
                archive(i, "advisor_session_ended")
            else:
                keep.append(i)
                continue
            n += 1
        newest_by_content: Dict[str, dict] = {}
        for i in sorted(keep, key=lambda x: float(x.get("updated_at") or 0)):
            newest_by_content[i.get("content", "")] = i
        for i in keep:
            if newest_by_content[i.get("content", "")] is not i:
                archive(i, "duplicate")
                n += 1
        if n:
            save(root, board)
        return n


# --- notes channel (append-only sibling messaging) -------------------------------

NOTES_SUBDIR = "board"
NOTE_FILE_SUFFIX = ".jsonl"
_NOTE_NAME_BAD = re.compile(r"[^A-Za-z0-9_.-]")
NOTES_ARCHIVE_SUBDIR = (
    "archive"  # sibling of the owner files; readers glob *.jsonl non-recursively
)
NOTE_ARCHIVE_DEFAULT_DAYS = 14
# Cutoffs are read per call so an operator (or a test) can override them via env.
NOTE_MAX_BYTES = 8192
NOTE_ARCHIVE_BYTES = 2 * 1024 * 1024
# Machine-written notes whose tail carries the signal (`exit <n>` line): truncated, never refused.
_NOTE_TRUNCATE_KINDS = frozenset({"report", "wrapup", "kickoff"})


class NoteTooLarge(ValueError):
    """A note body exceeded the byte cap; `error` is the stable machine code."""

    error = "body_too_large"

    def __init__(self, size: int, limit: int):
        super().__init__(f"body_too_large: {size} bytes exceeds the {limit} byte limit")
        self.size, self.limit = size, limit


def _env_int(name: str, default: int) -> int:
    try:
        v = int(os.environ.get(name) or default)
    except ValueError:
        return default
    return v if v > 0 else default


def note_max_bytes() -> int:
    return _env_int("ATLAS_NOTE_MAX_BYTES", NOTE_MAX_BYTES)


_EXIT_TAIL_RE = re.compile(r"^exit -?\d")
_REPORT_STATUS_RE = re.compile(r"^STATUS: (DONE|PARTIAL|FAILED|BLOCKED)\s*$", re.M)


def _save_full_report(root: Optional[str], owner: str, text: str) -> Optional[str]:
    """Write the untruncated body under board/notes/reports (0600); return its path, None on failure.
    The path goes into the truncation marker so the lead reads the report instead of parsing jsonl."""
    try:
        d = notes_dir(root) / "reports"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{owner}-{time.time_ns()}.txt"
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
        return str(path)
    except OSError as exc:
        sys.stderr.write(f"atlas_todo.py: could not save the full report: {exc}\n")
        return None


def _fit_note_text(text: str, kind: str, full_path: Optional[str] = None) -> str:
    """Enforce the body cap: refuse human/agent notes; machine reports keep their START (STATUS and the findings
    lead) plus the closing `exit <n>` line wait reads, with a marker naming where the full body was saved."""
    limit = note_max_bytes()
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    if kind not in _NOTE_TRUNCATE_KINDS:
        raise NoteTooLarge(len(raw), limit)
    where = f"full report: {full_path}" if full_path else "full report not saved"
    marker = f"\n[truncated {len(raw) - limit} bytes; {where}]\n"
    last = text.rstrip().rsplit("\n", 1)[-1]
    tail = last if _EXIT_TAIL_RE.match(last) else ""
    budget = max(0, limit - len(marker.encode()) - len(tail.encode()))
    return raw[:budget].decode("utf-8", errors="ignore") + marker + tail


def report_status_error(text: str) -> Optional[str]:
    """None when a final report carries a STATUS line, else what to add (a progress note is not a report)."""
    if _REPORT_STATUS_RE.search(text):
        return None
    return (
        "report_missing_status: a final report needs a line `STATUS: DONE`, `STATUS: PARTIAL`, `STATUS: FAILED` "
        "or `STATUS: BLOCKED`; add it and post again. Do not post a progress or waiting message as the final report."
    )


def _report_with_exit(text: str) -> str:
    """Append the closing `exit` line wait reads, derived from STATUS, when the body has none."""
    if _EXIT_TAIL_RE.match(text.rstrip().rsplit("\n", 1)[-1]):
        return text
    done = re.search(r"^STATUS: (?:DONE|PARTIAL)\s*$", text, re.M)  # a spent budget is not a failure
    return text.rstrip() + ("\nexit 0" if done else "\nexit 1 [failed: see STATUS]")


def notes_dir(root: Optional[str] = None) -> Path:
    return Path(_resolve_base(root)) / BOARD_DIR / NOTES_SUBDIR


def _sanitize_owner(owner: Any) -> str:
    return _NOTE_NAME_BAD.sub("_", str(owner or "").strip()) or "anon"


# Owner tokens: HMAC-SHA256(per-project secret, sanitized owner). Deterministic, so only
# the secret (0600) and an empty per-owner "issued" marker are stored, never a token.
# Enforced by the note CLI only; note() itself stays open for in-process callers.
OWNER_SECRET_FILE = "owner-token.secret"
OWNER_ISSUED_DIR = "owner-tokens"


def _owner_secret(root: Optional[str]) -> bytes:
    path = Path(_resolve_base(root)) / BOARD_DIR / OWNER_SECRET_FILE
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(os.urandom(32))
        try:
            os.link(tmp, path)  # atomic publish; loses cleanly to a concurrent creator
        except FileExistsError:
            pass
        finally:
            os.unlink(tmp)
    return path.read_bytes()


def _owner_token(root: Optional[str], name: str) -> str:
    return hmac.new(
        _owner_secret(root), name.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def _issued_marker(root: Optional[str], name: str) -> Path:
    return Path(_resolve_base(root)) / BOARD_DIR / OWNER_ISSUED_DIR / name


def issue_owner_token(root: Optional[str], name: Any) -> str:
    """Mark `name` token-bearing and return its token (the only place a token leaves)."""
    name = _sanitize_owner(name)
    marker = _issued_marker(root, name)
    marker.parent.mkdir(parents=True, exist_ok=True)
    os.close(os.open(str(marker), os.O_WRONLY | os.O_CREAT, 0o600))
    return _owner_token(root, name)


def owner_token_issued(root: Optional[str], name: Any) -> bool:
    return _issued_marker(root, _sanitize_owner(name)).exists()


def verify_owner_token(root: Optional[str], name: Any, token: Any) -> bool:
    if not token:
        return False
    return hmac.compare_digest(
        _owner_token(root, _sanitize_owner(name)).encode("utf-8"),
        str(token).encode("utf-8"),
    )


def _next_seq(root: Optional[str], target: Path) -> int:
    """Next board-wide note sequence; the caller holds the notes lock. A missing or
    corrupt counter is rebuilt from the highest seq already on the board, so notes
    written before the counter existed (no seq) are simply older than seq 1."""
    counter = target / ".seq"
    try:
        last = int(counter.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        last = max((_note_seq(r) for r in notes(root)), default=0)
    tmp = target / ".seq.tmp"
    tmp.write_text(str(last + 1), encoding="utf-8")
    os.replace(tmp, counter)
    return last + 1


def note(
    root: Optional[str],
    owner: Any,
    text: str,
    to: str = "all",
    item: Optional[str] = None,
    delivery: Optional[str] = None,
    channel: Optional[str] = None,
    kind: str = "note",
    paths: Optional[List[str]] = None,
    report_file: Optional[str] = None,
) -> dict:
    """Append one note to `<root>/.atlas/.run/board/<owner>.jsonl`.

    Each note gets a board-wide monotonic `seq` and its `ts` under one lock, so the
    seq order is exactly the append order and a reader cursor on seq cannot skip a
    note that lands late (a cursor on ts could). The append is one os.write of a
    single JSON line on an O_APPEND fd. `delivery` ("delivered" | "refused")
    records the dashboard's own send outcome on the line; it is omitted when unset.
    Returns the record as written."""
    name = _sanitize_owner(owner)
    text = str(text or "")
    # report_file: the caller already saved the full body (run-worker always does); else save it only when truncating
    full_path = report_file
    if full_path is None and kind in _NOTE_TRUNCATE_KINDS and len(text.encode("utf-8")) > note_max_bytes():
        full_path = _save_full_report(root, name, text)
    text = _fit_note_text(text, kind, full_path)
    chan = (channel or "").strip()
    # A launched worker (env ATLAS_WORKER_NAME == owner) is a member only if its lead
    # registered it; a channel it merely inherited from a lead's env is dropped.
    worker_env = (os.environ.get("ATLAS_WORKER_NAME") or "").strip()
    if chan and worker_env and name == _sanitize_owner(worker_env):
        if not may_post(root, chan, name):
            chan = ""
    target = notes_dir(root)
    target.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": 0.0,
        "seq": 0,
        "owner": name,
        "to": to,
        "item": item,
        "text": text,
        "channel": chan or default_channel(root, name),
    }
    if kind and kind != "note":
        record["kind"] = kind
    if paths:
        record["paths"] = [str(p) for p in paths]
    if full_path:
        record["report_file"] = full_path
    if delivery:
        record["delivery"] = delivery
    with _file_lock(target / ".seq"):
        record["seq"] = _next_seq(root, target)
        record["ts"] = time.time()
        line = (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8")
        path = target / f"{name}{NOTE_FILE_SUFFIX}"
        if _ends_mid_line(
            path
        ):  # a crash mid-append: don't glue this note onto the torn tail
            line = b"\n" + line
        fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
        with contextlib.suppress(OSError):
            if path.stat().st_size > _env_int(
                "ATLAS_NOTE_ARCHIVE_BYTES", NOTE_ARCHIVE_BYTES
            ):
                _archive_owner_file(target, path, NOTE_ARCHIVE_DEFAULT_DAYS * 86400)
    return record


def _ends_mid_line(path: Path) -> bool:
    """True when the file is non-empty and its last byte is not a newline."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            if fh.tell() == 0:
                return False
            fh.seek(-1, os.SEEK_END)
            return fh.read(1) != b"\n"
    except OSError:
        return False


def _archive_owner_file(
    target: Path, path: Path, max_age_s: float, now: Optional[float] = None
) -> int:
    """Move notes older than `max_age_s` from one owner file into
    `archive/<owner>-<YYYYMMDD>.jsonl`. The caller holds the notes lock. The owner file
    is rewritten via tmp + os.replace, so it shrinks and gets a new inode: the worker
    inbox's incremental index sees that and rescans. Returns the notes moved."""
    now = time.time() if now is None else now
    cutoff = now - max_age_s
    try:
        data = path.read_bytes()
    except OSError:
        return 0
    keep: List[bytes] = []
    old: List[bytes] = []
    for raw in data.split(b"\n"):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
            ts = _note_ts_key(rec) if isinstance(rec, dict) else 0.0
        except (ValueError, UnicodeDecodeError):
            old.append(raw)  # unparseable lines are dead weight the reader skips anyway
            continue
        (old if 0 < ts < cutoff else keep).append(raw)
    if not old:
        return 0
    adir = target / NOTES_ARCHIVE_SUBDIR
    adir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d", time.gmtime(now))
    with open(adir / f"{path.stem}-{stamp}{NOTE_FILE_SUFFIX}", "ab") as fh:
        fh.write(
            b"\n".join(old) + b"\n"
        )  # archive first: a crash here duplicates, never loses
        fh.flush()
        os.fsync(fh.fileno())
    tmp = path.with_suffix(".jsonl.tmp")
    tmp.write_bytes(b"\n".join(keep) + b"\n" if keep else b"")
    os.replace(tmp, path)
    return len(old)


def archive_notes(root: Optional[str], days: float = NOTE_ARCHIVE_DEFAULT_DAYS) -> dict:
    """Archive every owner's notes older than `days` (the `notes-archive` command)."""
    target = notes_dir(root)
    moved: Dict[str, int] = {}
    if target.is_dir():
        with _file_lock(target / ".seq"):
            for path in sorted(target.glob(f"*{NOTE_FILE_SUFFIX}")):
                n = _archive_owner_file(target, path, float(days) * 86400)
                if n:
                    moved[path.stem] = n
    return {"days": days, "moved": moved, "total": sum(moved.values())}


def notes(
    root: Optional[str],
    to: Optional[str] = None,
    since: Optional[float] = None,
    consistent: bool = False,
    channel: Optional[str] = None,
) -> List[dict]:
    """Merge every worker's note file: malformed lines are skipped (never
    losing the rest), `to` filters as (to == name or to == 'all'), `since`
    drops older ts, and the result is sorted by ts.

    The files are scanned one after another, so a plain read can see seq 100 in a
    later file while seq 99, which landed in an already-scanned file a moment
    earlier, is missing. A reader that advances a cursor on seq (the worker inbox)
    passes `consistent=True` to scan under the note lock: every note up to the
    highest seq it sees is then present."""
    target = notes_dir(root)
    if not target.is_dir():
        return []
    if consistent:
        with _file_lock(target / ".seq"):
            return _scan_notes(target, to, since, channel)
    return _scan_notes(target, to, since, channel)


def _scan_notes(
    target: Path,
    to: Optional[str],
    since: Optional[float],
    channel: Optional[str] = None,
) -> List[dict]:
    out: List[dict] = []
    for path in sorted(target.glob(f"*{NOTE_FILE_SUFFIX}")):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for raw in fh:
                    line = raw.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except (json.JSONDecodeError, ValueError):
                        continue
                    if not isinstance(rec, dict):
                        continue
                    if (
                        to is not None
                        and rec.get("to") != to
                        and rec.get("to") != "all"
                    ):
                        continue
                    if channel is not None and rec.get("channel") != channel:
                        continue
                    if since is not None and _note_ts_key(rec) < since:
                        continue
                    out.append(rec)
        except OSError:
            continue  # unreadable file: skip it, never lose the rest
    out.sort(key=lambda r: (_note_ts_key(r), _note_seq(r)))
    return out


def _note_ts_key(rec: dict) -> float:
    try:
        return float(rec.get("ts") or 0)
    except (TypeError, ValueError):
        return 0.0


def _note_seq(rec: dict) -> int:
    """Board-wide sequence of a note; 0 for legacy notes written before seq existed."""
    try:
        return int(rec.get("seq") or 0)
    except (TypeError, ValueError):
        return 0


# --- path claims (who is editing what) -------------------------------------------
#
# A worker posts kind:'claim' with a `paths` list before editing; the latest claim
# per owner wins, paths are dropped by the owner's kind:'release' note and the
# whole claim by the owner's exit note (the mux report note ending in `exit <n>`).
# `conflicts` reports overlaps (segment-boundary prefix aware, other owners only)
# and posts a kind:'conflict' note to each conflicting owner.

_EXIT_NOTE_RE = re.compile(r"(?m)^exit -?\d+")


def _path_conflict(a: str, b: str) -> bool:
    """True when `a` and `b` overlap: equal, or one a segment-boundary prefix of
    the other (a claimed directory covers the files inside it; `mod/a` never
    conflicts with `mod/aa`)."""
    a, b = str(a).strip().rstrip("/"), str(b).strip().rstrip("/")
    if not a or not b:
        return False
    return a == b or b.startswith(a + "/") or a.startswith(b + "/")


def _claim_paths_arg(raw: Optional[str]) -> List[str]:
    return [p.strip() for p in (raw or "").split(",") if p.strip()]


def claim_paths(
    root: Optional[str], owner: Any, paths: List[str], channel: Optional[str] = None
) -> dict:
    """Post a kind:'claim' note listing the paths `owner` is about to edit."""
    plist = [p for p in paths if p and str(p).strip()]
    if not plist:
        return {"ok": False, "error": "paths_required"}
    rec = note(
        root,
        owner,
        "claims: " + ", ".join(plist),
        to="all",
        channel=channel,
        kind="claim",
        paths=plist,
    )
    return {"ok": True, "note": rec, "paths": plist}


def release_paths(
    root: Optional[str],
    owner: Any,
    paths: Optional[List[str]] = None,
    channel: Optional[str] = None,
) -> dict:
    """Post a kind:'release' note: drops `paths` from the owner's claim, or all of
    it when no paths are given."""
    plist = [p for p in (paths or []) if p and str(p).strip()]
    rec = note(
        root,
        owner,
        "releases: " + (", ".join(plist) or "all"),
        to="all",
        channel=channel,
        kind="release",
        paths=plist or None,
    )
    return {"ok": True, "note": rec}


def active_claims(root: Optional[str], channel: Optional[str] = None) -> List[dict]:
    """Active path claims in `channel`: replay the channel's notes in seq order —
    kind:'claim' sets (replaces) the owner's claim, kind:'release' drops the named
    paths (or all of them), and the owner's exit note (kind:'report' whose text has
    an `exit <n>` line) drops the whole claim."""
    claims: Dict[str, dict] = {}
    for rec in sorted(notes(root, channel=channel), key=_note_seq):
        owner = str(rec.get("owner") or "anon")
        kind = rec.get("kind")
        if kind == "claim" and rec.get("paths"):
            claims[owner] = {
                "owner": owner,
                "paths": list(rec["paths"]),
                "ts": rec.get("ts"),
                "seq": _note_seq(rec),
            }
        elif kind == "release" and owner in claims:
            drop = rec.get("paths") or None
            if drop:  # named paths only; an empty list releases the whole claim
                claims[owner]["paths"] = [
                    p for p in claims[owner]["paths"] if p not in drop
                ]
                if not claims[owner]["paths"]:
                    del claims[owner]
            else:
                del claims[owner]
        elif kind == "report" and _EXIT_NOTE_RE.search(str(rec.get("text") or "")):
            claims.pop(owner, None)
    return sorted(claims.values(), key=lambda c: str(c["owner"]))


def path_conflicts(
    root: Optional[str],
    owner: Any,
    paths: List[str],
    channel: Optional[str] = None,
    notify: bool = True,
) -> dict:
    """Overlapping active claims held by OTHER owners for `paths` (other owners
    only, segment-boundary prefix aware). On conflict, posts one kind:'conflict'
    note per conflicting owner so their inbox surfaces it."""
    mine = [str(p).strip() for p in paths if p and str(p).strip()]
    if not mine:
        return {"ok": False, "error": "paths_required"}
    me = _sanitize_owner(owner)
    collisions: List[dict] = []
    for c in active_claims(root, channel):
        if c["owner"] == me:
            continue
        hit = sorted({p for p in mine for q in c["paths"] if _path_conflict(p, q)})
        if hit:
            collisions.append({"owner": c["owner"], "paths": hit})
    ok = not collisions
    if not ok and notify:
        for c in collisions:
            note(
                root,
                owner,
                f"conflict: {me} wants {', '.join(c['paths'])} which you claim",
                to=c["owner"],
                channel=channel,
                kind="conflict",
            )
    return {"ok": ok, "owner": me, "paths": mine, "conflicts": collisions}


# --- channels (IRC model: main per project@branch, one subchannel per lead) ------
#
# Registry: <root>/.atlas/.run/channels.json = {"version":1,"channels":{name: chan}}
# chan = {name, kind: main|lead, parent, lead, members:[{name, role: lead|subagent,
# parent, joined}], project_root, branch, created, last_activity}. Notes carry a
# `channel` field and keep the board-wide monotonic `seq` (so a per-channel cursor on
# seq loses and duplicates nothing). Subchannel name = `<main>/<lead>`.

CHANNELS_NAME = "channels.json"


def _git(cwd: str, *args: str) -> Optional[str]:
    try:
        r = subprocess.run(
            ["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return None
    out = r.stdout.strip()
    return out if r.returncode == 0 and out else None


def _main_parts(cwd: Optional[str]) -> tuple:
    d = os.path.abspath(cwd or os.getcwd())
    base = os.path.basename(d.rstrip(os.sep)) or d
    # symbolic-ref also works on an unborn branch; detached/non-repo fall through
    ref = _git(d, "symbolic-ref", "--short", "-q", "HEAD") or _git(
        d, "rev-parse", "--short", "HEAD"
    )
    return (f"{base}@{ref}" if ref else base), ref


def main_channel(cwd: Optional[str] = None) -> str:
    """`<cwd-basename>@<branch>`; detached HEAD -> `@<short-sha>`; non-git -> basename."""
    return _main_parts(cwd)[0]


def _channels_path(root: Optional[str]) -> Path:
    return Path(_resolve_base(root)) / BOARD_DIR / CHANNELS_NAME


class ChannelRegistryCorrupt(RuntimeError):
    """channels.json exists but does not parse; a copy was kept and nothing was overwritten."""


class ChannelRegistryUnreadable(RuntimeError):
    """channels.json cannot be opened (sandbox, permissions): not corrupt, left as it is."""


def _reg_read(root: Optional[str], strict: bool = False) -> dict:
    """Read the registry. Readers get an empty registry for a missing or unreadable file;
    `strict` (the read-modify-write path) instead quarantines a corrupt file and raises,
    so an update can never overwrite other leads' channels with a fresh empty registry."""
    path = _channels_path(root)
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"version": 1, "channels": {}}
    except OSError as exc:
        err = ChannelRegistryUnreadable(f"{path} is unreadable ({exc})")
        key = (str(path), "oserror")
        if key not in _REG_FAULTED:
            _REG_FAULTED.add(key)
            _record_registry_fault(root, err, "atlas_todo.registry_unreadable")
        if strict:
            raise err
        return {"version": 1, "channels": {}, "unreadable": True}
    if not raw.strip():
        return {"version": 1, "channels": {}}
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("channels"), dict):
            return data
        reason: BaseException = ValueError(
            "registry is not an object with a channels map"
        )
    except ValueError as exc:
        reason = exc
    return _unreadable_registry(root, path, raw, reason, strict)


_REG_FAULTED: set = set()  # (path, raw hash) already reported, so 14 readers record one fault


def _unreadable_registry(
    root: Optional[str], path: Path, raw: str, reason: BaseException, strict: bool
) -> dict:
    """A registry that exists but cannot be read. Strict callers get the quarantine error. Readers
    get an empty registry flagged `unreadable` (membership gates deny, sweep keeps owned items) and
    one recorded fault per distinct content, never a silent empty registry."""
    if strict:
        raise _quarantine_registry(root, path, raw, reason)
    key = (str(path), hash(raw))
    if key not in _REG_FAULTED:
        _REG_FAULTED.add(key)
        _record_registry_fault(root, ChannelRegistryCorrupt(f"{path} is unreadable ({reason})"))
    return {"version": 1, "channels": {}, "unreadable": True}


def _record_registry_fault(
    root: Optional[str], err: BaseException, hook: str = "atlas_todo.registry_corrupt"
) -> None:
    try:
        import atlas_faults

        atlas_faults.record(hook, err, str(root or ""))
    except Exception:
        print(f"atlas_todo: {err}", file=sys.stderr)


def _quarantine_registry(
    root: Optional[str], path: Path, raw: str, reason: BaseException
) -> ChannelRegistryCorrupt:
    """Keep a copy as channels.json.corrupt-<epoch ms> (skipped when the newest copy is
    identical, so a persistent fault does not pile up copies), record a fault, and
    return the error for the caller to raise."""
    copy = None
    try:
        prior = sorted(path.parent.glob(f"{path.name}.corrupt-*"))
        if not (prior and prior[-1].read_text(encoding="utf-8") == raw):
            copy = path.parent / f"{path.name}.corrupt-{int(time.time() * 1000)}"
            shutil.copyfile(path, copy)
    except OSError:
        pass
    err = ChannelRegistryCorrupt(
        f"{path} is corrupt ({reason}); copy kept at {copy or 'an earlier .corrupt-* file'}; "
        "registry not overwritten (repair or remove the file)"
    )
    _record_registry_fault(root, err)
    return err


CHANNEL_LOCK_TIMEOUT_S = 2.0  # hook/note paths must never hang on a stuck registry lock


def is_project(root: str | None) -> bool:
    """True when <root>/.atlas/.run already exists: only then may read/reap paths touch it."""
    return os.path.isdir(os.path.join(_resolve_base(root), BOARD_DIR))


def lead_channel_allowed(root: str | None) -> bool:
    """A session-start lead channel may only be opened where an atlas board already exists, and
    never in $HOME, ~/Downloads or a bare temp root. A plain git repo is not enough: session start
    must not create .atlas/.run anywhere; the first real dispatch creates the board."""
    import atlas_db

    base = _resolve_base(root)
    return not atlas_db.not_a_project_root(base) and is_project(base)


def _reg_update(root: Optional[str], fn, timeout: Optional[float] = None) -> Any:
    """Read-modify-write the registry under its lock; returns fn(registry).
    `timeout` (seconds) bounds the lock wait, raising atlas_memory.LockTimeout.
    The file is only written when fn changed the registry."""
    path = _channels_path(root)
    with _file_lock(path, timeout):
        reg = _reg_read(root, strict=True)
        before = json.dumps(reg, sort_keys=True)
        out = fn(reg)
        if json.dumps(reg, sort_keys=True) == before:
            return out
        if not _state_root_ok(str(path.parent.parent.parent)):
            return out
        # unique temp name in the same dir: two writers must never share one
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(reg, indent=2) + "\n")
            os.replace(tmp, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
        return out


def _add_member(
    chan: dict, name: str, role: str, parent: Optional[str], revive: bool = False
) -> None:
    for m in chan["members"]:
        if m["name"] == name:
            if role == "lead":
                m["role"] = "lead"
            if parent and not m.get("parent"):
                m["parent"] = parent
            if revive:  # a respawn under the same name is a new live run
                for k in ("exit_code", "ended_at", "pid", "pid_start", "pane_id"):
                    m.pop(k, None)
                m["joined"] = time.time()
                chan.get("departed", {}).pop(name, None)
            return
    if revive:
        chan.get("departed", {}).pop(name, None)
    chan["members"].append(
        {"name": name, "role": role, "parent": parent, "joined": time.time()}
    )


def _upsert(
    reg: dict,
    name: str,
    kind: str,
    parent: Optional[str],
    lead: Optional[str],
    base: str,
    branch: Optional[str],
) -> dict:
    chans = reg["channels"]
    if name not in chans:
        now = time.time()
        chans[name] = {
            "name": name,
            "kind": kind,
            "parent": parent,
            "lead": lead,
            "members": [],
            "project_root": base,
            "branch": branch,
            "created": now,
            "last_activity": now,
        }
    return chans[name]


def ensure_main(root: Optional[str] = None) -> dict:
    """Create (idempotent) the main channel of this project@branch; returns it."""
    base = _resolve_base(root)
    name, branch = _main_parts(base)
    return _reg_update(
        root, lambda reg: dict(_upsert(reg, name, "main", None, None, base, branch))
    )


def reap_channels(
    root: Optional[str],
    now: Optional[float] = None,
    max_idle: float = 86400,
    keep: Optional[str] = None,
    dry_run: bool = False,
    lead_idle: Optional[float] = None,
    pane_live: Optional[Callable[[str], Optional[bool]]] = None,
) -> dict:
    """Archive then delete dead lead channels; prune dead main-channel members.
    A lead channel is dead when every member has exit_code or no activity for max_idle
    and no member holds a live pid (pid_matches). `keep` names a lead whose channel is
    never reaped. `pane_live(pane_id)` (optional, supplied by callers that know seats, e.g.
    atlas_seats.pane_live) marks a seat member with a live pane as live even without a pid;
    a probe error counts as not live, while None (unknown: timeout, socket missing) counts as live.
    Probes run before the registry lock is taken. Archive line goes to .atlas/.run/archive/channels-YYYYMM.jsonl first.
    Returns {reaped, archived_path, kept}."""
    if not is_project(root):  # never create .atlas/.run in a non-project dir
        return {"reaped": 0, "would_reap": 0, "archived_path": None, "kept": 0}
    now = time.time() if now is None else now
    keep = _sanitize_owner(keep) if keep else None
    if lead_idle is None:  # leads crash without exit_code, so they age out faster
        try:
            lead_idle = float(os.environ.get("ATLAS_LEAD_IDLE_TTL") or LEAD_IDLE_TTL_S)
        except ValueError:
            lead_idle = LEAD_IDLE_TTL_S

    # Probes (`ps`, pane rpc) run on a snapshot BEFORE the registry lock, whose 2 s timeout other
    # writers share. The locked pass only applies them; a member added since the snapshot has no
    # probe result and counts as live, so it is never reaped on a guess.
    probes: Dict[Any, tuple] = {}  # (channel, member) -> (pid gone, live)
    for cname, chan in _reg_read(root)["channels"].items():
        for m in chan.get("members", []):
            pid, gone, is_live = m.get("pid"), False, False
            if pid:
                cur = _pid_probe(pid)
                gone = cur is _GONE
                is_live = bool(m.get("pid_start")) and _same_proc(cur, m.get("pid_start"))
            if not is_live and pane_live and m.get("pane_id"):
                try:  # None = unknown (timeout, socket missing): live, never reap on it
                    res = pane_live(str(m["pane_id"]))
                    is_live = res is None or bool(res)
                except Exception:
                    is_live = False
            probes[(cname, m["name"])] = (gone, is_live)

    def stale(m: dict, chan: dict, cname: str) -> bool:
        if "exit_code" in m:
            return True
        if probes.get((cname, m["name"]), (False, True))[0]:  # pid gone
            return True
        ttl = lead_idle if chan.get("kind") == "lead" else max_idle
        return now - float(chan.get("last_activity") or 0) > ttl

    def live(m: dict, cname: str) -> bool:
        return probes.get((cname, m["name"]), (False, True))[1]

    arch_dir = Path(_resolve_base(root)) / BOARD_DIR / "archive"
    arch = arch_dir / f"channels-{time.strftime('%Y%m', time.gmtime(now))}.jsonl"
    dead: List[dict] = []

    def fn(reg: dict) -> int:
        for name, chan in list(reg["channels"].items()):
            if chan.get("kind") == "main":
                chan["members"] = [
                    m for m in chan["members"] if not stale(m, chan, name) or live(m, name)
                ]
                continue
            if chan.get("kind") != "lead" or (keep and chan.get("lead") == keep):
                continue
            mem = chan.get("members", [])
            if any(live(m, name) for m in mem) or not all(stale(m, chan, name) for m in mem):
                continue
            dead.append(chan)
        if dead and not dry_run:
            arch_dir.mkdir(parents=True, exist_ok=True)
            with arch.open("a", encoding="utf-8") as f:  # archive before delete
                for c in dead:
                    f.write(json.dumps(c) + "\n")
            for c in dead:
                del reg["channels"][c["name"]]
        return len(dead)

    try:
        n = _reg_update(root, fn, CHANNEL_LOCK_TIMEOUT_S)
    except ChannelRegistryUnreadable:  # recorded once by _reg_read
        n = 0
    return {
        "reaped": 0 if dry_run else n,
        "would_reap": n if dry_run else 0,
        "archived_path": str(arch) if n and not dry_run else None,
        "kept": len(_reg_read(root)["channels"]),
    }


_ANCESTOR_HARNESSES = ("omp", "bun", "claude", "codex", "node")

# The ancestor probe must always see the real process table, so it binds subprocess.run at import:
# wrappers (or test doubles for other commands sharing the patched entry point) must not interpose.
_PS_RUN = subprocess.run


def _ps_ancestor_table():
    return _PS_RUN(
        ["ps", "-A", "-o", "pid=,ppid=,comm="],
        capture_output=True,
        text=True,
        timeout=2,
    )


_NO_PROC = object()  # /proc is not usable here: the caller falls back to `ps`


def _proc_lead_pid() -> Any:
    """_lead_pid's walk over /proc (stat gives the ppid, comm the name `ps -o comm=` prints). The pid of
    the nearest harness ancestor, None when the walk finds none, _NO_PROC when /proc cannot answer."""
    try:
        pid = os.getpid()
        for _ in range(8):
            with open("/proc/%d/stat" % pid, "rb") as fh:
                stat = fh.read().decode("utf-8", "replace")
            ppid = int(stat[stat.rindex(")") + 1 :].split()[1])
            with open("/proc/%d/comm" % pid, "rb") as fh:
                comm = os.path.basename(fh.read().decode("utf-8", "replace").strip())
            if comm in _ANCESTOR_HARNESSES:
                return pid
            if ppid <= 1 or ppid == pid:
                return None
            pid = ppid
        return None
    except (OSError, ValueError, IndexError):
        return _NO_PROC


def _lead_pid(run=None) -> Optional[int]:
    """Pid of the nearest ancestor whose comm basename is a harness process (omp runs as
    `bun`, Claude Code hooks run via a shell under `claude`): one `ps -A` dump into a
    pid -> (ppid, comm basename) map, then walk it upward from this process, at most 8
    hops. None when none is found or ps fails."""
    if run is None:
        # Linux: walk /proc instead of dumping the whole process table with `ps` (~9 ms).
        found = _proc_lead_pid()
        if found is not _NO_PROC:
            return found
    run = run or _ps_ancestor_table
    try:
        r = run()
        if r.returncode != 0:
            return None
        table: dict[int, tuple[int, str]] = {}
        for line in r.stdout.splitlines():
            parts = line.strip().split(
                None, 2
            )  # comm may contain spaces (macOS full paths)
            if len(parts) != 3 or not parts[0].isdigit() or not parts[1].isdigit():
                continue
            table[int(parts[0])] = (int(parts[1]), os.path.basename(parts[2].strip()))
        pid = os.getpid()
        for _ in range(8):
            row = table.get(pid)
            if row is None:
                return None
            ppid, comm = row
            if comm in _ANCESTOR_HARNESSES:
                return pid
            if ppid <= 1 or ppid == pid:
                return None
            pid = ppid
    except Exception:
        return None
    return None


def _open_lead_in(
    reg: dict,
    base: str,
    main: str,
    branch: Optional[str],
    lead: str,
    lp: Optional[int],
    subagents: Any,
    revive: bool,
) -> dict:
    """open_lead_channel's registry mutation, callable inside an already-held _reg_update."""
    mchan = _upsert(reg, main, "main", None, None, base, branch)
    _add_member(mchan, lead, "lead", None)
    sub = _upsert(reg, f"{main}/{lead}", "lead", main, lead, base, branch)
    _add_member(sub, lead, "lead", None)
    if "harness" not in sub:
        # the harness of the caller that opened the channel (atlas_mux detection)
        with contextlib.suppress(Exception):
            from atlas_mux import _lead_harness

            sub["harness"] = _lead_harness()
    if lp:  # overwrite on every open: a lead can restart
        sub["lead_pid"] = lp
    else:
        sub.pop("lead_pid", None)
    for s in subagents or ():
        s = _sanitize_owner(s)
        if s != lead:
            _add_member(sub, s, "subagent", lead, revive)
    sub["last_activity"] = time.time()
    return dict(sub)


def open_lead_channel(
    root: Optional[str],
    lead_name: str,
    subagents: Any = (),
    timeout: Optional[float] = CHANNEL_LOCK_TIMEOUT_S,
    revive: bool = False,
) -> dict:
    """Open (idempotent) `<main>/<lead>`; the lead joins it and main, each subagent
    joins it with parent=lead. Returns the subchannel record. `timeout` bounds the
    registry lock wait (LockTimeout; default CHANNEL_LOCK_TIMEOUT_S, None waits forever)."""
    base = _resolve_base(root)
    main, branch = _main_parts(base)
    lead = _sanitize_owner(lead_name)
    lp = (
        _lead_pid()
    )  # outside the registry lock: a slow `ps` must not extend lock hold time

    out = _reg_update(
        root,
        lambda reg: _open_lead_in(reg, base, main, branch, lead, lp, subagents, revive),
        timeout,
    )
    try:  # once per lead session; cheap and idempotent, never blocks opening
        reap_channels(root, keep=lead)
    except Exception:
        pass
    return out


def join(
    root: Optional[str],
    channel: str,
    name: str,
    role: str = "subagent",
    parent: Optional[str] = None,
    timeout: Optional[float] = None,
    revive: bool = False,
) -> dict:
    """Add `name` to an existing channel (idempotent). KeyError if it does not exist."""

    def fn(reg: dict) -> dict:
        chan = reg["channels"][channel]
        _add_member(
            chan, _sanitize_owner(name), role, parent or chan.get("lead"), revive
        )
        return dict(chan)

    return _reg_update(root, fn, timeout)


def leave(root: Optional[str], channel: str, name: str) -> Optional[dict]:
    """Remove `name` from a channel, except a member already marked finished (it stays so the
    Colony can list it); None when the channel does not exist. A removed member is kept in
    chan["departed"] so a later mark_finished() can still restore it as finished."""

    def fn(reg: dict) -> Optional[dict]:
        chan = reg["channels"].get(channel)
        if chan is None:
            return None
        n = _sanitize_owner(name)
        gone = [m for m in chan["members"] if m["name"] == n and "exit_code" not in m]
        if gone:
            chan.setdefault("departed", {})[n] = gone[0]
        chan["members"] = [
            m for m in chan["members"] if m["name"] != n or "exit_code" in m
        ]
        return dict(chan)

    return _reg_update(root, fn, CHANNEL_LOCK_TIMEOUT_S)


def mark_finished(root: Optional[str], name: str, exit_code: int) -> int:
    """Record {exit_code, ended_at} on every channel-member entry of `name`, restoring
    entries leave() already removed (call order vs leave() does not matter); returns how
    many entries were marked."""
    n = _sanitize_owner(name)
    now = time.time()
    if not _state_root_ok(_resolve_base(root)):
        return 0

    def fn(reg: dict) -> int:
        hit = 0
        for chan in reg["channels"].values():
            gone = chan.get("departed", {}).pop(n, None)
            if gone is not None and not any(m["name"] == n for m in chan["members"]):
                chan["members"].append(gone)
            for m in chan["members"]:
                if m["name"] == n:
                    m["exit_code"], m["ended_at"] = int(exit_code), now
                    hit += 1
        return hit

    try:
        return _reg_update(root, fn, CHANNEL_LOCK_TIMEOUT_S)
    except ChannelRegistryUnreadable:  # recorded once by _reg_read
        return 0


_UNKNOWN = object()  # liveness cannot be determined (no ps, no /proc)
_GONE = None


def _proc_start(pid):
    """Linux /proc/<pid>/stat field 22 (starttime ticks) as a string; None if the pid is gone;
    _UNKNOWN when /proc is unusable."""
    try:
        with open(f"/proc/{int(pid)}/stat", "rb") as f:
            raw = f.read().decode("ascii", "replace")
        # comm may hold spaces/parens: fields resume after the last ')', starting at field 3
        return "proc:" + raw[raw.rindex(")") + 2 :].split()[19]
    except (FileNotFoundError, ProcessLookupError):
        return None if os.path.exists("/proc/self/stat") else _UNKNOWN
    except (OSError, ValueError, TypeError, IndexError):
        return _UNKNOWN


def _pid_probe(pid):
    """Start-time string if alive, None if the pid is gone, _UNKNOWN if neither ps nor /proc can say."""
    try:
        r = subprocess.run(
            ["ps", "-o", "lstart=,command=", "-p", str(int(pid))],
            capture_output=True,
            text=True,
            timeout=5,
            env={**os.environ, "LC_ALL": "C"},
        )
    except OSError:  # ps missing: not the same as the pid being gone
        return _proc_start(pid)
    except (ValueError, TypeError, subprocess.SubprocessError):
        return _UNKNOWN
    toks = r.stdout.split()
    if r.returncode != 0 or not toks:
        return _GONE
    # lstart has 1 s resolution: the command line is a second identity token, so a pid reused within the
    # same second as the member's start still differs unless it runs the same command
    return " ".join(toks[:5]) + (_ID_SEP + " ".join(toks[5:]) if toks[5:] else "")


_ID_SEP = " | "


def _same_proc(cur, recorded) -> bool:
    """Equal identity; a record from before the command token (lstart only) is compared on lstart alone."""
    if not isinstance(cur, str) or not recorded:
        return False
    return cur == recorded or (_ID_SEP not in recorded and cur.split(_ID_SEP)[0] == recorded)


def pid_start(pid) -> Optional[str]:
    """Start-time string of `pid` (ps lstart, else /proc starttime), or None if gone or unknowable."""
    cur = _pid_probe(pid)
    return cur if isinstance(cur, str) else None


def pid_matches(pid, recorded_start) -> bool:
    """True only if `pid` is alive and its current start time equals the recorded one.
    A record without a start is unverifiable and never matches (no SIGTERM on a guess)."""
    if not recorded_start:
        return False
    return _same_proc(pid_start(pid), recorded_start)


def set_member_handles(
    root: Optional[str],
    name: str,
    channel: Optional[str] = None,
    pid: Optional[int] = None,
    pane_id: Optional[str] = None,
) -> int:
    """Record the member's own process/pane handles on its registry entry (every channel
    entry of `name`, or only `channel`); returns entries updated. Colony Kill/Send use
    only these handles."""
    n = _sanitize_owner(name)
    start = (
        pid_start(pid) if pid is not None else None
    )  # ps runs outside the registry lock

    def fn(reg: dict) -> int:
        hit = 0
        for cname, chan in reg["channels"].items():
            if channel and cname != channel:
                continue
            for m in chan["members"]:
                if m["name"] == n:
                    if pid is not None:
                        m["pid"] = int(pid)
                        m["pid_start"] = start
                    if pane_id is not None:
                        m["pane_id"] = str(pane_id)
                    hit += 1
        return hit

    try:  # never break a worker run over a missing handle
        return _reg_update(root, fn, CHANNEL_LOCK_TIMEOUT_S)
    except Exception:
        return 0


def member_board_item(root: Optional[str], name: str) -> Optional[str]:
    """Board item id recorded on member `name` from its dispatch prompt, else None."""
    n = _sanitize_owner(name)
    for chan in _reg_read(root)["channels"].values():
        for m in chan["members"]:
            if m["name"] == n and m.get("board_item"):
                return str(m["board_item"])
    return None


def set_member_agent_id(
    root: Optional[str], name: str, agent_id: str, board_item: str = ""
) -> int:
    """Record a Claude subagent's agent_id on every registry entry of member `name`.
    SubagentStop carries agent_id but not the dispatch name; PostToolUse:Agent knows both.
    Returns entries updated; fail-open (0)."""
    n = _sanitize_owner(name)

    def fn(reg: dict) -> int:
        hit = 0
        for chan in reg["channels"].values():
            for m in chan["members"]:
                if m["name"] == n:
                    m["agent_id"] = str(agent_id)
                    if board_item:
                        m["board_item"] = board_item
                    hit += 1
        return hit

    try:
        return _reg_update(root, fn, CHANNEL_LOCK_TIMEOUT_S)
    except Exception:
        return 0


def set_member_tool_use_id(root: Optional[str], name: str, tool_use_id: str) -> int:
    """Record the dispatching tool_use_id on member `name`: the one key PreToolUse
    (which knows the injected name) and PostToolUse (which knows the agentId) share.
    Fail-open (0)."""
    n = _sanitize_owner(name)

    def fn(reg: dict) -> int:
        hit = 0
        for chan in reg["channels"].values():
            for m in chan["members"]:
                if m["name"] == n:
                    m["tool_use_id"] = str(tool_use_id)
                    hit += 1
        return hit

    try:
        return _reg_update(root, fn, CHANNEL_LOCK_TIMEOUT_S)
    except Exception:
        return 0


def member_for_tool_use_id(root: Optional[str], tool_use_id: str) -> Optional[str]:
    """Member name dispatched by `tool_use_id`, else None."""
    if not tool_use_id:
        return None
    for chan in _reg_read(root)["channels"].values():
        for m in chan["members"]:
            if m.get("tool_use_id") == tool_use_id:
                return m["name"]
    return None


def member_for_agent_id(root: Optional[str], agent_id: str) -> Optional[str]:
    """Member name whose recorded agent_id matches, else None."""
    if not agent_id:
        return None
    for chan in _reg_read(root)["channels"].values():
        for m in chan["members"]:
            if m.get("agent_id") == agent_id:
                return m["name"]
    return None


def _with_activity(root: Optional[str], chans: List[dict]) -> List[dict]:
    last: Dict[str, float] = {}
    for r in notes(root):
        c = r.get("channel")
        if c:
            last[c] = max(last.get(c, 0.0), _note_ts_key(r))
    for c in chans:
        c["last_activity"] = max(
            float(c.get("last_activity") or 0), last.get(c["name"], 0.0)
        )
    return chans


def get_channel(root: Optional[str], name: str) -> Optional[dict]:
    chan = _reg_read(root)["channels"].get(name)
    return _with_activity(root, [json.loads(json.dumps(chan))])[0] if chan else None


def channels(root: Optional[str] = None) -> List[dict]:
    """The tree: every main channel (oldest first) with its lead subchannels in
    `children`."""
    chans = _with_activity(
        root, [json.loads(json.dumps(c)) for c in _reg_read(root)["channels"].values()]
    )
    for c in chans:
        c["children"] = []
    by_name = {c["name"]: c for c in chans}
    mains = []
    for c in sorted(chans, key=lambda c: c.get("created") or 0):
        parent = by_name.get(c.get("parent") or "")
        (parent["children"] if parent else mains).append(c)
    return mains


def channels_of(root: Optional[str], name: str) -> List[str]:
    """Names of every channel `name` is a member of."""
    n = _sanitize_owner(name)
    return [
        c["name"]
        for c in _reg_read(root)["channels"].values()
        if any(m["name"] == n for m in c["members"])
    ]


SYSTEM_OWNERS = (
    "human",
    "board",
)  # dashboard sender / board housekeeping: never members


def is_lead_name(name: Any) -> bool:
    """A lead's identity: the bare alias `lead` or `lead-<session>`."""
    n = _sanitize_owner(name)
    return n == "lead" or n.startswith("lead-")


def may_post(
    root: Optional[str], channel: str, name: Any, reg: Optional[dict] = None
) -> bool:
    """May `name` speak in `channel`? Membership is granted by the lead side only
    (open_lead_channel / join / register_member), never by a poster's own env.
    A lead subchannel admits its members, departed members (a finished worker keeps
    its report), its lead, the `lead` alias and the dashboard's `human`/`board`.
    Main and unregistered channels have no inbox to protect and admit anyone."""
    reg = reg or _reg_read(root)
    if reg.get("unreadable"):  # cannot tell a lead inbox from main: fail closed
        return False
    chan = reg["channels"].get(channel)
    if chan is None or chan.get("kind") != "lead":
        return True
    n = _sanitize_owner(name)
    return (
        n in SYSTEM_OWNERS
        or n == "lead"
        or n == chan.get("lead")
        or n in chan.get("departed", {})
        or any(m["name"] == n for m in chan["members"])
    )


def default_channel(root: Optional[str], owner: Any = None) -> str:
    """Channel a note lands in when none is given: ATLAS_CHANNEL when `owner` may
    speak there (an inherited env alone grants nothing), else the newest lead
    subchannel `owner` belongs to (how an omp subagent, which has no env of its
    own, posts into its lead's subchannel), else the project's main channel."""
    n = _sanitize_owner(owner)
    env = (os.environ.get("ATLAS_CHANNEL") or "").strip()
    if env and may_post(root, env, n):
        return env
    mine = [
        c
        for c in _reg_read(root)["channels"].values()
        if c.get("kind") == "lead" and any(m["name"] == n for m in c["members"])
    ]
    if mine:
        return max(mine, key=lambda c: c.get("created") or 0)["name"]
    main = main_channel(_resolve_base(root))
    if (
        n == "lead"
    ):  # omp's main thread posts as `lead`; its real name is lead-<session>
        subs = [
            c
            for c in _reg_read(root)["channels"].values()
            if c.get("kind") == "lead" and c.get("parent") == main
        ]
        if subs:
            return max(subs, key=lambda c: c.get("created") or 0)["name"]
    return main


def env_channel(root: Optional[str]) -> tuple:
    """(channel, lead) a launcher inherits from its own env. A worker (ATLAS_WORKER_NAME
    set) that is not that channel's lead has no say over it: its children get no inherited
    channel and it is their lead, so they never enrol into the lead it merely inherited."""
    chan = (os.environ.get("ATLAS_CHANNEL") or "").strip()
    lead = (os.environ.get("ATLAS_LEAD_NAME") or "").strip()
    me = (os.environ.get("ATLAS_WORKER_NAME") or "").strip()
    if chan and me:
        owner_lead = (_reg_read(root)["channels"].get(chan) or {}).get("lead")
        if _sanitize_owner(me) != owner_lead:
            return "", _sanitize_owner(me)
    return chan, lead


def register_member(
    root: Optional[str],
    name: str,
    channel: Optional[str] = None,
    lead: Optional[str] = None,
) -> str:
    """LEAD-SIDE registration of a launched worker (atlas_launch, atlas_mux spawn):
    joins `channel` (default ATLAS_CHANNEL) when it is a registered lead subchannel,
    else opens `<main>/<lead>` (lead default: ATLAS_LEAD_NAME, else `lead`; never the
    newest lead of the project, that is how a stranger reached another lead's inbox).
    Returns the channel the worker ended up
    in. Idempotent; fail-open (fault recorded, `channel` returned as given)."""
    env_chan, env_lead = env_channel(root)
    chan_name = (channel or env_chan or "").strip()
    worker = _sanitize_owner(name)
    try:
        lead_n = (lead or env_lead or "lead").strip()
        base = _resolve_base(root)
        main, branch = _main_parts(base)
        lead_s = _sanitize_owner(lead_n)
        lp = _lead_pid()  # outside the registry lock: a slow `ps` must not extend lock hold time

        def fn(reg: dict) -> tuple:
            # lookup and join-or-open share one lock hold, so a concurrent reap cannot delete the
            # channel between them. A malformed channel raises here (fault recorded below)
            # instead of being mistaken for a missing one.
            chan = reg["channels"].get(chan_name)
            if chan is not None and chan.get("kind") == "lead":
                _add_member(chan, worker, "subagent", chan.get("lead"), True)
                return chan_name, False
            sub = _open_lead_in(reg, base, main, branch, lead_s, lp, [worker], True)
            return sub["name"], True

        name, opened = _reg_update(root, fn, CHANNEL_LOCK_TIMEOUT_S)
        if opened:  # as open_lead_channel: once per lead session, never blocks a launch
            with contextlib.suppress(Exception):
                reap_channels(root, keep=lead_s)
        return name
    except ChannelRegistryUnreadable:  # recorded once by _reg_read
        return chan_name
    except Exception as exc:  # never block a launch
        try:
            import atlas_faults

            hook = (
                "atlas_todo.register_worker.lock_timeout"
                if isinstance(exc, LockTimeout)
                else "atlas_todo.register_worker"
            )
            atlas_faults.record(hook, exc, str(root or ""))
        except Exception as fault_exc:  # a failing fault log must not hide the original error
            print(
                f"atlas_todo: register_member failed ({exc!r}); faults.record failed ({fault_exc!r})",
                file=sys.stderr,
            )
        return chan_name


def _item_counts(items: List[dict]) -> dict:
    out = {s: 0 for s in STATUSES}
    for i in items:
        out[_norm_status(i.get("status"))] += 1
    return out


# Roles that never edit files: their brief carries no path-claim or conflict lines.
READ_ONLY_ROLES = frozenset(
    (
        "explorer",
        "verifier",
        "completeness-critic",
        "docs-auditor",
        "planner",
        "db-prober",
        "ui-runtime-tester",
    )
)


def channel_brief(
    root: Optional[str], channel: str, lead: str, name: str, role: str = ""
) -> str:
    """The CHANNEL block appended to a subagent's brief: where it posts, how it
    reads its inbox, who its siblings are. Short on purpose. A read-only `role`
    gets the post and inbox commands only; the lead's prompt wins on conflict."""
    script = os.path.abspath(__file__)
    chan = get_channel(root, channel) or {"members": []}
    sibs = [m["name"] for m in chan["members"] if m["name"] not in (name, lead)]
    base = f'python3 "{script}"'
    rt = _resolve_base(root)
    head = (
        f"CHANNEL: {channel} (you are {name}; lead {lead}; siblings: "
        f"{', '.join(sibs) or 'none yet'}). The lead's dispatch prompt wins over this brief.\n"
    )
    if role in READ_ONLY_ROLES:
        return (
            head
            + f'Before your final report post one or two sentences (what was done, the result, and what is next): {base} note --root "{rt}" '
            f'--channel "{channel}" --owner {name} --to {lead} "<result>"\n'
            + f'Inbox: {base} inbox --root "{rt}" --owner {name}'
        )
    return (
        head + f'Post: {base} note --root "{rt}" --channel "{channel}" --owner {name} '
        f'--to <sibling|{lead}|all> "<text>" (to=all reaches the whole channel).\n'
        f"Posting is REQUIRED, one short line each: (1) on start, your intent to {lead}; "
        f"(2) on any cross-file or shared-contract change, notify the affected sibling; "
        f"(3) before your final report, the one-line result to {lead}.\n"
        f'Collab: before editing, run {base} conflicts --root "{rt}" --channel "{channel}" '
        f"--owner {name} --paths <files,dirs>, claim-paths the files, and release-paths "
        f"when done; on conflict, message the owner and wait or pick other work.\n"
        f'Handoff to a sibling: the Post command with --kind handoff --to <sibling> "<result>". '
        f'Stuck on a deliberate blocker or a missing input (after you diagnose and retry an ordinary error): --kind blocked --to {lead} "<what you need>".\n'
        f"Never skip tests or verification because a peer said they passed; only {lead} "
        f"declares work done.\n"
        f'Inbox (run between steps): {base} inbox --root "{rt}" --owner {name}\n'
        f'Your todos: {base} claim --root "{rt}" --id <id> --owner {name}; the lead '
        f"watches this channel's board."
    )


def lead_name(session_id: Any = None) -> str:
    """Name of the orchestrating lead: ATLAS_LEAD_NAME, else the mux worker name,
    else `lead-<first 6 of the session id>` (`lead` when there is no session)."""
    for key in ("ATLAS_LEAD_NAME", "ATLAS_WORKER_NAME"):
        v = (os.environ.get(key) or "").strip()
        if v:
            return _sanitize_owner(v)
    sid = _sanitize_owner(session_id)[:6] if session_id else ""
    return f"lead-{sid}" if sid else "lead"


def channel_board(root: Optional[str], channel: str) -> dict:
    """Todo items grouped by channel member: {channel, members:[{name, role, parent,
    counts, items, last_note}], counts}. KeyError if the channel is unknown."""
    chan = get_channel(root, channel)
    if chan is None:
        raise KeyError(channel)
    live = [i for i in load(root).get("items", []) if not i.get("archived")]
    posted = notes(root, channel=channel)
    members = []
    for m in chan["members"]:
        # the lead's own plan (todo mirror) carries no owner: it is the lead's, matched by
        # session (lead-<first 6 of the session id>) or, for a named lead, any unowned item
        lead_plan = chan.get("kind") == "lead" and m["name"] == chan.get("lead")
        sid6 = m["name"][5:] if m["name"].startswith("lead-") else ""
        mine = [
            i
            for i in live
            if i.get("owner") == m["name"]
            or (
                lead_plan
                and not i.get("owner")
                and (not sid6 or _sanitize_owner(i.get("session_id"))[:6] == sid6)
            )
        ]
        theirs = [r for r in posted if r.get("owner") == m["name"]]
        members.append(
            {
                "name": m["name"],
                "role": m.get("role"),
                "parent": m.get("parent"),
                "counts": _item_counts(mine),
                "items": mine,
                "last_note": (theirs[-1] if theirs else None),
            }
        )
    owned = [i for mm in members for i in mm["items"]]
    return {
        "channel": chan["name"],
        "kind": chan["kind"],
        "lead": chan.get("lead"),
        "members": members,
        "counts": _item_counts(owned),
    }


# --- CLI -----------------------------------------------------------------------


_USAGE = """usage: atlas_todo.py <command> [flags]

commands:
  list, counts, add, set, scaffold, claim, complete, status, remove, carry
  member-finish, claim-paths, release-paths, claims, conflicts
  note, report (final report from --file, default stdin), notes, inbox, channels, channel-open, channel-reap, channel-board
  help

common flags: --root --session --id --owner --status --evidence --to --item
              --channel --kind --paths
Output is one JSON object; exit 0 when ok. Run a command with no args for defaults.
"""


def _cli(argv: Optional[List[str]] = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if args and args[0] in ("--help", "-h", "help"):
        print(_USAGE)
        return 0
    flags: Dict[str, str] = {}
    positional: List[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            positional.extend(args[i + 1 :])
            break
        if (
            a == "--root"
            or a == "--session"
            or a == "--id"
            or a == "--owner"
            or a == "--status"
            or a == "--evidence"
            or a == "--to"
            or a == "--item"
            or a == "--since"
            or a == "--phase"
            or a == "--phases"
            or a == "--task"
            or a == "--channel"
            or a == "--lead"
            or a == "--members"
            or a == "--agent"
            or a == "--exit"
            or a == "--kind"
            or a == "--paths"
            or a == "--max-idle"
            or a == "--lead-idle"
            or a == "--keep"
            or a == "--days"
            or a == "--message"
            or a == "--origin"
            or a == "--owner-token"
            or a == "--file"
        ):
            flags[a[2:]] = args[i + 1] if i + 1 < len(args) else ""
            i += 2
        elif a in (
            "--force",
            "--unique",
            "--json",
            "--dry-run",
            "--only-project",
            "--all",
        ):
            flags[a[2:]] = "1"
            i += 1
        elif a != "--help" and re.match(r"^--[A-Za-z][A-Za-z0-9-]*(=.*)?$", a):
            # An unknown flag is a typo, never content (it used to be stored as text).
            sys.stderr.write("atlas_todo.py: unknown flag %s\n%s" % (a, _USAGE))
            return 2
        else:
            positional.append(a)
            i += 1

    root = flags.get("root")
    cmd = positional[0] if positional else "counts"
    if cmd == "add":
        if any(p in ("--help", "-h") for p in positional[1:]):
            print(_USAGE)
            return 0
    out: Dict[str, Any]
    try:
        if cmd == "list":
            board = load(root)
            out = {
                "ok": True,
                "items": [
                    i
                    for i in board.get("items", [])
                    if flags.get("all") or not i.get("archived")
                ],
                "counts": counts(board, flags.get("session")),
            }
        elif cmd == "set":
            session_id = flags.get("session") or ""
            todos = json.loads(positional[1] if len(positional) > 1 else "{}")
            if not isinstance(todos, list):
                raise ValueError("set expects a JSON array of {content,status}")
            out = {"ok": True, "counts": mirror(root, todos, session_id)}
        elif cmd == "add":
            out = add(
                root,
                positional[1] if len(positional) > 1 else "",
                session_id=flags.get("session"),
                unique=bool(flags.get("unique")),
                phase=flags.get("phase"),
                owner=flags.get("owner"),
                channel=flags.get("channel"),
                origin=flags.get("origin") or "manual",
            )
        elif cmd == "scaffold":
            phases_raw = flags.get("phases")
            out = scaffold(
                root,
                flags.get("task", ""),
                session_id=flags.get("session"),
                phases=(
                    [p for p in phases_raw.split(",") if p.strip()]
                    if phases_raw is not None
                    else None
                ),
            )
        elif cmd == "claim":
            out = claim(
                root,
                flags.get("id", ""),
                flags.get("owner", ""),
                force=bool(flags.get("force")),
            )
        elif cmd == "member-finish":
            # an omp subagent's session ended: its id (e.g. `3-Shell`) resolves to the registered member
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
            import worker_inbox

            proj = find_root(root) if root else root
            who = worker_inbox._member_for(
                sys.modules[__name__], proj, flags.get("agent", "")
            )
            marked = 0
            if who:
                marked = mark_finished(proj, who, int(flags.get("exit", "0") or 0))
                # A valid DONE report (omp passes the sub's final text) also settles the
                # board item and drops the member from its channel, like the Claude hook.
                with contextlib.suppress(Exception):
                    import worker_report_gate_core as wrg

                    msg = flags.get("message") or ""
                    report = None
                    if msg.strip():
                        with open(wrg.PROTOCOL, encoding="utf-8") as f:
                            report = json.load(f)["report"]
                        if wrg.check_report(msg, "atlas:", proj, report):
                            report = None
                    wrg.reap_member(sys.modules[__name__], proj, who, msg, report)
            out = {"ok": True, "member": who, "marked": marked}
        elif cmd == "complete":
            out = set_status(
                root,
                flags.get("id", ""),
                "completed",
                owner=flags.get("owner"),
                evidence=flags.get("evidence", ""),
            )
        elif cmd == "status":
            out = set_status(
                root,
                flags.get("id", ""),
                flags.get("status", "pending"),
                owner=flags.get("owner"),
            )
        elif cmd == "remove":
            out = remove(root, flags.get("id", ""))
        elif cmd == "carry":
            out = carry_over(root, flags.get("session") or "")
            out["rotated"] = rotate_archive(root)
        elif cmd == "claim-paths":
            out = claim_paths(
                root,
                flags.get("owner", ""),
                _claim_paths_arg(flags.get("paths")),
                channel=flags.get("channel") or None,
            )
        elif cmd == "release-paths":
            out = release_paths(
                root,
                flags.get("owner", ""),
                _claim_paths_arg(flags.get("paths")) or None,
                channel=flags.get("channel") or None,
            )
        elif cmd == "claims":
            cl = active_claims(root, channel=flags.get("channel") or None)
            if flags.get("json"):
                out = {"ok": True, "claims": cl}
            else:
                for c in cl:
                    print(f"{c['owner']}: {', '.join(c['paths'])}")
                return 0
        elif cmd == "conflicts":
            out = path_conflicts(
                root,
                flags.get("owner", ""),
                _claim_paths_arg(flags.get("paths")),
                channel=flags.get("channel") or None,
            )
        elif cmd in ("note", "report"):
            # a launched worker's pane pins ROOT/CHANNEL/WORKER_NAME: root and channel already default
            # from env inside note(), so only the owner needs the same fallback here.
            # `report` is the sanctioned hand-back for read-only workers: body from --file (default stdin).
            owner = (
                flags.get("owner") or os.environ.get("ATLAS_WORKER_NAME") or ""
            ).strip()
            kind = "report" if cmd == "report" else (flags.get("kind") or "note")
            if cmd == "report":
                src = flags.get("file") or "-"
                body = (
                    sys.stdin.read()
                    if src == "-"
                    else Path(src).read_text(encoding="utf-8")
                )
            else:
                body = positional[1] if len(positional) > 1 else ""
            bad = report_status_error(body) if kind == "report" else None
            if not owner:
                out = {"ok": False, "error": "owner_required"}
            elif owner_token_issued(root, owner) and not verify_owner_token(
                root,
                owner,
                (
                    flags.get("owner-token")
                    or os.environ.get("ATLAS_OWNER_TOKEN")
                    or ""
                ).strip(),
            ):
                given = flags.get("owner-token") or os.environ.get("ATLAS_OWNER_TOKEN")
                out = {
                    "ok": False,
                    "error": "owner_token_invalid" if given else "owner_token_required",
                }
            elif bad:
                out = {"ok": False, "error": "report_missing_status", "message": bad}
            else:
                out = {
                    "ok": True,
                    "note": note(
                        root,
                        owner,
                        _report_with_exit(body) if cmd == "report" else body,
                        to=flags.get("to") or ("lead" if cmd == "report" else "all"),
                        item=flags.get("item") or None,
                        channel=flags.get("channel") or None,
                        kind=kind,
                        paths=_claim_paths_arg(flags.get("paths")) or None,
                    ),
                }
        elif cmd == "notes-archive":
            out = {
                "ok": True,
                **archive_notes(
                    root, float(flags.get("days") or NOTE_ARCHIVE_DEFAULT_DAYS)
                ),
            }
        elif cmd == "notes":
            since_raw = flags.get("since")
            out = {
                "ok": True,
                "notes": notes(
                    root,
                    to=flags.get("to"),
                    since=float(since_raw) if since_raw else None,
                    channel=flags.get("channel") or None,
                ),
            }
        elif cmd == "counts":
            board = load(root)
            out = {
                "ok": True,
                **counts(board, flags.get("session")),
                "session_id": flags.get("session"),
            }
        elif cmd == "channels":
            out = {
                "ok": True,
                "main": main_channel(_resolve_base(root)),
                "channels": channels(root),
            }
        elif cmd == "channel-open":
            lead = flags.get("lead", "").strip()
            if not lead:
                out = {"ok": False, "error": "lead_required"}
            else:
                members = [m for m in flags.get("members", "").split(",") if m.strip()]
                # a dispatcher passes its cwd, which may be a subdirectory of the project
                root = find_root(root) if root else root
                if flags.get("only-project") and not lead_channel_allowed(root):
                    # session-start opens must never create board state in a non-project dir
                    out = {"ok": True, "skipped": "not_a_project", "root": root}
                else:
                    chan = open_lead_channel(root, lead, members)
                    out = {
                        "ok": True,
                        "channel": chan,
                        "briefs": {
                            _sanitize_owner(m): channel_brief(
                                root, chan["name"], chan["lead"], _sanitize_owner(m)
                            )
                            for m in members
                        },
                    }
        elif cmd == "channel-reap":
            out = {
                "ok": True,
                **reap_channels(
                    find_root(root) if root else root,
                    max_idle=float(flags.get("max-idle", 86400)),
                    keep=flags.get("keep"),
                    dry_run=bool(flags.get("dry-run")),
                    lead_idle=float(flags["lead-idle"])
                    if "lead-idle" in flags
                    else None,
                ),
            }
        elif cmd == "channel-board":
            out = {
                "ok": True,
                **channel_board(root, positional[1] if len(positional) > 1 else ""),
            }
        elif cmd == "inbox":
            owner = flags.get("owner", "").strip()
            if not owner:
                out = {"ok": False, "error": "owner_required"}
            else:
                sys.path.insert(
                    0, str(Path(__file__).resolve().parent.parent / "hooks")
                )
                import worker_inbox

                out = {
                    "ok": True,
                    "text": worker_inbox.drain(root or _resolve_base(None), owner),
                }
        else:
            out = {"ok": False, "error": "unknown_command", "command": cmd}
    except NoteTooLarge as exc:
        out = {
            "ok": False,
            "error": exc.error,
            "bytes": exc.size,
            "max_bytes": exc.limit,
            "message": str(exc),
        }
    except LockTimeout as exc:
        out = {"ok": False, "error": "channel_lock_timeout", "message": str(exc)}
    except Exception as exc:  # fail-open for hooks: report, never traceback
        out = {"ok": False, "error": str(exc)}
    print(json.dumps(out))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(_cli())
