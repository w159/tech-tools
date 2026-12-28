# reap-stale-dead-panes: reap-stale closes finished teams held open only by dead tmux panes and merges their code

- id: reap-stale-dead-panes
- status: verified
- verified_by: lead
- verified_at: 2026-12-23T20:45:46+00:00

## Evidence
- .atlas/.run/board/reports/verifier-0dd2-1798058561376433000.txt
- plugins/atlas/scripts/test_atlas_mux_worktree_hygiene.py

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider .atlas/.run/test_reap_dead_panes.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-23T20:42:34+00:00 verified by atlas:verifier: reap-stale reaps finished teams held by dead panes; boot starts the sweep on team records
