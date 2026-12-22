# pi-teams-gate: atlas_mux pi harness, package test and gate wiring reproduce; not run in a real Pi or tmux; ATLAS_LEAD_SESSION has no reader

- id: pi-teams-gate
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T23:47:36+00:00

## Evidence
- plugins/atlas/scripts/test_atlas_mux_pi.py, test_atlas_mux.py, scripts/test_pi_package.py 279 passed; ruff clean; scripts/gate.sh:125,246-249,265,279,300. Caveat: comment at atlas_mux.py:111 says hooks read ATLAS_LEAD_SESSION, pi/hooks.ts:147 reads ATLAS_PI_LEAD_SESSION so a mux seat reports its own session id

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_mux_pi.py plugins/atlas/scripts/test_atlas_mux.py scripts/test_pi_package.py; spawn-team --harness pi --role explorer --count 1 --task x --dry-run --json

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
