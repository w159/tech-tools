# AUD-2026-12-07-fallow-introduced: Branch fallow-introduced findings cut from 17 to 1 (dead exports, function splits, shared atoms)

- id: AUD-2026-12-07-fallow-introduced
- status: verified
- verified_by: lead
- verified_at: 2026-12-07T19:14:17+00:00

## Evidence
- fallow audit --base 4f82df8e: introduced 52 -> 36 (branch 17 -> 1, other session 35); bun mod omp 4832/1 (sidebar golden); contract 138 passed

## Reproduction
cd plugins/atlas && bun test mod omp

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
