# inline-limits-lean-ctx: lean-ctx patch and shell calls reach the tripwire; simple exemption ends at the second target file

- id: inline-limits-lean-ctx
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T13:35:54+00:00

## Evidence
- .atlas/evidence/2026-12-10_full-suites-17540.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_fix_simple_inline.py .venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_event_dispatch.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
