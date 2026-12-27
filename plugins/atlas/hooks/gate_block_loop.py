"""Stop-gate repeat-block loop state: block cap, idle detection, concessions and block telemetry.

Split out of completion_gate_core.py with no behavior change. Names that live in
other gate modules are read through `core`, a late-bound proxy for
completion_gate_core, so a test that patches completion_gate_core reaches every caller.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
from pathlib import Path

from gate_core_ref import core


def _gate_block_snippet(failed: list) -> str:
    """`conditions: <letters> (<name>, <name>)` -- the leading
    `conditions: <letters>` is the stable machine-readable part (tests and
    dashboards key on it); the parenthesised names are the reason. Unknown
    letters are kept verbatim rather than dropped."""
    names = ", ".join(
        core._CONDITION_NAMES.get(letter, letter) or letter for letter in failed
    )
    return "conditions: " + ",".join(failed) + " (" + names + ")"


# Identical consecutive blocks tolerated per session. The gate re-blocks every
# Stop by design, but an unchanged condition set 4+ times in a row is a loop the
# model cannot escape (Stop bursts ~13s apart tripped the circuit breaker).
# Tunable via ATLAS_GATE_BLOCK_LOOP (integer, clamped to 1-7: the native
# Stop-hook block cap is 8, so the gate's own breaker must fire first).
BLOCK_LOOP_LIMIT = 3


def _block_loop_limit() -> int:
    """The effective loop cap: ATLAS_GATE_BLOCK_LOOP clamped to 1-7, else the
    BLOCK_LOOP_LIMIT default of 3 (read when the hook process loads its
    config). A non-integer or empty value falls back to the default; the clamp
    keeps the cap below Claude Code's native 8-consecutive-block Stop cap so
    the gate's breaker, not the double gate, allows the Stop. Never raises."""
    raw = os.environ.get("ATLAS_GATE_BLOCK_LOOP")
    if raw is None:
        return BLOCK_LOOP_LIMIT
    try:
        return max(1, min(7, int(raw.strip())))
    except ValueError:
        return BLOCK_LOOP_LIMIT


def _block_loop_reset(session_id: str, letter: str = "", keep: str = "") -> None:
    """Delete the `gate-loop-<session>` marker after a passing Stop so the cap
    counts consecutive blocks, not blocks across the whole session. With
    `letter`, only when the counted block named that letter and no other: a
    Stop that satisfies one condition without the others being evaluated must
    not restart their count. A signature such as `a,n` keeps accruing when
    only the header is fixed, or (a) would never reach the cap. With `keep`,
    a count whose letters include it is left alone. Never raises."""
    try:
        path = os.path.join(
            core.atlas_hook_guard._state_dir(),
            "gate-loop-" + re.sub(r"[^A-Za-z0-9_.-]", "_", session_id),
        )
        if not letter:
            _clear_concession(path)  # a passing Stop ends any concession (A-014)
            with contextlib.suppress(OSError):
                os.remove(path + ".r")  # the (r) count ends with the passing Stop
        if letter or keep:
            with open(path, encoding="utf-8") as fh:
                counted = fh.read().strip().rpartition(" ")[0].split(",")
            if letter and counted != [letter]:
                return
            if keep and keep in counted:
                return
        os.remove(path)
    except Exception:
        pass


def _note_loop_allowed(count: int, failed: list) -> None:
    """F4: the Stop the loop cap allows is stated, not silent. The model-facing
    statement was the FINAL block notice; this stderr line keeps the bypass
    observable in hook logs, and the queued `systemMessage` (printed by
    `_print_decision` or main()) tells the user the gate gave up: plain Stop
    stdout reaches only the debug log. Never raises."""
    with contextlib.suppress(Exception):
        snippet = _gate_block_snippet(failed)
        sys.stderr.write(
            "[atlas] completion-gate: allowed the Stop after "
            f"{count} identical blocks; still open: {snippet}\n"
        )
        msg = (
            f"[atlas] completion-gate gave up: it blocked {_block_loop_limit()} "
            "times in a row on the same open conditions and allowed this Stop "
            f"with them still open: {snippet}."
        )
        core._STOP["conceded"] = sorted({*core._STOP.get("conceded", []), *failed})
        prior = core._STOP.get("gave_up")
        core._STOP["gave_up"] = prior + " " + msg if prior else msg


