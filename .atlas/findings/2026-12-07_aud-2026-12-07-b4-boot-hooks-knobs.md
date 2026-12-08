# AUD-2026-12-07-b4-boot-hooks-knobs: Batch 4: boot context fit, detached dashboard, hook wiring, knob_off, dashboard-to-lead question kind

- id: AUD-2026-12-07-b4-boot-hooks-knobs
- status: verified
- verified_by: lead
- verified_at: 2026-12-07T12:35:16+00:00

## Evidence
- .atlas/evidence/2026-12-07_batch4-tests.txt: 418 passed, 3 skipped

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_atlas_contract.py plugins/atlas/hooks/test_session_boot_core.py plugins/atlas/hooks/test_worker_report_gate.py plugins/atlas/hooks/test_ingest_session.py plugins/atlas/hooks/test_prompt_decision.py plugins/atlas/hooks/test_todo_capture.py plugins/atlas/hooks/test_event_dispatch.py plugins/atlas/scripts/test_atlas_env.py plugins/atlas/scripts/test_atlas_dash_colony.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
