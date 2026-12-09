#!/usr/bin/env python3
"""Stop hook -- the atlas "Definition of done" gate (opt-in).

The atlas-orchestrate skill's hardest rule is that a change is not *done* until observed
behavior is captured AND an independent agent has verified it. Prose alone does not
enforce this (the orchestrator rationalizes "I'll mark it unverified and move on").
This hook is the machine backstop.

It is **scoped**: it only engages when the working directory (or a detected project
root above it) holds a `docs/` directory -- the project-documentation single source
of truth that atlas-setup scaffolds. Atlas-internal state (evidence, run
findings) lives under `.atlas/` directly, never under a `.atlas/docs/` layer. In any
session with no `docs/` it is a silent no-op, so it is safe to leave installed.

The gate also stays silent whenever the Stop payload's `background_tasks`
still lists an in-flight subagent, workflow, or teammate dispatch (see
`_has_in_flight_dispatch`): a turn is not a completion claim while dispatched
work is still running, so the gate does not fire once per wave-Stop. A
long-running `shell` or `monitor` task does not suppress it, except that
it lets a Stop through when open todos (i) are the only failing letter and the
reply is no done claim (`_has_running_background_job`). Two conditions
are about the reply itself and are checked even then: (n) and (r).

Twenty conditions, (a) through (s) and (v), must ALL hold before the gate passes. A
failing one blocks the Stop: (o), (p) and (s) once per session, every other one,
(n) included, on each Stop up to the loop cap. (q), unmerged worker branches, is documented on
`_unmerged_worker_branches`; the rest are listed here:
  (a) At least one file exists under `.atlas/evidence/` with an mtime at or
      after THIS RUN's start (via `_run_started_at`). Scoped like (f)/(g):
      only checked when THIS RUN shipped non-docs code (_nondocs_changed on
      the run-write signal). A run that shipped no code has no evidence to
      capture, so (a) is skipped rather than manufacturing busywork. When the
      run's start time cannot be determined, falls back to "any file exists"
      (fail-open) -- an evidence file left over from an earlier session must
      never satisfy this run's gate when the timestamp IS available.
  (b) `.atlas/.run/findings.json` exists and contains at least one entry with
      status "verified" whose `verified_at` stamp is at or after THIS RUN's
      start. Same scoping and same "any entry" fallback as (a): a `verified`
      row stamped during an earlier session must not satisfy today's gate.
      The row must also be independent of the claimant, and a CLI string is
      not proof: `verified_by` (free text) never counts alone. Credit needs a
      record this session's hooks or mux wrote -- an atlas:verifier or
      completeness-critic `dispatches` row of this run whose ts is at or
      before the stamp, or a team/crew member record of this session whose
      name is the row's `stamped_by` (ATLAS_WORKER_NAME) with a verifier role
      -- or the row's `reproduction`/`evidence` names a test-runner command
      that ran and passed in this session's transcript, matched by exact
      normalized equality (whitespace collapsed, leading `cd X &&`, `env`
      and `K=V` prefixes dropped; never a substring). Unreadable records
      fail open with a stderr line saying why.
  (c) `docs/CHANGELOG.md` is not present-but-empty (docs-current backstop). A
      missing file is only a stderr advisory since audit fix G4 (a project that
      never had the file is not blocked); a present, empty file blocks.
  (d) `docs/ROADMAP.md` is not present-but-empty (missing: advisory only).
  (e) `README.md` at the project root is not present-but-empty (missing:
      advisory only).
  (f) No docs drift: if THIS RUN's own activity (atlas_db events + tool_calls,
      not the whole working tree) wrote non-docs files, docs/CHANGELOG.md
      changed too (any other docs/ path does not clear it, matching
      docs_drift.py) -- this is the deterministic trigger that forces an
      atlas:docs-curator dispatch before "done". If this run wrote zero
      non-docs files, (f) is skipped -- a dirty tree left by an earlier
      session is not this run's problem to fix.
  (g) Law 5 -- verification coverage: if non-docs code changed this run, block
      when implementer dispatches outnumber the independent checks that covered
      them. Two things count and they are interchangeable: an atlas:verifier
      dispatch, or a `verified` findings.json entry stamped DURING this run (a
      deterministic test result recorded via scripts/atlas_finding.py) -- but a
      stamped entry only earns credit when the run actually executed a
      test-runner command (pytest, vitest, cargo test, ...). A stamp with no
      executed test behind it is self-attestation, and self-stamping is how
      coverage collapsed to zero while the gate stayed green.
      ATLAS_MODE=solo relaxes this further: one executed test command pairs
      one implementer with no stamped entry required. Never a blanket
      exemption -- no executed test, no credit.
      The formula is max(0, unpaired_implementer_dispatches - _test_verified_this_run).
      Requiring a verifier *dispatch* specifically is what made every task,
      however small, cost two subagents; a test run is the better evidence and
      now satisfies the same gate.
  (h) ROADMAP reconciliation: if docs/ROADMAP.md contains items with status
      "done" that should have been moved to CHANGELOG, block. A "done" item
      in ROADMAP is a defect -- it belongs in CHANGELOG with a date and
      evidence citation.
  (i) Todo drain: if this run shipped code and the most recent plan still
      holds non-"completed" items, block. TodoWrite writes the whole list
      every time, so the last call is current state. (i) enforces DRAINING a
      list; (k) is what enforces having one.
  (j) Worktree close-out: if this run dispatched an agent with
      isolation="worktree" (recorded by dispatch_tripwire) and `git worktree
      list` still shows trees beyond the main one, block. Scoped to this run's
      own dispatches so a user's long-lived worktrees never trip it.
  (k) Plan mandate: if this run shipped code and NO plan surface ever carried
      a single item -- no transcript TodoWrite call, no non-manual item for
      this session on the durable board, no LEDGER line -- block. (i) alone
      let a run that never planned anything pass trivially, since an absent
      list has zero open items; that gap is why orchestration ran with no
      todo state at all. Scoped to code-shipping runs and fail-open: a gate
      that demands a plan for a two-line answer is the busywork this plugin
      exists to avoid, and an unreadable surface never manufactures a block.
  (l) Docs naming: every dated record this run touched (plan, spec, lesson,
      decision, audit, finding, evidence dir) must be named
      `<YYYY-MM-DD>_<slug>` so a plain listing sorts chronologically. A
      trailing date or a leading sequence number sorts by subject instead,
      which is what made an existing plan set unreadable. Run-scoped via git
      and fail-open: historical names nobody touched never block, or the gate
      would wedge every run on frozen audit hubs that predate the convention.
  (m) Delegation mandate: THIS RUN's main-thread non-docs code writes require
      at least one Task/Agent dispatch. Checked even when orchestration was
      never armed; sidechains are exempt. DB and current-turn transcript
      evidence are combined, and internal errors fail open.
      ATLAS_MODE=solo acknowledges direct main-thread changes to at most 5
      non-docs source files instead of demanding a dispatch; verification
      evidence for the shipped work still applies.
  (n) Status header: for an orchestrating, non-sidechain session, the final
      reply (`last_assistant_message` in the Stop payload; omp's stop bridge
      fills it from session_stop) must start, on its first non-empty line, with
      the header matching `headerFirstLinePattern` in
      contracts/operating-contract.json (`ATLAS | <glyph> <phase> | <state>`).
      Re-blocks every header-less Stop (subject to the loop cap below), not
      just the first, and like (r) is checked BEFORE the in-flight silence.
      A stop_hook_active continuation is checked like a fresh Stop; only a
      pass whose first line matches the header resets a loop count that
      names (n), so the cap only counts header-less Stops nobody corrected
      and a mixed count such as `a,n` still reaches it. Kill switch
      ATLAS_GATE_HEADER=off. Fails open on missing/empty text.
  (o) Phased todo: when THIS RUN shipped non-docs code, this session's board
      items (every status, non-manual) must cover each phase in the contract's
      `requiredTodoPhasesWhenCodeShipped`. An item's phase is its `phase`
      field, else a `[<phase>] ` content prefix. Kill switch
      ATLAS_GATE_PHASES=off. Fails open on a missing contract or an
      unreadable board.
  (p) Colony channel: when THIS SESSION's real colonies (tmux team records
      under .atlas/.run/teams/, live and archived, plus crew runs under
      .atlas/.run/crew/) hold two or more members, the channel must show use:
      a board note on a team's channel or a crew IRC line, written by one of
      those members (never a lead), inside the run window -- the exact sources
      are listed in `_colony_channel_used`. In-process dispatches are not
      colony workers. Kill switch ATLAS_GATE_COLONY=off. Fails open on any
      read error.
  (s) Team gate: when THIS RUN made two or more in-process working-role
      dispatches (`dispatches` rows of any agent type whose role, after an
      `atlas:`/`atlas-` prefix, is not planner, verifier, completeness-critic,
      docs-curator or docs-auditor, and not a read-only role: explorer or
      db-prober, decision D11, matching the dispatch-time team deny) and no team or crew record exists for the
      session, block once and name the count and the spawn-team command.
      Skipped when tmux is missing; ATLAS_TEAM_GATE=off turns the block into
      a stderr advisory; ATLAS_GATE_COLONY=off skips it. Fails open.
      (p) and (s) never apply to a tmux team or crew WORKER session
      (ATLAS_WORKER_NAME or ATLAS_CREW_WORKER set; see `_is_worker_session`):
      a worker is a leaf and its lead owns the colony.
  (r) Done claim: when the final reply's header phase is `done` and a
      dispatched subagent/workflow/teammate is still running (see
      `_has_in_flight_dispatch`) or any known todo surface (TodoWrite,
      board, LEDGER) has open items, block. Checked BEFORE the in-flight
      silence and independent of shipped code; a header with any other phase
      keeps the old behavior. Re-blocks each Stop (subject to the loop cap).
      Kill switch ATLAS_GATE_DONE=off. Skips sidechains, and fails open on
      an unreadable contract or any error.
  (v) Done-claim check (`_decision_verify_reason`, engine `done_claim.py`): the
      final reply claims the work is done or fixed with no observed result,
      or quotes evidence this turn's tool results contradict. Mode via
      ATLAS_DONE_CLAIM=auto|block|shadow|off (legacy alias
      ATLAS_DECISION_VERIFY). auto, the default, blocks only on transcript
      findings (a contradicted claim); a text-only unsupported claim is
      recorded as decision.verify.block-would (shadow) and does not block.
      block blocks both kinds, shadow only records, off disables. Fresh
      Stops only (a stop_hook_active continuation passes), sidechains and
      short replies are skipped, and any error fails open.
  (w) Running team unwatched: a tmux team of this session still has a running
      member and no live `atlas_mux wait` process (`_unwatched_teams`). A
      member's exit wakes no one, so the Stop is blocked until a Monitor on
      `atlas_mux.py wait --team <T>` runs. Checked in the in-flight branch,
      same loop cap. Kill switch ATLAS_GATE_WATCH=off; fails open on any error.

(o) and (p) ask the model to repair presentation, not to produce work, so
each blocks AT MOST ONCE per session: an O_EXCL marker `<cond>-<session>` under
CONTRACT_GATE_MARKER_DIR (tmp dir `atlas-contract-gate`, overridable with
ATLAS_CONTRACT_GATE_DIR) records the block, and a marked condition counts as
satisfied. They are evaluated only for orchestrating sessions, never for a
sidechain, and not while a dispatch is in flight. Conditions (a)-(n) re-block
on every Stop until they hold, including the stop_hook_active continuation
Claude Code sends after a block in the same turn. So a stuck run cannot
wedge, the loop cap allows the Stop after BLOCK_LOOP_LIMIT identical
consecutive blocks (default 3; tunable with ATLAS_GATE_BLOCK_LOOP, clamped to
1-7 -- the native Stop-hook block cap is 8, so this breaker must fire first;
within a continuation chain a letter set that overlaps the last one counts
on), records one gate_block_loop friction row and tells the user in a
systemMessage that it gave up.

(a), (b), (f), and (g) all share one signal: whether THIS RUN shipped
non-docs code (_nondocs_changed on the run-write signal from atlas_db). A
run that shipped no code -- a question answered, a read-only audit --
has nothing for those four conditions to check, so they are skipped
rather than blocking on manufactured busywork or narrating a pass.

If any condition is missing the hook blocks and names exactly which condition
failed and which specialist closes it. On a pass, the gate is silent: it
never emits additionalContext or any other output that could prompt another
turn -- only a block speaks.

Fail-open by construction: any error, missing dir, or unparseable input lets the
stop proceed. Disable entirely with ATLAS_GATE=off. Opt-out (on by default when
a docs/ tree is present and wired in hooks.json on Stop; set ATLAS_GATE=off to
disable).

Stdlib only.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import atlas_env  # noqa: E402
import atlas_hook_guard  # noqa: E402
from atlas_db import is_uri_path  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from docs_drift import docs_drift as _docs_drift  # noqa: E402
from docs_drift import find_root as _find_root  # noqa: E402
from docs_drift import git_changed_paths as _git_changed_paths  # noqa: E402
import gate_rerun  # noqa: E402


def _record_analytics(key):
    """Anonymous usage counter gate.<letter>.block (validated). Imported on use, so a Stop that records
    nothing never pays for the client; a missing or broken module never changes gate behavior."""
    try:
        import atlas_analytics

        atlas_analytics.record(key)
    except Exception:  # noqa: BLE001, S110 -- telemetry never changes a verdict
        pass


def _record_pass():
    """gate.pass: this Stop was evaluated and allowed with every applicable condition met."""
    try:
        import atlas_analytics_hot

        atlas_analytics_hot.record(["gate.pass"])
    except Exception:  # noqa: BLE001, S110 -- telemetry never changes a verdict
        pass


# Block texts are read by the model and pasted into a shell it runs itself,
# where $CLAUDE_PLUGIN_ROOT is NOT set (Claude Code expands it only for the hook
# command line), so scripts are named by an absolute path fixed here. It is
# spelled as CLAUDE_PLUGIN_ROOT spells it (else abspath), NOT symlink-resolved:
# the plugin cache is often a symlink and its realpath reads as another plugin.
def _user_facing_scripts_dir() -> Path:
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "").strip()
    if root:
        return Path(root) / "scripts"
    # Python resolves the symlinks of a script's own dir for sys.path[0], so this
    # module's __file__ is already the target; the entry script's __file__ (as
    # invoked) is the only place the spelled path survives.
    main = getattr(sys.modules.get("__main__"), "__file__", None) or ""
    here = os.path.abspath(main) if main else ""
    if not here or not os.path.isfile(
        os.path.join(os.path.dirname(here), "completion_gate_core.py")
    ):
        here = os.path.abspath(__file__)
    return Path(here).parents[1] / "scripts"


SCRIPTS_DIR = _user_facing_scripts_dir()


def _check_evidence(root: Path, started: float | None = None) -> bool:
    """(a) At least one file under .atlas/evidence/ produced during THIS RUN.

    When `started` (this run's start epoch, from `_run_started_at`) is known, a
    file only counts if its mtime is at or after it -- evidence left over from
    an earlier session must not satisfy today's gate; that gap is what made (a)
    spoofable by any stale file already on disk. When `started` is None (run
    timing unavailable), falls back to "any file exists": fail-open by design,
    since the gate must never block on its own inability to prove staleness.
    """
    evidence = root / ".atlas" / "evidence"
    try:
        if not evidence.is_dir():
            return False
        # Recursive: evidence is often written under per-run subdirectories
        # (evidence/run-1/proof.txt); a one-level scan missed those.
        if started is None:
            return any(p.is_file() for p in evidence.rglob("*"))
        return any(
            p.is_file() and p.stat().st_mtime >= started for p in evidence.rglob("*")
        )
    except OSError:
        return True  # can't read -> fail open  # can't read -> fail open


from atlas_lazyre import lre  # noqa: E402

_FINDINGS_WHY = {
    "text": ""
}  # why (b) rejected a verified row this Stop; read by the (b) block text
_EVIDENCE_TEST_RE = lre(
    r"(?:^|[\s;&|(])(?:python3?\s+-m\s+)?(?:pytest|py\.test|unittest|vitest|bun\s+test|go\s+test|"
    r"cargo\s+test|npm\s+(?:run\s+)?test|yarn\s+test)\b"
    r"|(?:^|[\s;&|(])(?:\S*/)?python(?:3(?:\.\d+)?)?\s+(?:-[A-Za-z]+\s+)*(?:\S*/)?test_\w+\.py\b",
    re.I,
)
_NOT_INDEPENDENT = {"", "?", "lead"}


def _norm_cmd(text: str) -> str:
    return " ".join(str(text).replace("`", " ").split())


_VERIFIER_ROLES = frozenset({"verifier", "completeness-critic"})
_CMD_PREFIX_RE = lre(
    r"^(?:cd\s+\S+\s*&&\s*|env\s+(?:-u\s+\S+\s+|[A-Za-z_]\w*=\S*\s+)*|[A-Za-z_]\w*=\S*\s+)+"
)


def _canon_cmd(cmd: str) -> str:
    """Whitespace-collapsed command with leading `cd X &&`, `env [-u V] [K=V]` and `K=V` prefixes dropped,
    so a reproduction compares equal to the command that ran (never a superset of it)."""
    cmd = _norm_cmd(cmd).lstrip("$ ")
    return _CMD_PREFIX_RE.sub("", cmd, count=1).strip()


# a trailing redirect, or a trailing pipe into an output filter (quoted args may hold `|`)
_SHAPING_RE = lre(
    r"\s*(?:\|&?\s*(?:tail|head|grep|wc|cat|tee|sed\s+-n)\b(?:'[^']*'|\"[^\"]*\"|[^|'\"])*"
    r"|\d?>&\d|(?:\d|&)?>>?\s*(?:'[^']*'|\"[^\"]*\"|[^\s|<>&'\"]+))\s*$"
)


def _unshape(seg: str) -> str:
    """A segment without surrounding subshell parentheses and trailing output shaping."""
    prev = None
    while seg != prev:
        prev = seg
        seg = _SHAPING_RE.sub("", seg.strip().lstrip("( "))
        if seg.endswith(")") and seg.count(")") > seg.count("("):
            seg = seg[:-1]
    return seg


def _canon_segments(cmd: str) -> list:
    """`_canon_cmd` of each newline, `;`, `&&`, `||` segment outside quotes, minus subshell parentheses and
    output shaping, so `(cd X && env K=V bun test a 2>&1 | tail -5)` compares equal to a row naming `bun test a`.
    Heredoc bodies and comments are dropped: they never ran.
    Known limit: pass or fail status is that of the whole command, not of one segment (a pipe's exit status is
    the filter's, and an untaken `if` branch still yields segments)."""
    cmd = re.sub(
        r"(?<!<)<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)(?:\n.*?(?:^[ \t]*\2[ \t]*$|\Z))",
        r"\3",
        cmd,
        flags=re.S | re.M,
    )
    cmd = re.sub(r"\\\n|(?<=\|)[ \t]*\n", " ", cmd)  # line and pipe continuations
    segs, cur, quote, i = [], [], "", 0
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or cmd[i - 1].isspace()):
            end = cmd.find("\n", i)
            i = len(cmd) if end < 0 else end
            continue
        elif ch in ";\n" or cmd[i : i + 2] in ("&&", "||"):
            segs.append("".join(cur))
            cur = []
            i += 1 if ch in ";\n" else 2
            continue
        cur.append(ch)
        i += 1
    segs.append("".join(cur))
    return [c for c in (_canon_cmd(_unshape(s)) for s in segs) if c]


def _log_gate_fail_open(why: str) -> None:
    print(f"completion_gate (b): {why}; crediting the row fail-open", file=sys.stderr)


# Faults of this evaluation (an unreadable surface the gate failed open on). Cleared per `evaluate`; main()
# shows them, so "no open items" is never claimed for a board the gate could not read.
_GATE_FAULTS: list = []


def _record_gate_fault(where: str, exc: BaseException, session_id: str = "") -> None:
    msg = f"{where}: {type(exc).__name__}: {exc}"
    if msg not in _GATE_FAULTS:
        _GATE_FAULTS.append(msg)
    print(f"completion_gate: fault, failing open: {msg}", file=sys.stderr)
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        atlas_db.record_friction(
            conn, session_id, "gate_fault", weight=1.0, snippet=msg[:300]
        )
    except Exception as rec_exc:  # the fault itself went unrecorded: say so in the gate's own output
        note = (
            f"gate fault not recorded in the friction log "
            f"({type(rec_exc).__name__}: {rec_exc})"
        )
        if note not in _GATE_FAULTS:
            _GATE_FAULTS.append(note)
        print(f"completion_gate: {note}", file=sys.stderr)
    finally:
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.close()


def _faults_notice() -> str:
    if not _GATE_FAULTS:
        return ""
    return (
        "completion gate could not read: "
        + "; ".join(_GATE_FAULTS)
        + ". Open-item counts from that surface are unknown, not zero."
    )


def _load_board_strict(root: Path) -> dict:
    """The todo board, raising when it exists but is unreadable: `atlas_todo.load` reads a corrupt board as
    empty, which would turn a fault into 'no open items'."""
    import atlas_todo

    read_state = getattr(atlas_todo, "_read_state", None)
    if read_state is None:
        return atlas_todo.load(str(root))
    board, corrupt = read_state(str(root))
    if corrupt:
        raise ValueError(f"{atlas_todo.board_path(str(root))} exists but is unreadable")
    return board


def parse_status_header(text, contract: dict | None = None):
    """The one status-header parser (gate (n)/(r), reply-blocked, shared corpus test): first non-empty
    line of the full reply, stripped, matched against `headerFirstLinePattern`. Match (group 1 = phase) or None."""
    if not isinstance(text, str):
        return None
    # Split on \n only and strip ASCII whitespace only, so U+2028, NEL, FS and NBSP never move the header line
    # (the same rule as the mod parser).
    ws = " \t\r\v\f"
    first = next((ln for ln in text.split("\n") if ln.strip(ws)), "").strip(ws)
    if not first:
        return None
    doc = contract if contract is not None else _contract_doc()
    if doc is None:
        return None
    return re.match(doc["headerFirstLinePattern"], first)


def _verifier_backing(root: Path, session_id: str, item: dict, started) -> bool | None:
    """(b) True when a hook- or mux-written record of THIS session backs the row's verifier identity,
    False when none does, None when the records could not be read (caller fails open, logged).

    `--by` is free text, so it never counts alone. Two records can back a row:
      1. a team/crew member record (`.atlas/.run/teams`, `.atlas/.run/crew`) of this session whose name equals
         the row's `stamped_by` (ATLAS_WORKER_NAME, pinned by the mux, not a flag) with a verifier role;
      2. a `dispatches` row of this session's run, agent_type atlas:verifier (or completeness-critic) matching
         the row's `verified_by`, whose ts is at or before the stamp (an in-process verifier stamps as "lead").
    """
    by = str(item.get("verified_by") or item.get("verifier") or "").strip().lower()
    stamper = str(item.get("stamped_by") or "").strip().lower()
    when = _parse_iso_epoch(item.get("verified_at"))
    try:
        if stamper and stamper not in _NOT_INDEPENDENT:
            for rec in _team_records(root, session_id):
                created = rec.get("created")
                if (
                    isinstance(created, (int, float))
                    and started is not None
                    and created < started - 1
                ):
                    continue
                for name, role in (rec.get("roles") or {}).items():
                    if (
                        str(name).strip().lower() == stamper
                        and _role_name(role).lower() in _VERIFIER_ROLES
                    ):
                        return True
        role = _role_name(by)
        if role not in _VERIFIER_ROLES or when is None or not session_id:
            return False
        import atlas_db

        conn = atlas_db.connect()
        try:
            rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
                conn, session_id
            )
            if rid is None:
                return False
            row = conn.execute(
                "SELECT 1 FROM dispatches WHERE run_id=? AND ts<=? AND lower(agent_type) IN (?,?) LIMIT 1",
                (rid, when + 1.0, "atlas:" + role, role),
            ).fetchone()
            return row is not None
        finally:
            conn.close()
    except Exception as exc:  # unreadable records cannot prove a forgery
        _log_gate_fail_open(
            f"could not read dispatch/team records ({type(exc).__name__}: {exc})"
        )
        return None


