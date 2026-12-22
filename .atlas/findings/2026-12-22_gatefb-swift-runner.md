# gatefb-swift-runner: swift test clears m only when tests run and pass; listing forms rejected

- id: gatefb-swift-runner
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-22T02:16:45+00:00

## Evidence
- plugins/atlas/hooks/gate_rerun.py swift_runs_nothing; real Stop hook in temp repos: green abs package-path clears m, red and 'list' forms keep it; 573 passed, 1 failed (EnvDocContract, atlas_mux.py names from another change set, passes on HEAD)

## Reproduction
/Users/jerry/MEGA/Projects/Agentic/tech-tools/.venv/bin/python /tmp/vgf-scripts/stop.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-22T01:51:59+00:00 rejected by atlas:verifier: swift test allowlist accepts a listing run, which clears m on a red package
