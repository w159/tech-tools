// core.ts: the four Atlas pillars as one pure model, read from the run scratch both harnesses write.
//   contract  - the operating contract: reply headers that matched, done items that carry evidence, open gates
//   verdicts  - the adversarial ledger: worker claims (STATUS: DONE reports) against verifier verdicts (findings.json)
//   offload   - context kept out of the lead: each tmux worker's context growth past its brief vs the report it sent back
//   routes    - route: class/effort -> scope-matrix seats -> the model each worker actually ran, per transport
//               (`tmux` team records, `in-process` Agent/Task dispatches when the caller hands them in)
// Pure: strings in, plain values out (no `$`, no Node), so the Claude band, the pane, /atlas-core and the omp
// mission panel all render the same numbers. Plan: docs/plans/2026-10-27_atlas-core-mods.md.
import type { TodoItem } from "../contract";
import { planBasis } from "./todos";

export type VerdictStatus = "verified" | "rejected" | "needs-evidence";
export type Verdict = {
  id: string;
  status: VerdictStatus;
  title: string;
  by: string;
  at: number;
  evidence: string;
};
export type Claim = {
  owner: string;
  role: string;
  status: "DONE" | "PARTIAL" | "FAILED" | "BLOCKED";
  at: number;
  matched: string | null;
};
export type Offload = {
  name: string;
  role: string;
  model: string | null;
  brief: number;
  peak: number;
  kept: number;
  returned: number;
  /** Dollars of total_cost_usd, only for a worker billed per token (billing "api"); null otherwise. */
  costUsd: number | null;
  finished: boolean;
  /** "api": the init event names an API key source; "plan": a plan login (apiKeySource "none") or no init event,
   * where total_cost_usd is an API-price estimate and nothing is charged. */
  billing?: "api" | "plan";
};
export type Seat = {
  role: string;
  /** Matrix `seat` label: tells two seats of one role (e.g. a haiku inventory seat and a sonnet privilege seat) apart. */
  seat?: string;
  count: number;
  model: string;
  effort: string;
  ran: string[];
};
/** How the lead ran the route's workers: a tmux team (spawn-team record) or in-process Agent/Task dispatches. */
export type Transport = "tmux" | "in-process";
export type Route = {
  teamId: string;
  name: string;
  cls: string;
  effort: string;
  isolation: string;
  maxParallel: number;
  seats: Seat[];
  drift: string[];
  /** Always set by this module; optional only so older persisted CoreState rows (no field) still type as Route. A row without it reads `transport unknown`, never tmux. */
  transport?: Transport;
};
export type Tally = { ok: number; total: number };

/** Stop's open-item count over the board store (scripts/atlas_todo.py open_items): rows not archived, not a human's manual note,
 * stamped with this session, not completed. Dispatch rows count (Stop counts the gamma dispatch row the Board folds away), so the
 * band's plan `todo n/m` plus this count is how a screen shows what Stop will refuse on. `sessionId` absent: the caller has scoped the rows. */
export const openItems = <T extends object>(items: readonly T[], sessionId?: string): T[] =>
  items.filter((it) => {
    const r = it as { archived?: boolean; origin?: string; session_id?: string; status?: string };
    return !r.archived && r.origin !== "manual" && r.status !== "completed" && (sessionId === undefined || r.session_id === sessionId);
  });
export const openWork = (items: readonly object[], sessionId?: string): number => openItems(items, sessionId).length;

export type CoreModel = {
  contract: {
    header: Tally;
    evidence: Tally;
    /** Stop's open-item count (openWork): rows the store still holds open, dispatch rows included. */
    open: number;
    openGates: number;
    verifiedDone: Tally;
  };
  verdicts: Verdict[];
  claims: Claim[];
  ledger: {
    verified: number;
    refuted: number;
    pending: number;
    claimed: number;
    unchecked: number;
  };
  offload: {
    workers: Offload[];
    kept: number;
    returned: number;
    ratio: number | null;
  };
  routes: Route[];
  /** True when the caller handed in the in-process dispatches, so `routes` covers them; absent or false: tmux only. */
  inProcess?: boolean;
};

