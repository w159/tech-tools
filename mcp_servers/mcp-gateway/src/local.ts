#!/usr/bin/env node
/**
 * armada Code Mode, local: a stdio MCP server inside the armada plugin
 * (plugins/armada/mcp/codemode/server.mjs) for users without the hosted
 * gateway. It spawns the connectors the user configured and offers the
 * gateway's search, execute and apply_writes tools in place of their full tool
 * lists. See src/local-mode.ts for the settings. stdout carries JSON-RPC only:
 * diagnostics and audit lines go to stderr or ARMADA_CODEMODE_AUDIT_FILE.
 */
import { randomUUID } from "node:crypto";
import { appendFileSync } from "node:fs";
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { AuditLogger } from "./audit.js";
import { Backend, BackendPool } from "./backends.js";
import { ScriptStore } from "./codemode/scripts.js";
import { Gateway, type ToolCallResult } from "./gateway.js";
import {
  localConnectors,
  localIdentity,
  localInstructions,
  localPolicy,
  localSettings,
  pluginRootFrom,
  readPluginServers,
  shippedScriptDirs,
  STATUS_TOOL,
  STATUS_TOOL_NAME,
  statusText,
} from "./local-mode.js";

export const LOCAL_SERVER_INFO = { name: "armada-codemode", version: "0.4.0" };

async function main(): Promise<void> {
  const settings = localSettings(process.env);
  const root = pluginRootFrom(process.env, import.meta.url);
  const all = localConnectors(readPluginServers(root), root, process.env, {
    execPath: process.execPath,
    only: settings.only,
  });
  const active = settings.codeMode === "off" ? [] : all.filter((c) => c.configured).map((c) => c.spec);
  if (settings.codeMode === "off") {
    console.error("[armada codemode] off: set ARMADA_CODEMODE=only in ~/.config/atlas/atlas.env to turn it on");
  } else {
    console.error(
      `[armada codemode] ${settings.codeMode}: ${active.length} of ${all.length} connectors configured (${active.map((s) => s.id).join(", ") || "none"})`,
    );
  }

  const pool = new BackendPool(active, (spec) => new Backend(spec), { idleMs: 30 * 60_000, maxPerUserChildren: 8 });
  const audit = new AuditLogger({
    hmacKey: process.env.ARMADA_CODEMODE_AUDIT_HMAC_KEY,
    sink: settings.auditFile
      ? (line) => appendFileSync(settings.auditFile as string, `${line}\n`, { mode: 0o600 })
      : (line) => process.stderr.write(`${line}\n`),
  });
  const gateway = new Gateway(pool, localPolicy(active.map((s) => s.id)), audit, {
    auditorTools: false,
    codeMode: settings.codeMode,
    pii: settings.pii,
    scripts: new ScriptStore({ dir: settings.scriptsDir, shippedDirs: shippedScriptDirs(root) }),
    codeModeLimits: { timeoutMs: settings.timeoutMs },
  });
  await gateway.init();

  const identity = localIdentity();
  const server = new Server(LOCAL_SERVER_INFO, {
    capabilities: { tools: {} },
    instructions: localInstructions(settings),
  });
  server.setRequestHandler(ListToolsRequestSchema, async () => ({
    tools: [STATUS_TOOL, ...(settings.codeMode === "off" ? [] : await gateway.listTools(identity, randomUUID()))],
  }));
  server.setRequestHandler(CallToolRequestSchema, async (request) => {
    if (request.params.name === STATUS_TOOL_NAME) {
      return { content: [{ type: "text" as const, text: statusText(settings, all) }] };
    }
    return (await gateway.callTool(identity, request.params.name, request.params.arguments, randomUUID())) as ToolCallResult & {
      content: never[];
    };
  });

  const shutdown = async () => {
    await pool.closeAll().catch(() => undefined);
    process.exit(0);
  };
  process.stdin.on("close", () => void shutdown());
  process.on("SIGTERM", () => void shutdown());
  process.on("SIGINT", () => void shutdown());

  await server.connect(new StdioServerTransport());
}

main().catch((err) => {
  console.error("[armada codemode] fatal:", err instanceof Error ? err.message : err);
  process.exit(1);
});
