# gate-silent-midrun: Completion gate lets a non-done Stop through while a lead background job runs

- id: gate-silent-midrun
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T13:06:24+00:00

## Evidence
- .atlas/evidence/2026-12-10_gate-silent-midrun.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_completion_gate.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
