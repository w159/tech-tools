import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import type { Tool } from "@modelcontextprotocol/sdk/types.js";
import { AuditLogger, type AuditEvent } from "../audit.js";
import type { Identity } from "../auth.js";
import { BackendPool, type BackendLike, type BackendSpec } from "../backends.js";
import { Gateway } from "../gateway.js";
import { parsePolicy } from "../policy.js";
import { spec, tool } from "../test-fixtures/helpers.js";
import type { CodeModeSetting } from "./index.js";
import { ScriptStore } from "./scripts.js";

// Gateway with Code Mode on, over stub backends that record every call.

const POLICY = `
version: 1
subjects:
  - role: ops
    when: { claim: roles, equals: "Ops" }
  - role: reader
    when: { claim: roles, equals: "Reader" }
  - role: approver
    when: { claim: roles, equals: "Approver" }
grants:
  - role: ops
    connectors: [alpha]
    effects: [read, write]
  - role: reader
    connectors: [alpha]
    effects: [read]
  - role: approver
    connectors: [alpha]
    effects: [read]
  - role: approver
    connectors: [gateway]
    effects: [read, write]
`;

const ALPHA: Tool[] = [
  {
    ...tool("alpha_users_list", "read"),
    description: "List users with their email",
    inputSchema: { type: "object", properties: { limit: { type: "number", description: "max rows" } } },
  },
  { ...tool("alpha_user_get", "read"), description: "Get one user by email" },
  { ...tool("alpha_user_disable", "write"), description: "Disable a user account" },
];
const BETA: Tool[] = [{ ...tool("beta_secrets_list", "read"), description: "List secrets" }];

const USERS = [
  { id: 1, displayName: "Pat Lee", email: "pat@example.com", active: true },
  { id: 2, displayName: "Sam Roe", email: "sam@example.com", active: false },
];

interface Recorder {
  calls: Array<{ connector: string; name: string; args: Record<string, unknown> | undefined }>;
}

function backend(s: BackendSpec, tools: Tool[], rec: Recorder): BackendLike {
  return {
    spec: s,
    async listTools() {
      return tools;
    },
    async callTool(name, args) {
      rec.calls.push({ connector: s.id, name, args });
      if (name === "alpha_users_list") return { content: [{ type: "text", text: JSON.stringify(USERS) }] };
      if (name === "alpha_user_get") {
        const u = USERS.find((x) => x.email === (args as { email?: string } | undefined)?.email);
        return u ? { content: [{ type: "text", text: JSON.stringify(u) }] } : { isError: true, content: [{ type: "text", text: "not found" }] };
      }
      if (name === "alpha_user_disable") return { content: [{ type: "text", text: "RESULT-SECRET-TEXT disabled" }] };
      return { content: [{ type: "text", text: "RESULT-SECRET-TEXT" }] };
    },
    async close() {},
  };
}

function who(roles: string[], sub = "u1", clientId = "cli-1"): Identity {
  return { userKey: `https://idp.example.com|${sub}`, sub, email: `${sub}@corp.example`, idp: "test", clientId, roles };
}

const dirs: string[] = [];
afterEach(() => {
  for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true });
});

async function setup(codeMode: CodeModeSetting = "only", opts: { pii?: boolean; scripts?: boolean } = {}) {
  const rec: Recorder = { calls: [] };
  const pool = new BackendPool([spec("alpha"), spec("beta")], (s) => backend(s, s.id === "alpha" ? ALPHA : BETA, rec), {
    idleMs: 1000,
    maxPerUserChildren: 10,
  });
  const lines: string[] = [];
  const audit = new AuditLogger({ hmacKey: "k", sink: (l) => lines.push(l) });
  let scripts: ScriptStore | undefined;
  if (opts.scripts) {
    const d = mkdtempSync(join(tmpdir(), "cm-scripts-"));
    dirs.push(d);
    scripts = new ScriptStore({ dir: d });
  }
  const gateway = new Gateway(pool, parsePolicy(POLICY, ["alpha", "beta"]), audit, { codeMode, pii: opts.pii, scripts });
  await gateway.init();
  return { gateway, rec, lines, events: () => lines.map((l) => JSON.parse(l) as AuditEvent) };
}

const text = (r: Record<string, unknown>): string => (r.content as Array<{ text: string }>)[0]!.text;
const json = (r: Record<string, unknown>): Record<string, unknown> => JSON.parse(text(r)) as Record<string, unknown>;
const names = (tools: Tool[]): string[] => tools.map((t) => t.name);

