# teee397-pytest-l-git-allow: pytest -l counts as a test run; atlas_git allow needs an owner go-ahead

- id: teee397-pytest-l-git-allow
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-22T05:13:37+00:00

## Evidence
- red credited for 'pytest -l' check; atlas_git allow exit 1 before go-ahead, 0 after, 1 for other session

## Reproduction
cd /tmp/v2chk/drv && python3 c3.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
