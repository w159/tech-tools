# opus56-inline-ops: Chained writes after tests count, awk included; plain gate and build runs exempt

- id: opus56-inline-ops
- status: verified
- verified_by: lead
- verified_at: 2026-12-22T14:55:44+00:00

## Evidence
- plugins/atlas/hooks/test_inline_parts.py

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_inline_parts.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-22T13:58:49+00:00 rejected by atlas:verifier: FAIL: some disguised writes are uncounted; all also at HEAD, no regression
- 2026-12-22T14:37:51+00:00 rejected by atlas:verifier: FAIL: test/atlas-chained awk file write is uncounted; plain gate.sh, npm run build, make, swift build alone are counted 
