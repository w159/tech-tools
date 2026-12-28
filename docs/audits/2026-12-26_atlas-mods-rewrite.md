# The terminal panels rewritten, and loops (Atlas 18.13.0)

2026-12-26. Base: Atlas 18.12.0 (`dad0a61`). Branch: `feature/mods-rewrite-vi408n`.

The request: rewrite the mods so that they work in Claude Code, omp and Pi, look good on Pi first, and include loops.

## How it was tested

`tools/mods-lab/` runs the real Pi 1.12.0, omp 19.8.14 and Claude Code 2.1.358 in tmux with a throwaway home and project.
The model is a script on 127.0.0.1; everything else (hooks, gates, tools, files, tests) is real. The same script plays the
old and the new version, so a pair of pictures shows the same moment. The mouse clicks are real terminal mouse events.

What this does not show: how a real model behaves, a signed-in session, macOS, and the Code tab of the desktop app.

## Before and after on Pi

| | Before | After |
|---|---|---|
| At rest | ![](img/2026-12-26-mods/pi-before-rest.png) | ![](img/2026-12-26-mods/pi-after-rest.png) |
| Working | ![](img/2026-12-26-mods/pi-before-work.png) | ![](img/2026-12-26-mods/pi-after-work.png) |
| Done | ![](img/2026-12-26-mods/pi-before-done.png) | ![](img/2026-12-26-mods/pi-after-done.png) |
| Sent back | ![](img/2026-12-26-mods/pi-before-blocked.png) | ![](img/2026-12-26-mods/pi-after-blocked.png) |
| A question | ![](img/2026-12-26-mods/pi-before-ask.png) | ![](img/2026-12-26-mods/pi-after-ask.png) |
| An agent runs | ![](img/2026-12-26-mods/pi-before-agent.png) | ![](img/2026-12-26-mods/pi-after-agent.png) |

## Before and after on omp

| | Before | After |
|---|---|---|
| Working | ![](img/2026-12-26-mods/omp-before-work.png) | ![](img/2026-12-26-mods/omp-after-work.png) |
| Sent back | ![](img/2026-12-26-mods/omp-before-blocked.png) | ![](img/2026-12-26-mods/omp-after-blocked.png) |
| A question | ![](img/2026-12-26-mods/omp-before-ask.png) | ![](img/2026-12-26-mods/omp-after-ask.png) |

## Before and after in Claude Code

| | Before | After |
|---|---|---|
| Working | ![](img/2026-12-26-mods/claude-before-work.png) | ![](img/2026-12-26-mods/claude-after-work.png) |
| Sent back | ![](img/2026-12-26-mods/claude-before-blocked.png) | ![](img/2026-12-26-mods/claude-after-blocked.png) |
| A question | ![](img/2026-12-26-mods/claude-before-ask.png) | ![](img/2026-12-26-mods/claude-after-ask.png) |

## What the old panels got wrong

| Where | Moment | It said | True was |
|---|---|---|---|
| Pi | working, 14 tools in | `atlas idle`, `0 live` | the lead was fixing the code |
| Pi | at rest | an empty screen above the prompt | five runs on record, all gates met |
| Pi | a question to the person | a todo row `running` | nothing ran; the person had to answer |
| Claude Code | sent back by the Stop gate twice | `done`, `4 gates ok` | two conditions were open |
| Claude Code | a question to the person | `done` | the person had to answer |
| Claude Code | done | `done, 0 of 6 steps` | four of four steps were done |
| omp | done and accepted | `blocked, stop refused` | the run was accepted |
| omp | working, 14 tools in | `atlas idle`, `0 live`; the box broke its right edge at 120 columns | the lead was fixing the code |
| omp | after a run that was let go | the next run was never held | the gate's count was not reset |

## Blind comparison

Critic models got both sets of eight pictures per program as "X" and "Y", in random order, with the paths in the pictures
made neutral, and [this prompt](../../tools/mods-lab/critic-prompt.md). Scores are the average of eight questions, 1 to 10.

| Program | Round 1, old | Round 1, new | Round 2, old | Round 2, new |
|---|---|---|---|---|
| Pi | 3.3 and 3.3 | 7.0 and 7.1 | 3.0 | 7.4 |
| omp | 2.4 | 7.0 | 2.9 | 7.1 |
| Claude Code | 3.4 | 6.4 | 3.0 | 7.9 |

All seven critics preferred the new panels. One critic per cell is a small sample, the critics are models and not people, and one of
them noted that it had seen the repository's CLAUDE.md, so it was not fully blind.

Round 1 led to these changes: a blocked, failed or stopped card says how to go on; the line on top takes the colour of how the
turn ended; reasons are no longer cut; a score of an earlier run is called `Last run`; a condition that the gate did not need
is not called open. Two of the Claude Code pictures of round 1 showed a false `Ready`: the mod's files were edited
while the program ran, Claude Code reloaded the mod and the new copy had not seen the turn. The same scenes without an
edit were right in every later run.

What the critics still dislike, and is left as it is:

- The seven phases and the plan steps are two trackers of one job. Both are real: the phases are what the gates enforce, the steps are the lead's own.
- `theory` and `validate` need explaining. They are Atlas's own phase names, in every header and gate message.
- `1 to meet before done` does not name the check. It opens the list on a click.
- A refused edit shows as one amber line while the work goes on, and does not change the badge.

## Other checks in the real programs

