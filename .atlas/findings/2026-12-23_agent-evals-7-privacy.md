# agent-evals-7-privacy: Two external project dir names (aliases P1,P2) are in tracked files already on origin/main; no commit text leaked; none added by this diff

- id: agent-evals-7-privacy
- status: rejected
- verified_by: atlas:verifier
- verified_at: 2026-12-23T17:26:24+00:00

## Evidence
- git grep HEAD: P1 5 files, P2 17 files

## Reproduction
git grep -liwF -e <dirname from ~/.atlas/bench/tasks.json> origin/main

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
