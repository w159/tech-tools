#!/usr/bin/env python3
"""Shared Stop-hook loop guard.

A prior incident: memory_capture.py re-emitted the same additionalContext on
every Stop, roughly every 13 seconds, until it burned a user's usage limit.
The throttle that fixed that one hook was hand-rolled and did not help the
other four atlas Stop hooks, each of which had grown its own inconsistent
version (or none at all) of the same "do not repeat yourself forever" rule.
This module is the one place that invariant lives now:

  read_payload()  -- read stdin once, parse JSON, fail-open to {}.
  should_run()    -- stop_hook_active guard + per-hook throttle window +
                     session-wide circuit breaker.
  emit()          -- content-hash dedupe (per session, per hook) before
                     writing the additionalContext envelope to stdout.

State lives in one small JSON file per session under ~/.atlas/hookstate/, not
the atlas DB: five hooks fire concurrently on the same Stop event and
memory_capture already opens the DB read-only, so a second writer there is
the wrong home for this.

Fail-open by construction: every function returns a safe default (allow the
run, or "not yet emitted") on any error. A guard that can crash a hook or
wedge a session is worse than no guard at all.
"""

import contextlib
import json
import os
import sys
import time

# hashlib (~3 ms) and tempfile (~8 ms: shutil, random) are imported inside
# emit() and _save_state(): every hook imports this module, most calls never
# reach either function.

try:
    import fcntl
except ImportError:  # Windows has no fcntl
    fcntl = None

# Circuit breaker: a per-hook throttle only asks "have I spoken recently" --
# none of the five hooks can see the chain thrashing as a whole. If Stop
# fires more than STOP_BURST_LIMIT times within STOP_BURST_WINDOW seconds,
# every atlas Stop hook goes silent for the rest of the session. The real
# incident cycled every 13 seconds, so this must trip within the first
# minute or two of that cadence. The single forced continuation that answers
# a fresh Stop is not a burst event of its own (`_answers_fresh_stop`).
STOP_BURST_LIMIT = 5
STOP_BURST_WINDOW = 120  # seconds

# All five hooks fire off the same real Stop event. Collapse arrivals within
# this many seconds into a single recorded Stop event so the breaker counts
# actual Stop cycles, not how many hooks happen to be wired to Stop.
STOP_EVENT_DEDUP_SECONDS = 2

# Only a main-session Stop is a Stop cycle. ingest_session is also wired to
# SubagentStop, PreCompact and SessionEnd; counting those under the parent
# session_id tripped the breaker during ordinary crew work. A payload with no
# hook_event_name is treated as Stop (older harnesses, tests).
_NON_STOP_EVENTS = ("SubagentStop", "PreCompact", "SessionEnd")

STALE_SESSION_SECONDS = 7 * 86400  # prune session state files older than 7 days
MAX_EMITTED_HASHES = 50  # cap per-session emitted-message memory

# Bound on how long a Stop hook will wait for the per-session lock below --
# well under any hook timeout, so a stuck lock degrades to "fail open,
# unlocked" instead of wedging the caller.
LOCK_TIMEOUT_SECONDS = 1.0
LOCK_POLL_INTERVAL = 0.02


def _now():
    return time.time()


def _state_dir():
    override = os.environ.get("ATLAS_HOOKSTATE_DIR")
    if override:
        return override
    base = os.path.join(os.path.expanduser("~"), ".atlas", "hookstate")
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        base = "/tmp"  # noqa: S108 -- literal fallback; gettempdir() differs on macOS
    return base


def _safe_session_id(session_id):
    """A session_id becomes a filename -- strip anything but alnum/-/_ so a
    malformed id cannot escape hookstate/ or collide with a sibling file."""
    cleaned = "".join(c for c in session_id if c.isalnum() or c in "-_")
    return cleaned or "unknown"


def _state_path(session_id):
    return os.path.join(_state_dir(), _safe_session_id(session_id) + ".json")


def _lock_path(session_id):
    return os.path.join(_state_dir(), _safe_session_id(session_id) + ".lock")


