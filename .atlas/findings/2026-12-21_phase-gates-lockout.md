# phase-gates-lockout: lockout re-run: no ledger allows, worker/agent_id/off switch/crash allow, tampered and lost denied with status hint, reset on next prompt

- id: phase-gates-lockout
- status: verified
- verified_by: verifier-cdc0
- verified_at: 2026-12-21T11:52:20+00:00

## Evidence
- /tmp/vf3a9b/lock.py,lock2.py,f1.py

## Reproduction
cd /tmp/vf3a9b && python3 lock.py && python3 lock2.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-21T09:55:30+00:00 verified by atlas:verifier: Phase gates allow worker, subagent, no-ledger, off, omp, crash, audit, docs; every deny names a working command
- 2026-12-21T11:28:40+00:00 verified by atlas:verifier: Worker, subagent, no ledger, off switch, crash, audit and docs sessions are not locked out; every deny names a working c
