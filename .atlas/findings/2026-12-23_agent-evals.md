# agent-evals: Agent evals: run scoring, voted root causes, control vs candidate benchmark with coverage rule

- id: agent-evals
- status: verified
- verified_by: lead
- verified_at: 2026-12-23T17:42:02+00:00

## Evidence
- test_atlas_judge.py, test_bench_verdict.py, test_bench_projects.py, test_atlas_history_bench.py

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider tools/atlas-lab/scripts/test_atlas_history_bench.py tools/atlas-lab/scripts/test_bench_verdict.py tools/atlas-lab/scripts/test_bench_projects.py plugins/atlas/scripts/test_atlas_judge.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
