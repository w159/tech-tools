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
running `shell` or `monitor` task silences it the same way when the reply's
header names a phase other than `done` (`_has_running_background_job`); a
reply with no header lets only a lone open-todos (i) failure through. Two
conditions are about the reply itself and are checked even then: (n) and (r).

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
  (x) also covers the idle turn: a phase-ledger session ends with a header that is not `done`/`blocked`, no
      `DECISION NEEDED:` line, and no team, dispatch or background job running. Blocks once
      per turn; off with ATLAS_PHASE_GATE=off; workers and sidechains exempt.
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
import hashlib  # noqa: F401
import json
import os
import re
import subprocess  # noqa: F401
import sys
import tempfile
import time
from datetime import datetime, timezone  # noqa: F401
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import atlas_env  # noqa: E402
import atlas_hook_guard  # noqa: E402
from atlas_db import is_uri_path  # noqa: E402, F401

sys.path.insert(0, os.path.dirname(__file__))
from docs_drift import docs_drift as _docs_drift  # noqa: E402
from docs_drift import find_root as _find_root  # noqa: E402
from docs_drift import git_changed_paths as _git_changed_paths  # noqa: E402, F401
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

# Gate groups live in sibling modules; re-exported so importers and tests keep using this module.
from gate_evidence import (  # noqa: E402, F401
    _CMD_PREFIX_RE, _EVIDENCE_TEST_RE, _FINDINGS_WHY, _GATE_FAULTS, _NOT_INDEPENDENT,
    _SHAPING_RE, _VERIFIER_ROLES, _canon_cmd, _canon_segments, _check_evidence,
    _check_findings, _check_nonempty, _docs_letters, _evidence_test_commands,
    _faults_notice, _finding_independent, _load_board_strict, _log_gate_fail_open,
    _norm_cmd, _parse_iso_epoch, _passing_shell_commands, _record_gate_fault,
    _run_started_at, _unshape, _verifier_backing, parse_status_header,
)
from gate_docs_todos import (  # noqa: E402, F401
    _LEDGER_RE, _board_open_todos, _check_changelog, _check_readme, _check_roadmap,
    _check_roadmap_reconciled, _delegation_exempt, _docs_moved_in_git,
    _docs_name_violations, _has_ledger_line, _has_todo_plan, _is_delegation_code,
    _latest_transcript_todos, _ledger_counts, _ledger_open_todos, _leftover_worktrees,
    _nondocs_changed, _open_todos, _open_work_count, _open_work_words, _own_worktree,
    _roadmap_done_items, _roadmap_done_lines, _run_used_worktrees,
    _session_worktree_paths, _solo_mode, _target_exists,
)
from gate_delegation import (  # noqa: E402, F401
    TEAM_IN_FLIGHT_MAX_AGE_S, _IN_FLIGHT_DISPATCH_TYPES, _TERMINAL_TASK_STATUSES,
    _abs_path, _accept_ledger, _accepted_path, _has_in_flight_dispatch,
    _has_running_background_job, _missing_delegation, _other_session_writes,
    _code_elsewhere_in_git, _row_touched_since, _shell_changed_code, _shell_dirty_edits,
    _shell_dirty_edits_uncached, _team_in_flight, _teams_in_flight,
    _unmerged_reason_part, _unmerged_worker_branches, _unwatched_teams,
    _closeout_reason,
)
from gate_block_loop import (  # noqa: E402, F401
    BLOCK_LOOP_LIMIT, _IDLE_SCAN_BYTES, _block_loop_exhausted, _block_loop_limit,
    _block_loop_notice, _block_loop_reset, _block_loop_state, _clear_concession,
    _conceded, _gate_block_snippet, _git_fallback_paths, _idle_repeat,
    _idle_since_last_block, _note_loop_allowed, _print_decision, _record_gate_block,
    _run_written_paths, _session_is_orchestrating,
)
from gate_test_credit import (  # noqa: E402, F401
    _TEST_RUNNER_RE, _result_failed, _test_run_credit, _test_verified_this_run,
    _tests_executed_this_run, _transcript_test_commands,
    _unpaired_implementer_dispatches,
)
from gate_contract_team import (  # noqa: E402, F401
    CLOSING_ROLES, READ_ONLY_ROLES, _AWAIT_LETTERS, _SWITCH_COLONY,
    _SWITCH_DECISION_VERIFY, _SWITCH_DONE, _SWITCH_DONE_CLAIM, _SWITCH_HEADER,
    _SWITCH_PHASES, _SWITCH_TEAM, _SWITCH_WATCH, _VERIFY_MIN_CHARS,
    _colony_channel_used, _colony_reason_part, _colony_workers_dispatched,
    _contract_block_used, _contract_doc, _contract_marker, _decision_verify_reason,
    _done_claim_mode, _done_claim_reason, _header_reason_part,
    _inprocess_working_dispatches, _is_worker_session, _is_working_role, _item_phase,
    _mark_contract_block, _missing_required_phases, _payload_is_sidechain,
    _phases_reason_part, _repeat_letters, _reply_awaits_user, _reply_has_header,
    _reply_is_blocked, _reply_lacks_header, _role_name, _run_dispatch_count,
    _run_paths_for, _status_header_would_block, _switch_name, _switch_off, _team_gate,
    _team_reason_part, _team_records, _tmux_available, _yield_to_user,
)


