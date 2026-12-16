# Hook friction consolidation plan

Status: plan (implementation not started). Roadmap item: "Hook friction consolidation".

## Method

Rank every `friction_events` category as one population with `atlas_db.friction_rank(conn)`
(grouped by category, heaviest total weight first). Counts below come from a read-only query of
the live `~/.atlas/atlas.db` on 2026-12-15 (2559 rows total).

## Ranking (live install, 2026-12-15)

| Rank | Category | Rows | Weight | Sessions |
|---|---|---|---|---|
| 1 | gate_block | 835 | 1882 | 305 |
| 2 | formatter_skipped:missing | 741 | 741 | 95 |
| 3 | assumption_admission | 323 | 646 | 202 |
| 4 | gate_block_loop | 87 | 352 | 55 |
| 5 | user_correction | 76 | 114 | 55 |
| 6 | dispatch_denied:spec | 95 | 95 | 57 |
| 7 | dispatch_denied:scope | 92 | 92 | 63 |
| 8 | dispatch_denied:toolkit | 78 | 78 | 49 |

## Decision per source

- gate_block / gate_block_loop: these are the completion gate working as designed. Fix at source
  only the loop variant (a block that repeats in one session): break the loop by naming the exact
  fix in the denial. Do not suppress the plain block row; it is the gate's audit trail.
- formatter_skipped:missing: second-largest source after 11.1.7 silenced one cause. Fix at source:
  record the row once per session per formatter, not per edit.
- assumption_admission: a behavior signal, not hook noise. Leave.
- dispatch_denied:*: each denial already names its fix. Leave; revisit if a category grows.
- Control-character tolerance in hook payload parsing (todo teca63cae): fix at source in the
  shared payload loader; same pass.

## Next step

Implementation: formatter row dedupe, gate_block_loop denial text, payload control-character
tolerance, each with a fail-first test.
