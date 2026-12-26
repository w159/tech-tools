/**
 * The Atlas panels on omp: the card above the editor and the full-screen board that `/atlas` opens. omp hands widgets a
 * UI host and its theme; the drawing is mod/ui, the data live.ts, what a click or key does live-panel.ts. Main sessions
 * with a terminal only: a `task` subagent, a tmux worker, print and RPC modes stay silent. Cosmetic, so nothing here
 * throws into omp. ATLAS_CARD=off leaves one line in the usage statusline instead.
 */
import * as tui from "@oh-my-pi/pi-tui";
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { type Depth, paint } from "../mod/ui/ansi";
import { type Tab, TABS } from "../mod/ui/board";
import type { Palette, Ui } from "../mod/ui/line";
import { allowed } from "../mod/ui/marks";
import type { OnSent } from "./channels";
import { knobOff } from "./knobs";
import { LiveSession } from "./live";
import { roundOf } from "./loop";
import { LivePanel, newState, type PanelState, statusOf, themed } from "./live-panel";
import { fetchFallowSegment } from "./status-segments";

export const CARD = "atlas";
type Env = Record<string, string | undefined>;

interface Mouse { row: number; col: number; button: string; action: string }
/** The parts of omp's UI host and theme the panels use (extensibility/extensions/render-types.ts, pi-tui theme/contract.ts). */
interface Host { requestRender(): void; size(): { columns: number; rows: number } }
interface Theme { readonly dark: boolean; readonly depth: "truecolor" | "256" | "16"; hex(color: string): string }
interface Ctx {
	cwd: string;
	hasUI?: boolean;
	agent?: { kind?: string };
	sessionManager?: { getSessionId?: () => unknown };
	getContextUsage?: () => { percent?: number | null; tokens?: number | null; contextWindow?: number } | undefined;
	ui?: {
		setWidget(key: string, content: unknown): void;
		custom?: (factory: (host: Host, theme: Theme, keys: unknown, done: (v?: undefined) => void) => unknown, options?: Record<string, unknown>) => Promise<unknown>;
	};
}

/** pi-tui's node API; older hosts lack it, and there the panels are plain rows without the pointer. */
interface Nodes { jsx?: (kind: string, props: Record<string, unknown>) => unknown; signal?: (v: number) => { (): number; peek(): number; set(v: number): void } }

/** omp reports the pointer in a session only with its `tui.mouse` setting on (off as shipped). */
export function mouseOn(settings: unknown): boolean {
	const of = (raw: unknown): unknown => {
		const r = (raw ?? {}) as { tui?: { mouse?: unknown }; "tui.mouse"?: unknown };
		return r.tui?.mouse ?? r["tui.mouse"];
	};
	try {
		const s = settings as { getProjectSettings?: () => unknown; getGlobalSettings?: () => unknown };
		return (of(s.getProjectSettings?.()) ?? of(s.getGlobalSettings?.())) === true;
	} catch {
		return false;
	}
}

interface DrawOptions { nodes: Nodes; live: LiveSession; state: PanelState; env: Env; mouse: () => boolean; close?: () => void; loop?: (verb: string) => void }

