# phase-gates-capture: Red captured only for the named check; unchanged c3c/c4 pass

- id: phase-gates-capture
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T11:14:49+00:00

## Evidence
- /tmp/v5aba/c3c.py c4.py c5.py

## Reproduction
python3 /tmp/v5aba/c3c.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-21T09:53:11+00:00 verified by atlas:verifier: Red/green capture not faked by echo, other command, '|| true', '; exit 0', or green before red; same-second green droppe
