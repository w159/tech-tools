# AUD-2026-12-07-b10-doctor-selffix-removals: Batch 10: doctor fixes, typesafe and curator removed, selffix sandbox-exec, memory read guard, security cache

- id: AUD-2026-12-07-b10-doctor-selffix-removals
- status: verified
- verified_by: lead
- verified_at: 2026-12-07T16:38:55+00:00

## Evidence
- .atlas/evidence/2026-12-07_final-full-suite.txt (10090 passed; 4 branch failures then fixed) + .atlas/evidence/2026-12-07_b10-final.txt; bun mod omp 4832/1 (sidebar golden, other session); dashboard JS 1408/0

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_selffix*.py plugins/atlas/hooks/test_fallow_gate.py plugins/atlas/hooks/test_session_boot_core.py plugins/atlas/hooks/test_atlas_contract.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