@contextlib.contextmanager
def _locked(session_id):
    """Exclusive lock around a state file's read-modify-write, so two Stop
    hooks that fire in parallel (Claude Code runs all matching hooks for an
    event concurrently) cannot both read the same state, each append their
    own event, and overwrite each other's write -- the race the old comment
    on _record_stop_event used to accept.

    Bounded to LOCK_TIMEOUT_SECONDS of non-blocking attempts, not a blocking
    flock: fail-open is the rule here too. No fcntl (Windows) or a lock that
    never clears in time both fall through to today's unlocked behavior
    rather than stalling the hook.
    """
    if fcntl is None:
        yield
        return
    lock_file = None
    acquired = False
    try:
        os.makedirs(_state_dir(), exist_ok=True)
        lock_file = open(_lock_path(session_id), "a+")  # noqa: SIM115 -- held across the yield, closed in finally
        # time.monotonic(), not _now(): the lock timeout is wall-clock
        # bookkeeping, unrelated to the business-logic clock tests mock via
        # _now() -- consuming _now() here would desync those mocks.
        deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError:
                time.sleep(LOCK_POLL_INTERVAL)
    except Exception:
        lock_file = None
    try:
        yield
    finally:
        if lock_file is not None:
            if acquired:
                with contextlib.suppress(Exception):
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            with contextlib.suppress(Exception):
                lock_file.close()


