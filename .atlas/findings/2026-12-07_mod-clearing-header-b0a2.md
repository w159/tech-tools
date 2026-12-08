# mod-clearing-header-b0a2: mod clearing: A-028/A-087 verified, A-029 test weak, status header + launch card not fixed

- id: mod-clearing-header-b0a2
- status: rejected
- verified_by: atlas:verifier
- verified_at: 2026-12-07T09:42:23+00:00

## Evidence
- bun test mod 3994 pass 0 fail; old slot.ts -> 1 fail; old hooks.ts -> session-reset fails; old hud-model.ts -> import error only; header/card cause not found

## Reproduction
rsync plugins/atlas to /tmp/vb/atlas, swap HEAD slot.ts/hooks.ts/hud-model.ts, bun test clearing tests

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
