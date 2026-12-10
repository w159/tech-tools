# colony-miner-leads: Colony adherence delegation rate is measured over lead sessions only

- id: colony-miner-leads
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T13:06:24+00:00

## Evidence
- .atlas/evidence/2026-12-10_colony-miner-leads.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_colony_adherence.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
