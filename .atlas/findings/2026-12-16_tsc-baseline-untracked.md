# tsc-baseline-untracked: 18.2.0 full gate failed outside its own checkout: scripts/tsc_baseline.py and tsc-baseline.txt were gitignored and never committed; now tracked

- id: tsc-baseline-untracked
- status: verified
- verified_by: lead
- verified_at: 2026-12-16T16:03:32+00:00

## Evidence
- scripts/gate.sh full on atlas/parallel-seats 18.2.1: all 13 steps, total 360s, no failed step (/tmp/gate-full-18.2.1.log)
- before: root-pytest ModuleNotFoundError: No module named 'tsc_baseline', gate exit 2

## Reproduction
bash scripts/gate.sh full

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
