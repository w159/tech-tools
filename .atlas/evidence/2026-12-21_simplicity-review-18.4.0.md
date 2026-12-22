# Simplicity review of 039c7dab (atlas 18.4.0): code the change does not need

Read-only review of `git show 039c7dab -- plugins/atlas scripts pi` (non-test code). Callers checked with
`git grep`. No edits made. Ordered by lines saved. All under `plugins/atlas/` unless a path says otherwise.

| # | Where | What | Replacement | Lines |
|---|---|---|---|---|
| 1 | `hooks/phase_gate_pre.py:108-124` `_segments` | Second shlex shell splitter. `hooks/bash_advisor.py:356` `_command_segments` already does it, is shared with fallow_gate, keeps quoted text and redirect tokens, and bounds large commands. Callers: `_shell_tamper`, `_globs_key` only. | `list(bash_advisor._command_segments(cmd))`. Unverified: the unbalanced-quote fallback differs, so run `test_phase_gate_pre.py` with it first. | ~15 |
| 2 | `hooks/gate_evidence.py:346-358` `_swift_no_run` (and `import shlex`) | Single-caller wrapper that re-finds `swift test` and re-splits a command `_canon_segments` already produced. | In `_evidence_test_commands`, `cmd.partition("swift test")[2].split()` passed to `gate_rerun.swift_runs_nothing` when `swift test` is in `cmd`. Loses quoted-argument and case-insensitive handling. | ~10 |
| 3 | `scripts/atlas_git.py:1262-1267` | `try/except ImportError` plus `getattr(atlas_phase, "owner_go_ahead", None)`: speculative. Both files ship together. It also fails open: no function, no owner check. | `import atlas_phase` and `if not atlas_phase.owner_go_ahead(...)`. Delete `scripts/test_atlas_git_finish.py` `test_allow_keeps_old_behavior_without_the_function`. | ~5 + test |
| 4 | `hooks/session_boot_core.py:1644-1650` | Pi copy of the whole posture line set above at ~1627. | Build the shared sentences once, swap only the routing sentence. Another team is editing this file now. | ~3 |
| 5 | `scripts/gate.sh:124-125` (repo root) | `compgen` guard for "no pi test exists yet". `pi/` has three test files. Dead branch. | `bun_pi() { need bun && bun test ./pi; }` | 3 |
| 6 | `hooks/phase_gate_pre.py:35` `_WRITE_REDIRECT` | Dead: the commit removed its only use. | Delete. | 1 |
| 7 | `hooks/gate_rerun.py:111` | `"--list-tests", "-l", "--show-codecov-path"` added to `_INELIGIBLE_FLAGS`. Redundant for swift (`_SWIFT_NO_RUN` has all three), and it applies to every runner: **`pytest -l` (show locals) is now rejected as a run that proves nothing** (`normalize("pytest -l")` returns None). | Delete the line. | 1 |
| 8 | `scripts/atlas_phase.py:307` `_READ_ONLY_ROLES` | Another read-only role list. `scripts/atlas_todo.py:2468` `READ_ONLY_ROLES` is the same plus `ui-runtime-tester`. | `atlas_todo.READ_ONLY_ROLES` (lazy import). Adds `ui-runtime-tester`, which never edits. | 1 |

Item 7 is a behavior bug, not only surplus: a real `pytest -l` run is not re-run or credited.

Not a deletion, for the Pi team: `pi/agents.ts:150` sets `ATLAS_LEAD_SESSION` while `pi/hooks.ts:147` reads
`ATLAS_PI_LEAD_SESSION`; nothing in the tree reads `ATLAS_LEAD_SESSION`.
