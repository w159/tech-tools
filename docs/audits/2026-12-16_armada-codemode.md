# Armada Code Mode: baseline and build log (2026-12-16)

Status: in progress. Code Mode is not shipped yet. This file records what was
measured and verified so far; every number below comes from a command run in
this repo on 2026-12-16.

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

## Still to do

- Wire `search`, `execute`, `apply_writes` and saved scripts into the gateway,
  with tests.
- Local mode for plugin users without Azure.
- Benchmark the same tasks direct and through Code Mode (context bytes and
  wall time).
