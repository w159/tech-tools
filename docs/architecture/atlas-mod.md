# Atlas mod (Claude Code)

Terminal UI sections verified against main ef38fc50 (atlas 17.15.0) on 2026-11-13; sections dated earlier describe 12.x and are marked where the 17.15.0 section supersedes them. Earlier note, 2026-10-13 (atlas 12.0.0, the Command Center redesign): `claude plugin test plugins/atlas` passes 249 mod tests, 0 mod fail. The full plugin walk reports 169 additional failures, all pre-existing `plugins/atlas/colony/**` or `plugins/atlas/omp/**` files importing `bun:test`, which the plugin test host forbids (those suites stay on `bun test`). `bunx tsc --noEmit -p plugins/atlas/mod/tsconfig.json` is 0 errors. Paths are relative to `plugins/atlas/` unless they start with `docs/`.

The mod draws two native surfaces: a one-row band above the prompt and a tabbed sidebar pane (health/status/gates/channel). It also restyles five built-in Claude Code sites (the contract header, spinner, tool-use cards, turn receipt, prompt hint). Design rationale and decision log: `docs/plans/2026-10-13_atlas-command-center-redesign.md`. Earlier design history (the Client-pane Colony/Squad/Board/Channel/Collab tabs, persona sprites, the three-gutter-row band): `plugins/atlas/CHANGELOG.md` entries 11.0.0 through 11.1.7.

The Atlas mod is an in-process UI plugin module for Claude Code mods (Claude Code 2.1.287+). It brings the operating-contract route, the persona roster, the durable TODO board and a message field to the lead channel into the Claude Code terminal, with Atlas branding. It is the Claude-side twin of the omp channel widget (`omp/channel-view.ts`, `ATLAS_CHANNELS=off`); omp is a separate harness and stays as it is. The browser Command Center (`docs/architecture/atlas-workboard.md`) remains the browser front door; the mod is the in-terminal view.

## Requirements and activation

- Claude Code 2.1.287 or newer (mods). On older versions the `modules` key is ignored and the rest of the plugin keeps working.
- The mod is wired by the `modules` entry in `hooks/hooks.json`, in the same file as the existing hook bindings. `register(on, options)` in `mod/register.ts` is the entry point (a thin file that calls `register` in `mod/host/hooks.ts`); `claude plugin validate --json plugins/atlas` passes (success true, 0 errors).
- The mod runs in-process. Hook modules get no Node APIs: every file, process and network call goes through the mods `$` API.
- Lifecycle: `session.start` runs `boot` in `mod/host/hooks.ts`. It reads the kill switch, builds the first snapshot, and (interactive sessions only) starts every mod clock and registers its commands (`/atlas-core`, `/atlas-todo`). Commands and the long timers register once per loaded copy of the mod. A `/clear` raises `session.end` (reason clear) and no `session.start`, so `boot` also runs on `classic.SessionStart` with source `clear`; module state keeps the interactive flag across the clear. Without that second trigger the band, the todo board and the `/atlas-cc` pane stay blank or stale after `/clear`. The pane opens itself only when the terminal is fullscreen and wide enough (`shouldDock`); otherwise it stays closed until `/atlas-cc`.
- Where it runs: the CLI and the Desktop Code tab. Rendering is text-first everywhere. `claude -p` and the Agent SDK run mod hooks but draw nothing, so every `ui.*` call no-ops cleanly there.
- Kill switch: `ATLAS_MOD=off` disables the mod (band, sidebar, restyles, routing). The plugin's hooks and CLIs are unaffected.

## Surfaces

Both surfaces are drawn with native elements (`$.ui.resolve(e)` from the `ui.render` handlers for `AbovePrompt` and `Pane` in `register` in `mod/host/hooks.ts`), not `Client` surface modules: a `Client` only receives keys after a mouse click, so native Buttons and Inputs are required to join the engine's own focus ring.

### Terminal UI as shipped (atlas 17.15.0, main ef38fc50)

This section wins over the 12.x sections below where they differ. Paths are under `plugins/atlas/`.

