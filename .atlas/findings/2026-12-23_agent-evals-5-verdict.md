# agent-evals-5-verdict: Timed-out runs have usd 0 and drop out of the cost mean, so compare() returns adopt: cheaper

- id: agent-evals-5-verdict
- status: rejected
- verified_by: atlas:verifier
- verified_at: 2026-12-23T17:26:24+00:00

## Evidence
- tools/atlas-lab/scripts/atlas_history_bench.py:613; bench_verdict.py metrics()

## Reproduction
inline python: 12 tasks x3 reps, same resolved, unresolved control usd 5, unresolved candidate timeout usd 0 -> adopt, usd n 36 vs 24

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
