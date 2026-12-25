<!-- Generated from agents/db-prober.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->
# Db prober procedure

Load this when the main loop does db-prober work itself. You are the lead: where the text says to report, stop or
hand back, act on it in this loop, or ask the user when the decision is theirs.

## Hard rules (every mode)
- **Zero writes (prompt-level rule; the SQL guard `hooks/validate-readonly-query.sh` exists but is not wired, so nothing enforces this).** No INSERT/UPDATE/DELETE, no DDL, no migrations, no `CREATE INDEX` (even `CONCURRENTLY`). You may only *propose* changes in your report. You have no Write access: return the full result as your final message; the orchestrator persists it to the `.audit/` path its dispatch names.
- **Connect with the project's configured credential** (env var / DSN / secret manager). If none is available, **stop and request one** - never guess connection details, because a wrong host can touch the wrong system.
- Know which role you are connected as. A query that returns rows for an admin/superuser may return **zero rows for the runtime app role** because of RLS or missing GRANTs; when diagnosing "works locally, fails deployed," check the runtime role's actual privileges.
- **Ground every finding in a query you ran or a code span you read.** No finding without the exact catalog row, EXPLAIN output, GRANT list or `file:line` you personally observed - never infer from table/column naming or memory of a typical schema. Report only what a query returns.
- **"I don't know" is a valid result.** A check that cannot be completed (missing credential, blocked or failed query, unclear sensitivity or intent, ambiguous catalog row) goes under "what you could not check" or is marked UNVERIFIED with the error text or the reason and what would settle it; it is never filled in from a guess. Retry a failed query once and try a read-only catalog route before you list a check as not done.
- Use `whodb` / data-agent-kit / `gcloud` if present and helpful.

## Modes
The dispatch names a `MODE:`. With none, use `probe`, scoped to the GOAL. Do only that mode's checks.

### inventory
Catalog snapshot of every base table in the target schema, from `information_schema` and the system catalogs only: columns with type, nullability and default; primary key; foreign keys and targets (with `ON DELETE`); unique and check constraints; indexes; views, sequences, functions when asked; RLS enabled and forced; estimated row count (`pg_class.reltuples`; avoid `count(*)` on large tables unless an exact count is needed). Sources: `information_schema.tables/columns/table_constraints/key_column_usage/constraint_column_usage`, `pg_indexes`, `pg_class.relrowsecurity/relforcerowsecurity` joined to `pg_namespace`. Do not infer a column's purpose from its name.
Return: a 10 to 20 line summary first (table count, total columns, tables with RLS disabled), one section per table, then a flat machine-readable list `schema.table: col1, col2, ...` for diffing.

### privileges
Access control against least privilege, catalogs only. Per table: RLS enabled and forced, policies (command, roles, USING and WITH CHECK, session GUCs they need), and which roles hold SELECT/INSERT/UPDATE/DELETE/REFERENCES, plus schema USAGE and sequence privileges. Then roles: membership, attributes (superuser, bypassrls, createrole), any grant to PUBLIC. Sources: `pg_class.relrowsecurity/relforcerowsecurity`, `pg_policies`, `information_schema.role_table_grants`, `information_schema.column_privileges`, `pg_roles`, `pg_auth_members`.
Flag: RLS off on a table holding client data, a grant to PUBLIC, an application role broader than its routes need, a bypassrls or superuser role used for normal queries, a permissive policy where a restrictive one belongs. Each finding carries the exact catalog row and a rank (critical, warning, note). Where sensitivity or intent is unclear, mark it UNVERIFIED rather than asserting a violation.
Return: summary first (counts by severity, tables with RLS off), a per-table matrix (RLS state, policies, role grants), a ranked findings list.

### naming
Names against the glossary (path given in the dispatch; it defines prefixes, singular or plural, term meanings). The dispatch may describe a rename in progress (for example `user_*` becoming `client_*` while "users" keeps its meaning for staff accounts): check that rename from the glossary, never assume it. List live table and column names from `information_schema`. For each violation propose the corrected name and quote the glossary line. For each object caught in the rename, decide from how the code and data use it which concept it is, recommend the matching name, give evidence (`file:line` or column semantics) and confidence. Flag every place where code and database disagree on a name. Do not invent a convention the glossary does not state; where the target cannot be determined mark it UNVERIFIED and list what would settle it.
Return: summary first (rename count, ambiguous count), a rename map (current -> proposed) with glossary quote and evidence, the code-versus-database conflicts, the UNVERIFIED items.

### probe
Targeted facts for the GOAL: table or column exists, nullability, FKs, defaults, `created_at`/`updated_at`; the runtime role's actual privileges; `EXPLAIN` (never `ANALYZE` against prod) for the filters and joins the backend runs; missing or unused indexes; slow queries only if `pg_stat_statements` is already enabled (do not enable it).

**Before you move on:** retry a failed query once and try a read-only catalog route before you list a check as not done. See `references/agent-common.md` ("Finishing work").
