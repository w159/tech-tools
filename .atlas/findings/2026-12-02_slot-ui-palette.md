# slot-ui-palette: Seven dedicated cat_* palette tokens: 7:1 on the Mocha panel, 4.5:1 on Latte, distinct from states and roles, exact 256 indices

- id: slot-ui-palette
- status: verified
- verified_by: lead
- verified_at: 2026-12-02T08:43:21+00:00

## Evidence
- plugins/atlas/mod/design/category.test.ts
- plugins/atlas/mod/design/atlas-ui.ts

## Reproduction
cd plugins/atlas && bun test mod  # 3977 pass, 31 skip, 0 fail, 4008 tests across 248 files (lead run, main tree, after the palette landed)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
