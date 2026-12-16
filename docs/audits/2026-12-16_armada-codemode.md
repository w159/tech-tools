# Armada Code Mode: baseline and build log (2026-12-16)

Status: Code Mode is built into the hosted gateway (mcp-gateway 0.4.0) on
branch `claude/project-thread-k8f9xx`; local mode inside the armada plugin is
not built yet. Every number below comes from a command run in this repo on
2026-12-16.

## Goal

The enterprise gateway (`mcp_servers/mcp-gateway`) offers two tools, `search`
and `execute`, in place of every connector's tool list. The model searches a
typed SDK generated from the connectors' `tools/list`, then writes a short
script that runs in a sandbox. Each vendor call the script makes goes back
through the gateway's policy check and audit log. Big results are filtered in
the sandbox, and names, emails and phone numbers come back as placeholders.

## Baseline: what direct mode puts in front of the model

Method: start each shipped bundle under `plugins/armada/mcp/<svc>/server.mjs`
over stdio with dummy credentials (so the servers register their full tool
set), call `tools/list`, and measure the JSON size of the tool definitions.

| Connector | Tools | tools/list JSON (bytes) |
|---|---:|---:|
| auvik | 39 | 65,395 |
| cipp | 43 | 49,171 |
| connectwise | 52 | 54,800 |
| knowbe4 | 30 | 29,369 |
| ninjaone | 45 | 61,382 |
| panos | 60 | 76,085 |
| paylocity | 16 | 21,339 |
| sonicwall | 41 | 29,437 |
| spanning | 14 | 17,119 |
| threatlocker | 30 | 43,232 |
| vanta | 28 | 30,958 |
| **Total (11 Node connectors)** | **398** | **478,307** |

Not measured: falcon (Python, runs under `uv`). Without credentials the Node
servers list only 1 to 5 status or setup tools, so these figures are for a
fully configured install.

At about 4 characters per token that is roughly 120,000 tokens of tool
definitions. Claude Code defers large MCP tool sets behind its own tool search,
so a Claude Code user does not pay all of it on every turn; other MCP clients
that load every tool do. The benchmark still to run measures the difference
per task, not this list alone.

## Sandbox verification (src/codemode/sandbox.ts)

QuickJS compiled to WebAssembly (`quickjs-emscripten-core` 0.32.0 with the
`@jitl/quickjs-singlefile-mjs-release-sync` variant). Smoke test run from
`mcp_servers/mcp-gateway/.scratch/sbtest.mts` (gitignored scratch):

| Case | Result |
|---|---|
| bridge call + console.log | ok, value 3, log captured |
| TypeScript annotations | ok (types stripped by Node 22's built-in stripper) |
| 5 parallel bridge calls | ok |
| bridge error thrown / caught in code | error surfaced / caught by guest code |
| `while(true){}` | stopped at the deadline (interrupt handler) |
| unbounded allocation | `InternalError: out of memory` in 186 ms |
| `require`, `process`, `fetch`, `setTimeout`, `std` | all `undefined` |
| 100 KB return value | refused: over the 50,000-byte result cap |
| syntax error | SyntaxError reported |
| never-settling promise | timed out at the host deadline |
| 300 bridge calls with a cap of 50 | refused after 50 |
| 200 runs back to back | 2.1 s total, process RSS 246 MB at the end |

Finding fixed during this check: QuickJS's own malloc limit does not work in
this build (`malloc_usable_size unavailable`), so a script allocating large
strings grew the shared WebAssembly memory to 2.3 GB, which WebAssembly never
returns. The sandbox now gives every run its own WebAssembly memory capped at
the memory limit plus 16 MB; the same script now fails with out of memory in
under 200 ms and the memory is garbage collected after the run (RSS stayed at
216 MB after 100 such runs).

## Wired into the gateway (mcp-gateway 0.4.0)

`CODEMODE=only|add|off` (default off). Verified on 2026-12-16 from
`mcp_servers/mcp-gateway`:

| Command | Result |
|---|---|
| `npx tsc --noEmit -p .` | exit 0 |
| `npm test` before the change | 17 files: 221 passed, 1 failed (`backends.test.ts`, cipp env prefix), 1 skipped |
| `npm test` after | 19 files: 268 passed, 1 skipped, exit 0 |
| `codemode.test.ts` with the Code Mode routing in `gateway.ts` disabled | 11 of 22 failed |
| `backends.test.ts` with the old `gen-catalog.mjs` | 1 of 14 failed |

What the 46 new tests cover: tool lists per setting and per role; search
ranking and policy filtering; an execute call audited with `via: codemode` and
the same `request_id`; a denied connector; no recursion into `execute`; writes
recorded as a plan, refused to another user or client, applied once only;
PII placeholders round trip and stay per user; audit lines never hold the
code, arguments or results; drafts that will not run until approved by hash;
the sandbox limits (deadline, memory, call count, result size).

## Measured: tool definitions and one task both ways

Harness: `.atlas/.run/measure-codemode.mts` (not shipped), run with
`npx tsx` from `mcp_servers/mcp-gateway`; raw output kept in
`.atlas/evidence/codemode-measure.json`. Byte counts are UTF-8 JSON;
tokens are estimated at 4 bytes each, not counted by a tokenizer.

Tool definitions, same 12 shipped connectors, dummy credentials:

| Mode | Tools listed | Bytes | About tokens |
|---|---:|---:|---:|
| Direct, fully configured (baseline table above) | 398 | 478,307 | 120,000 |
| Direct, this run (cipp and falcon stayed in setup mode: 3 and 4 tools) | 362 | 432,517 | 108,000 |
| Code Mode `only` | 5 | 3,696 | 900 |

So the model starts with 0.8% of the bytes (99.2% fewer). It then pays for
what it looks up: `search` with no query (overview of every connector) is
1,676 bytes; "stale devices" is 1,390 bytes as names, 7,658 as signatures and
16,404 with every parameter documented; "phish prone users" 3,563 and
"open tickets" 4,060 as signatures.

One task both ways, synthetic connector returning 500 users (20 runs each):
"How many users are disabled, and which?"

| Path | Bytes back to the model | Gateway time per call |
|---|---:|---:|
| Direct `users_list` | 115,926 | 0.47 ms |
| Code Mode `search` + `execute` (filter in the sandbox) | 185 + 414 = 599 | 46 ms |

The model reads 99.5% fewer bytes for the same answer (20 disabled users and
their ids). The gateway itself is slower per call, about 45 ms for a fresh
QuickJS sandbox. End-to-end wall time with a real model and real vendor
APIs was not measured: no vendor credentials are available here, and a
model's time to read 116 KB (about 29,000 tokens) is the part this cannot
time.

## Still to do

- Local mode for plugin users without Azure: the helpers exist
  (`src/local-mode.ts`, used by the harness above to start all 12 shipped
  connectors from the plugin's `.mcp.json`); the stdio server, its bundle
  under `plugins/armada/mcp/codemode/` and the plugin entry are not built.
- Armada release: version bump, plugin README and changelog, once local mode
  ships.
- A run against real vendor APIs with a model in the loop, for end-to-end
  tokens and wall time.
