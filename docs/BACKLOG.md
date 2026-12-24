# Backlog: the Pi surface

Work items for the improvement loop, most important first within each group. Effort: S under half a day of review and
change, M one iteration, L several. Owner is the subagent or person holding the item; none are assigned until the first
iteration is approved. Product-wide plans stay in `docs/ROADMAP.md`.

Evidence was read in the working tree on 2026-12-23. Items that say "reproduce first" have not been seen failing here.

## Now

| ID | Title | Why | Effort | Owner | Evidence |
|---|---|---|---|---|---|

## Next

| ID | Title | Why | Effort | Owner | Evidence |
|---|---|---|---|---|---|
| P-09 | Confirm lesson trials count | The credit bug is fixed and tested, but the ledger still shows 0 runs on all 8 lessons until a real project session ends | M | - | `plugins/atlas/hooks/ingest_session.py:205` |
| P-12 | Show a visible line when a UI part fails | Overlay errors are swallowed and load failures go only to stderr | M | - | `pi/overlay.ts` `open()`; `pi/index.ts` `optional()` |
| P-14 | Say what to do about a failing gate | The band names the gate but gives no next step | S | - | `pi/band.ts:57-60` |

## Later

| ID | Title | Why | Effort | Owner | Evidence |
|---|---|---|---|---|---|
| P-19 | Replace fixed sleeps in tests | A 2.2 s sleep is the likely cause of a test that failed once | S | - | `pi/agents.test.ts:183`; `pi/live.test.ts:62` |
| P-20 | Test command routing directly | No test imports `pi/routing.ts` | S | - | imports in `pi/*.test.ts` |
| P-21 | Make run lookup read-only | Looking up a run also deletes folders older than 14 days | S | - | `pi/runs.ts` `findRuns()` |
| P-22 | Reuse the builder outside a project | Without `.atlas`, the snapshot builder is rebuilt every 1.5 s | S | - | `pi/live.ts` `publish()` |
| P-23 | Reject a bad agent timeout | A negative value stops every agent at once | S | - | `pi/agents.ts:69` |
| P-24 | Keep the start of long error output | Only the last 4,000 characters of stderr are kept | S | - | `pi/agents.ts:120` |
| P-25 | Document the missing settings | The README omits `ATLAS_PI_AGENT_TIMEOUT_S`, `ATLAS_PI_BIN`, `ATLAS_HOME` and `ATLAS_ENV_FILE` | S | - | `pi/README.md`, Switches |
| P-26 | Score a red then green run as green | A session that ended on a passing test was still scored "1 failed", 60/100. Reproduce first | S | - | seen in a live Pi run, 2026-12-23; `plugins/atlas/scripts/atlas_quality.py:316` |
| P-27 | Count edits made by workers and shell commands as unproven | The proof pill sees only the lead's own edits and checks | M | - | `pi/proof.ts` |

## Done on `atlas/pi-ui` (2026-12-23)

The first survey is kept as history; the proof is in the commits and tests of that branch.

| ID | Title |
|---|---|
| P-01 | Put the finished Pi UI on a branch |
| P-02 | Stop agents when Pi quits |
| P-03 | Refuse to resume a finished run |
| P-04 | Never lose a long report |
| P-05 | Settle the footer and tool-row overlap |
| P-06 | Typecheck `pi/` in the gate |
| P-07 | Autocomplete for agents, teams and findings |
| P-08 | Agents screen |
| P-10 | Say why a code mode was refused |
| P-11 | Hide secrets outside the TUI |
| P-13 | Mark stale state |
| P-15 | Allow reads that mention a transcript |
| P-16 | Count one script as one action |
| P-17 | Show the panel shortcut |
| P-18 | Mouse support in the panel |
