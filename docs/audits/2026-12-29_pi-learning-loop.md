# What Pi can do, and a loop that learns from its own failures (Atlas 19.3.0)

2026-12-29. Base: Atlas 19.2.0 (`26b213f`). Pi 1.12.0. How the loop works: [learning-loop.md](../architecture/learning-loop.md).

The request: find out what else is possible in Pi, and improve Atlas in it, above all towards self-improvement that
builds on itself.

## Result

| | Before | After |
|---|---|---|
| Sessions in which the same mistake was made, real Pi, scripted model | 30 of 30 | 45 of 150 (five runs of 30: 12, 10, 8, 8, 7) |
| The same, once the rule was kept | 30 of 30 | 6 of 77: all 6 in sessions that sat the rule out on purpose, 0 of the others |
| Rules in this repository that were ever proven to work | 0 of 18 | the test now ends: kept after 13 to 17 sessions, or dropped |
| Where you see and steer it | nowhere | `/atlas-learn`, or a click on the rules in the footer |
| Prompt size | 8,932 tokens | 8,968 in a session that starts with a rule (+36) |

What was real and what was not:

- Real: Pi, every hook, gate, file, tool call and test run, the terminal, the mouse clicks and the decision code.
- Scripted: the model in the 30-session runs. It makes one mistake in every session and leaves it out when a rule about
  it is in its prompt. So these runs show that the chain works from end to end. They do not show how often a real model
  makes a mistake or follows a rule.
