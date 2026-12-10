# facet-miner-dispatch-count: Facet zero miner no longer flags dispatch_count 0 on an un-ingested row

- id: facet-miner-dispatch-count
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T11:59:01+00:00

## Evidence
- .atlas/evidence/2026-12-10_facet-miner-dispatch-count.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_doctor.py 

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
