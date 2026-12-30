// The live session on Pi and where it shows: the side panel (side.ts), one row above the prompt where the panel does not
// fit, and `/atlas` or ctrl+alt+a for the five tabs that Claude Code and omp have too. ATLAS_CARD=off removes the panel and
// the row. It draws in the TUI only. The data is plugins/atlas/omp/live.ts.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import { clip, SPIN_MS } from "../plugins/atlas/mod/ui/line.ts";
import { type Tab, TABS } from "../plugins/atlas/mod/ui/board.ts";
import { loopOpen } from "../plugins/atlas/mod/ui/loop.ts";
import { LOOP, roundOf } from "../plugins/atlas/mod/ui/loop-driver.ts";
import { SPIN } from "../plugins/atlas/mod/ui/marks.ts";
import type { View as Picture } from "../plugins/atlas/mod/ui/model.ts";
import { goalOfBrief } from "../plugins/atlas/mod/ui/sources.ts";
import type { OnSent } from "../plugins/atlas/omp/channels.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { LiveSession } from "../plugins/atlas/omp/live.ts";
import { newState, type PanelState } from "../plugins/atlas/omp/live-panel.ts";
import { fetchFallowSegment } from "../plugins/atlas/omp/status-segments.ts";
import { actionsOf, notesNow, statuslineNow, usageNow } from "./footer.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { board, onBoard } from "./kit.ts";
import { jobsOf, lastLine, outputOf } from "./jobs.ts";
import { limitsOf } from "./limits.ts";
import { can, onSurface, tokens } from "./look.ts";
import { Loops } from "./loop.ts";
import { contextOf, lookOf, Panel } from "./panel.ts";
import { clickable } from "./pointer.ts";
import { readRepo, type Repo } from "./repo.ts";
import { registerRows, textOf } from "./rows.ts";
import { running } from "./runs.ts";
import { stripEscapes } from "./strip-escapes.ts";
import { dockSide, type Measure, panel, panelShown, type SideFacts, sideRows, summaryRow } from "./side.ts";
import { onPlan, planMissing, steps } from "./todos.ts";

const SUMMARY = "atlas";
const SHORTCUT = "ctrl+alt+a"; // no Pi default binds it (docs/keybindings.md)
const inTui = (ctx: ExtensionContext) => ctx.mode === "tui";

/** The spinner's cell now; a still mark where nothing may move. */
export const spinNow = (at = Date.now()): string => (can().motion ? SPIN[Math.floor(at / SPIN_MS) % SPIN.length]! : "●");

