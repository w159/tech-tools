"""Stop-gate contract switches, status header and phase checks, done-claim verification,
team and colony gates.

Split out of completion_gate_core.py with no behavior change. Names that live in
other gate modules are read through `core`, a late-bound proxy for
completion_gate_core, so a test that patches completion_gate_core reaches every caller.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from gate_core_ref import core


# Kill-switch env var names. The contract's `switches` is authoritative; these
# are the built-in fallbacks for an unreadable contract (which also disables
# (n)/(o), but (p) needs no contract data and must still be switchable).
_SWITCH_HEADER = "ATLAS_GATE_HEADER"


_SWITCH_PHASES = "ATLAS_GATE_PHASES"


_SWITCH_COLONY = "ATLAS_GATE_COLONY"


_SWITCH_DONE = "ATLAS_GATE_DONE"


_SWITCH_TEAM = "ATLAS_TEAM_GATE"


_SWITCH_WATCH = "ATLAS_GATE_WATCH"  # (w) running team unwatched


# Closing roles: every other dispatch is a working role (the same set
# dispatch_tripwire_core uses for its team deny).
CLOSING_ROLES = frozenset(
    {"planner", "verifier", "completeness-critic", "docs-curator", "docs-auditor"}
)


def _contract_doc() -> dict | None:
    """The parsed operating contract, or None when unreadable/malformed
    (fail-open: (n) and (o) then stand down)."""
    try:
        doc = json.loads(core._CONTRACT_PATH.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else None
    except (OSError, ValueError):
        return None


def _switch_off(name: str) -> bool:
    """True when the kill-switch env var `name` is explicitly off/0/false.
    Unset or empty leaves the condition enabled (ATLAS_GATE=off, handled in
    main(), disables every condition at once)."""
    return core.atlas_env.knob_off(name)


def _contract_marker(cond: str, session_id: str, root: Path | None = None) -> str:
    # `root` scopes the F8 delta-namespace markers ("seen-<letter>") to one
    # workspace: sessions are per-root, and test harnesses reuse session ids
    # across temp roots. The (o)/(p) one-shot letters keep the original
    # session-only keying -- their cross-process semantics must not change.
    # (n) re-blocks and has no one-shot marker, only its "seen-n" delta one.
    digest = ""
    if cond.startswith("seen-") and root is not None:
        digest = "-" + hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:8]
    return os.path.join(
        core.CONTRACT_GATE_MARKER_DIR,
        f"{cond}-{re.sub(r'[^A-Za-z0-9_.-]', '_', session_id)}{digest}",
    )


def _contract_block_used(cond: str, session_id: str, root: Path | None = None) -> bool:
    """True when condition `cond` already blocked once for this session.
    Fail-open to True on an unusable session id: with no way to remember a
    block, the condition must not fire (it could never be satisfied once)."""
    if not session_id:
        return True
    try:
        return os.path.exists(_contract_marker(cond, session_id, root))
    except OSError:
        return True


def _mark_contract_block(cond: str, session_id: str, root: Path | None = None) -> bool:
    """Record that `cond` has blocked for this session. O_EXCL, so two racing
    Stops cannot both claim the first block. Returns True when this call
    created the marker. Never raises: a marker that cannot be written means
    the condition may repeat, which is the lesser failure."""
    if not session_id:
        return False
    try:
        os.makedirs(core.CONTRACT_GATE_MARKER_DIR, exist_ok=True)
        os.close(
            os.open(
                _contract_marker(cond, session_id, root),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            )
        )
        return True
    except OSError:
        return False


def _repeat_letters(failed: list, session: str, root: Path | None = None) -> list:
    """F8: failing letters whose FULL clause already shipped this session.
    (o)/(p)/(s) are excluded: their own one-shot markers suppress any
    re-block, so they can never be repeats. (n) repeats as a short form
    that still carries the header template."""
    return [
        letter
        for letter in failed
        if letter not in ("o", "p", "s")
        and _contract_block_used("seen-" + letter, session, root)
    ]


def _payload_is_sidechain(data: dict) -> bool:
    """True for a subagent's Stop: SubagentStop-shaped payloads carry
    `agent_id`, and a converted subagent transcript lives under /subagents/
    (the same signal (m) uses)."""
    if data.get("agent_id"):
        return True
    return "/subagents/" in str(data.get("transcript_path") or "").replace("\\", "/")


_AWAIT_LETTERS = "hijq"  # letters the user's answer decides: docs, todos, worktrees, worker branches


def _yield_to_user(failed: list) -> list:
    """`failed` without the letters that wait on the user's answer, order kept."""
    return [x for x in failed if x not in _AWAIT_LETTERS]


