# maint-dispatch-count: Upkeep facets backfill no longer nulls dispatch_count

- id: maint-dispatch-count
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T12:00:21+00:00

## Evidence
- .atlas/evidence/2026-12-10_maint-dispatch-count.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_maint.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