/** The owner's choice of /atlas hide, kept for the next session. */
const choiceFile = () => join(process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent"), "atlas-panel.json");
const readChoice = (): boolean => {
	try {
		return JSON.parse(readFileSync(choiceFile(), "utf8")).shown !== false;
	} catch {
		return true;
	}
};
function keepChoice(shown: boolean) {
	try {
		mkdirSync(dirname(choiceFile()), { recursive: true });
		writeFileSync(choiceFile(), JSON.stringify({ shown }));
	} catch {
		// it lasts for this session only
	}
}

let shownSession: Session | undefined;
/** The picture of the session on screen, for the row that says what happens (working.ts). */
export const pictureNow = (): Picture | undefined => shownSession?.live?.view();

/** What runs in the background now, with the last line each job printed. */
const jobsNow = (ctx: ExtensionContext) =>
	jobsOf(ctx.cwd, ctx.sessionManager.getSessionId())
		.filter((job) => job.state === "running")
		.map((job) => ({ name: oneLine(job.name), state: "running" as const, startedAt: job.startedAt, doing: oneLine(lastLine(outputOf(job))) }));
const oneLine = (text: string) => stripEscapes(text).replace(/\s+/g, " ").trim();

/** The session's live data and what draws it. */
class Session {
	live: LiveSession | undefined;
	ctx: ExtensionContext | undefined;
	readonly state: PanelState = { ...newState(), folded: true };
	loops: Loops | undefined;
	#pi: ExtensionAPI;
	#render: (() => void) | undefined;
	#said: string | undefined;
	#repo: Repo | undefined;
	#stops: (() => void)[] = [];
	#motion: ReturnType<typeof setInterval> | undefined;
	readonly #card = !knobOff("ATLAS_CARD");
	readonly #line = !knobOff("ATLAS_STATUSLINE");

	constructor(pi: ExtensionAPI) {
		this.#pi = pi;
	}
	open(ctx: ExtensionContext) {
		this.close();
		this.ctx = ctx;
		shownSession = this;
		const live = new LiveSession({ cwd: ctx.cwd, session: ctx.sessionManager.getSessionId(), context: contextOf(ctx), jobs: () => jobsNow(ctx), changed: () => this.#changed() });
		this.live = live;
		// a job the person starts with /bg comes with no event; once it is seen, the session reads on by itself
		const watch = setInterval(() => !live.moving && jobsNow(ctx).length && live.refresh(), 1000);
		watch.unref?.();
		this.#stops.push(() => clearInterval(watch));
		Object.assign(this.state, { tab: undefined, scroll: 0 });
		panel.off = !this.#card;
		panel.wanted = readChoice();
		panel.show = (wanted) => {
			panel.wanted = wanted;
			keepChoice(wanted);
			this.#render?.();
		};
		if (this.#card) void import("@earendil-works/pi-tui").then((lib) => this.ctx === ctx && this.#place(ctx, lib)).catch(() => {});
		this.look();
		void fetchFallowSegment("fallow", ctx.cwd).then((line) => line && live.extra([{ label: "Fallow", value: line.replace(/^fallow impact:?\s*/, "") }]));
		this.#changed();
	}
	/** Reads what git says: the branch and the changed files. */
	look(fresh = false) {
		const ctx = this.ctx;
		if (!ctx || !this.#card) return;
		void readRepo(ctx.cwd, { fresh }).then((repo) => {
			if (this.ctx !== ctx) return;
			this.#repo = repo;
			this.#render?.();
		});
	}
	/** `said`: the statusline is on screen and has the usage. */
	#facts(said = false): SideFacts {
		const view = this.live!.view();
		const usage = said ? undefined : usageNow();
		const now = Date.now();
		const workers = running().map((w) => ({ name: w.name, doing: w.tool ?? "", secs: Math.round((now - w.startedAt) / 1000) }));
		const seats = view.agents.filter((a) => a.state === "running" && !workers.some((w) => w.name === a.name)).map((a) => ({ name: a.name, doing: a.doing ?? "", secs: a.secs ?? 0 }));
		return {
			project: basename(this.ctx!.cwd).replace(/[\x00-\x1f\x7f]+/g, " ") || this.ctx!.cwd,
			repo: this.#repo,
			view,
			steps: steps(view.status === "working" || view.status === "checking"),
			planMissing: planMissing(),
			proof: board().proof,
			learned: board().learned,
			agents: [...workers, ...seats],
			jobs: view.jobs.map((j) => ({ name: j.name, doing: j.doing ?? "", secs: j.secs ?? 0 })),
			meters: usage?.meters ?? [],
			spent: usage?.spent ?? "",
			tokens: usage?.tokens ?? "",
			providers: usage?.spend.rows.map((r) => ({ name: r.provider, label: r.label })),
			notes: notesNow(),
			spin: spinNow(now),
		};
	}
	#place(ctx: ExtensionContext, lib: Measure) {
		const { run: open } = actionsOf(this.#pi, ctx);
		ctx.ui.setWidget(SUMMARY, (tui: any) => {
			const rows = clickable((width) => sideRows(this.#facts(statuslineNow(tui)), width, tui.terminal.rows, lib, open));
			const beside = {
				...rows,
				render: (width: number) => rows.render(width).map((line) => (can().color ? onSurface(line, tokens().s1, width, lib.visibleWidth) : line)),
			};
			const place = dockSide(tui, beside, () => panelShown(tui));
			this.#stops.push(place.remove, onBoard(() => tui.requestRender()), onPlan(() => tui.requestRender()));
			this.#render = () => tui.requestRender();
			const summary = clickable((width) => {
				place.keep(); // Pi puts its own layout back when it changes modes
				// while Atlas works, its own row (working.ts) says what this one would
				const line = panelShown(tui) || panel.doing ? undefined : summaryRow(this.#facts(), width, lib, open);
				return line ? [line] : [];
			});
			return summary;
		});
	}
	/** Frames for the spinner and the clock while work runs, where the row above the prompt (working.ts) does not make them. */
	#animate() {
		// a job that only runs on is redrawn each second, when the session reads it again
		if (!this.live?.busy) {
			clearInterval(this.#motion);
			this.#motion = undefined;
			return;
		}
		this.#motion ??= setInterval(() => panel.doing || this.#render?.(), can().motion ? SPIN_MS : 1000);
		(this.#motion as { unref?(): void }).unref?.();
	}
	/** Without the panel a loop is named among the statuses: nothing else on Pi's screen shows one. */
	#changed() {
		try {
			if (this.#card) {
				this.#animate();
				return this.#render?.();
			}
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
		clearInterval(this.#motion);
		this.#motion = undefined;
		for (const stop of this.#stops.splice(0)) stop();
		if (shownSession === this) shownSession = undefined;
		try {
			if (this.#card) this.ctx?.ui.setWidget(SUMMARY, undefined);
			if (this.#said) this.ctx?.ui.setStatus(LOOP, undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
		this.ctx = this.#said = this.#repo = undefined;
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
		if (!failed && /(^|__)(bash|edit|write|ctx_patch|ctx_shell|ctx_execute)$/.test(e.toolName)) session.look(true);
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
	see("agent_settled", (e, live) => {
		live.end({ aborted: e.aborted === true, ...(failure ? { error: failure } : {}) });
		session.look(true);
	});
	on("session_shutdown", () => session.close());
}

/** `/atlas` opens the board with the keyboard on it; `/atlas plan` opens that tab, `/atlas hide` puts the panel away. */
function registerCommand(pi: ExtensionAPI, session: Session) {
	let opened = false;
	const open = async (args: string, ctx: ExtensionContext) => {
		if (!inTui(ctx)) return;
		if (!session.live) session.open(ctx);
		const word = args.trim().toLowerCase();
		if (word === "hide" || word === "show") return panel.show(word === "show");
		if (opened) return;
		opened = true;
		try {
			const own: PanelState = { ...newState(), tab: TABS.includes(word as Tab) ? (word as Tab) : "overview" };
			const { visibleWidth } = await import("@earendil-works/pi-tui");
			await ctx.ui.custom<void>(
				(tui, theme, _keys, done) => {
					const close = () => done();
					const rows = () => Math.floor(tui.terminal.rows * 0.85) - FRAME_ROWS;
					const inner = new Panel({ tui, theme, live: session.live!, state: own, look: lookOf(), env: process.env, close, rows, loop: (verb) => void session.loops?.say(verb) });
					return Object.assign(framed({ render: (width: number) => inner.render(width), handleMouse: (event: any) => inner.handleMouse(event), handleInput: (data: string) => inner.handleInput(data), invalidate: () => inner.invalidate() }, theme, visibleWidth, { get title() { return pictureNow()?.status === "ready" ? "Atlas" : clip(pictureNow()?.headline ?? "Atlas", 60); }, close }), { dispose: () => inner.dispose() });
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: "85%", minWidth: 40, maxHeight: "90%", margin: 1 } },
			);
		} finally {
			opened = false;
			session.live?.refresh();
		}
	};
	pi.registerCommand("atlas", {
		description: "Open the Atlas board: overview, plan, agents, checks, activity. `/atlas hide` puts the side panel away, `/atlas show` brings it back.",
		getArgumentCompletions: (prefix) => [...TABS, "hide", "show"].filter((t) => t !== prefix && t.startsWith(prefix.trim())).map((value) => ({ value, label: value })),
		handler: open,
	});
	pi.registerShortcut(SHORTCUT, { description: "Open the Atlas board", handler: (ctx) => open("", ctx) });
}

export function registerBoard(pi: ExtensionAPI): { sent: OnSent } {
	const session = new Session(pi);
	follow(pi, session);
	session.loops = new Loops(pi, () => session.live?.refresh());
	registerCommand(pi, session);
	registerRows(pi);
	return { sent: (workers, reaped) => session.live?.expect(workers, reaped) };
}
