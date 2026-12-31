# Agent operating rules for this repo

This file is the canonical AGENTS.md directive set for any AI agent (Claude Code, Codex, Cursor, Copilot, custom orchestrators) operating in this repository. It is loaded every session.

## 0. Repository identity: atlas and armada are products built here, not tools to run here (READ FIRST)

This repository is the **atlas marketplace** (`.claude-plugin/marketplace.json`). It publishes three Claude Code plugins whose source code lives in this tree:

- **atlas** - source at `plugins/atlas/` (a multi-agent coding architect: skills, agents, hooks, output styles, MCP config, scripts).
- **armada** - source at `plugins/armada/` (an organizational deployment layer for atlas: department agents and skills).
- **programmer** - source at `plugins/programmer/` (code review and audit based on The Pragmatic Programmer, with 4 skills, 7 agents and an 89-concept glossary).

When the user says "atlas" or "armada" in a prompt in this repository, they mean **the plugin as a software product you are developing** - its code, functionality, skills, agents, hooks, docs, and dependencies. Every request to "add", "fix", "change", "improve", "rename", or "remove" something in atlas or armada is a request to **edit the plugin source under `plugins/atlas/` or `plugins/armada/`** (and the shared dependencies that back them), then verify the change.

The user is not asking you to:

- install these plugins, add the marketplace, or run `/plugin` / `/plugins install`;
- set up, onboard, or configure an atlas or armada *deployment* inside this workspace;
- invoke `atlas-setup`, `/armada:armada`, or any atlas/armada skill *as the way to do the work* (e.g. do not run `/armada:armada` to "provision a department" as if this repo were a customer environment);
- treat this workspace as a live atlas installation to be operated.

Do the opposite: open the relevant files under `plugins/atlas/` or `plugins/armada/` and change the code.

### Runtime artifacts are not the product

atlas and armada may be *active in the harness* while you work here (output style, loaded skills, subagent registry). Dogfooding the product in this checkout is expected. That still does **not** make install-cache paths or nested runtime trees the product source.

Runtime / non-product paths (not edit targets for feature work unless the user explicitly asks):

- Repo-root `.atlas/` only (departments, evidence, nudge, self-improvement, `.run/` scratch)
- `.fallow/`, `.supermemory/`, `.taskmaster/`, `.scratch/`, `.agents/`
- **Never** create or use `plugins/**/.atlas/` - that is install-shaped contamination of product source

### `docs/` is project SSOT (hard rule)

- `docs/` is the single source of truth for this marketplace and its plugins.
- **Retain and update** documentation under `docs/`. Do not delete, hollow out, or gitignore docs content as "junk," "unused," or "cleanup."
- When behavior changes, prefer updating the relevant `docs/` pages (and plugin references under `plugins/*/references/` when those ship with the plugin).

### Do not edit the local Claude install or cache (hard rule)

This repository is **marketplace source code**, not a place to patch a live install.

**Do not create, modify, delete, rsync, cp, or "deploy into" any of:**

- `~/.claude/plugins/cache/**`
- `~/.claude/plugins/marketplaces/**` (except when the user explicitly asks you to change a separate checkout that is *not* this repo)
- `~/.claude/plugins/installed_plugins.json` or other Claude install metadata under `~/.claude/plugins/`

Also enforced for Claude Code via:

- `CLAUDE.md` (session hard gate)
- `.claude/rules/marketplace-source-only.md`
- `.claude/settings.json` permission denials on cache/marketplace paths

Consumer installs are refreshed by **shipping this repo** (commit/push + marketplace update / plugin reinstall). Hot-copying `plugins/atlas/` into the cache is a process defect.

Verify product behavior from **this tree** (`plugins/atlas/...`, tests under the repo). If the user needs a running install to pick up changes, tell them to update/reinstall from the marketplace source - do not mutate their cache yourself.

If a request seems to ask you to operate atlas here rather than change its code, stop and confirm scope before acting. The default interpretation is always: change the plugin source under `plugins/`.

