# lead-wait-and-reply-text: Lead instruction surfaces state foreground wait, one reply, all roles in tmux

- id: lead-wait-and-reply-text
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T13:35:54+00:00

## Evidence
- .atlas/evidence/2026-12-10_full-suites-17540.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_atlas_contract.py .venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_fable52_guide.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
