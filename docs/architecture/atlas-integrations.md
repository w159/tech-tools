# Atlas integrations

This page described `atlas_integrations.py` and the `/integrations`, `/deck` and `/open-file` dashboard surfaces, which were adapters for third-party terminal-multiplexer plugins and a viewer. They were removed on 2026-12-07 together with the multiplexer stack (see `docs/architecture/atlas-colony.md`).

## What replaces it

- Worker teams run on tmux through `atlas_mux.py` (fallback: `claude-bg`).
- The dashboard Colony view shows the board, channels and team rows.
- Atlas still never installs or configures third-party tools on its own.
