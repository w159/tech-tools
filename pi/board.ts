// The shared Atlas board on Pi (the one Claude Code and omp show): its card above the prompt, `/atlas` or
// ctrl+alt+a for the five tabs, `/atlas-loop` for a loop. The card starts folded: Pi's own todo list and footer sit
// below it. ATLAS_CARD=off removes the card. It draws in the TUI only. The drawing is plugins/atlas/mod/ui, the data plugins/atlas/omp/live.ts.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { type Tab, TABS } from "../plugins/atlas/mod/ui/board.ts";
import { loopOpen } from "../plugins/atlas/mod/ui/loop.ts";
import { LOOP, roundOf } from "../plugins/atlas/mod/ui/loop-driver.ts";
import { goalOfBrief } from "../plugins/atlas/mod/ui/sources.ts";
import type { OnSent } from "../plugins/atlas/omp/channels.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { LiveSession } from "../plugins/atlas/omp/live.ts";
import { newState, type PanelState } from "../plugins/atlas/omp/live-panel.ts";
import { fetchFallowSegment } from "../plugins/atlas/omp/status-segments.ts";
import { limitsOf } from "./limits.ts";
import { Loops } from "./loop.ts";
import { contextOf, lookOf, Panel } from "./panel.ts";
import { registerRows, textOf } from "./rows.ts";

const CARD = "atlas";
const SHORTCUT = "ctrl+alt+a"; // no Pi default binds it (docs/keybindings.md)
const inTui = (ctx: ExtensionContext) => ctx.mode === "tui";

/** The session's live data and the card that draws it. */
class Session {
	live: LiveSession | undefined;
	ctx: ExtensionContext | undefined;
	readonly state: PanelState = { ...newState(), folded: true };
	loops: Loops | undefined;
	#render: (() => void) | undefined;
	#said: string | undefined;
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
	/** Without the card a loop is named in the footer: nothing else on Pi's screen shows one. */
	#changed() {
		try {
			if (this.#card) return this.#render?.();
			const loop = this.live?.view().loop;
			const text = this.#line && loop && loopOpen(loop) ? `loop ${loop.status === "paused" ? "paused" : `round ${loop.round} of ${loop.max}`}` : undefined;
			if (text === this.#said) return;
			this.#said = text;
			this.ctx?.ui.setStatus(LOOP, text);
		} catch {
			// the UI is gone: cosmetic only
		}
	}
	close() {
		this.live?.dispose();
		this.live = this.#render = undefined;
		try {
			if (this.#card) this.ctx?.ui.setWidget(CARD, undefined);
			if (this.#said) this.ctx?.ui.setStatus(LOOP, undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
		this.ctx = this.#said = undefined;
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
function registerCommand(pi: ExtensionAPI, session: Session) {
	const open = async (args: string, ctx: ExtensionContext) => {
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
	};
	pi.registerCommand("atlas", {
		description: "Open the Atlas board: overview, plan, agents, checks, activity. `/atlas hide` folds the card, `/atlas show` brings it back. Esc closes the board.",
		getArgumentCompletions: (prefix) => [...TABS, "hide", "show"].filter((t) => t !== prefix && t.startsWith(prefix.trim())).map((value) => ({ value, label: value })),
		handler: open,
	});
	pi.registerShortcut(SHORTCUT, { description: "Open the Atlas board", handler: (ctx) => open("", ctx) });
}

export function registerBoard(pi: ExtensionAPI): { sent: OnSent; appearance(): "dark" | "light" | undefined } {
	const session = new Session();
	follow(pi, session);
	session.loops = new Loops(pi, () => session.live?.refresh());
	registerCommand(pi, session);
	registerRows(pi);
	return { sent: (workers, reaped) => session.live?.expect(workers, reaped), appearance: () => session.ctx?.ui.theme?.appearance };
}