_SHELL_MEMO: dict | None = None  # set by main(): one `git status` per Stop


_WT_SCRIPT = SCRIPTS_DIR / "atlas_wt.py"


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
            "  (a) No files under .atlas/evidence/.\n"
            "  -> Run the project's test command and save its output as a file under .atlas/evidence/.",
        )
    if missing_b:
        emit(
            "b",
            "  (b) .atlas/.run/findings.json has no entry with status verified.\n"
            f'  -> python3 "{SCRIPTS_DIR / "atlas_finding.py"}" --id <stage> '
            "--status verified --title '<one line>' --evidence '<test id>' "
            "--reproduction '<exact command>'"
            + _FINDINGS_WHY["text"],
        )
    if missing_c:
        emit(
            "c",
            "  (c) docs/CHANGELOG.md is empty.\n"
            "  -> Append a dated entry under Recent in docs/CHANGELOG.md.",
        )
    if missing_d:
        emit(
            "d",
            "  (d) docs/ROADMAP.md is empty.\n"
            "  -> Write docs/ROADMAP.md with shipped, in-flight and planned work.",
        )
    if missing_e:
        emit(
            "e",
            "  (e) README.md at the project root is empty.\n"
            "  -> Write a root README.md describing the project and how to run it.",
        )
    if drift:
        emit(
            "f",
            "  (f) Docs drift: non-docs files changed this run but docs/CHANGELOG.md "
            "is not in the diff.\n"
            "  -> Add a dated entry for this change to docs/CHANGELOG.md, then retry Stop.",
        )
    if unverified > 0:
        emit(
            "g",
            f"  (g) {unverified} implementer dispatch(es) shipped code with no passing test "
            "run or verified finding.\n"
            f'  -> Run the project test gate, then: python3 "{SCRIPTS_DIR / "atlas_finding.py"}" --id <stage> '
            "--status verified --title '<one line>' --evidence '<test id>' "
            "--reproduction '<command>'",
        )
    if git_error:
        emit(
            "f",
            "  (f/g) Could not verify docs drift or verifier coverage: git is "
            f"unavailable, so the gate cannot inspect the run's diff ({git_error}). The "
            "gate must not let unverified code ship on the assumption that "
            "nothing changed.\n"
            "  -> Run `git status` here, fix whatever it reports, then retry Stop.",
        )
    if roadmap_not_reconciled:
        emit(
            "h",
            "  (h) ROADMAP reconciliation: docs/ROADMAP.md contains items with "
            'status "done" that should have been moved to CHANGELOG.md with a '
            "date and evidence citation.\n"
            f'  -> python3 "{SCRIPTS_DIR / "atlas_roadmap.py"}" reconcile',
        )
    if missing_plan:
        emit(
            "k",
            "  (k) No plan was ever made: this run shipped code with zero items on "
            "every plan surface (no TodoWrite call, no board items, no LEDGER line).\n"
            f'  -> python3 "{SCRIPTS_DIR / "atlas_todo.py"}" set '
            '\'[{"content":"<step>","status":"completed"}]\' '
            f"--session {session_id or '<session_id>'}",
        )
    if open_todos > 0:
        emit(
            "i",
            f"  (i) {open_todos} todo item(s) still open.\n"
            "  -> Mark each one completed (or dropped, saying why in your reply), then retry Stop.",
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
            "<YYYY-MM-DD>_<slug>.\n"
            "  -> `git mv` each to that form, then run "
            f'python3 "{SCRIPTS_DIR / "lint_docs_names.py"}"',
        )
    if missing_delegation:
        files = ", ".join((delegation_paths or [])[:6])
        named = f" Triggering files: {files}." if files else ""
        emit(
            "m",
            "  (m) Unchecked change: this run changed non-docs code in the main thread and nothing has "
            "checked it: no green test run and no subagent."
            + named
            + "\n  -> Run the project's test command; a green exit clears (m), then retry Stop. "
            "No test can show it: dispatch one atlas:verifier.",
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
        + "\n\nIf the work is not done, say what is unverified and the command that would verify it."
    )


