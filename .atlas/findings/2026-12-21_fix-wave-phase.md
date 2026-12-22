# fix-wave-phase: Phase slice: key unreadable by subagent tools, natural go-ahead reply grants approval; ledger stays readable by design

- id: fix-18-3-1-phase
- status: verified
- verified_by: atlas:verifier
- verified_at: 2026-12-21T23:14:24+00:00

## Evidence
- plugins/atlas/hooks/test_phase_gate_pre.py::test_key_file_tools_cannot_read_the_key, ::test_read_only_shell_of_the_ledger_passes

## Reproduction
run the tests named under Evidence with pytest

## Proposed fix
none recorded

## Doc refs
- docs/CHANGELOG.md (Unreleased); docs/architecture/phase-gates.md

## History
- first verdict rejected 22:41:55 (subagent could read the key; question-like prompts granted)
