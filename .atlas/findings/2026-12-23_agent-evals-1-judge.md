# agent-evals-1-judge: Judge rejects cross-step quotes, parses prose/fenced JSON, fence not closable

- id: agent-evals-1-judge
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-23T17:26:24+00:00

## Evidence
- plugins/atlas/scripts/atlas_judge.py build_prompt/_first_object/_root_cause_error

## Reproduction
inline python: judge_run with stub runner; build_prompt with fake fence text

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
