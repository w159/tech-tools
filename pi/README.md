# Atlas, Armada and Programmer on Pi

```bash
pi install git:github.com/w159/tech-tools      # or a local checkout path
```

Needs Node 22.19 or newer (as Pi does), Python 3 for the gates, and tmux for teams. The root `package.json`
loads the skills of all three plugins plus `pi/index.ts`. Tested with Pi 1.11.0.

| Part | What Pi gets |
|---|---|
| `hooks.ts`, `transcript.ts`, `claude-shape.ts` | Every hook of the three plugins, on the same Python scripts Claude Code runs: phase gates, git policy, dispatch and inline limits, commit check, recall, stop gate, done-claim check, notices, telemetry. |
| `style.ts` | The Atlas output style with Pi's tool names, and `todo_write`, whose list reaches the board the gates read. |
| `agents.ts`, `runs.ts`, `models.ts` | `atlas_agent`: any Atlas, Armada or Programmer agent in a Pi of its own, on the lead's provider. |
| `durable-worker.mjs` | Keeps each agent and tmux seat going after a crash ([below](#durable-agents)). |
| `context.ts` | billion-context for long sessions ([below](#long-sessions)). |
| `connectors.ts`, `connect.ts` | Armada's connectors and `/armada-config`. |
| `routing.ts` | The output cap of workers and the lean-ctx shell route, shared with omp. |
| `ui.ts`, `statusline.ts` | The mods below, shared with omp (`plugins/atlas/omp/`). |

## Durable agents

An agent or tmux seat whose Pi dies continues in its own saved session, by itself, with finished steps kept
([pi-durable](https://github.com/earendil-works/pi)). It costs no tokens, so it is always on. If the lead died too:

- The next session in that folder names the unfinished agent and its id; call `atlas_agent` with `resume` and that id.
- For a team: `atlas_team` with `resume`, or `atlas_mux.py resume --team <id>`.

A step that was running when the process died can run a second time. The agent is told to check it first.

## Long sessions

[billion-context](https://github.com/ranxianglei/billion-context) by ranxianglei (MIT), built on
[acp-kernel](https://github.com/ranxianglei/acp-kernel), lets the model fold finished parts of its own conversation into
summaries. It joins a session at 50,000 tokens, or 40% of a small window, in leads, agents and seats. Below that it is
not loaded and costs nothing. In the test jobs it cost more on ones ending around 60,000 to 90,000 tokens and halved
the longest ([numbers](../docs/audits/2026-12-23_pi-parity.md#billion-context)).

`ATLAS_BILLION_CONTEXT=on` loads it from the first request, `off` never; `ATLAS_BILLION_CONTEXT_AT=80000` moves the point.

## Connectors

`/armada-config` lists every connector and what it still needs. Pick one to sign in, replace a rejected key or sign out.
Values are typed into a dialog, never into the chat, and saved in `~/.config/atlas/atlas.env`, readable by you only. The
connector restarts in the same session.

| Command | What it does |
|---|---|
| `/armada-config ninjaone` | Sign in to one connector, or change it |
| `/armada-config asana` | Turn on a server that needs no key here (Asana, ClickUp, Fireflies, PDF), then sign in through `/mcp` |
| `/armada-config codemode only` | Code Mode in place of the connectors' own tools (`add` for both, `off`) |
| `/armada-config gateway https://<host>/mcp` | Your organization's gateway, then sign in through `/mcp` |

`ATLAS_PI_CONNECTORS=all|none|a,b` overrides which start.

## Mods

| Mod | What it shows on Pi |
|---|---|
| Status line | One entry in Pi's footer: phase, running time and tool count, Atlas run state, fallow impact, and how much of an Anthropic subscription's 5-hour and 7-day limits is used. |
| Todo widget (HUD) | This session's Atlas board above the editor, 10 rows at most. |
| Team panel | The mission panel above the editor while an `atlas_team` team runs. |
| `atlas_team` | Tool to spawn, wait on, resume and reap a tmux team; workers default to the `pi` harness. |
| `/atlas-core` | Contract, verdicts, offload and route for the project. |
| `/atlas-tui` | Hands the terminal to the Atlas Command Center TUI; `q` returns to Pi. |

The mods draw in the interactive TUI only. Print, JSON and RPC modes stay silent, except that `/atlas-core` answers in RPC. A mod that fails to load is reported and skipped; hooks, agents and connectors still register.

The todo widget fits the terminal width; the team panel hides below 22 columns.

Hooks: context added for a message sent while the model works arrives with the next tool result, else at the end of the turn, once. A `spawn-team` command in hook text is rewritten to carry `--harness pi`.

Switches, same as on omp: `ATLAS_STATUSLINE=off` (status line), `ATLAS_CHANNELS=off` (team panel), `ATLAS_REDUCED_MOTION=1` or `NO_COLOR` (no animation: the todo spinner holds one glyph; elapsed times still update).

## Not on Pi

- omp's advisor gate: Pi has no advisor, as Claude Code has none.
- Claude Code's own mods (the band and side pane). Pi has the widgets above.
- The team panel for a single `atlas_agent`; that agent shows its progress in its own tool row.

## Checking it

```bash
bun test ./pi/
python3 tools/atlas-lab/scripts/atlas_pi_rig.py --pi "$(command -v pi)"
```

The rig runs the real Pi against every gate, agent and connector above with a scripted model
([results](../docs/audits/2026-12-23_pi-parity.md)).
