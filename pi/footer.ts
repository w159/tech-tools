// The one footer of Atlas on Pi: project and model, the ctx / 5h / 7d meters beside the spend table, then one line
// of state (branch, phase, agents, proof, header warning, the Atlas facts and other extensions' statuses).
// Layout knobs are shared with the Claude Code statusline (ATLAS_STATUSLINE_CONFIG). Every cell goes through kit's row().
import { execFile } from "node:child_process";
import { readFileSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import type { ContractState } from "./contract.ts";
import { PHASE_TABLE } from "../plugins/atlas/mod/contract-pattern.ts";
import { board, hexOf, type Ink, onBoard, pill, type Row, row, type Segment, space, submitLine } from "./kit.ts";
import { running } from "./runs.ts";
import { phaseOf } from "./statusline.ts";

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Tui = Pick<typeof import("@earendil-works/pi-tui"), "truncateToWidth" | "visibleWidth">;
type Data = { getGitBranch(): string | null; getExtensionStatuses(): ReadonlyMap<string, string> };

const KEY = "atlas";

// ---------- layout knobs (same keys as atlas_statusline.py) ----------
const BAR_STYLES: Record<string, [string, string]> = { lower: ["▅", "▁"], full: ["█", "░"], seg: ["▰", "▱"], line: ["━", "─"] };
const DEFAULTS = { glyphGap: 2, lineGap: 4, colGap: 2, showEffort: true, cwdWidth: 24, modelWidth: 28, barCells: 14, barStyle: "lower", heat: true, detailW: 16, showRight: true, provRows: 3, showCache: true, nameW: 10, extraW: 15 };
type Cfg = typeof DEFAULTS;
const IC = { dir: "📁", model: "👾", ctx: "📚", h5: "⏳", d7: "📅", cost: "💰", prov: "🔌", time: "⏱" };

let cfgCache: { key: string; cfg: Cfg } | undefined;
export function loadCfg(path = process.env.ATLAS_STATUSLINE_CONFIG || join(homedir(), ".omp/agent/usage-statusline.json")): Cfg {
	let key: string;
	try {
		key = `${path}:${statSync(path).mtimeMs}`;
	} catch {
		return DEFAULTS;
	}
	if (cfgCache?.key === key) return cfgCache.cfg;
	const out: any = { ...DEFAULTS };
	try {
		const doc = JSON.parse(readFileSync(path, "utf8"));
		const raw = doc?.widget ?? doc;
		for (const [k, d] of Object.entries(DEFAULTS)) {
			const v = raw?.[k];
			if (typeof d === "number" && Number.isFinite(v)) out[k] = Math.max(0, Math.round(v));
			else if (typeof d === "boolean" && typeof v === "boolean") out[k] = v;
			else if (k === "barStyle" && BAR_STYLES[v]) out[k] = v;
		}
	} catch {
		// unreadable knobs: defaults
	}
	cfgCache = { key, cfg: out };
	return out;
}

// ---------- formatters ----------
const fmtTokens = (t: number) => (t >= 1e6 ? `${(Math.floor(t / 1e5) / 10).toFixed(1)}M` : t >= 1e3 ? `${(Math.floor(t / 100) / 10).toFixed(1)}k` : `${Math.round(t)}`);
const fmtSize = (s: number) => (s >= 1e6 ? `${Math.floor(s / 1e6)}M` : s >= 1e3 ? `${Math.floor(s / 1e3)}k` : `${s}`);
const fmtCost = (c: number) => (c >= 100 ? `$${Math.floor(c)}` : c >= 0.01 ? `$${c.toFixed(2)}` : c === 0 ? "$0.00" : "<$0.01");
function span(seconds: number) {
	if (seconds >= 86400) return `${Math.floor(seconds / 86400)}d${Math.floor((seconds % 86400) / 3600)}h`;
	const m = Math.floor(seconds / 60);
	return m >= 60 ? `${Math.floor(m / 60)}h${m % 60}m` : `${m}m`;
}
const plain = (text: string) =>
	text
		.replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]/g, "")
		.replace(/[\x00-\x1f\x7f]+/g, " ")
		.replace(/ +/g, " ")
		.trim();
const shortModel = (id: string) => id.split("/").pop()!.replace(/-\d{8}$/, "");

