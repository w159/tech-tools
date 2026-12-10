# mux-role-wait: atlas_mux spawn-team --role starts one seat; wait --max-s returns without killing; wait prints the report path

- id: mux-role-wait
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T13:06:24+00:00

## Evidence
- .atlas/evidence/2026-12-10_mux-role-wait.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_mux_roles.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
