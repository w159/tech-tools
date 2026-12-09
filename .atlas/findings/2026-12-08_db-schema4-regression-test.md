# db-schema4-regression-test: schema-4 regression test ported; passes at SCHEMA_VERSION 5, fails at 4

- id: db-schema4-regression-test
- status: verified
- verified_by: lead
- verified_at: 2026-12-08T17:08:50+00:00

## Evidence
- plugins/atlas/scripts/test_atlas_db.py::test_init_adds_improvement_windows_to_db_stamped_4; commit d7cd5f5d

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_db.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