describe("Code Mode tool list", () => {
  it("only: lists the Code Mode tools in place of the connector tools", async () => {
    const s = await setup("only");
    expect(names(await s.gateway.listTools(who(["ops"]), "req-00000001"))).toEqual(["search", "execute", "apply_writes", "save_script"]);
  });

  it("gives every Code Mode tool a title and both permission hints", async () => {
    const s = await setup("only");
    const tools = await s.gateway.listTools(who(["ops"]), "req-00000001");
    for (const t of tools) {
      expect(t.title, t.name).toBeTruthy();
      expect(t.annotations?.title, t.name).toBe(t.title);
      expect(typeof t.annotations?.readOnlyHint, t.name).toBe("boolean");
      expect(typeof t.annotations?.destructiveHint, t.name).toBe("boolean");
    }
  });

  it("add: lists the connector tools and the Code Mode tools", async () => {
    const s = await setup("add");
    expect(names(await s.gateway.listTools(who(["ops"]), "req-00000001"))).toEqual([
      "alpha_users_list",
      "alpha_user_get",
      "alpha_user_disable",
      "search",
      "execute",
      "apply_writes",
      "save_script",
    ]);
  });

  it("off: the gateway lists only connector tools, as before", async () => {
    const s = await setup("off");
    expect(names(await s.gateway.listTools(who(["ops"]), "req-00000001"))).toEqual(["alpha_users_list", "alpha_user_get", "alpha_user_disable"]);
    const r = await s.gateway.callTool(who(["ops"]), "execute", { code: "return 1" }, "req-00000002");
    expect(text(r)).toBe("Unknown tool: execute");
  });

  it("approve_script is listed only for a role with write on the gateway connector", async () => {
    const s = await setup("only");
    expect(names(await s.gateway.listTools(who(["approver"]), "req-00000001"))).toContain("approve_script");
    expect(names(await s.gateway.listTools(who(["ops"]), "req-00000001"))).not.toContain("approve_script");
  });

  it("an identity with no connector grant sees no Code Mode tools", async () => {
    const s = await setup("only");
    expect(await s.gateway.listTools(who([]), "req-00000001")).toEqual([]);
  });

  it("execute's description names only the namespaces the identity may use", async () => {
    const s = await setup("only");
    const exec = (await s.gateway.listTools(who(["reader"]), "req-00000001")).find((t) => t.name === "execute")!;
    expect(exec.description).toContain("alpha (2 read)");
    expect(exec.description).not.toContain("beta");
  });

  it("a connector tool named like a Code Mode tool fails init", async () => {
    const pool = new BackendPool([spec("alpha")], (s) => backend(s, [tool("execute", "read")], { calls: [] }), { idleMs: 1000, maxPerUserChildren: 1 });
    const gw = new Gateway(pool, parsePolicy(POLICY, ["alpha", "beta"]), new AuditLogger({ sink: () => {} }), { codeMode: "add" });
    await expect(gw.init()).rejects.toThrow(/clashes with a Code Mode tool/);
  });
});

describe("search", () => {
  it("returns the matching function as a signature, ranked first", async () => {
    const s = await setup("only");
    const out = text(await s.gateway.callTool(who(["ops"]), "search", { query: "disable user" }, "req-00000001"));
    expect(out.split("\n\n")[0]).toContain("alpha.userDisable(");
    expect(out).toContain("planned, needs apply_writes");
  });

  it("does not show connectors the identity has no grant on", async () => {
    const s = await setup("only");
    const out = text(await s.gateway.callTool(who(["ops"]), "search", { query: "secrets" }, "req-00000001"));
    expect(out).not.toContain("beta");
  });
});

