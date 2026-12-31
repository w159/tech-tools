# Improvement loop journal

Append only, newest entry last. One entry per iteration: what shipped, metrics, what failed.

## Iteration 0: baseline, 2026-12-23

Shipped: the loop's four docs. No product code changed.

State measured: `main` at `dad0a61b` with 55 tracked files changed and 48 untracked entries, including the new Pi UI
modules. The results describe that working tree, not the commit. Pi 1.11.0.

| Command | Result |
|---|---|
| `bash scripts/gate.sh push </dev/null` | exit 0 in 36 s; 14 of 15 steps ran and passed |
| `bun test --timeout 20000 ./pi`, 3 runs | 180 pass, 0 fail in each; 19.3 s each |
| `bash scripts/pi_tui_smoke.sh` | RESULT PASS in 35 s |
| Lint or typecheck of `pi/` | none exists |
| Build | none needed |

Not checked:

- `mcp-tsc`: NOT RUN, the connectors have no `node_modules` here. The gate treats it as a warning.
- `attribution`: passed, but had no refs to check because nothing was being pushed.
- `scripts/gate.sh full`: not run.

Package checks: each package was loaded in a throwaway profile beside the owner's current packages. No model was called.
Tool and command counts exclude MCP tools.

| Package | Added | Load errors |
|---|---|---|
| `pi-subagents` | 23 tools, 25 commands | none |
| `pi-extensible-workflows` | 12 tools, 11 commands | none |
| `pi-background-tasks` | 11 tools, 10 commands | none |
| `@juicesharp/rpiv-todo` with `rpiv-i18n` | 1 tool, 2 commands | none |
| `pi-sleep-agent` | 1 command | none |
| `pi-subagents` and `pi-extensible-workflows` together | both sets | none; `/subagents` becomes `/subagents:1` and `/subagents:2` |

What failed: the first package checks ran inside agents. They inherited `ATLAS_PI_WORKER`, so the Atlas lead tools were
missing from their comparison. The five packages above were checked again from the lead. `pi-mcp-adapter` and
`@howaboua/pi-better-skills-tool` were not.
