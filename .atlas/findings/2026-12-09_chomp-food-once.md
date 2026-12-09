# chomp-food-once: Chomp lanes: each queued item once, one tool-label format; lanes are the whole block with todos, timers, 3 s leave

- id: chomp-food-once
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T02:56:08+00:00

## Evidence
- bun test mod 4013 pass 0 fail; tsc 3 pre-existing; mod gate PASS; contract 140; sheet scratchpad/lead-once/sheet-05.svg.png

## Reproduction
cd plugins/atlas && bun test mod && bun mod/view/hud/chomp-demo.ts --play

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
