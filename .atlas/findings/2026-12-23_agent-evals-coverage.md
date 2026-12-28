# agent-evals-coverage: Run scoring defaults can reach a verdict, doctor reports thin data, opt-in schedule

- id: agent-evals-coverage
- status: verified
- verified_by: lead
- verified_at: 2026-12-23T18:26:11+00:00

## Evidence
- plugins/atlas/scripts/test_atlas_judge.py

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_judge.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
