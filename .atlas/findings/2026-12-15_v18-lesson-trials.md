# v18-lesson-trials: atlas 18.0.0 lesson trials: after fixes, gate.sh full exit 0 (311s) and 40 of 40 live session starts show lessons; all 12 trial lessons shown 5+ times

- id: v18-lesson-trials
- status: verified
- verified_by: lead
- verified_at: 2026-12-15T23:38:14+00:00

## Evidence
- scripts/gate.sh full: gate_exit=0, total 311s
- live loop, 40 SessionStart runs against a temp copy of .atlas/memory: 0 without a lesson, 3.27 trial lessons per session, 12 of 12 distinct, boot max 4020 chars vs 3409 with ATLAS_TRIALS=off
- docs/audits/2026-12-15_atlas-18.0.0-lesson-trials.md

## Reproduction
none recorded

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-15T21:43:40+00:00 rejected by atlas:verifier: atlas 18.0.0 lesson trials: gate.sh full red and boot drops all lessons in 4/12 sessions