def _ablate(root: Path, session: str, letter: str, ok: bool) -> bool:
    """R016: a failing condition `letter` rides the lesson-trials randomized on/off split. In the off arm
    (or once retired for showing no effect) it passes instead of blocking. Passing conditions never enter
    the trial; no `.atlas/`, no session, a worker, or any fault leaves the verdict untouched.
    Opt-in (ATLAS_GATE_ABLATION=on): a gate must never open by accident, so enforcement is the default."""
    if ok or not session or os.environ.get("ATLAS_GATE_ABLATION") != "on" or not (root / ".atlas").is_dir():
        return ok
    try:
        import atlas_trials
        import worker_inbox

        if worker_inbox.is_worker_env():
            return ok
        return not atlas_trials.gate_on(root, session, "gate-" + letter)
    except Exception:
        return ok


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
    ok_e = _ablate(root, session, "e", ok_e)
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
        nv for nv in _docs_name_violations(root, str(data.get("session_id") or "")) if _target_exists(nv[0], root)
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


# The Stop verdict of this invocation, written for the card (mod/ui/gates.ts reads it through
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


def _phase_ahead_reason(data: dict, root: Path, session: str) -> str:
    """(x) The header names a phase ahead of the signed phase ledger, or the ledger
    signature fails. Empty when there is no ledger, the header is `blocked` or behind,
    the switch ATLAS_PHASE_GATE is off, or anything here raises (fail open)."""
    try:
        if atlas_env.knob_off("ATLAS_PHASE_GATE"):
            return ""
        import atlas_phase  # scripts/ is on sys.path above

        doc, status = atlas_phase.load_checked(str(root), session)
        if status == "absent":
            return ""
        if status == "tampered":
            return ("BLOCK (x) - the phase ledger signature does not verify; "
                    "the owner must reset it.")
        m = parse_status_header(str(data.get("last_assistant_message") or ""))
        if m is None:
            return ""
        head = m.group(1).strip().lower()
        if head != "done" and _is_waiting(data, root):
            return ""  # a question or a running job claims nothing: do not cost a reply over its label
        order = ["research", "theory", "test", "validate", "implement", "verify", "done"]
        if status == "lost":  # the ledger file is gone: the next hook call re-creates it at research
            if head not in order or head == "research":
                return _idle_turn_reason(data, root, head)
            return (f"BLOCK (x) - the header says `{head}` but the phase ledger is at `research` "
                    "(the ledger file is missing and resets to research). Correct the header to `research`.")
        shown = atlas_phase.display_phase(doc)  # docs displays as verify
        if head not in order or shown not in order or order.index(head) <= order.index(shown):
            return _idle_turn_reason(data, root, head)
        # miss can carry the ledger's free text (the named check command, edit seat names):
        # strip backticks and newlines and clip what is missing to 80 chars, the way rule (t) clips its command.
        # The fix is a command to run, so it is clipped far later: half a script path cannot be run.
        rows = atlas_phase.outstanding(
            str(root), doc, head, head in ("verify", "done") and _changed_code(root, session) is False) or [atlas_phase._pending(str(root), doc)]
        miss = [[re.sub(r"[`\r\n]+", " ", str(s))[:n] for s, n in zip(row, (80, 400))] for row in rows]
        return (f"BLOCK (x) - the header says `{head}` but the phase ledger is at `{shown}` "
                f"(missing: {'; '.join(m[0] for m in miss)}). Correct the header to `{shown}`, or supply it: "
                f"{'; then '.join(m[1] for m in miss)}.")
    except Exception as exc:  # a broken ledger library must never block a Stop
        atlas_hook_guard.fault("completion_gate", exc)
        return ""