export type ReportNote = { owner: string; text: string; at: number };
/** One in-process Agent/Task dispatch as the worker cards hold it (orchestration SpawnMeta). */
export type Dispatch = { name?: string; type?: string; scope?: string; model?: string; at?: number };
export type CoreInput = {
  findings: string;
  teams: { name: string; text: string }[];
  matrix: string;
  logs: Record<string, string>;
  reports: ReportNote[];
  todos: readonly TodoItem[];
  /** The session the rows belong to; `contract.open` counts only its rows. Absent: the rows are already this run's. */
  sessionId?: string;
  header: Tally;
  openGates: number;
  /** This session's channels (board, `lead-<sid6>`): when given, only team records on one of them are routes, and only
   * logs of their members (or of `dispatches`) are worker offload rows. Absent: every record and log counts. */
  channels?: readonly string[];
  /** This session's in-process dispatches; when given they become `in-process` routes. */
  dispatches?: readonly Dispatch[];
  /** Session start (epoch ms). findings.json and the board are all-time, so without this the ledger shows every refuted
   * row since the file began. Given: only findings verified at or after it count and list (an undated row cannot be
   * placed in the session, so it is left out), and only reports at or after it are claims. Absent: every row counts
   * (the caller has scoped the input). */
  since?: number;
};

/** Roles whose STATUS: DONE is a claim another model must check; judges (verifier, critics, auditors) are not. */
const CLAIMANTS = new Set([
  "implementer",
  "runner",
  "test-engineer",
  "docs-curator",
]);
const STATUS_RE = /^STATUS:\s*(DONE|PARTIAL|FAILED|BLOCKED)\b/m;
const VERDICTS: readonly VerdictStatus[] = [
  "verified",
  "rejected",
  "needs-evidence",
];

const num = (v: unknown): number =>
  typeof v === "number" && Number.isFinite(v) ? v : 0;
const str = (v: unknown): string => (typeof v === "string" ? v : "");
/** A parsed JSON value as a plain object (arrays included, as `typeof` says), else null. */
const rec = (v: unknown): Record<string, unknown> | null =>
  v && typeof v === "object" ? (v as Record<string, unknown>) : null;
const parse = (text: string): unknown => {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
};

/** `implementer-0278` -> `implementer`, `docs-curator-2` -> `docs-curator`: the name less a trailing tag that has a
 * digit in it (`impl-auth` keeps its name; the team record's role wins over this guess wherever there is one). */
export const roleOfName = (name: string): string =>
  name.replace(/-(?=[0-9a-z]*\d)[0-9a-z]{1,6}$/i, "") || name;

// ---- verdicts ---------------------------------------------------------------------------

/** findings.json rows with a known verdict status; anything else in the file is ignored, a bad file reads as none. */
export function parseFindings(text: string): Verdict[] {
  const doc = parse(text);
  if (!Array.isArray(doc)) return [];
  return doc.flatMap((r: any): Verdict[] => {
    if (!r || typeof r !== "object" || !VERDICTS.includes(r.status)) return [];
    const ev = Array.isArray(r.evidence)
      ? r.evidence.map(str).filter(Boolean).join("; ")
      : str(r.evidence);
    const at = Date.parse(str(r.verified_at));
    return [
      {
        // batch-style entries carry `batch` and `claim` instead of `id` and `title`
        id: String(r.id ?? "") || str(r.batch),
        status: r.status,
        title: str(r.title) || str(r.claim),
        by: str(r.verified_by) || "verifier",
        at: Number.isNaN(at) ? 0 : at,
        evidence: ev,
      },
    ];
  });
}

/** One finding per id, by its latest entry: findings.json is append-only, so a later `verified_at` (else a later
 * position) wins. Entries with no id are kept apart (they cannot be told from each other). Order = append order. */
function latestPerId(all: readonly Verdict[]): Verdict[] {
  const byId = new Map<string, Verdict>();
  const anon: Verdict[] = [];
  for (const v of all) {
    if (v.id === "") { anon.push(v); continue; }
    const prev = byId.get(v.id);
    if (prev && v.at !== 0 && v.at < prev.at) continue;
    byId.delete(v.id); // re-insert so the map keeps the latest entry's position
    byId.set(v.id, v);
  }
  return [...byId.values(), ...anon];
}

