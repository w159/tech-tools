import { mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import type { Tool } from "@modelcontextprotocol/sdk/types.js";
import { tool } from "../test-fixtures/helpers.js";
import { PiiVault, PiiVaults } from "./pii.js";
import { runSandboxed } from "./sandbox.js";
import { ScriptStore } from "./scripts.js";
import { buildFunctions, functionNameOf, guestPrelude, namespaceOf, renderFunction } from "./sdk.js";
import { search } from "./search.js";

const CATALOG = new Map<string, Tool[]>([
  [
    "ninjaone",
    [
      {
        ...tool("ninjaone_devices_list", "read"),
        description: "List devices with last contact time",
        inputSchema: { type: "object", properties: { org: { type: "number", description: "organization id" }, df: { type: "string" } }, required: ["org"] },
      },
      { ...tool("ninjaone_device_reboot", "destructive"), description: "Reboot a device" },
      { ...tool("ninjaone_organizations_list", "read"), description: "List organizations" },
    ],
  ],
  ["knowbe4", [{ ...tool("knowbe4_users_list", "read"), description: "Users with phish prone percentage" }]],
  ["palo-alto", [{ ...tool("palo_alto_delete", "read"), description: "x" }]],
]);

describe("sdk", () => {
  const fns = buildFunctions(CATALOG);

  it("names namespaces and functions as camelCase without the connector prefix", () => {
    expect(fns.map((f) => `${namespaceOf(f.connector)}.${f.fn}`)).toEqual([
      "ninjaone.devicesList",
      "ninjaone.deviceReboot",
      "ninjaone.organizationsList",
      "knowbe4.usersList",
      "paloAlto.delete_",
    ]);
    expect(functionNameOf("x", "x_9lives")).toBe("t9lives");
  });

  it("renders a TypeScript signature from the input schema with the write note", () => {
    const sig = renderFunction(fns[0]!, "signatures");
    expect(sig).toContain("ninjaone.devicesList(args: {");
    expect(sig).toContain("org: number");
    expect(sig).toContain("df?: string");
    expect(renderFunction(fns[1]!, "signatures")).toContain("destructive - planned, needs apply_writes");
    expect(renderFunction(fns[0]!, "names")).toBe("ninjaone.devicesList  [read] List devices with last contact time");
  });

  it("the guest prelude installs frozen namespaces that call __gw_call with the vendor tool name", () => {
    const pre = guestPrelude(fns);
    expect(pre).toContain('"devicesList": __mk("ninjaone_devices_list")');
    expect(pre).toContain('globalThis["paloAlto"] = Object.freeze(');
  });
});

describe("search", () => {
  const fns = buildFunctions(CATALOG);

  it("ranks the matching tool first", () => {
    const out = search(fns, [], { query: "phish prone users" });
    expect(out.split("\n\n")[0]).toContain("knowbe4.usersList");
  });

  it("filters by connector", () => {
    const out = search(fns, [], { query: "list", connector: "knowbe4", detail: "names" });
    expect(out).not.toContain("ninjaone");
  });

  it("no query gives an overview per connector", () => {
    const out = search(fns, [], {});
    expect(out.split("\n")[0]).toBe("5 functions in 3 connectors. Search with a query to get signatures.");
    expect(out).toContain("ninjaone: 3 (2 read, 1 write)");
  });

  it("says so when nothing matches", () => {
    expect(search(fns, [], { query: "zzzqqq" })).toMatch(/^No functions match/);
  });
});

describe("pii", () => {
  it("replaces emails, phones and SSNs in text, the same value with the same placeholder", () => {
    const v = new PiiVault();
    expect(v.tokenizeText("mail a@b.com or A@B.com, call 555-123-4567, ssn 123-45-6789")).toBe(
      "mail [EMAIL_1] or [EMAIL_1], call [PHONE_1], ssn [SSN_1]",
    );
  });

  it("replaces whole values under name keys and round-trips", () => {
    const v = new PiiVault();
    const t = v.tokenize({ firstName: "Pat", lastName: "Lee", name: "Laptop-7", address: "10.0.0.4", home: { address: "1 Main St" } });
    expect(t).toEqual({ firstName: "[NAME_1]", lastName: "[NAME_2]", name: "Laptop-7", address: "10.0.0.4", home: { address: "[ADDRESS_1]" } });
    expect(v.detokenize(t)).toEqual({ firstName: "Pat", lastName: "Lee", name: "Laptop-7", address: "10.0.0.4", home: { address: "1 Main St" } });
  });

  it("detokenizeCode escapes quotes so a value cannot break out of a string literal", () => {
    const v = new PiiVault();
    const tok = v.placeholder("NAME", "O'Brien \"x\" `y` ${z}");
    const code = v.detokenizeCode(`return '${tok}'`);
    expect(code).toBe(`return 'O\\'Brien \\"x\\" \\\`y\\\` \\\${z}'`);
    expect(new Function(code)()).toBe("O'Brien \"x\" `y` ${z}");
  });

  it("vaults are per user", () => {
    const vs = new PiiVaults();
    vs.for("a").placeholder("EMAIL", "x@y.com");
    expect(vs.for("b").resolve("[EMAIL_1]")).toBeUndefined();
    expect(vs.for("a").resolve("[EMAIL_1]")).toBe("x@y.com");
  });
});

describe("sandbox", () => {
  const bridge = async (t: string, a: Record<string, unknown>) => ({ t, a });

  it("accepts TypeScript annotations and returns the value", async () => {
    const r = await runSandboxed({ code: "const n: number = 2; return n + 1;", prelude: "", bridge });
    expect(r).toMatchObject({ ok: true, value: 3 });
  });

  it("has no file system, network, process or timers", async () => {
    const r = await runSandboxed({
      code: "return [typeof require, typeof process, typeof fetch, typeof setTimeout, typeof XMLHttpRequest, typeof WebAssembly];",
      prelude: "",
      bridge,
    });
    expect(r.value).toEqual(["undefined", "undefined", "undefined", "undefined", "undefined", "undefined"]);
  });

  it("stops a busy loop at the time limit", async () => {
    const r = await runSandboxed({ code: "while (true) {}", prelude: "", bridge, limits: { timeoutMs: 300 } });
    expect(r.ok).toBe(false);
    expect(r.error).toMatch(/time limit/);
  });

  it("stops a runaway allocation as out of memory", async () => {
    const r = await runSandboxed({
      code: "const a = []; while (true) a.push({ n: a.length, s: 'row-' + a.length });",
      prelude: "",
      bridge,
      limits: { memoryBytes: 8 * 1024 * 1024, timeoutMs: 10_000 },
    });
    expect(r.ok).toBe(false);
    expect(r.error).toMatch(/out of memory/i);
  });

  it("enforces the call limit", async () => {
    const r = await runSandboxed({
      code: "for (let i = 0; i < 10; i++) await __gw_call('t', '{}'); return 'done';",
      prelude: "",
      bridge,
      limits: { maxCalls: 3 },
    });
    expect(r.ok).toBe(false);
    expect(r.error).toMatch(/call limit reached \(3/);
  });

  it("refuses a result over the size cap and tells the model to filter", async () => {
    const r = await runSandboxed({ code: "return 'x'.repeat(5000);", prelude: "", bridge, limits: { maxResultBytes: 1000 } });
    expect(r.ok).toBe(false);
    expect(r.error).toMatch(/filter, aggregate or slice/);
  });

  it("a rejected bridge call is a catchable error in the guest", async () => {
    const r = await runSandboxed({
      code: "try { await __gw_call('t', '{}'); } catch (e) { return e.message; }",
      prelude: "",
      bridge: async () => {
        throw new Error("denied");
      },
    });
    expect(r.value).toBe("denied");
  });
});

describe("script store", () => {
  const dirs: string[] = [];
  afterEach(() => {
    for (const d of dirs.splice(0)) rmSync(d, { recursive: true, force: true });
  });
  const tmp = (): string => {
    const d = mkdtempSync(join(tmpdir(), "cm-store-"));
    dirs.push(d);
    return d;
  };

  it("approve moves the draft to approved and removes the draft", () => {
    const d = tmp();
    const store = new ScriptStore({ dir: d });
    const draft = store.saveDraft({ name: "stale-devices", description: "Stale devices", code: "return 1", savedBy: "a@x" });
    expect(store.runnable()).toEqual([]);
    const ok = store.approve("stale-devices", "b@x", draft.sha256);
    expect(ok).toMatchObject({ status: "approved", approvedBy: "b@x", savedBy: "a@x" });
    expect(readdirSync(join(d, "drafts"))).toEqual([]);
    // The file keeps its header comments; the code runs as written.
    expect(store.get("stale-devices")?.code).toMatch(/^\/\/ codemode: stale-devices\n[\s\S]*\nreturn 1\n$/);
  });

  it("refuses a draft that changed after review", () => {
    const d = tmp();
    const store = new ScriptStore({ dir: d });
    const draft = store.saveDraft({ name: "abc", description: "d", code: "return 1", savedBy: "a" });
    writeFileSync(join(d, "drafts", "abc.js"), "// codemode: abc\n// description: d\nreturn 2\n");
    expect(() => store.approve("abc", "b", draft.sha256)).toThrow(/changed since it was reviewed/);
  });

  it("loads shipped scripts read-only and refuses bad names", () => {
    const shipped = tmp();
    writeFileSync(join(shipped, "count.js"), "// codemode: count\n// description: Count things\nreturn 3\n");
    const store = new ScriptStore({ shippedDirs: [shipped] });
    expect(store.get("count")).toMatchObject({ source: "shipped", status: "approved" });
    expect(() => new ScriptStore({ dir: tmp() }).saveDraft({ name: "Bad Name", description: "d", code: "1", savedBy: "a" })).toThrow();
  });
});
