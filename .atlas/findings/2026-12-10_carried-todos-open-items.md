# carried-todos-open-items: A carried todo row no longer counts for gate condition (i) until this session updates it

- id: carried-todos-open-items
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T11:57:32+00:00

## Evidence
- .atlas/evidence/2026-12-10_carried-todos-open-items.txt
- plugins/atlas/scripts/test_atlas_todo.py::test_open_items_skips_a_carried_row_until_this_session_touches_it

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_todo.py plugins/atlas/scripts/test_atlas_todo_more.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
