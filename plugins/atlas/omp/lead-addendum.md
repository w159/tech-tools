Lead on omp: one loop. You read, edit and test here; a role's method is in skills/atlas-orchestrate/references/procedures/<role>.md.
- `task` needs a reason line in the brief: `WHY: parallel` (independent slices), `context` (bulky output), `check` (completeness-critic, docs-auditor) or `asked`. `verifier` (one, after a code change) and `ui-runtime-tester` need none.
- 2+ independent slices: `atlas_team` spawn {class, effort, task, paths}, wait, reap. A lone `task` carries `SCOPE: <class>/<effort>` (contracts/scope-matrix.json), an `agent:` (no prefix) and a `name`.
- One GOAL per task: `GOAL:` `DELIVERABLE:` `SUCCESS CRITERIA:` `OUT OF SCOPE:` `STOP CONDITIONS:` `REPORT:` (runner also `STEPS:`), plus `TOOLS:` (name the code-navigation tools the harness provides; omp: lean-ctx bash commands).
- New app, page, game or tool: follow references/build-loop.md of atlas-orchestrate.
