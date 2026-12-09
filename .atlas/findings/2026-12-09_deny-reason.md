# deny-reason: Inline-edit denial states why the session is not exempt again; doctor_entry.py no longer read as a CLI

- id: deny-reason
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T16:48:13+00:00

## Evidence
- implementer-910e: 8 files, 786 passed 3 skipped 0 failed, incl. the 4 tests the full gate failed on

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_tripwire_friction_2026_12_01.py plugins/atlas/scripts/test_cli_help.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