// ---------- rate limits (Anthropic unified headers) ----------
type Win = { pct: number; resetsAt?: number };
export type Limits = { fiveHour?: Win; sevenDay?: Win; provider?: string };

export function parseLimits(headers: Record<string, string>): Limits | undefined {
	const win = (key: string): Win | undefined => {
		const used = Number.parseFloat(headers[`anthropic-ratelimit-unified-${key}-utilization`] ?? "");
		if (!Number.isFinite(used)) return undefined;
		const reset = Number.parseFloat(headers[`anthropic-ratelimit-unified-${key}-reset`] ?? "");
		return { pct: used <= 1 ? used * 100 : used, resetsAt: Number.isFinite(reset) ? reset * 1000 : undefined };
	};
	const fiveHour = win("5h");
	const sevenDay = win("7d");
	return fiveHour || sevenDay ? { fiveHour, sevenDay, provider: "anthropic" } : undefined;
}

/** From disk a window counts only with a reset time: without one nothing says the number is still true. */
function loadLimits(file: string): Limits {
	try {
		const saved: Limits = JSON.parse(readFileSync(file, "utf8"));
		return { provider: saved.provider, fiveHour: saved.fiveHour?.resetsAt ? saved.fiveHour : undefined, sevenDay: saved.sevenDay?.resetsAt ? saved.sevenDay : undefined };
	} catch {
		return {};
	}
}

// ---------- spend ----------
type Tally = { provider: string; cost: number; tokens: number; model: string; plan: boolean; label: string };
const BILLING = "atlas-billing";

// shortcut: Radius "(payg)" and plan-pool labels are internal to Pi, so only subscriptions say "plan"; use a public billing label if Pi adds one.
function onPlan(registry: any, model: any): boolean {
	try {
		if (!model) return false;
		if (model.provider === "kimi-coding") return true;
		return registry.isUsingOAuth(model) && registry.getProvider(model.provider)?.auth?.oauth?.isSubscription === true;
	} catch {
		return false;
	}
}

/** Anthropic serves a Claude login from the plan until a limit is hit; then, if the account allows it, as extra usage billed per token. */
function extraUsage(headers: Record<string, string>): boolean {
	const h = (name: string) => headers[`anthropic-ratelimit-unified-${name}`] ?? "";
	return h("overage-in-use") === "true" || h("representative-claim") === "overage" || (h("status") === "rejected" && h("overage-status").startsWith("allowed"));
}

/** Zero rates mean a local model or an unknown price, so neither gets a dollar figure. */
const priced = (model: any) => Object.values(model?.cost ?? {}).some((rate) => typeof rate === "number" && rate > 0);

export function tallies(ctx: ExtensionContext) {
	const by = new Map<string, Tally>();
	const plans = new Map<string, boolean>(); // as recorded when the responses came in; a login changed since must not reprice them
	const registry: any = ctx.modelRegistry;
	const current: any = ctx.model;
	const find = (provider: string, id: string) => registry?.find?.(provider, id) ?? (current?.provider === provider ? current : undefined);
	let input = 0, cacheRead = 0, cacheWrite = 0, tokens = 0;
	let last = { provider: String(current?.provider ?? "unknown"), model: String(current?.id ?? "") };
	for (const e of ctx.sessionManager.getEntries() as any[]) {
		if (e?.type === "custom" && e.customType === BILLING) plans.set(e.data?.provider, e.data?.plan === true);
		if (e?.type === "model_change") last = { provider: String(e.provider), model: String(e.modelId) };
		const m = e?.type === "message" ? e.message : e;
		const u = m?.usage; // compaction, subagents and tool results spend too
		if (!u) continue;
		const from = m.provider ? { provider: String(m.provider), model: String(m.model ?? "") } : last;
		if (m.role === "assistant") last = from;
		const t = u.totalTokens ?? (u.input ?? 0) + (u.output ?? 0) + (u.cacheRead ?? 0) + (u.cacheWrite ?? 0);
		tokens += t;
		input += u.input ?? 0;
		cacheRead += u.cacheRead ?? 0;
		cacheWrite += u.cacheWrite ?? 0;
		const plan = plans.get(from.provider) ?? onPlan(registry, find(from.provider, from.model));
		const r = by.get(from.provider) ?? { ...from, cost: 0, tokens: 0, plan: true, label: "" };
		r.tokens += t;
		if (!plan) r.cost += u.cost?.total ?? 0;
		r.plan &&= plan;
		if (m.role === "assistant") r.model = from.model;
		by.set(from.provider, r);
	}
	if (current) {
		const r = by.get(current.provider) ?? { provider: current.provider, cost: 0, tokens: 0, model: "", plan: plans.get(current.provider) ?? onPlan(registry, current), label: "" };
		r.model = current.id;
		by.set(current.provider, r);
	}
	const rows = [...by.values()].sort((a, b) => Number(b.provider === current?.provider) - Number(a.provider === current?.provider) || b.tokens - a.tokens);
	for (const r of rows) r.label = r.plan ? "plan" : r.cost > 0 || priced(find(r.provider, r.model)) ? fmtCost(r.cost) : "--";
	const cost = rows.reduce((sum, r) => sum + r.cost, 0);
	const label = cost > 0 ? fmtCost(cost) : (["plan", "$0.00"].find((l) => rows.some((r) => r.label === l)) ?? "--");
	const prompt = input + cacheRead + cacheWrite;
	return { rows, tokens, cost, label, cachePct: prompt > 0 ? Math.round((cacheRead / prompt) * 100) : 0 };
}
type Spend = ReturnType<typeof tallies>;

