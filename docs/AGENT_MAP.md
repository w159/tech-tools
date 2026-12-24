# Agent map: the Pi surface

What the improvement loop works on: `pi/` (the Pi adapter) and what it loads. Written 2026-12-23 against the working
tree on `main` at `dad0a61b`, which holds uncommitted Pi UI work. User documentation: `pi/README.md`.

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
| `pi/band.ts` | Rows above the editor: state, phase rail, failing gates |
| `pi/footer.ts`, `pi/statusline.ts` | Footer and the Atlas status entry |
| `pi/overlay.ts` | `/atlas-panel` and `ctrl+alt+a` |
| `pi/cards.ts` | Cards for Stop refusals, `atlas_agent` and `atlas_team` |
| `pi/working.ts`, `pi/header.ts` | Working row and title; painted reply header |

## Tools, commands and events

- Tools: `atlas_agent` (`pi/agents.ts`), `todo_write` (`pi/style.ts`), `atlas_team` (registered through `pi/ui.ts`).
- Commands: `/armada-config` (`pi/connect.ts`), `/atlas-panel` (`pi/overlay.ts`), `/atlas-core` and `/atlas-tui` (through `pi/ui.ts`).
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

- Lint and typecheck: none covers `pi/`. The gate's TypeScript step includes only paths under `plugins/atlas`
  (`scripts/typecheck/tsconfig.json`), and there is no ESLint, Biome or Ruff config at the repo root.
- Build: none. Pi loads the TypeScript directly.

## Related docs

`AGENTS.md` and `CLAUDE.md` (scope rules), `CONTRIBUTING.md` (gate), `docs/architecture/atlas-harness-parity.md`,
`docs/architecture/quality-loop.md`, `docs/audits/2026-12-23_pi-parity.md`. Product roadmap: `docs/ROADMAP.md`.
Loop state: `docs/BACKLOG.md`, `docs/JOURNAL.md`, `docs/LEARNINGS.md`.
