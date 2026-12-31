# Agent map: the Pi surface

What the improvement loop works on: `pi/` (the Pi adapter) and what it loads. Written 2026-12-23,
updated the same day for branch `atlas/pi-ui`. User documentation: `pi/README.md`.

## Entry points

| Entry | Role |
|---|---|
| `package.json` key `pi` | What Pi loads: `pi/index.ts` and the skills of atlas, armada and programmer |
| `pi/index.ts` | Registers every part in a fixed order. Truncation comes before the hooks, routing after them, UI last |
| `pi/durable-worker.mjs` | Separate process that restarts an agent or tmux seat after a crash |

`optional()` in `pi/index.ts` guards truncation, the contract check and the UI: one that fails to load switches off only
itself. The other parts are not guarded.

## UI layer

| File | Surface |
|---|---|
| `pi/ui.ts` | Loads the UI mods, including those shared with omp in `plugins/atlas/omp/` |
| `pi/live.ts` | One 1500 ms poller that the UI modules read from |
| `pi/board.ts`, `pi/panel.ts` | The card above the editor; the board on `/atlas` and `ctrl+alt+a` |
| `pi/footer.ts`, `pi/statusline.ts` | The only footer: the bar, and the statusline under it; the Atlas status entry it reads |
| `pi/line.ts`, `pi/line-config.ts`, `pi/line-facts.ts`, `pi/spend.ts` | The statusline: its items and layout, the saved choice, the facts, and what was billed |
| `pi/settings.ts`, `pi/settings-pages.ts` | `/atlas-settings` |
| `pi/bratty.ts`, `pi/themes.ts` | Bratty's config; themes for Bratty and Pi |
| `pi/ask.ts` | `atlas_ask`, the question dialog |
| `pi/loop.ts` | `/atlas-loop` |
| `pi/kit.ts`, `pi/frame.ts` | Shared colours, clickable rows, the live board and the overlay box |
| `pi/deck.ts`, `pi/prompt.ts` | Command deck; the prompt box that opens it on `/` |
| `pi/home.ts`, `pi/repo.ts` | Start header and `/home` |
| `pi/optimize.ts` | `Optimize` in that footer: the model in use rewrites the prompt |
| `pi/proof.ts`, `pi/moves.ts` | Proof and ask tracking; the move bar |
| `pi/agents-screen.ts`, `pi/autocomplete.ts` | `/atlas-agents`; completion with `%` |
| `pi/steps.ts`, `pi/tools.ts` | Tool calls between two replies as one line of pills; the words and result of one call |
| `pi/cards.ts` | Cards for Stop refusals, `atlas_agent` and `atlas_team` |
| `pi/working.ts`, `pi/header.ts` | Working row and title; painted reply header |

## Tools, commands and events

- Tools: `atlas_agent` (`pi/agents.ts`), `atlas_ask` (`pi/ask.ts`), `todo_write` (`pi/style.ts`), `atlas_team` (registered through `pi/ui.ts`).
- Commands: `/armada-config` (`pi/connect.ts`), `/atlas` (`pi/board.ts`), `/atlas-settings` (`pi/settings.ts`), `/atlas-loop` (`pi/loop.ts`), `/deck`, `/home`, `/proof`, `/moves`, `/atlas-agents` (their files above), `/atlas-core` and `/atlas-tui` (through `pi/ui.ts`).
- Shell guards: `pi/window-guard.ts` (commands that open a window) and `pi/push-doctor.ts` (why a push failed).
- MCP servers: `pi/connectors.ts` calls `pi.registerMcpServer` for each armada connector that is on.
- Hook bridge: `pi/hooks.ts` runs the same Python hooks Claude Code runs, on Pi's session, input, tool, turn, settle and compaction events.
- Prompt and context: `pi/style.ts`, `pi/contract.ts`, `pi/context.ts` (billion-context), `pi/truncate.ts`, `pi/routing.ts`.
- Workers run with `ATLAS_PI_WORKER=1`, which turns off the UI, the style, `atlas_agent` and `todo_write`.

## Commands

| Purpose | Command |
|---|---|
| Pi unit tests | `bun test --timeout 20000 ./pi` |
| Pi in a real terminal (detached tmux, scripted model) | `bash scripts/pi_tui_smoke.sh` |
| Fast gate for the whole repo | `bash scripts/gate.sh push </dev/null` |
| Everything, before a release | `bash scripts/gate.sh full </dev/null` |

- Typecheck: the gate step `tsc-pi` checks `pi/` against the installed Pi. No linter is configured at the repo root.
- Build: none. Pi loads the TypeScript directly.

## Related docs

`AGENTS.md` and `CLAUDE.md` (scope rules), `CONTRIBUTING.md` (gate), `docs/architecture/atlas-harness-parity.md`,
`docs/architecture/quality-loop.md`, `docs/audits/2026-12-23_pi-parity.md`. Product roadmap: `docs/ROADMAP.md`.
Loop state: `docs/architecture/backlog.md`, `docs/architecture/journal.md`, `docs/architecture/learnings.md`.