def _finding_independent(
    item: dict, session_id: str, root: Path | None = None, started=None
) -> bool | None:
    """(b) True when a recorded verifier, not the claimant, stamped the row: see `_verifier_backing`.
    A bare `verified_by` never counts; "lead", "?" and the session id are the claimant by definition.
    None means the backing records were unreadable (fail open, already logged)."""
    by = str(item.get("verified_by") or item.get("verifier") or "").strip().lower()
    stamper = str(item.get("stamped_by") or "").strip().lower()
    if root is None or not session_id:
        return False
    if (
        by in _NOT_INDEPENDENT and stamper in _NOT_INDEPENDENT
    ) or by == session_id.strip().lower():
        return False
    return _verifier_backing(root, session_id, item, started)


def _evidence_test_commands(item: dict) -> list:
    """Test-runner commands a finding names in `reproduction` or `evidence` (text after ` -> ` dropped)."""
    raw = [item.get("reproduction")]
    ev = item.get("evidence")
    raw.extend(ev if isinstance(ev, list) else [ev])
    out = []
    for r in raw:
        if not isinstance(r, str):
            continue
        for cmd in _canon_segments(re.split(r"\s(?:->|=>|#)\s", r, maxsplit=1)[0]):
            if _EVIDENCE_TEST_RE.search(cmd):
                out.append(cmd)
    return out


def _passing_shell_commands(transcript_path: str, started: float | None) -> list | None:
    """Normalized shell commands of this session's transcript whose result did not fail (no is_error,
    no `Exit code N`, no failure signature in the output), or None when the transcript is unreadable.
    Reuses done_claim's failure signature; same shell tools as `_transcript_test_commands`."""
    if not transcript_path:
        return None
    try:
        import done_claim

        shell = {
            "Bash",
            "ctx_shell",
            "ctx_execute",
            "ctx_batch_execute",
            "ctx_execute_file",
        }
        calls: dict = {}
        passing: list = []
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line and '"tool_result"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                content = (rec.get("message") or {}).get("content")
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use":
                        if (
                            str(block.get("name") or "").rsplit("__", 1)[-1]
                            not in shell
                        ):
                            continue
                        if started is not None:
                            when = _parse_iso_epoch(rec.get("timestamp"))
                            if when is None or when < started:
                                continue
                        inp = block.get("input") or {}
                        parts = [inp.get("command"), inp.get("code")]
                        parts += [
                            c.get("command")
                            for c in inp.get("commands") or []
                            if isinstance(c, dict)
                        ]
                        calls[block.get("id", "")] = _canon_segments(
                            "\n".join(str(x) for x in parts if x)
                        )
                    elif block.get("type") == "tool_result":
                        cmd = calls.pop(block.get("tool_use_id", ""), None)
                        if cmd is None:
                            continue
                        body = block.get("content")
                        if isinstance(body, list):
                            body = "\n".join(
                                b.get("text", "") for b in body if isinstance(b, dict)
                            )
                        body = body if isinstance(body, str) else ""
                        if block.get("is_error") or re.match(
                            r"\s*Exit code [1-9]", body
                        ):
                            continue
                        if done_claim._FAIL_OUT.search(body):
                            continue
                        # bun's summary line; behind `| tail` the run still exits 0
                        if re.search(r"^\s*[1-9]\d*\s+fail\s*$", body, re.M):
                            continue
                        passing.extend(cmd)
        return passing
    except Exception:
        return None


