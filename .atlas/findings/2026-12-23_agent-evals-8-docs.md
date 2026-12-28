# agent-evals-8-docs: Verdict table omits 10 paired tasks, 3 reps, 20pct exclusion and 3-task area floor; constants otherwise match

- id: agent-evals-8-docs
- status: rejected
- verified_by: atlas:verifier
- verified_at: 2026-12-23T17:26:24+00:00

## Evidence
- docs/architecture/agent-evals.md:49-53 vs tools/atlas-lab/scripts/bench_verdict.py MIN_TASKS

## Reproduction
inline python: 9 tasks full coverage all gains -> inconclusive (need 10)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
