# foreign-agent-team-route: User-level and built-in agent types are routed to a tmux team instead of running in-process

- id: foreign-agent-team-route
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T21:51:13+00:00

## Evidence
- Replay of 5 real Code Reviewer dispatches (session 53225d7a, db copy): 843cebaa allows 5/5, fix denies 5/5 with spawn-team --class audit --effort low; 591 passed 4 skipped in 5 test files. Not run in a live session.

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_dispatch_tripwire.py -k ForeignAgent

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