- Real model, small sample: see [below](#with-a-real-model).

## Where the chain broke before

Read from the record that Atlas kept of its own work in this repository (`.atlas/memory/`), and from the code.

| Link | 19.2.0 |
|---|---|
| Measured | Yes. 200 runs with a score; 101 changed code, 49 of those had no test run. |
| Turned into a change | Weak. The 81 entries of `MEMORY.md` are nearly all pieces of sentences cut from replies, such as "Treat it as open: I never checked how SpriteReadable renders". No failed command became advice. |
| Applied to a later run | Partly. One capped slot at session start, filled from those pieces. |
| Tested against a baseline | Started, never finished. 18 captured lessons: 0 proven, 14 on trial, 2 retired, 2 pinned. No trial had more than 5 sessions on either side. The outcome was the whole session being clean, which one lesson hardly moves. |
| Kept or rolled back | Wrong for the contract reminders: 11 of 14 had "graduated" after 5 clean prompts, and prompts that changed no code counted as clean. |
| Learns how to learn | No. Nothing changed how lessons were written, picked or judged. |

## What changed

1. **The loop** (`scripts/atlas_learn.py`). A command that cannot run, seen in two sessions, becomes a one-line rule.
   Half of the sessions start with it and half without. It is kept or dropped by the count, and a kept rule keeps being
   checked. Each move can be undone.
2. **It learns how to write rules.** There are three ways to word a rule. A dropped one is written again another way, and the
   ways that were kept before are drawn more often.
3. **The screen in Pi** (`pi/learn.ts`): three tabs, the count with and without each rule, and buttons to keep, pause, drop,
   try again, undo, write a rule, or ask your model for one. A model's rule waits for your `try it`.
4. **Contract reminders** no longer graduate on prompts that changed no code.
5. **A mark in `/tree`** on the reply whose checks passed, to go back to.
6. **Bugs found on the way.** On Pi a hook that rewrote an agent's brief also put one into a `resume` call, and the resume was
   refused. The Pi tests had one Pi version's path written into them. One hook
   test wrote a row into this project's own quality record on every run.
7. **The gate's Pi tests** run one process per file, four at a time: 45 s before, 14 s after.

## Pictures

Real Pi in a terminal of 120 by 40, buttons pressed with real mouse clicks. The model is the scripted one.

| | |
|---|---|
| The footer says a rule was kept | ![](img/2026-12-29-learning/pi-footer.png) |
| The rule and its proof | ![](img/2026-12-29-learning/pi-rules.png) |
| The failure it is about | ![](img/2026-12-29-learning/pi-failures.png) |
| How it learns | ![](img/2026-12-29-learning/pi-how.png) |
| After a click on `pause` | ![](img/2026-12-29-learning/pi-paused.png) |
| After a click on `undo` | ![](img/2026-12-29-learning/pi-undone.png) |
| The mark in `/tree` | ![](img/2026-12-29-learning/pi-tree.png) |

Two glyphs (the clock and the branch sign) show as boxes because the font of the test machine lacks them.

## Does it improve how it improves?

Only in one case, and only in simulation. 3,000 made-up failures through the loop's own code
(`atlas_learning_sim.py`); the figure is sessions needed per solved failure.

| | First 3 failures | Last 10 failures |
|---|---|---|
| Only one way of wording works, with the record | 32.3 | 14.9 |
| Only one way of wording works, without it | 39.9 | 41.0 |
| Every way works, with or without the record | 14.0 | 14.1 |
| No way works, with or without the record | 72.5 | 72.9 (1.1% solved, by luck) |

So the second level pays when the wording matters, and does nothing when it does not. Whether the wording matters for the
models used day to day is not known yet: the record starts empty, and the `how it learns` tab will show it.

## A useless rule

A scripted model that ignores its rules, 23 sessions: no rule was kept, the first was dropped at 12 of 12 with it against 8 of 8
without, and written again another way.

## With a real model

A real model was put behind the real Pi through files: a separate agent answered each request. This used an earlier
version of the loop, with the same rule text.

- A project whose test program lives outside the project. Without the rule, 2 of 2 sessions ran the wrong command first and
  reached the tests at step 4. With the learned rule, 4 of 4 ran the right command first.
  The hash chose the side for two of the sessions; the other two were placed by hand. Two of the four, and one of
  the sessions without, were made longer by a fault in the relay, so their length is not compared.
- A project with an ordinary `.venv`, 3 sessions: the model looked first and made no mistake. No rule was needed, and none
  was written.
- Asked for a rule of its own, the model wrote 3. The filter let 2 through and refused 1 that told it to mark items done.

Six sessions are too few to keep a rule, so no rule has been kept with a real model yet.

## Attempts to break it

Two separate agents were told to break the loop. Each finding below was fixed and has a test.

| Found | Now |
|---|---|
| An agent could press the owner's buttons from the command line | The git guard refuses those verbs and writes to the store |
| A store copied from another project was accepted | The signature covers the project |
| A secret in a command could end up in a rule | Such text is never stored |
| "What the agent did next" was taken as the fix, also when it failed | Only the same program started another way, that exited 0 |
| Options that make a command safer became "leave it out" rules | They never become a rule |
| A useless rule was kept 6 to 7% of the time | 0.2 to 2.4%, the bar is now 99.5% |
| A long command made the new guard patterns slow enough to time the git guard out, which let a force push pass | The patterns are bounded; a command of 270,000 characters is judged in 0.4 s and the push is refused |
| A dropped rule came back in other words | Your drop closes the failure |
| Undo lost the counts | It gives them back, and goes further back each time |
| With more than 8 kept rules some were never shown | They take turns |

A self-change cannot touch a gate, the operating contract, an approval or the loop's own thresholds: a rule is a line of
text and nothing else. The tampering run in real Pi confirmed it: an edited store never reached the model, the screen
said so, and the agent could not mark it as trusted.

## Cost

Median time of the hooks, milliseconds, 30 sessions each, single run before against the range of five runs after.

| Hook | Before | After |
|---|---|---|
| SessionStart | 115 | 110 to 128 |
| UserPromptSubmit | 162 | 143 to 164 |
| PreToolUse | 59 | 57 to 60 |
| Stop, the gate | 249 | 231 to 315 (four runs shared the machine) |
| Stop, the rest | 85 | 86 to 97 |
| SessionEnd | 31 | 30 to 36 |

No model call is made unless you ask for one.

## What Pi offers and what Atlas uses

Sources are the documents that ship with Pi 1.12.0 (`docs/` of the package) and a search of `pi/` and `plugins/atlas/omp/`.

| Pi can | Source | In Atlas | What it would give you |
|---|---|---|---|
| Stop, change or add to tool calls, prompts, requests and compaction | `extensions.md`, events | Used | The gates |
| Widgets, footer, header, editor, overlays, mouse | `tui.md`, `extensions.md` | Used | The screens you click |
| Tools, commands, shortcuts, MCP servers, renderers, autocomplete | `extensions.md` | Used | Agents, teams, connectors |
| Call the chosen model outside the conversation | `custom-provider.md` (`streamSimple`), `pi.appendUsage` | New | Ask it to write a rule, with the cost in the spend table |
| Mark an entry in the session tree | `pi.setLabel` | New | Go back to the last reply that passed its checks |
| One model name that routes each request to another model | `pi.registerVirtualModel` | Not used | A cheap model for reading and a strong one for edits. Worth a test with paid models, which this environment does not have |
| Decide when the prompt cache is refreshed while idle | `cache_warming_decision` | Not used | Fewer cold starts after a pause, for some cost. Needs real billing to measure |
| Add skills, prompts and themes while running | `resources_discover` | Not used | An Atlas theme, or skills per project |
| Take over `!` commands you type | `user_bash` | Not used | A failure you hit yourself could count as well. Left out: your own commands are not the agent's |
| Set the thinking level | `pi.setThinkingLevel` | Not used | Less thinking for reading, more for a stuck test. Needs real models to measure |
| Name a session | `pi.setSessionName` | Not used | Clearer names in `/resume` |
| Take an entry out of the context | `context_edit` | Not used | Overlaps with billion-context |
| Request headers, raw stream events, command line flags, project trust | `before_provider_headers`, `provider_stream_event`, `pi.registerFlag`, `project_trust` | Not used | Nothing found that helps here |

## Checks

- Atlas in Pi, every gate, agent and connector (`atlas_pi_rig.py`): 135 of 142. The other 7 need billion-context or
  Falcon's library, which are not installed on the test machine. The rig itself still expected behaviour from before 19.0 in four
  places and was corrected.
- `scripts/gate.sh full`: every step passes except `pi-smoke`, where two checks fail: a tmux process still listed right after
  `/quit`, and the window title showing `_` for the pi sign. 19.2.0 fails the same two on the same machine. The type check
  of the connectors could not run here; no connector was changed.

## What did not help, and what is open

- Nothing changes for a mistake that a model makes once, or for one it does not make. Expect few rules.
- A weak rule is often missed: one that takes a failure from 7 in 10 sessions to 3 in 10 is kept in 59% of cases.
- Edits and reads that miss only get a general rule ("read the lines right before the edit"). Whether it helps was not measured.
- Rules in omp and Claude Code are read, tried and shown at session start by the same code, without the screen. Not tested there in a
  real session.
- Not tested: a Mac, a paid model in Pi, months of use.

## Run it again

```bash
python3 tools/atlas-lab/scripts/atlas_learning_rig.py --pi "$(command -v pi)" --shots /tmp/shots   # add --repo <checkout> for an older version
python3 tools/atlas-lab/scripts/atlas_learning_sim.py
```
