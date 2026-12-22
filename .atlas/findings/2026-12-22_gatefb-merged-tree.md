# gatefb-merged-tree: Gate false-block fixes pass on the merged tree

- id: gatefb-merged-tree
- status: verified
- verified_by: lead
- verified_at: 2026-12-22T02:19:55+00:00

## Evidence
- plugins/atlas/hooks/test_gate_false_blocks.py

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_gate_false_blocks.py plugins/atlas/hooks/test_gate_rerun.py plugins/atlas/scripts/test_atlas_phase.py plugins/atlas/hooks/test_atlas_contract.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
