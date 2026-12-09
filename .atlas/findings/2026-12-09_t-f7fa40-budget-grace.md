# t-f7fa40-budget-grace: Budget-expired worker: warned, grace, salvage patch, then kill

- id: t-f7fa40-budget-grace
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-09T12:02:25+00:00

## Evidence
- plugins/atlas/scripts/atlas_mux.py:1651-1740; test_atlas_mux_hardening.WorkerRun 7 OK; mux suites 299 OK

## Reproduction
cd plugins/atlas/scripts && python3 -m unittest test_atlas_mux test_atlas_mux_more test_atlas_mux_hardening

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