def _print_decision(doc: dict) -> None:
    """Print the one JSON object this Stop answers with, carrying any queued
    gave-up notice as its `systemMessage` (one object: Claude Code parses the
    whole stdout). Never raises."""
    with contextlib.suppress(Exception):
        msg = core._STOP.pop("gave_up", None)
        if msg:
            prior = doc.get("systemMessage")
            doc = dict(doc, systemMessage=prior + " " + msg if prior else msg)
        print(json.dumps(doc))


def _clear_concession(path: str) -> None:
    """Drop the concession files (and `.prog`) beside the loop marker `path`. Never raises."""
    for suffix in (".conceded", ".conceded.n", ".prog"):
        with contextlib.suppress(OSError):
            os.remove(path + suffix)


def _conceded(path: str, failed: list, changed: int | None = None) -> bool:
    """True when every letter in `failed` was already allowed through by the loop cap this session.

    A concession lapses (A-014) once the run's changed-path count grows past what it
    was when the concession was written: new work is new evidence, so the gate
    speaks again."""
    if changed is not None:
        try:
            with open(path + ".conceded.n", encoding="utf-8") as fh:
                if changed > int(fh.read().strip()):
                    _clear_concession(path)
                    return False
        except (OSError, ValueError):
            pass
    try:
        with open(path + ".conceded", encoding="utf-8") as fh:
            letters = {x for line in fh for x in line.strip().split(",") if x}
    except OSError:
        return False
    return bool(failed) and set(failed) <= letters


