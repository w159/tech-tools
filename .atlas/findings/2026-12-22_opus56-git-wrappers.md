# opus56-git-wrappers: Wrapped commit, push, merge and PR commands get the Bash verdict; plain Bash still refuses heredoc data naming a push, as before

- id: opus56-git-wrappers
- status: verified
- verified_by: lead
- verified_at: 2026-12-22T15:00:11+00:00

## Evidence
- plugins/atlas/hooks/test_git_guard.py

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_git_guard.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-22T14:37:51+00:00 rejected by atlas:verifier: FAIL (narrow): executed git/gh commands get the Bash verdict in every wrapper, but heredoc data naming push/commit/pr is
