# gate-messages: Gate block messages end in one -> step with absolute script paths; (n)/(o) end in a reply action by nature; test-run credit requires a passing result (intended, from audit gap); fallow_gate if reverted

- id: gate-messages
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T13:20:55+00:00

## Evidence
- verifier-5233: 1520 hook tests ran, only 9 test_gate_rerun failures, identical on HEAD baseline (pytest missing from that python)

## Reproduction
.venv/bin/python -m pytest -q plugins/atlas/hooks/test_completion_gate.py plugins/atlas/hooks/test_dispatch_tripwire.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-09T13:19:09+00:00 rejected by atlas:verifier: gate message rewrite is not decision-neutral
