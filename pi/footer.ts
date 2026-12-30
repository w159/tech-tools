// The bar under the prompt on Pi (commands, home, the side panel, the model in use), and the accounting behind it: the
// context, the 5h and 7d windows, the spend per provider. Those figures are the statusline, a grid under the bar. Where it
// is not drawn the side panel (side.ts) has them, and without the panel the bar carries the ones that matter now.
import { readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import type { ContractState } from "./contract.ts";
import { spinNow } from "./board.ts";
import { button, onBoard, type Row, row, type Segment, space, submitLine } from "./kit.ts";
import { lead, type Tone, tokens } from "./look.ts";
import { type OptimizeButton, optimizer, registerOptimize } from "./optimize.ts";
import { clickable } from "./pointer.ts";
import { bar, loadTone, type Meter, panel, panelShown } from "./side.ts";

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Tui = Pick<typeof import("@earendil-works/pi-tui"), "truncateToWidth" | "visibleWidth">;
type Data = { getGitBranch(): string | null; getExtensionStatuses(): ReadonlyMap<string, string> };

const KEY = "atlas";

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

// ---------- what the session uses ----------
export interface Usage {
	meters: Meter[];
	/** "plan", "$1.20", or "" when nothing was spent. */
	spent: string;
	/** "304k tokens", or "" before the first answer. */
	tokens: string;
	/** Per provider, for the session's spend: the one in use first. */
	spend: Spend;
}
export function usageOf(ctx: ExtensionContext, limits: Limits, spend: Spend, now = Date.now()): Usage {
	const meters: Meter[] = [];
	const model: any = ctx.model;
	const context = ctx.getContextUsage();
	const size = context?.contextWindow ?? model?.contextWindow ?? 0;
	const used = context?.tokens ?? (context?.percent != null ? (context.percent * size) / 100 : undefined);
	if (used && size > 0) meters.push({ label: "Context", percent: Math.min(100, (used / size) * 100), detail: `${fmtTokens(used)} of ${fmtSize(size)}` });
	const limit = (label: string, w: Win | undefined) => {
		// a window whose reset time passed has no number left to show
		if (!w || (w.resetsAt && w.resetsAt <= now)) return;
		const left = w.resetsAt ? Math.floor((w.resetsAt - now) / 1000) : 0;
		meters.push({ label, percent: Math.max(0, Math.min(100, w.pct)), detail: left > 0 ? `resets in ${span(left)}` : "" });
	};
	limit("5-hour limit", limits.fiveHour);
	limit("7-day limit", limits.sevenDay);
	return { meters, spent: spend.tokens ? (spend.label === "--" ? "" : spend.label) : "", tokens: spend.tokens ? `${fmtTokens(spend.tokens)} tokens` : "", spend };
}

// ---------- other voices ----------
const SILENT = /\b(inactive|unknown)\b|\b(off|idle|disabled)\W*$|\?\W*$/i;
/** Another extension's status, or "" when it says nothing or repeats a figure the panel already has. */
export function saying(status: string): string {
	const text = plain(status);
	return SILENT.test(text) || /^atlas\b|\b(5h|7d|ctx) \d+%/i.test(text) ? "" : text;
}
/** What the other extensions say, and what of Atlas's own entry (statusline.ts) has gone wrong. */
export function notesOf(statuses: ReadonlyMap<string, string>): string[] {
	const own = plain(statuses.get(KEY) ?? "").split(/ \| | · /).filter((fact) => fact.includes("✖")).map((fact) => fact.replace(/^gates ✖\s*(\d+)$/, (_, n) => `${n} ${n === "1" ? "check" : "checks"} still open`));
	return [...own, ...[...statuses].filter(([key]) => key !== KEY).sort(([a], [b]) => a.localeCompare(b)).map(([, text]) => saying(text)).filter(Boolean)];
}

/** Only a broken header is worth a cell: "ok" and "unknown" say nothing the owner can act on. */
export function headerAlert(contract: ContractState | undefined): string {
	const { header, phase } = contract ?? { header: "unknown", phase: "" };
	if (header === "missing") return "The reply has no Atlas header";
	if (header === "mismatch") return `The Atlas header is wrong, the phase is ${phase}`;
	return "";
}

let onScreen = false;
/** True while this bar is the one drawn: another setFooter disposes it without a word. */
export const footerOnScreen = () => onScreen;

/** What the panel needs of all this, once a session is open. */
let source: { usage(): Usage; notes(): string[] } | undefined;
export const usageNow = (): Usage | undefined => source?.usage();
export const notesNow = (): string[] => source?.notes() ?? [];

// ---------- the bar ----------
export interface Facts {
	usage: Usage;
	effort?: string;
	notes: string[];
	contract?: ContractState;
	/** The project and its branch, where neither the panel nor the home screen names them. */
	where?: string;
	/** The side panel or the statusline is on screen and says the rest. */
	beside: boolean;
	/** The panel could be there: the button that opens or closes it. */
	toggle?: { act: () => void; open: boolean };
	/** Reworks what is in the prompt box (optimize.ts). */
	optimize?: OptimizeButton;
	/** The words from before, once the rewritten ones were changed. */
	original?: OptimizeButton;
}
export interface Actions {
	/** A click target for a slash command; undefined when the command does not exist. */
	run(command: string): (() => void) | undefined;
}

/** The bar as one row, and whether a header warning found its place on it. */
export function footerRow(tui: Tui, width: number, ctx: ExtensionContext, facts: Facts, actions: Actions): { row: Row; alertShown: boolean } {
	const { visibleWidth, truncateToWidth } = tui;
	const clip = (text: string, cells: number) => (visibleWidth(text) <= cells ? text : truncateToWidth(text, cells, "…").replace(/\x1b\[[0-9;]*m/g, ""));
	const size = (segments: readonly Segment[]) => segments.reduce((sum, s) => sum + visibleWidth(s.text), 0);

	const left: Segment[] = [];
	const push = (segment: Segment, drop: number) => left.push({ ...segment, drop });
	const alert = headerAlert(facts.contract);
	// First and the only filled one, because it is about the words right above it. It outlasts the ways to other screens.
	if (facts.optimize) {
		left.push({ ...space(), drop: 3 });
		const { label, state, act } = facts.optimize;
		const mark = state === "busy" ? `${spinNow()} ` : lead(state === "undo" ? "history" : "optimize");
		push({ ...button(`${mark}${label}`, "plain", act), ...(state === "idle" ? {} : { ink: tokens()[state === "undo" ? "warn" : "accent"] }) }, 0);
		left.push({ ...space(), drop: 3 });
		if (facts.original) push(button(`${lead("history")}${facts.original.label}`, "ghost", facts.original.act), 1);
	}
	const deck = actions.run("deck");
	if (deck) push(button(`${lead("commands")}Commands`, "ghost", deck), 3);
	const home = actions.run("home");
	if (home) push(button(`${lead("home")}Home`, "ghost", home), 4);
	if (facts.toggle) push(button(`${lead("panel")}${facts.toggle.open ? "Hide panel" : "Panel"}`, "ghost", facts.toggle.act), 7);
	if (alert) left.push({ ...space(), drop: 1 }, { ...button(alert, "warn", actions.run("atlas")), drop: 0 });
	if (!facts.beside && facts.where) push({ text: ` ${clip(facts.where, 36)}`, ink: "sub", act: home }, 5);
	if (!facts.beside && facts.notes.length) push({ text: ` ${clip(facts.notes.join("  "), 40)}`, ink: "faint" }, 8);

	const right: Segment[] = [];
	if (!facts.beside) {
		const { meters, spent } = facts.usage;
		for (const { label, percent } of meters) {
			const tone: Tone = loadTone(percent);
			const act = actions.run(label === "Context" ? "compact" : "session");
			// a limit is news once it runs low; the context always is
			if (label === "Context") right.push(...bar(percent / 100, 6, tone).map((s) => ({ ...s, act, drop: 6 })), { text: ` ${Math.round(percent)}% context`, ink: percent >= 75 ? tone : "sub", act, drop: 2 }, { ...space(2), drop: 2 });
			else right.push({ text: `${label} ${Math.round(percent)}%`, ink: percent >= 75 ? tone : "faint", act, drop: percent >= 75 ? 2 : 7 }, { ...space(2), drop: percent >= 75 ? 2 : 7 });
		}
		if (spent && spent !== "plan") right.push({ text: spent, ink: "sub", act: actions.run("session"), drop: 3 }, { ...space(2), drop: 3 });
	}
	const model: any = ctx.model;
	const name = plain(String(model?.name || model?.id || "no model")).replace(/^Claude\s+/i, "");
	right.push({ text: clip(name, 28), ink: "sub", act: actions.run("model"), drop: 1 });
	if (model?.reasoning && facts.effort) right.push({ text: `  ${facts.effort} effort`, ink: "faint", act: actions.run("thinking"), drop: 7 });
	right.push(space());

	const all = () => size(left) + size(right) + 1;
	while (all() > width) {
		const worst = Math.max(0, ...left.map((s) => s.drop ?? 0), ...right.map((s) => s.drop ?? 0));
		if (!worst) break;
		for (const side of [left, right]) side.splice(0, side.length, ...side.filter((s) => (s.drop ?? 0) !== worst));
	}
	const drawn = row([...left, space(Math.max(0, width - size(left) - size(right))), ...right], width, visibleWidth);
	return { row: drawn, alertShown: !alert || visibleWidth(` ${alert} `) <= width };
}

// ---------- the statusline ----------
/** Room for the grid, and for a conversation above it. */
const gridFits = (terminal: any, width: number): boolean => !!source && !knobOff("ATLAS_STATUSLINE") && width >= 60 && (terminal?.terminal?.rows ?? 0) >= 24;
/** For the side panel, which leaves the usage to the statusline, and the home screen, which leaves it room. */
export const statuslineNow = (terminal: any): boolean => gridFits(terminal, panelShown(terminal) ? 60 : (terminal?.terminal?.columns ?? 60)); // beside a panel there is always room
/** The session and three providers. */
const SPEND_ROWS = 4;

/** Where the session is and for how long, then the meters beside what each provider spent. What is not known has no row. */
function gridRows(tui: Tui, width: number, facts: { usage: Usage; project: string; branch: string; openMs: number; notes: string[] }, actions: Actions): Row[] {
	const { visibleWidth, truncateToWidth } = tui;
	const clip = (text: string, cells: number) => (visibleWidth(text) <= cells ? text : truncateToWidth(text, cells, "…").replace(/\x1b\[[0-9;]*m/g, ""));
	const fit = (text: string, cells: number, end = false) => {
		const cut = clip(text, cells);
		const gap = " ".repeat(Math.max(0, cells - visibleWidth(cut)));
		return end ? gap + cut : cut + gap;
	};
	const size = (segments: readonly Segment[]) => segments.reduce((sum, s) => sum + visibleWidth(s.text), 0);
	const out: Row[] = [];

	const session = actions.run("session");
	const left = facts.usage.meters.map(({ label, percent, detail }): Segment[] => {
		const tone = loadTone(percent);
		const act = label === "Context" ? actions.run("compact") : session;
		return [
			{ text: fit(label, 12), ink: "sub", act },
			{ text: fit(`${Math.round(percent)}%`, 6, true), ink: percent >= 75 ? tone : "text", act },
			{ ...space(), act },
			...bar(percent / 100, 12, tone).map((s) => ({ ...s, act })),
			{ text: `  ${fit(detail, 17)}`, ink: "faint", act },
		];
	});

	const { spend } = facts.usage;
	const spenders = spend.rows.filter((r) => r.tokens); // one alone is the session
	const table = spend.tokens
		? [
				{ name: "Session", cost: spend.label, tokens: fmtTokens(spend.tokens), extra: spend.cachePct ? `${spend.cachePct}% from cache` : "" },
				...(spenders.length > 1 ? spenders : []).map((r) => ({ name: plain(r.provider), cost: r.label, tokens: fmtTokens(r.tokens), extra: plain(r.model).split("/").pop()!.replace(/-\d{8}$/, "") })),
			]
		: [];
	for (const r of table) if (r.cost === "--") r.cost = ""; // no price known
	const shown = table.length > SPEND_ROWS ? table.slice(0, SPEND_ROWS - 1) : table;
	const widest = (values: string[], limit: number) => Math.min(limit, Math.max(0, ...values.map(visibleWidth)));
	const nameW = widest(shown.map((r) => r.name), 16);
	const costW = widest(shown.map((r) => r.cost), 9);
	const tokensW = widest(shown.map((r) => r.tokens), 7);
	const right = shown.map((r, i): Segment[] => [
		{ text: fit(r.name, nameW), ink: i ? "sub" : "text", act: session },
		{ text: costW ? `  ${fit(r.cost, costW, true)}` : "", ink: i ? "sub" : "text", act: session },
		{ text: `  ${fit(r.tokens, tokensW, true)} tokens`, ink: "sub", act: session },
		{ text: r.extra ? `  ${clip(r.extra, 24)}` : "", ink: "faint", act: session, drop: 1 },
	]);
	if (shown.length < table.length) right.push([{ text: `${table.length - shown.length} more providers`, ink: "faint", act: session }]);

	const LEFT = 50; // the cells of a meter
	const fits = right.length > 0 && 2 + (left.length ? LEFT + 5 : 0) + Math.max(...right.map((r) => size(r.filter((s) => !s.drop)))) <= width;

	const where: Segment[] = [];
	const open = `  open ${span(facts.openMs / 1000)}`;
	const { spent: cost, tokens: used } = facts.usage;
	const spent = fits ? "" : (cost ? `  ${cost}${cost === "plan" ? "" : " spent"}` : "") + (used ? `  ${used}` : "");
	// the names give way: the figures after them are nowhere else
	const projectW = Math.max(8, Math.min(24, width - 2 - visibleWidth(lead("folder") + open + spent)));
	if (facts.project) {
		const home = actions.run("home");
		where.push({ text: `${lead("folder")}${clip(facts.project, projectW)}`, ink: "text", act: home });
		const cells = Math.min(24, width - 2 - size(where) - 2 - visibleWidth(lead("branch") + open + spent));
		if (facts.branch && cells >= 4) where.push(space(2), { text: `${lead("branch")}${clip(facts.branch, cells)}`, ink: "sub", act: home });
		where.push({ text: open, ink: "faint" });
	}
	if (spent) where.push({ text: spent, ink: "sub", act: session });
	const room = width - 2 - size(where) - 4;
	const notes = facts.notes.length && room >= 8 ? clip(facts.notes.join("  "), room) : "";
	if (where.length || notes) out.push(row([space(2), ...where, ...(notes ? [space(where.length ? 4 : 0), { text: notes, ink: "faint" }] : [])], width, visibleWidth));

	for (let i = 0; i < Math.max(left.length, fits ? right.length : 0); i++) {
		const beside: Segment[] = !fits ? [] : left.length ? [{ text: "  │  ", ink: "line" }, ...(right[i] ?? [])] : right[i]!;
		out.push(row([space(2), ...(left[i] ?? (left.length ? [space(LEFT)] : [])), ...beside], width, visibleWidth));
	}
	return out;
}

export function registerFooter(view: View, pi: ExtensionAPI, deps: { limitsFile?: string } = {}) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_FOOTER")) return;
	registerOptimize(pi);
	const limitsFile = deps.limitsFile ?? join(process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi/agent"), "statusline-limits.json");
	let limits: Limits = {};
	let redraw = () => {};
	const billed = new Map<string, boolean>();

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
	for (const event of ["message_end", "model_select", "thinking_level_select", "agent_settled"]) view.on(event, () => redraw());

	view.on("session_start", async (_event, ctx) => {
		// Imported here: only Pi itself is sure to resolve pi-tui, and the adapter must load without it.
		const tui = await import("@earendil-works/pi-tui");
		// Loaded apart from the footer: a contract module that fails to load must not take the footer down with it.
		const contractState = await import("./contract.ts").catch(() => undefined);
		billed.clear();
		for (const e of ctx.sessionManager.getEntries() as any[]) if (e?.type === "custom" && e.customType === BILLING) billed.set(e.data?.provider, e.data?.plan === true);
		limits = loadLimits(limitsFile);
		const opened = Date.now();

		// Drawn on every frame; entries are append-only, so spend changes only with the leaf or the model.
		let key = "";
		let spend: Spend | undefined;
		const usage = () => {
			const next = `${ctx.sessionManager.getSessionId()}:${ctx.sessionManager.getLeafId()}:${ctx.model?.provider}/${ctx.model?.id}`;
			if (next !== key || !spend) {
				spend = tallies(ctx);
				key = next;
			}
			return usageOf(ctx, limits, spend);
		};

		ctx.ui.setFooter((terminal: any, _theme, data: Data) => {
			redraw = () => terminal.requestRender();
			/** The home screen has the name in its title. */
			const empty = () => !ctx.sessionManager.getEntries().some((e: any) => e?.type === "message");
			source = { usage, notes: () => notesOf(data.getExtensionStatuses()) };
			const offBoard = onBoard(() => redraw());
			// the reset clocks count minutes; a slow tick keeps them true
			const timer = setInterval(() => redraw(), 15_000);
			(timer as { unref?(): void }).unref?.();
			onScreen = false;
			const actions = actionsOf(pi, ctx);
			const optimize = optimizer(ctx, pi, () => redraw());
			const part = clickable((width) => {
				const open = panelShown(terminal);
				const toggle = panel.fits(terminal) && !panel.off ? { act: () => panel.show(!panel.wanted), open } : undefined;
				const grid = gridFits(terminal, width);
				const used = usage();
				const notes = notesOf(data.getExtensionStatuses());
				const project = plain(basename(ctx.cwd));
				const branch = plain(data.getGitBranch() ?? "");
				const drawn = footerRow(tui, width, ctx, { usage: used, effort: pi.getThinkingLevel(), notes, contract: contractState?.contractState(), where: empty() ? "" : [project, branch].filter(Boolean).join("  "), beside: open || grid, toggle, optimize: optimize.button(), original: optimize.original() }, actions);
				onScreen = drawn.alertShown;
				return [drawn.row, ...(grid ? gridRows(tui, width, { usage: used, project, branch, openMs: Date.now() - opened, notes: open ? [] : notes }, actions) : [])];
			});
			return {
				...part,
				render(width: number) {
					onScreen = false; // a bar that fails to draw shows no warning
					return part.render(width);
				},
				dispose() {
					optimize.stop();
					onScreen = false;
					source = undefined;
					clearInterval(timer);
					offBoard();
					redraw = () => {};
				},
			};
		});
	});
	view.on("session_shutdown", (_event, ctx) => {
		source = undefined;
		ctx.ui.setFooter(undefined);
	});
}

/** What a click on a screen of Atlas runs. Compacting asks first: it cannot be undone. */
export function actionsOf(pi: Pick<ExtensionAPI, "getCommands">, ctx: ExtensionContext): Actions {
	return {
		run(command) {
			const name = command.split(" ")[0]!;
			if (name === "compact")
				return () =>
					void Promise.resolve(ctx.ui.confirm("Compact the context?", "Older messages become a summary."))
						.then((yes) => void (yes && submitLine("/compact")))
						.catch(() => {});
			// An unknown slash line would go to the model as a paid message.
			if (!["model", "thinking", "session"].includes(name) && !pi.getCommands?.().some((c) => c.name === name)) return undefined;
			return () => void submitLine(`/${command}`);
		},
	};
}
