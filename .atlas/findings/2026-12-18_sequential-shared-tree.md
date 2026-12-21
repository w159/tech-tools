# sequential-shared-tree: spawn-team --sequential resolves to a shared tree, so each member starts on the previous member's edits

- id: sequential-shared-tree
- status: verified
- verified_by: lead
- verified_at: 2026-12-18T19:37:19+00:00

## Evidence
- dry-run: --sequential -> isolation shared, 0 worktrees; without it -> worktree, 2 worktrees; test_atlas_mux.py green (new test red before: 'shared' != 'worktree'); gate.sh full exit 0 (264s) and gate.sh commit exit 0

## Reproduction
none recorded

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