/** Claims from report notes, oldest first: one per claimant report with a STATUS line. */
export function claimsOf(reports: readonly ReportNote[], roles: Record<string, string> = {}): (Claim & { text?: string })[] {
  return reports
    .map((r) => ({ r, role: roles[r.owner] ?? roleOfName(r.owner), m: STATUS_RE.exec(r.text) }))
    .filter((x) => x.m && CLAIMANTS.has(x.role))
    .map(({ r, role, m }) => ({
      owner: r.owner,
      role,
      status: m![1] as Claim["status"],
      at: r.at,
      matched: null as string | null,
      text: r.text,
    }))
    .sort((a, b) => a.at - b.at);
}

/** Whole-token, case-insensitive match of a verdict id inside a report text. */
const mentionRe = (id: string): RegExp =>
  new RegExp(`(?<![\\w-])${id.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w-])`, "i");

/** A verdict checks the earliest unchecked DONE claim at or before it whose report names the verdict id.
 * Only a verdict whose id no DONE claim names falls back to time order (first unused claim at or before it);
 * a verdict whose id is named only by already-checked claims checks nothing. */
export function pairClaims(
  claims: readonly (Claim & { text?: string })[],
  verdicts: readonly Verdict[],
): Claim[] {
  const out: Claim[] = claims.map(({ text: _t, ...c }) => ({ ...c }));
  const sorted = [...verdicts].sort((a, b) => a.at - b.at);
  const res = new Map<string, RegExp>(); // one RegExp per verdict id, not per verdict x claim
  const named = (v: Verdict, i: number): boolean => {
    if (v.id === "" || claims[i]!.status !== "DONE") return false;
    let re = res.get(v.id);
    if (!re) res.set(v.id, (re = mentionRe(v.id)));
    return re.test(claims[i]!.text ?? "");
  };
  const fallback: Verdict[] = [];
  for (const v of sorted) {
    if (!claims.some((_, i) => named(v, i))) {
      fallback.push(v);
      continue;
    }
    const i = out.findIndex((c, k) => named(v, k) && c.matched === null && c.at <= v.at);
    if (i >= 0) out[i]!.matched = v.id;
  }
  for (const v of fallback) {
    const i = out.findIndex((c) => c.status === "DONE" && c.matched === null && c.at <= v.at);
    if (i >= 0) out[i]!.matched = v.id;
  }
  return out;
}

// ---- offload ------------------------------------------------------------------------------

type Usage = Record<string, unknown>;
/** Context one model call held: claude's input + cache read + cache write, or omp's input + cacheRead + cacheWrite. */
const ctxOf = (u: Usage): number =>
  num(u.input_tokens) +
  num(u.cache_read_input_tokens) +
  num(u.cache_creation_input_tokens) +
  num(u.input) +
  num(u.cacheRead) +
  num(u.cacheWrite);

/** The model that cost the most in a claude `result` event's modelUsage. */
function topModel(modelUsage: unknown): string | null {
  if (!modelUsage || typeof modelUsage !== "object") return null;
  const rows = Object.entries(modelUsage as Record<string, Usage>).sort(
    (a, b) => num(b[1].costUSD) - num(a[1].costUSD),
  );
  return rows[0]?.[0] ?? null;
}

/** One worker's offload from its pane log (claude stream-json or omp --mode json) and the report it returned.
 * brief: the first call's context (system prompt + brief, which the lead already holds); kept: what the worker read
 * past that; returned: the report's size in tokens (chars / 4, the usual estimate). */
export function offloadOf(name: string, log: string, report: string, role = roleOfName(name)): Offload {
  const calls = new Map<string, number>();
  let model: string | null = null;
  let cost: number | null = null;
  let billed = false;
  let finished = false;
  for (const line of log.split("\n")) {
    if (!line.startsWith("{")) continue;
    const e = rec(parse(line));
    if (!e) continue;
    const msg = rec(e.message);
    if (e.type === "assistant" && msg?.usage)
      calls.set(String(msg.id ?? calls.size), ctxOf(rec(msg.usage) ?? {}));
    if (e.type === "message_end" && msg?.role === "assistant" && msg.usage)
      calls.set(`omp-${calls.size}`, ctxOf(rec(msg.usage) ?? {}));
    if (msg && typeof msg.model === "string" && msg.model) model = msg.model;
    if (e.type === "system" && e.subtype === "init")
      billed = typeof e.apiKeySource === "string" && e.apiKeySource.trim() !== "" && e.apiKeySource !== "none";
    if (e.type === "result") {
      finished = true;
      cost = typeof e.total_cost_usd === "number" ? e.total_cost_usd : cost;
      model = topModel(e.modelUsage) ?? model;
    }
    if (e.type === "agent_end") finished = true;
  }
  const ctx = [...calls.values()];
  const brief = ctx[0] ?? 0;
  const peak = ctx.length ? Math.max(...ctx) : 0;
  return {
    name,
    role,
    model,
    brief,
    peak,
    kept: Math.max(0, peak - brief),
    returned: Math.ceil(report.length / 4),
    // a plan login still gets a total_cost_usd estimate: dollars only when billed per token
    costUsd: billed ? cost : null,
    finished,
    billing: billed ? "api" : "plan",
  };
}

