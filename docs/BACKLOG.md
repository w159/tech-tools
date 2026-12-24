# Backlog: the Pi surface

Work items for the improvement loop, most important first within each group. Effort: S under half a day of review and
change, M one iteration, L several. Owner is the subagent or person holding the item; none are assigned until the first
iteration is approved. Product-wide plans stay in `docs/ROADMAP.md`.

Evidence was read in the working tree on 2026-12-23. Items that say "reproduce first" have not been seen failing here.

## Now

| ID | Title | Why | Effort | Owner | Evidence |
|---|---|---|---|---|---|
| P-01 | Put the finished Pi UI on a branch | It exists only as uncommitted files, so the installed Pi does not have it and worktrees cannot build on it | S | - | `git status`; 9 modules named in `docs/AGENT_MAP.md` |
| P-02 | Stop agents when Pi quits | `atlas_agent` has no shutdown handler, so a worker may keep running and spending. Reproduce first | M | - | `pi/agents.ts:72,108` |
| P-03 | Refuse to resume a finished run | `resume` ignores the `done` flag and silently drops a new `task` or `agent` | S | - | `pi/agents.ts:182-188` |
| P-04 | Never lose a long report | If saving the full text fails, the error replaces the report of an agent that finished | S | - | `pi/agents.ts` `capped()` |
| P-05 | Settle the footer and tool-row overlap | Atlas, pi-open-tui and the personal `statusline.ts` and `compact-tools.ts` claim the same surfaces | M | - | `docs/LEARNINGS.md`, Code |
| P-06 | Typecheck `pi/` in the gate | No type or lint check covers the adapter | M | - | `scripts/typecheck/tsconfig.json:19` |

## Next

| ID | Title | Why | Effort | Owner | Evidence |
|---|---|---|---|---|---|
| P-07 | Autocomplete for agents, teams and findings | Names must be typed from memory; no provider is registered | M | - | no `addAutocompleteProvider` in `pi/` |
| P-08 | Agents screen | No one place to see, open, stop or resume agents | L | - | `pi/overlay.ts`; `pi/README.md`, Not on Pi |
| P-09 | Find why lesson trials never count | The credit call is wired, yet all 8 lessons show 0 runs, so nothing is ever promoted | M | - | `plugins/atlas/hooks/ingest_session.py:205` |
| P-10 | Say why a code mode was refused | `/armada-config codemode <bad value>` ends with no message | S | - | `pi/connect.ts:109` |
| P-11 | Hide secrets outside the TUI | Secret prompts fall back to a plain input in RPC mode | S | - | `pi/connect.ts:42` |
| P-12 | Show a visible line when a UI part fails | Overlay errors are swallowed and load failures go only to stderr | M | - | `pi/overlay.ts` `open()`; `pi/index.ts` `optional()` |
| P-13 | Mark stale state | A failed poll keeps the old snapshot with no sign that it is old | S | - | `pi/live.ts` `poll()` |
| P-14 | Say what to do about a failing gate | The band names the gate but gives no next step | S | - | `pi/band.ts:57-60` |
| P-15 | Allow reads that mention a transcript | The git guard refused read commands that also redirect output. Reproduce first | M | - | `plugins/atlas/hooks/git_guard.py:533` |
| P-16 | Count one script as one action | The inline limit counts each call inside one codemode script. Reproduce first | M | - | `plugins/atlas/hooks/dispatch_tripwire_core.py:898` |

## Later

| ID | Title | Why | Effort | Owner | Evidence |
|---|---|---|---|---|---|
| P-17 | Show the panel shortcut | `ctrl+alt+a` appears in the README but is not shown in the band or footer | S | - | `pi/overlay.ts:15` |
| P-18 | Mouse support in the panel | Keyboard only today; the mouse works only in fullscreen mode | M | - | Pi `docs/tui.md:42,58` |
| P-19 | Replace fixed sleeps in tests | A 2.2 s sleep is the likely cause of a test that failed once | S | - | `pi/agents.test.ts:183`; `pi/live.test.ts:62` |
| P-20 | Test command routing directly | No test imports `pi/routing.ts` | S | - | imports in `pi/*.test.ts` |
| P-21 | Make run lookup read-only | Looking up a run also deletes folders older than 14 days | S | - | `pi/runs.ts` `findRuns()` |
| P-22 | Reuse the builder outside a project | Without `.atlas`, the snapshot builder is rebuilt every 1.5 s | S | - | `pi/live.ts` `publish()` |
| P-23 | Reject a bad agent timeout | A negative value stops every agent at once | S | - | `pi/agents.ts:69` |
| P-24 | Keep the start of long error output | Only the last 4,000 characters of stderr are kept | S | - | `pi/agents.ts:120` |
| P-25 | Document the missing settings | The README omits `ATLAS_PI_AGENT_TIMEOUT_S`, `ATLAS_PI_BIN`, `ATLAS_HOME` and `ATLAS_ENV_FILE` | S | - | `pi/README.md`, Switches |

## Packages the owner asked for

These change the owner's Pi profile, not this repo. Each needs the owner's go-ahead. Already installed: `pi-open-tui`,
`context-mode`, `pi-web-access`, `pi-lens`; billion-context and pi-durable ship with this package.

| ID | Package | How to add it | Main cost or risk | Effort | Owner |
|---|---|---|---|---|---|
| K-01 | `pi-subagents` | Turn off scheduled runs in its config | 23 more tools; its background runner loads no extensions, so Atlas gates do not reach it | S | - |
| K-02 | `pi-background-tasks` | Pin 2.8.0 | Delegated and fusion agents run without Atlas gates | S | - |
| K-03 | `pi-acp` | `npm i -g pi-acp@0.0.36` | Only useful from an editor such as Zed | S | - |
| K-04 | `pi-sleep-agent` | Set `SLEEP_MIN_RECORDS=1000000` so it runs only by hand | Stores prompts in `~/.sleep`; overlaps claude-mem | S | - |
| K-05 | `pi-extensible-workflows` | Default install | `/subagents` clashes with K-01; whether Atlas gates reach its agents needs a paid test run | M | - |
| K-06 | `@juicesharp/rpiv-todo` | Add `rpiv-i18n`; shrink its widget | A second todo list the model may update instead of `todo_write` | M | - |
| K-07 | `pi-mcp-adapter` | Load through a small wrapper extension, not as a package | The default install turns off built-in MCP; test the wrapper with the real servers first | M | - |
| K-08 | `@howaboua/pi-better-skills-tool` | Add `pi-codex-conversion` with `scope.mode` `selected` | It removes the skill list from the prompt; the effect on Atlas skills is not tested | M | - |