- **One row per subagent.** A host row and a channel-registry member for one in-process subagent are joined by host agent id first, then by name (`mergeSquad`, `mod/data/squad.ts`; `queuedMembers`, `mod/data/live.ts:118`), so a member the host already lists is not also shown as dispatched, not listed.
- **Refused dispatch.** An `Agent` call that a PreToolUse hook refuses (a `{ deny }` result, or an error result starting `PreToolUse:<Tool> hook error:`) drops its provisional row: no `done` row, card or count (`isHookRefusal`, `mod/input/routing.ts:33`).
- **Slot order.** The band and its worker rows come first, then one blank row, then the HUD (TODO box, one blank, SUBAGENTS box; no box when every row finished more than `LINGER_MS` ago and none failed, `mod/view/hud/hud.ts:407`), so a host clip eats HUD rows, never the band (`atlasSlot`, `mod/host/handlers.ts`).
- **Height.** From 17.15.1 the slot is the rows drawn: the band row and the HUD rows, with no pad or lead rows (`composeFixed`, `mod/view/band/slot.ts`; `pad` and `lead` stay 0). 17.15.0 padded it to the host's whole budget, which left blank rows between the mod and the prompt. The HUD takes the rows of the budget the band leaves, up to `HUD_MAX_ROWS` = 6 (`mod/view/hud/hud.ts:450`; the cap binds `composeSlot`, `mod/view/band/slot.ts:85,112`, not `hudLines`), and folds when the plan is longer. The slot falls as finished rows leave during a run; after a rise it holds its height for `SLOT_FALL_HOLD_MS` = 1000 (`slot.ts:76,90-93`). A finished TODO or agent row older than `LINGER_MS` is counted on the summary row, not drawn (`isStale`, `mod/view/hud/hud-model.ts:93`). Under the cap, plan rows keep blocked, failed, waiting, running, fresh done, queued, in that order; agent rows keep running ahead of failed (`hud-model.ts:84-85`). `hud-state.json` carries `starved: false` always (`publishHudState`, `mod/host/handlers.ts`), so the status line prints in full.
- **Run start and end.** The clock starts at the person's prompt (`armedAt`, set in the prompt handler in `mod/host/hooks.ts` and read by `frameBeat` in `mod/host/frame.ts`) and ends on the host's own turn end with no grace (`stepRun`, `mod/view/band/band-motion.ts:70-77`; `END_GRACE_MS` applies only where the host gives no turn signal). The first done frame already shows the final time (`finalSecsOf`, `mod/view/band/band-motion.ts:86`). The band reads `idle` after `IDLE_AFTER_SECS = 30` (`mod/view/band/mission-layout.ts:221`). A closed run has one total, set at close and never raised after (`closedTotal`, `readRun`, `mod/view/band/band-motion.ts`): the done clock is frozen, and the band, run card, side panel and board print that figure. A run that ends with a failed worker or a refused stop reads `blocked`, not `idle`, until a new run starts (`failedOpen`, `runStateOf`, `mod/view/band/mission-layout.ts`).
- **Frame clock.** `FRAME_MS = 100` (`mod/view/band/band-motion.ts:51`), the loop armed by `armFrameLoop` and kept alive by `ensureFrameLoop` in `mod/host/frame.ts`: at most 10 redraws a second. One frame index per render is shared by every surface (`withSpinFrame`, `mod/design/atlas-ui.ts:647`).
- **Spinner set.** One set on every surface: circle quarters `◐◓◑◒` (`SPIN_FRAMES`, `mod/design/atlas-ui.ts`; `LEAD_FRAMES` and `leadSpinnerGlyph` are aliases kept for their readers) on the band lead and counts, TODO and SUBAGENTS rows and titles, panel agent and phase rows, board and cards; ASCII mode turns `|/-\`. `sharedSpinFrame` wraps at 4, the same phase as `spinFrameOf`, so the panel and the band never drift. The capture scorer reads row state from these marks.
- **Fit ladder.** `fitRows` (`mod/view/hud/hud-surface.ts:437`): progress rail, blank row, both closing rules together, finished TODO rows (`n/m · k done`), agent rows (down to one), TODO rows, the TODO box, the SUBAGENTS column names last. Overflow is one wording in the title: `figure · +N more` (`:172`), `3 running · +2 more` (`:285`). Boxes are closed on both blocks or flat on both, never a top rule without a bottom (`titleRow(..., flat)`, `:57`).
- **Truth.** The side panel draws the snapshot as is, with no hold. The phase is never `done` while a dispatch row is open or a worker runs (`currentPhase`, `mod/data/todos.ts:270`). The status tab's phase row is built from the band's own inputs and glyph function (`phaseRow`, `phaseGlyph`, `mod/view/panel/panel-layout.ts`), so it matches the band on one frame; lane and event times come from the same worker clock and one run start (`originOf`, `runBandModel`, `mod/host/frame.ts`). A row whose owner returned is a neutral `◉` with the word in 245 (`mod/view/hud/hud-surface.ts:25`). The lead header line is lower case with no `▌` after the host's `●` (`displayLine`, `mod/view/transcript/leadheader.ts:41`; the chip, `:64`).
- **Durations.** An agent's run is `m:ss` (`h:mm:ss` from an hour) on every surface (`elapsedClock`, `mod/design/atlas-ui.ts:413`). A plan row's `ran` and `elapsed ... of` detail is `mm:ss` (`mod/view/hud/hud.ts:99`, `mod/view/board/board-model.ts:66`).
- **Category colours.** Seven categories (phase, plan, agent, gate, context, calls, time) each own a `cat_*` token, mapped in `CATEGORY_TOKEN` (`mod/design/category.ts:9`) and defined in both `PALETTES` themes (`mod/design/atlas-ui.ts:29,35`) and `EXACT_256` (`:115`). Mocha: phase #d7afff, plan #87afff, agent #5fd7d7, gate #ff87d7, context #ffaf5f, calls #d7ff5f, time #5fffaf. The status tab uses them for section heads and the phase rail (`status-tab.ts:37-54`). Not yet checked in a live terminal.
- **Palette.** `PALETTE5` (`mod/design/atlas-ui.ts:405`): accent 141, ok 114, warn 179, error 203, neutrals 236, 240, 245, 252. In 256-colour output every surface is limited to those, the panel fills 234 and 235, and 231 as a fade's first step (`PALETTE_INDICES`, `mod/surface_indices.ts:24`, checked by `mod/view/surface-polish.test.ts:39`).
- **Done motion.** A done mark holds its first state `DONE_HOLD_MS = 1000` (`mod/motion/motion.ts:29`), then three `MOTION_STEP_MS = 200` beats (`:23`); the timer runs at `MOTION_FRAME_MS = 100` (`:16`).
- **Host load rules.** The host drops the whole mod if `$` is assigned, stored, returned or spread, or if mod code has a `.json` import or a dynamic `import()` (`mod/host-load-rules.test.ts:228`, `:232`; `hooks/test_atlas_contract.py:1858`).

#### The band, 12.x history (superseded by the list above)

Since 12.2.0 the band is the "Mission Control" panel: a framed multi-row block above the prompt (`mod/view/band/band.tsx` `bandTree`), drawn only for the terminal surface in an interactive session with the mod on. `mod/host/hooks.ts` hands it the snapshot, the `liveWorkers()` list, the gate groups, the column count, a row budget (`maxRows`) and the spinner tick. Rows, top to bottom:

- **Header rail**: brand pill, a phase rail over research, theory, test, implement, verify, done (`validate` and `blocked` are not drawn as rail stops), the `done/total` meter and the live worker count.
- **Worker lanes**: one lane per live worker with spinner, name, role, current tool and target, and an elapsed bar that fills over two minutes (`REF_MS`). MCP tools show their bare name (`mod/view/band/band.tsx` `shortTool`: `mcp__lean-ctx__ctx_shell` reads `ctx_shell`); the target is the basename of `file_path` or `path`, else the first 40 characters of `command`, `pattern` or `query` (`data/orchestration.ts` `targetOf`). Workers that do not fit collapse into a `+N more` row.
- **Channel ticker**: the newest channel notes (2 rows, `TICKER_ROWS`).
- **Footer**: open gates and todos.

Width tiers: >= 120 columns full; 80-119 drops role and target from the lanes; < 80 draws the header row only. When `maxRows` is short, `planRows` drops lanes first, then the ticker, then the footer; hidden workers win over the ticker (the ticker row is traded for `+N more`).

Pane floor: the engine places an unasked pane only from 144 columns (`DOCK_MIN_COLUMNS = 144` in `mod/host/atoms.ts`); below that the band is the only always-on surface.

Look since 12.3.0: the band is a filled Catppuccin Mocha truecolor panel. The title bar is a gradient (scope, wave, elapsed, live count, context; no dollar cost since 12.4.0); the phase rail is chevron pills with a shimmering current pill that follows the live phase; each lane carries a state chip, a filled tool chip, an eighth-block elapsed bar and a per-worker tool-call sparkline (a ring buffer fed by `onToolStart` and by tool uses read from team pane logs). A lane keeps its last tool, dimmed, between calls. The ticker is an IRC-style feed with hashed nick colors; the footer is a tasks bar plus gate chips. An idle band is two rows.

#### Truecolor in tmux

When Claude Code runs inside tmux, set `CLAUDE_CODE_TMUX_TRUECOLOR=1` and `COLORTERM=truecolor` in its environment. Without them the band, cards and reply header are quantized to the 256-color palette. Inside tmux (`TMUX` set) `colorMode()` returns `256` whatever `COLORTERM` says (`mod/design/atlas-ui.ts:81`): the host downgrades to 256 colours there, and the index-exact palette keeps the panel background grey instead of xterm index 17 (navy).

Worker segment details (12.1.0). The spinner frame comes from the current phase (`mod/design/theme.ts` `PHASE_FRAMES`: research, theory, test, implement, verify each have a 4-frame set; other phases use the default). The target is the file basename of the tool call's `file_path`, else the first 40 characters of the first line of its `command` (`data/orchestration.ts` `targetOf`), fitted to 16 cells. The age is `now - startedAt`, the time since the worker was first seen, not since its last tool call (`since` still moves every call). A worker whose state is `parked` is resting: it sorts after `working` and is excluded from the band's live list.

The phase comes from the last header in `turn.complete` (matched with the contract's `headerFirstLinePattern`), else the session's first `in_progress` item, else `research` (`headerPhaseOf`, `mod/view/transcript/restyle.tsx`, re-exported from `mod/host/agents.ts`). The spinner tick (`spinnerTickState`) is advanced by the frame loop (`frameBeat`, `mod/host/frame.ts`) whenever `beatDue` (`mod/view/band/band-motion.ts`) says so: while working, during a run or its end, on a flip, and at rest for the idle band breath.

### Transcript cards (12.2.0)

`mod/view/transcript/cards.tsx` holds pure tree builders that `mod/view/transcript/restyle.tsx` wires into the ToolUse, ToolGroup and UserMessage sites; on `null` or a throw the site falls back to `next(e)`.

- **Worker card** (`workerCard`): an `Agent`/`Task` call to an `atlas:*` role renders as a card with the phase mark, worker name, role, the prompt's `GOAL:` line (else the description) and, when finished, the first line of the result.
- **Wave strip** (`waveTree`): a tool group of 2+ calls that are all atlas `Agent`/`Task` dispatches renders as a wave header plus one worker card per call, side by side when the width allows.
- **Channel bubble** (`bubbleTree`): a message another agent sent renders as a bar-edged `#atlas <from> > lead` bubble (up to 8 lines) instead of raw text.

