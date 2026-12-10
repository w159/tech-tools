# route-all-roles: With tmux, every atlas role dispatch routes to one spawn-team --role seat

- id: route-all-roles
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T13:35:54+00:00

## Evidence
- .atlas/evidence/2026-12-10_full-suites-17540.txt
- .atlas/evidence/2026-12-10_route-all-roles.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_dispatch_tripwire.py .venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_fix_dispatch_arming.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