def _load_state(session_id):
    try:
        with open(_state_path(session_id)) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_state(session_id, state):
    # best-effort: a lost update just costs one extra hook firing
    with contextlib.suppress(Exception):
        state_dir = _state_dir()
        os.makedirs(state_dir, exist_ok=True)
        path = _state_path(session_id)
        # Write-then-rename: os.replace is atomic on POSIX and Windows, so a
        # reader never observes a partially written state file even without
        # the lock (e.g. the fcntl-unavailable fallback path).
        import tempfile

        fd, tmp_path = tempfile.mkstemp(dir=state_dir, prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(state, f)
            os.replace(tmp_path, path)
        except Exception:
            with contextlib.suppress(Exception):
                os.remove(tmp_path)
            raise


def _prune_stale_sessions(now):
    """Delete session state files untouched for 7 days so hookstate/ cannot
    grow without bound on a long-lived machine. Takes `now` from the caller
    instead of calling _now() itself so it never consumes an extra tick from
    a test's mocked time source."""
    with contextlib.suppress(Exception):
        base = _state_dir()
        cutoff = now - STALE_SESSION_SECONDS
        for name in os.listdir(base):
            path = os.path.join(base, name)
            with contextlib.suppress(Exception):
                if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.remove(path)


def _record_stop_event(state, now):
    """Append a Stop-event timestamp, collapsing near-simultaneous arrivals
    from the several hooks that fire off one real Stop, then drop anything
    outside the burst window so the list cannot grow unbounded.

    Callers must hold `_locked(session_id)` across load-mutate-save: Claude
    Code runs every matching Stop hook for an event in parallel, so without
    that lock two concurrent processes can both read the same state, each
    append their own event, and the second save silently drops the first
    hook's write.
    """
    events = state.setdefault("stop_events", [])
    if not events or (now - events[-1]) >= STOP_EVENT_DEDUP_SECONDS:
        events.append(now)
    cutoff = now - STOP_BURST_WINDOW
    state["stop_events"] = [t for t in events if t >= cutoff]


def _is_stop_cycle(payload):
    return str(payload.get("hook_event_name") or "Stop") not in _NON_STOP_EVENTS


def _answers_fresh_stop(state, payload, now):
    """True for the one forced continuation (stop_hook_active) that answers a
    fresh Stop. A blocked Stop always produces exactly that continuation, and
    only the completion gate (recheck_continuation) acts on it, so it belongs
    to the Stop cycle already recorded: counting it made every blocked turn cost two burst events and
    three blocked turns disarm the gate. A continuation that follows another
    continuation with no fresh Stop between is a chain (the incident's shape)
    and returns False, so it is counted like a fresh Stop.

    Tracks the chain in state["continuation_at"] (time of the first
    continuation since the last fresh Stop); sibling hooks of that same
    continuation arrive within STOP_EVENT_DEDUP_SECONDS of it. Callers hold
    `_locked(session_id)`, as for `_record_stop_event`.
    """
    if not payload.get("stop_hook_active"):
        state.pop("continuation_at", None)
        return False
    first = state.setdefault("continuation_at", now)
    return (now - first) < STOP_EVENT_DEDUP_SECONDS


def team_gate_routes():
    """True when the team gate routes in-process working dispatches to a tmux team: tmux on PATH, outside
    omp and with ATLAS_TEAM_GATE on. One predicate for the tripwire (deny) and the route nudge (advice), so
    the nudge never names a dispatch the gate then denies."""
    import shutil

    if os.environ.get("ATLAS_TEAM_GATE", "on").strip().lower() == "off":
        return False
    if os.environ.get("ATLAS_HARNESS") == "omp" or os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp":
        return False
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import atlas_env

        return bool(atlas_env.find_tmux())
    except ImportError:
        return bool(shutil.which("tmux"))


def read_payload():
    """Read stdin once, parse JSON, fail-open to {} on any error."""
    try:
        raw = sys.stdin.read()
        return json.loads(raw, strict=False) if raw.strip() else {}
    except Exception:
        return {}


# Hooks that GATE (block the turn) rather than emit advice: a breaker bypass of
# one of these is a real enforcement hole, so every bypass is recorded, not
# just the first trip. The breaker still must trip (it is what ends an
# infinite Stop loop); the cap is STOP_BURST_LIMIT Stops per STOP_BURST_WINDOW.
GATE_HOOKS = ("completion_gate",)


def fault(hook, message, cwd=None):
    """Record a durable fail-open trace via atlas_faults. Never raises."""
    with contextlib.suppress(Exception):
        try:
            import atlas_faults
        except ImportError:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import atlas_faults
        exc = message if isinstance(message, BaseException) else ValueError(message)
        atlas_faults.record(hook, exc, cwd)


class BreakerBypass(Exception):
    """Marks a hook-faults row as a deliberate breaker bypass, not a crash."""


def _note_bypass(hook_name, session_id, first_trip, cwd=None):
    """Make a breaker bypass visible: stderr line plus a hook-faults row of
    type BreakerBypass (every bypassed gate, the first trip for other hooks).
    Never raises."""
    with contextlib.suppress(Exception):
        gate = hook_name in GATE_HOOKS
        if first_trip or gate:
            state = "tripped" if first_trip else "open"
            tail = (
                f"{hook_name} BYPASSED (gate not enforced this Stop)"
                if gate
                else "silencing all atlas Stop hooks until the burst window passes"
            )
            msg = (
                f"[atlas] hook_guard: circuit breaker {state} for session {session_id} -- "
                f"Stop fired more than {STOP_BURST_LIMIT} times within {STOP_BURST_WINDOW}s; {tail}"
            )
            sys.stderr.write(msg + "\n")
            fault(hook_name, BreakerBypass(msg), cwd)


_STR_FIELDS = (
    "session_id",
    "cwd",
    "transcript_path",
    "tool_name",
    "hook_event_name",
    "prompt",
    "last_assistant_message",
    "agent_type",
    "agent_id",
)


def _unsupported_harness():
    """Running under a harness atlas has no payload contract for (Copilot CLI, which loads
    Claude plugins from ~/.copilot/installed-plugins)."""
    return "COPILOT_PLUGIN_DATA" in os.environ or f"{os.sep}.copilot{os.sep}" in os.path.abspath(__file__)


def load_payload(hook_name, raw=None):
    """One payload policy for every hook: always returns a dict with typed
    fields, never raises.

      empty stdin          -> {} quietly (a harness that sends nothing)
      malformed / non-dict -> {} plus a fault row
      tool_input JSON text of an object -> parsed, quietly
      tool_input not dict  -> {} plus a fault row
      known string fields of another type -> "" plus a fault row
    No wrong-type fault row under an unsupported harness (_unsupported_harness).
    Callers then exit 0 as usual (fail-open); the fault row is the trace.
    """
    try:
        if raw is None:
            raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw, strict=False)
    except Exception as exc:
        fault(hook_name, f"unreadable payload: {type(exc).__name__}: {exc}")
        return {}
    if not isinstance(data, dict):
        fault(hook_name, f"payload is {type(data).__name__}, not an object")
        return {}
    bad = []
    if isinstance(data.get("tool_input"), str):
        with contextlib.suppress(Exception):
            parsed = json.loads(data["tool_input"], strict=False)
            if isinstance(parsed, dict):
                data["tool_input"] = parsed
    if "tool_input" in data and not isinstance(data["tool_input"], dict):
        if data["tool_input"] is not None:
            bad.append(f"tool_input={type(data['tool_input']).__name__}")
        data["tool_input"] = {}
    if "prompt" in data and data["prompt"] is None:
        data["prompt"] = ""  # an explicit null prompt is an empty prompt, not a fault
    for key in _STR_FIELDS:
        val = data.get(key)
        if val is not None and not isinstance(val, str):
            bad.append(f"{key}={type(val).__name__}")
            data[key] = ""
    if bad and not _unsupported_harness():
        fault(hook_name, "wrong-typed payload fields: " + ", ".join(bad))
    return _claude_shaped(data)


