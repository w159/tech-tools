# crew-hand-terminal-piped-stdout: _hand_terminal finds pane tty when wrapper stdout is piped

- id: crew-hand-terminal-piped-stdout
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-08T15:59:27+00:00

## Evidence
- plugins/atlas/scripts/atlas_crew.py:750-773,945-947; test_atlas_crew.py:3739

## Reproduction
python3 -m unittest test_atlas_crew.LiveTmuxWorkerTests (3 OK with fix; 2 fail with atlas_crew.py stashed); python3 -m unittest plugins/atlas/hooks/test_atlas_contract.py (142 OK)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
