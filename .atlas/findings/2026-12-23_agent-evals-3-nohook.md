# agent-evals-3-nohook: No hook or SessionStart path starts score, judge_run or bench

- id: agent-evals-3-nohook
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-23T17:26:24+00:00

## Evidence
- plugins/atlas/hooks/hooks.json; atlas_doctor.py --hook with fake claude: 0 calls

## Reproduction
git grep -nE 'judge_run|atlas_run_eval|atlas_history_bench' -- plugins/atlas

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
