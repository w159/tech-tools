# mod-activity: mod lead lane shows waiting: <bg task> or gate open: (letters) and band reads working until the task ends and the gate passes

- id: mod-activity
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T15:47:55+00:00

## Evidence
- verifier-ed55 verified with caveats; mod/host/lead-wait.test.ts 7 pass; bun test omp mod 4893 pass (2 unrelated fails under r1)

## Reproduction
cd plugins/atlas && bun test mod/host/lead-wait.test.ts

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