def _reply_awaits_user(data: dict) -> bool:
    """True when a main-thread, non-done reply ends by asking the user something:
    the last non-empty line ends with `?`, or `DECISION NEEDED:` is in the last
    800 chars. Never raises."""
    try:
        text = data.get("last_assistant_message")
        if _payload_is_sidechain(data) or not isinstance(text, str) or not text.strip():
            return False
        m = core.parse_status_header(text)
        if m is not None and str(m.group(1)).strip().lower() == "done":
            return False
        last = next((ln for ln in reversed(text.split("\n")) if ln.strip()), "")
        return last.rstrip().endswith("?") or "DECISION NEEDED:" in text[-800:]
    except Exception:
        return False


def _switch_name(contract: dict | None, key: str, default: str) -> str:
    try:
        name = (contract or {})["switches"][key]
        return name if isinstance(name, str) and name else default
    except (KeyError, TypeError):
        return default


def _status_header_would_block(data: dict, contract: dict | None) -> bool:
    """(n) True when the session's FINAL REPLY does not start with the atlas
    status header. The text is `last_assistant_message` in the Stop payload
    (Claude Code supplies it; omp's stop bridge fills it from session_stop).
    Fails open (False) on: kill switch, unreadable contract, missing/empty
    text, or any error. A `stop_hook_active` continuation is checked like a
    fresh Stop; the loop cap ends an uncorrected chain."""
    try:
        if contract is None or _switch_off(
            _switch_name(contract, "header", _SWITCH_HEADER)
        ):
            return False
        text = data.get("last_assistant_message")
        if not isinstance(text, str):
            return False
        if not text.strip():
            return False
        return core.parse_status_header(text, contract) is None
    except Exception:
        return False


def _reply_is_blocked(data: dict) -> bool:
    """True when the main-thread reply's status header says `blocked` (phase word, or the blocked glyph).
    Never raises; False for a sidechain, a missing/non-string reply or a headerless one."""
    try:
        text = data.get("last_assistant_message")
        if _payload_is_sidechain(data) or not isinstance(text, str):
            return False
        m = core.parse_status_header(text)
        return bool(m) and m.group(1) == "blocked"
    except Exception:
        return False


def _run_paths_for(session: str, root: Path) -> list:
    """The files this run wrote, as `evaluate` computes them (events + shell-changed code)."""
    try:
        paths = core._run_written_paths(session, root)
        return paths + [p for p in core._shell_changed_code(root, session) if p not in paths]
    except Exception:
        return []


def _reply_lacks_header(data: dict) -> bool:
    """(n) on the reply text alone, for the place main() decides before
    evaluate(): the in-flight return. True when a non-sidechain reply would
    fail the header check. Fails open (False) exactly as
    `_status_header_would_block` does."""
    return not _payload_is_sidechain(data) and _status_header_would_block(
        data, _contract_doc()
    )


def _reply_has_header(data: dict) -> bool:
    """(n) proven satisfied: a main-thread reply whose first non-empty line
    matches the contract header pattern. The only evidence that may reset the
    (n) loop count. Everything `_reply_lacks_header` fails open on (missing,
    empty or non-string text, a sidechain, any error) is False here too: an
    allowed Stop is not a corrected one."""
    try:
        text = data.get("last_assistant_message")
        if _payload_is_sidechain(data) or not isinstance(text, str):
            return False
        return core.parse_status_header(text) is not None
    except Exception:
        return False


