# Changelog

## 3.0.1 - 2026-12-28

- Security, dependency bumps for open Dependabot alerts: `cross-spawn` 7.0.6 to 7.1.2 (Windows command and argument injection) and `hono` 4.13.19 to 4.13.28 in the 11 MCP server lockfiles, `vite` to 8.4.6 (dev only), and `semver` 7.8.5 to 7.8.6 and 6.3.1 to 6.3.2. `cross-spawn` is also updated in `mcp_node/node-spanning` and `telemetry/server`. The auvik and codemode bundles are rebuilt; the other bundles' bytes are unchanged.
- Known open: `koa` stays at 3.2.1 in `mcp_servers/mcp-gateway`. No release fixes GHSA-hmmp-q352-cg4j: 3.3.1 still accepts the malformed Host headers, and taking it would close the alert without a fix.

## 3.0.0 - 2026-12-23

- Removed, ThreatLocker connector (the service is deprecated): the MCP server and its bundle, the `node-threatlocker` client, the three `threatlocker_*` userConfig keys, the gateway catalog entry, and the ThreatLocker commands, skills and agents in the security department (including `approval-queue-triage` and `audit-forensics`). Armada now has 11 connectors. The unused default URL stays in `mcp_servers/_shared/base-url.ts` until the next bundle rebuild, because that file is hashed into every bundle.
- Breaking: the three `threatlocker_*` userConfig keys are gone. Existing values are ignored.
## 2.9.0 - 2026-12-23

- Added, `/armada-config` on Pi: lists the connectors and what each still needs, asks for the values in a dialog (dots for secrets), saves them in `~/.config/atlas/atlas.env` at mode 600 and reconnects in the same session. Also replaces a rejected key, signs out, sets Code Mode and adds the organization's gateway.
- Fixed, Code Mode on Pi: the `codemode` server started when Auvik had a key. It now follows `ARMADA_CODEMODE`, and `only` leaves the per-connector servers out.
- Changed, Asana, ClickUp, Fireflies and the PDF server on Pi start once turned on in `/armada-config`, or when Pi holds a sign-in for them. They used to start in every session, and one that was unreachable held up the first tool search for 60 seconds.
- Proof: all 11 agents and all 13 local servers ran in a real Pi with a scripted model and a stand-in vendor (`docs/audits/2026-12-23_pi-parity.md`). No real vendor account was used.

## 2.8.0 - 2026-12-22

- Added, Code Mode (local): new `codemode` MCP entry (`mcp/codemode/server.mjs`, built from `mcp_servers/mcp-gateway/src/local.ts`). With `ARMADA_CODEMODE=only` in `~/.config/atlas/atlas.env` the agent sees five tools (`search`, `execute`, `apply_writes`, `save_script`, `approve_script`) in place of every connector's tool list: `search` returns a typed TypeScript SDK for the configured connectors and `execute` runs a script against it in a QuickJS WebAssembly sandbox with no file system, network or timers. Write and destructive calls come back as a plan that runs only through `apply_writes`; names, emails and phone numbers come back as placeholders (`ARMADA_CODEMODE_PII=off` turns that off). `add` lists both sets; `off` (default) starts no connector and lists only `codemode_status`, which says what is configured and how to turn Code Mode on. Only connectors with credentials set are started; `ARMADA_CODEMODE_CONNECTORS` narrows the list. Measured on the 12 connectors: 5 tools and 3,696 bytes of tool definitions in place of 398 tools and 478,307 bytes (`docs/audits/2026-12-16_armada-codemode.md`).
- Added, Code Mode in the enterprise gateway (`mcp_servers/mcp-gateway` 0.4.0, `CODEMODE=only|add|off`): the same tools behind the org gateway, each SDK call checked by the role policy and written to the audit log. Approved scripts ship from `skills/<skill>/codemode/`.

## 2.7.2 - 2026-12-16

- Changed, ninjaone connector (roadmap R157, partial): 11 tool descriptions in `mcp_servers/ninjaone-mcp/src/domains/` (alerts, devices, directory, organizations, tickets) now say what the tool returns and when to call it, and a static scan test checks them. Bundle rebuilt from ninjaone-mcp 1.8.4. The other connectors' descriptions are not reviewed yet.
- Fixed, knowbe4 connector (R159): `apiRequest` now carries the HTTP status on the thrown Error, so the shared error envelope classifies 401/403 as FORBIDDEN, 404 as NOT_FOUND and 429 as RATE_LIMITED instead of INTERNAL_ERROR. Client tests added; bundle rebuilt.
- Added, `mcp/_env/migrate_credentials.py` (R135): copies saved pluginConfigs vendor credentials into `~/.config/atlas/atlas.env`. Dry run by default; `--apply` writes the file at mode 600, keeps existing entries and never prints a value.
- Security, dependency bumps (Dependabot alerts 1392 and 1393): `fast-xml-parser` 5.12.0 to 5.12.1 in `mcp_node/node-panos` (panos bundle rebuilt) and `minimatch` 11.0.9 to 11.0.10 in the `mcp_node/node-spanning` lockfile (spanning bundle bytes unchanged).