def _block_loop_state(
    session_id: str,
    failed: list,
    continuation: bool = False,
    progress=None,
    concede: bool = False,
    changed: int | None = None,
    idle: bool = False,
) -> tuple[int, bool]:
    """Count the identical consecutive blocks and say when the cap is reached.

    Returns `(count, exhausted)`: `count` is how many times this exact `failed`
    letter set has blocked in a row for this session, `exhausted` True once
    that count exceeds BLOCK_LOOP_LIMIT -- the caller then ALLOWS the Stop.
    On a `continuation` (stop_hook_active: the model is answering a block in
    this same turn) a letter set that shares a letter with the last counted
    one also counts on, so a chain whose header comes and goes while (a)
    stays open still reaches the cap.
    State: `loop-<session>` marker holding `<letters> <count>`. Never raises;
    an unwritable marker means no cap, the lesser failure. The exhausted
    verdict is also recorded as one friction row (F4: the silent pass becomes
    a stated one).
    `progress` (the run's dispatch count) is the not-a-loop signal: when it
    changed since the previous block the model did real work in between (a
    wave of dispatches), so the count restarts at 1. A repeat with no new
    dispatch is the genuine loop and keeps counting; the native 8-block cap
    still backstops a model that dispatches on every Stop.
    `idle` (no tool call since the previous block, `_idle_since_last_block`)
    on a counted-on continuation ends the chain at once: a text-only reply
    changes nothing the gate checks, so two more identical blocks were pure
    waste (2026-12-09: 34 of 79 in-chain gaps). (n) and (r) are fixed by the
    reply text itself, so a set holding either keeps the normal cap."""
    count = 1
    path = None
    state_dir = None
    sig = ""
    try:
        sig = ",".join(failed)
        state_dir = core.atlas_hook_guard._state_dir()
        # session_id is sanitized into [A-Za-z0-9_.-] before the join; the
        # path derives from the hook state dir, never from model-controlled
        # input (pi-lens path-traversal flag here is deliberate).
        path = os.path.join(
            state_dir, "gate-loop-" + re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)
        )
    except Exception:
        state_dir = None
        path = None
    if path is not None and failed == ["r"]:
        # A done-claim block counts in its own marker so it never overwrites the
        # shared one: an (r) block between (n) blocks restarted the (n) count (R055).
        path += ".r"
    if concede and path is not None and _conceded(path, failed, changed):
        # These letters already ran the full cap once this session and the lead did not clear them:
        # re-blocking every later turn three more times only taxes unrelated work (live 2026-11-25:
        # 440e15dc paid hiq x3 on each of 8 turns, 729d1015 bg x3 on each of 4).
        return _block_loop_limit() + 2, True
    if path is not None and state_dir is not None:
        last_sig = None
        try:
            with open(path, encoding="utf-8") as fh:
                last_sig, _, n = fh.read().strip().rpartition(" ")
            if last_sig == sig or (
                continuation and set(last_sig.split(",")) & set(failed)
            ):
                count = int(n) + 1
        except (OSError, ValueError):
            count = 1
        if progress is not None:
            try:
                with open(path + ".prog", encoding="utf-8") as fh:
                    # Inside one block chain an identical letter set keeps counting
                    # through dispatches; only a fresh turn or a new set restarts.
                    if int(fh.read().strip()) != progress and not (
                        continuation and last_sig == sig
                    ):
                        count = 1
            except (OSError, ValueError):
                pass
        try:
            os.makedirs(state_dir, exist_ok=True)
            if progress is not None:
                with open(path + ".prog", "w", encoding="utf-8") as fh:
                    fh.write(str(progress))
            if idle and continuation and count > 1 and not set(failed) & {"n", "r"}:
                count = max(count, _block_loop_limit() + 1)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"{sig} {count}")
        except OSError:
            # An unwritable marker means no cap: the lesser failure (same as
            # the original _block_loop_exhausted behavior -- no exhaustion, no
            # friction row).
            return count, False
    if count <= _block_loop_limit():
        return count, False
    if concede and path is not None:
        with contextlib.suppress(OSError):
            with open(path + ".conceded", "a", encoding="utf-8") as fh:
                fh.write(sig + "\n")
            if changed is not None:
                with open(path + ".conceded.n", "w", encoding="utf-8") as fh:
                    fh.write(str(changed))
    if count > _block_loop_limit() + 1:
        return count, True  # already recorded at first exhaustion; repeats are one loop
    conn = None
    try:
        with contextlib.suppress(Exception):
            import atlas_db

            conn = atlas_db.connect()
            atlas_db.record_friction(
                conn,
                session_id,
                "gate_block_loop",
                weight=float(count),
                snippet=f"allowed Stop after {count - 1} identical blocks: {_gate_block_snippet(failed)}",
                gate_letter=sig,
            )
    finally:
        if conn is not None:
            conn.close()
    return count, True


_IDLE_SCAN_BYTES = 2_000_000  # the tail holding the last block; a longer gap is not an idle repeat


def _idle_since_last_block(transcript_path: str) -> bool:
    """True when the main thread made no tool call since the last Stop-hook block in the transcript.
    False with no block found, on any read error, or for an unreadable path: the normal cap then applies."""
    try:
        with open(transcript_path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - _IDLE_SCAN_BYTES))
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
    except (OSError, TypeError, ValueError):
        return False
    for line in reversed(lines):
        if '"tool_use"' not in line and "Stop hook feedback" not in line:
            continue  # cheap pre-filter; request blobs and other record types are parsed below
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict) or rec.get("isSidechain"):
            continue
        content = (rec.get("message") or {}).get("content")
        if rec.get("type") == "assistant" and isinstance(content, list):
            if any(isinstance(b, dict) and b.get("type") == "tool_use" for b in content):
                return False
        elif rec.get("type") == "user" and isinstance(content, str):
            if content.startswith("Stop hook feedback"):
                return True
    return False


