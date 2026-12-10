# verifier-coverage-verified-findings: Verifier coverage counts a verified finding as one verification for its run

- id: verifier-coverage-verified-findings
- status: verified
- verified_by: lead
- verified_at: 2026-12-10T11:57:43+00:00

## Evidence
- .atlas/evidence/2026-12-10_verifier-coverage-verified-findings.txt

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/scripts/test_atlas_db.py plugins/atlas/scripts/test_atlas_finding.py

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
