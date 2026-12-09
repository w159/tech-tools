# T6-skill-docs: skill text scrub: private data, db-audit claims, one findings schema, 4 broken refs, ux-test knobs, README version

- id: T6-skill-docs
- status: verified
- verified_by: implementer-39aa
- verified_at: 2026-12-09T12:00:52+00:00

## Evidence
- test_atlas_contract.py+test_run_eval.py 181 passed 3 skipped

## Reproduction
.venv/bin/python -m pytest plugins/atlas/hooks/test_atlas_contract.py plugins/atlas/skills/atlas-prompt/evals/test_run_eval.py -q; python3 /private/tmp/chk.py (9 residual refs are intentional: cross-skill names, sample code, upstream CE names)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
