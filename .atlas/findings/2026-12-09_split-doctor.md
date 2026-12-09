# split-doctor: atlas_doctor.py 5021 -> 1485 lines across 8 doctor_* modules, re-exports kept, patched names late-bound

- id: split-doctor
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T13:27:18+00:00

## Evidence
- .atlas/evidence/2026-12-09_split-doctor.txt: 19 doctor test files + contract 1030 passed 3 skipped (baseline 924 on 18 files); atlas_doctor.py live run exit 0, no traceback

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_doctor.py plugins/atlas/hooks/test_atlas_contract.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
