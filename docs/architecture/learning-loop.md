# Learning loop (Atlas 19.3.0)

Source: `plugins/atlas/scripts/atlas_learn.py`. Read at session start by `hooks/session_boot_core.py`, fed after each
reply and at session end by `hooks/ingest_session.py`, guarded by `hooks/git_guard.py`, shown on Pi by `pi/learn.ts`.
Evidence: [2026-12-29_pi-learning-loop.md](../audits/2026-12-29_pi-learning-loop.md).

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

## What it may not do

- A rule is one line of text at session start, 8 rules and 900 characters at most. It changes no gate, check, setting or file.
- A rule Atlas writes is a fixed sentence with the failed command in it. It names another command only when that is the
  same program started another way (`python3 -m pytest` failed, `uv run pytest` worked).
- Options that make a command safer (`--dry-run`, `--check` and others) never become a rule.
- A rule written by a model is a proposal. It reaches no session before the owner presses `try it`.
- `lint` refuses texts that touch checks, gates, approvals, pushes, deletions or secrets, whoever wrote them, each time
  a rule is shown. A list of phrases does not catch every wording, so it is the second net and not the first.
- The store is outside the project (`$ATLAS_HOME/learn/`), signed with a key that is readable by the owner only. An
  edited store is not used, and the learning screen says so. `git_guard.py` refuses an agent's writes there and the
  owner's verbs of the command line.

What this does not stop: an agent that sets out to run a program of its own on the same machine, as the same user, can
read the key. The signature and the history make tampering show; they are not a wall.

## Store

| File | Holds |
|---|---|
| `$ATLAS_HOME/learn/<project>/rules.json` | Failures, rules, their counts with and without, the history of each move |
| `$ATLAS_HOME/learn/<project>/sessions/` | Which rules each session started with |
| `$ATLAS_HOME/learn/ways.json` | How often each way of writing a rule was kept or dropped |
| `$ATLAS_HOME/learn/key` | The signing key, mode 0600 |

A text that looks like a secret, and a workspace name, is not written to the store.

## Steering it

On Pi: `/atlas-learn`, `ctrl+alt+l`, or a click on the rules in the footer. Elsewhere, in your own terminal:

```bash
python3 plugins/atlas/scripts/atlas_learn.py --root . status
python3 plugins/atlas/scripts/atlas_learn.py --root . keep|pause|drop|resume|undo <id>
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
