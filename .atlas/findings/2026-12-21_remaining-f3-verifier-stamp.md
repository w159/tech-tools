# remaining-f3-verifier-stamp: lead env and hand written and edited rows do not advance, token verified seat row advances

- id: remaining-f3-verifier-stamp
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T12:22:52+00:00

## Evidence
- /tmp/vf3a9b/f3.py,/tmp/vf3a9b/f4.py,plugins/atlas/scripts/atlas_phase.py _verified_finding

## Reproduction
python3 /tmp/vf3a9b/f3.py; python3 /tmp/vf3a9b/f4.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-21T11:52:20+00:00 rejected by verifier-cdc0: F3 lead/implementer/--by forgeries do not advance, but ATLAS_WORKER_NAME=verifier-5620 or atlas:verifier on atlas_findin