// ---- routes -------------------------------------------------------------------------------

/** `claude-sonnet-5-5` ran a `sonnet` seat; `anthropic/claude-opus-5-5` ran `opus`. `inherit` matches anything. */
const ranAs = (seat: string, ran: string): boolean =>
  seat === "inherit" || ran.toLowerCase().includes(seat.toLowerCase());

function seatsOf(
  matrix: any,
  cls: string,
  effort: string,
): Omit<Seat, "ran">[] {
  const c =
    matrix?.classes?.[matrix?.class_aliases?.[cls] ?? cls]?.[
      matrix?.effort_aliases?.[effort] ?? effort
    ];
  if (!Array.isArray(c?.team)) return [];
  return c.team.map((s: any) => ({
    role: str(s.role),
    ...(str(s.seat) ? { seat: str(s.seat) } : {}),
    count: num(s.count) || 1,
    model: str(s.model) || "inherit",
    effort: str(s.effort) || effort,
  }));
}

/** What a team that ran differently from its plan did, in plain words a person can act on (critique 17 A6): `3 explorers ran, the plan said 1`; a seat that ran the planned
 * number on another model reads `1 explorer ran on a model the plan did not name`. The band, the gates tab and the core tab say it the same way. */
export const plannedText = (rt: Pick<Route, 'cls' | 'effort' | 'seats'>): string => {
  const ran = rt.seats.filter((s) => s.ran.length);
  const said = (s: (typeof ran)[number]): string => `${s.ran.length} ${s.role}${s.ran.length === 1 ? '' : 's'}`;
  const sameModel = (s: (typeof ran)[number]): boolean => s.ran.every((x) => x.toLowerCase().includes(s.model.toLowerCase()) || s.model === 'inherit');
  const off = ran.filter((s) => s.ran.length !== s.count || !sameModel(s)); // the seats that differ from the plan; a seat that ran as planned is not news
  const parts = off.map((s) => (s.ran.length !== s.count ? `${said(s)} ran, the plan said ${s.count}` : `${said(s)} ran on a model the plan did not name`));
  return parts.join('; ') || (ran.length ? `ran ${ran.map(said).join(', ')}` : `the planned ${rt.cls} team did not run`);
};

const driftOf = (seats: readonly Seat[]): string[] =>
  seats.flatMap((s) => [
    ...s.ran
      .filter((m) => !ranAs(s.model, m))
      .map((m) => `${s.role} ran ${m}, seat is ${s.model}`),
    // more workers ran than the seat plans: drift whatever the model
    ...(s.ran.length > s.count ? [`${s.role} ran ${s.ran.length}, seat plans ${s.count}`] : []),
  ]);

/** `a/b/lead-01a122` -> `lead-01a122`: channels compare by their last path segment, as the mux team reader does. */
const lastSegment = (channel: unknown): string =>
  typeof channel === "string" ? channel.split("/").pop() ?? "" : "";

const wantedChannels = (channels?: readonly string[]): Set<string> | null =>
  channels ? new Set(channels.map(lastSegment).filter(Boolean)) : null;

/** Names of the members of every team record on `channels`. */
export function channelMembers(teams: readonly { text: string }[], channels: readonly string[]): Set<string> {
  const wanted = wantedChannels(channels)!;
  const out = new Set<string>();
  for (const t of teams) {
    const r = rec(parse(t.text));
    if (!r || !wanted.has(lastSegment(r.channel))) continue;
    for (const m of Array.isArray(r.members) ? r.members : []) out.add(str(rec(m)?.name));
  }
  return out;
}