def _reopen_for_shell_edits(data: dict, root: Path, session: str) -> None:
    """A new task after `done` whose code was written through the shell met no edit gate: start its ledger here."""
    import atlas_phase

    if not atlas_phase.waits_for_next_task(atlas_phase.load_checked(str(root), session)[0]):
        return
    dirs, exts = _delegation_exempt() or ((), ())
    since = _shell_dirty_edits(root, session)  # dirty paths that changed since the last Stop this gate allowed
    if any(_is_delegation_code(p, dirs, exts, root) for p in since):
        import phase_gate

        phase_gate.reopen_for_next_task(data, str(root), session)


def _changed_code(root: Path, session: str) -> bool | None:
    """This session changed product code, through an edit tool or the shell, committed or not. None when that
    cannot be judged: such a session keeps the full path."""
    try:
        import atlas_scope

        if any(atlas_scope.is_target_code(p, str(root)) for p in _run_paths_for(session, root)):
            return True
        elsewhere = _code_elsewhere_in_git(root, session)
        return None if elsewhere is None else bool(elsewhere)
    except Exception:  # noqa: BLE001
        return None


def _settle_phase(data: dict, root: Path, session: str) -> None:
    """Move the ledger up to the header's phase through every phase whose artifact exists (atlas_phase.settle),
    so a Stop is refused for a missing artifact and never for a missing `advance` call. Fail-open."""
    try:
        m = parse_status_header(str(data.get("last_assistant_message") or ""))
        if atlas_env.knob_off("ATLAS_PHASE_GATE") or _is_worker_session() or _payload_is_sidechain(data):
            return
        import atlas_phase
        import phase_gate

        if atlas_phase.load_checked(str(root), session)[1] != "ok":
            return
        _reopen_for_shell_edits(data, root, session)  # before the note: a finished task restarts, it is not widened
        code = _changed_code(root, session)
        if code:  # noted on every Stop, header or not, so a later quiet turn cannot forget it
            atlas_phase.hook_note_code(str(root), session)
        if m is None:
            return
        head = m.group(1).strip().lower()
        phase_gate.catch_up(data, str(root), session, head, code is False and head in ("verify", "done"))
    except Exception as exc:  # noqa: BLE001 -- a broken ledger library must never block a Stop
        atlas_hook_guard.fault("completion_gate", exc)


def _changelog_note(data: dict, root: Path, session: str) -> str:
    """The (f) condition named inside an (x) block of a `done` claim, so one refusal lists both."""
    with contextlib.suppress(Exception):
        m = parse_status_header(str(data.get("last_assistant_message") or ""))
        if (m and m.group(1).strip().lower() == "done" and (root / "docs").is_dir()
                and _docs_drift(_run_written_paths(session, root))
                and not _docs_moved_in_git(root, _run_started_at(session))):
            return " `done` also needs (f): a dated entry for this change in docs/CHANGELOG.md."
    return ""


def _is_waiting(data: dict, root: Path) -> bool:
    """The turn ended on a question to the owner, or with a job or an agent still running."""
    return (
        "DECISION NEEDED:" in str(data.get("last_assistant_message") or "")
        or _has_running_background_job(data)
        or _has_in_flight_dispatch(data, root)
    )

