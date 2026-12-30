# Atlas card, board and loops

How the terminal panels of Atlas and its loops are built, for Claude Code, omp and Pi. What a person sees and types is in
[plugins/atlas/README.md](../../plugins/atlas/README.md#card-and-board). The panels before 18.13.0 (band, HUD, side pane,
omp and Pi widgets) are in this file's history and in the audits up to
[round 10](../audits/2026-12-22_atlas-mods-round5.md); why they were replaced is in the
[audit of the rewrite](../audits/2026-12-26_atlas-mods-rewrite.md).

## One core, three hosts

```
host events ─┐                                   ┌─ card(view, size)  ─┐
             ├─ Session ── raw() ── viewOf() ── View                   ├─ Line[] ── host paints
run files  ──┘   (counts)           (one picture)└─ board(view, size) ─┘
```

- `mod/ui/` is pure: no host API, no Node, no timers. Everything a panel says is decided there, once. A host only
  reports events, reads files, runs timers and turns lines into what its screen takes.
- `Session` (`session.ts`) holds what the host reported (prompt, tools, replies, turn end) and what the run folder says
  (plan, phase, workers, gates, runs, loop). `viewOf` (`model.ts`) makes the one `View` that both panels draw, so a
  figure cannot differ between the card and the board, or between two hosts.
- A `Line` is a list of runs that name a tone (`text`, `sub`, `ok`, `warn`...), not a colour. `ansi.ts` paints it for Pi
  and omp in their theme's colours; `host/draw.ts` makes Claude Code elements of it. A run may carry an action; those
  are the buttons.
- Every width goes through `textWidth` (`width.ts`), and a line is cut to its width before a host sees it. The tests draw every sample
  state at every size and fail on a line that is one cell too long.

| | Claude Code | omp | Pi |
|---|---|---|---|
| Events, card and board | `mod/host/hooks.ts` | `omp/panel.ts` | `pi/ui.ts`, `pi/board.ts`, `pi/panel.ts`; a side panel takes the card's place ([pi-tui.md](pi-tui.md)) |
| Files and timers | `mod/host/feed.ts` (`$.fs`, `$.clock`) | `omp/live.ts` (Node) | the same `omp/live.ts` |
| Clicks and keys | `mod/host/draw.ts` (Buttons) | `omp/live-panel.ts` | the same `omp/live-panel.ts` |
| Transcript rows | `mod/host/transcript.ts` | omp's own | `pi/steps.ts`, `pi/tools.ts`, `pi/rows.ts`, `pi/cards.ts`, `pi/header.ts` |
| Loops | `mod/host/loop.ts` | `omp/loops.ts`, `omp/loop.ts` | `pi/loop.ts`, `omp/loop.ts` |

## What the card decides

- **Status** comes first (`model.ts`): ready, working, checking, waiting for agents, your turn, blocked, failed,
  stopped, done. A finished turn with an open plan step or an open gate is not `done`.
- **Height**: at most a third of the screen and 12 rows in Claude Code. `card.ts` builds the parts and leaves out the least
  important first until they fit; the first line never goes. In Claude Code it also gives way to rows other
  plugins draw in the same band.
- **Truth**: a gate that is still open while work goes on is a step to come, not a failure. The gates' own words are
  replaced by sentences (`conditions.ts`); their letters never show.
- **Rest**: no timer runs. While something moves the hosts poll once a second and turn the spinner; under
  `NO_COLOR` or `ATLAS_REDUCED_MOTION` it stands still.

## Data

The panels write nothing. They read `<root>/.atlas/.run/`; a missing or broken file is an empty part of the picture.

| Shown | Read from |
|---|---|
| Plan | `todos.json`, this session's rows and those of its workers |
| Phase and proof | the session's phase ledger (`phase/<session>.json`) and the header of the last reply |
| Gates | `scripts/atlas_gates.py --session <id> --root <root> --json`, the same evaluation the Stop hook uses; the last refusal from `stop-verdict.json` |
| Workers and notes | `channels.json`, `board/*.jsonl`, `logs/<name>.tool.json`, plus the agents the host itself lists |
| Runs and quality score | `.atlas/memory/quality.json` |
| Loop | `loops/<session>.json` |
| Contract, verdicts, offload, routes | `findings.json`, team records, worker logs (`core.ts`, `/atlas-core`) |

## Loops

`scripts/atlas_rounds.py` decides; `mod/ui/loop-driver.ts` carries out; a host only sends a prompt and says how the turn ended.

```
/atlas-loop ── start ──> state: running, round 1 ──> host sends the round ──> turn ends
                              ^                                                  │
                              │ next round, now or when it is due                v
                              └──────────────── step: run the check, compare, decide ──> met | capped | stuck
                                                       └──> paused (Esc, error, question, closed)
```

- **One owner.** The state names the process that runs the loop. A step is taken under a lock and names its round, so
  a second report of the same round changes nothing. After a crash the round that was open counts as cut off: it is
  shown as paused, and `resume` starts the next one with a note to look at what is already there.