describe("execute", () => {
  it("runs code, calls the backend once through the policy path, and audits it with via codemode", async () => {
    const s = await setup("only", { pii: false });
    const r = await s.gateway.callTool(
      who(["ops"]),
      "execute",
      { code: "const u = await alpha.usersList({}); return u.filter(x => x.active).map(x => x.id);" },
      "req-00000042",
    );
    expect(r.isError).toBeUndefined();
    expect(json(r)).toMatchObject({ result: [1], calls: 1 });
    expect(s.rec.calls).toEqual([{ connector: "alpha", name: "alpha_users_list", args: {} }]);
    const call = s.events().find((e) => e.event === "tool_call")!;
    expect(call).toMatchObject({ tool: "alpha_users_list", decision: "allow", outcome: "ok", via: "codemode", request_id: "req-00000042" });
    const exec = s.events().find((e) => e.event === "codemode_execute")!;
    expect(exec).toMatchObject({ calls: 1, planned: 0, outcome: "ok", request_id: "req-00000042" });
    expect(exec.code_hmac).toMatch(/^[0-9a-f]{64}$/);
  });

  it("a connector without a grant is not in the sandbox, and tools.call on it is denied and audited", async () => {
    const s = await setup("only");
    const r = await s.gateway.callTool(
      who(["ops"]),
      "execute",
      { code: "const seen = typeof beta; try { await tools.call('beta_secrets_list', {}); return 'leaked'; } catch (e) { return [seen, e.message]; }" },
      "req-00000043",
    );
    expect(json(r).result).toEqual(["undefined", "Access denied: beta_secrets_list (no_grant)"]);
    expect(s.rec.calls).toEqual([]);
    expect(s.events().find((e) => e.event === "tool_call")).toMatchObject({ tool: "beta_secrets_list", decision: "deny", reason: "no_grant", via: "codemode" });
  });

  it("code inside execute cannot call execute or apply_writes", async () => {
    const s = await setup("only");
    const r = await s.gateway.callTool(
      who(["ops"]),
      "execute",
      { code: "try { await tools.call('execute', { code: 'return 1' }); } catch (e) { return e.message; }" },
      "req-00000044",
    );
    expect(json(r).result).toBe("Unknown tool: execute");
  });

  it("a write inside execute does not reach the backend; it returns a plan that apply_writes runs once", async () => {
    const s = await setup("only", { pii: false });
    const ops = who(["ops"]);
    const r = await s.gateway.callTool(ops, "execute", { code: "return await alpha.userDisable({ id: 2 });" }, "req-00000045");
    const out = json(r) as { result: unknown; plan: { plan_id: string; steps: Array<{ tool: string; args: unknown }> } };
    expect(out.result).toEqual({ planned: true, step: 1, tool: "alpha_user_disable" });
    expect(out.plan.steps).toEqual([{ step: 1, tool: "alpha_user_disable", args: { id: 2 } }]);
    expect(s.rec.calls).toEqual([]);
    expect(s.events().find((e) => e.event === "tool_call")).toMatchObject({ outcome: "planned", decision: "allow", via: "codemode" });

    // Another user, or the same user from another client, cannot apply it.
    const other = await s.gateway.callTool(who(["ops"], "u2"), "apply_writes", { plan_id: out.plan.plan_id }, "req-00000046");
    expect(other.isError).toBe(true);
    const otherClient = await s.gateway.callTool(who(["ops"], "u1", "cli-2"), "apply_writes", { plan_id: out.plan.plan_id }, "req-00000047");
    expect(otherClient.isError).toBe(true);
    expect(s.rec.calls).toEqual([]);

    const applied = await s.gateway.callTool(ops, "apply_writes", { plan_id: out.plan.plan_id }, "req-00000048");
    expect(applied.isError).toBeUndefined();
    expect(s.rec.calls).toEqual([{ connector: "alpha", name: "alpha_user_disable", args: { id: 2 } }]);
    expect(s.events().filter((e) => e.event === "tool_call" && e.via === "codemode_apply")).toHaveLength(1);

    const again = await s.gateway.callTool(ops, "apply_writes", { plan_id: out.plan.plan_id }, "req-00000049");
    expect(again.isError).toBe(true);
    expect(s.rec.calls).toHaveLength(1);
  });

  it("a write the role may not make is denied inside execute and never planned", async () => {
    const s = await setup("only");
    const r = await s.gateway.callTool(
      who(["reader"]),
      "execute",
      { code: "try { await tools.call('alpha_user_disable', { id: 1 }); } catch (e) { return e.message; }" },
      "req-00000050",
    );
    expect(json(r)).not.toHaveProperty("plan");
    expect(json(r).result).toBe("Access denied: alpha_user_disable (effect_not_granted:write)");
    expect(s.events().find((e) => e.event === "tool_call")).toMatchObject({ decision: "deny", via: "codemode" });
  });

  it("PII comes back as placeholders, and a placeholder in later code reaches the backend as the real value", async () => {
    const s = await setup("only");
    const ops = who(["ops"]);
    const first = json(await s.gateway.callTool(ops, "execute", { code: "const u = await alpha.usersList({}); return u[0];" }, "req-00000051"));
    expect(first.result).toEqual({ id: 1, displayName: "[NAME_1]", email: "[EMAIL_1]", active: true });
    expect(JSON.stringify(first)).not.toContain("pat@example.com");

    const second = json(await s.gateway.callTool(ops, "execute", { code: "const u = await alpha.userGet({ email: '[EMAIL_1]' }); return u.id;" }, "req-00000052"));
    expect(second.result).toBe(1);
    expect(s.rec.calls.at(-1)).toEqual({ connector: "alpha", name: "alpha_user_get", args: { email: "pat@example.com" } });
  });

  it("placeholders do not resolve for another user", async () => {
    const s = await setup("only");
    await s.gateway.callTool(who(["ops"]), "execute", { code: "return (await alpha.usersList({}))[0];" }, "req-00000053");
    await s.gateway.callTool(who(["ops"], "u2"), "execute", { code: "try { return await alpha.userGet({ email: '[EMAIL_1]' }); } catch (e) { return 'no'; }" }, "req-00000054");
    expect(s.rec.calls.at(-1)?.args).toEqual({ email: "[EMAIL_1]" });
  });

  it("audit lines carry no code, arguments or results", async () => {
    const s = await setup("only");
    await s.gateway.callTool(who(["ops"]), "execute", { code: "const r = await tools.call('alpha_user_disable', { id: 'ARG-SECRET' }); return 'CODE-SECRET';" }, "req-00000055");
    await s.gateway.callTool(who(["ops"]), "execute", { code: "return await alpha.usersList({});" }, "req-00000056");
    const all = s.lines.join("\n");
    for (const secret of ["CODE-SECRET", "ARG-SECRET", "RESULT-SECRET-TEXT", "pat@example.com"]) expect(all).not.toContain(secret);
  });

  it("an error inside the code comes back as isError with the message", async () => {
    const s = await setup("only");
    const r = await s.gateway.callTool(who(["ops"]), "execute", { code: "throw new Error('boom for pat@example.com')" }, "req-00000057");
    expect(r.isError).toBe(true);
    expect(json(r).error).toBe("Error: boom for [EMAIL_1]");
    expect(s.events().find((e) => e.event === "codemode_execute")).toMatchObject({ outcome: "error" });
  });

  it("needs exactly one of code or script", async () => {
    const s = await setup("only");
    expect((await s.gateway.callTool(who(["ops"]), "execute", {}, "req-00000058")).isError).toBe(true);
    expect((await s.gateway.callTool(who(["ops"]), "execute", { code: "1", script: "x" }, "req-00000059")).isError).toBe(true);
  });

  it("direct calls by tool name still work in only mode", async () => {
    const s = await setup("only");
    const r = await s.gateway.callTool(who(["ops"]), "alpha_user_get", { email: "pat@example.com" }, "req-00000060");
    expect(r.isError).toBeUndefined();
    expect(s.rec.calls).toHaveLength(1);
  });
});

