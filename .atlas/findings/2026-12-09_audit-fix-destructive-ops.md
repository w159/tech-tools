# audit-fix-destructive-ops: doctor --fix skips reset on dirty/ahead clone; setup asks before --fix; asset_audit docs; seed revert via .bak

- id: audit-fix-destructive-ops
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T12:20:30+00:00

## Evidence
- .atlas/evidence/2026-12-09_audit-fixes_targeted.txt: test_atlas_doctor 222 passed, test_asset_audit 43 passed

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_doctor.py plugins/atlas/scripts/test_asset_audit.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