def _done_claim_reason(data: dict, root: Path, session: str) -> str:
    """(r) Block text when the reply's own header says `done` but a dispatched
    agent is still running or a todo is open; "" otherwise. The output style
    forbids `done` while either holds. Unlike (i) this does not need shipped
    code, and unlike the in-flight silence it fires on the claim itself.
    Fails open ("") on the kill switch, an unreadable contract, a sidechain,
    a non-string/headerless reply, or any error. A stop_hook_active
    continuation is checked like a fresh Stop (the loop cap ends a chain)."""
    try:
        contract = _contract_doc()
        if contract is None or _switch_off(
            _switch_name(contract, "doneClaim", _SWITCH_DONE)
        ):
            return ""
        if _payload_is_sidechain(data):
            return ""
        text = data.get("last_assistant_message")
        if not isinstance(text, str):
            return ""
        m = core.parse_status_header(text, contract)
        # Group 1 is the phase word, glyph-first or phase-first.
        if not m or m.group(1) != "done":
            return ""
        running = sum(
            1
            for t in data.get("background_tasks") or []
            if isinstance(t, dict)
            and str(t.get("type", "")).lower() in core._IN_FLIGHT_DISPATCH_TYPES
            and str(t.get("status", "")).lower() not in core._TERMINAL_TASK_STATUSES
        )
        transcript = str(data.get("transcript_path") or "")
        open_todos = core._open_work_count(transcript, root, session)
        if not running and not open_todos:
            return ""
        parts = []
        if running:
            parts.append(f"{running} running agent(s)")
        if open_todos:
            parts.extend(core._open_work_words(transcript, root, session, open_todos))
        return (
            "  (r) Done claimed too early: the reply header says `done` but there "
            f"are {' and '.join(parts)}. `done` is forbidden until nothing is "
            "running and nothing remains. -> Change the header phase to "
            "`verify`, `implement` or `blocked`, or wait for the agents and "
            "finish or close the todo items, then retry Stop."
        )
    except Exception:
        return ""


_SWITCH_DECISION_VERIFY = "ATLAS_DECISION_VERIFY"  # legacy alias of ATLAS_DONE_CLAIM


_SWITCH_DONE_CLAIM = "ATLAS_DONE_CLAIM"


_VERIFY_MIN_CHARS = 80


def _done_claim_mode() -> str:
    """auto | block | shadow | off. ATLAS_DONE_CLAIM wins; the legacy ATLAS_DECISION_VERIFY is an alias
    (off/0/false, shadow, block, auto); otherwise done_claim.DEFAULT_MODE."""
    import done_claim

    for name in (_SWITCH_DONE_CLAIM, _SWITCH_DECISION_VERIFY):
        value = os.environ.get(name, "").strip().lower()
        if value in {"off", "0", "false"}:
            return "off"
        if value in {"auto", "block", "shadow"}:
            return value
    return done_claim.DEFAULT_MODE