def _claude_shaped(data):
    """Codex apply_patch / spawn_agent / update_plan payloads in the Claude shape (one place:
    atlas_harness). Anything else, and any failure, returns `data` unchanged."""
    if data.get("tool_name") not in ("apply_patch", "spawn_agent", "update_plan"):
        return data
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import atlas_harness

        return atlas_harness.normalize_tool_payload(data)
    except Exception:  # noqa: BLE001 -- normalization is best effort
        return data


def run_hook(hook_name, main):
    """Run a hook main(); any uncaught crash becomes a fault row and exit 0."""
    try:
        return main()
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 -- fail-open is absolute
        fault(hook_name, exc)
        with contextlib.suppress(Exception):
            sys.stderr.write(f"[atlas] {hook_name} fail-open: {exc}\n")
        return 0


def should_run(payload, hook_name, window_seconds=None, kind="emit", recheck_continuation=False):
    """False if this Stop hook must not act right now: a continuation it (or
    a sibling hook) forced, its own throttle window, or the session circuit
    breaker (main-session Stops only; it clears after a quiet window). True otherwise -- and on any internal error, since fail-open is
    absolute here: a hook must never be blocked by a guard bug.

    `kind` distinguishes two hook shapes that stop_hook_active must treat
    differently:
      "emit"    -- nudge/auto_skill/completion_gate re-emit a message or a
                   block decision on every Stop. stop_hook_active exists
                   precisely to stop these from looping forever on Claude
                   Code's forced-continuation retry, so it silences them.
      "capture" -- ingest_session/memory_capture/chronicle_facet only write
                   observability data; replaying that on a retry is
                   idempotent, not a loop risk. Silencing them on every
                   blocked Stop is what starved atlas's own telemetry, so
                   stop_hook_active does NOT gate capture hooks.
    The circuit breaker and per-hook throttle window still apply to both
    kinds -- only the stop_hook_active short-circuit is kind-specific.
    Defaults to "emit" so any caller not yet updated keeps today's behavior.

    `recheck_continuation=True` is for a GATE that must re-check the Stop
    Claude Code sends after its own block: per the hooks docs, stop_hook_active
    is true on every Stop while the turn continues because of a stop hook, so
    silencing a gate there lets the model stop with nothing fixed. Such a
    caller owns its own consecutive-block cap (completion_gate's
    ATLAS_GATE_BLOCK_LOOP); the breaker and throttle still apply.
    """
    try:
        if payload.get("stop_hook_active") and kind != "capture" and not recheck_continuation:
            return False

        session_id = payload.get("session_id")
        if not session_id:
            return True  # nothing to scope state to -- allow rather than crash

        # The whole read-modify-write below must be one critical section:
        # Claude Code fires every matching Stop hook for an event in
        # parallel, so several processes reach this line at once.
        with _locked(session_id):
            state = _load_state(session_id)
            now = _now()
            # A tripped breaker is not forever: once a full window passes with
            # no Stop event, the burst is over and the gate enforces again.
            cutoff = now - STOP_BURST_WINDOW
            recent = [t for t in state.get("stop_events", []) if t >= cutoff]
            tripped_at = state.get("breaker_tripped_at")
            if state.get("breaker_tripped") and not isinstance(tripped_at, (int, float)):
                # A file written before breaker_tripped_at existed: adopt it now, so it clears after
                # one quiet window like any other trip instead of latching forever.
                tripped_at = state["breaker_tripped_at"] = now
            if (
                state.get("breaker_tripped")
                and isinstance(tripped_at, (int, float))
                and not recent
                and now - tripped_at >= STOP_BURST_WINDOW
            ):
                state.pop("breaker_tripped", None)
                state.pop("breaker_tripped_at", None)
            if not _is_stop_cycle(payload):
                state["stop_events"] = recent
            elif _answers_fresh_stop(state, payload, now):
                state.setdefault("stop_events", [])
            else:
                _record_stop_event(state, now)

            if (
                state.get("breaker_tripped")
                or len(state["stop_events"]) > STOP_BURST_LIMIT
            ):
                first_trip = not state.get("breaker_tripped")
                state["breaker_tripped"] = True
                state.setdefault("breaker_tripped_at", now)
                _save_state(session_id, state)
                _note_bypass(hook_name, session_id, first_trip, payload.get("cwd"))
                return False

            if window_seconds:
                last_run = state.get("last_run", {}).get(hook_name)
                if last_run is not None and (now - last_run) < window_seconds:
                    _save_state(session_id, state)
                    return False

            state.setdefault("last_run", {})[hook_name] = now
            _save_state(session_id, state)
        _prune_stale_sessions(now)
        return True
    except Exception:
        return True


