# pasted-content-signals: Text inside pasted_content blocks of a user message is not scored as the user's own signal

- id: pasted-content-signals
- status: verified
- verified_by: lead
- verified_at: 2026-12-18T22:37:24+00:00

## Evidence
- replay of the 5 live 14-day user_correction rows: 2 pasted-block rows dropped, 3 real corrections still scored; test_session_ingest.py 144 passed (new test red before); gate.sh full exit 0, 267s

## Reproduction
none recorded

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
