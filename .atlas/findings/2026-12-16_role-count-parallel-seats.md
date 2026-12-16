# role-count-parallel-seats: spawn-team --role R --count N starts N parallel seats; lead guidance sends independent slices out together (sequential single-seat teams since 17.54.0)

- id: role-count-parallel-seats
- status: verified
- verified_by: lead
- verified_at: 2026-12-16T14:47:37+00:00

## Evidence
- pytest test_atlas_mux_roles test_atlas_mux test_atlas_contract test_dispatch_tripwire test_prompt_optimizer test_session_boot* test_atlas_statusline: 1210 passed, 3 skipped
- build_team(role=implementer,count=3): 3 members, max_parallel 3; count 1 team id t9b2354 equals no-count id
- lmux session a4d425f8: 21 single-seat teams in 222 min, 2 overlapping pairs

## Reproduction
python3.14 -m pytest plugins/atlas/scripts/test_atlas_mux_roles.py -q -p no:cacheprovider

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
