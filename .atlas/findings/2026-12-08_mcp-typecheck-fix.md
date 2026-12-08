# mcp-typecheck-fix: MCP typecheck fix works locally but scripts/mcp_typecheck.sh is git-ignored (.gitignore:47 /**), so it will not ship; gate.sh mcp-tsc breaks on a fresh clone

- id: mcp-typecheck-fix
- status: rejected
- verified_by: atlas:verifier
- verified_at: 2026-12-08T14:51:07+00:00

## Evidence
- scripts/gate.sh mcp_tsc; .gitignore:47; git check-ignore -v scripts/mcp_typecheck.sh

## Reproduction
git check-ignore -v scripts/mcp_typecheck.sh; node scripts/rebuild_armada_bundles.mjs; scripts/mcp_typecheck.sh (rc=0); pytest plugins/armada/tests (47 passed)

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
