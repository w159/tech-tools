# armada

The organizational layer over `atlas`. Set up your org's branding once, activate
the departments you actually run, and every coding agent working in the repo
carries the org's identity, policies, and toolset.

Install alongside `atlas`. Single-project engineering work does not need it.

## Setup, in order

Four skills, each invocable on its own. Branding first, department second. A fifth, `armada-enterprise`, is optional enterprise mode (below).

| | Command | Writes | Does |
|---|---|---|---|
| 1 | `/armada:armada-brand` | `.atlas/org-config.yaml` | Org name, voice and tone, colors, commit style, doc template. Detects from the repo (package.json, README, tailwind config, git log) and asks at most one question about what it could not detect. |
| 2 | `/armada:armada-department <name>` | `.atlas/departments/<name>.yaml` | Activates one of the 11 departments and its agent. Run with no argument to list departments and their state. |
| 3 | `/armada:armada-connect <vendor>` | `.atlas/departments/<name>.yaml` | Vendor MCP connectors: what is live, what is missing credentials, the exact `/plugin config` keys to fix it. |
| - | `/armada:armada` | nothing | Read-only status scan: what is configured, what is missing, the single next command. |

| - | `/armada:armada-enterprise` | cloud and directory, after the admin's yes | Enterprise mode: deploy the org MCP gateway in Azure, map Entra groups to connector roles, review audit logs, connect Claude. |

`/armada:armada` never runs a setup interview. It scans and routes.

## Enterprise mode

`/armada:armada-enterprise` runs the connectors behind one organization gateway (`mcp_servers/mcp-gateway`). Users sign in with Microsoft and MFA, each tool call is checked against a role policy built from directory groups, and every call is audited. Azure first; the Google Cloud template in `enterprise/infra/gcp` is kept but not yet supported.

The skill asks the admin one question at a time, shows a dry run, and changes nothing until the admin says yes. Admin role needed: Cloud Application Administrator. Procedures: `skills/armada-enterprise/references/` (`setup.md`, `policy.md`, `audit.md`, `connect.md`). Infra, queries and the example policy: `enterprise/`.

## Code Mode

The connectors put hundreds of tools in front of the agent (about 400 tools and 478 KB of tool definitions, measured with 12 connectors). Code Mode replaces them with five: `search` returns a typed TypeScript SDK for the connectors, `execute` runs a short script against it in a QuickJS sandbox (no file system, network or timers) and returns only what the script returns. Write and destructive calls come back as a plan that runs only through `apply_writes`. Names, emails and phone numbers come back as placeholders. `save_script` and `approve_script` keep vetted scripts.

- Local (no Azure): add `ARMADA_CODEMODE=only` to `~/.config/atlas/atlas.env` and restart Claude Code. The `codemode` server starts only the connectors whose credentials are set. `add` keeps the normal connector tools as well; `off` is the default; `codemode_status` is always listed and says which connectors have credentials. Optional: `ARMADA_CODEMODE_CONNECTORS` (comma list), `ARMADA_CODEMODE_PII=off`, `ARMADA_CODEMODE_TIMEOUT_MS`, `ARMADA_CODEMODE_SCRIPTS_DIR`, `ARMADA_CODEMODE_AUDIT_FILE`. With `only`, turn off the duplicate per-connector servers in `/mcp` if you want the saving in full. In Pi, `/armada-config codemode` sets it and `only` leaves those servers out by itself.
- Enterprise: set `CODEMODE=only` on the gateway. Each SDK call is checked by the role policy and audited.

Measurements: `docs/audits/2026-12-16_armada-codemode.md`.

## The 11 departments

| Department | Covers | Agent | Connectors |
|---|---|---|---|
| it-operations | MSP IT ops: RMM, PSA, networking, backup | `armada-it-ops` | NinjaOne, ConnectWise, Auvik, Spanning |
| security | GRC, SIEM, EDR, awareness training | `armada-security` | Vanta, KnowBe4 |
| microsoft-365 | M365 administration and identity | `armada-m365` | CIPP |
| hr | HR and payroll operations | `armada-hr` | Paylocity |
| finance | Finance and revenue ops | `armada-finance` | PandaDoc, Pax8 |
| engineering | Software engineering, code review, incident response | `armada-engineering` | none |
| data | Data exploration, SQL, visualization, dashboards | `armada-data` | none |
| design | UX, accessibility, design systems | `armada-design` | none |
| product | Product management, roadmaps, research | `armada-product` | none |
| support | Customer support, ticket triage, KB | `armada-support` | none |
| productivity | Memory, tasks, search, PDF, brand voice | `armada-productivity` | none |

## How department content is used

Activating a department copies nothing into your project. The department's
skills and commands stay in the plugin tree at
`skills/armada/departments/<dept>/` and are the reference library its agent
reads on demand; `.atlas/departments/<dept>.yaml` is the activation record. One
copy of the content, so it cannot drift from the plugin.

