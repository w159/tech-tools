# boot-budget: Boot text fits 3500 chars with the dashboard line at a 120-char plugin path

- id: boot-budget
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T13:35:54+00:00

## Evidence
- .atlas/evidence/2026-12-10_full-suites-17540.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_session_boot_core.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