/** One panel as omp draws it: a canvas node with the pointer, or a rows object where the host has no nodes. */
export function drawn(host: Host, theme: Theme, o: DrawOptions) {
	const { nodes } = o;
	const revision = nodes.jsx && nodes.signal ? nodes.signal(0) : undefined;
	const repaint = () => {
		if (revision) revision.set(revision.peek() + 1);
		else host.requestRender();
	};
	const panel = new LivePanel({ live: o.live, state: o.state, repaint, ...(o.close ? { close: o.close, full: true } : {}), ...(o.loop ? { loop: o.loop } : {}) });
	const look = allowed(o.env);
	let palette: Palette | undefined;
	const render = (width: number): string[] => {
		revision?.();
		try {
			palette ??= themed(theme.dark, (token) => theme.hex(token), o.env);
			const ui: Ui = { p: palette, ...look, mouse: o.mouse(), hover: panel.hover, tick: Date.now() };
			const depth: Depth = theme.depth === "truecolor" ? "truecolor" : "256";
			const tall = host.size().rows;
			const rows = panel.draw(width, tall, ui).map((line) => paint(line, ui, depth));
			// omp draws its input line directly under a widget; a row of air keeps the two apart where there is room.
			return !o.close && tall >= 30 && rows.length > 2 ? [...rows, ""] : rows;
		} catch {
			return [];
		}
	};
	const key = (data: string): boolean => {
		const used = panel.key(data);
		if (used) repaint();
		return used;
	};
	const onMouse = (e: Mouse): boolean => {
		if (e.button === "wheel-up" || e.button === "wheel-down") {
			const used = panel.wheel(e.button === "wheel-up" ? -3 : 3);
			if (used) repaint();
			return used;
		}
		const action = panel.at(e.row, e.col);
		if (e.action === "move") {
			if (panel.point(action)) repaint();
			return false;
		}
		if (!action || e.button !== "left" || e.action !== "press") return false;
		panel.act(action);
		repaint();
		return true;
	};
	const view = revision
		? nodes.jsx!("canvas", { paint: render, onMouse, ...(o.close ? { onKey: (k: { raw: string; kind: string }) => k.kind !== "release" && key(k.raw) } : {}) })
		: { render, ...(o.close ? { handleInput: (data: string) => void key(data) } : {}), dispose: () => panel.dispose() };
	return { view, repaint, render, dispose: () => panel.dispose() };
}

const textOf = (message: unknown): string => {
	const content = (message as { content?: unknown } | undefined)?.content;
	return typeof content === "string" ? content : Array.isArray(content) ? content.map((c) => (c?.type === "text" ? String(c.text ?? "") : "")).filter(Boolean).join("\n") : "";
};

export interface Panel {
	/** Workers were sent off, or reaped. */
	sent: OnSent;
	/** The files changed: read them again. */
	refresh(): void;
	/** The line for the usage statusline; undefined while the card says it. */
	line(): string | undefined;
}

