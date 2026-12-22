// Local Code Mode: the pieces of the stdio server in src/local.ts that do not
// touch the process, so tests can drive them.
//
// Plugin users without Azure get the gateway's search/execute tools on their
// own machine: one stdio MCP server inside the armada plugin spawns the
// connectors they configured, with the same SDK, sandbox, PII placeholders,
// write approval and audit trail as the hosted gateway. There is no sign-in;
// the one local user holds every connector grant, and write steps still wait
// for apply_writes.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { homedir, userInfo } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import type { Identity } from "./auth.js";
import type { BackendSpec } from "./backends.js";
import { CODEMODE_SETTINGS, type CodeModeSetting } from "./codemode/index.js";
import { GATEWAY_CONNECTOR, type Policy } from "./policy.js";

// This server's own key in plugins/armada/.mcp.json; never spawned as a connector.
export const LOCAL_SERVER_ID = "codemode";
export const LOCAL_ROLE = "local";

export interface McpEntry {
  command: string;
  args?: string[];
  env?: Record<string, string>;
}

export interface LocalConnector {
  spec: BackendSpec;
  // A credential variable for this connector has a value, or the user named it
  // in ARMADA_CODEMODE_CONNECTORS.
  configured: boolean;
}

export interface LocalSettings {
  codeMode: CodeModeSetting;
  pii: boolean;
  scriptsDir: string;
  timeoutMs: number;
  auditFile?: string;
  only?: string[];
}

// Unexpanded ${...} placeholders and empty strings never count as a value.
const UNEXPANDED = /^\$\{.*\}$/;
export const usable = (value: string | undefined): value is string => Boolean(value) && !UNEXPANDED.test(value as string);

// Variables that only hold a region, port or URL do not make a connector
// usable; one of these does.
const CREDENTIAL = /(KEY|SECRET|TOKEN|PASSWORD|CLIENT_ID|USERNAME)/;
const LOADER = /[\\/]_env[\\/]load\.mjs$/;

export function readPluginServers(pluginRoot: string): Record<string, McpEntry> {
  const doc = JSON.parse(readFileSync(join(pluginRoot, ".mcp.json"), "utf8")) as { mcpServers?: Record<string, McpEntry> };
  if (!doc.mcpServers || typeof doc.mcpServers !== "object") throw new Error(`${pluginRoot}/.mcp.json has no mcpServers`);
  return doc.mcpServers;
}

// ARMADA_PLUGIN_ROOT (set from ${CLAUDE_PLUGIN_ROOT} in .mcp.json), else the
// plugin that holds this bundle: <root>/mcp/codemode/server.mjs.
export function pluginRootFrom(env: NodeJS.ProcessEnv, moduleUrl: string): string {
  if (usable(env.ARMADA_PLUGIN_ROOT)) return resolve(env.ARMADA_PLUGIN_ROOT);
  return resolve(dirname(fileURLToPath(moduleUrl)), "..", "..");
}

function commonVendorPrefix(names: readonly string[]): string | undefined {
  if (names.length === 0) return undefined;
  let prefix = names[0] as string;
  for (const n of names) while (!n.startsWith(prefix)) prefix = prefix.slice(0, -1);
  const cut = prefix.lastIndexOf("_");
  return cut >= 2 ? prefix.slice(0, cut + 1) : undefined;
}

// One BackendSpec per connector in the plugin's .mcp.json. A child sees only
// its own variables (childEnv filters by envPrefixes): the names its entry
// declares, their CFG_-less form (load.mjs has already promoted them in this
// process) and their shared vendor prefix for extra shell exports. The node
// children skip load.mjs, which would load every vendor's secrets from
// ~/.config/atlas/atlas.env into each child.
export function localConnectors(
  servers: Record<string, McpEntry>,
  pluginRoot: string,
  env: NodeJS.ProcessEnv,
  opts: { execPath: string; only?: readonly string[] },
): LocalConnector[] {
  const expand = (v: string) => v.replaceAll("${CLAUDE_PLUGIN_ROOT}", pluginRoot);
  const out: LocalConnector[] = [];
  for (const [id, entry] of Object.entries(servers)) {
    if (id === LOCAL_SERVER_ID) continue;
    const declared = Object.keys(entry.env ?? {}).filter((k) => k !== "MCP_TRANSPORT");
    const promoted = declared.filter((k) => k.startsWith("CFG_")).map((k) => k.slice(4));
    const vendorNames = promoted.length > 0 ? promoted : declared.filter((k) => k !== "ATLAS_ENV_FILE");
    const prefix = commonVendorPrefix(vendorNames);
    const envPrefixes = [...new Set([...declared, ...promoted, ...(prefix ? [prefix] : [])])];

    let command = entry.command;
    const args = (entry.args ?? []).map(expand);
    if (command === "node") {
      command = opts.execPath;
      const i = args.indexOf("--import");
      if (i >= 0 && LOADER.test(args[i + 1] ?? "")) args.splice(i, 2);
    } else {
      command = expand(command);
    }
    const configured = opts.only
      ? opts.only.includes(id)
      : [...declared, ...promoted].some((n) => CREDENTIAL.test(n) && usable(env[n]));
    out.push({ spec: { id, command, args, envPrefixes, stateful: false }, configured });
  }
  return out;
}

// The one local user may call every tool of every connector it runs. Write and
// destructive steps from execute still become a plan that apply_writes runs.
// The gateway grant lets the user approve their own saved scripts.
export function localPolicy(connectorIds: readonly string[]): Policy {
  return {
    version: 1,
    subjects: [],
    grants: [
      { role: LOCAL_ROLE, connectors: [...connectorIds], effects: ["read", "write", "destructive"] },
      { role: LOCAL_ROLE, connectors: [GATEWAY_CONNECTOR], effects: ["read", "write"] },
    ],
  };
}