Since 12.3.0 worker cards are filled stripe cards with a state chip and goal, now and finished rows (the finished row is the first result line; since 17.4.2 the label is `finished`, or `fail`, `failed` or `killed`, never `done`, and the label column width is defined once in `cards.tsx`); background-agent notification rows use the same style, and a background batch also gets a wave strip. The reply header is drawn as brand and phase pills with no pipe. Limit: the engine folds 2+ background dispatches into one "N background agents launched" row that a plugin cannot restyle; each result still shows on its own notification row.

### The sidebar (`mod/view/panel/pane/sidebar.tsx`)

One `Pane` with id `atlas`. Placement: the pane docks itself, unasked, only on the first render that knows the viewport, only when the terminal is fullscreen and at least 110 columns wide (`DOCK_MIN_COLUMNS`, `shouldDockRest` and `shouldDockAsked` in `mod/host/atoms.ts`, checked once via `paneChecked` in `mod/host/hooks.ts`); it opens undocked at `PANE_DOCK` (56 columns, auto rows). Everywhere else the pane stays closed until `/atlas-cc`, which opens a focused, closable 12-row inline pane (`PANE_ON_DEMAND`, `mod/host/atoms.ts`) and closes with Esc or the close mark (clearing `paneOpenedState` so `/atlas-cc` reopens it next time, in `mod/host/hooks.ts`).

**Tab strip** (`PANEL_TABS` and `STRIP_TABS`, `mod/view/panel/panel-tabs.ts:12-16`). Four names, `health  status  gates  channel`, at every width (the ids are `core`, `route`, `gates`, `channel`, so the first two labels differ from their ids; `channel` is drawn `chan` when short, `SHORT_LABEL`, `panel-tabs.ts:35`). Team content lives in `status`, the core figures in `health`, and the board is no tab: the band's board button opens it (`mod/view/panel/panel-tabs.ts:117`, `mod/view/panel/panel-body.ts:52`, `openBoard` in `mod/host/handlers.ts:162`). As of 17.23.0 the names are clickable chips on raised tiles one cell apart (lit tab filled; the one-row accent rule under the lit name was removed in the follow-up, cad6fe65) and no key hint is printed; the tab hotkeys and the `keys  r t c g k o` row are gone (see "Idle health and clickable controls (17.23.0)" below). Exactly one view renders below the strip at a time (`sidebar.tsx` `VIEWS` map), switched by `on.setView`.

