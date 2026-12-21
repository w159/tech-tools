# phase-gates-docs: phase-gates.md load_checked paragraph and Known limits match phase_gate.py and phase_gate_pre.py

- id: phase-gates-docs
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T11:21:58+00:00

## Evidence
- docs/architecture/phase-gates.md:37; phase_gate_pre.py _tamper:70-86; phase_gate.py _pre:195-207; test_phase_docs.py 5 passed; 0 banned chars in 66 files

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_phase_docs.py; phase_gate_pre._check probes on absent session

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-21T09:55:30+00:00 rejected by atlas:verifier: phase-gates.md claims diverge from code: docs display=verify, test stamp, gate_evidence, one line per phase
- 2026-12-21T11:07:02+00:00 rejected by atlas:verifier: phase-gates.md line 37 says absent ledger still refuses phase.key reads; dispatcher allows; Known limits omit rm path an
- 2026-12-21T11:14:49+00:00 rejected by atlas:verifier: phase-gates.md:37 says a lost ledger is re-created by the next hook call (only the owner prompt does); :113 implies a li
- 2026-12-21T11:20:38+00:00 rejected by atlas:verifier: phase-gates.md: 3 target sentences now true; load_checked absent sentence 'Every other call is allowed' false for Edit/c
