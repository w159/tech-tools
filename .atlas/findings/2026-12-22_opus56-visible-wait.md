# opus56-visible-wait: wait returns every 120 s and lists running seats

- id: opus56-visible-wait
- status: verified
- verified_by: lead
- verified_at: 2026-12-22T15:00:11+00:00

## Evidence
- plugins/atlas/scripts/test_atlas_mux_wait.py

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_mux_wait.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
