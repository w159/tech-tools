# history-bench-sandbox: History bench: pytest is found on this machine and the agent can no longer read the fix from git

- id: history-bench-sandbox
- status: verified
- verified_by: lead
- verified_at: 2026-12-23T12:02:20+00:00

## Evidence
- tools/atlas-lab/scripts/test_atlas_history_bench.py::AgentSandboxTests

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider tools/atlas-lab/scripts/test_atlas_history_bench.py -k AgentSandbox

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
