# Run quality loop (Atlas 17.49.0)

Source: `plugins/atlas/scripts/atlas_quality.py`. Wired in
`plugins/atlas/hooks/completion_gate_core.py` (Stop) and
`plugins/atlas/hooks/prompt_optimizer_core.py` (UserPromptSubmit). Contract rule
`t` in `plugins/atlas/contracts/operating-contract.json`.

## Why it exists

Atlas already had two feedback loops:

- 17.44.0 crew lesson loop: a crew worker's failing test ids become lessons for
  the next crew wave.
- 17.47.0 contract guardrail loop: the gate letters the Stop gate blocked on
  become reminders for the lead's next prompt.

Both measure process. Neither measured the lead's own output: whether the
tests a run ended on passed, how many red runs it took to get there, whether it
changed code and ran no test, how long it took, or whether it left the project
with fewer passing tests than before. `atlas-doctor` mines `atlas.db` offline
and records process metrics only. Nothing fed a measured outcome back into the
next prompt of the same project.

## What it does

The loop is deterministic: hooks, a JSON store and a contract rule. No model
call, no prompt-only nagging.

| Step | Where | What |
|---|---|---|
| measure | Stop, every fire | Reads the main thread's Bash calls since the prompt started from the transcript, keeps the test runners the gate already re-runs (`hooks/gate_rerun.py` allowlist), parses their summaries (pytest, unittest, jest, vitest, go, cargo) and upserts one row per prompt. |
| ratchet | Stop, pass path | The accepted baseline per test command only rises. A Stop whose final run of a baselined command passes fewer tests is blocked with rule `t`. |
| feed | UserPromptSubmit | The next prompt gets at most 600 characters of facts from recent rows. A clean history adds 0 bytes. |
| show | Stop that accepts | One terminal line: score, change vs the last run, best, tests, red runs, gate blocks, wall time. The status line shows `quality N (+d)`. |

## Store

`<root>/.atlas/memory/quality.json` (project memory, survives sessions):

- `runs[]` (last 200): `sid`, `prompt`, `started`, `ended`, `secs`, `runs`,
  `red_before`, `final_red`, `passed`, `failed`, `failing[]`, `code[]`,
  `blocks`, `letters[]`, `ratchet`, `score`.
- `baseline{command: {passed, at}}`: the accepted passing count per normalized
  test command (trailers like `| tail -3` and extra whitespace stripped).
- `tests{test_id: {fails, runs[], text, last}}`: failure history per test id,
  counted once per prompt.

Per-session scratch: `.atlas/.run/quality-<hash>.json` (prompt start time,
prompt number, blocks and letters seen this prompt).

## Score

Start at 100 and subtract:

| Fault | Penalty |
|---|---|
| code changed and no test ran | 40 |
| final test run red | 40 |
| each earlier red run | 10, at most 30 |
| each gate block this prompt | 10, at most 30 |
| ratchet fired | 30 |

A prompt that changed no code and ran no test is a chat row: recorded, never
scored, never fed. Docs and `.atlas/` edits do not count as code.

## Baseline rules

- Raised only by an accepted Stop whose final run is green and passes at least
  as many tests as the current baseline.
- Never raised by a red run, a blocked Stop, or a loop-capped accept of a drop.
- `python3 plugins/atlas/scripts/atlas_quality.py rebaseline --root .
  [--command "..."]` lowers it when a drop is intended (tests deleted on
  purpose).

## Feed

The context block is headed `## Atlas quality: measured in this project's
recent runs` and carries, in order, only what applies:

1. Up to 3 tests that failed in the last 5 scored runs, each with its first
   error line.
2. "last run changed code (...) and ran no tests. This project's test command:
   `cmd`" when the last scored run left code untested.
3. "last run ended with `cmd` red" when it ended red.
4. The baseline line the gate enforces, only when one of the above is present.

## Switch

`ATLAS_QUALITY=off` (also `0`, `false`, `no`) disables measuring, the ratchet,
the feed and the terminal line.

## Commands

```
python3 plugins/atlas/scripts/atlas_quality.py report --root .
python3 plugins/atlas/scripts/atlas_quality.py json --root .
python3 plugins/atlas/scripts/atlas_quality.py rebaseline --root . [--command "pytest -q"]
```

## Judged against the Atlas tenets

- Operating contract: the ratchet is contract rule `t`, enforced by the Stop
  gate like every other letter, with the same loop cap and fix text.
- Adversarial checks: the score comes from the transcript's tool results, not
  from the model's claims, so a reply cannot raise it.
- tmux context offload: unchanged. The feed is capped at 600 characters and is
  empty on a clean history.
- Decision models: unchanged; no model call is added.
