# gatefb-refused-edits: Refused or failed edits no longer trigger Stop letter m; successful undelegated edit still does

- id: gatefb-refused-edits
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-22T01:51:57+00:00

## Evidence
- worktree 46bb gate_delegation.py, atlas_db.py TOOK_EFFECT; real PreToolUse deny, session_ingest, completion_gate.py: base blocks m, fixed does not; success case still blocks

## Reproduction
python3.14 /tmp/vfy35aa.M1sWc4/replay2.py /tmp/vfy35aa.M1sWc4 fixed

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
