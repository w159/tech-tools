# opus56-todo-reap: PASS: lead's open todo items survive atlas_mux.py reap and later boots in a scratch root

- id: opus56-todo-reap
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-22T14:37:55+00:00

## Evidence
- plugins/atlas/scripts/test_atlas_todo.py CarryOverLiveSessionTests (95 tests OK); plugins/atlas/scripts/atlas_todo.py:797 _live_lead_tags; scratch-root reap rc 0, lead items unchanged after reap, carry_over('') and another session boot; HEAD moves them on the later boot

## Reproduction
python3 /tmp/vfr3.1j2P/scripts/reap.py /Users/jerry/MEGA/Projects/Agentic/tech-tools/plugins/atlas

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
