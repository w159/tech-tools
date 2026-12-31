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
| `jobs.ts` | Reads the background jobs that pi-background-tasks records in `.pi/tasks`, for the panel, the Agents screen and the Stop gate. |
| `side.ts`, `board.ts`, `panel.ts` | The side panel, the row that stands in for it in a narrow window, and the board behind it. |
| `badge.ts`, `steps.ts`, `tools.ts`, `rows.ts`, `cards.ts`, `header.ts` | How the conversation looks: a badge for every kind of thing that happens, one line of each kind for the steps between two replies, one line per agent, and the badge of the reply. |
| `look.ts`, `kit.ts`, `frame.ts`, `pointer.ts`, `backdrop.ts`, `screen.ts` | What every screen shares ([design](../docs/architecture/pi-tui.md)). |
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

## The screen

![Atlas on Pi in Ghostty while it works](../img/showcase/pi-work.png)

Each fact has one place, and what needs nothing from you is not drawn.

| Where | What it says |
|---|---|
| Side panel | The project and branch, what happens now, the plan, the background jobs with the last line each printed, the agents, the changes and whether a check has passed since, the screenshots it took of its work, and what the session uses. From 118 columns on; `Hide panel` in the bar at the bottom closes it. A narrower window gets one row above the prompt instead. |
| Conversation | Every line opens with a badge: a glyph, a name and a color, all equally wide, so what they are about stands in one column. A phase (`Research`, `Implement`, `Verify`) is a full fill; the steps under it (`Read`, `Search`, `Run`, `Edit`, `Tool`, `Agent`, `Gate`, `Check`) are tints, one line for each kind with its results as pills. While Atlas works, the newest three parts are in view (four, while there are no more) and the older ones are pills in the line `Work` above them. A finished request is `Work` and one line of each kind above its answer. A failure says why under its line while it is the last thing that happened, and a gate says why in its line; both go once the same thing worked and stay while it did not. Click a line to list its steps, a step to see all of it, and `Work` to see the parts; `ctrl+o` opens Pi's full view of every call. Remarks between two calls fold with the calls, except a question or a warning to you; the model's thinking is out of the way until `ctrl+t`. A call through an MCP adapter is one of the steps, named by the tool it reaches. An agent has a line of its own with its result as a pill. When Atlas sends a reply back, that is one `Gate` line with the first thing it wants; `ctrl+o` shows the rest. |
| Working row | What Atlas does this second in words (`Running the tests`), for how long, and `Stop`. |
| Buttons above the prompt | What makes sense next: the answers a reply offers, a way out of an error, or the tasks that fit this project now: finish what is open, check, commit, push, bump and release, review, test, refactor. Nothing while Atlas works. |
| Prompt | One field. `/` in it opens the commands. |
| Bar at the bottom | `Optimize`, `Commands`, `Home`, `Hide panel` and the model. Where neither the statusline nor the panel is shown, also the context, the spend, and a limit once it runs low. |
| Statusline | Under the bar, with or without the panel. At the start: the project, the branch and how long Atlas has been open, then the context, the 5-hour and the 7-day limit, each with a meter, beside what each provider used. In a window of at least 60 columns and 24 rows. A click opens the details, on the context it offers to compact. Every item can be moved, restyled or left out ([below](#statusline-and-settings)). |

Everything that can be clicked is a button, has a `›` or lights up under the pointer. Clicks need Pi's full-screen mode,
which is its default.

### Colors

| Color | What it stands for |
|---|---|
| Blue | Looking: files read, searches, commands that only show something |
| Violet | Changing: files edited, with the lines added and removed; the phase `Implement` |
| Teal | Another agent and what it came back with; the phase `Verify` |
| Slate | Routine: other commands, remarks, the line `Work` |
| Green | A check that passed and still holds. After a later edit it turns amber: `5 tests passed before the last edit` |
| Amber | Worth a look: a program that is not installed, a check whose result the command hides (`Tests: result unclear`), a call Atlas held back, a request you stopped |
| Red | A check that fails, or what broke just now |

A window of less than 44 columns shows the glyph of a badge without its name.

An extension of your own that shortens tool rows (a limit of two lines for each call, say) shortens these lines as well, and
what is cut can be the check that failed. Let it skip Atlas's rows, or turn it off.

## Screens

| Screen | How to open it | What it does |
|---|---|---|
| Home | An empty session, `Home`, `/home`, `ctrl+alt+h` | Sessions to go back to, runs that were cut off, the repository, and how the last requests went. In a project without sessions it offers four first requests; a click puts one in the prompt. |
| Commands | `Commands`, `/deck`, `ctrl+alt+k`, or `/` in an empty prompt | Every slash command, grouped and searchable, the most used first. `Run`, `Edit first`, `Pin`. A second click on a command runs it. |
| Quick actions | `More`, `/moves`, `ctrl+alt+m` | Every move that can be sent now; the others are behind `Show more`, with the reason. |
| Proof | The changes in the panel, `/proof`, `ctrl+alt+p` | Files changed, the last checks and your open asks. A click marks an ask done. |
| Agents | The agents in the panel, `/atlas-agents`, `ctrl+alt+w` | Running, unfinished and recent `atlas_agent` runs: read, stop, resume. Also what `bg_run`, `bg_delegate` and Fusion run in the background, with their output as it comes; `/kill <id>` stops one. |
| Learning | `/atlas-learn`, `ctrl+alt+l` | What Atlas does differently in this project, with a switch for each, then the rules it wrote and what each one did ([below](#learning)). |
| Settings | `/atlas-settings` | The statusline, themes for Bratty and Pi, and the terminal ([below](#statusline-and-settings)). |
| Board | The state in the panel, `/atlas [overview\|plan\|agents\|checks\|activity]`, `ctrl+alt+a` | The five tabs that Claude Code and omp have too. |

`Close`, a click outside or Esc closes any of them. The arrow keys, Enter, Tab and the wheel work everywhere.
`alt` is the option key on a Mac.

## Statusline and settings

`/atlas-settings` opens the settings, and so does the button `Settings` once you put it in the statusline. Everything is
saved as you change it, and the real statusline is drawn at the top while you edit. The buttons do what the keys beside them do; `W` and `S` change the preview's width and figures. Where the session has no figure yet, the preview fills in an example, so every item can be seen and arranged; on a plan it never shows a price.
`Undo` (or `Z`) takes back the last
change, also a theme or a terminal setting, as long as the settings are open. A file that was edited by something else
since is left alone, and the page says so.

| Page | What you set |
|---|---|
| Layout | A ready-made layout to start from (`Atlas`, `Classic`, `Minimal`, `Pills`, `Columns`, `Workbench`, `Everything`, `Plain ASCII`), up to 6 rows, the order of the items, and left, center or right for each. Shift and an arrow key move an item. `Atlas`, `Classic` and `Everything` hold the two-column grid: context, 5-hour and 7-day limit beside the session and each provider. Its rows stay when a figure is not known yet (`--%`). `Classic` is the older statusline: emoji, half-height heat bars and short labels. |
| Items | Every item, shown or hidden. Enter opens one: place, icon, colors, look, animation, and what it does when there is no room: get shorter, drop out, wrap to a new line or stay, and which one gives way first. |
| Buttons | Your own: a button that runs a Pi command, sends a prompt or runs a shell command, a fixed text, or the output of a command that repeats. A shell command is asked about before its first run. |
| Style | Icon set (Nerd Font, emoji, plain signs or ASCII), meters, spacing, motion and its speed, and the window size under which the statusline goes. |
| Themes | The 68 themes that come with Bratty and your own Ghostty and Bratty ones, with a sample. Enter gives Bratty and Pi the same colors, for light, dark or both. |
| Terminal | Bratty: font, size, cursor, window, mouse, right-click, copy on select, clipboard, keys and history. Pi: full-screen mode, its copy on select, scrollbar and wheel. |

What it cannot do, and says on its pages:

- The first change of Bratty's config keeps the old file beside it as `config.before-atlas`. Only the lines you change are
  touched. If there was no config, that backup is an empty file. A file that your config includes wins over it, and the page names that file.
- Bratty applies a change at once when it knows `bratty reload-config`. An older Bratty needs `Reload Configuration` or a
  restart. Padding and history count for panes opened from then on, and a pane you zoomed by hand keeps its font size.
- Bratty has no menu on a right-click in the terminal; you choose what a right-click does instead. It ignores opacity, blur and the bell.
- Pi's own settings, and a change of light and dark that Pi follows by itself, need a restart of Pi. Another open Pi shows
  a new statusline after its restart.

### Cost

While the model in use belongs to a plan, no amount is shown. On a model billed by use, the amount counts only what was
billed, also after you changed the model or the account in the session. Where the way of billing or the price is not known,
it says `cost unknown`, or `$1.20 + unknown`. A Claude plan token given as a key (`ANTHROPIC_OAUTH_TOKEN`) counts as a plan.
In a session from before Atlas recorded the billing, the older usage is `unknown` for a provider that has both plans and
keys, because today's login does not say how it was paid. Prices are the ones Pi lists; the invoice of the provider is the last word.

## Which version runs

Home shows it (`Atlas 19.8.0`). From a shell:

```bash
pi list && git -C ~/.pi/agent/git/github.com/w159/tech-tools log -1 --format='%h %s'
```

`pi update git:github.com/w159/tech-tools` changes the files; a Pi that is open goes on with the version it started with.
`Load Atlas <version>` above the prompt, `/reload` or a restart brings the new one. "Already up to date" means that the
files are at the newest commit of the branch or tag they follow, so check two things when an update seems to be missing:
`pi list` shows a source with `@something` at its end (it stays at that tag or branch), or the folder above is on a branch
other than `main` (`git -C ~/.pi/agent/git/github.com/w159/tech-tools status -sb`).

## What else is added

| Part | What it does |
|---|---|
| Moves | What is wrong comes first, then what you use at such a moment in this project; one you never use there rests, and a request you typed three times becomes one ([how](../docs/architecture/learning-loop.md#the-quick-buttons)). A click sends; shift-click or right-click puts the text in the prompt first. `Commit and push` stays away while the changed files are the ones the session started with. `Review`, `Test` and `Refactor` are about the changed files, or those of the last commit, and fill the row when little else is due; they wait while something is broken. Add your own in `atlas-moves.json` in Pi's agent folder: a list of `{label, text, ink?}`. |
| Optimize | The first button under the prompt, always there. The model in use rewrites your draft into a finished prompt, by [these rules](../docs/architecture/pi-optimize-prompting.md), and puts it back in the field; nothing is sent. It is one call: about 1 to 6 seconds and at most about 2 cents with Opus 5.6. So that the prompt can name the right place, Atlas looks on your machine for files whose names share words with your draft, in the whole git project, and sends up to 25 of those names along. No file is opened. The last four messages (cut at 1200 characters each) and the names of the changed files go along too, so it knows what "it" is. The button then says `Undo optimize`, and once you changed the new words `My first words` beside it brings yours back. With nothing or one word typed it says what it needs. Outside a git project no names go along. When the new prompt names a path your git project does not have, you are told; bare file names, and paths with an ending no file of the project has, are not checked. When the model fails, refuses, or leaves out an @mention, a link or most of a long paste, your words stay and it says why. `/optimize <request>` does the same. If you type meanwhile, your text stays. A second click stops it. |
| Plan | An item counts as done only when it is completed, has evidence, and (for test, implement and verify items) no edit is waiting for a passing check. The agent is told to write a plan by its third tool call, and edits and dispatches after that without one are refused. |
| Proof warning | A reply that claims done while code has no passing check gets a line under it; the model is not told. |
| Push doctor | A failed `git push` gets its cause and fix appended to the tool result, and a `Fix push` move. It never pushes or fetches. |
| Window guard | Asks before a shell tool opens a window: allow once, allow for this session, or block. Workers and modes without a dialog block it. |
| Spend | Dollars only for usage billed by use, and none while the model in use belongs to a plan ([how](#cost)). A Claude login counts as a plan until Anthropic's response headers say that a request was billed as extra usage; only those requests count in dollars. |
| Questions | `atlas_ask`: the agent asks in a dialog with buttons. Your pick counts as your approval the first time, for the gates too, for exactly what it says, for two hours or until you write anything but a go-on ("yes, thanks", "continue"), in the chat or as your own answer in a later dialog. Picking an option that says no to it ends it too. |
| Autocomplete | `%` in the prompt completes agent names, unfinished run ids, live team ids and open finding ids. |
| Reply label | The `**ATLAS**` header line of a reply as the badge of its phase; a reply without one gets the badge `Reply`. A final reply without one gets one with the phase of the ledger, marked as added by Atlas. |
| Notices | Lines that a screen already shows ("Atlas ready", the score of the last run) are left out of the conversation; `ATLAS_QUIET=off` brings them back. |
| `atlas_team` | Tool to spawn, wait on, resume and reap a tmux team; workers default to the `pi` harness. |
| `/atlas-core` | Contract, verdicts, offload and route for the project. |
| `/atlas-tui` | Hands the terminal to the Atlas Command Center TUI; `q` returns to Pi. |

## What your terminal gets

| Terminal | What changes |
|---|---|
| Ghostty, kitty | Round buttons and icons, a hand over what can be clicked, and, with `ATLAS_PI_PROGRESS=on`, the plan in the terminal's own progress bar |
| WezTerm | Round buttons and icons |
| Any other, and `ATLAS_GLYPHS=off` | Square buttons and plain signs. `ATLAS_GLYPHS=on` turns round ones on for a terminal with a Nerd Font |
| Inside tmux | As the terminal around it, without the hand and the progress bar |
| `NO_COLOR`, `ATLAS_ASCII=1` | Brackets around buttons, no colour or no Unicode |

The colours come from your Pi theme, light or dark. Pi's own default theme is tuned to match; `ATLAS_PI_THEME=off` leaves
it alone, and a theme you chose is changed only when you apply another one in the settings.

Files the mods write: `atlas-deck.json` in Pi's agent folder (use counts and pins) and
`~/.pi/agent/statusline-limits.json` (the last limits seen). The settings write `atlas-statusline.json`,
`atlas-theme-before.json` and `themes/atlas-*.json` there, Pi's `settings.json`, and Bratty's `config`. Proof keeps its records as entries in the session.

Recommended Pi settings: `quietStartup: true`, and `enabled: false` for `pi-open-tui`, which draws a footer too.

The mods draw in the interactive TUI only. Print, JSON and RPC modes stay silent, except that `/atlas-core` answers in RPC. A mod that fails to load is reported and skipped; hooks, agents and connectors still register.

With the panel off (`ATLAS_CARD=off`), a running loop is named in the bar at the bottom; `ATLAS_STATUSLINE=off` leaves that
and the statusline out. The other terminal variables: [Atlas README](../plugins/atlas/README.md#terminal-variables).

## Learning

![A kept rule, its counts and its buttons](../img/showcase/pi-learn.png)

Atlas counts commands that could not run, edits that missed and Stop gate refusals. A failure seen in two sessions gets a
one-line rule, half of the sessions start with it, and it is kept or dropped by the result
([design](../docs/architecture/learning-loop.md), [evidence](../docs/audits/2026-12-29_pi-learning-loop.md)).

On Pi Atlas also acts on what it learned: a test, lint or language program that this machine does not have is started the
way that works, and the agent is told. The first tab, `This project`, lists what is different here: its checks, files that go
together, corrected commands, and buttons made of what you keep typing. Each has a switch.

![What is different in this project, with a switch for each](../img/showcase/pi-this-project.png)

- `Rules`: each rule with its count with and without it, its history, and `Keep`, `Pause`, `Drop`, `Try again` and `Undo`.
- `Failures`: what came back and how often. `Ask my model for a rule` sends the failure to the model you have selected and
  shows the cost with your other spend; the rule waits until you press `Try it`. `Write a rule` takes your own words.
- `How it learns`: which way of writing rules is drawn next, and how many sessions each solved failure took.

The side panel names a rule when one was just written, kept or dropped, and otherwise how many are in use. The same loop runs
in omp and Claude Code without this screen.

## Loops

![A loop on Pi in its first round](../img/showcase/pi-loop.png)

Pi has no loop of its own. `/atlas-loop` works in rounds until a command proves the task done:

```text
/atlas-loop --until 'npm test' fix the failing tests
/atlas-loop every 10m --until 'gh run view 123 --exit-status' look at the build and fix what broke
/atlas-loop pause | resume | stop
```

It stops by itself when the check passes, the rounds or the time are used up, or two rounds changed nothing, and it
pauses on Esc, on a question, on an error and when Pi closes. The side panel shows the round and the last result, with
buttons to pause, resume and end it. Every round passes the same gates as a message you type,
and is never taken for your approval. Options and rules: [Atlas README](../plugins/atlas/README.md#loops).

`atlas_team` spawns, waits on, resumes and reaps a tmux team; its workers default to the `pi` harness.

Hooks: context added for a message sent while the model works arrives with the next tool result, else at the end of the turn, once. A `spawn-team` command in hook text is rewritten to carry `--harness pi`.

Switches:

| Switch | Turns off |
|---|---|
| `ATLAS_PI_HABITS=off` | The todo list and context tool reminders, and the refusal of an edit without a list. |
| `ATLAS_PI_TODOS=off` | The plan in the panel. |
| `ATLAS_GATE_HEADER=off` | The header added to a reply without one, and the Stop gate check for it. |
| `ATLAS_PI_CLICK_OUTSIDE=off` | Closing a panel with a click outside it. |
| `ATLAS_CARD=off` | The side panel and the row that stands in for it; `/atlas` still opens the board |
| `ATLAS_PI_FOOTER=off` | The bar at the bottom (Pi's footer comes back) |
| `ATLAS_PI_OPTIMIZE=off` | `Optimize` in the bar at the bottom |
| `ATLAS_PI_TOOLS=off` | The lines of pills and plain provider errors (Pi's blocks, thinking and the raw JSON come back) |
| `ATLAS_PI_THINKING=on` | Turns something on: the model's thinking stays in the conversation, as `ctrl+t` shows it |
| `ATLAS_PI_THEME=off` | The tuning of Pi's default theme |
| `ATLAS_GLYPHS=off` | Round buttons and icons |
| `ATLAS_QUIET=off` | The filter on notices |
| `ATLAS_PI_SETTINGS=off` | `/atlas-settings`; a statusline you saved stays |
| `ATLAS_PI_ASK=off` | The question dialog (`atlas_ask`) |
| `ATLAS_PI_PROMPT=off` | The prompt field (Pi's editor comes back; clicks that run a command stop working) |
| `ATLAS_PI_DECK=off` | Command deck (`/` types as usual) |
| `ATLAS_PI_HOME=off` | Home |
| `ATLAS_PI_PROOF=off` | Proof |
| `ATLAS_LEARN=off` | Learning altogether: no failure is counted, no rule is written or shown |
| `ATLAS_PI_LEARN=off` | The learning screen and its line in the panel; the rules stay |
| `ATLAS_PI_MOVES=off` | The buttons above the prompt and `/moves` |
| `ATLAS_PI_PUSH_DOCTOR=off` | Push doctor |
| `ATLAS_PI_WINDOW_GUARD=off` | Window guard |
| `ATLAS_PI_AGENTS_SCREEN=off` | Agents screen |
| `ATLAS_PI_AUTOCOMPLETE=off` | Autocomplete |
| `ATLAS_PI_CARDS=off` | The short rows of agents, teams and Stop gate refusals |
| `ATLAS_PI_WORKING=off` | Working row and title |
| `ATLAS_PI_TRUNCATE=off` | Output truncation |
| `ATLAS_HEADER=off` or `NO_COLOR` | The reply label |
| `ATLAS_STYLE=off` | Output style in the system prompt |
| `ATLAS_STATUSLINE=off` | Status entry and the statusline under the bar (as on omp) |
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
reply without the `**ATLAS**` header line, or naming another phase than the ledger, shows in the bar at the bottom. Nothing is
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
