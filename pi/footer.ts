// The statusline under the prompt on Pi, and the accounting behind it: the context, the 5h and 7d windows, the spend per
// provider. What it shows and where is the owner's (line-config.ts, changed in settings.ts); line.ts draws it. In a small
// window only its first row is drawn, and the side panel (side.ts) has the figures when it is open.
import { readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import type { ContractState } from "./contract.ts";
import { board, onBoard, submitLine } from "./kit.ts";
import { fmtTokens, ITEMS, layout, type LineFacts, span } from "./line.ts";
import { type Custom, type LineConfig, lineFile, lineNow, loadLine, onLine, saveLine, useLine } from "./line-config.ts";
import { atlasOf, follow } from "./line-facts.ts";
import { can } from "./look.ts";
import { optimizer, registerOptimize } from "./optimize.ts";
import { clickable } from "./pointer.ts";
import { type Meter, panel, panelShown } from "./side.ts";
import { BILLING, billingOf, type BillingRecord, lastRecords, learnKey, loginBilling, pastPlan, recordOf, recordsFor, type Spend, tallies } from "./spend.ts";

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Data = { getGitBranch(): string | null; getExtensionStatuses(): ReadonlyMap<string, string> };

const KEY = "atlas";

// ---------- formatters ----------
const fmtSize = (s: number) => (s >= 1e6 ? `${Math.floor(s / 1e6)}M` : s >= 1e3 ? `${Math.floor(s / 1e3)}k` : `${s}`);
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

/** Anthropic serves a Claude login from the plan until a limit is hit; then, if the account allows it, as extra usage billed per token. */
function extraUsage(headers: Record<string, string>): boolean {
	const h = (name: string) => headers[`anthropic-ratelimit-unified-${name}`] ?? "";
	return h("overage-in-use") === "true" || h("representative-claim") === "overage" || (h("status") === "rejected" && h("overage-status").startsWith("allowed"));
}

// ---------- what the session uses ----------
export interface Usage {
	meters: Meter[];
	/** "plan", "$1.20", "cost unknown", "$1.20 + unknown", or "" when nothing was spent. */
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
		meters.push({ label, percent: Math.max(0, Math.min(100, w.pct)), detail: left > 0 ? `resets in ${span(left)}` : "", by: limits.provider });
	};
	limit("5-hour limit", limits.fiveHour);
	limit("7-day limit", limits.sevenDay);
	return { meters, spent: spend.tokens ? (spend.label === "unknown" ? "cost unknown" : spend.label) : "", tokens: spend.tokens ? `${fmtTokens(spend.tokens)} tokens` : "", spend };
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
let source: { usage(): Usage; notes(): string[]; facts(): LineFacts } | undefined;
export const usageNow = (): Usage | undefined => source?.usage();
export const notesNow = (): string[] => source?.notes() ?? [];

export interface Actions {
	/** A click target for a slash command; undefined when the command does not exist. */
	run(command: string): (() => void) | undefined;
}

// ---------- the statusline ----------
/** What the side panel says itself while it has the usage too. */
const PANEL_SAYS = ["notes", "where", "Context", "5-hour limit", "7-day limit", "cost", "tokens"];
/** Room for the rows after the first, and for a conversation above them. */
const tallNow = (terminal: any, width: number): boolean => {
	const { rows, minWidth, minHeight } = lineNow();
	return !!source && !knobOff("ATLAS_STATUSLINE") && rows.length > 1 && width >= minWidth && (terminal?.terminal?.rows ?? 0) >= minHeight;
};
/** The layout itself has the context and what was spent: an owner who took them out still finds them in the panel. */
const hasUsage = (): boolean => {
	const says = lineNow().rows.flatMap((r) => r.items.filter((i) => !i.hide && !i.spare).flatMap((i) => ITEMS[i.id]?.says ?? []));
	return says.includes("Context") && says.includes("cost");
};
/** For the side panel, which leaves the usage to the statusline. */
export const statuslineNow = (terminal: any): boolean => hasUsage() && tallNow(terminal, panelShown(terminal) ? Infinity : (terminal?.terminal?.columns ?? Infinity)); // beside a panel there is always room
let below = 4;
/** Rows under the first one, for the home screen, which leaves them room. */
export const statuslineRows = (terminal: any): number => (tallNow(terminal, panelShown(terminal) ? Infinity : (terminal?.terminal?.columns ?? Infinity)) ? below : 0);

/** What the statusline shows now, for the preview in the settings; undefined before a session is open. */
export const lineFactsNow = (): LineFacts | undefined => source?.facts();

let forced = false;
/** The owner's icon set, for all of Atlas. "auto" leaves it to the terminal. */
function useIcons(icons: LineConfig["icons"]) {
	const own = icons === "auto" || icons === "emoji"; // emoji are the statusline's alone
	if (own && !forced) return;
	forced = !own;
	can(own ? process.env : { ...process.env, ATLAS_GLYPHS: icons === "nerd" ? "on" : "off", ATLAS_ASCII: icons === "ascii" ? "1" : "0" });
}

/** What one of the owner's own buttons does. A shell command is shown and asked about before its first run. */
export async function pressOwn(own: Custom, ctx: ExtensionContext, actions: Actions, file?: string): Promise<void> {
	if (own.kind === "command") {
		const act = actions.run(own.run.replace(/^\//, ""));
		if (act) act();
		else ctx.ui.notify(`There is no command /${own.run.replace(/^\//, "").split(" ")[0]}`, "warning");
	} else if (own.kind === "prompt") submitLine(own.run);
	else if (own.kind === "shell" || own.kind === "output") {
		const config = lineNow();
		if (!config.trusted.includes(own.run)) {
			if (!(await ctx.ui.confirm(`Allow "${own.label}" to run this?`, `${own.run}\n\nAtlas asks once. A changed command is asked about again.`))) return;
			const next = { ...config, trusted: [...config.trusted, own.run] };
			saveLine(next, file);
			useLine(next);
		}
		// Pi's own way to run a command: shown in the conversation, not sent to the model
		if (own.kind === "shell") submitLine(`!!${own.run}`);
	}
}

export function registerFooter(view: View, pi: ExtensionAPI, deps: { limitsFile?: string; configFile?: string } = {}) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_FOOTER")) return;
	registerOptimize(pi);
	const limitsFile = deps.limitsFile ?? join(process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi/agent"), "statusline-limits.json");
	let limits: Limits = {};
	let redraw = () => {};
	const work = follow(view);
	let billed = new Map<string, BillingRecord>();
	const record = (next: BillingRecord) => {
		billed.set(next.provider, next);
		pi.appendEntry(BILLING, next);
	};
	const recordBilling = (event: any, ctx: ExtensionContext) => {
		const model: any = ctx?.model;
		if (!model || event.status >= 400) return;
		const login = loginBilling(ctx.modelRegistry, model);
		const extra = login === "plan" && extraUsage(event.headers ?? {});
		const next = recordOf(model.provider, extra ? "billed" : login, extra);
		const before = billed.get(model.provider);
		if (extra) {
			const now = parseLimits(event.headers ?? {}) ?? {};
			const resets = [now.fiveHour, now.sevenDay].filter((w) => w?.resetsAt && w.pct >= 100).map((w) => w!.resetsAt!);
			// shortcut: a limit without a reset time counts for five hours, the shortest one; the next answer says it again
			next.until = resets.length ? Math.max(...resets) : pastPlan(before) ? before!.until : Date.now() + 5 * 3_600_000;
		}
		if (before && before.plan === next.plan && before.extra === next.extra && before.until === next.until) return;
		record(next);
	};
	/** The key behind Claude may be a plan's token, whichever model is in use: subagents spend there too. */
	const learn = (ctx: ExtensionContext) => learnKey(ctx.modelRegistry, { provider: "anthropic" });
	// Not every provider answers with headers: the model in use has its record before its first answer.
	const recordModel = (ctx: ExtensionContext) => {
		if (!ctx?.model) return;
		const login = loginBilling(ctx.modelRegistry, ctx.model);
		const before = billed.get(ctx.model.provider);
		if (login === "plan" && pastPlan(before)) return;
		const next = recordOf(ctx.model.provider, login);
		if (!before || before.plan !== next.plan || before.extra) record(next);
	};
	view.on("turn_start", (_event, ctx) => recordModel(ctx));
	// Before a run, because the owner may have logged in elsewhere since; after it, for providers seen for the first time.
	for (const event of ["agent_start", "agent_settled"])
		view.on(event, async (_event, ctx) => {
			await learn(ctx);
			if (event === "agent_start") recordModel(ctx);
			for (const next of recordsFor(ctx, billed)) if (event === "agent_start" || !billed.has(next.provider)) record(next);
		});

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
	view.on("model_select", (_event, ctx) => void learn(ctx).then(() => redraw()));
	for (const event of ["message_end", "model_select", "thinking_level_select", "agent_settled"]) view.on(event, () => redraw());

	view.on("session_start", async (_event, ctx) => {
		// Imported here: only Pi itself is sure to resolve pi-tui, and the adapter must load without it.
		const tui = await import("@earendil-works/pi-tui");
		// Loaded apart from the footer: a contract module that fails to load must not take the footer down with it.
		const contractState = await import("./contract.ts").catch(() => undefined);
		billed = lastRecords(ctx.sessionManager.getEntries() as any[]);
		void learn(ctx).then(() => redraw());
		limits = loadLimits(limitsFile);
		const opened = Date.now();
		work.reset();
		const saved = loadLine(deps.configFile ?? lineFile());
		useLine(saved.config);
		useIcons(saved.config.icons);
		if (saved.bad) ctx.ui.notify?.(saved.bad, "warning");

		// Drawn on every frame; entries are append-only, so spend changes only with the leaf, the model or its account.
		let key = "";
		let spend: Spend | undefined;
		const usage = () => {
			const next = `${ctx.sessionManager.getSessionId()}:${ctx.sessionManager.getLeafId()}:${ctx.model?.provider}/${ctx.model?.id}:${ctx.model && billingOf(ctx.modelRegistry, ctx.model, billed.get(ctx.model.provider))}`;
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
			const actions = actionsOf(pi, ctx);
			const optimize = optimizer(ctx, pi, () => redraw());
			const facts = (): LineFacts => {
				const model: any = (ctx.model as any)?.provider === "unknown" ? undefined : ctx.model; // Pi's stand-in for none
				const open = panelShown(terminal);
				const now = Date.now();
				return {
					now,
					busy: work.busy || board().busy,
					usage: usage(),
					model: plain(String(model?.name || model?.id || "no model")).replace(/^Claude\s+/i, ""),
					provider: plain(String(model?.provider ?? "")),
					effort: model?.reasoning ? (pi.getThinkingLevel() ?? "") : "",
					project: plain(basename(ctx.cwd)),
					branch: plain(data.getGitBranch() ?? ""),
					openMs: now - opened,
					...atlasOf(data.getExtensionStatuses().get(KEY) ?? ""),
					...work.now(ctx, lineNow(), () => redraw(), now),
					notes: notesOf(data.getExtensionStatuses()),
					alert: headerAlert(contractState?.contractState()),
					toggle: panel.fits(terminal) && !panel.off ? { act: () => panel.show(!panel.wanted), open } : undefined,
					optimize: optimize.button(),
					original: optimize.original(),
					run: actions.run,
					press: (own) => void pressOwn(own, ctx, actions, deps.configFile).catch(() => {}),
				};
			};
			source = { usage, notes: () => notesOf(data.getExtensionStatuses()), facts };
			const offBoard = onBoard(() => redraw());
			const offLine = onLine(() => {
				useIcons(lineNow().icons);
				redraw();
			});
			// the reset clocks count minutes; a slow tick keeps them true
			const timer = setInterval(() => redraw(), 15_000);
			(timer as { unref?(): void }).unref?.();
			let soon: ReturnType<typeof setTimeout> | undefined;
			onScreen = false;
			const part = clickable((width) => {
				const open = panelShown(terminal);
				const tall = tallNow(terminal, width);
				const now = facts();
				const elsewhere = open ? (statuslineNow(terminal) ? ["notes"] : PANEL_SAYS) : !tall && empty() ? ["where"] : [];
				const drawn = layout(lineNow(), now, width, tui.visibleWidth, { tall, elsewhere, most: Math.max(1, Math.floor((terminal.terminal?.rows ?? 60) / 3)) });
				onScreen = !now.alert || drawn.shown.has("alert");
				if (tall) below = drawn.rows.length - 1;
				if (drawn.moving && !soon) {
					soon = setTimeout(() => {
						soon = undefined;
						redraw();
					}, 100);
					(soon as { unref?(): void }).unref?.();
				}
				return drawn.rows;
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
					clearTimeout(soon);
					offBoard();
					offLine();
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
			// a click must not throw the conversation away
			if (name === "new")
				return () =>
					void Promise.resolve(ctx.ui.confirm("Start a new session?", "This one stays saved and can be resumed."))
						.then((yes) => void (yes && submitLine("/new")))
						.catch(() => {});
			// An unknown slash line would go to the model as a paid message.
			if (!["model", "thinking", "session", "resume", "tree", "copy"].includes(name) && !pi.getCommands?.().some((c) => c.name === name)) return undefined;
			return () => void submitLine(`/${command}`);
		},
	};
}