- **Health** (`mod/view/panel/health-tab.ts`). SESSION state, then context, hook, tools and denials rows with thin bars and sparklines, and the RUNS summary. Every figure is one the mod already computes (`data/metrics`, `data/pulse`, `data/idle-health`); a figure it lacks reads `—` (`health-tab.ts:1-2`).
- **Status** (`mod/view/panel/status-tab.ts`; id `route`). PHASE timeline, PLAN with a segmented bar (one segment per task, coloured by state), a TEAM tally with one row per agent (a role-coloured chip follows each name, `mod/view/panel/status-graphics.ts:27-34`), an ACTIVITY section (3-row braille chart of tool calls over the last 60 s; the mod's dash when there are no samples, `status-graphics.ts:59,71-83`), a TIMELINE section (one gantt row per agent, `AGENT_ROWS` = 5 then `+N more`, `status-graphics.ts:96-118`), and SESSION key/value rows (`status-tab.ts:1`). When the pane is short, ACTIVITY and TIMELINE drop first, then the lists and SESSION (`status-tab.ts:212-221`). This tab replaces the former route and team tabs.
- **Gates** (`mod/view/panel/gates-tab.ts`). The passed/denied header, a grid of gate names with their mark, DENIED cards (code, reason, fix) and a timeline of the hook events the pulse counted (`gates-tab.ts:1-2`).
- **Channel** (`mod/view/panel/channel-chat.ts`). The channel as a chat: online-count header, a `today` divider, messages grouped under one sender header, centred dim system lines, the user's own messages as right-aligned bubbles, a `<name> is typing` line and a bordered input with `@name` recipient chips (`channel-chat.ts:1-3`). The shared cell helpers for all four tabs are in `mod/view/panel/tab-kit.ts:1-3`.

**Band look and motion (17.33.0).** The band keeps its layout; box titles drop the ATLAS breadcrumb, columns share one grid with a dim header row, and SUBAGENTS gains NOW / RESULT and ACT columns that are dropped when nobody fills them (`mod/view/hud/hud-frame.ts:249,275,309`). Motion lives in `mod/motion/rows.ts`: enter fade (`enterFrame`, line 22), finish flash (`flashFrame`, line 29), running label sweep (`sweepWindow`, line 36) and the breath curve (`breath`, line 46).

**Gate sources.** `scripts/atlas_gates.py --session <id> --root <repo> --json` prints three independent groups — completion, tripwire, routing; an exception in one group sets that group's `error` and the others still print. The completion group calls `completion_gate.evaluate()`, the same function the Stop hook uses. `runGates` (`mod/host/poll.ts`) runs it at session start, on a 30 s clock (`GATES_MS`) and after answer turns, and `parseGates` (`mod/host/gates.ts:28`) validates the shape; a missing script, nonzero exit or bad JSON becomes one error group (`gatesError`). The `header` group is not from the script: it is built in `mod/host/gates.ts:38-50` `headerGroup` from the last answer's header match, recorded by `mod/host/discipline.ts`.

**`$.state` keys** (atoms declared in `mod/host/hooks.ts` and `mod/host/handlers.ts`; handlers and ticks write, render hooks only read): `sidebarRecipient`, `sidebarExpanded`, `sidebarDraft`, `atlasView` (the active `SidebarView`), `gates` (script groups) and `lastHeader`.

### Restyled built-in sites (`mod/view/transcript/restyle.tsx`)

- **`AssistantMessage`** (`restyle.tsx:153-182` `assistantTree`) draws the contract header verbatim on one styled row — ` ATLAS ` (inverse brand chip) `| <phase label>[ n/m]` (phase-colored) ` | <sentence>` (fit to the remaining width) — when the reply's first line matches `headerFirstLinePattern`; the pipes are kept. A reply whose first line does not match is left to the engine's own default render (no header row is drawn).
- **`Spinner`** becomes a braille-globe frame next to the phase capsule; when any squad member is `running`/`spawning` it appends a live agent count and that agent's current task.
- **`ToolUse` for `Agent`/`Task` on atlas personas** becomes a deployment card tracking `$.agent.list()` status live. A finished `Bash`/`Read`/`Grep` call whose output is 8000 bytes or more collapses to a one-line `<tool> <target> ▸ <size>` summary instead of drawing the raw output.
- **`TurnDuration`** becomes a one-line receipt: duration, phase move, completions this turn, live agent count and context fill. Since 12.4.0 the receipt shows no dollar cost and no token count (the engine exposes no per-turn token count).
- **`PromptHint`** shows contextual chords.
- Toasts for a subagent completed or failed, a note to the lead, a todo completed, fired on answer-turn boundaries (`mod/host/notify.ts` `registerNotify`). An opt-in sound pack (`atlas_mod_sound`, off by default) ships its assets in `mod/motion/fx/`.

### Context discipline (`mod/host/discipline.ts`)

Gated by `ATLAS_MOD!=off` plus an interactive session; every hook fails open and only ever adds model-only context or a rate-limited toast. Wired by `registerDiscipline(on, { reinforce })` in `mod/host/hooks.ts`. The `reinforce` line is `atlas contract: open replies with <headerTemplate> (phase: <phase>)` from `reinforceLine`; it carries the template from the operating contract, not the regex:

- **Heavy inline calls.** A `Read`/`Grep`/`Glob`/`Bash` call whose tool-result text is 4000+ characters, with no `Task`/`Agent` dispatch yet this turn, counts as one heavy inline call; the 4th in a turn toasts a delegate-to-role suggestion.
- **Contract drift.** A first line that does not match `headerFirstLinePattern` toasts a missing-header warning. The phase is read with the shared parser `headerPhaseOf` (`mod/view/transcript/restyle.tsx`).
- **Vague-prompt sharpening.** A short, path-free, test-word-free composer prompt gets an `atlas facts: …` line appended to the model's context for that turn only.

## Data plane

All data is read from `<root>/.atlas/.run/`; the mod itself writes nothing to disk. `root` is `ATLAS_PROJECT_ROOT` if set, otherwise the nearest ancestor containing `.atlas`.

| Surface | Source | Read rule |
|---|---|---|
| TODO board | `todos.json` | Filtered to this session plus in-progress items owned by channel members; the reader polls `stat` mtime |
| IRC channel | `board/<owner>.jsonl` | Filtered to the lead channel, sorted by `seq,ts` |
| Channel roster | `channels.json` `channels[name].members[...]` | The lead channel is the entry whose `lead` equals `lead-<first 6 of the session id>` |
| In-session subagents | `$.agent.list()` plus `agent.spawn`/`turn.complete` events | Primary source; host-spawned agents appear even when `agent.spawn` was missed |
| Personas | `agents/*.md` frontmatter | Read once at session start, the single source |
| Contract | `contracts/operating-contract.json` | Track order and the header regex |
| Orchestration | host events folded by `mod/data/orchestration.ts` | Per-agent activity (tool, elapsed, mood, last line) and the comms log |

**`mod/data/live.ts` `liveWorkers(snapshot, now)`** is the one worker list every surface reads: squad minus the lead, each resolved to `working`/`blocked`/`failed`/`done` from its activity mood and agent state, sorted blocked-and-failed first. `mod/view/band/band.tsx` reads it for the band's worker chips and `activeCount()`; `sidebar-route.tsx` reads it for `blockedReason`; `sidebar-model.ts` reads it for the Team tab; `sidebar-channel.tsx` reads it for the live nick count. No surface keeps its own copy.

Merged member state reuses the dashboard states (`scripts/atlas_dash_colony.py`): `running`, `idle`, `stuck` (15 minutes silent with an open todo), `parked`, `finished`, `dead`, plus **input** where the seat reports a blocked state. Missing files fail open: a surface renders empty rather than erroring.

## Isolated-worker workflow (`scripts/atlas_wt.py`)

One git worktree and branch per parallel `atlas:implementer` dispatch, so concurrent writers never collide in the main working tree. Naming contract: branch `worker/<agent>`, worktree `.atlas/wt/<agent>` (repo-root relative). The script never pushes, never force-deletes a branch, never resets, and never touches the main tree outside the merge itself.

- `add <agent> [--base main]` — creates (or reuses, idempotently) the worktree and branch.
- `status` — prints a JSON array, one row per `worker/*` branch: `{agent, branch, worktree, head, ahead, behind, dirty, verified_finding, merged}`.
- `merge <agent>` — refuses unless `.atlas/.run/findings.json` holds a `verified` entry naming the branch or agent, refuses on a dirty worktree or zero commits ahead; otherwise does a `--no-ff` merge, removes the worktree, deletes the branch.
- `prune` — runs `git worktree prune`, then deletes branches that are fully merged with no worktree left.

**Enforcement.** `hooks/completion_gate.py` condition (q) blocks "done" while `atlas_wt.py status` reports a `worker/*` branch with unmerged commits or a dirty worktree. `ATLAS_WT_GATE=off` disables it.

## Sprite review (`mod/sprites/`)

The sidebar draws no sprites; `mod/sprites/api.ts` (`spriteRows`, `art.ts`, `palette.ts`) exists only to color persona nicks (`personaStyle`, used by `sidebar-channel.tsx`). To review the sprite art itself, `scripts/sprite_review.ts` renders every persona x mood sprite (size `m`, frame 0) by folding `spriteRows()` through `mod/sprites/review.ts` `runsToSvg()` — the same `Run[]` cell data the terminal paints, drawn as SVG cells (bg rect, fg half/full rects for `▀ ▄ █`, chip text as `<text>`) at real terminal cell aspect — to `/tmp/atlas-sprites.svg`, converted to `/tmp/atlas-sprites.png` via `rsvg-convert` when that binary is present.

## Chomp-bot lanes (the whole TODO and SUBAGENTS block)

With lanes on (the default), the block above the prompt is only lanes: no TODO tree, no SUBAGENTS title, tally or column-name row. The block is exactly one text row per lane, so its row count is the lane count: `hudWantRows`, `hudCompactRows`, `hudFloorRows`, `hudRunRows` and `hudHoldRows` take a `view` of `chomp` (slot.ts passes it) and return `blockLanes(...).length`. With nothing open and nothing working the block draws nothing. The model is `mod/view/hud/chomp-block.ts` (pure), the row art is `chomp-lanes.ts` and `chomp-art.ts`, and `hud.ts` (`blockIn`) feeds it the agent rows, the todo rows and the end stamps.

Lanes: one per agent that is listed, plus a `lead` lane first. The lead lane holds every open todo that has no owner, is owned by `lead` or `main`, or is owned by a name no lane has; it exists only while such a todo is open or being swallowed, or while the lead's turn is on (`working`). An agent listed as `lead-xxxxxx` is the lead lane itself. The lead's clock starts when the lead lane first had a reason to exist.

Todos are food. Every open todo is a labelled beetle in its owner's lane, queued with that agent's own tool calls. When a todo completes it moves to the front of the queue and is swallowed at the mouth (the open items behind it make room); it never just vanishes. A cancelled or dropped item (`cancelled`, `canceled`, `dropped`, `deleted`) is removed from the input in `hud.ts` `todoSurface` and is never drawn. The completion time is the item's `completed_at`, else the first render that saw it done.

Time: every lane shows its agent's clock (`elapsed`, the value the table's TIME column used, from `startedAt` and the frozen `since`) in 7 cells right after the state mark, so the head never moves. A done or failed lane shows its final time.

