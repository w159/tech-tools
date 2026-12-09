# crew-mux-dedupe: ATLAS_OPTIMIZE_TIMEOUT registry default 25 matches read site; crew/mux tmux helpers differ in behavior, kept separate

- id: crew-mux-dedupe
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T13:14:19+00:00

## Evidence
- implementer-a45e: 11 crew/mux/control test files 675 passed 0 failed

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_control.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
