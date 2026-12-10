# doctor-fix-truth: Doctor layout, project-memory and project-identity warnings count only what --fix repairs

- id: doctor-fix-truth
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T12:47:51+00:00

## Evidence
- .atlas/evidence/2026-12-10_doctor-fix-truth.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_doctor_layout.py plugins/atlas/scripts/test_atlas_doctor_hardening.py plugins/atlas/scripts/test_atlas_doctor.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