Leaving: a done or failed lane keeps its end state (smile or red X, outcome, final time) for `LEAVE_MS` (3 s) after the agent stopped, then the row is removed and the block shrinks. The stop time is the agent's `since`, else the first render that saw it over (`hud.ts` `laneEnds`); `hudLingerEnd` returns the end of the earliest lingering lane so the host repaints on time. Everything is a function of `now`.

A row is the short agent name (12 cells), a state mark, the clock, the head, one space and the food track to the right edge. The head is five cells of solid colour blocks and font glyphs, a boxy robot: an amber antenna stub `▕`; an eye cell on teal (`◉` lit, `–` blinking, `◡` done, `✕` on red when failed); one teal cell; a jaw cell (`▬` shut, `╤` ajar with the teeth parting, blank on a near-black mouth when open); and a teal right edge `▌`. Glyphs render at font resolution, which braille (4 dot rows per text row) cannot, so only the food is braille.

Food is a two cell braille beetle (the legs alternate every frame, each item has its own colour), a space, then the label in a dim chip. Items move left one cell per frame. The jaw goes ajar two cells before an item and alternates open and ajar while it passes the mouth; the item is clipped at the mouth, so the beetle and then the label letters disappear one cell per frame. A lane with no todo and no tool call yet keeps the jaw shut, blinks now and then and carries no food. Done shows the smiling eye and the outcome text (dim), failed the red head and the failure text in red, queued a dim head. `ui.ascii` or a pane too narrow for the head and a useful track falls back to a plain one-row text form that still shows the clock. At narrow widths the food track shrinks first, then labels are cut; the clock and the head always show. A frame is a pure function of (rows, todos, end stamps, cols, ui, now): no clock, no random, and no row is wider than `cols`.

- Env switch: `ATLAS_HUD_AGENTS=table` restores the TODO tree and the k9s-style table unchanged (AGENT, STATE, TIME, CALLS, FN, LAST).
- Preview without a session: `bun mod/view/hud/chomp-demo.ts --play [--cols N] [--secs S]` animates a sample block (a lead lane with an unowned todo, three agents with owned todos, a todo completing mid-demo, one agent finishing and one failing, each leaving 3 s later); `--out <dir> [--frames 60]` writes `frame-NN.ans` and SVG contact sheets (6 frames each).

## Personas, models and effort

Source of truth is `agents/*.md` frontmatter (14 agents; all set `model`, `effort` and `color`). The mod copies the frontmatter value; it never keeps a second table.

How the mod applies the matrix: `agent.spawn` records the agentId→persona mapping for `atlas:<role>` spawns (model untouched, the frontmatter pin decides it); `turn.step` sets `effort` from the frontmatter when the agent maps to a persona, so forks of `planner`/`completeness-critic`/`docs-curator` get their frontmatter effort instead of inheriting the opus parent's. Unpinned spawns (armada departments, the generic `task`) are not rewritten.

## Managed policy and fail-open behaviour

Regulated deployments (FTC Safeguards, SEC Reg S-P, GLBA) should read this section before enabling the mod. `sec-default@builtin` loads on any machine with managed settings, and for a Team or Enterprise sign-in it loads ahead of every user-installed mod.

| Managed setting | Atlas mod | Atlas plugin hooks | Notes |
|---|---|---|---|
| `allowManagedModsOnly` (managed settings only) | refused unless an org mod | keep running | Status lines and `/goal` keep working |
| `allowManagedHooksOnly` | refused unless an org mod | blocked, unless managed `enabledPlugins` force-enables atlas | Also blocks agent-frontmatter hooks, non-managed `statusLine`, and `/goal` |
| `disableAllHooks` (managed) | stopped, org mods included | stopped | Built-in mods and Agent SDK hooks keep running |
| `disableSideloadFlags` | `--plugin-dir` is rejected | n/a | A sideloaded spike cannot run on such a machine |
| A site policy mod refusing `process.run` | refused unless an org mod | n/a | Atlas calls `$.process.run` |

Fail open, stated precisely: when only the mod is stopped, the band and the pane are absent and nothing else in atlas depends on the mod. Under `allowManagedHooksOnly` without force-enable, or managed `disableAllHooks`, the atlas plugin hooks stop too. The guard fails closed when it cannot read managed settings.

## State-changing actions

Everything the mod can change, all user-initiated:

- Todo add, claim, status and complete (complete requires an evidence note) through `atlas_todo.py`, via `/atlas-todo`.
- Channel notes: the sidebar message field.
- Automatic process calls: the 30-second `atlas_gates.py` run (no side effects, DB opened read-only).
- The mod makes no `$.http` calls, and its links point only at localhost.

## File map

