# open-items-o1-o2-o3: Test hooks start no detached sender, stamp identity logs agent_id, same second team ids differ

- id: open-items-o1-o2-o3
- status: verified
- verified_by: lead
- verified_at: 2026-12-21T13:42:08+00:00

## Evidence
- .atlas/evidence/2026-12-21_gate-full-closeout.txt

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_analytics_hot.py plugins/atlas/hooks/test_gate_evidence_stamp_identity.py plugins/atlas/scripts/test_atlas_mux_handback.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