def _check_findings(
    root: Path,
    started: float | None = None,
    transcript_path: str = "",
    session_id: str = "",
) -> bool:
    """(b) .atlas/.run/findings.json has a 'verified' entry produced during
    THIS RUN that is not a bare self-stamp.

    When `started` is known, an entry only counts if its `verified_at` stamp
    parses and falls at or after it -- a `verified` row inherited from an
    earlier session must not satisfy today's gate; that gap is what made (b)
    spoofable by any stale verdict already on disk. An undated verified entry
    earns no credit once `started` is known, same rule (g) already applies via
    `_test_verified_this_run`. When `started` is None, falls back to "any
    verified entry exists": fail-open by design.

    A fresh row counts only if (i) someone other than the stamper wrote it
    (`_finding_independent`), or (ii) it names a test-runner command (pytest,
    unittest, vitest, bun test, go test, cargo test, npm/yarn test) that ran
    with a passing result in this session's transcript. A session stamping its
    own claim with no such command is a self-stamp and earns nothing; the
    reason lands in `_FINDINGS_WHY`. An absent or unreadable transcript cannot
    prove either way, so it fails open.
    """
    _FINDINGS_WHY["text"] = ""
    findings = root / ".atlas" / ".run" / "findings.json"
    try:
        if not findings.is_file():
            return False
        data = json.loads(findings.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("findings", [])
        ran = None
        self_stamped = 0
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            if str(item.get("status", "")).lower() != "verified":
                continue
            if started is None:
                return True
            when = _parse_iso_epoch(item.get("verified_at"))
            if when is None or when < started:
                continue
            backed = _finding_independent(item, session_id, root, started)
            if backed is None or backed:
                return True
            if ran is None:
                ran = _passing_shell_commands(transcript_path, started)
                if ran is None:
                    return True  # transcript unreadable: cannot prove a self-stamp, fail open
            if set(_evidence_test_commands(item)) & set(ran):
                return True
            self_stamped += 1
        if self_stamped:
            _FINDINGS_WHY["text"] = (
                f" {self_stamped} verified row(s) this run are self-stamps: no hook-recorded verifier "
                "backs them (a verified_by value alone never counts) and no test-runner command (pytest, "
                "unittest, vitest, bun test, go test, cargo test, npm/yarn test) named by the row ran "
                "with a passing result in this session, exactly as the row names it (compound commands compare per ;, &&, || segment). Dispatch "
                "atlas:verifier, or run the test command so it shows passing, then stamp the row with "
                "that exact command as --reproduction."
            )
        return False
    except OSError:
        return True  # genuine read failure -> fail open
    except (json.JSONDecodeError, ValueError, AttributeError):
        return False  # structural malformation -> does NOT count as verified


def _check_nonempty(path: Path) -> bool:
    """A required markdown file exists and is non-empty. Fail-open on OSError."""
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return True  # can't stat -> fail open


def _parse_iso_epoch(stamp) -> float | None:
    """Parse an ISO-8601 timestamp (naive treated as UTC) to epoch seconds, or
    None if unparseable. Shared by (a)/(b) run-scoping (`_check_evidence`,
    `_check_findings`) and (g)'s pairing credit (`_test_verified_this_run`), so
    "does this timestamp belong to this run" is answered one way everywhere."""
    if not isinstance(stamp, str):
        return None
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.timestamp()


def _run_started_at(session_id: str) -> float | None:
    """Epoch seconds THIS RUN began, via atlas_db.current_run_id (falling back
    to latest_run_id) + atlas_db.run_started_at. Shared by (a)/(b)'s run-scoped
    evidence/findings checks. Fail-open to None on any error or when no run is
    on record: callers must treat None as "cannot prove staleness", not as a
    reason to block."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return None
        return atlas_db.run_started_at(conn, rid)
    except Exception:
        return None
    finally:
        if conn is not None:
            conn.close()  # can't stat -> fail open


def _docs_letters(root: Path, docs_check: bool) -> tuple[bool, bool, bool, list[str]]:
    """(c)/(d)/(e) as (ok_c, ok_d, ok_e, advisory letters): the one G4 rule for the Stop gate, the gates
    listing and the re-run path (all call evaluate). A file the project never had is advisory, not a block;
    a file that exists but is empty blocks."""
    if not docs_check:
        return True, True, True, []
    oks = {
        "c": _check_changelog(root),
        "d": _check_roadmap(root),
        "e": _check_readme(root),
    }
    rels = {
        "c": Path("docs") / "CHANGELOG.md",
        "d": Path("docs") / "ROADMAP.md",
        "e": Path("README.md"),
    }
    advisory = [k for k, ok in oks.items() if not ok and not (root / rels[k]).exists()]
    return (
        oks["c"] or "c" in advisory,
        oks["d"] or "d" in advisory,
        oks["e"] or "e" in advisory,
        advisory,
    )


def _check_changelog(root: Path) -> bool:
    """(c) docs/CHANGELOG.md exists and is non-empty."""
    return _check_nonempty(root / "docs" / "CHANGELOG.md")


def _check_roadmap(root: Path) -> bool:
    """(d) docs/ROADMAP.md exists and is non-empty."""
    return _check_nonempty(root / "docs" / "ROADMAP.md")


def _check_readme(root: Path) -> bool:
    """(e) README.md at the project root is non-empty. Fail-open on OSError."""
    return _check_nonempty(root / "README.md")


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
        if is_uri_path(p):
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
        changed = _git_changed_paths(root, since)
    except Exception:
        return False  # git unavailable -> no suppression, primary signal stands
    # Reuse docs_drift's rule: a non-docs sentinel plus the git paths has no drift
    # exactly when the CHANGELOG is among them.
    return not _docs_drift(["__non_docs__", *changed])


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
        return len(atlas_todo.open_items(_load_board_strict(root), session_id))
    except Exception as exc:
        _record_gate_fault("todo board", exc, session_id)  # recorded and shown, never silent
        return 0


def _open_work_count(transcript: str, root: Path, session: str) -> int:
    """The open-item count Stop reports in `(r) ... N open todo item(s)`; the gates rows
    (`Todos drained`) read this same function."""
    return (
        _open_todos(transcript)
        or _board_open_todos(root, session)
        or _ledger_open_todos(transcript)
    )


def _open_work_words(transcript: str, root: Path, session: str, total: int) -> list:
    """What Stop names as open, in the board's own words (critique 19): a dispatch row is
    `1 open dispatch row`, a plan item `1 open todo item(s)`. The transcript todo list and the
    ledger only know plan items; the board splits its open rows by origin. Fail-open: any
    error names the whole count as todo items."""
    plain = [f"{total} open todo item(s)"]
    if _open_todos(transcript):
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

        board = _load_board_strict(root)
        for item in board.get("items", []):
            if (
                not item.get("archived")
                and item.get("origin") != "manual"
                and item.get("session_id") == session_id
            ):
                return True
    except Exception as exc:
        _record_gate_fault("todo board", exc, session_id)
        return True  # board unreadable -> fail open, never block on our own error
    return _has_ledger_line(transcript_path)


def _docs_name_violations(root: Path) -> list:
    """(l) [(path, reason)] for dated artifacts this run touched that are not
    date-first, via scripts/lint_docs_names.py.

    Run-scoped, not a whole-tree scan: blocking on names nobody is touching
    would wedge every run in a repo with pre-convention history. Fail-open to
    [] on any error -- a linter that cannot load must not stop a stop.
    """
    try:
        import lint_docs_names

        return lint_docs_names.violations(lint_docs_names.changed_paths(root))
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
            p for rec in _team_records(root, session_id) for p in rec.get("worktrees", ())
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
    teammate suppress the gate here -- a `shell` (e.g. `tail -f`) or
    `monitor` task must NOT suppress it, or the gate becomes a permanent
    bypass for anyone with a watcher running. A turn with dispatched work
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
    task. Only (i) alone may yield to it; it never suppresses the whole gate
    (see `_has_in_flight_dispatch`)."""
    tasks = data.get("background_tasks")
    return any(
        isinstance(t, dict)
        and str(t.get("type", "")).lower() in ("shell", "monitor")
        and str(t.get("status", "")).lower() not in _TERMINAL_TASK_STATUSES
        for t in (tasks if isinstance(tasks, list) else [])
    )


_SHELL_MEMO: dict | None = None  # set by main(): one `git status` per Stop


def _shell_changed_code(root, session_id: str) -> list:
    """Target-code paths (absolute) a shell command changed this session, minus
    files another session's agents wrote in this shared worktree. The union
    partner of the Write/Edit tool events for (a)-(l). Fail open ([])."""
    try:
        import atlas_scope

        rels = _shell_dirty_edits(root, session_id)
        if not rels:
            return []
        paths = [
            p
            for p in (_abs_path(r, root) for r in rels)
            if atlas_scope.is_target_code(p, str(root)) and _target_exists(p, root)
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


def _shell_dirty_edits(root, session_id: str) -> list:
    """Non-docs paths that are dirty now but absent from, or changed since, the
    SessionStart snapshot (hooks/session_boot.py write_dirty_snapshot): code a
    main thread wrote through the shell, which no Write/Edit event records.
    Pre-existing dirt left untouched hashes the same and is not counted.
    Fail open ([]) on no root, no/corrupt snapshot, git error."""
    if root is None or not session_id:
        return []
    key = (str(root), session_id)
    if _SHELL_MEMO is not None and key in _SHELL_MEMO:
        return _SHELL_MEMO[key]
    out = _shell_dirty_edits_uncached(root, session_id)
    if _SHELL_MEMO is not None:
        _SHELL_MEMO[key] = out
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
        for (summary,) in conn.execute(
            "SELECT input_summary FROM tool_calls WHERE session_id<>? AND ts>=? "
            "AND LOWER(tool_name) IN ('write','edit','multiedit','notebookedit')",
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
            "AND is_sidechain=0 AND tool_name IN ('Write','Edit','MultiEdit','NotebookEdit')",
            (session_id, started),
        ):
            paths.append(json.loads(summary or "{}").get("file_path") or "")
        exempt = _delegation_exempt()
        if exempt is None:
            return []  # contract unreadable: fail open, never block
        dirs, exts = exempt
        run_code = [p for p in paths if p and _is_delegation_code(p, dirs, exts, root)]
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
            return [p for p in ps if not is_uri_path(p) and _target_exists(p, root)]

        run_code, shell_code = _live(run_code), _live(shell_code)
        if not _nondocs_changed(run_code + shell_code):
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
                "AND is_sidechain=0 AND LOWER(tool_name) IN ('task','agent') LIMIT 1",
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
            try:
                with open(transcript_path, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue  # a torn or non-JSON line must not abort the gate
                        if not isinstance(rec, dict) or rec.get("isSidechain"):
                            continue
                        when = _parse_iso_epoch(rec.get("timestamp"))
                        if when is None:
                            continue
                        msg = rec.get("message")
                        content = (msg.get("content") if isinstance(msg, dict) else None) or []
                        # Claude: type tool_use; omp: type toolCall (same `name` field).
                        if isinstance(content, list) and any(
                            isinstance(b, dict)
                            and b.get("type") in {"tool_use", "toolCall"}
                            and str(b.get("name") or "").lower() in {"task", "agent"}
                            for b in content
                        ):
                            _times.append(when)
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


_WT_SCRIPT = SCRIPTS_DIR / "atlas_wt.py"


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
    if _switch_off("ATLAS_WT_GATE"):
        return []
    try:
        mine = None
        if session:
            mine = set()
            for rec in _team_records(root, session, started):
                mine |= set(rec["members"])
            if not mine:
                return []
        p = subprocess.run(
            [sys.executable, str(_WT_SCRIPT), "--root", str(root), "status"],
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
        f"  (q) Unmerged worker branches: {names}. Dispatch a verifier per branch "
        "against its worktree, then merge one at a time: "
        f"python3 {_WT_SCRIPT} merge <agent> (rerun tests once on the merged tree). "
        "Opt out: ATLAS_WT_GATE=off."
    )


# F8: one-line gist per gate letter. A letter that already blocked once this
# session re-blocks as `(<letter>) still open: <gist>` instead of repeating the
# full multi-line clause (which the model has already read this session).
def _load_contract_rules() -> dict:
    """contracts/operating-contract.json `rules`: the one declared table of gate
    letters (name, label, fix, lesson). Read at import; an unreadable contract
    leaves it empty and every caller falls back to the bare letter."""
    path = Path(os.path.abspath(__file__)).parents[1] / "contracts" / "operating-contract.json"
    try:
        rules = json.loads(path.read_text(encoding="utf-8")).get("rules")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(rules, dict):
        return {}
    return {k: v for k, v in rules.items() if isinstance(k, str) and isinstance(v, dict)}


_RULES: dict[str, dict] = _load_contract_rules()
_GISTS: dict[str, str] = {k: v["fix"] for k, v in _RULES.items() if isinstance(v.get("fix"), str)}


def _reason(
    missing_a: bool,
    missing_b: bool,
    missing_c: bool,
    missing_d: bool = False,
    missing_e: bool = False,
    drift: bool = False,
    unverified: int = 0,
    git_error: str = "",
    roadmap_not_reconciled: bool = False,
    open_todos: int = 0,
    worktrees: list | None = None,
    missing_plan: bool = False,
    name_violations: list | None = None,
    missing_delegation: bool = False,
    missing_header: bool = False,
    missing_phases: list | None = None,
    colony_missing: bool = False,
    unmerged_branches: list | None = None,
    session_id: str = "",
    colony_workers: int | None = None,
    team_inprocess: int = 0,
    repeat: list | None = None,
    delegation_paths: list | None = None,
    solo_delegation_note: str = "",
) -> str:
    """Assemble the block reason.

    `repeat` (F8): letters whose full clause already shipped this session --
    each renders as one `(<letter>) still open: <gist>` line; when every
    failing letter is a repeat the whole long guidance footer is dropped.
    `delegation_paths` (F9): the exact files that triggered (m).
    """
    delta = set(repeat or ())
    tagged: list[tuple[str, str]] = []

    def emit(letter: str, text: str) -> None:
        if letter == "n" and letter in delta:
            tagged.append((letter, _header_reason_part(_contract_doc(), short=True)))
        elif letter in delta:
            tagged.append(
                (letter, f"  ({letter}) still open: {_GISTS.get(letter, letter)}")
            )
        else:
            tagged.append((letter, text))

    if missing_a:
        emit(
            "a",
            "  (a) No files found under .atlas/evidence/. Capture observed-behavior proof "
            "(test output, DB read-back, endpoint response, or UI screenshot) there first. "
            "-> Dispatch the relevant atlas specialist (atlas:implementer to re-run and "
            "capture, atlas:ui-runtime-tester for a live UI screenshot, or atlas:db-prober "
            "for a DB read-back) to produce and save that artifact under .atlas/evidence/.",
        )
    if missing_b:
        emit(
            "b",
            "  (b) .atlas/.run/findings.json is missing or has no entry with status "
            '"verified". -> If a verifier already reached a verdict this run, the '
            "record is simply unwritten: write it yourself, now, with one command -- "
            f'python3 "{SCRIPTS_DIR / "atlas_finding.py"}" --id <stage> '
            "--status verified --title '<one line>' --evidence '<path or test id>' "
            "--reproduction '<exact command>'. --title is required. Only dispatch "
            "atlas:verifier if no independent check has actually run yet."
            + _FINDINGS_WHY["text"],
        )
    if missing_c:
        emit(
            "c",
            "  (c) docs/CHANGELOG.md exists but is empty. docs/ must be current -- "
            "update CHANGELOG.md (and ROADMAP/affected subfolders) to reflect this run. "
            "-> Dispatch atlas:docs-curator to bring docs/ current (CHANGELOG, ROADMAP, "
            "affected subfolders) citing file:line evidence.\n"
            "     (c) try: append a dated entry under Recent in docs/CHANGELOG.md",
        )
    if missing_d:
        emit(
            "d",
            "  (d) docs/ROADMAP.md exists but is empty. The roadmap is part of the "
            "docs/ single source of truth. -> Dispatch atlas:docs-curator to write or "
            "update ROADMAP.md reflecting shipped, in-flight, and planned work.\n"
            "     (d) try: update docs/ROADMAP.md status markers to match shipped work",
        )
    if missing_e:
        emit(
            "e",
            "  (e) README.md at the project root exists but is empty. "
            "-> Dispatch atlas:docs-curator to write or refresh the root README so it "
            "matches the current state of the code.\n"
            "     (e) try: write a root README.md describing the project and how to run it",
        )
    if drift:
        emit(
            "f",
            "  (f) Docs drift: non-docs files changed this run but docs/CHANGELOG.md "
            "is not in the diff. The CHANGELOG is the record that this change "
            "happened and was verified; an edit to some other doc is not a "
            "substitute for it. -> Write the CHANGELOG entry inline yourself (docs/ "
            "is a tree the orchestrator may edit directly), or dispatch "
            "atlas:docs-curator to reconcile docs/ (CHANGELOG, ROADMAP, affected "
            "subfolders) citing file:line evidence, then retry Stop.",
        )
    if unverified > 0:
        emit(
            "g",
            f"  (g) Law 5 -- verification coverage: {unverified} implementer dispatch(es) "
            "shipped code this run with nothing independent checking them. Two ways "
            "to close this, cheapest first: (1) run the failing check yourself -- the "
            "project's test/lint/typecheck gate -- and record the result with "
            f'python3 "{SCRIPTS_DIR / "atlas_finding.py"}" --id <stage> '
            "--status verified --title '<one line>' --evidence '<test id>' "
            "--reproduction '<command>'; a "
            "`verified` entry stamped during this run pairs an implementer exactly "
            "like a dispatch does, and a test cannot hallucinate. (2) Dispatch "
            "atlas:verifier only when no test can express the check. Then retry Stop.\n"
            f'     (g) try: python3 "{SCRIPTS_DIR / "atlas_finding.py"}" --id <stage> '
            "--status verified --title '<one line>' --evidence '<test id>' "
            "--reproduction '<command>'",
        )
    if git_error:
        emit(
            "f",
            "  (f/g) Could not verify docs drift or verifier coverage: git is "
            f"unavailable, so the gate cannot inspect the run's diff ({git_error}). The "
            "gate must not let unverified code ship on the assumption that "
            "nothing changed. -> Ensure git is reachable from this environment "
            "and retry Stop.",
        )
    if roadmap_not_reconciled:
        emit(
            "h",
            "  (h) ROADMAP reconciliation: docs/ROADMAP.md contains items with "
            'status "done" that should have been moved to CHANGELOG.md with a '
            "date and evidence citation. A 'done' item in ROADMAP is a defect. "
            '-> Run python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_roadmap.py" '
            "reconcile (moves them to CHANGELOG), then retry Stop.",
        )
    if missing_plan:
        emit(
            "k",
            "  (k) No plan was ever made: this run shipped code with zero items on "
            "every plan surface (no TodoWrite call, no board items for this session, "
            "no LEDGER line). The plan is not paperwork - it is how the work gets "
            "decomposed into small, independently dispatchable pieces instead of one "
            "sprawling subagent. -> Write the list NOW, one item per bounded step, "
            "then mark what is already done: TodoWrite if the tool is available "
            '(load it with ToolSearch("select:TodoWrite") first), otherwise '
            f'python3 "{SCRIPTS_DIR / "atlas_todo.py"}" set '
            '\'[{"content":"...","status":"completed"}]\' --session <session_id>. '
            "Then retry Stop.",
        )
    if open_todos > 0:
        emit(
            "i",
            f"  (i) Todo list not drained: {open_todos} item(s) are still open (transcript "
            "TodoWrite, the .atlas/.run/todos.json board, or the LEDGER line). An "
            "item is `completed` only when its check passed -- not when a subagent "
            "returned. -> Finish them, or mark what you are deliberately leaving and "
            "say so out loud in your reply, then retry Stop.\n"
            "     (i) try: mark each open item completed, or say out loud why you are "
            "leaving it, then retry Stop",
        )
    if worktrees:
        emit(
            "j",
            f"  (j) {len(worktrees)} git worktree(s) from this run are still on disk: {', '.join(worktrees[:4])}. A worktree "
            "holding changes does not clean itself up. -> For each: commit inside it if "
            "`git -C <tree> status --porcelain` is non-empty, merge it into the local "
            "branch (git merge --no-ff <branch>), then `git worktree remove` it. Offer "
            "the push; never run it unasked.",
        )
    if name_violations:
        emit(
            "l",
            f"  (l) {len(name_violations)} docs artifact(s) this run touched are not named date-first: "
            f"{'; '.join(p for p, _ in name_violations[:5])}. A dated record (plan, spec, lesson, decision, audit, finding) is "
            "<YYYY-MM-DD>_<slug> (underscore after the date) so a plain listing sorts chronologically; a "
            "trailing date, a hyphen after the date or a leading sequence number sorts by subject instead; "
            "a loose file in docs/ root belongs in a dated subfolder. "
            "-> Rename with `git mv` (keep the history), then re-check with "
            f'python3 "{SCRIPTS_DIR / "lint_docs_names.py"}".',
        )
    if missing_delegation:
        files = ", ".join((delegation_paths or [])[:6])
        named = f" Triggering files: {files}." if files else ""
        emit(
            "m",
            "  (m) Delegation mandate: this run shipped non-docs code from the main "
            "thread with zero Task/Agent dispatches."
            + named
            + " -> Run the project's test command (the gate re-runs it and a green "
            "exit clears (m)), or dispatch atlas:implementer (or another atlas:* agent) "
            "for the code change, then retry Stop.\n"
            "     (m) try: run the tests, or dispatch atlas:implementer (Task) for the "
            "files listed above.",
        )
    if solo_delegation_note:
        # ATLAS_MODE=solo: (m) is acknowledged, not failing -- this line rides
        # along in any block raised for another condition and never makes the
        # gate speak on a pass.
        tagged.append(("m-solo", f"  {solo_delegation_note}"))
    if missing_header:
        emit("n", _header_reason_part(_contract_doc()))
    if missing_phases:
        emit(
            "o",
            _phases_reason_part(missing_phases, _contract_doc(), session_id),
        )
    if colony_missing:
        emit("p", _colony_reason_part(colony_workers))
    if unmerged_branches:
        emit("q", _unmerged_reason_part(unmerged_branches))
    if team_inprocess:
        emit("s", _team_reason_part(team_inprocess))
    body = "\n".join(text for _, text in tagged)
    if tagged and all(letter in delta for letter, _ in tagged):
        # F8: every failing letter was fully stated this session -- ship the
        # one-line deltas only, never the whole essay again.
        return (
            "[atlas] Definition-of-done gate re-check (full instructions were sent "
            "earlier this session):\n" + body
        )
    if tagged and all(letter == "n" for letter, _ in tagged):
        # A missing header is fixed by re-sending the reply; the done-gap guidance
        # below is about unwritten records and does not apply.
        return "[atlas] Definition-of-done gate:\n" + body
    return (
        "[atlas] Definition-of-done gate: the following condition(s) are not met:\n"
        + body
        + "\n\nClose the gap with the SMALLEST deterministic action, in this order:\n"
        "  1. Anything that is only an unwritten record -- a docs/CHANGELOG line, a "
        "ROADMAP move, a findings.json verdict a verifier already reached -- write it "
        "inline, yourself, right now. docs/ and .atlas/ are the two trees an "
        "orchestrator may edit directly, so no dispatch is needed and none should be "
        "made.\n"
        "  2. Dispatch a specialist ONLY when the evidence genuinely does not exist "
        "yet and someone has to go produce it (atlas:verifier for a check that never "
        "ran, atlas:ui-runtime-tester for a missing runtime capture).\n"
        "  3. If a dispatch cannot finish, name the blocker and the exact command that "
        "would verify the work, and keep working on the parts that can move forward. "
        "Leave the gate open and say what is unverified.\n\n"
        "All conditions must hold before this run can be declared done. "
        "If the work is genuinely not done, say so explicitly -- what is unverified "
        "and the exact command + expected output to verify it. Do not declare success.\n"
        '"Unverified" is not a completion state. A diff or a file:line is not proof that it works.'
    )


def _delegation_state(data: dict, root: Path) -> tuple[bool, list, str]:
    """(missing_delegation, delegation_paths, solo_note) for (m); read-only."""
    session = str(data.get("session_id") or "")
    delegation_paths = _missing_delegation(
        session, str(data.get("transcript_path") or ""), root
    )
    missing_delegation = bool(delegation_paths)
    # ATLAS_MODE=solo fast path: direct main-thread changes to at most 5
    # non-docs source files are acknowledged, not demanded into a
    # dispatch. The triggering-path list is unchanged (it is already the
    # non-docs code paths); only what the gate does with it relaxes.
    solo = _solo_mode()
    solo_delegation_note = ""
    if solo and delegation_paths and len(delegation_paths) <= 5:
        missing_delegation = False
        solo_delegation_note = (
            "(m) solo mode: direct changes acknowledged for "
            f"{len(delegation_paths)} files; verifier still required for "
            "shipped work"
        )
    return missing_delegation, delegation_paths, solo_delegation_note


def _rerun_clears_m(data: dict, root: Path, session: str) -> bool:
    """Non-orchestrating (m): re-run this run's last plain test command, as the orchestrating path does.
    A green, conclusive exit writes the proof and clears (m); anything else leaves the block. Fails closed."""
    if gate_rerun.switched_off():
        return False
    try:
        cmd = gate_rerun.last_test_command(
            str(data.get("transcript_path") or ""), _run_started_at(session), root
        )
        if not cmd or gate_rerun.timed_out_before(root, session, cmd):
            return False
        result = gate_rerun.rerun(cmd, root, ran=True)
        if not result or result["exit"] != 0 or result.get("inconclusive"):
            if result and result.get("inconclusive"):
                gate_rerun.note_timed_out(root, session, result["command"])
            return False
        gate_rerun.write_proof(root, session, result)
        return True
    except Exception:
        return False


def _gate_proof(data: dict, root: Path, session: str, run_paths: list, started):
    """The gate's own test proof (valid re-run or crew proof) for this run, or
    None. Shared by evaluate() and the non-orchestrating (m) path in main()."""
    if not _nondocs_changed(run_paths) or gate_rerun.switched_off():
        return None
    return gate_rerun.valid_proof(root, session, started, run_paths) or gate_rerun.crew_proof(
        root,
        session,
        started,
        run_paths,
        str(data.get("transcript_path") or ""),
        display=bool(data.get("display_only")),  # set by atlas_gates.py, never by a Stop payload
        cwd=str(data.get("cwd") or ""),
    )


def evaluate(data: dict, root: Path, missing_delegation: bool = False) -> dict[str, Any]:
    """Evaluate gate letters a..q for an ORCHESTRATING session. Read-only:
    no markers, no block records, no DB writes. main() and atlas_gates.py share
    it. Returns every computed value plus `failed`, the failing letters."""
    solo = _solo_mode()
    del _GATE_FAULTS[:]
    session = str(data.get("session_id") or "")
    run_paths = _run_written_paths(data.get("session_id", ""), root)
    # Files a shell command changed (sed -i, cat >, git apply ...) leave no
    # Write/Edit event: union them in from the SessionStart dirty snapshot.
    run_paths = run_paths + [
        p for p in _shell_changed_code(root, session) if p not in run_paths
    ]
    code_changed = _nondocs_changed(run_paths)
    # The gate's own independent check (hooks/gate_rerun.py): this run's test command re-run by the hook,
    # green, with no code written after it, or a crew of this session whose engine re-ran the global check
    # green. It stands in for the evidence file, findings row, verifier dispatch, todo plan, phase tags and
    # after-the-fact dispatch that (a)(b)(g)(k)(m)(o) otherwise demand: those were paperwork around the
    # same test, and cost a measured ~80 s and ~500k tokens per run.
    started_early = _run_started_at(session)
    proof = _gate_proof(data, root, session, run_paths, started_early)
    if proof:
        missing_delegation = False
    # (c)-(f) and (h) are docs-currency checks: they need a docs/ SSOT to
    # check against, so a project without one is never blocked on them.
    docs_exist = (root / "docs").is_dir()
    # (a)/(b) only apply once this run has shipped non-docs code. A
    # research-only or docs-only run has no evidence/verification to
    # produce, so manufacturing a findings.json entry to satisfy an
    # inapplicable gate is the defect, not the fix. Both are further
    # scoped to THIS RUN's own window via `started`: evidence/findings
    # left over from an earlier session must not satisfy today's gate.
    started = started_early
    ok_a = _check_evidence(root, started) if code_changed and not proof else True
    ok_b = (
        _check_findings(root, started, str(data.get("transcript_path") or ""), session)
        if code_changed and not proof
        else True
    )
    docs_check = code_changed and docs_exist
    ok_c, ok_d, ok_e, docs_advisory = _docs_letters(root, docs_check)
    ok_h = _check_roadmap_reconciled(root, started) if docs_check else True
    # (f) Docs drift BLOCKS: THIS RUN's own writes shipped code and
    # docs/CHANGELOG.md was not among them. The primary signal is
    # tool-call-scoped and therefore blind to docs written by a
    # Bash-invoked script. Cross-check
    # git before blocking so a run whose docs ARE current is not stopped.
    drift = _docs_drift(run_paths) if docs_check else False
    if drift and _docs_moved_in_git(root, started_early):
        drift = False
    # (g) Law 5 -- verifier coverage. Only when THIS RUN's own writes
    # touched non-docs code: block if implementer dispatches outnumber
    # verifier dispatches. An implementer still in flight, or one that
    # shipped no diff, contributes nothing to run_paths, so it cannot
    # trip this. Fail-open: the helper returns 0 on any atlas_db
    # import/DB error, so condition (g) silently passes.
    # (g) Verifier coverage, with test-run credit. An implementer is
    # "paired" by an independent atlas:verifier dispatch OR by a `verified`
    # findings.json entry written during this run -- a deterministic test is
    # the stronger evidence of the two, and demanding a second subagent for a
    # one-file change is what turned every simple task into a wave.
    # (i) Todo drain and (j) worktree close-out: both are run-scoped and
    # fail-open, and neither fires on a run that shipped no code.
    # Drain signals, first one to report open items wins: the transcript
    # TodoWrite (what the harness actually tracked), the durable board
    # todo_capture mirrors (which also catches a later CLI re-plan the
    # transcript never saw), then the `LEDGER | n/m` line the orchestrator
    # must emit when TodoWrite is unavailable (auto mode).
    open_todos = (
        _open_todos(str(data.get("transcript_path") or "")) if code_changed else 0
    )
    if code_changed and open_todos == 0:
        open_todos = _board_open_todos(root, str(data.get("session_id") or ""))
    if code_changed and open_todos == 0:
        open_todos = _ledger_open_todos(str(data.get("transcript_path") or ""))
    # (k) Plan mandate. (i) enforces draining a list, so a run that never
    # made one passed it trivially -- an absent list has zero open items.
    # (k) closes that gap on code-shipping runs only.
    missing_plan = (
        code_changed
        and not proof
        and not _has_todo_plan(
            str(data.get("transcript_path") or ""),
            root,
            str(data.get("session_id") or ""),
        )
    )
    worktrees = (
        _leftover_worktrees(
            root, _session_worktree_paths(root, str(data.get("session_id") or ""))
        )
        if code_changed and _run_used_worktrees(data.get("session_id", ""))
        else []
    )
    # (l) Naming: dated records must sort chronologically. Not gated on
    # code_changed -- a docs-only run that files a misnamed plan is exactly
    # the case worth catching.
    # F2: (l) items name file targets; drop any that are gone by block
    # time instead of telling the model to rename a phantom.
    name_violations = [
        nv for nv in _docs_name_violations(root) if _target_exists(nv[0], root)
    ]
    unverified = 0
    if code_changed and not proof:
        session = data.get("session_id", "")
        unverified = max(
            0,
            _unpaired_implementer_dispatches(session)
            - _test_verified_this_run(
                root, session, str(data.get("transcript_path") or "")
            ),
        )
        if solo and unverified > 0:
            # ATLAS_MODE=solo: one executed test command pairs one
            # implementer without a stamped findings entry. Never a
            # blanket exemption -- no executed test, no credit.
            unverified = max(
                0,
                unverified
                - _test_run_credit(
                    root, session, str(data.get("transcript_path") or "")
                ),
            )
    # (n)/(o)/(p): the contract-visibility conditions. Each is evaluated for
    # orchestrating, non-sidechain sessions only (this point is past the
    # unflagged early return), is skipped while a dispatch is in flight
    # (past the in-flight return above), honors its own kill switch, fails
    # open on any error. (o) and (p) block AT MOST ONCE per session: a letter
    # whose marker already exists counts as satisfied, and the marker is
    # created when the block that names it is emitted (below). (n) re-blocks
    # every header-less Stop, under the same loop cap as (a)-(m); main() also
    # checks it on its own at the in-flight return (`_reply_lacks_header`).
    sidechain = _payload_is_sidechain(data)
    contract = None if sidechain else _contract_doc()
    header_failing = not sidechain and _status_header_would_block(data, contract)
    phases_missing = (
        []
        if sidechain
        or not code_changed
        or proof
        or _contract_block_used("o", session, root)
        else _missing_required_phases(root, session, contract)
    )
    colony_workers = None
    colony_failing = False
    if (
        not sidechain
        and not _is_worker_session()
        and not _switch_off(_SWITCH_COLONY)
        and not _contract_block_used("p", session, root)
    ):
        colony_workers = _colony_workers_dispatched(session, root, started)
        colony_failing = (
            colony_workers is not None
            and colony_workers >= 2
            and not _colony_channel_used(root, session, started)
        )
    team_inprocess, team_advisory = (
        (None, False) if sidechain else _team_gate(root, session, started)
    )
    team_failing = bool(team_inprocess) and not team_advisory
    # (q) counts only this session's team branches, and only when the run changed code.
    wt_unmerged = (
        []
        if sidechain or not code_changed
        else _unmerged_worker_branches(root, started, session)
    )
    failed = [
        letter
        for letter, failing in (
            ("a", not ok_a),
            ("b", not ok_b),
            ("c", not ok_c),
            ("d", not ok_d),
            ("e", not ok_e),
            ("f", drift),
            ("g", unverified > 0),
            ("h", not ok_h),
            ("i", open_todos > 0),
            ("j", bool(worktrees)),
            ("k", missing_plan),
            ("l", bool(name_violations)),
            ("m", missing_delegation),
            ("n", header_failing),
            ("o", bool(phases_missing)),
            ("p", colony_failing),
            ("q", bool(wt_unmerged)),
            ("s", team_failing),
        )
        if failing
    ]
    return {
        "ok_a": ok_a,
        "ok_b": ok_b,
        "ok_c": ok_c,
        "ok_d": ok_d,
        "ok_e": ok_e,
        "ok_h": ok_h,
        "docs_advisory": docs_advisory,
        "faults": list(_GATE_FAULTS),
        "drift": drift,
        "unverified": unverified,
        "open_todos": open_todos,
        "missing_plan": missing_plan,
        "worktrees": worktrees,
        "name_violations": name_violations,
        "header_failing": header_failing,
        "phases_missing": phases_missing,
        "colony_failing": colony_failing,
        "colony_workers": colony_workers,
        "wt_unmerged": wt_unmerged,
        "team_inprocess": team_inprocess if team_failing else 0,
        "team_advisory": team_inprocess if team_advisory else 0,
        "missing_delegation": missing_delegation,
        "proof": proof,
        "started": started,
        "changed_count": len(set(run_paths)),
        "failed": failed,
    }


# The Stop verdict of this invocation, written for the band (mod/data/runstate.ts reads it through
# atlas_gates.py): `letters` is the gate letters that refused the stop, [] when it was allowed.
_STOP: dict = {}


def _verdict_root(cwd: Path) -> Path | None:
    root = _find_root(cwd)
    if root is not None:
        return root
    with contextlib.suppress(Exception):
        import atlas_scope

        return Path(atlas_scope.project_root(str(cwd)))
    return None


def _done_claim_why(reason: str) -> list:
    """The plain words of a (r) block for the band: `1 agent running`, `2 todos open`.
    Parsed from the block text's own counts, so the band says what Stop said."""
    out = []
    m = re.search(r"(\d+) running agent", reason)
    if m:
        out.append(f"{m.group(1)} agent{'' if m.group(1) == '1' else 's'} running")
    m = re.search(r"(\d+) open dispatch row", reason)
    if m:
        out.append(f"{m.group(1)} dispatch row{'' if m.group(1) == '1' else 's'} open")
    m = re.search(r"(\d+) open todo", reason)
    if m:
        out.append(f"{m.group(1)} todo{'' if m.group(1) == '1' else 's'} open")
    return out


def _write_stop_verdict(
    session: str, cwd: Path, letters: list, why: list | None = None
) -> None:
    """Record this session's last Stop verdict in <root>/.atlas/.run/stop-verdict.json
    ({"sessions": {sid: {blocked, letters, at, why?}}}, newest 20 kept; `why`: the
    refusal in plain words when the gate knows them). Only into an existing
    .atlas/.run (an atlas project); fail-open: observability never wedges Stop."""
    if not session:
        return
    with contextlib.suppress(Exception):
        root = _verdict_root(cwd)
        run = root / ".atlas" / ".run" if root is not None else None
        if run is None or not run.is_dir():
            return
        path = run / "stop-verdict.json"
        sessions: dict = {}
        with contextlib.suppress(Exception):
            loaded = json.loads(path.read_text(encoding="utf-8")).get("sessions")
            if isinstance(loaded, dict):
                sessions = loaded
        sessions[session] = {
            "blocked": bool(letters),
            "letters": list(letters),
            "at": time.time(),
        }
        if why and letters:
            sessions[session]["why"] = list(why)
        keep = sorted(
            sessions.items(), key=lambda kv: (kv[1] or {}).get("at", 0), reverse=True
        )[:20]
        tmp = run / f".stop-verdict.{os.getpid()}.tmp"
        tmp.write_text(json.dumps({"sessions": dict(keep)}), encoding="utf-8")
        os.replace(tmp, path)


def main() -> int:
    _STOP.clear()
    try:
        return _main()
    finally:
        if _STOP.get("gave_up"):
            # The loop cap allowed this Stop and nothing else was printed.
            _print_decision({})
        if "session" in _STOP:
            _write_stop_verdict(
                _STOP["session"],
                _STOP["cwd"],
                _STOP.get("letters", []),
                _STOP.get("why"),
            )
            if _STOP.get("letters"):
                _learn_contract(_STOP["session"], _STOP["cwd"], _STOP["letters"])
            if not _STOP.get("quality_done"):
                _measure_quality(_STOP["session"], _STOP["cwd"], _STOP.get("letters", []))


def _learn_contract(session: str, cwd: Path, letters: list) -> None:
    """The contract lesson loop's capture half (scripts/atlas_lessons.py): every
    letter this Stop blocked on is scored against the rule's lesson. Fail-open."""
    with contextlib.suppress(Exception):
        root = _verdict_root(cwd)
        if root is None or not (root / ".atlas" / ".run").is_dir():
            return
        import atlas_lessons

        atlas_lessons.contract_blocked(root, session, letters)


def _measure_quality(session: str, cwd: Path, letters: list) -> None:
    """The quality loop's measure half for a Stop that did not accept the run
    (a block, a yield, a silent in-flight pass): the prompt's row is updated,
    the baseline is not raised. Fail-open (scripts/atlas_quality.py)."""
    with contextlib.suppress(Exception):
        root = _verdict_root(cwd)
        if root is None or not (root / ".atlas" / ".run").is_dir():
            return
        import atlas_quality

        atlas_quality.record_stop(
            root, session, _STOP.get("transcript", ""), letters, False, ratchet=bool(_STOP.get("ratchet"))
        )


def _quality_ratchet_blocked(data: dict, root: Path, session: str, continuation: bool) -> bool:
    """Rule (t), the test ratchet: block a Stop whose last run of a baselined test
    command passes fewer tests than the project's accepted baseline. A reply that
    asks the user something yields; the loop cap applies. True when it blocked."""
    try:
        import atlas_quality

        reason = atlas_quality.ratchet_reason(root, session, str(data.get("transcript_path") or ""))
    except Exception:  # noqa: BLE001 -- the ratchet fails open
        return False
    if not reason or _reply_awaits_user(data):
        return False
    _STOP["ratchet"] = True
    count, exhausted = _block_loop_state(
        session, ["t"], continuation, idle=_idle_repeat(data, continuation)
    )
    if exhausted:
        _note_loop_allowed(count, ["t"])
        return False
    _record_gate_block(session, ["t"])
    _STOP["letters"] = ["t"]
    _record_analytics("gate.t.block")
    notice = _block_loop_notice(count, ["t"])
    _print_decision({"decision": "block", "reason": reason + ("\n" + notice if notice else "")})
    return True


def _quality_accept(data: dict, root: Path, session: str) -> str:
    """The quality loop on an accepted Stop: record the row, raise the baseline
    on a green final run, and return the one terminal line ("" when unscored)."""
    _STOP["quality_done"] = True
    with contextlib.suppress(Exception):
        import atlas_quality

        row = atlas_quality.record_stop(
            root, session, str(data.get("transcript_path") or ""), [], True, ratchet=bool(_STOP.get("ratchet"))
        )
        return atlas_quality.stop_line(root, row)
    return ""


# Letters a green gate re-run (hooks/gate_rerun.py) satisfies; see evaluate().
_RERUN_LETTERS = frozenset("abgkmo")


def _main() -> int:
    # One stdin read: load_payload(hook, raw=raw) owns parse + fault row; the
    # readability probe here only decides whether the disarm is SILENT. F3: a
    # run must not end with the gate disarmed and nothing on the model-visible
    # channel saying so -- an unreadable payload is exactly that failure.
    _raw = b""
    with contextlib.suppress(Exception):
        _buf = getattr(sys.stdin, "buffer", None)
        _raw = _buf.read() if _buf is not None else sys.stdin.read().encode()
    _readable = True
    try:
        json.loads(_raw, strict=False) if _raw.strip() else {}
    except ValueError:
        _readable = False
    # Always routed through load_payload so an unreadable payload keeps its
    # fault row (the durable trace); the flag only decides the model-visible
    # line. F3: a run must not end with the gate disarmed and nothing saying so.
    data = atlas_hook_guard.load_payload("completion_gate", raw=_raw)
    if not _readable:
        # systemMessage JSON, not plain text: plain Stop stdout on exit 0
        # reaches only Claude Code's debug log (hooks docs, exit code output).
        _print_decision(
            {
                "systemMessage": "[atlas] completion-gate FAIL-OPEN: the Stop payload "
                "was unreadable, so the done-conditions were NOT checked this Stop."
            }
        )
        return 0
    # Finalize the observability run regardless of gate outcome.
    _finalize_db(data.get("session_id", ""))
    try:
        if atlas_env.knob_off("ATLAS_GATE"):
            return 0
        _STOP.update(
            session=str(data.get("session_id") or ""),
            cwd=Path(data.get("cwd") or os.getcwd()),
            transcript=str(data.get("transcript_path") or ""),
        )
        # The session circuit breaker. The breaker is a deliberate cap that
        # ends a runaway Stop loop: more than atlas_hook_guard.STOP_BURST_LIMIT
        # Stops within STOP_BURST_WINDOW seconds makes should_run() False for
        # the rest of the session, i.e. THIS GATE STOPS ENFORCING. Every such
        # bypass is therefore traced: atlas_hook_guard writes a
        # hook-faults.jsonl row and a one-line stderr note each time
        # (GATE_HOOKS). No throttle window. A stop_hook_active continuation is
        # re-checked (recheck_continuation): Claude Code sets the flag on
        # every Stop after a block in the same turn, so silencing it let the
        # model stop with nothing fixed. The gate's own loop cap
        # (_block_loop_state, ATLAS_GATE_BLOCK_LOOP) ends the chain instead,
        # below Claude Code's 8-continuation cap.
        if not atlas_hook_guard.should_run(
            data, "completion_gate", recheck_continuation=True
        ):
            return 0
        continuation = bool(data.get("stop_hook_active"))
        cwd = Path(data.get("cwd") or os.getcwd())
        # Armed like the dispatch tripwire (atlas_scope.gates_armed: a git /
        # .claude / .atlas / package.json project outside scratch roots), or by
        # a docs/ SSOT. A project with neither stays a silent no-op. Without a
        # docs/ root the docs-currency conditions (c-f, h) are skipped in
        # evaluate(); (m) and the rest still apply.
        docs_root = _find_root(cwd)
        if docs_root is None:
            import atlas_scope

            if not atlas_scope.gates_armed(str(cwd)):
                return 0
            root = Path(atlas_scope.project_root(str(cwd)))
        else:
            root = docs_root
        global _SHELL_MEMO
        _SHELL_MEMO = {}
        session = str(data.get("session_id") or "")
        missing_delegation, delegation_paths, solo_delegation_note = _delegation_state(
            data, root
        )
        if not _session_is_orchestrating(session):
            if missing_delegation and _gate_proof(
                data, root, session, _run_paths_for(session, root), _run_started_at(session)
            ):
                missing_delegation = False  # green re-run proof clears (m), as in evaluate()
            if missing_delegation and _rerun_clears_m(data, root, session):
                missing_delegation = False  # the block text promises this re-run; without it a green run never counted
            if missing_delegation and not _has_in_flight_dispatch(data, root):
                # Same loop cap as an orchestrating run: the continuation is
                # re-checked, so without it an unfixable (m) never ends.
                count, loop_exhausted = _block_loop_state(
                    session,
                    ["m"],
                    continuation,
                    _run_dispatch_count(session),
                    idle=_idle_repeat(data, continuation),
                )
                if loop_exhausted:
                    _note_loop_allowed(count, ["m"])
                    return 0
                _record_gate_block(session, ["m"])
                _STOP["letters"] = ["m"]
                _record_analytics("gate.m.block")
                m_reason = _reason(
                    False,
                    False,
                    False,
                    missing_delegation=True,
                    delegation_paths=delegation_paths,
                )
                notice = _block_loop_notice(count, ["m"])
                if notice:
                    m_reason += "\n" + notice
                _print_decision({"decision": "block", "reason": m_reason})
            elif not missing_delegation:
                verify_reason = _decision_verify_reason(data, continuation)
                if verify_reason:
                    _print_decision({"decision": "block", "reason": verify_reason})
                    return 0
                if _quality_ratchet_blocked(data, root, session, continuation):
                    return 0
                _block_loop_reset(session)  # the cap counts consecutive blocks only
                _record_pass()
                _accept_ledger(root, session)
                line = _quality_accept(data, root, session)
                if line:
                    _print_decision({"systemMessage": line})
            return 0  # only (m) applies to unflagged runs
        # (r) runs before the in-flight silence: a `done` header is a
        # completion claim even while agents run. Same loop cap as the rest.
        done_reason = _done_claim_reason(data, root, session)
        if done_reason:
            count, loop_exhausted = _block_loop_state(session, ["r"], continuation)
            if loop_exhausted:
                _note_loop_allowed(count, ["r"])
            else:
                _record_gate_block(session, ["r"])
                _STOP["letters"] = ["r"]
                _STOP["why"] = _done_claim_why(done_reason)
                _record_analytics("gate.r.block")
                notice = _block_loop_notice(count, ["r"])
                if notice:
                    done_reason += "\n" + notice
                _print_decision({"decision": "block", "reason": done_reason})
                return 0
        if _has_in_flight_dispatch(data, root):
            # Dispatched subagent/workflow/teammate still running: not a
            # completion claim yet, so every condition stays silent except
            # (n). The header is a property of the reply text, so like (r) it
            # is checked here, under the same loop cap and block wording.
            unwatched = (
                []
                if _switch_off(_SWITCH_WATCH)
                else _unwatched_teams(root, str(data.get("session_id") or ""))
            )
            if unwatched:
                count, loop_exhausted = _block_loop_state(
                    session, ["w"], continuation, idle=_idle_repeat(data, continuation)
                )
                if loop_exhausted:
                    _note_loop_allowed(count, ["w"])
                else:
                    _record_gate_block(session, ["w"])
                    _STOP["letters"] = ["w"]
                    _record_analytics("gate.w.block")
                    mux = Path(__file__).resolve().parent.parent / "scripts" / "atlas_mux.py"
                    w_reason = (
                        f"Team {', '.join(unwatched)} is still running and nothing will wake you when it ends: "
                        "a tmux member's exit does not notify this session. Before you stop, start "
                        # One Monitor per team, all in one reply: a single Monitor chaining `wait A ; wait B` leaves B
                        # unwatched until A ends, so the next Stop was refused again for B (2026-11-25).
                        + ("one Monitor per team, all in this reply (never chain them with ;), with these commands: "
                           if len(unwatched) > 1 else "a Monitor with the command ")
                        + " ".join(
                            (f"({i}) " if len(unwatched) > 1 else "") + f'python3 "{mux}" wait --team {t} --progress 60'
                            for i, t in enumerate(unwatched, 1)
                        )
                        + " (timeout_ms 1800000; ToolSearch select:Monitor) so its exit "
                        "re-invokes you, then reap and continue. A background Bash call is the fallback only: "
                        "a Bash hook such as lean-ctx kills it at 120 s."
                    )
                    notice = _block_loop_notice(count, ["w"])
                    if notice:
                        w_reason += "\n" + notice
                    _print_decision({"decision": "block", "reason": w_reason})
                    return 0
            if not _reply_lacks_header(data):
                if _reply_has_header(data):  # a fail-open allow proves nothing
                    _block_loop_reset(session, "n")
                return 0
            count, loop_exhausted = _block_loop_state(session, ["n"], continuation)
            if loop_exhausted:
                _note_loop_allowed(count, ["n"])
            else:
                _record_gate_block(session, ["n"])
                _STOP["letters"] = ["n"]
                _record_analytics("gate.n.block")
                repeat = _repeat_letters(["n"], session, root)
                _mark_contract_block("seen-n", session, root)
                header_reason = _reason(
                    False, False, False, missing_header=True, repeat=repeat
                )
                notice = _block_loop_notice(count, ["n"])
                if notice:
                    header_reason += "\n" + notice
                _print_decision({"decision": "block", "reason": header_reason})
            return 0
        # (a)/(b)/(f)/(g) share one signal: did THIS RUN's own activity ship
        # non-docs code? Scoped to run_written_paths (atlas_db events +
        # tool_calls), not the whole working tree -- a dirty tree left by an
        # earlier session must never block a run that touched nothing.
        # Fail-open: any DB error yields an empty path list -> treated the
        # same as "wrote nothing", never a false block.
        ev = evaluate(data, root, missing_delegation)
        # The gate's own adversarial check: when the only thing between this run and a pass is proof
        # (evidence, findings, verifier, plan, phases, delegation), re-run the session's last test command
        # here, in the hook, and let its exit code decide. Never inside evaluate(): the band polls that.
        rerun_note = ""
        shortcut_note = False  # no test command found: the one-line "run the tests" reason replaces the essay
        skip_shortcut = (
            False  # a timed-out command: the re-run shortcut note would mislead
        )
        red_signal = False  # an independent red: the crew's global check or this gate's own re-run
        # An honest `blocked` report backed by a red signal owes no paperwork: with one in hand the
        # re-run is skipped entirely (it could only repeat what the engine already saw).
        blocked_reply = _reply_is_blocked(data)
        if (
            set(ev["failed"]) & _RERUN_LETTERS
            and not ev.get("proof")
            and not gate_rerun.switched_off()
        ):
            if blocked_reply and gate_rerun.crew_red(
                root,
                session,
                ev.get("started"),
                _run_paths_for(session, root),
                str(data.get("transcript_path") or ""),
                str(data.get("cwd") or ""),
            ):
                red_signal = True
            else:
                cmd = gate_rerun.last_test_command(
                    str(data.get("transcript_path") or ""), ev.get("started"), root
                )
                if cmd and gate_rerun.timed_out_before(root, session, cmd):
                    cmd = None  # it timed out once this session: never pay that wait again
                    skip_shortcut = True
                result = gate_rerun.rerun(cmd, root, ran=True) if cmd else None
                if result and result["exit"] == 0 and not result.get("inconclusive"):
                    gate_rerun.write_proof(root, session, result)
                    ev = evaluate(data, root, missing_delegation)
                elif result and result.get("inconclusive"):
                    # A timeout, a missing runner or no interpreter that can import pytest says nothing
                    # about the code: no "fix the failure", no repeat of the same wait next Stop.
                    gate_rerun.note_timed_out(
                        root, session, result["command"]
                    )  # 124, 127, pytest 4/5
                    rerun_note = (
                        f"[atlas] The gate could not re-run `{result['command']}` ({result['tail'].strip()}); "
                        "that is inconclusive, not a failure, and it will not retry this command this session.\n"
                    )
                elif result:
                    red_signal = True
                    rerun_note = (
                        f"[atlas] The gate re-ran `{result['command']}` in {result['cwd']} itself: "
                        f"exit {result['exit']}. Fix the failure; the next Stop re-runs it.\n"
                        + "\n".join(result["tail"].strip().splitlines()[-12:])
                        + "\n"
                    )
                elif not skip_shortcut:
                    shortcut_note = True
                    rerun_note = (
                        "[atlas] Run the project's tests once with Bash (e.g. `python3 -m pytest -q`, "
                        "`npm test`, `go test ./...`, `bash scripts/gate.sh`), then Stop again. Shortcut: the "
                        "gate re-runs this run's last plain test command itself (only pytest, unittest, "
                        "npm/yarn/pnpm/bun test, go test, cargo test, make test, vitest run, jest and "
                        "scripts/gate.sh are re-run; a chained, piped or other command is not) and a green exit satisfies the letters a, b, g, k, m "
                        "and o; no evidence file, findings row, plan or verifier is needed.\n"
                    )
        if red_signal and blocked_reply:
            # Honest blocked report with an independent red: the stop is allowed without the paperwork
            # letters (evidence file, findings row, plan, verifier, phases, delegation). Other letters
            # (docs currency, open todos, ...) still apply.
            ev = dict(ev, failed=[x for x in ev["failed"] if x not in _RERUN_LETTERS])
            for letter in _RERUN_LETTERS:
                if letter in ("a", "b"):
                    ev["ok_" + letter] = True
            ev["unverified"] = 0
            ev["missing_plan"] = False
            ev["missing_delegation"] = False
            ev["phases_missing"] = []
            rerun_note = ""
            with contextlib.suppress(Exception):
                sys.stderr.write(
                    "[atlas] completion-gate: honest `blocked` report with a red check; "
                    "evidence/plan/verifier paperwork not demanded.\n"
                )
        missing_delegation = ev["missing_delegation"]  # a valid proof clears (m)
        (ok_a, ok_b, ok_c, ok_d, ok_e, ok_h) = (
            ev[k] for k in ("ok_a", "ok_b", "ok_c", "ok_d", "ok_e", "ok_h")
        )
        drift, unverified, open_todos = ev["drift"], ev["unverified"], ev["open_todos"]
        missing_plan, worktrees = ev["missing_plan"], ev["worktrees"]
        name_violations, header_failing = ev["name_violations"], ev["header_failing"]
        phases_missing, colony_failing = ev["phases_missing"], ev["colony_failing"]
        colony_workers, wt_unmerged = ev["colony_workers"], ev["wt_unmerged"]
        team_inprocess = ev.get("team_inprocess") or 0
        if ev.get("team_advisory"):
            with contextlib.suppress(Exception):
                sys.stderr.write(
                    "[atlas] completion-gate advisory (ATLAS_TEAM_GATE=off): "
                    + _team_reason_part(ev["team_advisory"]).strip()
                    + "\n"
                )
        if ev.get("docs_advisory"):
            _missing = {"c": "docs/CHANGELOG.md", "d": "docs/ROADMAP.md", "e": "README.md"}
            with contextlib.suppress(Exception):
                sys.stderr.write(
                    "[atlas] completion-gate advisory: this repo has no "
                    + ", ".join(_missing[x] for x in ev["docs_advisory"])
                    + "; not blocking on it\n"
                )
        failed = ev["failed"]
        if not failed:
            # Silence on pass is the contract: the gate speaks only when it blocks.
            # The cap counts consecutive blocks only. A pass whose (n) only
            # failed open (empty, missing or sidechain text) proves no header,
            # so it leaves a count that names (n) to accrue.
            verify_reason = _decision_verify_reason(data, continuation)
            if verify_reason:
                _print_decision({"decision": "block", "reason": verify_reason})
                return 0
            if _quality_ratchet_blocked(data, root, session, continuation):
                return 0
            fault_note = _faults_notice()
            _block_loop_reset(session, keep="" if _reply_has_header(data) else "n")
            _record_pass()
            _accept_ledger(root, session)
            line = _quality_accept(data, root, session)
            msg = " ".join(x for x in (("atlas: " + fault_note) if fault_note else "", line) if x)
            if msg:
                _print_decision({"systemMessage": msg})
            return 0
        if _reply_awaits_user(data) and _yield_to_user(failed) != failed:
            # The reply ends asking the user something; letters their answer
            # decides wait. Neutralize those inputs so the text never names them.
            _record_analytics("gate.yield.user")
            yielded = set(failed) - set(_yield_to_user(failed))
            failed = _yield_to_user(failed)
            if "h" in yielded:
                ok_h = True
            if "i" in yielded:
                open_todos = 0
            if "j" in yielded:
                worktrees = []
            if "q" in yielded:
                wt_unmerged = []
            if not failed:
                _block_loop_reset(session, keep="" if _reply_has_header(data) else "n")
                return 0
        if failed == ["i"] and _has_running_background_job(data):
            # Open todos only, and the lead is waiting on a shell/monitor job that
            # re-invokes it: waiting is not a completion claim ((r) already ran).
            return 0
        count, loop_exhausted = _block_loop_state(
            session,
            failed,
            continuation,
            _run_dispatch_count(session),
            concede=True,
            changed=ev.get("changed_count"),
            idle=_idle_repeat(data, continuation),
        )
        if loop_exhausted:
            _note_loop_allowed(count, failed)
            return 0
        _record_gate_block(data.get("session_id", ""), failed)
        _STOP["letters"] = list(failed)
        for letter in failed:
            _record_analytics(f"gate.{letter.lower()}.block")
        # F8: mark every failing letter. The first Stop per letter ships the
        # full clause (computed below, BEFORE these markers exist); later
        # Stops ship a one-line delta. (o)/(p)/(s) keep their original one-shot
        # semantics -- a marked letter never blocks again. (n) re-blocks, with
        # the template-only short clause after its first full one.
        repeat = _repeat_letters(failed, session, root)
        # (g) and (o) keep their full clauses: (g) names how many implementer dispatches went unchecked,
        # (o) which phases are missing.
        cleared_by_tests = (
            [x for x in failed if x in _RERUN_LETTERS and x not in "go"]
            if shortcut_note
            else []
        )
        for letter in failed:
            if letter in ("o", "p", "s"):
                _mark_contract_block(
                    letter, session
                )  # one-shot: never block on this letter again
            else:
                _mark_contract_block("seen-" + letter, session, root)
        block_reason = _reason(
            not ok_a,
            not ok_b,
            not ok_c,
            not ok_d,
            not ok_e,
            drift,
            unverified,
            "",
            not ok_h,
            open_todos,
            worktrees,
            missing_plan=missing_plan,
            name_violations=name_violations,
            missing_delegation=missing_delegation,
            missing_header=header_failing,
            missing_phases=phases_missing,
            colony_missing=colony_failing,
            unmerged_branches=wt_unmerged,
            session_id=session,
            colony_workers=colony_workers,
            team_inprocess=team_inprocess,
            repeat=list(repeat or []) + cleared_by_tests,
            delegation_paths=delegation_paths,
            solo_delegation_note=solo_delegation_note,
        )
        if cleared_by_tests and set(failed) <= set(cleared_by_tests):
            # Only letters one green test run clears: the first line says run the tests; the fallback is
            # one short line, not the dispatch-a-specialist essay.
            block_reason = (
                rerun_note
                + "No test command to run? Each of "
                + ", ".join(f"({x})" for x in cleared_by_tests)
                + " then needs its own proof: "
                + "; ".join(f"({x}) {_GISTS.get(x, x)}" for x in cleared_by_tests)
                + "."
            )
        elif rerun_note and set(failed) & _RERUN_LETTERS:
            block_reason = rerun_note + block_reason
        notice = _block_loop_notice(count, failed)
        if notice:
            block_reason += "\n" + notice
        if _faults_notice():
            block_reason += "\n" + _faults_notice()
        _print_decision({"decision": "block", "reason": block_reason})
    except Exception as exc:  # noqa: BLE001 -- a Stop hook must never wedge the session
        # Fail-open, but surface the swallowed crash on stderr so a silent
        # allow-through is at least observable in hook logs -- and (F3) state
        # it as a systemMessage the user sees (plain Stop stdout reaches only
        # the debug log), so a run cannot end with the gate silently disarmed.
        _print_decision(
            {
                "systemMessage": "[atlas] completion-gate FAIL-OPEN: an error disabled "
                f"the gate for this Stop ({exc}); the done-conditions were NOT checked."
            }
        )
        print(json.dumps({"decision": "fail-open", "error": str(exc)}), file=sys.stderr)
        atlas_hook_guard.fault("completion_gate", exc)
        return 0
    return 0


def _finalize_db(session_id: str) -> None:
    """Finalize the observability run for this session. Fail-open."""
    if not session_id:
        return  # nothing to finalize: no run can exist
    _conn = None
    try:
        import atlas_db

        _conn = atlas_db.connect()
        atlas_db.init(_conn)  # fresh DB: create the schema instead of faulting on it
        _rid = atlas_db.current_run_id(_conn, session_id)
        if _rid is not None:
            atlas_db.finalize_run(_conn, _rid)
    except Exception as exc:
        # Best-effort for the Stop itself, but an unusable DB means no run row,
        # so is_orchestrating is false and every gate below is inert: trace it.
        atlas_hook_guard.fault(
            "completion_gate", f"atlas DB unusable, gates inert: {exc}"
        )
        with contextlib.suppress(Exception):
            sys.stderr.write(
                f"[atlas] completion_gate: atlas DB unusable ({exc}); run not tracked, "
                "orchestration gates inert\n"
            )
    finally:
        if _conn is not None:
            _conn.close()


def _run_has_telemetry(conn, run_id, session_id: str) -> bool:
    """Did anything at all get logged for this run? Distinguishes "the run wrote
    no files" (real data) from "nothing was ever recorded" (no data). Any error
    counts as telemetry present, so a read failure cannot trigger the git
    fallback and manufacture a block."""
    try:
        events = conn.execute(
            "SELECT COUNT(*) FROM events WHERE run_id=?", (run_id,)
        ).fetchone()[0]
        if events:
            return True
        calls = conn.execute(
            "SELECT COUNT(*) FROM tool_calls WHERE session_id=?", (session_id,)
        ).fetchone()[0]
        return bool(calls)
    except Exception:
        return True


# Human-readable name per gate condition letter. The block snippet used to be the
# bare letters ("conditions: m", "conditions: c,d,e"), which says a gate fired
# but not which rule or why; the names make a friction row diagnosable on its
# own. Letters match the (a)..(p) labels in _reason().
_CONDITION_NAMES: dict[str, str] = {
    k: v["name"] for k, v in _RULES.items() if isinstance(v.get("name"), str)
}


def _gate_block_snippet(failed: list) -> str:
    """`conditions: <letters> (<name>, <name>)` -- the leading
    `conditions: <letters>` is the stable machine-readable part (tests and
    dashboards key on it); the parenthesised names are the reason. Unknown
    letters are kept verbatim rather than dropped."""
    names = ", ".join(
        _CONDITION_NAMES.get(letter, letter) or letter for letter in failed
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
            atlas_hook_guard._state_dir(),
            "gate-loop-" + re.sub(r"[^A-Za-z0-9_.-]", "_", session_id),
        )
        if not letter:
            _clear_concession(path)  # a passing Stop ends any concession (A-014)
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
        prior = _STOP.get("gave_up")
        _STOP["gave_up"] = prior + " " + msg if prior else msg


def _print_decision(doc: dict) -> None:
    """Print the one JSON object this Stop answers with, carrying any queued
    gave-up notice as its `systemMessage` (one object: Claude Code parses the
    whole stdout). Never raises."""
    with contextlib.suppress(Exception):
        msg = _STOP.pop("gave_up", None)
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
        state_dir = atlas_hook_guard._state_dir()
        # session_id is sanitized into [A-Za-z0-9_.-] before the join; the
        # path derives from the hook state dir, never from model-controlled
        # input (pi-lens path-traversal flag here is deliberate).
        path = os.path.join(
            state_dir, "gate-loop-" + re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)
        )
    except Exception:
        state_dir = None
        path = None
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
    if not continuation or _payload_is_sidechain(data):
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
    paths = _git_changed_paths(root)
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
        if not paths and not _run_has_telemetry(conn, rid, session_id):
            return _git_fallback_paths(root, session_id)
        return paths
    except Exception:
        return []
    finally:
        if conn is not None:
            conn.close()


from atlas_lazyre import lre  # noqa: E402

_TEST_RUNNER_RE = lre(
    r'(?:^|[;&|]\s*|&&\s*|\|\|\s*|"(?:command|code)":\s*"|\n|\\n)'
    r"\s*(?:sudo\s+)?(?:python3?\s+-m\s+)?"
    r"(pytest|py\.test|npm (run )?test|npx (vitest|jest)|vitest|yarn test|"
    r"cargo test|go test|tox\b|nox\b|rake test|swift test|mvn test|"
    r"gradlew? test|dotnet test|unittest)\b",
    re.IGNORECASE,
)


def _transcript_test_commands(transcript_path: str, started: float | None) -> bool:
    """True when the RAW transcript shows a test-runner command, independent of
    whether `tool_calls` has been ingested yet.

    `tool_calls` only gets rows from ingest_session.py, and hooks.json runs
    completion_gate.py BEFORE ingest_session.py at Stop (both fire from the
    same Stop event). A pytest run the main thread makes in the very turn that
    triggers this Stop is therefore invisible to the `tool_calls` query below:
    the honest run would get blocked once, spuriously, and only self-correct
    on the NEXT Stop cycle once ingestion has caught up. Reading the
    transcript directly - the same source ingestion itself reads, and the
    same technique `_latest_transcript_todos` already uses for (i)/(k) - closes
    that gap without waiting on the ingest hook.

    Fail-open to False on everything unreadable/malformed: this is one of two
    OR'd signals (the other being the DB query), so a transcript read failure
    only loses this specific gap-closer, not all (g) credit."""
    if not transcript_path:
        return False
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line or (
                    '"Bash"' not in line and "ctx_" not in line
                ):
                    continue  # cheap prefilter; the JSON parse below is the real test
                try:
                    rec = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                if started is not None:
                    from datetime import datetime as _dt

                    ts = rec.get("timestamp")
                    try:
                        rec_epoch = _dt.fromisoformat(
                            str(ts).replace("Z", "+00:00")
                        ).timestamp()
                    except (TypeError, ValueError):
                        continue  # undated -> cannot be proven to belong to this run
                    if rec_epoch < started:
                        continue
                content = ((rec.get("message") or {}).get("content")) or []
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not (
                        isinstance(block, dict) and block.get("type") == "tool_use"
                    ):
                        continue
                    name = block.get("name") or ""
                    is_bash = name == "Bash"
                    is_mcp_shell = name.startswith("mcp__") and name.rsplit("__", 1)[
                        -1
                    ] in (
                        "ctx_shell",
                        "ctx_execute",
                        "ctx_batch_execute",
                        "ctx_execute_file",
                    )
                    if not (is_bash or is_mcp_shell):
                        continue
                    blob = json.dumps(block.get("input") or {}, default=str)
                    if _TEST_RUNNER_RE.search(blob):
                        return True
    except (OSError, UnicodeDecodeError):
        return False
    return False


def _tests_executed_this_run(
    conn, session_id: str, started: float, transcript_path: str = ""
) -> bool:
    """True when at least one test-runner command executed during this run's
    window, main thread or sidechain. The (g) test-run credit exists because a
    deterministic test is stronger evidence than a verifier agent -- but a
    `verified` stamp with no executed test behind it is self-attestation, not
    verification, and self-stamping zeroed real coverage (runs shipped with
    implementer dispatches, no verifier, and no test command at all).

    Shell execution in this repo is not always the builtin `Bash` tool: this
    workspace's CLAUDE.md mandates `lean-ctx`'s `ctx_shell` and
    `context-mode`'s `ctx_execute`/`ctx_batch_execute`/`ctx_execute_file` MCP
    tools for shell commands, reserving native `Bash` for mutating state and
    short fixed output. A run that ran its pytest honestly through one of
    those MCP tools lands in `tool_calls` as kind='mcp' with a
    `lean-ctx.ctx_shell` / `context-mode.ctx_execute` target, not
    tool_name='Bash' -- match both paths or those runs get no credit at all.

    Two sources, OR'd together: the ingested `tool_calls` row (covers prior
    turns and dispatched subagents once ingest has run), and a direct
    transcript scan (covers THIS turn's own main-thread calls before
    ingest_session.py has run - see `_transcript_test_commands`)."""

    if _transcript_test_commands(transcript_path, started):
        return True
    try:
        rows = conn.execute(
            "SELECT input_summary FROM tool_calls WHERE session_id=? "
            "AND ts >= ? AND (tool_name='Bash' OR target IN ("
            "'lean-ctx.ctx_shell','context-mode.ctx_execute',"
            "'context-mode.ctx_batch_execute','context-mode.ctx_execute_file'))",
            (session_id, started),
        ).fetchall()
    except Exception:
        return False
    for row in rows:
        summary = row[0] if not hasattr(row, "keys") else row["input_summary"]
        if summary and _TEST_RUNNER_RE.search(str(summary)):
            return True
    return False


def _test_run_credit(root: Path, session_id: str, transcript_path: str = "") -> int:
    """(g) ATLAS_MODE=solo credit: 1 when a test-runner command executed
    during THIS run, regardless of a stamped findings entry -- the solo fast
    path pairs one implementer with the test it ran instead of an agent.
    Exactly one credit per run, never more; anything else (a stamp with no
    executed test behind it, no check at all) earns nothing. Fail-open to 0
    (gate keeps its strictness) on any error."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return 0
        started = atlas_db.run_started_at(conn, rid)
        if started is None:
            return 0
        return (
            1
            if _tests_executed_this_run(conn, session_id, started, transcript_path)
            else 0
        )
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()


def _test_verified_this_run(
    root: Path, session_id: str, transcript_path: str = ""
) -> int:
    """(g) pairing credit for verification that was a TEST RUN, not a subagent.

    Law 5 used to accept only an atlas:verifier *dispatch* as proof a change was
    checked, which forced a second subagent onto every task no matter how small.
    Atlas's own doctrine is that a deterministic test beats a verifier agent: it
    cannot hallucinate and returns in seconds. So a `verified` entry written into
    findings.json DURING this run counts toward pairing exactly like a dispatch --
    but only when the run actually executed a test-runner command
    (_tests_executed_this_run). A stamp alone is self-attestation: it can be
    written by the same session it vouches for, which is exactly how real
    verifier coverage collapsed to zero while the gate stayed green.

    Scoped to the run window on purpose. A `verified` row inherited from an
    earlier session proves nothing about the code this run shipped, and counting
    it would hollow the gate out completely.

    Fail-open to 0 (no credit, gate keeps its old strictness) on any error.
    """
    findings = root / ".atlas" / ".run" / "findings.json"
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return 0
        started = atlas_db.run_started_at(conn, rid)
        if started is None:
            return 0
        if not _tests_executed_this_run(conn, session_id, started, transcript_path):
            return 0
        data = json.loads(findings.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("findings", [])
        count = 0
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            if str(item.get("status", "")).lower() != "verified":
                continue
            when = _parse_iso_epoch(item.get("verified_at"))
            if when is None:
                continue  # an undated entry cannot be proven to belong to this run
            if when >= started:
                count += 1
        return count
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()


def _unpaired_implementer_dispatches(session_id: str) -> int:
    """(g) Implementer dispatches this run with no verifier to check them, via
    atlas_db.unpaired_implementer_dispatches for the current-or-latest run.
    Fail-open to 0: any atlas_db import or DB error means condition (g) silently
    passes -- the gate must never crash a session over observability I/O."""
    conn = None
    try:
        import atlas_db

        conn = atlas_db.connect()
        rid = atlas_db.current_run_id(conn, session_id) or atlas_db.latest_run_id(
            conn, session_id
        )
        if rid is None:
            return 0
        return atlas_db.unpaired_implementer_dispatches(conn, rid)
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()


# --------------------------------------------------------------------------
# (n) status header, (o) phased todo, (p) colony channel -- the contract-
# visibility conditions. contracts/operating-contract.json is the single source
# for the phase ids/glyphs, the header pattern, the required phases and the
# kill-switch names. (o), (p) and (s) are one-shot per session (marker file,
# O_EXCL); (n) re-blocks every header-less Stop up to the loop cap. Each is
# switchable off and fails open on any error or missing input.
# --------------------------------------------------------------------------

# Per-session markers: "already blocked once" for (o)/(p), and the "seen-<letter>"
# ones that shorten a repeat block. Tests point this at a temp dir in
# process (like recall_gate.GATE_MARKER_DIR) or via ATLAS_CONTRACT_GATE_DIR for
# the subprocess-level tests.
CONTRACT_GATE_MARKER_DIR = os.environ.get("ATLAS_CONTRACT_GATE_DIR") or os.path.join(
    tempfile.gettempdir(), "atlas-contract-gate"
)

_CONTRACT_PATH = (
    Path(os.path.abspath(__file__)).parents[1] / "contracts" / "operating-contract.json"
)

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
        doc = json.loads(_CONTRACT_PATH.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else None
    except (OSError, ValueError):
        return None


def _switch_off(name: str) -> bool:
    """True when the kill-switch env var `name` is explicitly off/0/false.
    Unset or empty leaves the condition enabled (ATLAS_GATE=off, handled in
    main(), disables every condition at once)."""
    return atlas_env.knob_off(name)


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
        CONTRACT_GATE_MARKER_DIR,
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
        os.makedirs(CONTRACT_GATE_MARKER_DIR, exist_ok=True)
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
        m = parse_status_header(text)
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
        return parse_status_header(text, contract) is None
    except Exception:
        return False


def _reply_is_blocked(data: dict) -> bool:
    """True when the main-thread reply's status header says `blocked` (phase word, or the blocked glyph).
    Never raises; False for a sidechain, a missing/non-string reply or a headerless one."""
    try:
        text = data.get("last_assistant_message")
        if _payload_is_sidechain(data) or not isinstance(text, str):
            return False
        m = parse_status_header(text)
        return bool(m) and m.group(1) == "blocked"
    except Exception:
        return False


def _run_paths_for(session: str, root: Path) -> list:
    """The files this run wrote, as `evaluate` computes them (events + shell-changed code)."""
    try:
        paths = _run_written_paths(session, root)
        return paths + [p for p in _shell_changed_code(root, session) if p not in paths]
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
        return parse_status_header(text) is not None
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
        m = parse_status_header(text, contract)
        # Group 1 is the phase word, glyph-first or phase-first.
        if not m or m.group(1) != "done":
            return ""
        running = sum(
            1
            for t in data.get("background_tasks") or []
            if isinstance(t, dict)
            and str(t.get("type", "")).lower() in _IN_FLIGHT_DISPATCH_TYPES
            and str(t.get("status", "")).lower() not in _TERMINAL_TASK_STATUSES
        )
        transcript = str(data.get("transcript_path") or "")
        open_todos = _open_work_count(transcript, root, session)
        if not running and not open_todos:
            return ""
        parts = []
        if running:
            parts.append(f"{running} running agent(s)")
        if open_todos:
            parts.extend(_open_work_words(transcript, root, session, open_todos))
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
            _record_analytics("decision.verify.skip")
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
            _record_analytics("decision.verify.pass")
            return ""
        blocking = done_claim.blocking_findings(result, mode)
        if mode == "shadow" or (mode == "auto" and not blocking):
            _record_analytics("decision.verify.block-would")
            return ""
        if (
            not blocking
            and not atlas_env.knob_off("ATLAS_DECISION")
        ):
            import prompt_decision

            verdict = prompt_decision.verify_reply(text)
            if (
                verdict is not None
                and verdict[1] >= prompt_decision.VERIFY_CLEAR_OBSERVED_MIN
            ):
                _record_analytics("decision.verify.cleared")
                return ""
        _record_analytics("decision.verify.block")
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
            "  (n) still open: first line of your final reply must be `%s`. Re-send, then retry Stop."
            % template
        )
    phases = ", ".join(
        str(p.get("id"))
        for p in ((contract or {}).get("phases") or [])
        if isinstance(p, dict)
    )
    return (
        "  (n) Status header missing: the first non-empty line of your final reply "
        "must be `%s`. Phases: %s. -> Re-send the reply with that line first and "
        "nothing else changed, then retry Stop."
        % (template, phases or "see contracts/operating-contract.json")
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
        "  (o) Phased todo: this run shipped code, but this session's todo items do "
        f"not cover the required phase(s): {', '.join(missing)}. A phase rides on an item either as its "
        f"`phase` field (omp todo phases) or as a `{prefix}` content prefix (Claude "
        f"TodoWrite), for example `[{missing[0]}] <step>`. Re-tag the steps already on "
        "your todo list with that prefix in TodoWrite and retry Stop; do not add a copy of "
        "a step per phase. Mark an item "
        "completed only for work this run actually did and checked; never tick a "
        "phase to satisfy this check. (This check blocks once per session.)"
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
    role = _role_name(agent_type)
    return bool(role) and role not in CLOSING_ROLES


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
        recs = _team_records(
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

        recs = _team_records(root, session_id, started)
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
            "SELECT agent_type FROM dispatches WHERE run_id=?", (rid,)
        ).fetchall()
        return sum(
            1
            for (agent_type,) in rows
            if _is_working_role(agent_type)
            and _role_name(agent_type) not in READ_ONLY_ROLES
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
    import shutil

    return shutil.which("tmux") is not None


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
        count = _inprocess_working_dispatches(session_id)
        if count is None or count < 2 or not _tmux_available():
            return None, False
        if _team_records(root, session_id, started):
            return None, False
        return count, _switch_off(_SWITCH_TEAM)
    except Exception:
        return None, False


def _team_reason_part(count: int) -> str:
    mux = SCRIPTS_DIR / "atlas_mux.py"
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
        f'`python3 "{SCRIPTS_DIR / "atlas_todo.py"}" note --owner <worker> --to lead "<summary>"`, '
        "then retry Stop. (This check blocks once per session.)\n"
        f'     (p) try: python3 "{SCRIPTS_DIR / "atlas_todo.py"}" note --owner <worker> '
        '--to lead "<worker summary>"'
    )


def _cli():
    raise SystemExit(atlas_hook_guard.run_hook("completion_gate", main))
