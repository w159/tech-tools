# agent-evals-6-containment: Sandbox denies repo, ssh, gcloud, home write; snapshot rw; token stripped; refuses without sandbox-exec

- id: agent-evals-6-containment
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-23T17:26:24+00:00

## Evidence
- tools/atlas-lab/scripts/atlas_history_bench.py:430-455,560-597

## Reproduction
inline python: run_claude('plain') with fake claude probe script on PATH

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
