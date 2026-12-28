# One main loop instead of a subagent team (Atlas 19.0.0, 2026-12-25)

Owner's request, 2026-12-24: make Atlas's subagent behavior work the way the video "Why I'm switching to a single agent
loop" (@DIYSmartCode) describes. The video covers Claude's article "Building agents: When to fold subagents into your main
agent loop". Its method: write an end-to-end test set, record the baseline, fold one subagent at a time into the main
loop, run the tests again, and keep a subagent where folding makes the result worse.

## Verdict per agent

Ten cases with hidden checks, two runs of each arm: 44 scored results from 64 agent runs, every one on the real model
Claude Opus 5.6.
`Folded`: the main agent does that role's work and may load its method. `Own agent`: that role is a separate subagent.
Both columns are run 1 / run 2.

| Agent | Case | Score, folded | Score, own agent | Tokens, folded | Tokens, own agent | Seconds, folded | Seconds, own agent | Verdict |
|---|---|---|---|---|---|---|---|---|
| explorer | fix a bug, verifier after | 9/9, 9/9 | 9/9, 9/9 | 34,845 / 37,151 | 34,867 / 36,961 | 46.8 / 42.8 | 48.7 / 52.7 | folded, no saving on a small repo |
| implementer | build a module | 14/14, 14/14 | 14/14, 14/14 | 18,825 / 18,251 | 20,285 / 22,565 | 43.2 / 50.9 | 59.1 / 61.1 | folded |
| planner | layered feature | 13/13, 13/13 | 13/13, 13/13 | 20,202 / 18,523 | 44,038 / 40,283 | 49.0 / 47.0 | 97.5 / 97.5 | folded |
| runner | numbered steps | 7/7, 7/7 | 7/7, 7/7 | 14,317 / 12,094 | 16,352 / 16,657 | 13.7 / 13.0 | 20.3 / 17.5 | folded |
| test-engineer | tests against seeded bugs | 13/14, 13/14 | 13/14, 13/14 | 16,056 / 16,956 | 23,226 / 22,406 | 48.5 / 54.9 | 72.3 / 68.4 | folded, both miss the same bug |
| db-prober | read-only database questions | 7/7, 7/7 | 7/7, 7/7 | 16,737 / 17,258 | 21,380 / 23,033 | 21.4 / 21.0 | 33.4 / 31.6 | folded |
| docs-auditor | find docs drift | 16/16, 16/16 | 16/16, 16/16 | 14,761 / 14,347 | 18,136 / 17,407 | 16.6 / 17.5 | 30.9 / 30.7 | folded |
| docs-curator | update docs | 9/9, 9/9 | 9/9, 9/9 | 15,246 / 15,394 | 16,685 / 16,632 | 14.9 / 14.8 | 18.8 / 18.6 | folded |
| completeness-critic | find what was missed | 10/10, 10/10 | 10/10, 10/10 | 14,897 / 14,228 | 18,700 / 19,653 | 19.3 / 17.5 | 27.1 / 30.1 | folded, still callable with `WHY: check` |
| verifier | judge claims, some false | 8/8, 8/8 | 8/8, 8/8 | 15,105 / 13,723 | 16,089 / 18,061 | 19.6 / 21.4 | 29.8 / 28.6 | kept, by contract and not by score |
| ui-runtime-tester | not run | | | | | | | kept, not measured: no browser in the container |

The verifier tied, so the score alone would fold it. It stays separate because the operating contract is that an agent that
did not write the work judges it, and the phase gate goes from verify to docs only on a verifier's finding.

## Whole flow, before and after

The same two tasks through the seats of Atlas 18.12.0 (`team`) and through the new default (main agent, then one verifier).

| Task | Flow | Score | Agents | Tokens | Tool calls | Seconds |
|---|---|---|---|---|---|---|
| fix | 18.12.0 team | 9/9, 9/9 | 4 | 83,548 / 83,257 | 22 / 21 | 222.8 / 217.3 |
| fix | one loop | 9/9, 9/9 | 2 | 34,845 / 37,151 | 10 / 10 | 46.8 / 42.8 |
| build | 18.12.0 team | 14/14, 14/14 | 4 | 85,140 / 91,053 | 18 / 22 | 107.2 / 145.7 |
| build | one loop | 14/14, 14/14 | 2 | 41,690 / 43,334 | 8 / 10 | 89.4 / 103.1 |

Averages: 57% fewer tokens and 80% less time on the fix, 52% fewer tokens and 24% less time on the build.

## What the hooks do now

A replay of the same tool calls through the real hook commands, no model involved
(`tools/atlas-lab/scripts/loop_replay_bench.py --ref dad0a61`):

