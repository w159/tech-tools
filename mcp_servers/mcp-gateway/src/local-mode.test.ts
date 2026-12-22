import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import { GATEWAY_CONNECTOR, decide } from "./policy.js";
import {
  LOCAL_ROLE,
  LOCAL_SERVER_ID,
  type McpEntry,
  localConnectors,
  localIdentity,
  localInstructions,
  localPolicy,
  localSettings,
  pluginRootFrom,
  readPluginServers,
  shippedScriptDirs,
  STATUS_TOOL,
  statusText,
} from "./local-mode.js";
import { tool } from "./test-fixtures/helpers.js";

const ROOT = "/opt/armada";
const LOADER = "${CLAUDE_PLUGIN_ROOT}/mcp/_env/load.mjs";

const servers: Record<string, McpEntry> = {
  auvik: {
    command: "node",
    args: ["--import", LOADER, "${CLAUDE_PLUGIN_ROOT}/mcp/auvik/server.mjs"],
    env: {
      MCP_TRANSPORT: "stdio",
      ATLAS_ENV_FILE: "${CLAUDE_PLUGIN_ROOT}/.env",
      CFG_AUVIK_USERNAME: "${user_config.auvik_username}",
      CFG_AUVIK_API_KEY: "${user_config.auvik_api_key}",
    },
  },
  knowbe4: {
    command: "node",
    args: ["--import", LOADER, "${CLAUDE_PLUGIN_ROOT}/mcp/knowbe4/server.mjs"],
    env: { MCP_TRANSPORT: "stdio", CFG_KNOWBE4_API_KEY: "x", CFG_KNOWBE4_REGION: "x" },
  },
  falcon: {
    command: "uv",
    args: ["run", "--project", "${CLAUDE_PLUGIN_ROOT}/mcp/falcon", "python", "falcon_mcp.server"],
    env: { MCP_TRANSPORT: "stdio", CFG_FALCON_CLIENT_ID: "x", CFG_FALCON_CLIENT_SECRET: "x" },
  },
  [LOCAL_SERVER_ID]: {
    command: "node",
    args: ["--import", LOADER, "${CLAUDE_PLUGIN_ROOT}/mcp/codemode/server.mjs"],
    env: { MCP_TRANSPORT: "stdio" },
  },
};

const byId = (env: NodeJS.ProcessEnv, only?: string[]) =>
  new Map(localConnectors(servers, ROOT, env, { execPath: "/usr/bin/node22", only }).map((c) => [c.spec.id, c]));

describe("localConnectors", () => {
  it("skips its own entry: the local server is never spawned as a connector", () => {
    expect([...byId({}).keys()]).toEqual(["auvik", "knowbe4", "falcon"]);
  });

  it("runs node children on this node without the load.mjs pair, which would load every vendor's secrets", () => {
    const auvik = byId({}).get("auvik")?.spec;
    expect(auvik?.command).toBe("/usr/bin/node22");
    expect(auvik?.args).toEqual([`${ROOT}/mcp/auvik/server.mjs`]);
  });

  it("expands ${CLAUDE_PLUGIN_ROOT} for a non-node command", () => {
    const falcon = byId({}).get("falcon")?.spec;
    expect(falcon?.command).toBe("uv");
    expect(falcon?.args).toEqual(["run", "--project", `${ROOT}/mcp/falcon`, "python", "falcon_mcp.server"]);
  });

  it("lets a child see its declared names, their CFG_-less form and its vendor prefix, nothing else", () => {
    const auvik = byId({}).get("auvik")?.spec;
    expect(new Set(auvik?.envPrefixes)).toEqual(
      new Set(["ATLAS_ENV_FILE", "CFG_AUVIK_USERNAME", "CFG_AUVIK_API_KEY", "AUVIK_USERNAME", "AUVIK_API_KEY", "AUVIK_"]),
    );
    expect(auvik?.envPrefixes).not.toContain("MCP_TRANSPORT");
    expect(auvik?.stateful).toBe(false);
  });

  it("counts a connector as configured only when a credential-named variable holds a real value", () => {
    expect(byId({}).get("auvik")?.configured).toBe(false);
    expect(byId({ AUVIK_API_KEY: "${user_config.auvik_api_key}" }).get("auvik")?.configured).toBe(false);
    expect(byId({ AUVIK_API_KEY: "" }).get("auvik")?.configured).toBe(false);
    expect(byId({ KNOWBE4_REGION: "us" }).get("knowbe4")?.configured).toBe(false);
    expect(byId({ AUVIK_API_KEY: "k" }).get("auvik")?.configured).toBe(true);
    expect(byId({ CFG_FALCON_CLIENT_ID: "id" }).get("falcon")?.configured).toBe(true);
  });

  it("uses the named list in place of the credential check when one is given", () => {
    const m = byId({ AUVIK_API_KEY: "k" }, ["knowbe4"]);
    expect(m.get("auvik")?.configured).toBe(false);
    expect(m.get("knowbe4")?.configured).toBe(true);
  });
});