def _decision_verify_reason(data: dict, continuation: bool) -> str:
    """Block text (gate letter v) when the final reply claims the work is done or fixed AND shows no
    observed result (command output, a test count, a file:line, query rows) or quotes evidence this
    turn's tool results contradict; "" otherwise.

    The primary check is done_claim.py: deterministic, offline, no model. It reads the reply and, when
    transcript_path is readable, the tail of this turn's tool results. ATLAS_DONE_CLAIM=auto (the
    default) blocks only a claim this turn's tool results contradict (a transcript finding) and records
    a text-only claim as decision.verify.block-would; block blocks both kinds, shadow only records
    block-would, off disables. The local decision model
    (prompt_decision.verify_reply) is an optional second opinion in block mode: it can CLEAR a text-only
    block when it is confident the reply quotes an observed result, it never adds one, and a block that
    rests on a transcript finding is never cleared. It runs only on a fresh Stop (a stop_hook_active
    continuation always passes, so at most one block per turn and no loop); a short reply or a sidechain
    is skipped. Any error fails open. Counters: decision.verify.{block,block-would,pass,skip,cleared}."""
    try:
        mode = _done_claim_mode()
        if mode == "off":
            return ""
        text = data.get("last_assistant_message")
        if (
            continuation
            or _payload_is_sidechain(data)
            or not isinstance(text, str)
            or len(text.strip()) < _VERIFY_MIN_CHARS
        ):
            core._record_analytics("decision.verify.skip")
            return ""
        import done_claim

        path = data.get("transcript_path")
        tools = (
            done_claim.tools_from_transcript(path)
            if isinstance(path, str) and path
            else None
        )
        result = done_claim.analyze(text, tools)
        if result["label"] != "unsupported_done":
            core._record_analytics("decision.verify.pass")
            return ""
        blocking = done_claim.blocking_findings(result, mode)
        if mode == "shadow" or (mode == "auto" and not blocking):
            core._record_analytics("decision.verify.block-would")
            return ""
        if (
            not blocking
            and not core.atlas_env.knob_off("ATLAS_DECISION")
        ):
            import prompt_decision

            verdict = prompt_decision.verify_reply(text)
            if (
                verdict is not None
                and verdict[1] >= prompt_decision.VERIFY_CLEAR_OBSERVED_MIN
            ):
                core._record_analytics("decision.verify.cleared")
                return ""
        core._record_analytics("decision.verify.block")
        if blocking:
            return (
                "  (v) Done claim contradicted by this turn's tool results: "
                + "; ".join(blocking)
                + ". -> Quote this turn's real output (the command you ran and what it printed), "
                "or re-run the command and report what it actually shows; fix or drop the claim "
                "the output does not support. This check blocks once per turn."
            )
        why = "it claims the work is finished or fixed and quotes no observed result"
        return (
            f"  (v) Done claimed without evidence: {why}. -> Show the observed result in the final "
            "reply (the command you ran and its output, the test count, the file:line, or the query "
            "rows), or drop the done claim and say what is still unverified. This check blocks once "
            "per turn; if the claim is already backed, state the evidence and stop again."
        )
    except Exception:
        return ""


def _header_reason_part(contract: dict | None, short: bool = False) -> str:
    # Contract is the single source; literal only as the unreadable-contract fallback.
    template = (
        (contract or {}).get("headerTemplate") or "ATLAS | <glyph> <phase> | <state>"
    ).replace("<state>", "<one-line state>")
    if short:  # repeat block: rule name plus the template; SessionStart has the rest
        return (
            "  (n) still open.\n  -> Re-send the reply with `%s` as its first line." % template
        )
    return (
        "  (n) Status header missing from the first line of your final reply.\n"
        "  -> Re-send the reply with `%s` as its first line (phase: research, theory, test, "
        "validate, implement, verify, done or blocked)." % template
    )


def _item_phase(item: dict, phases) -> str | None:
    """The todo phase one board item carries: its `phase` field when that is a
    known phase id, else the `[<phase>] ` content prefix (Claude TodoWrite has
    no phase field). None when it carries neither."""
    phase = item.get("phase")
    if isinstance(phase, str) and phase in phases:
        return phase
    m = re.match(r"\[([^\]\s]{1,32})\]\s", str(item.get("content") or ""))
    if m and m.group(1) in phases:
        return m.group(1)
    return None