```
plugins/atlas/mod/
|-- register.ts          # entry point, kept at this path (hooks.json "modules"): register(on, options) calls host/hooks.ts; re-exports the names the tests import
|-- contract.ts, contract-pattern.ts, orchestra-types.ts   # shared types, BRAND tokens, the header contract pattern, LiveSnapshot/Mood/ActivityEntry/CommsEntry/TodoGroup
|-- surface_indices.ts   # PALETTE_INDICES, the 256-colour indices a surface may use
|-- live_fixture.ts, golden-pad.ts, test_helpers.ts, test-preload.ts, test-shim.ts, bun-preload.d.ts, host-load-rules.d.ts, tsconfig.json   # test kit and config
|-- TESTING.md           # how to run the mod tests
|-- host/                # the host seam: everything that talks to the engine ($.state, $.clock, $.fs, hooks, toasts)
|   |-- hooks.ts         #   register(): boot, session and turn hooks, ui.render for AbovePrompt and Pane, commands, ATLAS_MOD/ATLAS_HUD reads
|   |-- atoms.ts         #   pane constants, DOCK_MIN_COLUMNS, shouldDockRest/shouldDockAsked, reportFailure, the module state S, engineFs/statSig
|   |-- handlers.ts      #   atlasSlot, publishHudState, sidebar/band handlers, sendNote, openBoard, healthInOf
|   |-- frame.ts         #   the 100 ms frame loop (armFrameLoop, ensureFrameLoop), run clock, isWorkingNow, runBandModel, syncHistory
|   |-- poll.ts          #   the 500 ms poll, rebuild, runGates, mux ticks, dockTick, withStopVerdict
|   |-- agents.ts        #   agent.spawn/list parsing (mapListed, syncAgentsFromList), headerTallyOf; re-exports headerPhaseOf
|   |-- core-tick.ts     #   buildCore, coreTick, gateGroups
|   |-- gates.ts         #   parseGates, gatesError, headerGroup, openGateCount/groupOpenCount (pure)
|   |-- discipline.ts, notify.ts, usage.ts, hook-log.ts, motion-feed.ts   # context discipline, toasts, usage counters, the hook log, the motion feed
|   `-- register-*.test.ts, ...   # wiring tests run through the mod test kit
|-- data/                # readers and models for the .atlas/.run plane; all fail open on missing files
|   |-- root.ts, todos.ts, channels.ts, personas.ts, orchestration.ts, squad.ts, mux.ts, crew.ts, core.ts, snapshot.ts
|   |-- live.ts          #   liveWorkers()/activeCount(): the one worker list every surface reads
|   |-- runstate.ts, tally.ts, idle-health.ts, metrics.ts, history.ts, pulse.ts, lasttext.ts
|   `-- datastate.ts, readinfo.ts   # the shared data-state words and the read-info (read failed, stale age) the status and tabs frames take
|-- design/              # atlas-ui.ts, theme.ts, look.ts, paint.ts, runs.ts (Segment/rowOf/fitRuns), rail.ts, roles.ts, vocab.ts, chart.ts, spark.ts
|-- motion/              # motion.ts, motion-demo.ts; fx/ holds the optional sound pack assets ($.audio.play)
|-- input/               # intents.ts (note/todo intents to atlas_todo.py argv), routing.ts (persona recording, effort pin, turn.complete), clickable.ts
|-- view/
|   |-- band/            #   band.tsx, band-frame.ts, band-motion.ts, mission-layout.ts, slot.ts, core-row.ts
|   |-- hud/             #   hud.ts, hud-surface.ts, status-frame.ts, card-frame.ts, strip-frame.ts
|   |-- panel/           #   panel-layout.ts, tabs-frame.ts; pane/ holds the sidebar
|   |   `-- pane/        #     sidebar.tsx (tab strip + VIEWS), sidebar-route/team/channel/gates/core.tsx, sidebar-paint.tsx, sidebar-roster.ts, sidebar-model.ts, sidebar-types.ts, chrome.tsx, activity.ts, band-kind.ts
|   |-- board/           #   board-model.ts, todo-panel.tsx
|   |-- transcript/      #   restyle.tsx (header parser, Spinner, ToolUse, AssistantMessage, TurnDuration, PromptHint sites), cards.tsx, leadheader.ts, outcome.ts, placed.ts, superseded.ts
|   `-- *.test.ts        #   cross-surface truth tests
|-- sprites/             # api.ts (spriteRows/personaStyle), art.ts, palette.ts, review.ts (runsToSvg for the review script)
`-- fixtures/            # glyph-map fixtures (dejavu-sans-mono-glyphs.ts, check_glyph_cmap.py)
```

Colocated `*.test.ts` files use the `claude-code/testing` kit. `scripts/sprite_review.ts` (one level up, `plugins/atlas/scripts/`) is the sprite review CLI; it is not a mod module.

## Route default tab and turn timer (12.1.0)

- The `atlasView` atom defaults to `route` (the `status` tab, second in the strip, `mod/host/hooks.ts:65`); closing the pane resets it to `route` so reopening the pane lands on `status` (`viewState`, `mod/host/hooks.ts`).
- The turn receipt duration is `min(host durationMs, now - turnStart)`. The mod stamps `turnStart` from `$.clock.now()` at turn start (`mod/view/transcript/restyle.tsx` `ReceiptTracker.turnStart`, `durationTree`); the host figure was seen reading 9m02s for a 77s turn. Without a clock the host figure is used.

## Failure reporting and the core report (17.4.1)

- **Failures are visible.** `reportFailure` (`mod/host/atoms.ts`) writes the debug log and shows one toast per distinct message, cut at 200 characters. Toast texts: `atlas: boot failed: ...`, `atlas: rebuild failed: ...`, `atlas: <component> <module> <phase>: <reason>` (a `ui.fault`, a tree the host refused), `atlas: core tick failed: ...`. A new boot clears the set, so a new session toasts again.
- **Header pill.** `headerPhaseOf` in `mod/view/transcript/restyle.tsx` is the only header parser (`mod/host/agents.ts` re-exports it and `mod/register.ts` re-exports that). It returns no phase, and so no pill, when `headerFirstLinePattern` is empty, the first line does not match, or the phase is not one of the eight. The pill never falls back to the snapshot phase.
- **Todo board read errors.** A `todos.json` that exists but is corrupt or unreadable keeps the last good rows and toasts `atlas: todos.json is corrupt, showing the last good board` (or `unreadable`). A missing file is an empty board (`mod/data/todos.ts`).
- **`/atlas-core`.** One finding counts once, by its latest entry (`latestPerId` in `mod/data/core.ts`). The line reads `VERDICTS  <n> findings: <v> verified, <r> refuted, <o> open  |  <c> claims this run, <u> unchecked`. Entries without `id` or `title` use `batch` and `claim`. Row caps in `mod/view/band/core-row.ts`: 12 verdict rows (refuted and open first), 3 unchecked rows, 8 worker rows, then `... N more`.

## Honesty and known defects

- **Claude-Code-only.** Both surfaces are drawn by the `ui.render` mod dispatch on the `AbovePrompt` and `Pane` components. omp has no such vocabulary and keeps its own `atlas-channel` widget (`omp/channel-view.ts`).
- **Fullscreen docked placement** (>= 110 columns, fullscreen terminal) is exercised by `shouldDock`'s unit tests; a live capture of the docked pane itself (as opposed to the inline `/atlas-cc` pane) is not in `.atlas/evidence/`.
- **`/clear` fix not observed live.** The reboot on `classic.SessionStart` is verified with the mod test kit (`mod/host/register-clear.test.ts`); the render after `/clear` in an installed terminal has not been observed.
- **Native subagent rows** at the bottom of the terminal are drawn by the host and cannot be restyled; only the atlas cards in the transcript are ours.
- Live evidence of the redesigned surfaces: `.atlas/evidence/mod-cc-2026-10-13/live-160x45.md` (band, team awaiting-reply row, idle band, header pill, pane tab strip at 100x30).

## See also

- `docs/architecture/atlas-colony.md` — the removed herdr colony and its replacement
- `docs/architecture/atlas-channels.md` — channel names, registry and delivery rules
- `docs/architecture/atlas-workboard.md` — the browser Command Center (dashboard) the mod complements
- `docs/architecture/atlas-harness-parity.md` — the harness parity matrix, including the Claude mod vs omp widget row
- `docs/plans/2026-10-13_atlas-command-center-redesign.md` — design plan, decisions and stage history

## Changes in 12.4.0

- **Band controls.** The band footer is a row of clickable Buttons `r: route  t: team  c: channel  g: gates  o: board`. route, team, channel and gates open the pane on that view; board toggles the todo panel. The hint reads "click or ctrl+x Tab, then r t c g o" (the engine needs ctrl+x then Tab). The pane hint lists only existing keys. Verified under tmux with `CLAUDE_CODE_NO_FLICKER=1`; not yet verified in the default inline mode. Superseded in rev 4 (2026-11-11): the footer is six buttons from `STRIP_TABS`, see "Rev 4" below. Superseded again in 17.23.0: the buttons are chips, the `r: ...` labels, hotkeys and the `ctrl+x Tab` hint are removed.
- **Role characters.** Each role has a 3-cell face (role eyes, state mouth). running cycles 5 frames, thinking 3, done, failed and blocked one frame. Faces draw in Claude band lanes, omp lanes and the tmux pane header (4 Hz redraw). A Python mirror test guards drift.
- **Board panel.** Collapsed: one animated violet-to-teal progress bar row with done/total and the active item. Expanded: one row per item (state glyph, owner, evidence, "+N more"). Toggle with `o` or the board button; on Claude Code the HUD always shows the TODO tree and the board has its own pane. Each atlas dispatch creates a board item; a valid `STATUS: DONE` report completes it with its evidence; `BLOCKED` or `FAILED` marks it `blocked` (new status). Superseded in rev 4 (2026-11-11): the board is the rev 4 Board (`mod/view/board/board-model.ts`), and `o` draws it inside the shown Atlas pane or opens the `atlas-board` pane.
- **Look (theme, colour, ASCII).** Every surface (HUD, band, side panel, board, toasts, cards, notifications) gets its `Ui` from the one `$.env` read in `mod/design/look.ts` (`lookOf($)`: `ATLAS_THEME`, `COLORFGBG`, `ATLAS_ASCII`, locale, `NO_COLOR`, `COLORTERM`, `TERM`, `ATLAS_BAND_RICH`), computed once and cached until `clearLook()` at boot. The process-env `hostEnv()` is only the fallback for a bun/omp host that has no `$`. `mod/host/register-look.test.ts` proves `NO_COLOR` and `ATLAS_ASCII` reach the side panel and the board under the kit, where no process global exists.
- **Cost.** No dollar cost appears in the band title, idle summary, turn receipt or omp panel.

## Rev 4 terminal UI (2026-11-11)

Matches the code at its date (superseded in part by "Terminal UI as shipped" above); the design record is `docs/specs/2026-11-10_atlas-terminal-ui.md`. Where an older section above
disagrees (the one-row band, `mod/view/band/mission-layout.ts` runs, a fixed 26-cell board state column, the `starting` worker state),
this section wins. Paths are under `plugins/atlas/`.

- One phase rail: `mod/design/rail.ts` (`railIds`, `railOf`, `railNo`; `RAIL_SKIP` drops `validate`, `blocked`, `done`) is used by the band (`mod/view/band/band.tsx`), the side panel model (`mod/view/panel/pane/sidebar-model.ts`), `mod/view/panel/panel-layout.ts` and the omp mission panel (`omp/mission-panel.ts`).
- Gauges: `of mm:ss` and the elapsed gauge are drawn only for an item with `estimate_s` (`mod/view/board/board-model.ts`, `mod/view/hud/hud.ts`); otherwise `elapsed 00:42`, no gauge.
- Tab strip: `STRIP_TABS` in `mod/view/panel/panel-layout.ts` (status, team, channel, gates, core, board; clickable chips, no hotkeys since 17.23.0) feeds the Claude Code strip (`mod/view/panel/pane/sidebar.tsx`), the omp painter (`omp/panel-view.ts`) and the band buttons (`BAND_BUTTONS`, `mod/view/band/band.tsx`).
- Board key `o`: `openBoard` (`mod/host/handlers.ts`) draws the board inside the Atlas pane when it is shown (view `board`, a second press returns to the route); otherwise it opens the `atlas-board` pane.
- Compact board (60 to 99 cells): the state column fits the widest label (`stateCol`, `mod/view/board/board-model.ts`).
- HUD Subagents block (`mod/view/hud/hud.ts`): a done agent or plan row stays as its own row for `LINGER_MS` (15 s, `mod/design/atlas-ui.ts:56`, shared with the band) after it finishes, then only the summary row counts it (`hud-model.ts:93`); a failed row stays until cleared. With nothing open and nothing fresh there is no box (`hud.ts:407`).
- Channel roster (`mod/data/channels.ts`): when no candidate key matches the lead, it falls back to the project's main channel key (`<folder>` or `<folder>@<ref>`). The Route tab lists running agents that own no plan row (`mod/view/panel/panel-layout.ts`).
- Widths are terminal cells: `cells`, `clip` and `clipMiddle` (`mod/design/atlas-ui.ts`) use `textWidth` (`mod/design/theme.ts`), so wide characters count as two.
- The `[-]` beside the TODO block is the host's collapse mark (`bodyColumns` reserves its cells). The plugin cannot remove it.
- omp `paintPanel`, `paintCard` and `paintToast` (`omp/panel-view.ts`) are UNMOUNTED: nothing in omp calls them.

## Idle health and clickable controls (17.23.0)

Evidence: `docs/audits/2026-11-14_idle-health.md`. Paths are under `plugins/atlas/`.

- Idle health model: `mod/data/idle-health.ts` builds one `Health` value (gates, uptime, context, hook stats, branch, version) that the band, the HEALTH card and the side panel status view all read, so a fact is drawn once per surface. The band at idle is `◖ ◆ ATLAS ◗ ○ idle ▌ ● gates 4/4 ▌ up 0:09 ▌ ▸ health`; at 110 columns with no pane a second row adds `last run none · 1 event`; with the side panel open the band is `... ○ idle ▌ ▸ health` and drops its tab chips because the panel shows them.
- Context figure: `session.measure` gives `e.context.tokens` and `e.context.percent` (and `window`); these are the last response's input tokens over the model window, not a session total. The card says so.
- HEALTH card: `▸ health` opens it above the prompt (per-gate state and pass counts, session tokens and window); `▾ health` closes it. The card has one row schema at 150 and 110 columns: a check is `name state n/m pass`, its note is on its own line, and the version is always shown. Side panel status view at idle with no workers: a `waiting for first prompt` line (its dot pulses with the idle redraw, about 1 Hz; gone once a run has ended), `health` rows (hooks, gates, session, branch, last run; `▸` rows expand to 1-3 detail lines), a `recent` list (`humanEvent` in `mod/data/idle-health.ts` turns hook names into words, `recentEvents` collapses same-second events into one row, at most 3), a `checks` section with one `name state n/m pass` row per gate (a gate's note is its own indented line, `NOTE_INDENT`), and a footer pinned to the last row (`atlas <version> · hooks loaded`). An idle 150 by 45 panel has 10 blank rows above the footer, down from 19. When the host has measured context the panel draws a gauge row (`context ▕█░░░░░░░░░▏ 6%` over `64k of 1M tokens`) and the session row leaves the figure out (`RowOpts.gauge`). The run duration is said once: `phase ◒ working 0:01` while live, `last run 0:05 · ended 12s ago` when done (`endedAgo`, relative; the earlier `endedAt` wall-clock string was dropped because it had no zone). At 110 columns the phase row is the current stage and `n/5`. The `0 messages` row is drawn only when there are messages, folded into the session row.
- Clickable idiom: tabs are chips (lit tab filled, one cell between chips on the panel strip and the band footer, no underline row), toggles are `▸`/`▾`, the input label is `✎ to lead`. Key hints are not printed anywhere (`r: status ...` rows, band `ctrl+x tab`, tab hotkeys, `message · Enter sends`); the keys do not work in Claude Code.
- Empty states: no plan and no agents reads `no plan yet · 0 agents`; the team tab with nothing dispatched reads `no workers yet`; the phase chain is dim at idle with one separator.
- Tests: `mod/data/idle-health.test.ts`, `mod/input/no-key-hints.test.ts`, `mod/view/hud/idle-health-states.test.ts`, `mod/view/hud/idle-empty-states.test.ts`, `mod/view/hud/idle-panel-facts.test.ts` (the follow-up in cad6fe65; 17 tests).

## Status instrument, one metric source and history (17.25.0)

Evidence: `docs/audits/2026-11-15_atlas-mods-expert-rounds.md`. Paths are under `plugins/atlas/mod/`. Every module below is a pure function of its inputs except `data/history.ts`'s two IO calls; the band, side panel, tabs, HEALTH card and strip all render from the same `Health` value.

- `data/metrics.ts` is the one place a figure is computed (`metricsOf(health)`, memoised per `Health` object). It returns the event series at one bucket size (`roundBucket`: the smallest of 1, 2, 5, 10, 15, 30, 60 or 120 seconds that spans the window in `PANEL_CHART_COLS` = 40 columns; the window is the session age rounded up to the next minute, clamped to 2..30 minutes), the total, the peak and the y-axis maximum (never below `CHART_AXIS_MIN` = 2), the newest finished run and its one `m:ss` text, the context percent (host measure, else the pulse's, else the last session's, flagged when it is an earlier session's), and the hook p50 and p95 (p95 needs `P95_MIN_SAMPLES` = 5). Surfaces format this result and do not recompute it, so one snapshot cannot show two values for one metric.
- `data/history.ts` persists the project's history in `<root>/.atlas/.run/history.json` (written with a temp file and `mv`, like `hud-state.json`; never under `plugins/**`). Shape: `{ v: 1, runs, lat, min, ctx, gates }` with the last 50 runs (`secs`, `ok`, `tools`, `at`), the last 64 latency samples per hook kind, events per wall-clock minute for the last 60 minutes, the last measuring session's context percents, and each gate's pass and deny counts at the end of the last run. `loadHistory` runs at boot, `flushHistory` at most every 10 seconds and at each run end (`force`). A missing, unreadable or corrupt file parses to an empty history. Anything drawn from it is labelled `prev` (RUNS rule, GATES `last` column, the ACTIVITY `│` marker with the earlier session's minutes dimmed to its left).
- `view/hud/status-frame.ts` holds the widgets and the grid kit (`frameKit`): every row is a gutter plus usable cells, ribbons start at column 1, body at column 5, numbers right-aligned. Builders: `statusActivityRows` (eighth-block column chart, 3-cell y gutter with the max label on the top row and `0┤` on the baseline, time axis, rule `N ev · peak P / Bs`), `statusContextRows`, `statusRunsRows` (bars scaled to the longest run, green ok and red failed, dim when from an earlier session, then `N runs · med m:ss · p90 m:ss · N failed`), `statusGatesRows` (table: dot, name, `pass`, `deny`, `last`), `statusHooksRows` (table: hook, `n`, `p50`, `last`; the rule states `amber>100ms red>500ms`, latency tone from `latencyLevel`), `statusRecentRows`, and the NOW block with the stepper (`●` passed, `◆` current, `○` pending; done fills all). Idle shows summaries (`○ 4 gates armed · 0 checks yet`) rather than tables of zeros.
- `view/panel/tabs-frame.ts` draws the team, channel, gates, core and board bodies. Each tab draws its own body, then the shared sections from `view/hud/status-frame.ts` beneath it, so a tab is never a void and never carries invented rows; an empty tab shows its ribbon and one honest line. Rows that expand carry a `press` (`flip`, `compose`, `goto`). When content overflows, the oldest done item collapses first, then the shared section goes whole, and the body ends in a `+N more ›` chip that opens the view holding it.
- `view/hud/card-frame.ts` draws the HEALTH card from the same builders: one column below `CARD_COL2` (120) cells, two columns from it (ACTIVITY, CONTEXT, RUNS left; GATES, HOOKS right), tables capped at `TABLE_MAX` = 48 cells. The title `▾ HEALTH` is a chip that closes the card; the band's `▾ health` chip does too (`CARD_KEY` = `band:health`).
- `view/hud/strip-frame.ts` draws the narrow idle strip: two rows above the band when the session is idle, narrower than `STRIP_BELOW_COLS` (144, where the host does not dock the side pane at rest) and neither the pane nor the card is open (`stripWanted`). Row 1 is state, last run, run count and median plus a `▸ details` chip; row 2 is gates, hook p95, context and a spark. Every run on the strip carries the card's press key, so a click anywhere opens the card.
- `view/band/band-frame.ts` draws the band as fixed-width slots: pill, head (17 cells), a detail slot from 85 columns, then segments joined by ` │ ` (gates chip 12 cells; the spark, always 8 cells in the shipped build; `hook p50` and `ctx` slots from 110 columns, dim dash before data, shed ctx first). Figures are fixed width so the dividers do not move between idle, working and done. The wordmark pill breathes at idle (`view/band/band-motion.ts` `idleRamp`: 24 phases, 2.4 s, 13 truecolor tones or 8 in 256 colours, none under `NO_COLOR`, reduced motion or `TERM=dumb`).
- Tab strip at 110 columns (17.23.0 check, six names then; the strip has four since 17.33.0: `health status gates channel`): all names fit (`channel` is drawn as `chan` when the whole words need more than the strip's width; `SHORT_LABEL`, `mod/view/panel/panel-tabs.ts:35`), with no `more ›` or `‹ back` chip. Click behaviour was checked with real SGR clicks (audit, click results).
- Tests: `metrics` and history in `view/hud/health-frames.test.ts` and `host/pulse-wiring.test.ts`; one-figure-everywhere and fixed geometry in `view/hud/health-metrics.test.ts`; widgets in `view/hud/status-tab.test.ts`, `view/panel/tab-frames-golden.test.ts`, `view/panel/tab-widget-set.test.ts`, `view/panel/tab-sections.test.ts`, `view/hud/health-chart-scale.test.ts`; surfaces in `view/band/band-layout.test.ts`, `view/hud/card-health.test.ts`, `view/panel/panel-grid.test.ts` and the `r2-*`, `r3-*` suites.
