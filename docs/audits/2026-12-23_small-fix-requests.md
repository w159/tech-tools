# Model requests on a small fix (2026-12-23)

Question: the same one-line fix took 16 model requests on Atlas 18.5.0 and 9 on 17.49.0. What are the extra ones, and which can go without weakening a check?

## Method, and what it cannot show

Real Claude Code 2.1.357 with a scripted stand-in for the model. No signed-in Claude was reachable in the container. The requests name `claude-opus-5-6`, but no real model answered any of them. So the numbers say how many requests the hooks force. They do not say how a real model reacts to the text. Input is the size of the request bodies. Output is the size of the scripted replies. Time is Claude Code plus hooks, with no model time in it.

One project (`calc.py` with `a - b` for `a + b`, one failing test, a CHANGELOG), one prompt ("fix the bug in calc.py so tests pass"), claude-mem stubbed, one tool call per request. Two scripts:

- Shortest path: the fewest requests the version accepts, known in advance. This is how the 16 and the 9 were measured on 2026-12-22.
- Follows refusals: search, read, failing test, edit, passing test, done. When a hook refuses something, it does what the refusal says and tries again. The script is the same for every version.

## Results

Three runs of each (the rows for this change are on the final code). Requests, refusals and output size were identical in all three; input varied by at most 3 bytes.

| Version | Script | Requests | of them verifier | Refusals | Input KB | Output bytes | Seconds, each run | Fixed |
|---|---|---|---|---|---|---|---|---|
| No Atlas | shortest | 5 | 0 | 0 | 267 | 484 | 1.6, 1.3, 1.4 | 3 of 3 |
| 17.49.0 | shortest | 9 | 0 | 0 | 770 | 1,394 | 5.3, 5.0, 5.5 | 3 of 3 |
| 18.8.0 | shortest | 16 | 3 | 0 | 1,262 | 4,351 | 7.0, 7.8, 7.5 | 3 of 3 |
| This change | shortest | 13 | 3 | 0 | 991 | 2,230 | 6.1, 5.9, 5.9 | 3 of 3 |
| 17.49.0 | follows refusals | 11 | 0 | 2 | 962 | 1,636 | 6.4, 6.7, 7.0 | 3 of 3 |
| 18.8.0 | follows refusals | 30 | 3 | 10 | 2,634 | 6,198 | 11.0, 11.2, 11.2 | 3 of 3 |
| This change | follows refusals | 15 | 3 | 2 | 1,180 | 2,489 | 6.8, 6.7, 6.6 | 3 of 3 |

Atlas 18.5.0 and 18.8.0 have the same shortest path; 18.7.0 did not close the gap.

Repeated on top of 18.8.1, which changed close-out and came out in between, three runs each, all fixed:

| Version | Script | Requests | Refusals | Input KB | Seconds, each run |
|---|---|---|---|---|---|
| 18.8.1 | shortest | 16 | 0 | 1,262 | 8.7, 7.2, 7.9 |
| 18.9.0 (this change) | shortest | 13 | 0 | 991 | 6.6, 6.6, 6.8 |
| 18.8.1 | follows refusals | 30 | 10 | 2,635 | 11.6, 11.2, 12.2 |
| 18.9.0 (this change) | follows refusals | 15 | 2 | 1,180 | 6.4, 7.5, 7.7 |

## Where the 18.8.0 requests came from

Shortest path, 16 against 9. 17.49.0 has no phase ledger.

| Extra requests | Cause | Now |
|---|---|---|
| 3 | `atlas_phase.py` calls: record theory, stages and check; record the validate reason; `advance` between phases | 1 (`record-plan`) |
| 4 | The independent `atlas:verifier`: one dispatch, three requests of its own | 4, kept |

The board call, which 17.49.0 also makes, went as well: the plan in the ledger is now shown on the board.

Following refusals, 30. Fourteen more than the shortest path:

| Requests | Cause | Now |
|---|---|---|
| 10 | Five times "artifact met: run atlas_phase.py advance": a refused edit or stop, the `advance` call, the retry. Nothing was missing. | 0 |
| 2 | The edit was refused once per phase, each time naming only the next missing artifact | 1 refusal names all of them |
| 1 | The verifier dispatch was refused because the board was empty, though the plan was already recorded | 0 |
| 1 | The stop was refused for the verifier, and again for the CHANGELOG entry | 1 refusal names both |

## What changed

- `scripts/atlas_phase.py` `settle` moves the ledger through every phase whose artifact exists. It uses the same test as `advance`. Hooks call it before a code edit, a seat spawn and a Stop.
- `record-plan` records the theory, stage map, check and validate reason in one call, with the same input checks. The reason still has to match the captured failure.
- A refusal lists every missing artifact, with runnable commands. The prompt hook names `record-plan` up front.
- `mirror_plan` puts a recorded plan on an empty board. Rows close on the ledger's evidence.

Nothing was removed from what a phase demands. At `docs`, which never had an artifact, a `done` header now goes straight to Stop rules a to w instead of asking for one more `advance` first.

Two defects found on the way, both in 18.8.0 and 18.8.1:

- `owner_choice` did nothing. `record-stages` stored the flag with the theory artifact and the validate gate read it from the validate artifact, so a design choice flagged for the owner never waited for the owner. It does now.
- After read-only dispatches, a refused edit told the lead to run `advance`, which closed the session as an audit and refused every later edit. The refusal now asks for the plan.

## Proof that the checks hold

- 2,000 random sessions (reads, plans, good and bad reasons, real, masked and unrelated test runs, edits, spawns, forged, lead-written and verifier findings, owner replies, waivers, tampering, stops) went through the real hook functions of 18.8.0 and of this change. In 18.8.0 the driver ran `advance` before every gated action, as a diligent lead would. Every fourth session had a random class and effort. No decision went from refused to allowed, out of 25,258. In 3 sessions 9 decisions went from allowed to refused: a high-effort dispatch came before the plan was validated, and the ledger now waits for the owner there. In 3 more, 8 refusals only name another reason. Repeated against 18.8.1, all 2,000 sessions ended the same way.
- The comparison notices a weakened gate. Six deliberate weakenings (skip the verifier, the reason match, the red run, the green run, the owner at high effort, the empty-board rule) each changed the outcome of 1 to 82 of 150 sessions.
- Live in Claude Code, each violation was refused: an edit with no plan, a reason that does not match, no green run, no verifier, a verified finding written by the lead, no CHANGELOG entry. All six were repeated on the 18.9.0 release and refused again.
- A review of the first version found three ways it could have let something through, now closed and tested: a reason regex that backtracks forever would have outlasted the hook, and an expired hook allows the call (the search now stops after 0.25 s and counts as no match); a claim with stray whitespace crashed the board copy; a header phase that is not on the class's path skipped rule x.
- `hooks/test_phase_settle.py` pins all of this, and that a planned small fix needs one bookkeeping call and meets no refusal.

## The verifier is what is left

13 against 9 is the verifier, exactly. The Stop gate re-runs the test itself, but a wrong fix that passes the test (`return 5`) gets past that and not past a verifier who looks. It stays.

## Measure it with a real model

On a signed-in machine, from this repo:

    git fetch --tags && python3 tools/atlas-lab/scripts/small_fix_bench.py --runs 3 --model claude-opus-5-6

It runs no Atlas, 17.49.0, 18.8.0 and the checked-out commit, in turn, without your plugins or settings, and prints one line per run. The script was checked here against the stand-in only.
