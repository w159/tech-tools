# ratchet-rebaseline-one-command: Rule (t) message names rebaseline --command, which clears one baseline instead of all

- id: ratchet-rebaseline-one-command
- status: verified
- verified_by: lead
- verified_at: 2026-12-18T22:37:24+00:00

## Evidence
- temp-root CLI run: --command left ['pytest -q'], bare form printed 'all baselines cleared'; test_atlas_quality.py 24 passed (new message test red before); test_completion_gate.py 846 passed; gate.sh full exit 0, 267s

## Reproduction
none recorded

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
