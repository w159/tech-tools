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
| `truncate.ts` | Cuts large tool results and saves the whole text ([below](#output-truncation)). |
| `contract.ts` | Puts lost prompt sections back and checks the reply header ([below](#contract-check)). |
| `ui.ts` and the modules it loads | The [mods](#mods) below; some are shared with omp (`plugins/atlas/omp/`). |
| `board.ts`, `panel.ts`, `rows.ts`, `header.ts` | The card above the prompt, the board behind it, and transcript rows. |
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
your turn it shows the question; when Atlas sends the work back it names what is open. On Pi it starts folded to two
rows, because the todo list has the plan: `More` unfolds it, `Less` folds it.

## Mods

| Command or click | What it does |
|---|---|
| Prompt box | The editor, with the project in its top border and a Bratty workspace tint. While empty, a hint row offers `/ commands` and `ctrl+alt+h home`; both click. `/` on an empty box opens the command deck. A line starting with `!` keeps Pi's border color. |
| Command deck | `/deck`, `ctrl+alt+k` or `/` in an empty prompt: every slash command, grouped and searchable, with use counts. Enter runs it (or puts it in the editor when it needs an argument), `^e` inserts it, `^p` pins, tab sorts, left/right changes group, esc clears the search then closes. A click selects, a second click runs; the wheel moves. |
| Home | The header of an empty session, and `/home` or `ctrl+alt+h` at any time: recent sessions, the repo, open work. Up/down, enter or `1`-`9` opens, esc or `q` closes; click and wheel work. A session resumes; a cut-off run puts a resume request in the editor. |
| Proof | `/proof` or `ctrl+alt+p`: files changed, the last checks and your open asks. Space or a click marks an ask done. A reply that claims done while code has no passing check gets a warning line under it; the model is not told. |
| Learning | `/atlas-learn`, `ctrl+alt+l` or a click on the rules in the footer: the rules Atlas wrote in this project, how often each failure came back with and without its rule, and the buttons `keep`, `drop`, `pause`, `try again` and `undo`. Two more tabs show the failures seen and how it learns ([below](#learning)). |
| Move bar | Above the prompt, five moves at most and `more`, only when there is something to do and nothing is running. Click sends; shift-click or right-click puts the text in the editor. `/moves` or `ctrl+alt+m` lists all, with why one cannot be sent: enter sends, `e` edits. `Commit and push` stays off the bar while the changed files are the ones the session started with and nothing was edited; `/moves` still sends it. |
| Push doctor | A failed `git push` gets its cause and fix appended to the tool result, and a `Fix push` move. It never pushes or fetches. |
| Window guard | Asks before a shell tool opens a window: allow once, allow for this session, or block. Workers and modes without a dialog block it. |
| Footer | Replaces Pi's footer. First line: folder, uptime, model, effort. Then context, 5-hour and 7-day meters beside the spend per provider (from 100 columns). Last line: branch and changed files, phase, agents, proof, header warning, Atlas facts and other statuses. Clicks: folder and branch open home; uptime, spend total and limit meters `/session`; model and providers `/model`; the context meter asks, then compacts; agents and proof open their screens; phase and Atlas facts open the board. |
| Spend | Dollars for usage billed per token. A subscription login shows `plan`, Claude included, until Anthropic's response headers say a request was billed as extra usage; only those requests count in dollars. A model with no token price shows `--`. The provider in use is listed first, with the selected model; without room for the table, its cost sits beside the model on the first line. |
| Status entry | Phase, running time and tool count, Atlas run state, fallow impact, and how much of an Anthropic subscription's 5-hour and 7-day limits is used. |
| Agents screen | `/atlas-agents` or `ctrl+alt+w`: running, unfinished and recent `atlas_agent` runs. Enter reads a run's brief and latest output, `s` stops a running one after a confirmation, `r` puts a resume request in the editor without sending it. A click selects, the wheel scrolls. |
| Autocomplete | `%` in the editor completes agent names, unfinished run ids, live team ids and open finding ids. |
| Cards | A Stop gate refusal, and `atlas_agent` / `atlas_team` calls and results, as short cards that expand. Stored text is unchanged. |
| Working row | Phase, running tool and working seats in the working row and terminal title. |
| Header | The `**ATLAS**` header line painted in its phase tone. A final reply without one gets one with the phase of the ledger, marked as added by Atlas. |
| Todo list | The plan of this session, directly above the prompt, grouped by gate phase. An item is struck through only when it is completed, has evidence, and (for test, implement and verify items) no edit is waiting for a passing check; until then it reads "done, not verified". On a short terminal, verified phases fold first. A finished list goes away with your next request. |
| Habits | Tells the agent to write a todo list by its third tool call and refuses edits and dispatches after that without one. Mentions a list that has not changed for 15 calls, and names `ctx_execute` after a large raw result. |
| Click outside | A left click outside any floating panel closes it, other packages' panels included. It sends esc, so a dialog reads it as "no". |
| `atlas_team` | Tool to spawn, wait on, resume and reap a tmux team; workers default to the `pi` harness. |
| `/atlas [overview\|plan\|agents\|checks\|activity]` | Opens the board, as does `ctrl+alt+a` or `Details` on the card. Arrow keys and Tab move, Esc closes. |
| `/atlas hide`, `/atlas show` | Fold and unfold the card. |
| `/atlas-core` | Contract, verdicts, offload and route for the project. |
| `/atlas-tui` | Hands the terminal to the Atlas Command Center TUI; `q` returns to Pi. |

Clicks and the wheel need Pi's fullscreen mode. `alt` is the option key on a Mac; the hints on screen name it that way.

Files the mods write: `atlas-deck.json` in Pi's agent folder (use counts and pins) and `~/.pi/agent/statusline-limits.json` (the last limits seen). Proof keeps its records as entries in the session. You may write `atlas-moves.json` in the agent folder to add moves: a list of `{label, text, ink?}`.

Recommended Pi settings: `quietStartup: true`, and `enabled: false` for `pi-open-tui`, which draws a footer too.

The mods draw in the interactive TUI only. Print, JSON and RPC modes stay silent, except that `/atlas-core` answers in RPC. A mod that fails to load is reported and skipped; hooks, agents and connectors still register.

With the card off, a running loop is named in the footer; `ATLAS_STATUSLINE=off` leaves that out. Light and dark, plain
ASCII, `NO_COLOR` and reduced motion: [Atlas README](../plugins/atlas/README.md#terminal-variables).

## Learning

![A kept rule, its counts and its buttons](../img/showcase/pi-learn.png)

Atlas counts commands that could not run, edits that missed and Stop gate refusals. A failure seen in two sessions gets a
one-line rule, half of the sessions start with it, and it is kept or dropped by the result
([design](../docs/architecture/learning-loop.md), [evidence](../docs/audits/2026-12-29_pi-learning-loop.md)).

- `rules`: each rule with its count with and without it, its history, and `keep`, `pause`, `drop`, `try again` and `undo`.
- `failures`: what came back and how often. `ask my model for a rule` sends the failure to the model you have selected and
  shows the cost with your other spend; the rule waits until you press `try it`. `write a rule` takes your own words.
- `how it learns`: which way of writing rules is drawn next, and how many sessions each solved failure took.

The footer names a rule when one was just written, kept or dropped, and otherwise how many are in use. The same loop runs
in omp and Claude Code without this screen.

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

Switches:

| Switch | Turns off |
|---|---|
| `ATLAS_PI_HABITS=off` | The todo list and context tool reminders, and the refusal of an edit without a list. |
| `ATLAS_PI_TODOS=off` | The todo widget. |
| `ATLAS_GATE_HEADER=off` | The header added to a reply without one, and the Stop gate check for it. |
| `ATLAS_PI_CLICK_OUTSIDE=off` | Closing a panel with a click outside it. |
| `ATLAS_CARD=off` | The card above the prompt; `/atlas` still opens the board |
| `ATLAS_PI_FOOTER=off` | Footer (Pi's own comes back) |
| `ATLAS_PI_PROMPT=off` | Prompt box (Pi's editor comes back; clicks that run a command stop working) |
| `ATLAS_PI_DECK=off` | Command deck (`/` types as usual) |
| `ATLAS_PI_HOME=off` | Home |
| `ATLAS_PI_PROOF=off` | Proof |
| `ATLAS_LEARN=off` | Learning altogether: no failure is counted, no rule is written or shown |
| `ATLAS_PI_LEARN=off` | The learning screen and its footer text; the rules stay |
| `ATLAS_PI_MOVES=off` | Move bar and `/moves` |
| `ATLAS_PI_PUSH_DOCTOR=off` | Push doctor |
| `ATLAS_PI_WINDOW_GUARD=off` | Window guard |
| `ATLAS_PI_AGENTS_SCREEN=off` | Agents screen |
| `ATLAS_PI_AUTOCOMPLETE=off` | Autocomplete |
| `ATLAS_PI_CARDS=off` | Cards |
| `ATLAS_PI_WORKING=off` | Working row and title |
| `ATLAS_PI_TRUNCATE=off` | Output truncation |
| `ATLAS_HEADER=off` or `NO_COLOR` | Header colour |
| `ATLAS_STYLE=off` | Output style in the system prompt |
| `ATLAS_STATUSLINE=off` | Status entry (as on omp) |
| `ATLAS_REDUCED_MOTION=1` or `NO_COLOR` | Animation: spinners hold one glyph, elapsed times still update |

## Output truncation

A tool result over Pi's line or byte limit is cut for the model, in leads, workers and print mode: the end is kept for
errors and command-like tools, the start for the rest, and `STATUS:` lines from the cut part are repeated. The whole text
goes to a private file in the temp folder (kept 7 days) that the notice names; if it cannot be saved, nothing is cut.
The hooks still read the whole text, up to 4,000,000 characters (beyond that, its first and last halves). Not cut: `read`,
`bash`, `powershell`, `grep`, `find`, `ls`, `codemode`, `SKILL.md`, results that already name their full output, and
calls made by a script.

## Contract check

Before each model request, the style, hook and tool-name prompt sections are put back if they would be missing. A final
reply without the `**ATLAS**` header line, or naming another phase than the ledger, shows in the footer. Nothing is
blocked; the Stop gate still does that. SessionStart runs again after a compaction.

## Beside other Pi packages

Atlas judges a command wherever it starts. The git policy and the phase gate also read `bg_run` (pi-background-tasks),
`exec_command` (pi-codex-conversion), context-mode's `ctx_execute` and `ctx_batch`, and the direct `shell("...")` calls in
a `workflow` script (pi-extensible-workflows). A command such a script assembles at run time is not seen.

Agents that another package runs load `child.ts`'s short version of Atlas: the gates around each tool call, without the
style, the Stop gate or the session bookkeeping. pi-subagents starts its foreground agents without your extensions, so
`guard-children.ts` registers the gates, and `~/.pi/agent/extensions/permission-gate.ts` if you have it, as required in
every local child. If that fails, no such agent starts and the refusal says why. `bg_delegate` and `fusion_*` agents
load no extensions at all; they have no shell and no write tools.

## Not on Pi

- omp's advisor gate: Pi has no advisor, as Claude Code has none.
- `/atlas-todo` and `/atlas-msg`, which only Claude Code has.

## Checking it

```bash
bun test ./pi/
scripts/pi_tui_smoke.sh   # the real pi in a detached tmux session with a scripted model; part of scripts/gate.sh
python3 tools/atlas-lab/scripts/atlas_pi_rig.py --pi "$(command -v pi)"
```

The rig runs the real Pi against every gate, agent and connector above with a scripted model
([results](../docs/audits/2026-12-23_pi-parity.md)).