- Sizes 60x20, 80x24, 120x40 and 170x48, a resize while it runs, light and dark, `NO_COLOR`, clicks on every button, the keyboard board
  in Pi and omp, another plugin's rows beside the card, `ATLAS_MOD=off` and `ATLAS_CARD=off`: right in every picture.
- A new session in the same window: `/new` in Pi and omp was right. In Claude Code the new card vanished after `/clear` and `/resume`, and
  after `/resume` it read the records of the session before. Both are fixed and have a test; the test double had kept state that the real program wipes.
- A run that the Stop gate gave up on was recorded as accepted, so the next session showed `accepted`. The gate is fixed and has a test.
- The count of open checks lagged by up to 8 seconds while a turn ran, so the programs could differ for a moment. It is read again after 3
  seconds now (a reading takes 0.06 seconds); at the same moment of the same scene all three show `5 to meet before done`.

## Loops

Twelve cases per program, judged by the loop's state file and by the requests that reached the model
(`tools/mods-lab/loops.py`): done after three rounds, out of rounds, stuck, held by the Stop gate, stopped, Esc and resume, the
program killed in the middle of a round and resumed, timed, a question from the lead, no check given, a check that would write, a failed turn.

Result on 2026-12-26: Pi 12 of 12, omp 12 of 12, Claude Code 12 of 12, each in one run.

![The loop on Pi, second round](img/2026-12-26-mods/pi-loop-round.png)

![Done after three rounds](img/2026-12-26-mods/pi-loop-met.png)

### The same task with and without a loop

`tools/mods-lab/loop_compare.py` plays the same scripted worker twice, once from a plain request that names the check and once in a
loop with that check. The task: three entries in a notes file.

| Worker | | Check passes | Model requests | Sent, Pi | Sent, omp | Sent, Claude Code | Ended |
|---|---|---|---|---|---|---|---|
| Adds one entry a turn and says what is left | plain | no | 2 | 69 kB | 117 kB | 171 kB | the turn ended |
| | loop | **yes** | 6 | 214 kB | 360 kB | 487 kB | the check passes after 3 rounds |
| Writes two entries and says they are written | plain | no | 2 | 69 kB | 117 kB | 171 kB | the turn ended |
| | loop | **yes** | 4 | 141 kB | 238 kB | 309 kB | the check passes after 2 rounds |
| Right the first time | plain | yes | 2 | 69 kB | 117 kB | 171 kB | the turn ended |
| | loop | yes | 2 | 70 kB | 118 kB | 135 kB | the check passes after 1 round |
| Finds no way | plain | no | 1 | 34 kB | 58 kB | 85 kB | the turn ended |
| | loop | no | 2 | 70 kB | 119 kB | 98 kB | 2 rounds in a row changed nothing |

- The loop finished the two jobs that a plain request left unfinished: one where the worker said so, one where it claimed to be done.
- It cost more there: 2 to 3 times the model requests and the data sent. A person who types "go on" would cause the same requests.
- Where the worker is right the first time, a loop adds the check and nothing else.
- Where the task cannot be done, a loop makes one extra attempt and then says that nothing changed.
- omp also asks the model to guess the person's next message after every turn. Those requests are not counted.

A script stands in for the model. This shows what the loop catches and costs, not how often a real model stops early.
It says nothing about quality beyond the check: a loop is as good as the command it was given.

## Found after the release: omp's Stop gate (fixed in 19.0.1)

In the scene "Sent back" the omp card shows one open check where Pi and Claude Code show two. The card was right: omp's gate held only
one. omp fires `before_agent_start` for its own retry after a refusal, Atlas opened a new run there, and a new run is not marked as
orchestrating. The fault is older than this rewrite. In real omp 19.8.14 with the scripted worker that keeps saying `done`:

| | 18.13.0 | 19.0.1 | Pi and Claude Code |
|---|---|---|---|
| Refused for open steps | 1 time | 3 times | 3 times |
| Refused for missing proof | 3 times | 3 times | 3 times |
| Open checks on the card | 1 | 2 | 2 |
| Score of the run | 50 | 30 | 30 |

## Test runs

- `scripts/gate.sh full`: every step passes; `mcp-tsc` did not run (the connector servers' packages are not installed here, and this change does not touch them).
- `tools/atlas-lab/scripts/atlas_pi_rig.py`, the real Pi against every gate: 132 of 139 checks pass. The other seven need `billion-context` and
  Falcon's library, which are not installed here; the same seven fail on 18.12.0 on this machine.

## Not tested

- Jerry's Mac, a signed-in session, a real model, and the Code tab of the desktop app.
- The live mod gate (`atlas_mod_gate.py --live`): `claude plugin test` refuses here because mods are turned off for it by policy. Claude Code
  itself, started as a separate program, did load and run the mod in every picture above.
- omp loses the Enter key for some seconds after its start on an overloaded machine, with and without Atlas; on a free one it does not.

## Merging with the open 19.0.0 branch

A trial merge with `feature/single-agent-loop-fskvy8` (b848feb) had no conflict in program logic. Eleven files conflict in text: version
numbers, changelogs, the README release line, counts in the reference, one skill line, the list of slow tests, and comments and toasts
in `mod/host/discipline.ts`, where this branch's wording already says what 19.0.0 wants. Resolved in a copy as 19.1.0 and marketplace 6.15.0,
the mod, omp loop, loop engine, loop mode and contract tests passed. The loop engine is called `atlas_rounds.py` because 19.0.0 has an
`atlas_loop.py` of its own.
