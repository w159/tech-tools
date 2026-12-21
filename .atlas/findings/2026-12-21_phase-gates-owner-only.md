# phase-gates-owner-only: Round 4: key reads denied with no/intact/tampered ledger; seen-folder rm/mv denied; benign phase commands and worker edit of phase_gate.py allowed; rm -rf .atlas/.run judged research

- id: phase-gates-owner-only
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T11:14:48+00:00

## Evidence
- /tmp/v5aba/c1.py c1b.py c6.py c7.py

## Reproduction
cd /tmp/v5aba && python3 c1.py && python3 c6.py && python3 c7.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-21T09:53:12+00:00 rejected by atlas:verifier: Grants only from prompt line 1 (tool output, harness events, line 2, fence, worker env blocked) but a prompt payload wit
- 2026-12-21T10:52:32+00:00 rejected by atlas:verifier: Tampered or lost ledger still allowed through the live PreToolUse path (phase_gate._pre returns None when _live_ledger f
- 2026-12-21T11:06:59+00:00 rejected by atlas:verifier: Grants owner-only holds, but key read with absent ledger and rm of seen-marker/.atlas/.run pass the dispatcher
