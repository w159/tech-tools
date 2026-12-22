# fix-wave-routing: Routing slice: a pytest mention counts as an inline op, a real test run and atlas_phase advance do not

- id: fix-18-3-1-routing
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T23:14:24+00:00

## Evidence
- plugins/atlas/hooks/test_dispatch_tripwire.py::TestRunnerPositionTest, ::RoutingTextTest::test_boot_text_names_the_board_step_and_the_tools

## Reproduction
run the tests named under Evidence with pytest

## Proposed fix
none recorded

## Doc refs
- docs/CHANGELOG.md (Unreleased); docs/architecture/phase-gates.md

## History
- first verdict rejected 22:41:55 (comment exemption, boot-text test)