A plain `pi update` updates Pi only, not this package. When you tell the owner how to get a change on Pi, give the
full command `pi update git:github.com/w159/tech-tools`, then restart Pi, and say whether the change is pushed yet.

### What "dependencies" covers

"atlas/armada or their dependencies" includes: the shared standard libraries under `plugins/` (`plugins/_standards/`, `plugins/_templates/`), and the vendor tooling the armada department agents call - the MCP servers (`mcp_servers/<svc>-mcp/`), their `.mcpb` archives, and the Node client libs (`mcp_node/node-<svc>/`). Changes to those propagate under the same rules as Section 1 and 2 below.

Full explanation, source maps, and worked correct-vs-incorrect examples: `docs/architecture/plugin-development-scope.md`.

## 1. Definition of "tools" in this repo

"Tools" is a load-bearing word here. It refers to **all of the following, together, as one product surface**:

- MCP servers (`mcp_servers/<svc>-mcp/`)
- Their bundled `.mcpb` archives
- The Node.js client libraries those servers depend on (`mcp_node/node-<svc>/`)
- Plugins (`plugins/<svc>-*/`) with their commands and skills
- Repository-level documentation: README.md, docs/, .env.template
- Test harness `test-mcp-tools.mjs`

When the user asks to "add", "improve", "fix", "rename", or "remove" anything described as a tool, the change **propagates across every one of those layers for the affected vendor**. Never edit just one file in isolation.

## 2. Propagation checklist (mandatory)

Before declaring a task done that touched any vendor's tooling, verify:

- [ ] `mcp_node/node-<svc>/src/...` updated (if the underlying API surface changed)
- [ ] `mcp_servers/<svc>-mcp/src/domains/*.ts` tool definition + handler updated
- [ ] `mcp_servers/<svc>-mcp/manifest.json` description / user_config updated where relevant
- [ ] `mcp_servers/<svc>-mcp/package.json` version bumped if user-visible surface changed
- [ ] `npm run build && npm run pack:mcpb` re-ran successfully; `.mcpb` artifact is fresh
- [ ] `plugins/<svc>-*/skills/.../SKILL.md` updated if any skill references the touched tool
- [ ] Bundled server output (`npm run bundle:atlas`) lands in `plugins/armada/mcp/<svc>/server.mjs` and the `plugins/armada/.mcp.json` entry matches
- [ ] `plugins/<svc>-*/plugin.json` kept current (mcp_servers list, description, keywords)
- [ ] `README.md` table rows and counts still accurate
- [ ] `.env.template` updated if env contract changed
- [ ] `test-mcp-tools.mjs` probes still target tools that exist
- [ ] Boot test (`node test-mcp-tools.mjs <svc>`) passes without tool-count regression

Any unchecked box on a vendor change is a partially-shipped feature - treat it as a bug.

## 3. Base URL is always optional

Every supported vendor publishes one or more stable default API base URLs in their developer documentation. The MCP servers in this repo **must hardcode those defaults**. Operators should not need to fill in a base URL for the common case. Override env vars exist only for staging/sovereign-cloud shards.

Specifically:

- `manifest.json` `user_config.<vendor>_base_url` -> `"required": false` + description naming the documented default
- Server runtime -> resolve env var; if empty, fall back to the hardcoded default; never throw on missing base URL
- `.env.template` -> leave the value blank with a comment naming the default

## 4. Quality bar for every tool

A tool that an agent might call must be:

- **Discoverable**: top-level description starts with a verb and states purpose + when-to-use. Argument descriptions name type, format, default.
- **Safe**: destructive or externally-visible actions prefixed with `DESTRUCTIVE:` or `VISIBLE-TO-OTHERS:`.
- **Robust**: missing or malformed credentials produce an actionable error message (which env var, which endpoint, which doc page), not a stack trace.
- **Self-aware**: every server exposes a `<vendor>_status` tool that runs without credentials and reports configuration state.
- **Idempotent where possible**: read tools never have side effects; write tools document their effects.

## 5. Validation expectation

