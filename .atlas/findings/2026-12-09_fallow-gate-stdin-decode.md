# fallow-gate-stdin-decode: fallow_gate.py records a fault for non-UTF-8 stdin in every Python UTF-8 mode

- id: fallow-gate-stdin-decode
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T19:49:03+00:00

## Evidence
- New test fails on the old line (PYTHONUTF8=0) and passes on the new; 255 passed 3 skipped in 4 files; 9/9 interpreter and mode combinations write 1 fault

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_hook_hardening.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
