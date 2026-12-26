# Atlas, Armada and Programmer on Pi

```bash
pi install git:github.com/w159/tech-tools      # or a local checkout path
```

Needs Node 22.19 or newer (as Pi does), Python 3 for the gates, and tmux for teams. The root `package.json`
loads the skills of all three plugins plus `pi/index.ts`. Tested with Pi 1.12.0.

| Part | What Pi gets |
|---|---|
| `hooks.ts`, `transcript.ts`, `claude-shape.ts` | Every hook of the three plugins, on the same Python scripts Claude Code runs: phase gates, git policy, dispatch and inline limits, commit check, recall, stop gate, done-claim check, notices, telemetry. |
| `style.ts` | The Atlas output style with Pi's tool names, and `todo_write`, whose list reaches the board the gates read. |
| `agents.ts`, `runs.ts`, `models.ts` | `atlas_agent`: any Atlas, Armada or Programmer agent in a Pi of its own, on the lead's provider. |
| `durable-worker.mjs` | Keeps each agent and tmux seat going after a crash ([below](#durable-agents)). |
| `context.ts` | billion-context for long sessions ([below](#long-sessions)). |
| `connectors.ts`, `connect.ts` | Armada's connectors and `/armada-config`. |
| `routing.ts` | The output cap of workers and the lean-ctx shell route, shared with omp. |
| `ui.ts`, `panel.ts`, `rows.ts`, `header.ts` | The card, the board and the transcript rows [below](#card-and-board). |
| `loop.ts` | `/atlas-loop` ([below](#loops)). |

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

## Card and board

![The Atlas card on Pi while it works](../img/showcase/pi-work.png)

One card above the prompt, in the colours of your Pi theme. It says what is going on: your request, the phases, the
plan with the current step lit, the agents that run, and the tests, checks, context and quality at a glance. When it is
your turn it shows the question; when Atlas sends the work back it names what is open.

| Command or click | What it does |
|---|---|
| `/atlas`, `Details` | Opens the board: overview, plan, agents, checks, activity. Arrow keys and Tab move, Esc closes |
| `/atlas plan` | Opens that tab |
| `Less`, `/atlas hide`, `/atlas show` | Folds the card to one line and brings it back |
| `/atlas-core` | Contract, verdicts, offload and routes of the project |
| `/atlas-tui` | Hands the terminal to the Command Center; `q` returns to Pi |

The buttons answer to the mouse in Pi's full-screen mode; elsewhere the card names the commands. In the transcript the
lead's header line has the colour of its phase, and a refusal, the todo list, an agent and a loop's round are one quiet
row each (ctrl+o shows all of it). The panels draw in the interactive TUI only. One that fails to load is reported and
skipped; hooks, agents and connectors still register.

`ATLAS_CARD=off` puts one line in Pi's footer instead, `ATLAS_STATUSLINE=off` leaves that out too. Light and dark, plain
ASCII, `NO_COLOR` and reduced motion: [Atlas README](../plugins/atlas/README.md#terminal-variables).

## Loops

![A loop on Pi in its second round](../img/showcase/pi-loop.png)

Pi has no loop of its own. `/atlas-loop` works in rounds until a command proves the task done:

```text
/atlas-loop --until 'npm test' fix the failing tests
/atlas-loop every 10m --until 'gh run view 123 --exit-status' look at the build and fix what broke
/atlas-loop pause | resume | stop
```

It stops by itself when the check passes, the rounds or the time are used up, or two rounds changed nothing, and it
pauses on Esc, on a question, on an error and when Pi closes. Every round passes the same gates as a message you type,
and is never taken for your approval. Options and rules: [Atlas README](../plugins/atlas/README.md#loops).

`atlas_team` spawns, waits on, resumes and reaps a tmux team; its workers default to the `pi` harness.

Hooks: context added for a message sent while the model works arrives with the next tool result, else at the end of the turn, once. A `spawn-team` command in hook text is rewritten to carry `--harness pi`.

## Not on Pi

- omp's advisor gate: Pi has no advisor, as Claude Code has none.
- `/atlas-todo` and `/atlas-msg`, which only Claude Code has.

## Checking it

```bash
bun test ./pi/
python3 tools/atlas-lab/scripts/atlas_pi_rig.py --pi "$(command -v pi)"
```

The rig runs the real Pi against every gate, agent and connector above with a scripted model
([results](../docs/audits/2026-12-23_pi-parity.md)).
