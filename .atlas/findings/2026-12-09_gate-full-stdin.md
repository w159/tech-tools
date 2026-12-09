# gate-full-stdin: gate.sh full no longer waits on an open stdin

- id: gate-full-stdin
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T18:53:02+00:00

## Evidence
- implementer-bffa: with stdin held open 25 s, full finished 5 steps by 15 s; 404 tests passed

## Reproduction
(sleep 25 | bash scripts/gate.sh full) prints versions at once

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
