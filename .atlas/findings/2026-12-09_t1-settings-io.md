# t1-settings-io: mutate_settings refuses corrupt settings.json; statusline _save atomic

- id: t1-settings-io
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-09T12:00:48+00:00

## Evidence
- atlas_control.py:88-106, atlas_statusline.py:731-752; 103 passed (test_atlas_control.py + test_atlas_statusline.py)

## Reproduction
cd plugins/atlas/scripts && ../../../.venv/bin/python -m pytest -v test_atlas_control.py test_atlas_statusline.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