// ---------- state line ----------
const SILENT = /\b(inactive|unknown)\b|\b(off|idle|disabled)\W*$|\?\W*$/i;
/** Another extension's status, or "" when it says nothing or repeats a figure the grid already has. */
export function saying(status: string): string {
	const text = plain(status);
	return SILENT.test(text) || /^atlas\b|\b(5h|7d|ctx) \d+%/i.test(text) ? "" : text;
}

/** Only a broken header is worth a cell: "ok" and "unknown" say nothing the owner can act on. */
export function headerAlert(contract: ContractState | undefined): string {
	const { header, phase } = contract ?? { header: "unknown", phase: "" };
	if (header === "missing") return "header missing";
	if (header === "mismatch") return `header mismatch (ledger: ${phase})`;
	return "";
}

let onScreen = false;
/** True while this footer is the one drawn: another setFooter disposes it without a word. */
export const footerOnScreen = () => onScreen;

const PHASE_INK: Record<string, Ink> = { cyan: "cyan", accent: "purple", warn: "yellow", sub: "soft", blue: "blue", text: "text", ok: "green", bad: "red" };

export interface Facts {
	startedAt: number;
	limits: Limits;
	spend: Spend;
	effort?: string;
	changed?: number;
	phase?: string;
	agents: number;
	contract?: ContractState;
}
export interface Actions {
	/** A click target for a slash command; undefined when the command does not exist. */
	run(command: string): (() => void) | undefined;
	compact(): void;
}

function heat(f: number): string {
	const stops = (["green", "yellow", "orange", "red"] as const).map((ink) => [1, 3, 5].map((i) => Number.parseInt(hexOf(ink).slice(i, i + 2), 16)));
	const x = Math.min(0.9999, Math.max(0, f)) * (stops.length - 1);
	const i = Math.floor(x);
	return `#${stops[i]!.map((a, k) => Math.round(a + (stops[i + 1]![k]! - a) * (x - i)).toString(16).padStart(2, "0")).join("")}`;
}

