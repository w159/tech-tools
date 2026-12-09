The audit-wide Operating Contract (applied in SKILL.md) governs this mode; if it did not load, read `${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md` and apply it before proceeding.

Audit the database named in the arguments.

Read the arguments as four inputs:
- Repo path: the backend code that talks to the database.
- DB connection: how to reach the live database read-only (psql args, a connection string, or the env var that holds it).
- Glossary path (optional): a file mapping business terms to canonical code/db names.
- Naming-convention notes (optional): any naming transition to check, described by you (for example an old prefix that should become a new prefix). Do not assume any specific scheme; use only what you supply.

If the DB connection or repo path is missing or ambiguous, ask once for it, then proceed.

This is READ-ONLY. Nothing here may change the database or the code. The only outputs are a findings report and a remediation plan you review before anything changes.

ENFORCE READ-ONLY:
- Nothing in hooks.json wires the bundled guard `${CLAUDE_PLUGIN_ROOT}/hooks/validate-readonly-query.sh`. It is available to run manually (pipe a query to it) or to wire yourself as a PreToolUse(Bash) hook. What actually limits atlas:db-prober is its `disallowedTools` list (no Write, Edit, MultiEdit, NotebookEdit or ctx_patch, so it cannot change files) plus its prompt-level zero-writes rule; Bash stays available to it, so a write over psql is not blocked by tooling. The guard is a coarse denylist, NOT a "blocks any non-SELECT" guarantee. It matches a fixed set of SQL write/DDL/privilege structures: `DELETE FROM`, `INSERT INTO`, `REPLACE INTO`, `MERGE INTO`, `UPDATE <table> SET`, `TRUNCATE[ TABLE]`, `DROP|CREATE|ALTER` against `TABLE|DATABASE|SCHEMA|INDEX|VIEW|MATERIALIZED|SEQUENCE|TRIGGER|FUNCTION|ROLE|USER|EXTENSION|POLICY|PUBLICATION`, `GRANT|REVOKE ... ON`, and `COPY ... FROM|TO`; the `DROP|CREATE|ALTER` check also covers `OR REPLACE`, `TEMPORARY`, `UNLOGGED`, `GLOBAL|LOCAL` forms and `AGGREGATE`, and SQL comments are stripped before matching, so `UPDATE/**/t/**/SET` is caught. It also blocks state-changing statements outside that list: `ALTER SYSTEM|TYPE|SERVER|...`, `CREATE|DROP SUBSCRIPTION|FOREIGN|SERVER|EVENT|OPERATOR|TYPE|DOMAIN|...`, `DO` blocks, `SELECT ... INTO <name>`, `INTO OUTFILE|DUMPFILE`, `LOAD DATA`, `LOCK TABLE`, `COMMENT ON`, `SECURITY LABEL`, `REFRESH MATERIALIZED`, `IMPORT FOREIGN`, `ATTACH DATABASE`, `PRAGMA x =`, `VACUUM INTO`, `SET [SESSION|LOCAL] ROLE|AUTHORIZATION|GLOBAL|PERSIST|transaction_read_only`, `BEGIN|START|SET TRANSACTION ... READ WRITE`, and calls to `nextval(`, `setval(`, `set_config(`, `lo_import|export|create|unlink|...(`, `dblink*(` and the `pg_terminate_backend`, `pg_reload_conf`, `pg_file_write`, `pg_stat_reset*` family (matched as `name(`, so a column named `nextval_count` passes). It is still a denylist, not a "blocks any non-SELECT" guarantee. Enforce read-only at the database level (a read-only role or a replica) and treat the guard as defense-in-depth, not the boundary.
- Subagents query the catalog and read code. They never mutate data, because the audit must leave the database as it found it.
- Manual-only: the guard ships unwired (hooks.json does not load it); wiring it per-audit as above is the only enforcement path.

Dispatch four investigations IN PARALLEL, each in a fresh context, each given only the inputs it needs. These agents are read-only (no Write access): each returns its full report as its final message, led by a short structured summary, and the orchestrator persists that report verbatim to its file under `.audit/` so the main context stays lean:
1. Schema inventory (dispatch atlas:db-prober, `MODE: inventory`): a full catalog inventory of the live schema from information_schema and the catalog tables - tables, views, columns, types, constraints, indexes, sequences, functions.
2. Code-usage map (dispatch atlas:explorer): every database object the backend code references and exactly where, with file:line for each reference.
3. Privileges (dispatch atlas:db-prober, `MODE: privileges`): row-level-security policies, GRANTs, and roles measured against least privilege - who can read/write what, and where the runtime role has more than it needs.
4. Naming (dispatch atlas:db-prober, `MODE: naming`, with the glossary path and the naming-convention notes): object names checked against the glossary and the naming-convention notes you supplied; flag drift and mismatches.

GROUNDING: each subagent reports only what a tool result confirms - a catalog query result, or a file and line. Anything it cannot verify it labels UNVERIFIED. No finding may rest on a name alone or on training-data assumptions.

SYNTHESIS (main context, after all four return):
- Reconcile inventory against code usage. Objects no code references are dead CANDIDATES only - a migration, scheduled job, or external consumer may still use them - so mark them for confirmation, never for automatic deletion.
- Objects the code references but absent from the database are drift or bugs; rank these high.
- Fold in the privilege and naming findings.
- Produce one report ranked by severity: privilege and isolation gaps first, then missing or expected-but-absent objects, then nomenclature, then dead candidates. Each item carries its evidence and a specific recommendation.
- Build a remediation plan (rename map, grant changes, drop candidates) but do not execute it, because renames, grants, and drops are destructive and irreversible. Stop and hand the plan to the user for approval.

VERIFY:
- Run a fresh-context atlas:verifier pass that re-checks the consolidated findings against the live catalog and the code, and flags any claim it cannot reproduce.
- Confirm with a real catalog query result that no write was ever attempted (the guard is not wired, so it cannot have blocked one).

REPORT:
- Lead with the outcome: the count and severity breakdown of findings, and the one or two decisions you need from the user.
- The ranked findings, each with its evidence (catalog query result or file:line) and recommendation. Write object names out in full.
- The remediation plan, marked NOT EXECUTED, awaiting approval.
- The atlas:verifier verdict and any claims it could not reproduce.
- The `.audit/` file paths holding the full detail.

## Supporting files
- `references/db-audit-workflow.md` - the four parallel investigations, the
  atlas:db-prober modes (inventory, privileges, naming) and the explorer,
  grounding rules, and synthesis ranking order.
- `scripts/read-only-catalog-queries.sql` - SELECT-only catalog query
  templates the prober agents use (tables, columns, constraints, indexes, RLS
  policies, grants, roles, sequences, functions). The
  `${CLAUDE_PLUGIN_ROOT}/hooks/validate-readonly-query.sh` guard (manual use, not wired) is a coarse denylist that matches
  the SQL write/DDL/privilege structures listed under ENFORCE READ-ONLY. Since 17.29.0 it also blocks `CREATE OR REPLACE FUNCTION`, `CREATE
  TEMPORARY|UNLOGGED TABLE`, `CREATE AGGREGATE`, comment-split
  `UPDATE|DELETE|INSERT`, `SELECT ... INTO`, `nextval(`/`setval(`/`set_config(`,
  `LOCK TABLE` and the other state-changing statements listed under ENFORCE READ-ONLY. It is
  still NOT a "blocks any non-SELECT" guarantee, so pair it with a read-only
  DB role or replica.
