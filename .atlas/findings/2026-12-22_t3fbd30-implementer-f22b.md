# t3fbd30-implementer-f22b: Pi mods slice: status line, todo widget, team panel, atlas-core, atlas-tui run in real Pi; omp unchanged

- id: t3fbd30-implementer-f22b
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-22T04:50:15+00:00

## Evidence
- real Pi 1.11.0 tmux: empty, board, team, 30/50 cols, throwing setStatus/setWidget, off switches; omp 19.7.0 rpc load 0 extension_error; omp suite 832 pass 2 fail 2 errors, same counts on 039c7dab; fallow audit no issues; cosmetic: todo widget box wraps below 42 cols (pi/ui.ts widgetWidth floor 40)

## Reproduction
tmux -L vf new-session ... pi --offline --session-id vfsess -e repo; scripts/gate.sh push </dev/null; cd plugins/atlas/omp && bun test

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
