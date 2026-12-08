# crew-sigint-shim: atlas_crew signal shim: Ctrl-C reaches claude under blocked SIGINT mask

- id: crew-sigint-shim
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-08T15:37:51+00:00

## Evidence
- plugins/atlas/scripts/atlas_crew.py:_SIGNAL_SHIM; test_atlas_crew.py LiveTmuxWorkerTests; crew 254 passed; contract 139 passed; gate.sh full rc=0

## Reproduction
pytest LiveTmuxWorkerTests (fixed: 2 passed; shim bypassed in copy: 1 failed at test_atlas_crew.py:3730); bash scripts/gate.sh full rc=0

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
