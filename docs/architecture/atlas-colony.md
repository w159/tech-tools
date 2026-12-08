# Atlas Colony

The colony was a set of worker agents that atlas spawned as live terminal panes through a vendored terminal multiplexer and its web UI, with a tailnet front for browser or phone access. That whole stack was removed from the plugin on 2026-12-07: the vendored multiplexer and web UI, the remote front, the pane transport in `atlas_mux`, the session-boot autostart, the related environment knobs, the mod `steer` intent, the dashboard fleet strip, the inspector and Launch agent.

## What replaces it

- **Teams run on tmux.** `atlas_mux.py spawn-team` starts a tmux team (fallback: `claude-bg`); use `wait --team T` and `reap --team T` to collect results.
- **Colony dashboard view.** The dashboard keeps a Colony view with the board, the channels and team rows. Send records a message on the board.
- **Rig seats.** `atlas_seats` still provides the seat roster, for the dashboard only.
- **Mod squad logic.** It moved to `mod/data/squad.ts`.

See `docs/architecture/atlas-channels.md`, `docs/architecture/atlas-workboard.md` and `docs/architecture/command-center-redesign.md` for the current surfaces.
