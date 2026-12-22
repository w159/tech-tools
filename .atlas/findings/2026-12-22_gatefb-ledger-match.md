# gatefb-ledger-match: phase.sh no longer treated as the phase ledger; ledger and phase.key writes still refused

- id: gatefb-ledger-match
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-22T01:51:54+00:00

## Evidence
- worktree b28f phase_gate_pre.py:33; LedgerPathTest; replay B and C: tampered, unsigned, flipped-defaulted ledgers refused. Pre-existing on base too: cd .atlas/.run && rm -rf phase is allowed

## Reproduction
python3.14 /tmp/vfy35aa.M1sWc4/replay.py /tmp/vfy35aa.M1sWc4 fixed (sections B, C)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