def emit(payload, hook_name, message):
    """Write the advisory envelope, but only the first time this
    (session, hook, message) combination is seen this session. Returns True
    if it wrote, False if it was a repeat or writing failed -- fail-open means
    never raising into the caller, not necessarily always emitting.

    On Stop and SubagentStop, hookSpecificOutput.additionalContext continues the
    conversation (Claude Code hooks docs, "Stop decision control"), forcing an extra
    model turn to read an advisory. Those events get `systemMessage` instead, which
    shows the user the line without continuing the turn. Only decision "block" with
    a reason should ever force a Stop turn. Other events keep additionalContext."""
    try:
        session_id = payload.get("session_id")
        if session_id:
            import hashlib

            digest = hashlib.sha256(
                message.strip().encode("utf-8", "replace")
            ).hexdigest()[:16]
            key = hook_name + ":" + digest
            # Same race should_run() guards against: several Stop hooks (or
            # this hook re-entering via stop_hook_active) can call emit() in
            # parallel against the same session state file. should_run()
            # always releases its own _locked() before returning, so taking
            # the lock again here is sequential, not re-entrant.
            with _locked(session_id):
                state = _load_state(session_id)
                emitted = state.setdefault("emitted", [])
                if key in emitted:
                    return False
                emitted.append(key)
                state["emitted"] = emitted[-MAX_EMITTED_HASHES:]
                _save_state(session_id, state)
        event = payload.get("hook_event_name", "Stop")
        if event in ("Stop", "SubagentStop"):
            out = {"systemMessage": message}
        else:
            out = {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "additionalContext": message,
                }
            }
        sys.stdout.write(json.dumps(out))
        return True
    except Exception:
        return False
