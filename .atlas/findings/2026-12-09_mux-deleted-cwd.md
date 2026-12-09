# mux-deleted-cwd: run-worker survives a deleted pane cwd: plugin-dir probe takes the run root; cwd reset to root

- id: mux-deleted-cwd
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T15:41:17+00:00

## Evidence
- .atlas/evidence/2026-12-09_mux-deleted-cwd.txt: new test fails on old code, 442 passed with mux suites + contract

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_mux_deleted_cwd.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