def _missing_required_phases(
    root: Path, session_id: str, contract: dict | None
) -> list:
    """(o) The `requiredTodoPhasesWhenCodeShipped` phases that none of this
    session's board items carry. Items of every status count; manual and
    archived items are not the orchestrator's plan. The caller only asks when
    this run shipped non-docs code. Fails open ([]) on a kill switch, an
    unreadable contract, or a missing/corrupt board file: an unreadable
    surface never manufactures a block."""
    try:
        if contract is None or _switch_off(
            _switch_name(contract, "phasedTodo", _SWITCH_PHASES)
        ):
            return []
        required = [str(p) for p in contract["requiredTodoPhasesWhenCodeShipped"]]
        known = [str(p) for p in contract["todoPhases"]]
        import atlas_todo

        board_file = atlas_todo.board_path(str(root))
        if not board_file.is_file():
            items: list = []  # no board at all: nothing carries a phase
        else:
            board = json.loads(board_file.read_text(encoding="utf-8"))
            items = board["items"]
            if not isinstance(items, list):
                return []
        covered = {
            _item_phase(item, known)
            for item in items
            if isinstance(item, dict)
            and not item.get("archived")
            and item.get("origin") != "manual"
            and item.get("session_id") == session_id
        }
        return [p for p in required if p not in covered]
    except Exception:
        return []


def _phases_reason_part(missing: list, contract: dict | None, session_id: str) -> str:
    prefix = str((contract or {}).get("itemPhasePrefix") or "[<phase>] ")
    return (
        f"  (o) No todo item carries the required phase(s): {', '.join(missing)}.\n"
        f"  -> Re-tag existing todo items in TodoWrite with the `{prefix}` content prefix, "
        f"for example `[{missing[0]}] <step>` (no copies, no ticking items you did not do)."
    )


# D11: read-only roles (agent definitions disallow Write/Edit). Working for the
# delegation mandate (`_is_working_role`) but neither counted nor blocked by (s),
# exactly as the dispatch-time team deny skips them. Mirrors
# dispatch_tripwire_core.READ_ONLY_ROLES; test_completion_gate asserts they match.
READ_ONLY_ROLES = frozenset({"explorer", "db-prober"})


def _role_name(agent_type) -> str:
    role = str(agent_type or "").strip()
    for prefix in ("atlas:", "atlas-"):
        if role.startswith(prefix):
            role = role[len(prefix) :]
            break
    return role


def _is_working_role(agent_type) -> bool:
    import atlas_loop

    role = _role_name(agent_type)
    if not role or role in CLOSING_ROLES:
        return False
    # loop mode calls ui-runtime-tester in-process like a tool; dispatch_tripwire mirrors this
    return atlas_loop.team_mode() or not atlas_loop.kept(role)


def _team_records(root, session_id: str, started: float | None = None) -> list:
    """This session's real colonies: [{"kind", "id", "channel", "members", "irc"}].

    Teams: `.atlas/.run/teams/*.json` and `archive/*.json` whose `lead` is this
    session's lead name or whose `source.session` is the session id. Crews:
    `.atlas/.run/crew/<run>/run.json` whose `lead_session` equals the session
    id. A crew with no or empty `lead_session` belongs to no session: a time
    window would credit the crew of another session in the same root. `started`
    is kept for call compatibility. Unreadable records are skipped; other errors raise."""
    import atlas_todo

    lead = atlas_todo.lead_name(session_id)
    run = Path(root) / ".atlas" / ".run"
    out = []
    teams = run / "teams"
    for rec_path in sorted([*teams.glob("*.json"), *teams.glob("archive/*.json")]):
        try:
            team = json.loads(rec_path.read_text(encoding="utf-8"))
            source = team.get("source") or {}
            if team.get("lead") != lead and (
                not session_id or source.get("session") != session_id
            ):
                continue
            out.append(
                {
                    "kind": "team",
                    "id": str(team.get("team_id") or rec_path.stem),
                    "channel": team.get("channel"),
                    "members": {m["name"] for m in team.get("members") or []},
                    "roles": {
                        m["name"]: m.get("role") for m in team.get("members") or []
                    },
                    "created": team.get("created"),
                    "irc": None,
                    "worktrees": {
                        str(w["path"])
                        for w in (team.get("worktrees") or {}).values()
                        if isinstance(w, dict) and w.get("path")
                    },
                }
            )
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    for meta_path in sorted((run / "crew").glob("*/run.json")):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            owner = str(meta.get("lead_session") or "").strip()
            if not owner or not session_id or owner != session_id:
                continue
            out.append(
                {
                    "kind": "crew",
                    "id": str(meta.get("run_id") or meta_path.parent.name),
                    "channel": None,
                    "members": {
                        w["name"] for w in (meta.get("plan") or {}).get("workers") or []
                    },
                    "roles": {
                        w["name"]: w.get("role") or "implementer"
                        for w in (meta.get("plan") or {}).get("workers") or []
                    },
                    "created": meta.get("started"),
                    "irc": meta_path.parent / "irc" / "log.jsonl",
                }
            )
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return out


