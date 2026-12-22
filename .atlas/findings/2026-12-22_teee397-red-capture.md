# teee397-red-capture: Red credit: every probe shape credited or refused as required

- id: teee397-red-capture
- status: verified
- verified_by: lead
- verified_at: 2026-12-22T05:24:39+00:00

## Evidence
- plugins/atlas/hooks/test_phase_red_credit.py

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_phase_red_credit.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-22T04:36:29+00:00 rejected by atlas:verifier: High-effort team can spawn with no owner approval; red credited for wrong-dir/env usage errors
- 2026-12-22T05:13:37+00:00 rejected by atlas:verifier: Stale red still credited when the newer green ran via mcp__lean-ctx__shell or a piped/flagged Bash form
