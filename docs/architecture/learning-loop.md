# Learning loop (Atlas 19.3.0, per project since 19.4.4)

Source: `plugins/atlas/scripts/atlas_learn.py` (rules), `atlas_habits.py` (what Atlas does differently in a project) and
`atlas_moves.py` (the quick buttons). Read at session start by `hooks/session_boot_core.py` and before a shell command by
`hooks/bash_advisor.py`, fed after each reply and at session end by `hooks/ingest_session.py`, guarded by
`hooks/git_guard.py`, shown on Pi by `pi/learn.ts` and `pi/moves.ts`.
Evidence: [the loop](../audits/2026-12-29_pi-learning-loop.md), [what it changes per project](../audits/2026-12-29_pi-learning-per-project.md).

## Why it exists

Atlas measured its runs ([quality-loop.md](quality-loop.md)) and tried captured sentences at session start
(`scripts/atlas_trials.py`), but no measured failure became a rule that was tested against sessions without it. In this
repository's own record, 18 lessons had been captured and none was ever proven.

## The loop

| Step | What happens |
|---|---|
| look | The session's own tool results are read, with no model call: a program that is missing, a Python module that is missing, an unknown option, a script that does not exist, edits and reads that miss, Stop gate refusals. Counted per session: did the failure have a chance to happen, and did it happen. |
| write | A failure seen in 2 sessions gets one rule. There are three ways to word one: `fact` (what fails and what works), `order` (what to do), `moment` (when, then what). |
| try | A hash of the session id decides whether a session starts with the rule. Only sessions where the failure had a chance count. At most 3 rules are on trial at once. |
| decide | Kept when it is at least 99.5% likely that the failure is rarer with the rule, after 5 sessions on each side. Dropped when it does harm, or when 8 sessions on each side show no difference. |
| check | A kept rule sits out one session in ten. It is dropped when the failure is gone without it, and goes back on trial when it stops working. |
| improve | A dropped rule is written again another way. Which way comes first is drawn by how often each way was kept before, over all failures of all projects on this machine. |

The last step is the recursive part: the loop's own way of writing rules is measured by the same trials and changes with
the result. It changes nothing else about itself. The thresholds above are constants in the source and no part of the
loop can move them.

## What changes from project to project

A rule is advice, and advice can be ignored. These four change what Atlas itself does, and the evidence for each comes
from the project it is used in:

| Habit | Learned from | What Atlas does with it |
|---|---|---|
| `checks` | Commands that ran green in 2 sessions, and how long each took | The session starts with this project's own checks: up to 12 s after each edit, up to 75 s at the end of a step, longer ones once before the commit and in the background. The phase gate's plan call names the project's test command. "Prove it" and "Full check" name them too. |
| `along` | Git history: files that changed together in at least 80% of 6 or more commits, and in 75% of the newest quarter, which the search did not see | At a commit that leaves one out, the agent is told once. On Pi an "Update X" button appears. |
| `correct` | A test, lint or language program that this machine does not have, and the way the same program did run | On Pi the command is started that way, and the agent is told. Elsewhere it stays a rule: changing a command there would also answer the permission prompt. |
| `buttons` | What the owner clicks and types, for each moment (a failed check, changes to commit, ...) | See the next section. |

A project without tests is told of none, and one with a single quick test hears nothing about a background run. The first
session with the loop reads the earlier sessions of the project once, so a project Atlas knows for weeks does not start
from nothing.

`correct` needs no trial: whether the program is missing is looked up each time, and once somebody installs it nothing is
corrected any more. It never starts anything but a test, lint or language program, never replaces text in quotes or in a
here document, and leaves a command alone that activates an environment, sets `PATH` or uses shell syntax where the start
of a command cannot be told for certain. The gates judge the command and its result as before.

A command counts as a check only when nothing in its name says that it changes something (`deploy`, `fix`, `update`, ...),
and as green only when its own exit code says so. Behind `| tail` the test summary has to say it, with no error after it.

## The quick buttons

`pi/move-data.ts` works out which buttons there are now; `atlas_moves.py` keeps what the owner does with them.

- **Order.** For each moment on its own, what is used there comes first. What is wrong (a failed push, conflicts, a failed
  check) stays in front, and so does "Prove it" while edits are unproven.
- **Resting.** A button that was in the row 12 times at one moment without a use leaves the row there. It is still in the
  list, and gets another chance after the row was up about 50 more times. Review, Test, Refactor and Security alerts
  only fill the room the others leave, so they are not counted as shown and never rest.
- **New buttons.** A request typed 3 times in 2 sessions becomes a button. It shows at the moments it was typed at.
- **Words.** What the owner adds to a button's text 3 times is added by the button from then on, after its own words.
- **Typing counts.** `commit and push` typed by hand is a use of the Commit button.

A learned button holds only words the owner typed. It never sends itself. Its words have to begin with a verb of a short
list, and a go-ahead, an option, a deletion, a deploy, a skipped check, a secret, a link, a path or a number is never made
into one (`refuse`): those are for the owner to type each time.

