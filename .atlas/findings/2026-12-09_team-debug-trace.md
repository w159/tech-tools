# team-debug-trace: ATLAS_TEAM_DEBUG trace: tsc adds 12 new errors (atom key teamTrace not in types/index.d.ts)

- id: team-debug-trace
- status: rejected
- verified_by: atlas:verifier
- verified_at: 2026-12-09T08:46:21+00:00

## Evidence
- plugins/atlas/mod/host/team-trace.ts:10; plugins/atlas/types/index.d.ts:193 key union lacks teamTrace

## Reproduction
merged both worktrees into /tmp/vf6f40, cd plugins/atlas && bunx tsc -p mod --noEmit (main tree baseline 3 errors; merged shows 12 extra in team-trace.ts); bun test mod 4018 pass 0 fail; atlas_mod_gate PASS

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
