# remaining-validate-home-text: Unittest red satisfies record-validate, home delete match is exact, verify text names both routes

- id: remaining-validate-home-text
- status: verified
- verified_by: lead
- verified_at: 2026-12-21T12:35:31+00:00

## Evidence
- .atlas/.run/board/reports/verifier-aee6-1797853997654872000.txt .atlas/evidence/2026-12-21_gate-full-remaining-issues.txt

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_phase.py plugins/atlas/hooks/test_phase_capture.py plugins/atlas/hooks/test_phase_gate_pre.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