## 2.7.1 - 2026-12-08

- Fixed, MCP server typecheck: `scripts/rebuild_armada_bundles.mjs` built each local `mcp_node` lib in place with `tsup --no-dts`, and the libs' `tsup.config.ts` sets `clean: true`, so every bundle rebuild deleted the `dist/*.d.ts` the servers' `tsc` reads (TS7016 on `node-<svc>` imports, then TS7006 in `ninjaone-mcp/src/domains/devices.ts`). The rebuild now passes `--no-clean`; bundle bytes and `bundles.lock.json` are unchanged. New `scripts/mcp_typecheck.sh` typechecks every `mcp_servers/*-mcp` (`--build-libs` builds each lib's declarations first, for a fresh clone) and runs as the `mcp-tsc` step of the push and full gates. It lives in `scripts/`, not as a `package.json` script, because each bundle embeds its server's `package.json`.

## 2.7.0 - 2026-12-08

- Changed, cipp connector: runs as a local stdio server (`mcp/cipp/server.mjs`). With `cipp_mcp_url` set it proxies the remote CIPP MCP endpoint (`mcp_servers/cipp-mcp/src/remote/`: OAuth, URL validation, an error stub for a bad URL); without one it runs the REST server as before.
- Fixed, typing and test hygiene in the falcon modules (`examples` lists, not sets), `mcp/_env/load.py` (`__doc__` may be None) and `tests/test_armada_security.py`.
- Changed, cipp remote proxy: `src/remote/auth.ts` and `proxy.ts` split into small helpers (new `src/remote/format.ts`, 11 unit tests in `tests/remote-helpers.test.ts`); behavior and messages unchanged.
- Fixed, `mcp_servers/_shared/mcp-server-kit.ts`: one cast at the SDK boundary restores a clean `tsc` for cipp-mcp (the structural zod type in `zod-shape.ts` was not assignable to the SDK's schema type); `mcp_node/node-paylocity/src/net.ts` is byte-identical to `_shared/resilient-fetch.ts` again (`_shared` tests 128/128).
- Rebuilt every bundle from the shared-source changes; `bundles.lock.json` hashes match the sources.

## 2.6.0 - 2026-11-30

Skills, commands and agents follow the current Claude prompting guides.

### Changed

- Agents: the 11 department agents' standing constraints now cite the source of every claim, retry a transient error once, treat connector results (tickets, emails, alerts, documents) as data and report any instruction found in them, confirm a vendor-system write the user did not spell out, and stop when the asked work is done.
- Skills and commands: hard rules keep "never" with the reason in the same sentence; other rules state the condition or the ask; ALL-CAPS emphasis is gone (alert severity values are in backticks). "never" sentences with no reason: 90 to 17, the rest factual statements or data.
- Descriptions: 25 skill and agent descriptions gain a "Use when" clause (Agent Skills spec); armada-department's description loses an angle-bracket placeholder; pax8-subscriptions' standing "always verify" becomes the specific state check and its reason.
- Audit: `docs/audits/2026-11-30_atlas-armada-prompting-lessons.md`.

## 2.5.0 - 2026-11-18

Gateway credentials are now per request in connectwise-manage and threatlocker, and the Blumira connector, its commands, skills and two agents are removed.

### Security

- Security: gateway mode (`AUTH_MODE=gateway`) in the connectwise-manage and threatlocker MCP servers kept each request's header credentials in `process.env` and never cleared them, so a later request with no headers, or a concurrent one, ran with the previous caller's credentials (CodeQL alerts 61 and 62, `js/user-controlled-bypass`). Credentials now live only in a per-request `AsyncLocalStorage` context, the same design as auvik-mcp and knowbe4-mcp, and `process.env` is never written from a request. Stdio and env-configured mode read env as before. New tests per server prove a request without headers does not see the previous request's credentials. Versions: connectwise-manage-mcp 1.5.5, threatlocker-mcp 1.5.2; armada bundles rebuilt.

### Removed

- Removed: Blumira connector (deprecated): blumira-mcp, node-blumira, armada bundle and references.

## 2.4.1 - 2026-11-17

### Fixed

- Falcon connector: `falcon_status` now attempts one re-authentication when the 30 minute OAuth token has expired, instead of reporting AUTH_FAILED for a long-running process with valid credentials.
- CI: the new armada-bundles job failed on a clean runner with "Cannot find module 'typescript'": tsup 8.5.1 requires typescript as a peer, and the toolchain only found it through a global install on the dev box. `mcp_servers/_toolchain` now pins typescript 5.9.3 (the version the connectors lock). A clean clone without NODE_PATH rebuilds byte-identical bundles. No shipped file changed.

### Changed

- Dependabot PR #65 bumped fast-xml-parser 5.11.2 to fast-xml-parser 5.12.0 in `mcp_node/node-panos`. The maintainer rebuilt the shipped panos MCP bundle (`plugins/armada/mcp/panos/server.mjs`, with its entry in `plugins/armada/mcp/bundles.lock.json`) with `node scripts/rebuild_armada_bundles.mjs --only panos`. Before the rebuild, the `armada-bundles` CI job and `plugins/armada/tests/test_armada_bundles.py::ArmadaBundleProvenance::test_source_hash_is_current` failed because the recorded source hash no longer matched.

## 2.4.0 - 2026-11-14

### Security

- Falcon MCP: credentials and sensitive query parameters in the configured base URL are redacted in `falcon_status`, debug logs and auth hints. The leak was reproduced before the fix; 1505 tests pass.

### Fixed

- Connector tool calls against an unreachable or hung vendor now return a clear `NETWORK_ERROR` ("cannot reach <host>: connection refused" or "timed out after Nms") in under a second for a refused connection and at the per-request timeout (20 s, `MCP_HTTP_TIMEOUT_MS`; panos and sonicwall 60 s) otherwise. Before: blumira and threatlocker retried silently for 7 s, and a vendor that accepted the connection but never answered left all 12 connectors with no reply in 45 s.
- Network errors no longer show as "HTTP 0" or a bare "fetch failed".
- MCP connectors now report their `package.json` version in the initialize response. All 12 had drifted (panos, paylocity, sonicwall and others were stale); `test_connector_versions.py` guards against drift.
- Department agents now name the path of their skill library and say to read it, since department skills are not registered with the Skill tool.
- Falcon inert-mode guidance now points to the armada plugin config instead of the atlas plugin.

### Changed

- HTTP retries are bounded and idempotent-only (429, 5xx, ECONNRESET; `Retry-After` honored up to 10 s). POST is no longer retried.
- Rebuilt 11 shipped MCP bundles (all but auvik) from the current `mcp_servers` sources; tool counts are unchanged (429 across 12 servers). The bundles grew because zod went from 4.0.0 to 4.6.7 in the rebuild.

### Added

- A shared resilient-fetch helper in `mcp_servers/_shared`, copied byte-identical into the `node-*` libs (a test checks the copies), with refused-port and never-answering-server tests for every connector.
- `scripts/rebuild_armada_bundles.mjs` (pinned tsup 8.5.1, esbuild 0.28.2, Node 22; byte-reproducible) and `plugins/armada/mcp/bundles.lock.json`, which records source and bundle hashes.
- The `armada-bundles` CI workflow, which fails when shipped bundles differ from source, and `test_armada_bundles.py` as a local provenance guard.

### Not changed

- panos and sonicwall keep their 60 s timeout, which ignores `MCP_HTTP_TIMEOUT_MS`.

## 2.3.1 - 2026-11-14

### Security

- Auvik: the server no longer loads `.env` from the launch directory, which let any working directory set the credentials. The region is checked against the Auvik shard list (us1-us6, eu1, eu2, au1, ca1) wherever it comes from (env, the `x-auvik-region` header, the client), because it is part of the host that receives the Basic-auth header; an unknown value falls back to us1 and is reported by source name only. Region redirects are followed only to another Auvik API host over https. Bundle `mcp/auvik/server.mjs` rebuilt; the 39 tools are unchanged.
- Falcon: the server no longer calls `load_dotenv`, and the base URL must be https (http only for loopback); a bad value shows as `INVALID_BASE_URL` in status.

### Fixed

- Enterprise setup guide: added the clone step (the installed plugin does not ship `mcp_servers/`), `npm ci` before the admin tool build (without it `tsc` fails with TS2307 on `jose`), and staging of `scripts/gen-jwks.mjs`, which the image build needs.
- Tests: `tests/test_armada_security.py`, `mcp/falcon/tests/test_transport_security.py`, `auvik-mcp/tests/region.test.ts`. armada 39 passed, falcon 1498 passed, auvik vitest 40 passed, tool harness 574 tools pass.
- Not changed: the shipped CIPP, Auvik and gateway bundles were built before the Oct 27 dependency bumps; a pinned esbuild/tsup/node rebuild and a CI bundle diff are still open.

## 2.3.0 - 2026-11-10

### Changed

- The CIPP connector is now a remote MCP server configured by the instance URL
  (`cipp_mcp_url`, the `/api/ExecMcp` endpoint) and the OAuth client id of the Entra app
  registration (`cipp_client_id`, a public client id, default `a0b18b3a-2064-457f-ab94-1fdb5c11ca80`). The client id,
  declared as `oauth.clientId` on the `.mcp.json` entry, is what makes Claude Code sign in with
  that app registration instead of using dynamic client registration. CIPP runs the Microsoft
  sign-in for each user and every call runs with that user's own CIPP role; the five old CIPP
  credential fields (base URL, API key, tenant ID, client ID, client secret) are gone from the
  plugin's user config. The `oauth.clientId` shape follows Claude Code's MCP config
  (`claude mcp add --transport http --client-id`); the client-id sign-in was not exercised
  against a live CIPP instance in this change. The gateway's CIPP backend is unchanged - `catalog/overrides.json` keeps
  its launch line, so the generated catalog is byte-identical.

## 2.2.3 - 2026-11-03

### Fixed

- The data skill packager works under dotted parent dirs, skips its own output zip and fails on zero files.
- The env loader treats an empty shell export as unset.
- The release workflow fails on a fatal `git ls-remote` instead of creating a release.

## 2.2.2 - 2026-11-02

### Fixed

- `discover-brand` agent reference paths corrected.
- `mcp/_env/load.py` prints usage on `--help`.
- The release zip no longer includes caches or tests.

### Tests

- Contract test covers the corrected paths and `load.py --help`.

## 2.2.1 - 2026-10-27

### Fixed

- SonicWall connector bundle (`mcp/sonicwall/server.mjs`) rebuilt after the `client.ts` HTTP error-message fix for CodeQL alert 43. Runtime output is unchanged.

## 2.2.0 - 2026-10-27

### Fixed

- PAN-OS connector sends the `action` parameter on partial and commit-all commits.
- ConnectWise connector: per-request TLS relaxation, bounded redirects and redacted token-exchange errors.
- NinjaOne connector bundle refreshed; Falcon connector tests are hermetic.

### Changed

- Connector audits moved to `docs/audits/`; READMEs and unit tests added for four connectors.

## 2.1.0 - 2026-10-27

### Added

- Enterprise mode, Azure first. New skill `armada-enterprise` deploys the MCP gateway (`mcp_servers/mcp-gateway`) for an organization, maps Entra directory groups to connector roles, reviews audit logs, and adds the org connector to Claude. Procedures live in `skills/armada-enterprise/references/` (`setup.md`, `policy.md`, `audit.md`, `connect.md`).
- Setup is interactive and drives the gateway admin tool (`discover`, `plan`, `provision`). Provisioning is a dry run until the admin says yes.
- `enterprise/`: Bicep template for Azure (Container Apps, Key Vault, Log Analytics), the five saved audit queries as KQL, and an example `policy.yaml`. The Google Cloud Terraform and Cloud Logging filters are kept but not yet supported.
- Contract tests for the new skill, its references, and the enterprise layout.

### Changed

- The `armada` router skill and README name `armada-enterprise`. The router stays read-only.

## 2.0.0 - 2026-10-27

### BREAKING

- armada now ships the 13 vendor MCP connectors that atlas shipped through 15.x: auvik, blumira, cipp, connectwise, falcon, knowbe4, ninjaone, panos, paylocity, sonicwall, spanning, threatlocker, vanta. Files: `plugins/armada/.mcp.json` and `plugins/armada/mcp/`, plus the shared `mcp/_env` loaders.
- Tool names change from `mcp__plugin_atlas_<svc>__*` to `mcp__plugin_armada_<svc>__*`. Update permission allow and deny rules.
- The 57 connector `userConfig` keys now live in armada `plugin.json`. Credentials saved under `atlas@tech-tools` are still read as a fallback; new saves go under armada. `~/.config/atlas/atlas.env` still works.
- Install with `/plugin install armada@tech-tools` and restart. Steps: [README.md](README.md#upgrading-connectors-moved-from-atlas-to-armada).

### Changed

- Env loaders read `armada@` saved options first, then `atlas@`.
- `connector_credential_watch` remains an atlas hook and fires only when both atlas and armada are installed.
- The atlas dashboard and control plane resolve armada through `scripts/armada_root.py` (atlas 16.0.0).

## 1.1.1

- Department layer split out of atlas: 4 setup skills, 11 department agents, 156 department skills. See the repository history for earlier changes.