describe("localPolicy", () => {
  const policy = localPolicy(["auvik"]);
  it("grants the local user every effect on a running connector", () => {
    for (const kind of ["read", "write", "destructive"] as const) {
      expect(decide(policy, [LOCAL_ROLE], "auvik", tool("t", kind)).allow).toBe(true);
    }
  });
  it("denies a connector that is not running", () => {
    expect(decide(policy, [LOCAL_ROLE], "knowbe4", tool("t")).allow).toBe(false);
  });
  it("lets the local user approve their own scripts but not run destructive gateway tools", () => {
    expect(decide(policy, [LOCAL_ROLE], GATEWAY_CONNECTOR, tool("approve_script", "write")).allow).toBe(true);
    expect(decide(policy, [LOCAL_ROLE], GATEWAY_CONNECTOR, tool("x", "destructive")).allow).toBe(false);
  });
  it("gives the local identity that role", () => {
    const id = localIdentity();
    expect(id.roles).toEqual([LOCAL_ROLE]);
    expect(id.userKey.startsWith("local|")).toBe(true);
  });
});

describe("localSettings", () => {
  it("is off by default so installing armada starts no extra connector processes", () => {
    const s = localSettings({});
    expect(s.codeMode).toBe("off");
    expect(s.pii).toBe(true);
    expect(s.timeoutMs).toBe(60_000);
    expect(s.only).toBeUndefined();
  });
  it("accepts only, a PII switch, a timeout and a connector list", () => {
    const s = localSettings({
      ARMADA_CODEMODE: "only",
      ARMADA_CODEMODE_PII: "off",
      ARMADA_CODEMODE_TIMEOUT_MS: "5000",
      ARMADA_CODEMODE_CONNECTORS: "auvik, knowbe4,",
    });
    expect(s).toMatchObject({ codeMode: "only", pii: false, timeoutMs: 5000, only: ["auvik", "knowbe4"] });
  });
  it("refuses a bad value instead of guessing", () => {
    expect(() => localSettings({ ARMADA_CODEMODE: "yes" })).toThrow(/ARMADA_CODEMODE must be/);
    expect(() => localSettings({ ARMADA_CODEMODE_PII: "maybe" })).toThrow(/ARMADA_CODEMODE_PII/);
    expect(() => localSettings({ ARMADA_CODEMODE_TIMEOUT_MS: "99" })).toThrow(/TIMEOUT_MS/);
    expect(() => localSettings({ ARMADA_CODEMODE_TIMEOUT_MS: "600001" })).toThrow(/TIMEOUT_MS/);
  });
  it("treats an unexpanded placeholder as unset", () => {
    expect(localSettings({ ARMADA_CODEMODE: "only", ARMADA_CODEMODE_CONNECTORS: "${user_config.x}" }).only).toBeUndefined();
  });
});

