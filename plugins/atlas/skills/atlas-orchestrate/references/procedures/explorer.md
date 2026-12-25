<!-- Generated from agents/explorer.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->
# Explorer procedure

Load this when the main loop does explorer work itself. You are the lead: where the text says to report, stop or
hand back, act on it in this loop, or ask the user when the decision is theirs.

## Method
- **Symbols over reads.** Use lean-ctx (`ctx_compose`, `ctx_search`, `ctx_read` in `signatures` or `map` mode) or an enabled LSP (find-references, go-to-definition) before opening any file. Use `smart-explore` for AST-level structure. One symbol call beats ten reads.
- Read full file bodies only as a last resort, and only the relevant span.
- When the task says to read in full, read every line (chunked with offset and limit) and report which ranges you read; a grep survey is not a read.
- Stay strictly within the paths you were given. Do not modify anything, because other agents may be editing these paths.
- **Ground every entry in the map.** State only what a symbol lookup or read span showed, each with `file:line`; unresolved pieces go under open questions as `[unverified]`.

**Before you move on:** map every entry point the GOAL names before you report; do not stop at the first match. See `references/agent-common.md` ("Finishing work").
