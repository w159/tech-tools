// The Atlas panels on Pi: one card above the prompt that says what is happening, opens into a board of five tabs, and
// quiet one-line rows for Atlas's own tools in the transcript. They draw in the TUI only; print, JSON and RPC modes
// (and worker processes) stay silent. The drawing is plugins/atlas/mod/ui, the data plugins/atlas/omp/live.ts.
import type { ExtensionAPI, ExtensionContext, Theme } from "@earendil-works/pi-coding-agent";
import { type Tab, TABS } from "../plugins/atlas/mod/ui/board.ts";
import { goalOfBrief } from "../plugins/atlas/mod/ui/sources.ts";
import { LOOP, roundOf } from "../plugins/atlas/mod/ui/loop-driver.ts";
import { registerAtlasCoreCommand } from "../plugins/atlas/omp/core-command.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { LiveSession } from "../plugins/atlas/omp/live.ts";
import { newState, type PanelState, statusOf } from "../plugins/atlas/omp/live-panel.ts";
import { pluginRoot } from "../plugins/atlas/omp/plugin-path.ts";
import { fetchFallowSegment } from "../plugins/atlas/omp/status-segments.ts";
import { registerTeamTool, type TypeBuilder } from "../plugins/atlas/omp/team-tool.ts";
import { registerAtlasTuiCommand } from "../plugins/atlas/omp/tui-command.ts";
import { registerHeader } from "./header.ts";
import { Loops } from "./loop.ts";
import { contextOf, lookOf, Panel } from "./panel.ts";
import { registerRows, textOf } from "./rows.ts";
import { limitsOf } from "./limits.ts";

const CARD = "atlas";

// team-tool.ts builds its schema with typebox's `Type`. Plain JSON Schema is the same thing and needs no import.
const OPTIONAL = Symbol("optional");
const Type: TypeBuilder = {
	Object: (props) => ({ type: "object", properties: props, required: Object.keys(props).filter((k) => !(props[k] as any)[OPTIONAL]) }),
	Union: (items) => ({ anyOf: items }),
	Literal: (value) => ({ type: "string", const: value }),
	Optional: (item) => ({ ...(item as object), [OPTIONAL]: true }),
	String: (opts) => ({ type: "string", ...opts }),
	Number: () => ({ type: "number" }),
	Array: (items) => ({ type: "array", items }),
};

const inTui = (ctx: ExtensionContext) => ctx.mode === "tui";
function mod(name: string, register: () => unknown) {
	try {
		register();
	} catch (error) {
		console.error(`atlas: ${name} is off: ${error instanceof Error ? error.message : String(error)}`);
	}
}

/** The session's live data and the card that draws it. */
class Session {
	live: LiveSession | undefined;
	ctx: ExtensionContext | undefined;
	readonly state = newState();
	loops: Loops | undefined;
	#render: (() => void) | undefined;
	readonly #card = !knobOff("ATLAS_CARD");
	readonly #line = !knobOff("ATLAS_STATUSLINE");