describe("saved scripts", () => {
  const CODE = "const u = await alpha.usersList({}); return u.filter(x => x.active === params.active).length;";

  it("a draft does not run; once approved with the reviewed sha256 it runs by name with params", async () => {
    const s = await setup("only", { scripts: true });
    const saved = json(await s.gateway.callTool(who(["ops"]), "save_script", { name: "count-users", description: "Count users by active flag", code: CODE }, "req-00000070"));
    expect(saved).toMatchObject({ saved: "count-users", status: "draft" });

    const draftRun = await s.gateway.callTool(who(["ops"]), "execute", { script: "count-users", params: { active: true } }, "req-00000071");
    expect(draftRun.isError).toBe(true);

    const denied = await s.gateway.callTool(who(["ops"]), "approve_script", { name: "count-users", sha256: saved.sha256 }, "req-00000072");
    expect(text(denied)).toMatch(/^Access denied: approve_script/);
    expect(s.events().find((e) => e.event === "codemode_script" && e.decision === "deny")).toMatchObject({ script: "count-users" });

    const wrong = await s.gateway.callTool(who(["approver"]), "approve_script", { name: "count-users", sha256: "0".repeat(64) }, "req-00000073");
    expect(wrong.isError).toBe(true);

    const ok = await s.gateway.callTool(who(["approver"]), "approve_script", { name: "count-users", sha256: saved.sha256 }, "req-00000074");
    expect(ok.isError).toBeUndefined();

    const run = json(await s.gateway.callTool(who(["ops"]), "execute", { script: "count-users", params: { active: false } }, "req-00000075"));
    expect(run.result).toBe(1);
    expect(s.events().find((e) => e.event === "codemode_execute" && e.script === "count-users")).toBeDefined();

    const found = text(await s.gateway.callTool(who(["ops"]), "search", { query: "count users" }, "req-00000076"));
    expect(found).toContain("script count-users");
  });

  it("save_script is refused when no scripts folder is set", async () => {
    const s = await setup("only");
    const r = await s.gateway.callTool(who(["ops"]), "save_script", { name: "x-y", description: "d", code: "return 1" }, "req-00000077");
    expect(text(r)).toMatch(/turned off/);
  });
});
