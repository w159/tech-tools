# remaining-f5-quality: Batch calls file no pass count and rebaseline of an unknown command exits 1

- id: remaining-f5-quality
- status: verified
- verified_by: lead
- verified_at: 2026-12-21T12:35:30+00:00

## Evidence
- .atlas/.run/board/reports/verifier-aee6-1797853997654872000.txt .atlas/evidence/2026-12-21_gate-full-remaining-issues.txt

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_quality.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
