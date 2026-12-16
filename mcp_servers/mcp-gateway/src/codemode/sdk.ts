import type { Tool } from "@modelcontextprotocol/sdk/types.js";
import { effectOf, type Effect } from "../policy.js";

// ---------------------------------------------------------------------------
// Typed SDK generated from each connector's tools/list.
//
// Every vendor tool becomes one function on a per-connector namespace object:
//   ninjaone_devices_list  ->  ninjaone.devicesList(args)
// The TypeScript declaration is documentation for the model (search returns
// it); the sandbox gets a plain JavaScript stub with the same name that calls
// back into the gateway, so every call still passes the policy and the audit.
// ---------------------------------------------------------------------------

export interface SdkFunction {
  connector: string;
  // Vendor tool name as the backend knows it.
  tool: string;
  // Name of the function on the connector namespace.
  fn: string;
  effect: Effect;
  description: string;
  definition: Tool;
}

const RESERVED = new Set([
  "break", "case", "catch", "class", "const", "continue", "debugger", "default", "delete", "do", "else",
  "export", "extends", "finally", "for", "function", "if", "import", "in", "instanceof", "new", "return",
  "super", "switch", "this", "throw", "try", "typeof", "var", "void", "while", "with", "yield", "let",
  "static", "enum", "await", "implements", "package", "protected", "interface", "private", "public",
  "constructor", "prototype", "__proto__", "toString", "valueOf", "hasOwnProperty",
]);

function camel(parts: string[]): string {
  return parts
    .filter((p) => p.length > 0)
    .map((p, i) => (i === 0 ? p.toLowerCase() : p.charAt(0).toUpperCase() + p.slice(1).toLowerCase()))
    .join("");
}

// Namespace identifier for a connector id ("palo-alto" -> "paloAlto").
export function namespaceOf(connector: string): string {
  const id = camel(connector.split(/[^A-Za-z0-9]+/));
  const safe = /^[A-Za-z_$]/.test(id) ? id : `c${id}`;
  return RESERVED.has(safe) ? `${safe}_` : safe;
}

// Function name for a tool: drop the connector prefix, camelCase the rest.
export function functionNameOf(connector: string, tool: string): string {
  const prefixes = [`${connector}_`, `${connector.replace(/-/g, "_")}_`];
  let rest = tool;
  for (const p of prefixes) {
    if (rest.toLowerCase().startsWith(p.toLowerCase()) && rest.length > p.length) {
      rest = rest.slice(p.length);
      break;
    }
  }
  let name = camel(rest.split(/[^A-Za-z0-9]+/));
  if (!name) name = "call";
  if (!/^[A-Za-z_$]/.test(name)) name = `t${name}`;
  return RESERVED.has(name) ? `${name}_` : name;
}

// Builds the function table for a set of connector tool lists. Name clashes
// inside one namespace (two tools that camelCase to the same name) keep the
// first and fall back to the full tool name for the rest.
export function buildFunctions(catalog: ReadonlyMap<string, readonly Tool[]>): SdkFunction[] {
  const out: SdkFunction[] = [];
  for (const [connector, tools] of catalog) {
    const used = new Set<string>();
    for (const tool of tools) {
      let fn = functionNameOf(connector, tool.name);
      if (used.has(fn)) fn = camel(tool.name.split(/[^A-Za-z0-9]+/));
      if (used.has(fn)) continue;
      used.add(fn);
      out.push({
        connector,
        tool: tool.name,
        fn,
        effect: effectOf(tool),
        description: (tool.description ?? "").trim(),
        definition: tool,
      });
    }
  }
  return out;
}

// ---------------------------------------------------------------------------
// JSON Schema -> TypeScript type text (the subset MCP tool schemas use).
// ---------------------------------------------------------------------------

type Schema = Record<string, unknown>;

const IDENT_RE = /^[A-Za-z_$][A-Za-z0-9_$]*$/;

function propKey(name: string): string {
  return IDENT_RE.test(name) ? name : JSON.stringify(name);
}

function literal(v: unknown): string {
  return typeof v === "string" || typeof v === "number" || typeof v === "boolean" || v === null ? JSON.stringify(v) : "unknown";
}

function oneLine(text: string, max = 160): string {
  const t = text.replace(/\s+/g, " ").trim();
  return t.length > max ? `${t.slice(0, max - 3)}...` : t;
}

