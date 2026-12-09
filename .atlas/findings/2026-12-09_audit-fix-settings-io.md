# audit-fix-settings-io: mutate_settings refuses corrupt settings.json; statusline _save atomic

- id: audit-fix-settings-io
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T12:20:30+00:00

## Evidence
- .atlas/evidence/2026-12-09_audit-fixes_targeted.txt: test_atlas_control 66 passed, test_atlas_statusline 37 passed

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_control.py plugins/atlas/scripts/test_atlas_statusline.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