export function localIdentity(): Identity {
  let user = "local";
  try {
    user = userInfo().username || "local";
  } catch {
    // no passwd entry (some containers): keep "local"
  }
  return { userKey: `local|${user}`, sub: user, idp: "local", clientId: "local", roles: [LOCAL_ROLE] };
}

// Vetted scripts a department ships: <plugin>/skills/<skill>/codemode/*.js.
export function shippedScriptDirs(pluginRoot: string): string[] {
  const skills = join(pluginRoot, "skills");
  if (!existsSync(skills)) return [];
  return readdirSync(skills)
    .sort()
    .map((s) => join(skills, s, "codemode"))
    .filter((d) => existsSync(d));
}

// Read from the environment, which load.mjs fills from ~/.config/atlas/atlas.env.
// Default "off": the server starts, spawns nothing and lists no tools until the
// user opts in, so installing armada never doubles its connector processes.
export function localSettings(env: NodeJS.ProcessEnv): LocalSettings {
  const errors: string[] = [];
  const mode = (env.ARMADA_CODEMODE ?? "off").trim() || "off";
  if (!(CODEMODE_SETTINGS as readonly string[]).includes(mode)) errors.push(`ARMADA_CODEMODE must be one of ${CODEMODE_SETTINGS.join(", ")}`);
  const piiRaw = (env.ARMADA_CODEMODE_PII ?? "on").trim() || "on";
  if (piiRaw !== "on" && piiRaw !== "off") errors.push("ARMADA_CODEMODE_PII must be on or off");
  let timeoutMs = 60_000;
  if (usable(env.ARMADA_CODEMODE_TIMEOUT_MS)) {
    timeoutMs = Number(env.ARMADA_CODEMODE_TIMEOUT_MS);
    if (!Number.isInteger(timeoutMs) || timeoutMs < 100 || timeoutMs > 600_000) {
      errors.push("ARMADA_CODEMODE_TIMEOUT_MS must be an integer from 100 to 600000");
    }
  }
  const only = usable(env.ARMADA_CODEMODE_CONNECTORS)
    ? env.ARMADA_CODEMODE_CONNECTORS.split(",").map((s) => s.trim()).filter(Boolean)
    : undefined;
  if (errors.length > 0) throw new Error(`armada codemode: ${errors.join("; ")}`);
  return {
    codeMode: mode as CodeModeSetting,
    pii: piiRaw === "on",
    scriptsDir: usable(env.ARMADA_CODEMODE_SCRIPTS_DIR)
      ? resolve(env.ARMADA_CODEMODE_SCRIPTS_DIR)
      : join(homedir(), ".config", "atlas", "codemode-scripts"),
    timeoutMs,
    auditFile: usable(env.ARMADA_CODEMODE_AUDIT_FILE) ? resolve(env.ARMADA_CODEMODE_AUDIT_FILE) : undefined,
    only,
  };
}

// Always listed, even when Code Mode is off, so a user who installed armada can
// ask why no search/execute tools appear. Every other armada connector lists a
// <vendor>_status tool unconfigured for the same reason.
export const STATUS_TOOL_NAME = "codemode_status";
export const STATUS_TOOL = {
  name: STATUS_TOOL_NAME,
  title: "Code Mode status",
  description:
    "Show whether armada Code Mode is on, which connectors it can reach and which still need credentials, and how to turn it on. Call this when search or execute are missing or a connector is not found.",
  inputSchema: { type: "object" as const, properties: {} },
  annotations: { title: "Code Mode status", readOnlyHint: true, destructiveHint: false },
};

export function statusText(settings: LocalSettings, connectors: readonly LocalConnector[]): string {
  const ready = connectors.filter((c) => c.configured).map((c) => c.spec.id);
  const missing = connectors.filter((c) => !c.configured).map((c) => c.spec.id);
  const lines = [`Code Mode: ${settings.codeMode}`];
  if (settings.codeMode === "off") {
    lines.push(
      "Turn it on: add ARMADA_CODEMODE=only to ~/.config/atlas/atlas.env (search and execute in place of every connector tool) or ARMADA_CODEMODE=add (both), then restart Claude Code.",
    );
  }
  lines.push(`Connectors with credentials: ${ready.join(", ") || "none"}`);
  lines.push(`Connectors without credentials: ${missing.join(", ") || "none"}`);
  if (settings.only) lines.push(`Limited by ARMADA_CODEMODE_CONNECTORS to: ${settings.only.join(", ")}`);
  lines.push(`Personal details as placeholders: ${settings.pii ? "on" : "off"}`);
  lines.push(`Script deadline: ${settings.timeoutMs} ms`);
  lines.push(`Saved scripts: ${settings.scriptsDir}`);
  lines.push("Credentials go in ~/.config/atlas/atlas.env or the armada plugin settings; /armada:armada-connect <vendor> names the keys.");
  return lines.join("\n");
}

// Sent at initialize. Clients load it even when they defer tool schemas, so it
// is where the agent learns the search -> execute -> apply_writes order.
export function localInstructions(settings: LocalSettings): string {
  const base =
    "armada Code Mode: instead of one tool per connector call, write a short script. Call search to get typed TypeScript signatures for the connectors, then execute with code that calls them with await, filters and counts inside the script, and returns only what is needed. Write calls are not run by execute: they come back as a plan; show the plan to the user and call apply_writes only after they agree. Names, emails and phone numbers may come back as placeholders such as [EMAIL_1]; pass a placeholder back as a string and the real value reaches the connector.";
  return settings.codeMode === "off"
    ? `${base} Code Mode is off on this machine, so only codemode_status is listed; it says how to turn it on.`
    : `${base} If a connector is missing, call codemode_status.`;
}