/** One tmux route per team record: the matrix cell the class/effort picked, and the model each member's log shows it
 * ran. With `channels`, a record on none of them (another session's team) is no route. */
export function routesOf(
  teams: readonly { name: string; text: string }[],
  matrixText: string,
  offload: readonly Offload[],
  channels?: readonly string[],
): Route[] {
  const matrix = parse(matrixText);
  const wanted = wantedChannels(channels);
  const created = (t: { text: string }): number => num(rec(parse(t.text))?.created);
  return [...teams].sort((x, y) => created(x) - created(y)).flatMap((t): Route[] => {
    const r = rec(parse(t.text));
    if (!r || !r.class) return [];
    if (wanted && !wanted.has(lastSegment(r.channel))) return [];
    const members: string[] = Array.isArray(r.members)
      ? r.members.map((m: unknown) => str(rec(m)?.name))
      : [];
    // a labelled seat is matched to the members spawned for that label, so two seats of one role keep their own tier
    const seatOf: Record<string, string> = {};
    for (const m of Array.isArray(r.members) ? r.members : []) {
      const row = rec(m);
      if (row && str(row.name) && str(row.seat)) seatOf[str(row.name)] = str(row.seat);
    }
    const ranBy = (role: string, seat?: string): string[] =>
      offload
        .filter(
          (o) =>
            members.includes(o.name) &&
            o.role === role &&
            o.model &&
            (!seat || seatOf[o.name] === seat),
        )
        .map((o) => o.model!);
    const seats = seatsOf(matrix, str(r.class), str(r.effort)).map((s) => ({
      ...s,
      ran: ranBy(s.role, s.seat),
    }));
    return [
      {
        teamId: str(r.team_id) || t.name.replace(/\.json$/, ""),
        name: str(r.name),
        cls: str(r.class),
        effort: str(r.effort),
        isolation: str(r.isolation),
        maxParallel: num(r.max_parallel) || 1,
        seats,
        drift: driftOf(seats),
        transport: "tmux",
      },
    ];
  });
}

const SCOPE_RE = /^\s*([\w-]+)\/(\w+)\s*$/;
/** The bucket for dispatches with no or a malformed SCOPE: class `-`, effort `-`, no seats. */
const NO_SCOPE = "-/-";

/** One in-process route per SCOPE (`class/effort`) the lead's Agent/Task dispatches carried, in first-dispatch order:
 * the matrix seats for that cell and the model each dispatch of a seat's role ran. A dispatch with no or a malformed
 * SCOPE lands in the `-/-` route (no seats), so every dispatch is represented. */
export function dispatchRoutes(dispatches: readonly Dispatch[], matrixText: string): Route[] {
  const matrix = parse(matrixText);
  const groups = new Map<string, Dispatch[]>();
  for (const d of [...dispatches].sort((a, b) => num(a.at) - num(b.at))) {
    const m = SCOPE_RE.exec(str(d.scope));
    const key = m ? `${m[1]}/${m[2]}` : NO_SCOPE;
    groups.set(key, [...(groups.get(key) ?? []), d]);
  }
  return [...groups.entries()].map(([key, ds]): Route => {
    const [cls, effort] = key.split("/") as [string, string];
    const roleOf = (d: Dispatch): string => str(d.type).replace(/^atlas:/, "") || roleOfName(str(d.name));
    const seats = (key === NO_SCOPE ? [] : seatsOf(matrix, cls, effort)).map((s) => ({
      ...s,
      ran: ds.filter((d) => roleOf(d) === s.role && str(d.model)).map((d) => str(d.model)),
    }));
    return {
      teamId: `in-process:${key}`,
      name: "in-process",
      cls,
      effort,
      isolation: "",
      maxParallel: ds.length,
      seats,
      drift: driftOf(seats),
      transport: "in-process",
    };
  });
}

// ---- assembly -----------------------------------------------------------------------------

const lastReport = (reports: readonly ReportNote[], name: string): string =>
  [...reports].reverse().find((r) => r.owner === name)?.text ?? "";