| Task | Version | Lead calls | Refused | Files finished by the lead | Hook text in the conversation |
|---|---|---|---|---|---|
| one-line fix, 1 file | 18.12.0 | 9 | 0 | 1 of 1 | 646 bytes |
| one-line fix, 1 file | 19.0.0 | 9 | 0 | 1 of 1 | 638 bytes |
| change across 5 files | 18.12.0 | 37 | 15 | 0 of 5 | 5,335 bytes |
| change across 5 files | 19.0.0 | 37 | 0 | 5 of 5 | 905 bytes |
| change across 5 files | 19.0.0, `ATLAS_MODE=team` | 37 | 15 | 0 of 5 | 5,223 bytes |

In 18.12.0 the lead was meant to hand that change to a team, so "refused" is that design working, not a fault.

The checks on finished work are the same in both modes: no code edit before a failing test is on record, a verifier
finding before `done`, a changelog entry, closed todos. The replay's 37-call session passes all of them, with one verifier.

## What an independent reviewer found

A separate agent got the diff and five claims to refute, with the hooks to run. It reported seven defects worth fixing;
all are fixed with tests. The two that mattered most:

- **A second task in a session skipped the checks.** The phase record stayed at `done`, so new code needed no failing
  test and no verifier. The hole was there in 18.12.0, hidden because the lead was not allowed to edit. Now the first code
  change after the owner's next message starts the record again.
- **A refused subagent call counted as a check.** The Stop gate read the call from the transcript without looking at its
  result.

The others were hook and skill texts that asked for something another hook refuses. It could not refute that the lead
meets no refusal except a missing-evidence one, or that `ATLAS_MODE=team` decides like 18.12.0: about 800 paired
decisions were equal. Some message texts in team mode did change.

## Why the teams stay

The article keeps subagents for work that runs in parallel, work that floods the context, and checks. Atlas's own numbers
say the same for parallel work: on 16 independent modules a crew took 26% of the time and 36% of the tokens of one prompt
(17.20.0, n=3, [2026-11-14_atlas-17.20.0-expert-audit.md](../2026-11-14_atlas-17.20.0-expert-audit.md)). So `WHY: parallel` starts a tmux team, crews are unchanged, and `ATLAS_MODE=team` restores the 18.x rules.

## Where the video pulls against Atlas's core

1. **Work leaves the main window.** Atlas was built to move context use into tmux sessions. One loop puts the reading and
   the edits back into the conversation. On these small tasks that is cheaper in total, but the conversation itself grows
   faster. A long session reaches its limit sooner. Atlas answers with one note at 120,000 tokens and with
   `WHY: context`; whether 120,000 is the right number is a choice, not a measurement.
2. **Agents check each other.** Taken literally, the tests would fold the verifier too. It stays.
3. **A second opinion on "what did we miss".** The completeness critic now runs in the same context that did the work. It
   found every planted gap in both arms here, but the planted gaps were visible in the files. Ask for `WHY: check` when
   the stakes are higher.

Decision models are unchanged: they still classify the prompt and size a team.

## Merged with 18.13.0 (2026-12-27)

18.13.0 (the card, the board, `/atlas-loop`) reached main first, so 19.0.0 was merged onto it and tested again.

| Check | Result |
|---|---|
| Every Python and bun test file | pass; one crew test raced its own process kill once and now waits for it |
| Hook replay | the same as before the merge: 0 refusals and 5 of 5 files, against 15 and 0 of 5 on 18.12.0 |
| `/atlas-loop` in the real programs, scripted model | Pi 1.12.0, omp 19.8.14 and Claude Code 2.1.358: 12 of 12 cases each |
| Work, blocked and held scenes in the same programs | all reached |
| Pi rig | 134 of 142. Seven need billion-context and Falcon's library, which are not installed there. The eighth was a rig step that sent a verifier too early; it was corrected and checked against the hooks, not run again in Pi |

Two mismatches between the releases were fixed in the merge: a loop round given to a worker (`--agent`) now names the
reason the dispatch hook asks for, and the card uses the gate's new name for condition (m).

## Limits

- Small tasks, two runs per arm. Eight of ten cases score full marks in every arm, so these runs can show that folding
  does no harm on small work. They cannot show that it is better on hard work.
- Every seat ran on one model. In 18.12.0 the seats run on Sonnet and Haiku, which cost less per token than the lead, so
  the token saving is not the same as a money saving.
- Tokens are each agent's final context above what an empty agent already holds (142,202), added up. The harness did not
  report model requests, so tool calls stand in for them.
- The real-model runs used the agents' instructions without the Atlas hooks. The hook side was tested by replay. A signed-in
  Claude Code with Atlas loaded was not available.
- omp and Pi were tested with their real adapters on the real hooks and no model (`omp/loop-mode.test.ts`,
  `pi/loop-mode.test.ts`). The programs themselves ran only on the
  merged tree, with a scripted model (table above).
- The implementer row compares the main agent alone with one implementer alone. With the verifier call that follows, the
  loop used 41,690 / 43,334 tokens (table above).

## Files

- `real-model-runs.json`: the 44 scored results. Cases and checks: `tools/atlas-lab/scripts/loop_fold_cases.py`, folders,
  briefs and scoring: `loop_fold_bench.py`.
- `hook-replay.json`: the replay rows.
