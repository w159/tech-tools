# Learnings: the Pi surface

Durable facts for the improvement loop. Each names its proof. Lessons for the whole repo go in `docs/lessons/`.

## Code

- UI modules draw only in Pi's TUI mode and stay off in workers.
- UI modules read `pi/live.ts`. Do not add a second poller.
- Pi resolves packages before `~/.pi/agent/extensions`, and the last footer set wins, so a personal `statusline.ts` there
  replaces the Atlas footer. Load only one of them (`package-manager.js:762,780`, `interactive-mode.js:2149-2158`).
- Mouse input reaches components only in Pi's fullscreen mode (Pi `docs/tui.md`), so every action needs a key too.
- Pi's autocomplete hook is `ctx.ui.addAutocompleteProvider((current) => ({...}))` (Pi `docs/extensions.md:3046`).

## Testing

- `homedir()` in Bun ignores a `HOME` changed at run time. A test that must not touch the real profile sets
  `PI_CODING_AGENT_DIR` too; `pi/ui.test.ts` once overwrote the real limits file.
- Bun tests cannot always resolve `@earendil-works/pi-tui`. Load it late, as `pi/footer.ts` does.
- Run extension probes from the lead with `ATLAS_PI_WORKER` unset, or the Atlas lead tools do not register.
- `ATLAS_PI_AGENT_TIMEOUT_S` must be a positive number: 0 means the default, a negative value stops the agent at once
  (`pi/agents.ts:69`).

## Repo

- Other sessions work in this checkout. Commit only your own paths, and check `git status` and `git worktree list` first.
- The fallback Python and the gate hooks are described in `scripts/gate.sh`; hooks are on through `.githooks`.
- Self-improvement: the SessionEnd hook credits lesson trials (`plugins/atlas/hooks/ingest_session.py:205`), and Pi fires
  it on `session_shutdown` (`pi/hooks.ts:311`). The ledger still showed 0 runs on all 8 lessons on 2026-12-23. Cause not
  known: see P-09 in `docs/architecture/backlog.md`.

## Packages

- `pi-mcp-adapter` installed the default way replaces Pi's built-in `/mcp` and stops built-in MCP loading.
- `@howaboua/pi-codex-conversion` turns on for every model by default, Claude included, and blocks top-level Atlas tools.
  It needs `scope.mode` set to `selected`.
- `pi-background-tasks` starts delegated agents with `--no-extensions`, so Atlas gates do not apply to them.
- `pi-sleep-agent` starts paid model runs by itself after idle turns, up to $0.50 each, unless configured.
- `pi-acp` is an editor adapter, not a Pi extension. Install it with npm, not `pi install`.
