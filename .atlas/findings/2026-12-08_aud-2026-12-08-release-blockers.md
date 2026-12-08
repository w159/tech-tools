# AUD-2026-12-08-release-blockers: Branch ship blockers fixed: mod atoms imported (live load FAIL->PASS), stale armada bundles, herdr gate leftovers, cipp client-id test, programmer __version__

- id: AUD-2026-12-08-release-blockers
- status: verified
- verified_by: lead
- verified_at: 2026-12-08T13:45:16+00:00

## Evidence
- atlas_mod_gate.py --live --require-live: PASS 4/0
- bun test mod omp: 4835 pass 0 fail
- armada tests 47 passed
- test_connectors_wiring 11 passed

## Reproduction
python3 plugins/atlas/scripts/atlas_mod_gate.py --live --require-live

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
