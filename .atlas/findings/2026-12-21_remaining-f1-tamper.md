# remaining-f1-tamper: no ledger live and tampered ledger deny rm and mv of ATLAS_HOME, read only and unrelated commands allowed

- id: remaining-f1-tamper
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T12:22:52+00:00

## Evidence
- /tmp/vf3a9b/f1.py,plugins/atlas/hooks/phase_gate_pre.py _kills_home,plugins/atlas/hooks/phase_gate.py _pre

## Reproduction
python3 /tmp/vf3a9b/f1.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-21T11:52:20+00:00 rejected by verifier-cdc0: F1 denies hold with live and tampered ledgers; with NO ledger rm/mv of ATLAS_HOME is allowed (5 of 5 payloads)
