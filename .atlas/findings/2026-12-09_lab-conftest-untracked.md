# lab-conftest-untracked: tools/atlas-lab conftest.py, pytest.ini and README.md were git-ignored, so lab tests failed on a clean checkout

- id: lab-conftest-untracked
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T20:02:21+00:00

## Evidence
- Clean checkout of 843cebaa: scripts/gate.sh full exit 0, total 254s, lab-py 46s (0e06c6a5 failed lab-py with ModuleNotFoundError _test_isolation)

## Reproduction
scripts/gate.sh full on a fresh worktree

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-09T19:57:50+00:00 needs-evidence by lead: tools/atlas-lab conftest.py, pytest.ini and README.md were git-ignored, so lab tests failed on a clean checkout