export function registerPanel(pi: Pick<ExtensionAPI, "on">, deps: { env?: Env; live?: (o: ConstructorParameters<typeof LiveSession>[0]) => LiveSession; nodes?: Nodes; loop?: (verb: string) => void } = {}): Panel {
	const { loop } = deps;
	const nodes = deps.nodes ?? (tui as unknown as Nodes);
	const env = deps.env ?? process.env;
	const card = !knobOff("ATLAS_CARD", env);
	const state = newState();
	let live: LiveSession | undefined;
	let session = "";
	let ui: Ctx["ui"];
	let widget: ReturnType<typeof drawn> | undefined;
	let failure: string | undefined;
	const inputs = new Map<string, unknown>();
	const settings = () => {
		try {
			return (pi as { pi?: { settings?: unknown } }).pi?.settings;
		} catch {
			return undefined; // not initialized
		}
	};
	const mouse = () => mouseOn(settings());

	const close = () => {
		live?.dispose();
		widget?.dispose();
		live = widget = undefined;
		session = "";
		inputs.clear();
		try {
			ui?.setWidget(CARD, undefined);
		} catch {
			// the UI is gone
		}
	};
	const idOf = (ctx: Ctx): string => {
		const id = ctx.sessionManager?.getSessionId?.();
		return typeof id === "string" ? id.trim() : "";
	};
	/** The live session of a main agent with a terminal; opened on first sight, and again when omp switched sessions. */
	const of = (ctx: Ctx | undefined): LiveSession | undefined => {
		if (!ctx?.cwd || ctx.agent?.kind !== "main" || ctx.hasUI === false || !ctx.ui || (env.ATLAS_WORKER_NAME ?? "").trim()) return undefined;
		const id = idOf(ctx);
		if (live && id === session) return live;
		close();
		ui = ctx.ui;
		session = id;
		// The usage statusline under the editor already shows context, cost and limits.
		const context = knobOff("ATLAS_STATUSLINE", env)
			? () => {
					const used = ctx.getContextUsage?.();
					return used ? { percent: used.percent ?? undefined, tokens: used.tokens ?? undefined, window: used.contextWindow } : undefined;
				}
			: undefined;
		const options = { cwd: ctx.cwd, session: id, env, changed: () => widget?.repaint(), ...(context ? { context } : {}) };
		const opened = (live = deps.live?.(options) ?? new LiveSession(options));
		Object.assign(state, newState());
		if (card)
			ctx.ui.setWidget(CARD, (host: Host, theme: Theme) => {
				widget?.dispose();
				widget = drawn(host, theme, { nodes, live: opened, state, env, mouse, ...(loop ? { loop } : {}) });
				return widget.view;
			});
		void fetchFallowSegment("fallow", ctx.cwd).then((line) => line && live === opened && opened.extra([{ label: "Fallow", value: line.replace(/^fallow impact:?\s*/, "") }]));
		return opened;
	};
	const on = pi.on.bind(pi) as unknown as (event: string, handler: (event: any, ctx: Ctx) => unknown) => void;
	const see = (event: string, handler: (event: any, live: LiveSession) => void) =>
		on(event, (e, ctx) => {
			try {
				const now = of(ctx);
				if (now) handler(e ?? {}, now);
			} catch {
				// cosmetic only
			}
			return undefined;
		});

	see("session_start", () => {});
	see("session_switch", () => {});
	see("before_agent_start", (e, now) => {
		failure = undefined;
		if (e.reason !== "revive" && e.prompt) now.prompt(roundOf(String(e.prompt))?.task ?? String(e.prompt));
	});
	see("agent_start", (_e, now) => now.start());
	see("tool_execution_start", (e, now) => {
		inputs.set(e.toolCallId, e.args);
		now.tool(e.toolCallId, String(e.toolName ?? ""), e.args);
	});
	see("tool_execution_end", (e, now) => {
		now.toolEnd(e.toolCallId, String(e.toolName ?? ""), inputs.get(e.toolCallId), e.isError === true, textOf(e.result));
		inputs.delete(e.toolCallId);
	});
	see("message_end", (e, now) => {
		if (e.message?.role !== "assistant") return;
		failure = e.message.stopReason === "error" ? String(e.message.errorMessage || "The provider returned an error") : undefined;
		if (e.message.stopReason === "aborted") failure = "aborted";
		now.reply(textOf(e.message));
	});
	see("session_stop", (_e, now) => now.check());
	see("agent_end", (e, now) => {
		// omp goes on by itself: a retry, a Stop gate's continuation, or workers whose result wakes it
		if (e.willContinue && !e.awaitingAsyncWork) return;
		if (e.willContinue && now.agentsRunning) return now.wait();
		now.end({ aborted: failure === "aborted", ...(failure && failure !== "aborted" ? { error: failure } : {}) });
	});
	on("session_shutdown", (_e, ctx) => {
		if (!ctx?.agent || ctx.agent.kind === "main") close();
		return undefined;
	});

	(pi as Partial<ExtensionAPI>).registerCommand?.("atlas", {
		description: "Open the Atlas board: overview, plan, agents, checks, activity. `/atlas hide` folds the card, `/atlas show` brings it back. Esc closes the board.",
		getArgumentCompletions: (prefix: string) => [...TABS, "hide", "show"].filter((t) => t !== prefix && t.startsWith(prefix.trim())).map((value) => ({ value, label: value })),
		handler: async (args: string, raw: unknown) => {
			const ctx = raw as Ctx;
			const now = of(ctx);
			if (!now || !ctx.ui?.custom) return;
			const word = args.trim().toLowerCase();
			if (word === "hide" || word === "show") {
				Object.assign(state, { folded: word === "hide", tab: undefined });
				now.refresh();
				return;
			}
			const own: PanelState = { ...newState(), tab: TABS.includes(word as Tab) ? (word as Tab) : "overview" };
			const changed = widget;
			let full: ReturnType<typeof drawn> | undefined;
			widget = undefined;
			try {
				await ctx.ui.custom(
					(host, theme, _keys, done) => {
						full = widget = drawn(host, theme, { nodes, live: now, state: own, env, mouse: () => true, close: () => done(), ...(loop ? { loop } : {}) });
						return full.view;
					},
					{ overlay: true, fullscreen: true, mouse: "any" },
				);
			} finally {
				full?.dispose();
				widget = changed;
				widget?.repaint();
			}
		},
	} as never);

	return {
		sent: (workers, reaped) => {
			if (!knobOff("ATLAS_CHANNELS", env)) live?.expect(workers, reaped);
		},
		refresh: () => live?.refresh(),
		line: () => (card || !live ? undefined : statusOf(live.view()) || undefined),
	};
}
