# Phase 2 - MINE: details

Read at Phase 2 before triaging mined findings (the `--mine --json` command and the `--list-findings` command stay in `SKILL.md`).

The miner registry lives in `${CLAUDE_PLUGIN_ROOT}/scripts/atlas_doctor.py`'s `MINERS` dict - one
function per miner, each reading facets + friction_events + metrics +
tool_calls (or, for a couple of static-code miners, the plugin's own source).
That dict is the extension point: to add a new class of defect detection,
write a `mine_*(conn, root)` function returning `_finding(...)` dicts and
register it there. Nothing else needs to change - `mine()` fingerprints,
upserts, and dedupes generically for every registry entry.

`tool_error_rate_high:*` findings count only calls that actually ran and failed:
calls an atlas gate blocked (`tool_calls.denied=1` - the lean-ctx Grep/Glob
redirect, recall gate, `DENY - ...` dispatch/edit denials) are excluded from both
the error count and the call total, and are reported separately as `denied` in
the evidence. The finding's detail and `evidence.top_errors` carry the most
frequent `tool_calls.error_snippet` texts (first 500 chars of the failed
result), so triage starts from the actual failure, not a bare rate. Rows
ingested before `error_snippet` existed have no text; an empty `top_errors`
means "no text captured", not "no errors".

`friction_events` rows with category `gate_block` carry
`conditions: <letters> (<names>)` - e.g. `conditions: c,d,e (CHANGELOG missing,
ROADMAP missing, README missing)` - so a block names the rule that fired.

