# Phase 1 - graph and docs baseline (full text)

The orchestrator first discovers the codebase roots dynamically - a discovery pass (an
`atlas:explorer` over the tree, plus graphify's `detect()` when graphify is available, for a minimal-context read of where
the real packages are), not a static or config-supplied list. A single-package repo resolves to
one root; this monorepo resolves to one root per MCP server / node lib / plugin. If the `graphify`
skill is available in this session, the orchestrator runs it **scoped per discovered root** (with
`GRAPHIFY_NONINTERACTIVE=1` set so a root that still trips the size gate auto-scopes instead of
blocking), writing a `graphify-out/` under each root. If it is not available, the orchestrator
builds the hot-spot list without it from git churn
(`git log --since=180.days --format= --name-only -- <root> | sort | uniq -c | sort -rn | head -40`,
run once per discovered root), file size, and fan-in. N = 20 hot spots per root (fewer if the root
is small); size = `wc -l` on each candidate file; rank by churn count, then fan-in, then size.
Fan-in: use lean-ctx `ctx_callgraph` call edges into the top churn files (native LSP find-references
where a language server is wired, for symbol-level fan-in); fallow `get_hot_paths` stays JS/TS only (when the
fallow MCP is present). Record the top-N as
file:line in graph-summary.md, and runs `build_hub.py` with no graph.json (node_id null,
file-granular hub). A missing graphify does not stop the audit; this fallback replaces it. It merges each root's hot-spot nodes into a single top-N list and reads docs/ for
the intended-behavior baseline. This phase completes before any dimension fans out. The orchestrator
records the merged top-N hot spot nodes (file:line) and the docs baseline to disk before dispatching
Phase 2.
