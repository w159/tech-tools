# tripwire-atlas-test-shapes: Tripwire no longer counts atlas script and test-runner commands of any shell shape

- id: tripwire-atlas-test-shapes
- status: verified
- verified_by: lead
- verified_at: 2026-11-26T02:00:51+00:00

## Evidence
- .atlas/evidence/2026-11-25_gate-friction.txt; hooks/test_gate_friction_2026_11_25.py ShellShapeTest; test_dispatch_tripwire 385 passed

## Reproduction
cd plugins/atlas && ../../.venv/bin/python -m pytest -q hooks/test_gate_friction_2026_11_25.py hooks/test_dispatch_tripwire.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