## One project, or all of them

| What came up | Where it goes |
|---|---|
| The machine itself: `sed`, `grep` or `python` differ from what the agent expects, or a test program is missing that this machine's Python has as a module | All projects, at once. A project that never had the failure starts right. |
| The same failure with the same fix in two projects | All projects. Each project's own rule for it rests. |
| Everything else | The project it came up in |
| A request typed in two projects, 3 times in all | A button in all projects, unless it holds the name of a project Atlas has seen (its folder or its remote) |

A rule for all projects is tried and checked like any other, over the sessions of all of them. It is left out where it
cannot fit (`uv run` without a Python project, the machine's Python where the project has its own), and stops in the one
project where it keeps failing. Until a second project has the same failure, the shared file holds a hash of it and
nothing readable. Taking one back works from any project.

## What it may not do

- A rule is one line of text at session start, 8 rules and 900 characters at most. No rule, habit or button changes a
  gate, an approval, the contract, the git rules, a setting, a file or the scoring.
- A rule Atlas writes is a fixed sentence with the failed command in it. It names another command only when that is the
  same program started another way (`python3 -m pytest` failed, `uv run pytest` worked).
- Options that make a command safer (`--dry-run`, `--check` and others) never become a rule.
- A rule written by a model is a proposal. It reaches no session before the owner presses `try it`.
- `lint` refuses texts that touch checks, gates, approvals, pushes, deletions or secrets, whoever wrote them, each time
  a rule is shown. A list of phrases does not catch every wording, so it is the second net and not the first.
- The store is outside the project (`$ATLAS_HOME/learn/`), signed with a key that is readable by the owner only. An
  edited store is not used, and the learning screen says so.
- The owner's orders (`keep`, `drop`, `on`, `off`, ...) and what is told about the buttons are taken from a click, which
  Pi signs for that one order (`pi/owner-proof.ts`), or from a terminal with no agent above it. So an agent is refused
  whatever name, copy or script it uses. `git_guard.py` also refuses its writes to the store and the usual spellings.

What this does not stop: an agent that sets out to run a program of its own on the same machine, as the same user, can
read the key. The signature and the history make tampering show; they are not a wall.

## Store

| File | Holds |
|---|---|
| `$ATLAS_HOME/learn/<project>/rules.json` | Failures, rules, their counts with and without, the history of each move, the checks that ran |
| `$ATLAS_HOME/learn/<project>/moves.json` | How the buttons were used at each moment, and the requests typed |
| `$ATLAS_HOME/learn/<project>/history.json` | Files that change together, worked out again when HEAD moves |
| `$ATLAS_HOME/learn/everywhere/` | Rules and buttons for all projects |
| `$ATLAS_HOME/learn/seen.json` | Hashes of failures and of the projects that had them |
| `$ATLAS_HOME/learn/<project>/sessions/` | Which rules each session started with |
| `$ATLAS_HOME/learn/ways.json` | How often each way of writing a rule was kept or dropped |
| `$ATLAS_HOME/learn/key` | The signing key, mode 0600 |

A text that looks like a secret, and a workspace name, is not written to the store.

## Steering it

On Pi: `/atlas-learn`, `ctrl+alt+l`, or a click on the rules in the footer. Elsewhere, in your own terminal:

```bash
python3 plugins/atlas/scripts/atlas_learn.py --root . status
python3 plugins/atlas/scripts/atlas_learn.py --root . keep|pause|drop|resume|undo <id>    # e:<id> is a rule for all projects
python3 plugins/atlas/scripts/atlas_learn.py --root . drop|undo learned:<id>              # a learned button
python3 plugins/atlas/scripts/atlas_learn.py --root . off|on checks|along|correct|buttons
```

Your word stands: a rule you dropped is not written again another way, and a rule you kept is not dropped by the loop.
`undo` gives the counts back as they were. `ATLAS_LEARN=off` stops everything.

## Decision rule in numbers

`tools/atlas-lab/scripts/atlas_learning_sim.py` runs the decision code itself on 3,000 made-up failures per row.

| Failure rate with the rule / without | Kept | Median sessions to a decision |
|---|---|---|
| 0.9 / 0.9 (useless rule) | 0.2% | 20 |
| 0.5 / 0.5 (useless rule) | 2.4% | 20 |
| 0.1 / 0.1 (useless rule) | 0.4% | 20 |
| 0.0 / 0.9 | 100% | 12 |
| 0.1 / 0.9 | 100% | 13 |
| 0.2 / 0.8 | 94.3% | 18 |
| 0.3 / 0.7 | 59.2% | 28 |
| 0.4 / 0.6 | 16.3% | 29 |
| 0.9 / 0.5 (harmful rule) | 0% | 16 |

The rule is strict on purpose: a false rule costs every later session, a missed one is tried again. A weak effect is
therefore often missed.