def _idle_repeat(data: dict, continuation: bool) -> bool:
    """A continuation Stop whose reply made no tool call since the block it answers. Main thread only."""
    if not continuation or core._payload_is_sidechain(data):
        return False
    return _idle_since_last_block(str(data.get("transcript_path") or ""))


def _block_loop_exhausted(session_id: str, failed: list) -> bool:
    """True once the same `failed` letters blocked BLOCK_LOOP_LIMIT times in a
    row for this session: the caller then ALLOWS the Stop. See
    `_block_loop_state` for the counting itself."""
    return _block_loop_state(session_id, failed)[1]


def _block_loop_notice(count: int, failed: list) -> str | None:
    """F4: the LAST block before the cap says so in the reason the model
    reads, so a run cannot slide into an allowed Stop with open gate items
    and nothing having said it. None while the cap is not imminent."""
    limit = _block_loop_limit()
    if count < limit:
        return None
    return (
        f"  [atlas] FINAL block: this is identical block {count} of {limit}; the "
        "next identical Stop will be ALLOWED with these conditions still open: "
        f"{_gate_block_snippet(failed)}."
    )


def _record_gate_block(session_id: str, failed: list) -> None:
    """Persist one friction_events row per block decision, so a gate block is a
    measurable event (facets.gate_block_count) and not just a line of stdout the
    session throws away. Fail-open: observability never blocks the Stop path."""
    if not session_id or not failed:
        return
    conn = None
    try:
        with contextlib.suppress(Exception):
            import atlas_db

            conn = atlas_db.connect()
            atlas_db.record_friction(
                conn,
                session_id,
                "gate_block",
                weight=float(len(failed)),
                snippet=_gate_block_snippet(failed),
                gate_letter=",".join(failed),
            )
    finally:
        if conn is not None:
            conn.close()


def _session_is_orchestrating(session_id: str) -> bool:
    """True only when this session has a run flagged orchestrating. Fail-open to
    False: if the DB is unreadable we do NOT gate (never block on uncertainty)."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        return atlas_db.is_orchestrating(conn, session_id)
    except Exception:
        return False
    finally:
        if conn is not None:
            conn.close()


def _git_fallback_paths(root, session_id: str) -> list:
    # git changed paths minus files already dirty at SessionStart and unchanged since (dirty snapshot).
    # No or corrupt snapshot: every git path.
    if root is None:
        return []
    paths = core._git_changed_paths(root)
    try:
        import session_boot_core as session_boot

        with open(session_boot.snapshot_path(root, session_id), encoding="utf-8") as fh:
            before = json.load(fh)["paths"]
        now = session_boot.dirty_map(root)
        if not isinstance(before, dict) or now is None:
            return paths
    except Exception:
        return paths
    return [p for p in paths if p not in before or before[p] != now.get(p)]


def _run_written_paths(session_id: str, root: Path | None = None) -> list:
    """(a)/(b)/(f)/(g) shared signal: file paths THIS RUN's own activity wrote,
    via atlas_db.run_changed_paths for the current-or-latest run.

    Two distinct misses, handled differently on purpose:
      * The run logged tool activity and none of it wrote a file -> trust it.
        "This run touched nothing" is real data, and a dirty tree left by an
        earlier session must never block a run that shipped nothing.
      * The run logged NO tool activity at all (no run row, or a run row with
        zero events and zero tool_calls) -> the telemetry never landed, so
        there is nothing to trust. Fall back to the git working tree.
        Otherwise a session whose telemetry failed gets a gate enforcing only
        "the docs files exist", and unverified code ships through the hole.

    Fail-open to [] on any atlas_db import/DB error, same contract as
    _unpaired_implementer_dispatches."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return _git_fallback_paths(root, session_id)
        paths = atlas_db.run_changed_paths(conn, rid)
        if not paths and not core._run_has_telemetry(conn, rid, session_id):
            return _git_fallback_paths(root, session_id)
        return paths
    except Exception:
        return []
    finally:
        if conn is not None:
            conn.close()
