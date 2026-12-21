# ratchet-count-attribution: Test ratchet files no pass count when one shell call chains two summary-capable commands

- id: ratchet-count-attribution
- status: verified
- verified_by: lead
- verified_at: 2026-12-18T21:12:44+00:00

## Evidence
- replay of today's call (pytest ; gate.sh commit ; echo): 2 summary segments, so no count; gate alone and piped pytest: 1; test_atlas_quality.py 23 passed (2 new tests failed with the fix reverted); gate.sh full exit 0, 265s

## Reproduction
none recorded

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
