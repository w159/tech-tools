"""Stop-gate docs, roadmap, todo, ledger and worktree checks.

Split out of completion_gate_core.py with no behavior change. Names that live in
other gate modules are read through `core`, a late-bound proxy for
completion_gate_core, so a test that patches completion_gate_core reaches every caller.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
from pathlib import Path

from gate_core_ref import core


def _check_changelog(root: Path) -> bool:
    """(c) docs/CHANGELOG.md exists and is non-empty."""
    return core._check_nonempty(root / "docs" / "CHANGELOG.md")


def _check_roadmap(root: Path) -> bool:
    """(d) docs/ROADMAP.md exists and is non-empty."""
    return core._check_nonempty(root / "docs" / "ROADMAP.md")


def _check_readme(root: Path) -> bool:
    """(e) README.md at the project root is non-empty. Fail-open on OSError."""
    return core._check_nonempty(root / "README.md")


def _roadmap_done_lines(content: str) -> list:
    """Lines of ROADMAP text that are done items: a checklist `- [x]`/`- [done]`,
    `status: done`, or a table row whose Status column (named by the header row)
    reads `done`. Each is stripped, lowercased, whitespace-collapsed."""
    found = []
    status_col = None
    in_fence = False
    for raw in content.splitlines():
        line = raw.strip().lower()
        if line.startswith(("```", "~~~")):
            in_fence = not in_fence  # a fenced block documents the format, it is no item
            continue
        # A legend or example line shows the marker syntax; it is not a done item.
        if in_fence or re.match(
            r"(?:[-*]\s*(?:\[[ xX]?\]\s*)?)?(?:legend|examples?|e\.g\.)\b", line
        ):
            continue
        norm = " ".join(line.split())
        if re.match(r"[-*]\s*\[(x|done)\]", line) or re.match(
            r"status:\s*done\b", line
        ):
            found.append(norm)
            continue
        if not line.startswith("|"):
            status_col = None
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) or not c for c in cells):
            continue  # separator row
        if status_col is None:
            if "status" in cells:
                status_col = cells.index("status")
            continue
        if status_col < len(cells) and cells[status_col] == "done":
            found.append(norm)
    return found


def _roadmap_done_items(content: str) -> bool:
    """True when ROADMAP text holds a done item (see `_roadmap_done_lines`)."""
    return bool(_roadmap_done_lines(content))


def _check_roadmap_reconciled(root: Path, started=None) -> bool:
    """(h) ROADMAP.md must not contain items with status 'done'.

    A 'done' item in ROADMAP is a defect -- it should have been moved to
    CHANGELOG with a date and evidence citation. Detects a Status-column cell
    equal to `done` (case-insensitive, any padding), `- [x]` / `- [done]`
    checklist items, and `status: done`.

    Returns True if ROADMAP is reconciled (no 'done' items found).
    Fail-open on OSError (can't read -> don't block).
    """
    roadmap = root / "docs" / "ROADMAP.md"
    try:
        if not roadmap.is_file():
            return True  # condition (d) handles missing ROADMAP
        done = _roadmap_done_lines(roadmap.read_text(encoding="utf-8"))
        if not done:
            return True
        if not isinstance(started, (int, float)) or isinstance(started, bool):
            return False
        try:
            sha = subprocess.run(
                ["git", "-C", str(root), "log", "-1", "--format=%H",
                 f"--before=@{int(started)}", "--", "docs/ROADMAP.md"],
                capture_output=True, text=True, timeout=10,
            )
            sha_v = sha.stdout.strip() if sha.returncode == 0 else ""
            if not sha_v:
                return False
            old = subprocess.run(
                ["git", "-C", str(root), "show", f"{sha_v}:docs/ROADMAP.md"],
                capture_output=True, text=True, timeout=10,
            )
            if old.returncode != 0:
                return False
            return set(done) <= set(_roadmap_done_lines(old.stdout))
        except Exception:  # noqa: BLE001 -- baseline unavailable: today's behavior
            return False
    except (OSError, UnicodeDecodeError):
        return True  # can't read -> fail open


def _solo_mode():
    """ATLAS_MODE=solo (case-insensitive) opts this run into the solo fast
    path: main-thread direct changes to at most 5 non-docs source files are
    acknowledged instead of demanding an implementer dispatch ((m)), and one
    executed test command pairs an implementer without a stamped findings
    entry ((g)). Unset, empty, or any other value leaves every condition
    unchanged."""
    return os.environ.get("ATLAS_MODE", "").strip().lower() == "solo"


def _delegation_exempt():
    """(dirs, extensions) exempt from the (m) delegation mandate, from the shared
    contracts/native-tools.json (also read by omp/contracts.ts); None if unreadable."""
    try:
        path = (
            Path(os.path.abspath(__file__)).parents[1]
            / "contracts"
            / "native-tools.json"
        )
        spec = json.loads(path.read_text())["delegationExempt"]
        return tuple(str(d) for d in spec["dirs"]), tuple(
            str(e) for e in spec["extensions"]
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _is_delegation_code(path: str, dirs: tuple, exts: tuple, cwd=None) -> bool:
    """True when `path` is code that counts toward the (m) delegation mandate: inside
    the project root, not docs/.atlas/.md, not scratch. One predicate,
    atlas_scope.is_target_code, shared with the dispatch tripwire and
    delegation_prewarn so the warning, the deny and the gate agree."""
    import atlas_scope

    return atlas_scope.is_target_code(path, cwd, dirs, exts)


def _nondocs_changed(changed_paths: list) -> bool:
    """Return True when at least one changed path is NOT a docs/ path.

    Unlike _docs_drift this ignores whether docs also moved: it answers only
    "did code change this run?" -- the trigger for the Law 5 verifier check (g).
    A path is 'docs' if it starts with 'docs/' or contains '/docs/'. A URI
    (`agent://Foo` IRC message, `xd://tool` device call) is not a file at all, so
    it is never shipped code and never counts.
    """
    for p in changed_paths:
        if core.is_uri_path(p):
            continue
        if ".atlas/" in p.replace("\\", "/") and (p.startswith(".atlas/") or "/.atlas/" in p.replace("\\", "/")):
            continue  # .atlas/ is runtime state, never shipped code
        if not (p.startswith("docs/") or "/docs/" in p):
            return True
    return False


def _target_exists(path: str, root: Path | None = None) -> bool:
    """F2 (refuted-phantom class, LENS-PHANTOM-1010): a gate item may name a
    file target that was valid when the signal was recorded but is gone by
    block time (deleted, renamed, or recorded from a sibling run). Callers
    re-verify at block time and DROP the stale target instead of sending the
    model to chase a target that cannot exist. An unreadable filesystem fails
    open (True): never drop a target on doubt, only on proof it is gone."""
    if not path:
        return False
    try:
        cand = Path(path)
        if not cand.is_absolute() and root is not None:
            cand = root / path
        return cand.exists()
    except OSError:
        return True


def _docs_moved_in_git(root: Path, since: float | None = None) -> bool:
    """True when git sees docs/CHANGELOG.md changed, regardless of how it was written.

    Sees the working tree, the index and, when `since` (the run start) is known,
    commits made since then, so a release commit made during the run still counts.

    Condition (f)'s primary signal is `run_changed_paths`, which is fed by tool
    calls carrying a `file_path`. A docs file written by a Bash-invoked script
    never produces one, so a run whose docs are genuinely current can still be
    blocked for drift - observed twice while shipping 5.14.0. This is the
    cross-check, and it uses the same rule as docs_drift.py: only the CHANGELOG
    clears drift, so an unrelated docs/ scratch file does not.

    Deliberately one-directional. It can only PREVENT a false block, never cause
    one. The cost is that a stale CHANGELOG edit left by an earlier session can
    mask this run's real drift; that is the cheaper failure than blocking a run
    that already did the work, which is how a gate teaches people to ignore it.
    """
    try:
        changed = core._git_changed_paths(root, since)
    except Exception:
        return False  # git unavailable -> no suppression, primary signal stands
    # Reuse docs_drift's rule: a non-docs sentinel plus the git paths has no drift
    # exactly when the CHANGELOG is among them.
    return not core._docs_drift(["__non_docs__", *changed])


def _latest_transcript_todos(transcript_path: str) -> list | None:
    """The `todos` array from the run's LAST TodoWrite call, or None.

    TodoWrite rewrites the WHOLE list every call, so the final call in the
    transcript is current state - no replay or merging needed. None means the
    transcript holds no readable TodoWrite call at all, which is what lets
    (i) and (k) tell "drained a list" apart from "never made one".

    Fail-open to None on everything: unreadable file, malformed JSON line,
    unexpected shape. A gate that cannot read the transcript must not block.
    """
    if not transcript_path:
        return None
    latest = None
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"TodoWrite"' not in line:
                    continue  # cheap prefilter; the JSON parse below is the real test
                try:
                    rec = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                content = ((rec.get("message") or {}).get("content")) or []
                if not isinstance(content, list):
                    continue
                for block in content:
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "tool_use"
                        and block.get("name") == "TodoWrite"
                    ):
                        todos = (block.get("input") or {}).get("todos")
                        if isinstance(todos, list):
                            latest = todos
    except (OSError, UnicodeDecodeError):
        return None
    return latest


def _open_todos(transcript_path: str) -> int:
    """Count non-`completed` items in the run's most recent TodoWrite call.

    TodoWrite always writes the WHOLE list, so the last call in the transcript is
    the current state - no replay or merging needed. Returns 0 when there is no
    todo list at all: condition (i) enforces DRAINING a list, not creating one.
    Creation is the skill's job (and the harness has its own reminder for it);
    a gate that demands a todo list for a two-line run is the busywork this
    plugin exists to avoid.

    Fail-open on everything: unreadable file, malformed JSON line, unexpected
    shape. A gate that cannot read the transcript must not block on it.
    """
    latest = _latest_transcript_todos(transcript_path)
    if not latest:
        return 0
    return sum(
        1
        for item in latest
        if isinstance(item, dict) and item.get("status") != "completed"
    )


def _board_open_todos(root: Path, session_id: str) -> int:
    """Open items for THIS SESSION on the durable todo board
    (.atlas/.run/todos.json), which todo_capture mirrors from TodoWrite and
    the orchestrator's CLI maintains when TodoWrite is absent. Manual items
    are a human's notes, not the orchestrator's plan, so they never count.

    Fail-open: any error counts as 0 open items.
    """
    try:
        import atlas_todo

        # the one open-work rule (atlas_todo.open_items): the gates rows and the todo helper's
        # `open` count read the same function
        return len(atlas_todo.open_items(core._load_board_strict(root), session_id))
    except Exception as exc:
        core._record_gate_fault("todo board", exc, session_id)  # recorded and shown, never silent
        return 0


def _open_work_count(transcript: str, root: Path, session: str) -> int:
    """The open-item count Stop reports in `(r) ... N open todo item(s)`; the gates rows
    (`Todos drained`) read this same function."""
    return (
        core._open_todos(transcript)
        or core._board_open_todos(root, session)
        or core._ledger_open_todos(transcript)
    )


def _open_work_words(transcript: str, root: Path, session: str, total: int) -> list:
    """What Stop names as open, in the board's own words (critique 19): a dispatch row is
    `1 open dispatch row`, a plan item `1 open todo item(s)`. The transcript todo list and the
    ledger only know plan items; the board splits its open rows by origin. Fail-open: any
    error names the whole count as todo items."""
    plain = [f"{total} open todo item(s)"]
    if core._open_todos(transcript):
        return plain
    try:
        import atlas_todo

        rows = atlas_todo.open_items(atlas_todo.load(str(root)), session)
    except Exception:
        return plain
    dispatch = sum(1 for i in rows if i.get("origin") == "dispatch")
    items = len(rows) - dispatch
    if not rows or len(rows) != total:
        return plain
    out = []
    if dispatch:
        out.append(f"{dispatch} open dispatch row{'' if dispatch == 1 else 's'}")
    if items:
        out.append(f"{items} open todo item(s)")
    return [" and ".join(out)]


_LEDGER_RE = None


def _ledger_counts(transcript_path: str) -> list:
    """[(n, m)] for every `LEDGER | n/m | ...` line the orchestrator itself wrote.

    Only assistant entries count. The Atlas output style quotes an example
    ledger (`LEDGER | 3/5 | now: wire the gate ...`), and Claude Code stores the
    style in the transcript as an attachment entry; read raw, that example
    reported 2 phantom open todos to (i) and a phantom plan to (k) in every
    session that ran with the style. A line that is not a JSON entry (a plain
    log) is still read as text. Fail-open: an unreadable file yields [].
    """
    global _LEDGER_RE
    if not transcript_path:
        return []
    import json
    import re

    if _LEDGER_RE is None:
        _LEDGER_RE = re.compile(r"LEDGER\s*\|\s*(\d+)\s*/\s*(\d+)")
    out = []
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "LEDGER |" not in line and "LEDGER|" not in line:
                    continue
                text = line
                try:
                    entry = json.loads(line)
                except ValueError:
                    entry = None
                if isinstance(entry, dict):
                    if entry.get("type") != "assistant":
                        continue
                    msg = entry.get("message")
                    content = msg.get("content") if isinstance(msg, dict) else None
                    if isinstance(content, str):
                        text = content
                    elif isinstance(content, list):
                        text = "\n".join(
                            str(b.get("text") or "")
                            for b in content
                            if isinstance(b, dict) and b.get("type") == "text"
                        )
                    # an assistant entry of another shape: read the raw line
                out.extend((int(a), int(b)) for a, b in _LEDGER_RE.findall(text))
    except (OSError, UnicodeDecodeError):
        return []
    return out


def _ledger_open_todos(transcript_path: str) -> int:
    """Open items from the last `LEDGER | n/m | ...` line the orchestrator wrote.

    Last-resort fallback for runs where TodoWrite is unavailable AND no board
    was written: the orchestrator's status-header ledger is the only record of
    remaining work. open = m - n, clamped at 0. Fail-open on everything.
    """
    counts = _ledger_counts(transcript_path)
    if not counts:
        return 0
    n, m = counts[-1]
    return max(0, m - n)


def _has_ledger_line(transcript_path: str) -> bool:
    """True when the orchestrator wrote a `LEDGER | n/m | ...` line.

    Presence, not arithmetic: a fully drained ledger (`5/5`) reports zero open
    items but still proves a plan existed, so (k) must not read it through
    _ledger_open_todos. An example quoted in a system or style entry is not a
    plan (see _ledger_counts).
    """
    return bool(_ledger_counts(transcript_path))


def _has_todo_plan(transcript_path: str, root: Path, session_id: str) -> bool:
    """(k) Did this run ever commit to a visible plan?

    True when ANY of the three plan surfaces carries at least one item: a
    transcript TodoWrite call, this session's own items on the durable board,
    or a LEDGER line. Manual items are a human's notes, not the orchestrator's
    plan, so they do not count here - same rule as (i).

    Fail-open True: when a surface cannot be read the gate must not invent a
    block. (k) fires only on positive proof that no plan was ever made.
    """
    if _latest_transcript_todos(transcript_path):
        return True
    try:
        import atlas_todo

        board = core._load_board_strict(root)
        for item in board.get("items", []):
            if (
                not item.get("archived")
                and item.get("origin") != "manual"
                and item.get("session_id") == session_id
            ):
                return True
    except Exception as exc:
        core._record_gate_fault("todo board", exc, session_id)
        return True  # board unreadable -> fail open, never block on our own error
    return core._has_ledger_line(transcript_path)


def _docs_name_violations(root: Path, session: str = "") -> list:
    """(l) [(path, reason)] for dated artifacts this run touched that are not
    date-first, via scripts/lint_docs_names.py.

    Run-scoped, not a whole-tree scan: blocking on names nobody is touching
    would wedge every run in a repo with pre-convention history. A file that was
    committed under this name before the session started is the project's own,
    whatever the run changed in it: links and readers know that name. One this
    run committed is still the run's. Fail-open to [] on any error -- a linter
    that cannot load must not stop a stop.
    """
    try:
        import lint_docs_names

        started = 0
        if session:
            import session_boot_core

            with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                with open(session_boot_core.snapshot_path(root, session), encoding="utf-8") as fh:
                    started = int(json.load(fh)["git"]["at"])
        changed = lint_docs_names.changed_paths(root)
        named_before = lint_docs_names.committed_paths(root, changed, started)
        return [v for v in lint_docs_names.violations(changed) if v[0] not in named_before]
    except Exception:
        return []


def _own_worktree(path: str, root: Path, own: set) -> bool:
    """A worktree this run created: a path in this session's team records, or one
    under `<root>/.claude/worktrees` (where isolation="worktree" dispatches land)."""
    real = os.path.realpath(path)
    if real in {os.path.realpath(p) for p in own}:
        return True
    return real.startswith(os.path.realpath(root / ".claude" / "worktrees") + os.sep)


def _leftover_worktrees(root: Path, own: set | None = None) -> list:
    """Extra git worktrees still on disk, excluding the main one.

    Only consulted when THIS RUN actually dispatched an isolated writer (the
    tripwire records that), so a user's own long-lived worktrees never trip the
    gate. A gate that fires on someone else's tree is exactly the false positive
    that trains people to stop reading gates. With `own` (the worktree paths of
    this session's team records) only trees this run created are listed
    (A-076 j); `None` keeps the unfiltered list.
    """
    import subprocess

    try:
        out = subprocess.check_output(
            ["git", "-C", str(root), "worktree", "list", "--porcelain"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).decode(errors="replace")
    except Exception:
        return []  # not a repo, no git, or command error -> nothing to report
    paths = [
        ln[len("worktree ") :].strip()
        for ln in out.splitlines()
        if ln.startswith("worktree ")
    ]
    paths = paths[1:]  # the first entry is always the main working tree
    if own is None:
        return paths
    return [p for p in paths if _own_worktree(p, root, own)]


def _session_worktree_paths(root: Path, session_id: str) -> set:
    """Worktree paths recorded by this session's team records; empty on any error."""
    try:
        return {
            p for rec in core._team_records(root, session_id) for p in rec.get("worktrees", ())
        }
    except Exception:  # noqa: BLE001 -- fail open: an unreadable record lists nothing
        return set()


def _run_used_worktrees(session_id: str) -> bool:
    """Did this run dispatch an agent with isolation="worktree"? Fail-open False."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        atlas_db.init(conn)
        return atlas_db.run_used_worktrees(conn, session_id)
    except Exception:
        return False
    finally:
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.close()
