import { namespaceOf, renderFunction, type Detail, type SdkFunction } from "./sdk.js";
import type { Script } from "./scripts.js";

// ---------------------------------------------------------------------------
// search: progressive disclosure over the typed SDK.
//
// The model asks for what it needs ("stale devices", "phish prone users") and
// gets back only the matching functions, at the detail it asks for: names
// (one line each), signatures (TypeScript declaration) or full (declaration
// with every parameter documented). Plain keyword scoring: no model, no index
// service, the same query always gives the same answer.
// ---------------------------------------------------------------------------

export interface SearchRequest {
  query?: string;
  connector?: string;
  detail?: Detail;
  limit?: number;
}

const STOP = new Set(["a", "an", "the", "of", "for", "in", "on", "to", "and", "or", "by", "with", "all", "my", "get", "list", "show", "find"]);

// Splits camelCase, snake_case and punctuation into lowercase words, and adds
// a crude singular so "devices" matches "device".
export function words(text: string): string[] {
  const raw = text
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((w) => w.length > 1);
  const out = new Set<string>();
  for (const w of raw) {
    out.add(w);
    if (w.length > 3 && w.endsWith("ies")) out.add(`${w.slice(0, -3)}y`);
    else if (w.length > 3 && w.endsWith("s") && !w.endsWith("ss")) out.add(w.slice(0, -1));
  }
  return [...out];
}

function score(queryWords: string[], name: string, connector: string, description: string): number {
  const nameWords = new Set(words(name));
  const descWords = new Set(words(description));
  const connWords = new Set(words(connector));
  let s = 0;
  let matched = 0;
  for (const q of queryWords) {
    let hit = false;
    if (nameWords.has(q)) {
      s += 3;
      hit = true;
    } else if ([...nameWords].some((w) => w.startsWith(q) || q.startsWith(w))) {
      s += 2;
      hit = true;
    }
    if (connWords.has(q)) {
      s += 2;
      hit = true;
    }
    if (descWords.has(q)) {
      s += 1;
      hit = true;
    }
    if (hit) matched += 1;
  }
  // Prefer entries that cover more of the query over ones that repeat one word.
  return matched === 0 ? 0 : s + matched * 2;
}

function renderScript(script: Script, detail: Detail): string {
  const head = `script ${script.name}  [${script.source === "shipped" ? "shipped" : "approved"}] ${script.description}`;
  if (detail === "names") return head;
  const params = script.params ? `\n  params: ${JSON.stringify(script.params)}` : "";
  return `${head}${params}\n  run with: execute({ script: "${script.name}", params: {...} })`;
}

export function search(
  functions: readonly SdkFunction[],
  scripts: readonly Script[],
  req: SearchRequest,
): string {
  const detail: Detail = req.detail ?? "signatures";
  const limit = Math.min(Math.max(req.limit ?? 10, 1), 50);
  const pool = req.connector
    ? functions.filter((f) => f.connector === req.connector || namespaceOf(f.connector) === req.connector)
    : functions;
  const q = words(req.query ?? "").filter((w) => !STOP.has(w));

  if (q.length === 0) {
    // No query: an overview of what exists, so the model knows where to look.
    const byConnector = new Map<string, SdkFunction[]>();
    for (const f of pool) {
      if (!byConnector.has(f.connector)) byConnector.set(f.connector, []);
      byConnector.get(f.connector)!.push(f);
    }
    const lines = [`${pool.length} functions in ${byConnector.size} connectors. Search with a query to get signatures.`];
    for (const [connector, fns] of byConnector) {
      const reads = fns.filter((f) => f.effect === "read").length;
      const sample = fns.slice(0, 8).map((f) => f.fn).join(", ");
      lines.push(`${namespaceOf(connector)}: ${fns.length} (${reads} read, ${fns.length - reads} write) e.g. ${sample}`);
    }
    if (scripts.length > 0) lines.push(`scripts: ${scripts.map((s) => s.name).join(", ")}`);
    return lines.join("\n");
  }

  type Hit = { score: number; text: string };
  const hits: Hit[] = [];
  for (const f of pool) {
    const sc = score(q, `${f.fn} ${f.tool}`, f.connector, f.description);
    if (sc > 0) hits.push({ score: sc, text: renderFunction(f, detail) });
  }
  if (!req.connector) {
    for (const s of scripts) {
      // A saved script that answers the question beats rebuilding it.
      const sc = score(q, s.name, "script", s.description);
      if (sc > 0) hits.push({ score: sc + 1, text: renderScript(s, detail) });
    }
  }
  hits.sort((a, b) => b.score - a.score);
  const top = hits.slice(0, limit);
  if (top.length === 0) {
    return `No functions match "${req.query}". Call search with no query for an overview of the connectors.`;
  }
  const more = hits.length > top.length ? `\n(${hits.length - top.length} more matches; raise limit or narrow the query)` : "";
  return `${top.map((h) => h.text).join(detail === "names" ? "\n" : "\n\n")}${more}`;
}