export function schemaToTs(schema: unknown, indent = "", depth = 0, withDocs = true): string {
  if (!schema || typeof schema !== "object" || depth > 6) return "unknown";
  const s = schema as Schema;
  if (Array.isArray(s.enum) && s.enum.length > 0) return s.enum.map(literal).join(" | ");
  if ("const" in s) return literal(s.const);
  for (const key of ["anyOf", "oneOf"] as const) {
    const variants = s[key];
    if (Array.isArray(variants) && variants.length > 0) {
      return [...new Set(variants.map((v) => schemaToTs(v, indent, depth + 1, withDocs)))].join(" | ");
    }
  }
  if (Array.isArray(s.allOf) && s.allOf.length > 0) {
    return s.allOf.map((v) => schemaToTs(v, indent, depth + 1, withDocs)).join(" & ");
  }
  const type = s.type;
  if (Array.isArray(type)) {
    return type.map((t) => schemaToTs({ ...s, type: t }, indent, depth + 1, withDocs)).join(" | ");
  }
  switch (type) {
    case "string":
      return "string";
    case "integer":
    case "number":
      return "number";
    case "boolean":
      return "boolean";
    case "null":
      return "null";
    case "array": {
      const item = schemaToTs(s.items, indent, depth + 1, withDocs);
      return /[|&]/.test(item) ? `Array<${item}>` : `${item}[]`;
    }
    case "object":
    default: {
      const props = (s.properties ?? {}) as Record<string, unknown>;
      const keys = Object.keys(props);
      if (keys.length === 0) {
        if (type === "object" || s.additionalProperties !== undefined) return "Record<string, unknown>";
        return "unknown";
      }
      const required = new Set(Array.isArray(s.required) ? (s.required as string[]) : []);
      const inner = `${indent}  `;
      const lines = keys.map((k) => {
        const p = (props[k] ?? {}) as Schema;
        const doc = withDocs && typeof p.description === "string" && p.description ? `${inner}/** ${oneLine(p.description)} */\n` : "";
        return `${doc}${inner}${propKey(k)}${required.has(k) ? "" : "?"}: ${schemaToTs(p, inner, depth + 1, withDocs)};`;
      });
      return `{\n${lines.join("\n")}\n${indent}}`;
    }
  }
}

export type Detail = "names" | "signatures" | "full";

// One function as the model sees it in a search result.
export function renderFunction(f: SdkFunction, detail: Detail): string {
  const ns = namespaceOf(f.connector);
  if (detail === "names") return `${ns}.${f.fn}  [${f.effect}] ${oneLine(f.description, 100)}`;
  const withDocs = detail === "full";
  const args = schemaToTs(f.definition.inputSchema ?? { type: "object" }, "", 0, withDocs);
  const argsType = args === "unknown" || args === "Record<string, unknown>" ? "Record<string, unknown>" : args;
  const required = Array.isArray((f.definition.inputSchema as Schema | undefined)?.required)
    && ((f.definition.inputSchema as Schema).required as unknown[]).length > 0;
  const out = f.definition.outputSchema ? schemaToTs(f.definition.outputSchema, "", 0, withDocs) : "unknown";
  const doc = detail === "full" ? f.description : oneLine(f.description, 200);
  const effectNote = f.effect === "read" ? "read" : `${f.effect} - planned, needs apply_writes`;
  return `/** ${doc.replace(/\*\//g, "* /")}\n * effect: ${effectNote}; tool: ${f.tool} */\n${ns}.${f.fn}(args${required ? "" : "?"}: ${argsType}): Promise<${out}>;`;
}

// Plain-JavaScript prelude that installs the namespace objects in the sandbox.
// __gw_call is the only function the host exposes.
export function guestPrelude(functions: readonly SdkFunction[]): string {
  const byNs = new Map<string, Array<[string, string]>>();
  for (const f of functions) {
    const ns = namespaceOf(f.connector);
    if (!byNs.has(ns)) byNs.set(ns, []);
    byNs.get(ns)!.push([f.fn, f.tool]);
  }
  const lines = [
    "const __mk = (tool) => async (args) => { const r = await __gw_call(tool, JSON.stringify(args === undefined ? {} : args)); return JSON.parse(r); };",
  ];
  for (const [ns, fns] of byNs) {
    const body = fns.map(([fn, tool]) => `${JSON.stringify(fn)}: __mk(${JSON.stringify(tool)})`).join(", ");
    lines.push(`globalThis[${JSON.stringify(ns)}] = Object.freeze({ ${body} });`);
  }
  lines.push(
    "globalThis.tools = Object.freeze({ call: (name, args) => __mk(String(name))(args) });",
  );
  return lines.join("\n");
}