/** Worker name -> role from every team record's members list. */
function teamRoles(teams: readonly { text: string }[]): Record<string, string> {
  const out: Record<string, string> = {};
  for (const t of teams) {
    const r = rec(parse(t.text));
    for (const m of Array.isArray(r?.members) ? r.members : []) {
      const row = rec(m);
      if (row && str(row.name) && str(row.role)) out[str(row.name)] = str(row.role);
    }
  }
  return out;
}

/** offloadOf per worker, re-run only when its log, report or role changed (the log string is the cached read, so an unchanged log compares by reference). */
const offloadCache = new Map<string, { log: string; report: string; role: string | undefined; out: Offload }>();
const OFFLOAD_CACHE_MAX = 64; // workers come and go all session: evict the oldest-inserted entry past this
function offloadMemo(name: string, log: string, report: string, role: string | undefined): Offload {
  const hit = offloadCache.get(name);
  if (hit && hit.log === log && hit.report === report && hit.role === role) return hit.out;
  const out = offloadOf(name, log, report, role);
  offloadCache.delete(name);
  if (offloadCache.size >= OFFLOAD_CACHE_MAX) offloadCache.delete(offloadCache.keys().next().value as string);
  offloadCache.set(name, { log, report, role, out });
  return out;
}
export function coreModel(input: CoreInput): CoreModel {
  const entries = parseFindings(input.findings);
  const since = input.since;
  // the ledger counts findings, not file entries: one id is one finding, whatever its history. With `since` only this
  // session's findings count: parseFindings reads an unparsable verified_at as 0, so `at >= since` drops undated rows too
  const verdicts = latestPerId(entries).filter((v) => since === undefined || v.at >= since);
  const roles = teamRoles(input.teams);
  // board reports and worker logs are all-time too: `since` scopes the claims, `channels` the workers
  const reports = since === undefined ? input.reports : input.reports.filter((r) => r.at >= since);
  const claims = pairClaims(claimsOf(reports, roles), verdicts);
  const mine = input.channels && channelMembers(input.teams, input.channels);
  const dispatched = new Set((input.dispatches ?? []).map((d) => d.name));
  const workers = Object.keys(input.logs)
    .filter((name) => !mine || mine.has(name) || dispatched.has(name))
    .sort()
    .map((name) => offloadMemo(name, input.logs[name]!, lastReport(reports, name), roles[name]));
  const kept = workers.reduce((n, w) => n + w.kept, 0);
  const returned = workers.reduce((n, w) => n + w.returned, 0);
  // the plan the band counts (planBasis): dispatch rows, advisor notes and stub rows are not done work to hold evidence
  const done = planBasis(input.todos).filter((t) => t.status === "completed");
  const verifiedIds = new Set(
    verdicts.filter((v) => v.status === "verified").map((v) => v.id),
  );
  const claimed = claims.filter((c) => c.status === "DONE").length;
  return {
    contract: {
      header: input.header,
      evidence: {
        ok: done.filter((t) => (t.evidence ?? "").trim() !== "").length,
        total: done.length,
      },
      open: openWork(input.todos, input.sessionId),
      openGates: input.openGates,
      verifiedDone: {
        ok: done.filter((t) => verifiedIds.has(t.id)).length,
        total: done.length,
      },
    },
    verdicts,
    claims,
    ledger: {
      verified: verdicts.filter((v) => v.status === "verified").length,
      refuted: verdicts.filter((v) => v.status === "rejected").length,
      pending: verdicts.filter((v) => v.status === "needs-evidence").length,
      claimed,
      unchecked: claims.filter((c) => c.status === "DONE" && c.matched === null)
        .length,
    },
    offload: {
      workers,
      kept,
      returned,
      ratio: returned > 0 && kept > 0 ? kept / returned : null,
    },
    routes: [
      ...routesOf(input.teams, input.matrix, workers, input.channels),
      ...(input.dispatches ? dispatchRoutes(input.dispatches, input.matrix) : []),
    ],
    inProcess: input.dispatches !== undefined,
  };
}

/** True when there is anything to show: a verdict, a claim, a worker log or a team route. */
export const hasCore = (m: CoreModel | null | undefined): m is CoreModel =>
  !!m &&
  (m.verdicts.length > 0 ||
    m.claims.length > 0 ||
    m.offload.workers.length > 0 ||
    m.routes.length > 0);

/** `58.8k`, `912`, `1.2M`: token counts for one cell. */
export function tok(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(Math.round(n));
}