def _idle_turn_reason(data: dict, root: Path, head: str) -> str:
    """(x) The header names a live phase but nothing is running and no decision is asked: it looks busy
    and is not. A stop_hook_active continuation passes, so it blocks once per turn."""
    if (
        head in ("done", "blocked")
        or data.get("stop_hook_active")
        or _payload_is_sidechain(data)
        or _is_worker_session()
        or _is_waiting(data, root)
    ):
        return ""
    return (f"BLOCK (x) - nothing is running and the header says {head}: continue the work now, "
            "or end with `done`, `blocked`, or a `DECISION NEEDED:` question")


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
    ({"sessions": {sid: {blocked, letters, at, why?, open?}}}, newest 20 kept; `why`: the
    refusal in plain words when the gate knows them; `open`: the names of what is still open). Only into an existing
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
        # What is still open in words, also after the loop cap let the Stop through: the panels must not call that accepted.
        still_open = list(letters) or _STOP.get("conceded")
        if still_open:
            sessions[session]["open"] = [_CONDITION_NAMES.get(x, x) for x in still_open]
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
    on a green final run, and return the one terminal line ("" when unscored).
    A Stop let through with a condition still open is not one: main() records it."""
    if _STOP.get("conceded"):
        return ""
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
        _settle_phase(data, root, session)
        if not _session_is_orchestrating(session):
            # (x) needs only the ledger, so an unflagged session that has one is held
            # to it too; no ledger returns "" and a plain chat is never blocked.
            # Workers are exempt (the lead owns the phase). Same loop cap as the
            # orchestrating path.
            phase_reason = "" if _is_worker_session() else _phase_ahead_reason(data, root, session)
            if phase_reason:
                count, loop_exhausted = _block_loop_state(session, ["x"], continuation)
                if loop_exhausted:
                    _note_loop_allowed(count, ["x"])
                else:
                    _record_gate_block(session, ["x"])
                    _STOP["letters"] = ["x"]
                    _record_analytics("gate.x.block")
                    notice = _block_loop_notice(count, ["x"])
                    if notice:
                        phase_reason += "\n" + notice
                    _print_decision({"decision": "block", "reason": phase_reason})
                    return 0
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
        # (x) shares the (r) loop cap: the header cannot run ahead of the ledger.
        phase_reason = _phase_ahead_reason(data, root, session)
        if phase_reason:
            phase_reason += _changelog_note(data, root, session)
            count, loop_exhausted = _block_loop_state(session, ["x"], continuation)
            if loop_exhausted:
                _note_loop_allowed(count, ["x"])
            else:
                _record_gate_block(session, ["x"])
                _STOP["letters"] = ["x"]
                _record_analytics("gate.x.block")
                notice = _block_loop_notice(count, ["x"])
                if notice:
                    phase_reason += "\n" + notice
                _print_decision({"decision": "block", "reason": phase_reason})
                return 0
        # (y) close-out: a `done` header while agent-made branches/worktrees remain open.
        # Same loop cap as the rest; ATLAS_WT_GATE=off and worker seats are handled inside.
        closeout_reason = _closeout_reason(data, root, session)
        if closeout_reason:
            count, loop_exhausted = _block_loop_state(session, ["y"], continuation)
            if loop_exhausted:
                _note_loop_allowed(count, ["y"])
            else:
                _record_gate_block(session, ["y"])
                _STOP["letters"] = ["y"]
                _record_analytics("gate.y.block")
                notice = _block_loop_notice(count, ["y"])
                if notice:
                    closeout_reason += "\n" + notice
                _print_decision({"decision": "block", "reason": closeout_reason})
                return 0
        header = parse_status_header(str(data.get("last_assistant_message") or ""))
        # A running shell/monitor job under a non-`done` header is a lead waiting
        # (a Monitor on `atlas_mux.py wait` outlives the members' exit notes);
        # blocking only forces another reply. Ceiling: a job that never exits
        # (`tail -f`) keeps the gate quiet until the lead claims `done`.
        waiting_on_job = (
            header is not None
            and header.group(1).strip().lower() != "done"
            and _has_running_background_job(data)
        )
        if waiting_on_job or _has_in_flight_dispatch(data, root):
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
                        f"(w) Team {', '.join(unwatched)} is running and nothing waits on it.\n"
                        # One call per team: chaining `wait A ; wait B` leaves B unwatched until A ends (2026-11-25).
                        + "  -> Run in the foreground (Bash timeout 180000), repeat until the team finishes"
                        + (", one call per team, never chained with ;: " if len(unwatched) > 1 else ": ")
                        + " ".join(
                            (f"({i}) " if len(unwatched) > 1 else "") + f'python3 "{mux}" wait --team {t} --max-s 120'
                            for i, t in enumerate(unwatched, 1)
                        )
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
                        f"exit {result['exit']}. -> Fix the failure; the next Stop re-runs it.\n"
                        + "\n".join(result["tail"].strip().splitlines()[-12:])
                        + "\n"
                    )
                elif not skip_shortcut:
                    shortcut_note = True
                    rerun_note = (
                        "[atlas] Definition-of-done letters a, b, g, k, m and o are open.\n"
                        "-> Run the project's tests once with Bash as one plain command (e.g. `python3 -m pytest -q`, "
                        "`npm test`, `go test ./...`, `swift test`, `bash scripts/gate.sh`; not chained or piped), then Stop again: "
                        "the gate re-runs it and a green exit clears them.\n"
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


def _cli():
    raise SystemExit(atlas_hook_guard.run_hook("completion_gate", main))
