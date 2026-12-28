# agent-evals-2-scoring: score/report/calibrate work on v5 DB without run_scores; budget 0 makes no call; missing DB file tracebacks (low)

- id: agent-evals-2-scoring
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-23T17:26:24+00:00

## Evidence
- plugins/atlas/scripts/atlas_run_eval.py:513-518

## Reproduction
ATLAS_DB=/nonexistent/a.db python3 plugins/atlas/scripts/atlas_run_eval.py report

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