describe("plugin layout", () => {
  let dir = "";
  afterEach(() => {
    if (dir) rmSync(dir, { recursive: true, force: true });
    dir = "";
  });

  it("finds the plugin root from ARMADA_PLUGIN_ROOT, else two levels above the bundle", () => {
    expect(pluginRootFrom({ ARMADA_PLUGIN_ROOT: "/p" }, "file:///x/mcp/codemode/server.mjs")).toBe(resolve("/p"));
    expect(pluginRootFrom({}, "file:///x/mcp/codemode/server.mjs")).toBe(resolve("/x"));
  });

  it("lists shipped script folders under skills/*/codemode", () => {
    dir = mkdtempSync(join(tmpdir(), "armada-local-"));
    mkdirSync(join(dir, "skills", "b", "codemode"), { recursive: true });
    mkdirSync(join(dir, "skills", "a", "codemode"), { recursive: true });
    mkdirSync(join(dir, "skills", "c"), { recursive: true });
    expect(shippedScriptDirs(dir)).toEqual([join(dir, "skills", "a", "codemode"), join(dir, "skills", "b", "codemode")]);
    writeFileSync(join(dir, ".mcp.json"), JSON.stringify({ nope: {} }));
    expect(() => readPluginServers(dir)).toThrow(/no mcpServers/);
  });

  // The shipped .mcp.json: the codemode entry passes every connector's settings
  // through, so a credential added to a connector but not here fails this test.
  it("passes every connector's env through the codemode entry in the real armada .mcp.json", () => {
    const here = dirname(fileURLToPath(import.meta.url));
    const real = readPluginServers(resolve(here, "../../../plugins/armada"));
    const entry = real[LOCAL_SERVER_ID];
    expect(entry?.args?.at(-1)).toBe("${CLAUDE_PLUGIN_ROOT}/mcp/codemode/server.mjs");
    const want: Record<string, string> = { ARMADA_PLUGIN_ROOT: "${CLAUDE_PLUGIN_ROOT}" };
    for (const [id, e] of Object.entries(real)) if (id !== LOCAL_SERVER_ID) Object.assign(want, e.env ?? {});
    expect(entry?.env).toEqual(want);
    // and every connector it would spawn is one the plugin declares
    const declared = JSON.parse(readFileSync(resolve(here, "../../../plugins/armada/.mcp.json"), "utf8")).mcpServers;
    expect(Object.keys(declared)).toContain(LOCAL_SERVER_ID);
  });
});

describe("codemode_status and server instructions", () => {
  const connectors = [
    { spec: { id: "knowbe4" }, configured: true },
    { spec: { id: "vanta" }, configured: false },
  ] as unknown as Parameters<typeof statusText>[1];

  it("is read-only and titled, so a client can call it without approval", () => {
    expect(STATUS_TOOL.title).toBeTruthy();
    expect(STATUS_TOOL.annotations).toMatchObject({ readOnlyHint: true, destructiveHint: false });
  });

  it("off: says how to turn Code Mode on and which connectors have credentials", () => {
    const text = statusText(localSettings({}), connectors);
    expect(text).toContain("Code Mode: off");
    expect(text).toContain("ARMADA_CODEMODE=only");
    expect(text).toContain("Connectors with credentials: knowbe4");
    expect(text).toContain("Connectors without credentials: vanta");
  });

  it("on: no turn-on hint, and the connector limit is shown", () => {
    const text = statusText(localSettings({ ARMADA_CODEMODE: "only", ARMADA_CODEMODE_CONNECTORS: "knowbe4" }), connectors);
    expect(text).toContain("Code Mode: only");
    expect(text).not.toContain("Turn it on");
    expect(text).toContain("Limited by ARMADA_CODEMODE_CONNECTORS to: knowbe4");
  });

  it("instructions name the search, execute, apply_writes order in every mode", () => {
    for (const mode of ["off", "add", "only"]) {
      const text = localInstructions(localSettings({ ARMADA_CODEMODE: mode }));
      expect(text).toMatch(/search.*execute.*apply_writes/s);
      expect(text).toContain("codemode_status");
    }
    expect(localInstructions(localSettings({}))).toContain("Code Mode is off");
  });
});
