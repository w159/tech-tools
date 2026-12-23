# Atlas on Claude Opus 5.6

Anthropic's "Prompting Claude Opus 5.6" guide (https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6) says to keep prompts that work, change only what you see go wrong, and not to add its sample texts to Claude Code. So this work started from measurements of atlas since 2026-12-08, not from the guide's text. Reread the guide before changing atlas prompts for this model.

## What was measured and changed

| Finding | Number | Change |
|---|---|---|
| Lookups through lean-ctx counted as edits | The 6-op block hit 43 of 710 Opus 5.6 calls (6.1%), 0.5% on Opus 5.5. Most of that sample ran on 18.3.0. | `hooks/dispatch_tripwire_core.py` counts them toward the 12-read limit. Hidden writes still count toward 6. |
| Hook permission prompts held the lead | 27 holds over 2 minutes, 1314 minutes in all, worst 330 | No atlas hook returns "ask". `hooks/owner_answer.py` reads the owner's answer from the transcript. |
| A finished seat stayed open while a child held its output | Reproduced with stubs, up to the 30 minute budget; not found in real runs | `scripts/atlas_mux.py` stops reading 5 s after the final result. |
| The lead looked idle while waiting | `wait` was silent for up to 570 s | `wait` returns every 120 s and says what each seat is doing. |
| Rules contradicted each other | Small tasks, approval per wave, a denied question tool | One rule each, in `skills/atlas-orchestrate/references/laws-and-gates.md`. |
| The full gate ran its steps one by one | About 305 s | `scripts/gate.sh full` runs them at the same time. |

## Not changed, on purpose

- Agent `model:` and `effort:` values. The guide says to pick effort by testing several levels on your own tasks. No such test has been run.
- The 6-op and 12-read limits, the phase gate and the test ratchet.
- Hook speed. Hooks add about 0.1 s to a Bash call.

## Rules for future edits

- Change a prompt only for a behavior seen in a transcript or in `~/.atlas/atlas.db`, and record the number here.
- A hook must never return "ask": it holds the run until someone looks. Deny, and let the lead ask in its reply.
- A step that can take more than two minutes must show what it is doing.
