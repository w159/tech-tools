# gatefb-recall-tmpdir: Recall marker seen across hook and CLI TMPDIRs

- id: gatefb-recall-tmpdir
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-22T01:51:52+00:00

## Evidence
- worktree b28f recall_gate.py _mark_recalled, atlas_phase.py _home_marker; test_gate_false_blocks RecallAcrossTmpdirTest fails on 6951c5f1, passes fixed; replay ok. Residual: a search made before the ledger exists stays unmet; real-session TMPDIR split not observed

## Reproduction
python3.14 /tmp/vfy35aa.M1sWc4/replay.py /tmp/vfy35aa.M1sWc4 fixed (section A)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