/** The footer as rows with their click targets. */
export function footerRows(tui: Tui, width: number, ctx: ExtensionContext, data: Data, facts: Facts, actions: Actions, cfg: Cfg = loadCfg()): { rows: Row[]; alertShown: boolean } {
	const { visibleWidth, truncateToWidth } = tui;
	const vw = (s: string) => visibleWidth(s);
	const clip = (s: string, w: number) => (vw(s) <= w ? s : w < 1 ? "" : truncateToWidth(s, w, "…").replace(/\x1b\[[0-9;]*m/g, ""));
	const total = (segments: Segment[]) => segments.reduce((sum, s) => sum + vw(s.text), 0);
	const gap = " ".repeat(cfg.glyphGap);
	const inner = Math.max(0, width - 2);
	const line = (segments: Segment[]) => row([space(2), ...segments], width, vw);

	// line 1
	const project = clip(plain(basename(ctx.cwd) || ctx.cwd), Math.max(1, Math.min(cfg.cwdWidth, inner - 4)));
	const model: any = ctx.model;
	const modelName = plain(String(model?.name || model?.id || "no model")).replace(/^Claude\s+/i, "");
	const up = Math.max(0, Math.floor((Date.now() - facts.startedAt) / 1000));
	const first: Segment[] = [
		{ text: `${IC.dir}${gap}${project}`, ink: "cyan", bold: true, act: actions.run("home") },
		{ ...space(3), drop: 4 },
		{ text: `${IC.time} ${span(up)}`, ink: "green", bold: true, act: actions.run("session"), drop: 4 },
		{ ...space(cfg.lineGap), drop: 1 },
		{ text: `${IC.model}${gap}${clip(modelName, cfg.modelWidth)}`, ink: "blue", bold: true, act: actions.run("model"), drop: 1 },
	];
	if (cfg.showEffort && model?.reasoning && facts.effort) first.push({ text: "  ·  ", ink: "line", drop: 5 }, { text: facts.effort, ink: "purple", bold: true, act: actions.run("thinking"), drop: 5 });
	const rows = [line(first)];

	// meters: cells, then the detail, give way to a narrow terminal; three rows stay three rows
	const fixed = vw(IC.ctx) + cfg.glyphGap + 3 + 1 + 4 + 1;
	const cells = Math.min(cfg.barCells, Math.max(0, inner - fixed));
	const room = inner - fixed - cells - 2;
	const detailW = room >= 6 ? Math.min(cfg.detailW, room) : 0;
	const meterW = fixed + cells + (detailW ? 2 + detailW : 0);
	const [fill, track] = BAR_STYLES[cfg.barStyle]!;
	const meter = (icon: string, label: string, pct: number | undefined, detail: string, act: (() => void) | undefined, steps = [50, 75]): Segment[] => {
		const p = pct === undefined ? undefined : Math.max(0, Math.min(100, Math.round(pct)));
		const ink: Ink = p === undefined ? "soft" : p <= steps[0]! ? "green" : p <= steps[1]! ? "yellow" : "red";
		const filled = p ? Math.max(1, Math.round((p / 100) * cells)) : 0;
		const segments: Segment[] = [
			{ text: `${icon}${gap}`, ink, act },
			{ text: `${label.padEnd(3)} `, ink: "soft", act },
			{ text: (p === undefined ? "--%" : `${p}%`).padStart(4), ink, bold: true, act },
			{ text: " ", act },
		];
		for (let i = 0; i < filled; i++) segments.push({ text: fill, ink: cfg.heat ? heat(i / Math.max(1, cells - 1)) : ink, act });
		if (cells > filled) segments.push({ text: track.repeat(cells - filled), ink: "line", act });
		if (detailW && detail) segments.push({ text: `  ${clip(detail, detailW)}`, ink: "soft", act });
		return segments;
	};
	const usage = ctx.getContextUsage();
	const size = usage?.contextWindow ?? model?.contextWindow ?? 0;
	const used = usage?.tokens ?? (usage?.percent != null ? (usage.percent * size) / 100 : undefined);
	const ctxPct = used != null && size > 0 ? (used / size) * 100 : undefined;
	const limit = (w: Win | undefined, icon: string, label: string, days: boolean) => {
		// a window whose reset time passed has no number left to show
		const live = w && !(w.resetsAt && w.resetsAt <= Date.now()) ? w : undefined;
		const left = live?.resetsAt ? Math.floor((live.resetsAt - Date.now()) / 1000) : 0;
		const reset = left <= 0 ? "" : !days && left >= 86400 ? `${Math.floor(left / 3600)}h` : span(left);
		return meter(icon, label, live?.pct, live ? [reset, facts.limits.provider ?? "anthropic"].filter(Boolean).join(" ") : "", actions.run("session"));
	};
	const left = [
		meter(IC.ctx, "ctx", ctxPct, size > 0 ? (used != null ? `${fmtTokens(used)} / ${fmtSize(size)}` : `of ${fmtSize(size)}`) : "", () => actions.compact(), [60, 85]),
		limit(facts.limits.fiveHour, IC.h5, "5h", false),
		limit(facts.limits.sevenDay, IC.d7, "7d", true),
	];

	// spend table
	const right: Segment[][] = [];
	const divider = `${" ".repeat(cfg.colGap)}│${" ".repeat(cfg.colGap)}`;
	const budget = inner - meterW - vw(divider);
	if (cfg.showRight && width >= 100) {
		const t = facts.spend;
		const table = [{ icon: IC.cost, name: "session", cost: t.label, tok: fmtTokens(t.tokens), extra: cfg.showCache ? `cache ${t.cachePct}%` : "", plan: t.label === "plan", total: true, act: actions.run("session") }];
		const shown = t.rows.slice(0, cfg.provRows);
		for (const r of shown) table.push({ icon: IC.prov, name: plain(r.provider), cost: r.label, tok: fmtTokens(r.tokens), extra: plain(shortModel(r.model)), plan: r.plan, total: false, act: actions.run("model") });
		if (t.rows.length > shown.length) table.push({ icon: IC.prov, name: `+${t.rows.length - shown.length} more`, cost: "", tok: "", extra: "", plan: false, total: false, act: actions.run("session") });
		const nameW = Math.min(cfg.nameW + 4, Math.max(cfg.nameW, ...table.map((r) => vw(r.name))));
		const costW = Math.max(7, ...table.map((r) => vw(r.cost)));
		const tokW = Math.max(7, ...table.map((r) => vw(r.tok)));
		for (const r of table) {
			const name = clip(r.name, nameW);
			const segments: Segment[] = [{ text: `${r.icon}${gap}${name}${" ".repeat(Math.max(0, nameW - vw(name)))}`, ink: r.total ? "text" : "cyan", bold: r.total, act: r.act }];
			if (r.tok)
				segments.push(
					{ text: ` ${" ".repeat(costW - vw(r.cost))}${r.cost}`, ink: r.plan ? "green" : "pink", bold: r.total, act: r.act },
					{ text: `  ${" ".repeat(tokW - vw(r.tok))}${r.tok} tok`, ink: r.total ? "text" : "soft", act: r.act },
				);
			const extra = Math.min(cfg.extraW, budget - total(segments) - 2);
			if (extra >= 3 && r.extra) segments.push({ text: `  ${clip(r.extra, extra)}`, ink: "soft", act: r.act });
			right.push(segments);
		}
		if (right.some((segments) => total(segments) > budget)) right.length = 0;
	}
	const now = facts.spend.rows[0];
	if (cfg.showRight && !right.length && now) {
		// no room for the table: the provider in use and its cost go beside the model
		first.push({ text: `  ${clip(plain(now.provider), 16)}`, ink: "cyan", act: actions.run("model"), drop: 3 }, { text: ` ${now.label}`, ink: now.plan ? "green" : "pink", bold: true, act: actions.run("session"), drop: 1 });
		if (facts.spend.cost > now.cost) first.push({ text: ` · ${facts.spend.label} total`, ink: "pink", act: actions.run("session"), drop: 2 });
		rows[0] = line(first);
	}
	for (let i = 0; i < Math.max(left.length, right.length); i++) {
		const meterRow = left[i] ?? [];
		const spend = right[i];
		rows.push(line(spend ? [...meterRow, space(Math.max(0, meterW - total(meterRow))), { text: divider, ink: "line" }, ...spend] : meterRow));
	}

	// the state line
	const items: (Segment & { drop: number })[] = [];
	const branch = data.getGitBranch();
	const changed = facts.changed ? ` · ${facts.changed} changed` : "";
	if (branch) items.push({ text: `⎇ ${clip(plain(branch), 32)}${changed}`, ink: "orange", bold: true, act: actions.run("home"), drop: 2 });

	const statuses = data.getExtensionStatuses();
	const entry = plain(statuses.get(KEY) ?? "");
	const lead = /^[a-z-]+(?= \||$)/.exec(entry)?.[0]; // statusline.ts opens the entry with the gates' phase
	const phase = facts.phase || lead || "";
	const known = PHASE_TABLE.find((p) => p.id === phase);
	if (phase) items.push({ ...pill(`${known ? `${known.glyph} ` : ""}${phase}`, PHASE_INK[known?.tone ?? ""] ?? "purple", actions.run("atlas")), drop: 1 });
	if (facts.agents > 0) items.push({ ...pill(`${facts.agents} agent${facts.agents > 1 ? "s" : ""}`, "purple", actions.run("atlas-agents")), drop: 2 });
	const proof = board().proof;
	if (proof.state !== "clean") {
		const unproven = `unproven ${proof.files.length} file${proof.files.length === 1 ? "" : "s"}`;
		const [word, ink]: [string, Ink] = proof.state === "proven" ? ["proven", "green"] : proof.state === "failed" ? ["failed", "red"] : [unproven, "yellow"];
		items.push({ ...pill(word, ink, actions.run("proof")), drop: 1 });
	}
	const learned = board().learned;
	if (learned) items.push(learned.news ? { ...pill(learned.text, learned.ink, actions.run("atlas-learn")), drop: 1 } : { text: learned.text, ink: "cyan", act: actions.run("atlas-learn"), drop: 3 });
	const alert = headerAlert(facts.contract);
	const alertPill = alert ? { ...pill(`ATLAS ${alert}`, "yellow", actions.run("atlas")), drop: 0 } : undefined;
	if (alertPill) items.push(alertPill);
	for (const fact of entry.slice(lead?.length ?? 0).split(/ \| | · /).map((f) => f.replace(/^\| /, "").trim())) {
		// the meters and the agents pill already show these figures
		if (!fact || /^(5h|7d) \d+%/.test(fact) || (facts.agents > 0 && /^\d+ live$/.test(fact))) continue;
		const failing = fact.includes("✖");
		items.push({ text: fact, ink: failing ? "red" : "soft", act: actions.run("atlas"), drop: failing ? 2 : 5 });
	}
	for (const [key, text] of [...statuses].sort(([a], [b]) => a.localeCompare(b))) {
		const said = key === KEY ? "" : saying(text);
		if (said) items.push({ text: said, ink: "soft", drop: 4 });
	}
	const mark: Segment = { text: "⏵⏵ ", ink: "yellow", bold: true };
	const fits = () => total([mark, ...items]) + 2 * Math.max(0, items.length - 1) <= inner;
	while (items.length && !fits()) {
		const worst = Math.max(...items.map((s) => s.drop));
		items.splice(items.findLastIndex((s) => s.drop === worst), 1);
	}
	if (items.length) rows.push(line([]), line([mark, ...items.flatMap((s, i) => (i ? [space(2), s] : [s]))]));
	return { rows, alertShown: !alert || (!!alertPill && items.includes(alertPill)) };
}

/** Changed paths in the working tree; undefined outside a repository. */
const gitChanges = (cwd: string): Promise<number | undefined> =>
	new Promise((resolve) => {
		try {
			execFile("git", ["--no-optional-locks", "-C", cwd, "status", "--porcelain"], { timeout: 5_000, maxBuffer: 8 << 20 }, (error, out) => resolve(error ? undefined : String(out).split("\n").filter(Boolean).length));
		} catch {
			resolve(undefined);
		}
	});

export function registerFooter(view: View, pi: ExtensionAPI, deps: { limitsFile?: string; countChanges?: typeof gitChanges } = {}) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_FOOTER")) return;
	const limitsFile = deps.limitsFile ?? join(process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi/agent"), "statusline-limits.json");
	const countChanges = deps.countChanges ?? gitChanges;
	let limits: Limits = {};
	let startedAt = Date.now();
	let changed: number | undefined;
	let phase = "";
	let session: ExtensionContext | undefined;
	let redraw = () => {};
	const billed = new Map<string, boolean>();

	const recount = (ctx: ExtensionContext) => {
		void countChanges(ctx.cwd).then((n) => {
			if (session !== ctx) return;
			changed = n;
			redraw();
		});
	};
	const readPhase = (ctx: ExtensionContext) => (phase = phaseOf(ctx.cwd, ctx.sessionManager.getSessionId()));

	const recordBilling = (event: any, ctx: ExtensionContext) => {
		const model: any = ctx?.model;
		if (!model || event.status >= 400) return;
		const plan = onPlan(ctx.modelRegistry, model) && !extraUsage(event.headers ?? {});
		if (billed.get(model.provider) === plan) return;
		billed.set(model.provider, plan);
		pi.appendEntry(BILLING, { provider: model.provider, plan });
	};

	view.on("after_provider_response", (event, ctx) => {
		recordBilling(event, ctx);
		const next = parseLimits(event.headers ?? {});
		if (!next) return;
		limits = next;
		try {
			writeFileSync(limitsFile, JSON.stringify(limits));
		} catch {
			// only the cache for the next session is lost
		}
		redraw();
	});
	view.on("tool_result", (_event, ctx) => void readPhase(ctx));
	for (const event of ["message_end", "model_select", "thinking_level_select", "tool_execution_start", "tool_execution_end"]) view.on(event, () => redraw());
	view.on("agent_settled", (_event, ctx) => {
		session = ctx;
		readPhase(ctx);
		recount(ctx);
		redraw();
	});

	view.on("session_start", async (_event, ctx) => {
		// Imported here: only Pi itself is sure to resolve pi-tui, and the adapter must load without it.
		const tui = await import("@earendil-works/pi-tui");
		// Loaded apart from the footer: a contract module that fails to load must not take the footer down with it.
		const contractState = await import("./contract.ts").catch(() => undefined);
		session = ctx;
		startedAt = Date.now();
		billed.clear();
		for (const e of ctx.sessionManager.getEntries() as any[]) if (e?.type === "custom" && e.customType === BILLING) billed.set(e.data?.provider, e.data?.plan === true);
		limits = loadLimits(limitsFile);
		changed = undefined;
		readPhase(ctx);

		const actions: Actions = {
			run(command) {
				const builtin = ["model", "thinking", "session", "compact"].includes(command);
				// An unknown slash line would go to the model as a paid message.
				if (!builtin && !pi.getCommands?.().some((c) => c.name === command)) return undefined;
				return () => void submitLine(`/${command}`);
			},
			compact() {
				void Promise.resolve(ctx.ui.confirm("Compact the context?", "Older messages become a summary."))
					.then((yes) => void (yes && submitLine("/compact")))
					.catch(() => {});
			},
		};

		ctx.ui.setFooter((terminal, _theme, data) => {
			redraw = () => terminal.requestRender();
			const offBranch = data.onBranchChange(() => {
				recount(ctx);
				redraw();
			});
			const offBoard = onBoard(() => redraw());
			// the uptime and reset clocks count minutes; a slow tick keeps them true
			const timer = setInterval(() => redraw(), 15_000);
			(timer as { unref?(): void }).unref?.();
			recount(ctx);
			let shown: Row[] = [];
			// The footer renders on every frame; entries are append-only, so spend changes only with the leaf or the model.
			let key = "";
			let spend: Spend | undefined;
			onScreen = false;
			return {
				dispose() {
					onScreen = false;
					clearInterval(timer);
					offBranch();
					offBoard();
					redraw = () => {};
				},
				invalidate() {},
				render(width: number) {
					try {
						const next = `${ctx.sessionManager.getSessionId()}:${ctx.sessionManager.getLeafId()}:${ctx.model?.provider}/${ctx.model?.id}`;
						if (next !== key || !spend) {
							spend = tallies(ctx);
							key = next;
						}
						const facts: Facts = { startedAt, limits, spend, effort: pi.getThinkingLevel(), changed, phase, agents: running().length, contract: contractState?.contractState() };
						const drawn = footerRows(tui, width, ctx, data, facts, actions);
						shown = drawn.rows;
						onScreen = drawn.alertShown;
						return shown.map((r) => r.line);
					} catch {
						shown = [];
						onScreen = false; // the header warning is not being shown
						return ["atlas footer: render failed".slice(0, Math.max(0, width))]; // a throwing footer would take the whole TUI down
					}
				},
				handleMouse(event: { type: string; button: string; x: number; y: number }) {
					if (event.type !== "click" || event.button !== "left") return undefined;
					try {
						return shown[event.y]?.click(event.x) ? { handled: true } : undefined;
					} catch {
						return undefined;
					}
				},
			};
		});
	});
	view.on("session_shutdown", (_event, ctx) => {
		session = undefined;
		ctx.ui.setFooter(undefined);
	});
}
