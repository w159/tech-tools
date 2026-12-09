# audit-fix-mux-salvage: Worker budget: warn, ATLAS_WORKER_GRACE_S grace, salvage patch, then kill

- id: audit-fix-mux-salvage
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T12:22:37+00:00

## Evidence
- .atlas/evidence/2026-12-09_audit-fixes_targeted.txt: test_atlas_mux 218 passed, mux_more 65, mux_hardening 16

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_mux.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
