# Testing the Atlas panels

| Folder | Holds | Tested by |
| --- | --- | --- |
| `mod/ui/` | the shared core: what is known of a session, the card, the board, the words, the marks. Pure, for Claude Code, Pi and omp alike | `mod/ui/*.test.ts` (every state of `samples.ts` at every width and height) |
| `mod/host/` | Claude Code's part: its events, files, timers, drawing and commands | `mod/host/*.test.ts` on the in-memory host of `mod/test-host.ts` |
| `omp/panel.ts`, `omp/live*.ts` | omp's part, and what it shares with Pi | `omp/panel.test.ts`, `omp/live.test.ts` |
| `pi/` (repo root) | Pi's part | `pi/ui.test.ts`, `pi/header.test.ts` |
| `scripts/atlas_rounds.py`, `mod/ui/loop-driver.ts` | loops: what happens next, and carrying it out | `scripts/test_atlas_rounds.py`, `mod/ui/loop-driver.test.ts`, `omp/loops.test.ts` |

## Run

```sh
cd plugins/atlas && bun test mod omp   # the panels and the omp bridge
bun test ./pi                          # from the repo root
```

`bunfig.toml` preloads `mod/test-shim.ts`, which stands in for `claude-code` (`atom`, `read`, `update`) and
`claude-code/testing` (`describe`, `expect`, `test`). It is a shim, not the real kit: a test whose body takes the host
engine (`test(name, async ($, on) => ...)`) is skipped under bun. `mod/test-host.ts` is a Claude Code made of plain
objects: `lab()` registers the real mod on it, `l.prompt(...)`, `l.answer(...)` and `l.fire(event, e, next)` play the
host, `l.text()` reads the card and `l.press(tree, 'Details')` clicks.

```ts
import { expect, test } from 'claude-code/testing';
import { lab } from '../test-host';

test('the card says what is asked for', async () => {
  const l = await lab();
  await l.prompt('fix the rounding in cart.py');
  expect(await l.text()).toContain('Fix the rounding in cart.py');
});
```

## In the real programs

`tools/mods-lab/capture.py` runs Pi, omp and Claude Code in tmux with a scripted model and takes pictures of the same
scenes, clicks included; `tools/mods-lab/loops.py` runs a loop there through every way it can end. Use them for anything a person would see. See `tools/mods-lab/README.md`.

`python3 plugins/atlas/scripts/atlas_mod_gate.py --live` loads the mod in Claude Code's own test kit
(`claude plugin test` on a trimmed temp copy). It needs a Claude Code where mods are allowed. That kit forbids `node:` and
`bun:` imports, so the omp and colony tests stay on `bun test`.

## Local gate

`.github/workflows/tests.yml` holds only the `attribution` job. The suites run locally through `scripts/gate.sh`.
The git hooks run the fast set and finish in under 30 s: `scripts/gate.sh commit` (pre-commit) is scoped to the
staged files, `scripts/gate.sh push` (pre-push) runs every fast test, and both run independent steps
concurrently. A test file listed in `scripts/gate-slow.txt` (the one list of slow files, with the threshold and how
to re-measure it) is skipped by the hooks; a file not on the list is fast. `scripts/gate.sh full` runs everything,
slow list and the live mod gate included, one step after another; run it by hand before a
release. Enable the hooks with `git config core.hooksPath .githooks`.

| `full` step | Command |
| --- | --- |
| `versions` | `python scripts/check_versions.py` |
| `attribution` | `python3 scripts/check_attribution.py <range>` for each pushed ref range |
| `root-pytest` | `python -m pytest -q -p no:cacheprovider scripts plugins/armada/tests plugins/programmer/tests` |
| `telemetry-node` | in `telemetry/server`: `node --test` |
| `bun-omp-mod` | in `plugins/atlas`: `bun test omp mod` |
| `tsc-relative-imports` | `tsc --noEmit -p scripts/typecheck/tsconfig.json`, failing on any type error or unresolved import (see Typecheck) |
| `mcp-tsc` | `scripts/mcp_typecheck.sh`: `tsc --noEmit` in every `mcp_servers/*-mcp` that has `node_modules` |
| `bun-colony-scripts` | in `plugins/atlas`: `bun test ./colony ./scripts` |
| `leftover-pytest` | root `python -m pytest -q -p no:cacheprovider` with `--ignore` for the trees the other pytest steps cover |
| `atlas-py` | `python3 plugins/atlas/scripts/atlas_test.py run` |
| `mod-gate-live` | `python3 plugins/atlas/scripts/atlas_mod_gate.py --live --require-live` |

A step that cannot do its work on a machine reads `NOT RUN` with the reason, and the last line lists it as not checked.
`mod-gate-live` does this where Claude Code has mods turned off (cloud sessions, for example) and still fails the gate;
`mcp-tsc` does it when a connector has no `node_modules` and only warns.

`push` runs the Python files (`atlas-py-fast`, one pytest process
per file, 8 at a time) and the bun files (`bun-omp`, `bun-mod`, `bun-scripts-colony`) that are not on the slow list.

## Typecheck

```sh
cd plugins/atlas && bun run typecheck   # tsc --noEmit -p tsconfig.json
```

`tsconfig.json` and `mod/tsconfig.json` extend `.claude-plugin/types/tsconfig.json`, which Claude Code writes only from
an interactive `claude --plugin-dir` session and `.gitignore` excludes. Without it tsc also loses its compiler options,
so `bun run typecheck` on a fresh clone reports thousands of errors that are not in the code (5,205 at 18.8.0) and the
number grows with every new file.

The gate therefore does not use it. Its step runs, from the repo root:

```sh
bunx --package typescript@5 tsc --noEmit -p scripts/typecheck/tsconfig.json   # 0 errors expected
```

That config has its own compiler options and a stand-in for the `claude-code` types (`scripts/typecheck/host/`), so the
result is the same on every machine and any error fails the gate. The stand-in is written by hand from the calls the mod
makes. It checks method names, state slots and everything between the mod's own files; event fields and drawn elements
stay `any`, so only the host's own types and `claude plugin test` can check those. When the mod starts to use another
`$` method, look the name up in Claude Code's types and add it to `scripts/typecheck/host/claude-code.d.ts`.