	open(ctx: ExtensionContext) {
		this.close();
		this.ctx = ctx;
		const live = new LiveSession({ cwd: ctx.cwd, session: ctx.sessionManager.getSessionId(), context: contextOf(ctx), changed: () => this.#changed() });
		this.live = live;
		Object.assign(this.state, { tab: undefined, scroll: 0 });
		if (this.#card)
			ctx.ui.setWidget(CARD, (tui, theme) => {
				this.#render = () => tui.requestRender();
				return new Panel({ tui, theme, live, state: this.state, look: lookOf(), env: process.env, loop: (verb) => void this.loops?.say(verb) });
			});
		void fetchFallowSegment("fallow", ctx.cwd).then((line) => line && live.extra([{ label: "Fallow", value: line.replace(/^fallow impact:?\s*/, "") }]));
		this.#changed();
	}
	/** Pi's footer gets a line of its own only where the card is switched off. */
	#changed() {
		try {
			if (this.#card) this.#render?.();
			else if (this.#line && this.live) this.ctx?.ui.setStatus(CARD, statusOf(this.live.view()) || undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
	}
	close() {
		this.live?.dispose();
		this.live = this.#render = undefined;
		try {
			this.ctx?.ui.setWidget(CARD, undefined);
			this.ctx?.ui.setStatus(CARD, undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
		this.ctx = undefined;
	}
}

function follow(pi: ExtensionAPI, session: Session) {
	const on = pi.on.bind(pi) as (event: string, handler: (event: any, ctx: ExtensionContext) => unknown) => void;
	// A panel's handler runs in the TUI only, and its failure never reaches Pi.
	const see = (event: string, handler: (event: any, live: LiveSession, ctx: ExtensionContext) => void) =>
		on(event, (e, ctx) => {
			if (!inTui(ctx)) return;
			try {
				if (event === "session_start" || !session.live) session.open(ctx);
				handler(e, session.live!, ctx);
			} catch {
				// cosmetic only
			}
		});
	const inputs = new Map<string, unknown>();
	let failure: string | undefined;

	see("session_start", () => {});
	see("input", (e, live) => {
		if (e.source !== "extension") live.prompt(String(e.text ?? ""));
	});
	see("before_agent_start", (e, live) => {
		if (e.messageType === "custom" && e.message?.customType === LOOP) live.prompt(roundOf(textOf(e.message.content))?.task ?? "");
	});
	see("agent_start", (_e, live) => {
		failure = undefined;
		live.start();
	});
	see("tool_execution_start", (e, live) => {
		inputs.set(e.toolCallId, e.args);
		live.tool(e.toolCallId, e.toolName, e.args);
		if (e.toolName === "atlas_agent") live.agent(e.toolCallId, { name: String(e.args?.name || e.args?.agent || "agent").replace(/^\w+:/, ""), role: String(e.args?.agent ?? "").replace(/^\w+:/, "") || undefined, goal: goalOfBrief(e.args?.task) });
	});
	see("tool_execution_update", (e, live) => {
		const now = e.partialResult?.details?.now;
		if (e.toolName === "atlas_agent" && now) live.agent(e.toolCallId, { ...now });
	});
	see("tool_execution_end", (e, live) => {
		const failed = e.isError === true;
		const text = textOf(e.result?.content);
		live.toolEnd(e.toolCallId, e.toolName, inputs.get(e.toolCallId), failed, text);
		if (e.toolName === "atlas_agent") live.agent(e.toolCallId, { state: failed ? "failed" : "done", endedAt: Date.now() });
		inputs.delete(e.toolCallId);
	});
	see("after_provider_response", (e, live) => {
		const limits = limitsOf(e.headers ?? {});
		if (limits.length) live.limits(limits);
	});
	see("model_select", (_e, live) => live.limits([])); // another provider has other limits
	see("message_end", (e, live) => {
		if (e.message?.role !== "assistant") return;
		failure = e.message.stopReason === "error" ? String(e.message.errorMessage || "The provider returned an error") : undefined;
		live.reply(textOf(e.message.content));
	});
	see("agent_end", (_e, live) => live.check());
	see("agent_settled", (e, live) => live.end({ aborted: e.aborted === true, ...(failure ? { error: failure } : {}) }));
	on("session_shutdown", () => session.close());
}

/** `/atlas` opens the board with the keyboard on it; `/atlas plan` opens that tab, `/atlas hide` folds the card. */
function registerBoard(pi: ExtensionAPI, session: Session) {
	pi.registerCommand("atlas", {
		description: "Open the Atlas board: overview, plan, agents, checks, activity. `/atlas hide` folds the card, `/atlas show` brings it back. Esc closes the board.",
		getArgumentCompletions: (prefix) => [...TABS, "hide", "show"].filter((t) => t !== prefix && t.startsWith(prefix.trim())).map((value) => ({ value, label: value })),
		handler: async (args, ctx) => {
			if (!inTui(ctx)) return;
			if (!session.live) session.open(ctx);
			const word = args.trim().toLowerCase();
			if (word === "hide" || word === "show") {
				Object.assign(session.state, { folded: word === "hide", tab: undefined });
				session.live!.refresh();
				return;
			}
			const own: PanelState = { ...newState(), tab: TABS.includes(word as Tab) ? (word as Tab) : "overview" };
			// the card and the board say the same thing, so only one of them is on screen
			const folded = session.state.folded;
			Object.assign(session.state, { folded: true, tab: undefined });
			try {
				await ctx.ui.custom<void>((tui, theme, _keys, done) => new Panel({ tui, theme, live: session.live!, state: own, look: lookOf(), env: process.env, close: () => done(), loop: (verb) => void session.loops?.say(verb) }));
			} finally {
				session.state.folded = folded;
				session.live?.refresh();
			}
		},
	});
}

export function registerUi(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER) return;
	const session = new Session();
	mod("the card", () => follow(pi, session));
	mod("loops", () => (session.loops = new Loops(pi, () => session.live?.refresh())));
	mod("/atlas", () => registerBoard(pi, session));
	mod("transcript rows", () => registerRows(pi));
	mod("header", () => registerHeader(pi, process.env, () => session.ctx?.ui.theme?.appearance));
	mod("atlas_team", () => {
		const host = {
			typebox: { Type },
			registerTool(tool: any) {
				pi.registerTool({
					...tool,
					execute: (id: string, params: unknown, signal: unknown, update: unknown, ctx: ExtensionContext) =>
						tool.execute(id, params, signal, update, { cwd: ctx.cwd, sessionManager: ctx.sessionManager, ui: inTui(ctx) ? ctx.ui : undefined }),
				});
			},
		};
		registerTeamTool(host, pluginRoot(), undefined, process.env, (workers, reaped) => session.live?.expect(workers, reaped), "pi");
	});
	mod("/atlas-core", () => registerAtlasCoreCommand(pi as any));
	mod("/atlas-tui", () =>
		registerAtlasTuiCommand({
			registerCommand: (name: string, command: any) =>
				pi.registerCommand(name, {
					...command,
					// RPC has a UI but no terminal to hand over.
					handler: async (args, ctx) => {
						if (inTui(ctx)) await command.handler(args, ctx);
					},
				}),
		} as any),
	);
}