def _colony_workers_dispatched(
    session_id: str, root=None, started: float | None = None
) -> int | None:
    """(p) How many colony workers THIS SESSION runs, or None when unknown.

    Members of this session's tmux team and crew records (`_team_records`),
    deduplicated by (record, name). In-process Agent/Task dispatches are not
    colony workers. None (fail-open) on any error."""
    try:
        recs = core._team_records(
            Path(root) if root is not None else Path.cwd(), session_id, started
        )
        return len({(r["kind"], r["id"], m) for r in recs for m in r["members"]})
    except Exception:
        return None


def _colony_channel_used(root: Path, session_id: str, started: float | None) -> bool:
    """(p) Did a colony member write on the channel during THIS RUN? Exactly
    these sources count, any one is enough:

      1. Board notes: a `<root>/.atlas/.run/board/*.jsonl` line (atlas_todo.note
         format) whose `channel` is a team record's channel, whose `owner` is a
         member of that record and not a lead (`is_lead_name`), with `ts` at or
         after the run start.
      2. Crew IRC: a `<crew run>/irc/log.jsonl` line whose `from` is a member of
         that crew and not a lead, inside the run window.

    A lead's own note, another lead's channel, a stranger's report and the
    lead's SendMessage traffic never count. When the run start is unknown the
    window is open-ended. Any read error returns True: an unreadable surface
    never manufactures a block."""
    try:
        since = started if started is not None else 0.0
        import atlas_todo

        recs = core._team_records(root, session_id, started)
        chans: dict = {}
        for r in recs:
            if r["channel"]:
                chans.setdefault(r["channel"], set()).update(r["members"])

        def _ok(owner, ts) -> bool:
            return not atlas_todo.is_lead_name(owner) and float(ts or "nan") >= since

        notes_dir = atlas_todo.notes_dir(str(root))
        if chans and notes_dir.is_dir():
            for path in sorted(notes_dir.glob("*" + atlas_todo.NOTE_FILE_SUFFIX)):
                try:
                    lines = path.read_text(encoding="utf-8").splitlines()
                except OSError:
                    continue
                for line in lines:
                    try:
                        rec = json.loads(line)
                        if (
                            isinstance(rec, dict)
                            and rec.get("owner") in chans.get(rec.get("channel"), ())
                            and _ok(rec.get("owner"), rec.get("ts"))
                        ):
                            return True
                    except (ValueError, TypeError):
                        continue
        for r in recs:
            if r["irc"] is None or not r["irc"].is_file():
                continue
            try:
                lines = r["irc"].read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    rec = json.loads(line)
                    if (
                        isinstance(rec, dict)
                        and rec.get("from") in r["members"]
                        and _ok(rec.get("from"), rec.get("ts"))
                    ):
                        return True
                except (ValueError, TypeError):
                    continue
        return False
    except Exception:
        return True


