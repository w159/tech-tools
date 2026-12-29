# Atlas build loop against Claude Duet (2026-12-29)

Three prompts, three arms, all on Claude Opus 5.6. `Before` is the installed Atlas 19.3.0 on omp, `Duet` is Claude Duet on
the web at its default effort, `After` is omp with this change, loaded from the source tree. omp ran at medium effort.

## Prompts

1. Build me a daily planner web app that combines a task list with a focus timer. I want to use it every day. Deliver one
   self-contained HTML file that works offline and keeps my data between visits.
2. Build a retro tower defense game I can play in the browser. Deliver one self-contained HTML file that works offline.
3. Build a Python command-line tool that reads a folder of bank CSV exports from different banks (different column names,
   date formats and sign conventions), merges them, removes duplicates, categorizes the spending and writes an HTML report.
   Standard library only. Deliver a zip with the code, tests, sample data and a README.

## Planner and game: blind judges

Two fresh agents per product used all three files in a browser, with shuffled names, and scored them from 1 to 10. The
figures are the mean of both. The first four judges all put them in the same order: After, Duet, Before.

| Product | Arm | Works | Depth | Look | Ease | Mean | Minutes |
|---|---|---|---|---|---|---|---|
| Planner | Before | 8 | 5 | 6.5 | 8 | 6.9 | 7 |
| Planner | Duet | 8 | 8 | 5 | 7 | 7.0 | 17 |
| Planner | After | 8 | 8 | 8 | 8 | 8.0 | 27 |
| Game | Before | 6.5 | 5 | 5 | 5 | 5.4 | 8 |
| Game | Duet | 7 | 8 | 8 | 7 | 7.5 | under 27 |
| Game | After, first run | 8.5 | 8 | 8 | 8 | 8.1 | 16 |

The first game run came before two faults in the gate were fixed (see the traces below) and ended without its independent
check. The game from the run after the fixes went to two new judges, against the same Duet and Before files. Both put
Duet first, narrowly, and Before last:

| Product | Arm | Works | Depth | Look | Ease | Mean | Minutes |
|---|---|---|---|---|---|---|---|
| Game | Before | 6.5 | 5 | 5 | 5.5 | 5.5 | 8 |
| Game | Duet | 7.5 | 8 | 8 | 8 | 7.9 | under 27 |
| Game | After, fixed gate | 8 | 7.5 | 8 | 7 | 7.6 | 14 |

Read together: on the game the new loop is level with Duet, ahead once and just behind once, and both are far ahead of
Before. Its weak spot in the second run was teaching the player: one hint line and no help screen.

![First screen of each: Before, Duet, After](first-screens.jpg)

## Bank tool: hidden data

Five files no arm had seen: an overlapping export, two real identical purchases on one day, a card with a refund and its
payment, a file where plus means spending, and a German file with `dd.mm.yyyy` dates and decimal commas.

| Check | Right answer | Before | Duet | After |
|---|---|---|---|---|
| Dollars spent, net of the refund | 4,141.82 | 4,346.42 spent, refund counted as income | 4,141.82 | 4,141.82 |
| Dollars received | 3,200.00 | 3,404.60 | 3,200.00 | 3,200.00 |
| Euros spent | 1,117.45 | 1,117.45 | file left out, with the setting to add | 1,117.45 |
| German dates | day first | month first, with a warning | file left out | day first, with a note |
| Minutes | | 19 | 22 | 21 |

## What the traces showed

| | Before | After |
|---|---|---|
| First complete version refused by the gate | planner and game | none |
| Pictures the agent looked at: planner, game, bank tool | 4, 6, 0 | 13, 20, 6 |
| Output tokens: planner, game, bank tool | 35k, 54k, 80k | 72k, 84k, 100k |

The first `After` game run found two faults in the change itself. The game had been written by a script and not by an edit
call, so the build path never opened and the verifier was refused. And the plan did not reach the board, because the project
had no `docs/` folder. Both were fixed, and the game prompt was run again: 14 minutes, no refusal, checked by a verifier,
closed at `done`.

An independent verifier then rejected three of six claims about the change. Projects in languages missing from a list counted
as empty, so did an empty folder inside a project, and old screenshots showed on the card. All three were fixed and
verified in a second round (finding `BUILD-PATH-1229`).

## Limits

- One build per prompt and arm, two for the game with the new loop. The two game runs changed places with Duet, so a gap
  of half a point is within the noise. The planner and bank tool were not run again after the gate fixes.
- The judges are the same model family as the builders and may share its taste. The owner's own eye was not part of this.
- `After` takes longer than `Before`: about twice as long on the game and almost four times on the planner.
- The second game run looked at 15 pictures and saved none, so its card had none to name. The instruction was moved to the
  step where the pictures are taken; that wording has not been run.
- The card was tested through its real renderer, not on a screen.
- Sound, Safari, Firefox and real phones were not tested in any arm.
