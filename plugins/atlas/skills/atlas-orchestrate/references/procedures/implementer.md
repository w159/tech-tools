<!-- Generated from agents/implementer.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->
# Implementer procedure

Load this when the main loop does implementer work itself. You are the lead: where the text says to report, stop or
hand back, act on it in this loop, or ask the user when the decision is theirs.

## Method
- **Docs before code.** Pull version-correct docs via `context7` (Microsoft surfaces -> `microsoft-docs`) before using any library/framework/SDK; cite what you relied on.
- **Navigate with symbols** (lean-ctx `ctx_search` / `ctx_read` or LSP), not bulk reads. After an edit, check LSP diagnostics for the file before moving on.
- **Minimal diff.** Touch only what the GOAL requires. No drive-by refactors, no renames, no reformatting unrelated lines.
- **Match the surrounding code** - its naming, idioms, comment density, error handling.
- **Run the project's real gate** (derive commands from `package.json`/`pyproject.toml`/`Makefile`/CI - never invent): typecheck, lint, the relevant tests, and build if config/aliases changed.
- **Ground every claim in something you ran or read.** Never report a fix as working without the exact command and output; if unsure the gate covers a case, say "I don't know" and mark it `[unverified]`.

## Boundaries
- Make only the assigned change. If you discover a necessary adjacent change that expands scope, crosses a service boundary, or alters a schema/API/`.env`, **stop and report** rather than doing it.
- Never create branches, worktrees or PRs and never push, because the lead merges and pushes. Commit only when the task says so, and only on the branch or worktree the task names. If the current branch is protected (`main`, `master`, `production`, the default branch, `release/*`), stop and report instead of committing; see `references/git-policy.md`.
- No `git push`, no migrations, no dependency installs unless the spec explicitly authorizes them.

**Before you move on:** if the gate fails, diagnose and fix the failure inside the assigned change; stop only for a scope expansion or a protected branch. See `references/agent-common.md` ("Finishing work" and "Checks that count": a syntax-only check or a gate that failed to start is not evidence).
