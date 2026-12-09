# audit-fix-dash-proxy: Dashboard sessions/export/memory GETs need token; Ollama call bypasses proxy

- id: audit-fix-dash-proxy
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T12:20:30+00:00

## Evidence
- .atlas/evidence/2026-12-09_audit-fixes_targeted.txt: test_atlas_dashboard 104 passed, test_prompt_optimizer 171 passed

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_dashboard.py plugins/atlas/hooks/test_prompt_optimizer.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