def _inprocess_working_dispatches(session_id: str) -> int | None:
    """(s) In-process working-role dispatches of THIS RUN (`dispatches` rows of
    any agent type, `_is_working_role`) minus read-only roles (D11,
    `READ_ONLY_ROLES`). None on any DB error or no run."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return None
        rows = conn.execute(
            "SELECT agent_type FROM dispatches WHERE run_id=?"
            # tmux seat rows carry the team id (`t<hex>`) in wave_id; Agent/Task rows are NULL or `w<n>`
            " AND (wave_id IS NULL OR wave_id LIKE 'w%')",
            (rid,),
        ).fetchall()
        return sum(
            1
            for (agent_type,) in rows
            if core._is_working_role(agent_type)
            and _role_name(agent_type) not in core.READ_ONLY_ROLES
        )
    except Exception:
        return None
    finally:
        if conn is not None:
            conn.close()


def _run_dispatch_count(session_id: str) -> int | None:
    """Every `dispatches` row of THIS RUN (any role): the block-loop progress signal. None on any DB error."""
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


def _is_worker_session() -> bool:
    """A tmux team worker (ATLAS_WORKER_NAME non-blank, the same rule as
    dispatch_tripwire_core._is_worker) or a crew worker (ATLAS_CREW_WORKER
    non-blank, set by atlas_crew.worker_env). (p) and (s) never apply to one."""
    try:
        import worker_inbox

        if worker_inbox.is_worker_env():
            return True
    except Exception:
        if (os.environ.get("ATLAS_WORKER_NAME") or "").strip():
            return True
    return bool((os.environ.get("ATLAS_CREW_WORKER") or "").strip())


def _tmux_available() -> bool:
    import atlas_env

    return atlas_env.find_tmux() is not None


def _team_gate(root, session_id: str, started: float | None) -> tuple:
    """(s) `(count, advisory)`: count is the in-process working-role dispatch
    count (read-only roles excluded, D11) when the backstop fires (2+, no team or crew record, tmux present,
    not yet blocked this session), else None. advisory is True when
    ATLAS_TEAM_GATE=off turns the block into an advisory. Fail-open."""
    try:
        if (
            not session_id
            or _is_worker_session()
            or _switch_off(_SWITCH_COLONY)
            or _contract_block_used("s", session_id, root)
        ):
            return None, False
        count = core._inprocess_working_dispatches(session_id)
        if count is None or count < 2 or not core._tmux_available():
            return None, False
        if core._team_records(root, session_id, started):
            return None, False
        return count, _switch_off(_SWITCH_TEAM)
    except Exception:
        return None, False


def _team_reason_part(count: int) -> str:
    mux = core.SCRIPTS_DIR / "atlas_mux.py"
    return (
        f"  (s) Team gate: this run made {count} in-process working-role dispatches "
        "(Agent/Task) and no tmux team or crew record exists for this session. Two or "
        "more workers run as a tmux team, not as in-process subagents. -> For the next "
        f'batch of work spawn a team: python3 "{mux}" spawn-team --class C --effort E '
        '--paths a,b --task "...", then retry Stop. (This check blocks once per '
        "session; ATLAS_TEAM_GATE=off makes it an advisory.)\n"
        f'     (s) try: python3 "{mux}" spawn-team --class C --effort E --paths a,b --task "..."'
    )


def _colony_reason_part(workers: int | None) -> str:
    count = workers if workers is not None else "two or more"
    return (
        f"  (p) Colony channel: this session's teams/crews hold {count} workers but the colony "
        "channel carried nothing from them -- no member board note under .atlas/.run/board/ "
        "and no member IRC line was recorded for the run. Workers that "
        "never report on the channel leave the lead synthesizing from nothing. "
        "-> Post one handoff note per worker: "
        f'`python3 "{core.SCRIPTS_DIR / "atlas_todo.py"}" note --owner <worker> --to lead "<summary>"`, '
        "then retry Stop. (This check blocks once per session.)\n"
        f'     (p) try: python3 "{core.SCRIPTS_DIR / "atlas_todo.py"}" note --owner <worker> '
        '--to lead "<worker summary>"'
    )
