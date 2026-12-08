# fix-git-isolation-and-ctrlc: done-claim positives isolated from global git config; ctrl-c test passes, no code change needed

- id: fix-git-isolation-and-ctrlc
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-08T15:00:04+00:00

## Evidence
- plugins/atlas/scripts/test_atlas_done_claim_positives.py:17 setUpModule; 32 passed; combined 286 passed; contract 139 passed

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_crew.py plugins/atlas/scripts/test_atlas_done_claim_positives.py (no GIT_CONFIG_* set, core.hooksPath=~/.git-hooks)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
