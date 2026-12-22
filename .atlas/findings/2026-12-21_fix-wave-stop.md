# fix-wave-stop: Stop slice: idle rule and tmp-evidence refusal work; STATUS PARTIAL was missing from worker-protocol.json lists (fix added afterwards, not re-verified)

- id: fix-18-3-1-stop
- status: rejected
- verified_by: atlas:verifier
- verified_at: 2026-12-21T23:14:25+00:00

## Evidence
- plugins/atlas/contracts/worker-protocol.json (statusValues and schema enum now list PARTIAL); plugins/atlas/scripts/test_atlas_mux_more.py::test_protocol_pattern_accepts_partial

## Reproduction
run the tests named under Evidence with pytest

## Proposed fix
none recorded

## Doc refs
- docs/CHANGELOG.md (Unreleased); docs/architecture/phase-gates.md

## History
- rejected 22:41:55 and 23:14:25 by atlas:verifier; no verdict recorded after the later fix
