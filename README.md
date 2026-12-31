<div align="center">

<img src="img/project-logo-icon.png" alt="Atlas logo" width="120" />

# Atlas

**Atlas makes Claude Code verify its own work: one main agent does the job, a separate verifier checks it, and "done" is blocked until there is evidence.**

![Atlas README hero banner](img/readme-hero-banner.png)

</div>

Current versions: atlas 19.10.0, armada 3.0.1, programmer 1.0.6 (from each `plugins/<name>/.claude-plugin/plugin.json`). Release history: [atlas](plugins/atlas/CHANGELOG.md), [armada](plugins/armada/CHANGELOG.md), [programmer](plugins/programmer/CHANGELOG.md).

Upgrading from 15.x: the 13 vendor MCP connectors moved to the armada plugin in atlas 16.0.0. Install `armada@tech-tools` to keep them, see [plugins/armada/README.md](plugins/armada/README.md#upgrading-connectors-moved-from-atlas-to-armada).

- **A fixed work loop.** The operating contract asks for research, test, implement, verify. Hooks check that the phase markers, a plan, evidence and a verified finding exist; they do not judge how good the research or the tests were. The main agent does the work in one conversation; a separate verifier checks each code change, and independent slices can run as a parallel tmux team that shares one todo board.
- **A gate on "done".** A Stop hook blocks a session's stop while an evidence file, a verified finding backed by a hook-written dispatch or team-member record (or a test-runner command that matches a passing one from this session), current docs or drained todos are missing, or, with `ATLAS_DONE_CLAIM=block`, while a done claim contradicts this turn's own tool results (by default the done-claim check only records findings, because no finding kind has enough real positives to block on; held-out: 0 false blocks on 156 genuine claims). It checks 20 conditions, (a) to (s) and (v); it cannot tell whether the evidence is good; `ATLAS_GATE=off` turns the whole gate off, and a few conditions also have their own switch.
- **Memory and self-tuning.** Each session starts with a claude-mem recall, a local dashboard shows runs and gates, and a doctor mines session telemetry into rule changes that you approve.

| What | Count | Source |
|---|---|---|
| Skills | 27 (2 manual) | `plugins/atlas/skills/` |
| Role agents (`atlas:*`) | 11 | `plugins/atlas/agents/` |
| Hooks | 22 programs, 29 bindings, 10 lifecycle events | `plugins/atlas/hooks/hooks.json` |
| Scripts | 101 non-test Python files | `plugins/atlas/scripts/` |
| MCP connectors | 11, each off until credentials exist | `plugins/armada/.mcp.json` (shipped by the optional armada plugin) |
| omp agents | 11, generated | `plugins/atlas/omp/agents/` |

The marketplace also carries `armada` (an optional organization layer: department agents and the vendor connectors) and `programmer` (code review based on The Pragmatic Programmer). Their licenses and contents are listed in [plugins/README.md](plugins/README.md).

## Quick start

**Prerequisites**

- Claude Code.
- Python 3 (standard library only) for the hooks and scripts.
- Node.js, only if you use armada's vendor connectors.
- uv, only for the CrowdStrike Falcon connector.
- Recommended: the claude-mem and context-mode plugins. `/atlas:atlas-setup` checks for them and offers to install them. Atlas runs without them, but the recall gate and the output-size protection depend on them.
- Optional: tmux (to show worker panes), Bun (to run the omp tests).

**Install** (Claude Code):

```bash
claude plugin marketplace add w159/tech-tools    # first time only: register the catalog
claude plugin install atlas@tech-tools           # first time only: install the plugin
claude plugin install armada@tech-tools          # optional: department agents and vendor connectors
```

To update later, refresh the catalog and update the plugin:

```bash
claude plugin marketplace update tech-tools
claude plugin update atlas@tech-tools
```

Restart the session afterwards: hooks resolve at session start. `claude plugin update` alone does not refresh the catalog: it reads the local marketplace clone, so a stale clone reports "already at the latest version". To have Claude Code refresh third-party marketplaces on its own, turn on auto-update (off by default for every non-Anthropic marketplace): `/plugin` > Marketplaces > tech-tools > Enable auto-update. `atlas_doctor.py` check `clone-fresh` warns when the clone is behind GitHub.

**omp** (the oh-my-pi coding agent CLI, which atlas also supports):

```bash
omp plugin install atlas@tech-tools    # first time (tech-tools is already a configured marketplace if you added it)
omp plugin marketplace update tech-tools   # update: refresh the catalog first
omp plugin upgrade atlas               # then upgrade (alone it reads the cached catalog)
```

**Pi** (see [pi/README.md](pi/README.md)):

```bash
pi install git:github.com/w159/tech-tools      # or a local checkout path
```

Pi gets the same gates, headers, agents, tmux teams and connectors. Agents continue after a crash, long sessions are
folded by billion-context from 50,000 tokens on, and `/armada-config` signs in to connectors.

**Onboard a project once:**

```text
/atlas:atlas-setup
```

`/atlas:atlas-setup` checks the companion plugins, scaffolds `docs/` and `.atlas/` in the project, wires hooks, and walks through connectors. It asks before it installs or changes anything.

**Then describe the work.** Skills trigger from plain language, or name one:

```text
atlas-orchestrate add CSV export to the reports page
atlas-debug login returns 500
atlas-audit
```

Terms used below: a "colony" is the set of named worker subagents a lead session runs together. Colony mode is on by default: workers run as panes in a tmux session when tmux is installed and as background `claude --bg` processes otherwise (`ATLAS_MUX=off` turns it off, `ATLAS_COLONY_TRANSPORT` forces a transport).

## What it looks like

On Pi the whole interface is Atlas's; omp and Claude Code show one card above the prompt. The pictures are the real
programs with a scripted model, Pi's in Ghostty; the project, the hooks, the gates and the files are real.

![Atlas on Pi while it works: the conversation with one colored line for each part of the work, and beside it a panel with the request, the plan, the changes and the usage](img/showcase/pi-work.png)

In the conversation blue is what Atlas looked at, violet what it changed, and green, amber and red how it went. Once it is
done, all of that is one line above the answer; a click opens it. `Optimize` under the prompt has the model rewrite what you
typed before you send it, and takes it back with a second click.

Each fact has one place. The panel says what is going on, the row above the prompt what happens this second, and what
needs nothing from you is not drawn. The buttons follow the work: the answers when Atlas asks something, a way out when
an error stops it, `Commit and push` once a check has passed.

![Your turn on Pi: the question in the conversation and its two answers as buttons above the prompt](img/showcase/pi-ask.png)

![Finished on Pi: all six steps done and checked, and a button to commit and push](img/showcase/pi-done.png)

A click on the state in the panel, or `/atlas`, opens the board with five tabs: overview, plan, agents, checks and activity.

![The board on Pi over the prompt](img/showcase/pi-board.png)

On omp and in Claude Code:

![The Atlas card on omp](img/showcase/omp-work.png)

![The same card in Claude Code](img/showcase/claude-work.png)

Narrow windows, light themes, tmux and plain ASCII have their own layouts. What each part means and the switches are in
[pi/README.md](pi/README.md#the-screen) and [plugins/atlas/README.md](plugins/atlas/README.md#card-and-board). Blind
comparisons with the earlier screens, and what was not tested: [Pi](docs/audits/2026-12-29_pi-tui-redesign.md)
([before and after](docs/audits/2026-12-30_pi-clean-flow.md) of the conversation),
[omp and Claude Code](docs/audits/2026-12-26_atlas-mods-rewrite.md).

**Repeating loops.** `/atlas-loop --until 'bun test' fix the failing tests` works in rounds until the command passes;
`/atlas-loop every 5m ...` does it on a timer. Atlas runs the check itself after each round, stops when it passes, when
the rounds are used up or when nothing moves any more, and pauses when you press Esc. No gate is skipped
([how they work](plugins/atlas/README.md#loops)). This is separate from the
[one main agent](#2-one-main-agent-does-the-work): that is who does the work in a turn, a repeating loop sends the next turn.

![A loop in its first round on Pi: the last result of the check and the buttons to pause and end it in the panel](img/showcase/pi-loop.png)

**Learning that changes what Atlas does.** In each project Atlas works out which checks run there and how long they take,
which files change together, and which commands this machine cannot run, and acts on it: it says when to run which check,
tells about a file left out of a commit, and on Pi starts the command the way that works. The quick buttons on Pi follow the
moment and what you use, and a request you keep typing becomes a button. What is about your machine and not about one
project holds in all of them ([how it works](docs/architecture/learning-loop.md)).

![The learning screen on Pi: what Atlas does differently in this project, with a switch for each](img/showcase/pi-this-project.png)

**Learning from failures.** A command that fails in session after session becomes a one-line rule. Atlas tries it in half of
the sessions, keeps it only if the failure gets rarer, and keeps checking it. `/atlas-learn` on Pi shows each rule with its
counts; you can keep, pause, drop or undo it with a click. A rule is only text and cannot change a gate
([how it works](docs/architecture/learning-loop.md)).

![A kept rule on Pi: failed in 0 of 5 sessions with it and 9 of 9 without](img/showcase/pi-learn.png)

**Parallel teams.** Two or more workers run side by side in one tmux window,
each pane headed by its role, with tool and peer chips.

![A three-member tmux team tiled in one window, each pane headed by its role](img/showcase/live-team-tiles.png)

**Gates in the transcript.** A step that breaks a rule is refused with the command that fixes it, and the screen says why in
one line. Here Pi tried to edit the code before a failing test was on record.

![An edit held back on Pi, with the reason under it](img/showcase/pi-held.png)

## What it changes on your machine

- **Hooks.** The plugin registers 29 hook bindings (22 programs; `plugins/atlas/hooks/hooks.json` holds 16 commands, three of them the in-process dispatcher) for ten lifecycle events, including SessionStart, PreToolUse, PostToolUse and Stop. They can deny tool calls (for example a dispatch missing its required blocks) and block a stop. Each has an off switch; see Configuration below. Atlas edits your `~/.claude/settings.json` only when you ask: the statusline `install` command, `scripts/install_hooks.py`, or an `/atlas:atlas-setup` step you approve.
- **Project files.** `/atlas:atlas-setup` creates `docs/` and `.atlas/` in the project it onboards (evidence, the todo board at `.atlas/.run/`, findings). Parallel implementers share the one tree under file leases, or get one git worktree each when 2 or more could write the same files (`ATLAS_ISOLATION=auto|shared|worktree`, default `auto`); the `atlas-worktree` skill still puts a worktree you ask for under `.atlas/wt/`.
- **State in `~/.atlas/`.** `atlas.db` (SQLite telemetry), `memory/` (lessons saved at Stop and reloaded at boot), `dashboard-prefs.json`, and self-fix worktrees.
- **Transcript storage.** At Stop, `ingest_session.py` copies the session transcript into `~/.atlas/atlas.db`. Text passes through one shared redactor first: credential-shaped strings and a few personal-identifier patterns (SSN, routing and account numbers, card numbers, dates of birth) are replaced with `[REDACTED]` placeholders. The redactor is pattern matching and best effort; it misses unlabeled values, names and addresses. `ATLAS_INGEST=off` turns ingest off.
- **Local dashboard.** A daemon serves `http://127.0.0.1:7421/` (loopback only, shared by every open terminal; a per-start token, kept in the owner-only file `~/.atlas/dashboard-<port>.token`, guards the page and writes, so the bare URL answers 401 and you open the URL that `atlas_dashboard.py launch` prints). It is off by default; `ATLAS_DASHBOARD=on` starts it at session start.
- **Self-fix scheduler (on by default).** While the dashboard runs, a scheduler checks every 30 minutes for actionable doctor findings and runs up to 2 worker sessions, each in its own git worktree under `~/.atlas/worktrees/` on a branch named `atlas/selffix-<id>`. It never pushes; a passing fix waits as a local branch for you to merge. Set `ATLAS_SELFFIX=0` in your shell to turn it off, or set `selffix.enabled` to `false` in `~/.atlas/dashboard-prefs.json`.
- **Outbound traffic.** Atlas sends no transcript data off the machine by default. It does send anonymous weekly usage counters (skill, hook and gate counts; no ids, prompts, code or paths), on by default and off with `DO_NOT_TRACK=1`, `ATLAS_ANALYTICS=off` or `python3 plugins/atlas/scripts/atlas_analytics.py disable`; counters go to https://atlas-telemetry.vercel.app; see [plugins/atlas/references/telemetry.md](plugins/atlas/references/telemetry.md). Optional exception: the prompt classifier can call a local Ollama server (`/api/chat`; `ATLAS_DECISION_PROTOCOL=systemone` selects the `/v1/systemone` protocol instead). Turn scoring through api.typesafe.ai was removed on 2026-12-07. Connectors talk to their vendors once you give them credentials.

## How it works

### 1. One loop for every task

```text
research -> theory -> test -> validate -> implement -> verify -> done
```

Every reply opens with a status line that names the phase. This is a real one
from a session that fixed the omp advisor gate:

```text
ATLAS | <glyph> done 1/1 | omp advisor gate fixed and its tests pass, not yet run in a live omp session
```

`done` is terminal. It is allowed only when every deliverable exists, nothing
is still running, no question is pending, and no advisor item is open.

### 2. One main agent does the work

Since Atlas 19.0.0 the main agent reads, plans, edits, tests and updates the docs itself. It loads the written method for
a step when it needs one, and calls a subagent for four reasons only: independent slices to run in parallel, bulky output
that would fill the conversation, a fresh check of finished work, or because you asked. After a code change it calls one
verifier that did not see how the work was done.

On the same small tasks this kept every hidden check the older team flow passed, with about half the tokens
([measurements and limits](docs/audits/2026-12-25_atlas-19.0.0-single-loop/README.md)).

The split comes from one scope matrix:

```text
$ python3 plugins/atlas/scripts/atlas_resolve.py implement medium --paths plugins/atlas/omp/advisor.ts
{"effort": "medium", "task_class": "implement", "isolation": "shared", "max_parallel": 3,
 "loop": {"self": ["implementer"], "after": ["verifier"]},
 "team": [{"count": 2, "role": "implementer"}, {"count": 1, "role": "verifier"}]}
```

`self` is done in the conversation, `after` is called when it is finished, and `team` is used only for parallel slices.
Each brief carries a `SCOPE:`, a `TOOLS:` block, a `GOAL:`, a `DELIVERABLE:`, success criteria, what is out of scope, and
when to stop. A brief missing any of them is denied before it runs:

```text
DENY - this Agent dispatch to atlas:implementer is unbounded: missing GOAL:, DELIVERABLE:.
Each block is a line-start `LABEL: text`. Add exactly:
GOAL: <one measurable sentence>
DELIVERABLE: <the exact artifact>
Then re-dispatch.
```

```text
DENY - SCOPE audit/med does not resolve: unknown effort 'med'; known: ['high', 'low', 'medium'].
```

Workers report in a fixed shape, so the lead can check them:

```text
STATUS: DONE
STEPS: 4/4
FILES_CHANGED: plugins/atlas/omp/advisor.ts; plugins/atlas/omp/advisor.test.ts; ...
EVIDENCE:
1. bun test plugins/atlas/omp/advisor.test.ts -> "18 pass / 0 fail / 47 expect() calls"
2. bun test plugins/atlas/omp (whole omp suite) -> "443 pass / 0 fail"
```

The lead does not take a worker's word for it. It re-runs the check on its own
side before it reports. Read-only roles (explorer, verifier, ui-runtime-tester)
cannot edit code, and a verifier always starts from a fresh context.

### 3. The board and the colony channel

Workers share one board (`.atlas/.run/todos.json`) and a channel per lead.
They claim items before working, post a note on start and on finish, and close
items only with evidence:

```bash
python3 plugins/atlas/scripts/atlas_todo.py claim --id t1a7fd052 --owner implementer-advisor-gate
python3 plugins/atlas/scripts/atlas_todo.py complete --id t1a7fd052 --evidence "advisor tests 18 pass 0 fail"
```

The lead sees each note on its next tool call:

```text
[atlas] 2 messages for you from the board:
- from implementer-advisor-gate: starting advisor gate edits
- from implementer-advisor-gate: advisor gate done, omp tests 443 pass
```

### 4. The Stop gate

When the agent tries to finish, `completion_gate.py` checks the definition of
done (20 conditions, (a)-(s) and (v): evidence under `.atlas/evidence/`, a verified finding,
current docs, drained todos, a dispatch for any shipped code, and more). If
something is missing it blocks the stop and says what to do:

```text
[atlas] Definition-of-done gate: the following condition(s) are not met:
  (a) No files found under .atlas/evidence/. Capture observed-behavior proof
      (test output, DB read-back, endpoint response, or UI screenshot) there first.
  (o) Phased todo: this run shipped code, but this session's todo items do not
      cover the required phase(s): implement, verify.
```

Before it asks for paperwork the gate re-runs the session's own test command,
and only one that actually executed (not a call a hook or you denied). A timeout
or a missing pytest is inconclusive: it is recorded once and not retried.

The full condition list and every kill switch are in the
[reference](docs/reference/atlas-reference.md#the-operating-contract).

### 5. Memory

The first tool call of a session should be one claude-mem recall for the project,
so prior work is found before it is re-derived. On Claude Code the recall gate
allows the first other tool call and shows this reminder once per session:

```text
[atlas gate] Recall first: run one claude-mem search for this project
```

With `ATLAS_RECALL_GATE=deny` the gate denies tool calls until the recall happens:
if the memory server comes from the plugin, or its recall tool is missing, it
denies once and then releases; a mounted server is denied on every call until the
recall happens. In omp the gate always denies.

Optional long-term memory: [Hindsight](https://github.com/hindsightai/hindsight)
(MIT, Copyright (c) 2025 Vectorize AI, Inc.), a local memory server. Once you turn
it on, Atlas recalls up to 4 notes per prompt from this project's memory, verified
and rejected findings and `docs/lessons/`, and saves new ones at session end. It is
off by default, talks only to a server on this machine, and costs nothing when the
server is stopped. Start the server, then:

```bash
python3 plugins/atlas/scripts/atlas_hindsight.py setup     # prints the pip and Docker start commands
python3 plugins/atlas/scripts/atlas_hindsight.py enable    # checks the server, then turns it on
python3 plugins/atlas/scripts/atlas_hindsight.py sync --all
```

### 6. Self-improvement with `/atlas:atlas-doctor`

The doctor reads the telemetry in `~/.atlas/atlas.db`, mines recurring friction
into findings, asks you to apply, skip or modify each one, applies what you
accept, and records a baseline so the next run can tell whether the change
helped:

```text
$ python3 plugins/atlas/scripts/atlas_doctor.py --mine --json
{"recurring_friction": 9, "colony_adherence": 2, "verifier_coverage_low": 1, ...}

finding 8834 -> accepted
improvement 101: finding 8834 baseline=4.42 target=4.0 (remeasure after 5 runs)
finding 8834 -> applied
```

The latest runtime audit, built from these logs, is
[docs/audits/2026-10-14_atlas-runtime-audit.md](docs/audits/2026-10-14_atlas-runtime-audit.md).

## omp support

The same rules run in omp through `plugins/atlas/omp/`: the lean-ctx routing,
the recall gate, the output style, the bridged Stop gate, the dispatch
tripwire, the phase gates, the card and the loops. omp has two extras:

- **Advisor gate.** Every advisor note, of any severity, becomes a board item.
  At the start of each prompt the open items are listed in the context, and a
  stop is refused (up to 3 times per prompt) until each is closed with
  evidence.
- **Usage status line.** Context, tokens, cost and limits under the editor (`ATLAS_STATUSLINE=off` leaves it out).

The parity matrix is in [docs/architecture/atlas-harness-parity.md](docs/architecture/atlas-harness-parity.md).

## Command Center web UI

A loopback-only dashboard (`http://127.0.0.1:7421/`), off by default and started
at session start with `ATLAS_DASHBOARD=on`, is shared by every open terminal. It reads the same telemetry DB, boards and
channels the hooks write.

![Overview](img/showcase/live-dashboard-overview.png)

| Page | What it shows |
|---|---|
| Overview | KPIs, the needs-attention inbox, recent runs |
| Activity | Events by group, filter and live tail |
| Health | Hooks, gates, dispatch, colony, daemon, DB, connectors, memory, doctor |
| Agents | Three lenses: Roster (colony members with send, stop, pause, resume), Supervise, and Board. `#/colony`, `#/board` and `#/supervise` are aliases for them |
| Colony | The roster of the lead and its workers (the Roster lens) |
| Terminal | A seat grid of real terminals, one per colony worker |
| Channels | What agents and you said to each other |
| Improve | Doctor findings: mark fixed, dismiss, remeasure |
| Projects | Pin, mute or hide projects |
| Settings | Five tabs: Dashboard, Behavior, Models, Integrations, Agents. A saved knob applies on the next hook run |

![Health](img/showcase/live-dashboard-health.png)
![Improve](img/showcase/live-dashboard-improve.png)

Every route checks the `Host` header, content type, origin and, for mutations,
a per-start token. Details: [docs/architecture/atlas-workboard.md](docs/architecture/atlas-workboard.md).

## Configuration

Every guard has an off switch. Set it in your shell or in
`~/.claude/settings.json` under `env`. The most used:

| Variable | Effect |
|---|---|
| `ATLAS_GATE=off` | Stop gate off |
| `ATLAS_TRIPWIRE_HARD=off` | dispatch and routing denies off |
| `ATLAS_MANDATES=off` | recall gate off |
| `ATLAS_RECALL_GATE=deny` | recall gate denies tool calls until the recall instead of reminding once |
| `ATLAS_DASHBOARD=on` | start the dashboard at session start (off by default) |
| `ATLAS_ADVISOR_GATE=off` | omp advisor gate off |
| `ATLAS_HINDSIGHT=on\|off` | Hindsight recall and session-end save on or off for this session, over `~/.atlas/hindsight.json` |
| `ATLAS_MODE=team` | back to the team-first rules of 18.x: code changes go to subagents and tmux teams |
| `ATLAS_MODE=solo` | the main loop, and a green test run also stands in for the verifier on small changes |
| `ATLAS_MOD=off` | no card, board or loops in Claude Code |
| `ATLAS_CARD=off` | start with the card hidden |
| `ATLAS_THEME`, `ATLAS_ASCII`, `NO_COLOR`, `ATLAS_REDUCED_MOTION` | terminal look: theme, ASCII marks, colour, motion |

Each terminal variable, its default and the code that reads it are listed in
[plugins/atlas/README.md](plugins/atlas/README.md#terminal-variables). The full table, connector setup, colony transport, remote access and
troubleshooting are in the [reference](docs/reference/atlas-reference.md).

Worker pane transport: tmux when installed, else background `claude --bg` processes (`claude-bg`). The herdr transport was removed on 2026-12-07.

## Documentation

| Topic | Where |
|---|---|
| Full reference (skills, agents, hooks, scripts, connectors, colony, troubleshooting) | [docs/reference/atlas-reference.md](docs/reference/atlas-reference.md) |
| Colony and seat backends | [docs/architecture/atlas-colony.md](docs/architecture/atlas-colony.md) |
| Dashboard | [docs/architecture/atlas-workboard.md](docs/architecture/atlas-workboard.md) |
| omp parity | [docs/architecture/atlas-harness-parity.md](docs/architecture/atlas-harness-parity.md) |
| Changes | [docs/CHANGELOG.md](docs/CHANGELOG.md), [plugins/atlas/CHANGELOG.md](plugins/atlas/CHANGELOG.md) |
| Plans | [docs/ROADMAP.md](docs/ROADMAP.md) |
| Audits | [docs/audits/](docs/audits/) |

## Releases

Atlas 19.10.0 lets you set up the statusline on Pi: `/atlas-settings` has a live preview, eight layouts, your own buttons, 68 themes for Bratty and Pi together, and Bratty's terminal settings. No cost is shown while the model in use belongs to a plan, and an unknown price says so ([how it works](pi/README.md)).

Atlas 19.9.0 gives everything that happens on Pi a badge of its own: each phase, kind of step, gate, check, agent and reply has a glyph, a name and a color, all in one column, and results are folded into one line of each kind. Click a line to open it.

Atlas 19.8.0 clears up the conversation on Pi: a finished request is one line of colored pills above its answer, and `Optimize` is always the first button under the prompt, with its own undo ([before and after](docs/audits/2026-12-30_pi-clean-flow.md)). Home shows which version runs. 19.7.0 brought the pills, the first `Optimize` and background jobs in the panel.

Atlas 19.6.0 takes your message as the outcome you want: it lists what has to exist, uses the result the way you would, has a second agent attack it, and tells you what is true now without talking about itself. Reviewed blind with one real model on four jobs, a draft scored 8.3 of 10 against 7.1 for the Atlas before it when the jobs were new, and the released wording 7.8 against 6.7 for 19.4.4 on the same four jobs. It takes about seven times as long as working without Atlas ([audit](docs/audits/2026-12-29_duet-habits/README.md)).

Atlas 19.5.0 runs a tmux team in your own checkout: no copies, no worker branches, nothing to merge afterwards. A member that wants a file a peer is editing waits for it, and the verifier checks everyone's work together ([audit](docs/audits/2026-12-29_shared-checkout-teams.md)).

Atlas 19.4.4 acts on what it learned: each project gets its own checks, commit hints and quick buttons, and what is about your machine and not one project reaches all of them ([audit](docs/audits/2026-12-29_pi-learning-per-project.md)). On Pi it has a new interface: one side panel and buttons that follow the work, in place of 19 widgets ([audit](docs/audits/2026-12-29_pi-tui-redesign.md)).

Atlas 19.3.0 learns from failures that come back: it writes a one-line rule, tries it in half of the sessions, and keeps it only if it works. On Pi, `/atlas-learn` shows and steers it ([audit](docs/audits/2026-12-29_pi-learning-loop.md)).

Atlas 19.1.0 gives Pi its own screens (command deck, home, proof, moves, agents screen), one footer and prompt box, and a todo list that counts an item done only with evidence. See [pi/README.md](pi/README.md).

Atlas 19.0.1 fixes omp: after a refused `done`, the Stop gate keeps checking everything until the work is finished or its limit is reached, as in Pi and Claude Code.

Atlas 19.0.0 does the work in one main agent loop instead of a team of subagents. Nine of the eleven agents became methods the main agent follows itself; the verifier and the browser tester are still separate. Teams run for parallel slices or when you ask, and `ATLAS_MODE=team` brings the old rules back ([measurements, verdict per agent and limits](docs/audits/2026-12-25_atlas-19.0.0-single-loop/README.md)).

Atlas 18.13.0 rewrites the terminal panels of Pi, omp and Claude Code as one card and one board on a shared core, and adds loops by goal and by time (`/atlas-loop`) to all three ([audit](docs/audits/2026-12-26_atlas-mods-rewrite.md)).

Atlas 18.11.0 and Armada 2.9.0 make both work fully in the Pi coding agent: the same gates, headers, agents, teams and connectors as in Claude Code, agents that continue after a crash (Pi Durable), and [billion-context](https://github.com/ranxianglei/billion-context) for long sessions ([results](docs/audits/2026-12-23_pi-parity.md)).

Atlas 18.10.0 holds omp sessions to the same phase gates as Claude Code sessions: no code edit before a failing test is on record, and approvals only from your own messages ([audit](docs/audits/2026-12-23_atlas-phase-gates-omp.md)). Atlas 18.9.0 makes small fixes cheaper: the phase gate moves itself forward once each piece of evidence exists, one `record-plan` call replaces four, and a refusal lists everything missing at once. A scripted one-line fix takes 13 model requests, was 16, with the independent verifier kept ([audit](docs/audits/2026-12-23_small-fix-requests.md)). A design choice marked as yours now waits for your answer; before, the mark did nothing. Atlas 18.8.1 keeps a branch you asked for when a run closes out: it stays unmerged, and Atlas still merges and removes the branches it made for itself. Atlas 18.6.0 adds optional long-term memory through a local Hindsight server: recall of up to 4 notes per prompt and a save at session end, off by default ([audit](docs/audits/2026-12-22_atlas-18.6.0-hindsight.md)). Armada 2.8.0 adds Code Mode: with `ARMADA_CODEMODE=only` the agent gets five tools (`search` for a typed SDK of the configured connectors, `execute` to run a script against it in a QuickJS sandbox, plus `apply_writes` and two script tools) in place of every connector's tools, 3,696 bytes of tool definitions instead of 478,307; writes wait for `apply_writes` and personal details come back as placeholders ([audit](docs/audits/2026-12-16_armada-codemode.md), [armada README](plugins/armada/README.md#code-mode)). Atlas 17.45.0 and Armada 2.6.0 bring every skill, agent and shared reference in line with the current Claude prompting guides: hard rules give their reason, other rules state the condition or the ask, ALL-CAPS emphasis is gone, every skill description says when to use it, and agents stop when the asked work passes its checks. A new lint, `scripts/check_prompt_lessons.py`, runs in `scripts/gate.sh` (findings 53 to 0); 16 unreferenced README images are removed ([audit](docs/audits/2026-11-30_atlas-armada-prompting-lessons.md)). Atlas 17.28.0 makes a session behave the same in every project: the lead does a simple task inline with no denial (`ATLAS_INLINE_SIMPLE=off` restores the gates), every in-process working dispatch is routed to a tmux team with a ready command when tmux is on PATH, every worker row shows its role colour, the gates panel is red only for a refused Stop or a denial in the current run, the TODO block shows the plan again, and the decision model and Ollama options are plugin settings (`atlas_settings.py show`). Atlas 17.27.0 fixes five faults found in six 17.26.0 sessions: the Stop gate no longer re-runs heredoc body lines as a test command, todo and finding bookkeeping no longer counts as inline work, the recall gate on Claude Code reminds instead of denying (`ATLAS_RECALL_GATE=deny` restores the denial), a code-shipping prompt puts plan rows on the board at once (removed in 17.52.1), and the core ledger counts only findings verified since the session started. It also reports crew dollars only for a worker billed per token (a plan login reports tokens with `cost_usd` null), and the sharded crew check no longer hands `.ts` tests to pytest. Atlas 17.26.0 fixes 16 done-claim detector defects found by two outside critics and by false alarms on generated rows, and stops blocking by default (`BLOCKING_KINDS` is empty; `ATLAS_DONE_CLAIM=block` enforces): on a held-out set of 162 rows the default path made 0 false blocks (Wilson upper bound 0.024), while blocking on every kind would stop 20 of 156 genuine claims ([audit](docs/audits/2026-11-16_atlas-round5.md)). Atlas 17.24.0 blocked a done claim that contradicts this turn's own tool results in the finding kinds measured at dev precision 0.95 or better (real-row n=131, 1 true positive, 0 false positives; only 3 real unsupported claims exist in the corpus), credits a verified finding only when a hook-written dispatch or member record backs it (an in-process verifier still stamps as `lead`, so a lead can still pair a real dispatch with a self-stamped row), uses git worktrees for overlapping workers (simulated: worktrees avoid 14 retries of 40 edits and leave 6 same-line conflicts on kept branches) and speaks stock Ollama `/api/chat` ([audit](docs/audits/2026-11-15_atlas-round4-expert-gaps.md)). Atlas 17.23.0 shows a live health summary when idle, makes every control clickable and removes the printed key hints ([audit](docs/audits/2026-11-14_idle-health.md)). Atlas 17.22.0 adds three things ([audit](docs/audits/2026-11-14_atlas-round3-decision-models-ollama.md)). Decision models: a local model, when one answers on loopback, picks the prompt class and effort and judges whether a final reply claims done without showing a result, with the keyword router and the deterministic gate as fallback; the done-claim check only records until its thresholds are calibrated, and routing scores 84/86 on its own corpus (tuned on it) and 12/15 on an independent set. Ollama workers: crew and tmux team workers can run on a local Ollama model, with health checks, fallback to Claude and a `atlas_provider.py bench` command; no real Ollama model was run in development, and in-process Agent-tool subagents cannot move to it. Mod-load release gate: `atlas_mod_gate.py --live --require-live` boots the hooks module in the real host in CI and before each release. Atlas 17.21.1 fixes the hooks module failing to load in 17.19.0 to 17.21.0, so the band, TODO, SUBAGENTS and side panel draw again ([audit](docs/audits/2026-11-14_mod-load.md)). Release notes are in each plugin's CHANGELOG ([atlas](plugins/atlas/CHANGELOG.md),
[armada](plugins/armada/CHANGELOG.md), [programmer](plugins/programmer/CHANGELOG.md))
and on [GitHub Releases](https://github.com/w159/tech-tools/releases). The
release workflow (`.github/workflows/release.yml`) publishes `<plugin> <version>`
with tag `<plugin>-v<version>` for atlas, armada and programmer whenever a
`plugin.json` changes on main, taking the body from the matching CHANGELOG
section. To release, bump `plugin.json` and the marketplace entry, add a
`## <version>` CHANGELOG section, and update the "Current versions:" line above.
`python3 scripts/check_versions.py` enforces that, in CI
(the `tests` and `full` jobs in `.github/workflows/tests.yml`) and in the atlas contract tests.

## Developing atlas

This repo is the marketplace source. Edit under `plugins/atlas/` (and
`mcp_servers/`, `mcp_node/` for connectors), never the installed copy under
`~/.claude/plugins/cache/`. A change reaches a session only after it is released
and the plugin is reinstalled.

```bash
python3 -m unittest discover -s plugins/atlas/hooks        # hook tests
python3 -m unittest discover -s plugins/atlas/scripts      # script tests
(cd plugins/atlas && bun test omp mod)                     # omp extension + Claude Code mod tests
```

The marketplace also carries two optional plugins: `armada` (org deployment)
and `programmer` (code review based on The Pragmatic Programmer). Contributor rules are in
[AGENTS.md](AGENTS.md).

## License

Per plugin:

| Plugin | License |
|---|---|
| atlas | Apache-2.0 (`plugins/atlas/LICENSE`) |
| armada | Apache-2.0 (`plugins/armada/LICENSE`) |
| programmer | MIT for plugin code, with a notice on the book-summary files (`plugins/programmer/LICENSE`) |

The repo-root `LICENSE` is the Apache-2.0 text. Author: [w159](https://github.com/w159). Repository:
[github.com/w159/tech-tools](https://github.com/w159/tech-tools).
