# The Atlas interface on Pi, redesigned

2026-12-29. Base: Atlas 19.3.0 (`624ee48`). Pi 1.12.0, Ghostty 1.3.0. How it is built and the rules for a new screen:
[pi-tui.md](../architecture/pi-tui.md). What a person sees: [pi/README.md](../../pi/README.md#the-screen).

The request: the widgets said the same things over and over, few of them helped, and the whole looked cheap and messy.
Wanted: a professional interface that hardly feels like a terminal, with buttons that follow the work.

## Result

| | Before | After |
|---|---|---|
| Surfaces on or around the prompt | 19, stacked | a side panel, a working row, one row of buttons, the prompt and one bar |
| Blind score, round 1, three critics, 17 pairs | 3.5, 3.1, 3.1 | 7.1, 7.5, 7.5 |
| Blind score, round 2, three new critics, 22 pairs | 3.6, 2.9, 3.2 | 7.6, 7.7, 7.9 |
| Moments in which a critic preferred this set | none | all, 6 of 6 critics |
| Time to draw a frame while typing in a long session, median | 2.9 to 3.4 ms | 4.1 ms |
| The same after resuming a session of 1,600 messages | 4.8 ms | 6.1 to 6.4 ms |

It draws slightly slower than before and still fits several times into one frame of a 60 Hz screen (16.7 ms).

## What was there, and what became of it

At rest the screen named the project four times and the branch three times. While Atlas worked, the plan was on screen up to
five times and the phase three times, and the widgets took about half of a 42-row window.

| # | Surface | What it repeated | Now |
|---|---|---|---|
| 1 | Home header: three boxes and a key hint | Branch and changes of the footer | Rows: sessions to resume, how the last requests went. No boxes, no key |
| 2 | "Atlas ready" line | The card's `Ready` | Left out (`ATLAS_QUIET=off` brings it back) |
| 3 | Card, first row | Plan count, phase, clock, project, branch | Panel: state and request |
| 4 | Card, unfolded | The todo list, the footer's context and limits | Panel, and the board |
| 5 | Line over the card | Plan count | The bar under `Plan` in the panel |
| 6 | Move bar in three colors | `Finish the rest` also after all was done | One row, one main button, chosen by how the turn ended |
| 7 | Todo list | The card, the transcript, the footer | Panel: `Plan` |
| 8 | Name in the prompt's border | Folder in the footer | Panel: first line |
| 9 | Hints `/ commands`, `ctrl+alt+h home` | - | Buttons `Commands` and `Home` |
| 10 | Footer: folder, uptime, model, effort | The prompt's border | Model and effort stay in the bar; the time a session took is in `/session` |
| 11 | Footer: three meters, `--%` while empty | - | Panel, only once there is a figure; a click opens what can be done |
| 12 | Footer: spend table | Total and provider said the same with one provider | One row; a row each from two providers on |
| 13 | Footer: branch, files, phase, `proven`, tasks | Card, working row, todo list | Panel: `Changes`, with the check that covers them |
| 14 | Status entry: phase, clock, tools, limits | All of 3, 11 and 13 | Board |
| 15 | Working row: the phase | Card, footer | What happens this second, for how long, and `Stop` |
| 16 | Tool calls as colored blocks | - | One line each; the changed lines of an edit and the reason of a failure stay visible |
| 17 | Plan and phase rows in the conversation | Todo list | One quiet row for a plan step; phase bookkeeping only when opened |
| 18 | Reply header with an emoji and a bar | Phase in card and footer | A small label with the phase |
| 19 | Notes after a reply: score, reminders | Board, model-only text | Left out unless the reader has something to do |

The screens (home, commands, quick actions, proof, agents, learning, board) stay, in one frame with one way to close.
Every switch of 19.3.0 still works; `ATLAS_CARD=off` now closes the panel.

## What Ghostty and Pi can do

Read in their sources and tried in the lab, not taken from the feature lists.

| Possible | Used |
|---|---|
| A real column beside the conversation (`tui.layoutRoot`) | Yes, from 118 columns |
| Pointer moves in full-screen mode | Yes: what can be clicked lights up |
| Hand over a button (OSC 22) | Yes, in Ghostty and kitty |
| Nerd Font glyphs built into the font: round button ends, icons | Yes, in Ghostty, kitty and WezTerm; plain signs elsewhere |
| 24-bit color mixed from the theme | Yes: surfaces, tints and a measured contrast of 4.4 for all text |
| Dimmed screen behind a dialog (`tui.compositeOverlays`) | Yes |
| Thin and thick box lines as half-row meters | Yes |
| The window's own progress bar (OSC 9;4) | Off unless `ATLAS_PI_PROGRESS=on`: critics took a second bar at the window's edge for a fault |
| Frames without tearing (mode 2026) | Pi does this by itself |
| Images (Kitty graphics) | Not for Atlas's own drawing: text cannot be selected in them and tmux drops them. Pi's images in the conversation keep their place |

## Pictures

Left before, right after, the same moment of the same scripted work. Real Pi inside the real Ghostty 1.3.0 for Linux on a
virtual screen (Xvfb, Mesa's software OpenGL), taken from the window's pixels at 150 by 42; they are scaled down to three
quarters here. The model is a script; hooks, gates, tools, files and tests are real. macOS draws the same cells with its own
font smoothing.

| Moment | |
|---|---|
| New project | ![](img/2026-12-29-tui/fresh.png) |
| At rest | ![](img/2026-12-29-tui/rest.png) |
| Working | ![](img/2026-12-29-tui/work.png) |
| An agent at work | ![](img/2026-12-29-tui/agents.png) |
| Waiting for the user | ![](img/2026-12-29-tui/ask.png) |
| Sent back, not proven | ![](img/2026-12-29-tui/unproven.png) |
| Failed | ![](img/2026-12-29-tui/failed.png) |
| Finished | ![](img/2026-12-29-tui/done.png) |
| Long session | ![](img/2026-12-29-tui/long.png) |
| Light theme | ![](img/2026-12-29-tui/work-light.png) |
| 90 by 30 | ![](img/2026-12-29-tui/work-90x30.png) |
| Commands | ![](img/2026-12-29-tui/commands.png) |
| Quick actions | ![](img/2026-12-29-tui/quick-actions.png) |
| Board | ![](img/2026-12-29-tui/board.png) |

## The blind comparison

Six critics, three per round, each a fresh model that saw two unnamed sets, P and Q, in an order drawn per critic, and wrote
faults and a score from 1 to 10 for every moment. Between the rounds their faults were worked off and dialogs added.

- **One leak.** In the command screen of the old set, a group carried the folder name `before`. One critic noticed it. That
  pair says nothing; the other 21 do not show it.
- The same critic also came across notes of this project. Its score is in the table (7.7 against 2.9); without it, round 2
  reads 7.6 and 7.9 against 3.6 and 3.2.
- The critics are models. No person but the owner can say whether it is beautiful.

Fixed after they named it: `Finish the rest` after everything was done, `Commit and push` while blocked, the question told
twice, phase bookkeeping in the conversation, a second progress bar, provider errors as raw JSON, cut plan steps,
abbreviated limits, answers that did not look like buttons, repeated refusals.

Named and still there:

- After a finished turn an ask can still count as open in Proof and Quick actions.
- The files in the panel come from git, those in the board from the run, so the two counts can differ.
- When the Stop gate sends a reply back, the model's repeated reply stays in the conversation. Atlas does not hide what a
  model said.
- `Prove it` on a button read as odd to critics.
- The columns of the board's recent runs have no headings.

## Clicks, keys and drawing speed

Pressed with a real pointer (X events) in Ghostty, each result checked in the next picture: the panel's changes, plan, limits
and state; `Close`; a click outside; `Hide panel` and back; an answer button, which sends `Option 2: ...`; `Change model`;
`Compact the session`; `Stop`, which ended the agent and the run; a session row, which resumed it; `Home`; `Commands`; `More`;
`Pause`, `Resume the loop` and `End the loop`; in `/atlas-learn` the tabs, a switch, `Pause` and `Undo`. Text was selected by dragging beside the panel, and long sessions
scrolled. The same clicks work inside tmux and after the window changed size.

Frame times are Pi's own drawing of one frame, median and 95th percentile in ms, one scene at a time on the same machine:

| | Before | After |
|---|---|---|
| Long reply arriving | 3.5 / 9.9 | 4.0 / 16.9 |
| Question on screen | 3.7 / 9.3 | 4.3 / 12.2 |
| Typing in a long session, two runs | 3.4 / 12.9, 2.9 / 9.0 | 4.1 / 11.8, 4.1 / 10.9 |
| Typing after resuming 1,600 messages, two runs | 4.8 / 10.8 | 6.4 / 12.1, 6.1 / 11.9 |

## Checks

| Check | Result |
|---|---|
| `bun test --parallel ./pi/` | 432 pass, 0 fail |
| omp's tests (`plugins/atlas/omp`) and the shared card's (`plugins/atlas/mod`), untouched by the new look | 694 and 231 pass, 0 fail |
| Types of `pi/` against Pi 1.12.0 | no new error |
| `scripts/pi_tui_smoke.sh`, the real Pi in tmux at 80, 120 and 200 columns | all 82 lines pass, gates and Stop hook included |
| `scripts/gate.sh full`, slow list included, on both parts of 19.4.0 together | green in 519 s; `mcp-tsc` could not run here (the connectors' packages are not installed) |
| `atlas_projects_rig.py`, five unlike projects in the real Pi, with this look | 12 of 12 |
| Looked at in Ghostty | both themes, 90 by 30, 100 by 36, 210 by 55, tmux, Pi's regular mode, `ATLAS_CARD=off`, `ATLAS_GLYPHS=off`, `NO_COLOR` with plain ASCII, a window that changes size |

## Not tested

- The owner's Mac, and Ghostty or an app built on libghostty there. kitty and WezTerm: the glyph choice is by their names,
  the drawing was not looked at.
- A real model. Its replies are longer and less tidy than the script's.
- Images beside the side panel in the final build.
- Whether the owner finds the buttons useful over days of work.
