# split-tripwire: dispatch_tripwire_core.py split into tripwire_*.py siblings, behavior kept

- id: split-tripwire
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T16:45:12+00:00

## Evidence
- .atlas/evidence/2026-12-09_split-gate-tripwire.txt: 1476 passed, 3 skipped, 0 failed

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_completion_gate.py plugins/atlas/hooks/test_dispatch_tripwire.py plugins/atlas/hooks/test_fix_dispatch_arming.py plugins/atlas/hooks/test_gate_rerun.py plugins/atlas/hooks/test_atlas_contract.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
