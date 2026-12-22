# t5e591f43-pi-reduced-motion: Todo box holds a still glyph under reduced motion

- id: t5e591f43-pi-reduced-motion
- status: verified
- verified_by: lead
- verified_at: 2026-12-22T05:24:39+00:00

## Evidence
- plugins/atlas/omp/motion.test.ts

## Reproduction
cd plugins/atlas/omp && bun test motion.test.ts

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-22T05:13:38+00:00 rejected by atlas:verifier: ATLAS_REDUCED_MOTION=1 does not stop the todo widget spinner (pi/README.md says no animation)