- **Done** needs the check to exit 0 and no open condition at the Stop gate. The model's word is not asked.
- **Stuck** compares the files (git's view of the tree, `.atlas` left out) and the check's output between rounds.
- **No approval.** A round always begins with `Atlas loop`; `prompt_optimizer_core.is_loop_prompt` keeps it from
  counting as the owner's words: no grant, no waiver, no routing. The check itself passes the git rules in read-only form.
- **The brief** (task, check, last result, what the last round reported) is attached as context, not typed: by the prompt hook on
  Claude Code, by `before_agent_start` on omp and Pi.
- **Host limits.** Claude Code refuses prompts of a plugin after Esc until the person acts, so `Resume` submits
  inside the press or the command. A check runs for at most 570 seconds because `$.process.run` ends at ten minutes. omp's own
  `/loop` and `/goal` block a start.

## Claude Code

- Claude Code 2.1.287 or newer. Older versions ignore the `modules` key and the rest of the plugin works.
- `hooks/hooks.json` lists `mod/register.ts` under `modules`; `register(on, options)` there calls `mod/host/hooks.ts`.
- The mod has no Node APIs: files, processes and clocks go through `$`. The host drops the whole mod when `$` is
  assigned, stored, returned or spread, or passed across an import to anything but a `function` declaration, when a file imports
  `.json` or uses a dynamic `import()`, or when an event is hooked twice without a matcher.
  `mod/host-load-rules.test.ts` checks these.
- `claude -p` and the Agent SDK run the hooks and draw nothing. `/clear` ends a session and starts the next one with
  `classic.SessionStart` only, so both paths call `begin`.
- `ATLAS_MOD=off` switches the mod off; the hooks and scripts of the plugin go on.
- A worker of an `atlas:<role>` agent runs at the effort in `agents/<role>.md` (`mod/host/discipline.ts`); the model is
  pinned by the frontmatter itself.

## Isolated-worker workflow (`scripts/atlas_wt.py`)

One git worktree and branch per parallel `atlas:implementer` dispatch, so concurrent writers never collide in the main working tree. Naming contract: branch `worker/<agent>`, worktree `.atlas/wt/<agent>` (repo-root relative). The script never pushes, never force-deletes a branch, never resets, and never touches the main tree outside the merge itself.

- `add <agent> [--base main]` — creates (or reuses, idempotently) the worktree and branch.
- `status` — prints a JSON array, one row per `worker/*` branch: `{agent, branch, worktree, head, ahead, behind, dirty, verified_finding, merged}`.
- `merge <agent>` — refuses unless `.atlas/.run/findings.json` holds a `verified` entry naming the branch or agent, refuses on a dirty worktree or zero commits ahead; otherwise does a `--no-ff` merge, removes the worktree, deletes the branch.
- `prune` — runs `git worktree prune`, then deletes branches that are fully merged with no worktree left.

**Enforcement.** `hooks/completion_gate.py` condition (q) blocks "done" while `atlas_wt.py status` reports a `worker/*` branch with unmerged commits or a dirty worktree. `ATLAS_WT_GATE=off` disables it.

## Managed policy and fail-open behaviour

Regulated deployments (FTC Safeguards, SEC Reg S-P, GLBA) should read this section before enabling the mod. `sec-default@builtin` loads on any machine with managed settings, and for a Team or Enterprise sign-in it loads ahead of every user-installed mod.

| Managed setting | Atlas mod | Atlas plugin hooks | Notes |
|---|---|---|---|
| `allowManagedModsOnly` (managed settings only) | refused unless an org mod | keep running | Status lines and `/goal` keep working |
| `allowManagedHooksOnly` | refused unless an org mod | blocked, unless managed `enabledPlugins` force-enables atlas | Also blocks agent-frontmatter hooks, non-managed `statusLine`, and `/goal` |
| `disableAllHooks` (managed) | stopped, org mods included | stopped | Built-in mods and Agent SDK hooks keep running |
| `disableSideloadFlags` | `--plugin-dir` is rejected | n/a | A sideloaded spike cannot run on such a machine |
| A site policy mod refusing `process.run` | refused unless an org mod | n/a | Atlas calls `$.process.run` |

When only the mod is stopped, the card, the board and `/atlas-loop` are absent and nothing else in Atlas depends on them.
Under `allowManagedHooksOnly` without force-enable, or managed `disableAllHooks`, the plugin's hooks stop too. The guard
fails closed when it cannot read managed settings.

## What the panels can change

- A todo (`/atlas-todo`) and a note to a member (`/atlas-msg`), through `atlas_todo.py`.
- A loop, through `atlas_rounds.py`, on the person's command or press.
- `atlas_gates.py` runs by itself while work goes on; it only reads.
- No network calls.

## Tests

[mod/TESTING.md](../../plugins/atlas/mod/TESTING.md) for the suites, [tools/mods-lab](../../tools/mods-lab/README.md) for the
real programs.

## See also

- [atlas-channels.md](atlas-channels.md): channel names, registry and delivery rules
- [atlas-workboard.md](atlas-workboard.md): the browser dashboard
- [atlas-harness-parity.md](atlas-harness-parity.md): what each harness has
