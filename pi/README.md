# Pi support

```bash
pi install git:github.com/w159/tech-tools      # or a local checkout path
```

The root `package.json` loads the atlas, armada and programmer skills plus `pi/index.ts`.

| Part | What Pi gets |
|---|---|
| `connectors.ts` | Armada MCP connectors that have credentials (env, `~/.config/atlas/atlas.env`, or saved Claude Code options). `ATLAS_PI_CONNECTORS=all\|none\|a,b` overrides. |
| `hooks.ts` | Every `hooks.json` entry of the three plugins: session boot, doctor, prompt hooks, tool guards, the completion gate, telemetry ingest and the subagent lifecycle. |
| `agents.ts` | `atlas_agent` tool: runs an atlas, armada or programmer agent in a child `pi -p` on the lead's model. |
| `ui.ts`, `statusline.ts` | The mods below, shared with the omp extension (`plugins/atlas/omp/`). |

## Mods

| Mod | What it shows on Pi |
|---|---|
| Status line | One entry in Pi's footer: running time and tool count, Atlas run state, fallow impact. Folder, tokens, cost, context and model stay in Pi's own footer and are not repeated. |
| Todo widget (HUD) | This session's Atlas board above the editor, 10 rows at most. |
| Team panel | The mission panel above the editor while an `atlas_team` team runs. |
| `atlas_team` | Tool to spawn, wait on and reap a tmux team; workers default to the `pi` harness. |
| `/atlas-core` | Contract, verdicts, offload and route for the project. |
| `/atlas-tui` | Hands the terminal to the Atlas Command Center TUI; `q` returns to Pi. |

The mods draw in the interactive TUI only. Print, JSON and RPC modes stay silent, except that `/atlas-core` answers in RPC. A mod that fails to load is reported and skipped; hooks, agents and connectors still register.

The todo widget fits the terminal width; the team panel hides below 22 columns.

Hooks: context added for a message sent while the model works arrives with the next tool result, else at the end of the turn, once. A `spawn-team` command in hook text is rewritten to carry `--harness pi`.

Switches, same as on omp: `ATLAS_STATUSLINE=off` (status line), `ATLAS_CHANNELS=off` (team panel), `ATLAS_REDUCED_MOTION=1` or `NO_COLOR` (no animation: the todo spinner holds one glyph; elapsed times still update).

## Not on Pi

- The atlas output style and omp's lead addendum.
- omp's in-process extension gates and helpers: advisor gate, delegation and shell routing, mandates, model tier routing, worker token budget. Pi gets the `hooks.json` gates only.
- The team panel does not open for `atlas_agent` calls, only for `atlas_team`.
- omp's usage columns (5-hour and 7-day limits, spend per provider): Pi's extension API has no rate limit reports.
