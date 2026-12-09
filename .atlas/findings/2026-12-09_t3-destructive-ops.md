# T3-destructive-ops: Doctor reset skips dirty/ahead clone; setup --fix consent-gated; audit docs and seed revert corrected

- id: T3-destructive-ops
- status: verified
- verified_by: implementer-7357
- verified_at: 2026-12-09T12:00:37+00:00

## Evidence
- plugins/atlas/scripts/test_atlas_doctor.py::test_apply_fixes_does_not_reset_{clone_with_unpushed_commits,dirty_clone}
- python3 -m unittest test_atlas_doctor test_asset_audit: Ran 265 tests OK; old atlas_doctor.py: 2 new tests FAIL

## Reproduction
cd plugins/atlas/scripts && python3 -m unittest test_atlas_doctor test_asset_audit

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