Those department files are **not** slash commands in your project. To do
department work, invoke the agent: `Agent(subagent_type: "armada:armada-design")`,
or describe the task and let `references/role-routing.md` pick the agent.

## Credentials

Armada owns the 11 vendor connectors (`plugins/armada/.mcp.json`, servers under
`plugins/armada/mcp/`) and their `userConfig` keys. Set credentials through
`/plugin config` on armada. The connector loaders also fall back to values
saved under the atlas plugin, and `~/.config/atlas/atlas.env` still works.
Install atlas and armada together. MCP tools are named
`mcp__plugin_armada_<vendor>__*` (in Pi `mcp__<vendor>__*`). The per-vendor key list is in
`skills/armada/references/connector-provisioning.md`. Armada never accepts a
credential typed into chat and never writes one into `.atlas/`.

In Pi, `/armada-config` lists every connector and what it still needs. Pick one
to sign in, replace a rejected key or sign out: values are typed into a dialog
that shows dots for secrets, saved in `~/.config/atlas/atlas.env` (readable by
you only), and the connector restarts in the same session. Asana, ClickUp,
Fireflies and the PDF server stay off until you turn them on there; the first
three then sign in through `/mcp`. `/armada-config gateway <url>/mcp` adds your
organization's gateway.

## Connector network behavior

A connector tool call against an unreachable or hung vendor returns a
`NETWORK_ERROR` result instead of hanging: `cannot reach <host>: connection
refused` for a refused connection, `request to <host> timed out after Nms
(ETIMEDOUT)` for a vendor that accepts the connection and never answers. The
message names the host only, never the URL, query or credentials.

| Setting | Default | Meaning |
|---|---|---|
| `MCP_HTTP_TIMEOUT_MS` | `20000` | Timeout of each HTTP attempt, in milliseconds. Per attempt, not per tool call. `panos` and `sonicwall` keep their own 60 s timeout and ignore it. |

Network error codes, as shown in the message: `ECONNREFUSED`, `ENOTFOUND`,
`EAI_AGAIN`, `ECONNRESET`, `ETIMEDOUT`, `EHOSTUNREACH`, `ENETUNREACH`, a TLS certificate failure
(untrusted or invalid certificate), `BAD_PORT` (port blocked by fetch) and
`FETCH_FAILED` (any other network failure). Retries are bounded and apply only
to idempotent requests: 429, 5xx and `ECONNRESET`, with `Retry-After` honored
up to 10 s. A POST is never retried.

## Rebuilding the MCP bundles

The shipped connector bundles (`plugins/armada/mcp/<svc>/server.mjs`) are built
from `mcp_servers/<svc>-mcp` with a pinned toolchain (tsup 8.5.1, esbuild
0.28.2, Node 22) and are byte-reproducible. After changing a connector source,
rebuild from the repo root and commit the result:

```
node scripts/rebuild_armada_bundles.mjs
```

The script rewrites the bundles and `plugins/armada/mcp/bundles.lock.json`,
which records the source and bundle hashes. The `armada-bundles` CI workflow
runs the same command and fails when the committed bundles differ from source.
`plugins/armada/tests/test_armada_bundles.py` is the local provenance guard.

## Upgrading: connectors moved from atlas to armada

atlas 16.0.0 and armada 2.0.0 move the 13 vendor MCP connectors out of atlas. A plain atlas install no longer starts any connector process.

1. Install armada: `/plugin install armada@tech-tools`.
2. Restart Claude Code.
3. Update permission allow and deny rules (settings.json, `.claude/settings.json`) from `mcp__plugin_atlas_` to `mcp__plugin_armada_`.
4. Credentials: values saved under `atlas@tech-tools` keep working through a fallback read. New saves from `/plugin config` go under armada. `~/.config/atlas/atlas.env` still works unchanged.

`connector_credential_watch` stays an atlas hook and fires only when both plugins are installed. Release notes: [CHANGELOG.md](CHANGELOG.md), `plugins/atlas/CHANGELOG.md`, `docs/CHANGELOG.md`.

## Layout

```
plugins/armada/
  skills/armada/            status + router (read-only)
  skills/armada-brand/      step 1
  skills/armada-department/ step 2
  skills/armada-connect/    step 3
  skills/armada-enterprise/ enterprise mode (+ references/)
  enterprise/               infra/azure (Bicep), infra/gcp (not yet supported), queries, templates
  agents/                   11 department agents
  skills/armada/departments/<dept>/   per-department skill + command library
  skills/armada/references/ org-config schema, department schema, role routing,
                            connector provisioning
  skills/armada/templates/  department-onboarding.seed.yaml
  tests/test_armada_contract.py
```

Only `skills/<name>/SKILL.md` and `agents/` are discovered by Claude Code.
Anything nested deeper is reference material, by design. The contract test
enforces that the setup skills stay at the discoverable level:

```
python3 plugins/armada/tests/test_armada_contract.py
```