When the user asks for a multi-step or wide-blast-radius change, use subagents when the task has parallel parts or needs an independent check; one verifier pass is enough for most changes, and add more only when the change carries high risk. Each verifier re-reads files, re-builds where appropriate, and assumes the prior agent over-claimed. A subagent costs a fresh context and its tokens, and it knows only what the brief says. Do the work in the main loop by default, and delegate when the work is separable, would fill this context, needs an independent check, or the owner asks for a subagent.

## 6. Memory / continuity

The `memory/` directory at the user's `~/.claude/projects/.../memory/` is for cross-session facts. This repo's own facts live here in `CLAUDE.md` and `AGENTS.md`. Both files are authoritative; keep them in sync.

<!-- atlas-tooling -->
## Tool Routing

Minimum tooling bar for this project, wired by atlas-setup. Do not read/grep
source or shell out for things these tools already do:

- **claude-mem** -- cross-session memory. Search it before re-discovering
  something a prior session already worked out.
- **context-mode** -- context-window protection for noisy output (build/test
  logs, large command output, web fetches). Route anything over ~20 lines
  through it instead of raw shell into context.
- **lean-ctx** -- the code-nav tool for this tree: `ctx_compose` to orient,
  `ctx_search` for definitions and references, `ctx_read` for shaped
  file/tree access, and its edit tools for code, prose, config and markdown.
  Native Read/Grep on source is a fallback only when lean-ctx is
  unreachable, never a first choice.
- **ponytail** -- simplicity discipline; keep changes minimal and avoid
  speculative abstraction.

Run `atlas-doctor` to check whether this project's tooling is actually
wired (`context-tooling` check) and whether it is doing its job (session
cache-hit ratio, per-tool error rate).
<!-- /atlas-tooling -->

## Session gates and completion gate

The atlas hook gates (recall gate, dispatch contract, advisor gate, completion gate) are summarized once, in [`CLAUDE.md`](CLAUDE.md) under "Atlas gates", with the detail in `plugins/atlas/skills/atlas-orchestrate/references/subagent-kit.md` and `references/laws-and-gates.md`. Each denial message names the exact fix. For the full completion-gate condition list and its off switches, read the docstring of `plugins/atlas/hooks/completion_gate_core.py`; for the scope matrix, run `python3 plugins/atlas/scripts/atlas_resolve.py implement medium`.

<!-- atlas:contract:begin -->
<!-- Generated by plugins/atlas/scripts/atlas_codex_contract.py --write. Do not edit by hand. -->
### Atlas operating contract (generated)

Codex loads Atlas skills and lifecycle hooks through the plugin; this block keeps the contract visible and is the fallback until those hooks are trusted.

- Open every reply with `**ATLAS** | <glyph> <phase> | <state>`. Phases: 🔍 research 💡 theory 🧪 test 📋 validate 🔧 implement ✅ verify 🏁 done ⛔ blocked.
- Evidence before done: do not say fixed, done, or working without running the verifying command and showing its output in the same message.
- Every subagent dispatch prompt carries: GOAL:, DELIVERABLE:, SUCCESS CRITERIA:, OUT OF SCOPE:, STOP CONDITIONS:, REPORT:.
- Tiers (agents/*.md frontmatter):

| role | model | effort | tier_allow |
|---|---|---|---|
| completeness-critic | sonnet | medium | [sonnet, opus] |
| db-prober | sonnet | medium | [haiku, sonnet, opus] |
| docs-auditor | haiku | low | [haiku, sonnet] |
| docs-curator | sonnet | low | [haiku, sonnet] |
| explorer | haiku | low | [haiku, sonnet] |
| implementer | sonnet | medium | [sonnet, opus] |
| planner | sonnet | high | [sonnet, opus] |
| runner | haiku | low | [haiku, sonnet] |
| test-engineer | sonnet | medium | [sonnet] |
| ui-runtime-tester | sonnet | low | [sonnet] |
| verifier | sonnet | medium | [sonnet, opus] |
<!-- atlas:contract:end -->
