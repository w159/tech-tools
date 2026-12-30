// The row above the prompt while Atlas works: what it does this second, for how long, and a way to stop it. It takes the
// place of Pi's own loader. The window title says the phase, and a terminal that has a progress bar of its own shows the
// plan in it. Pi's row, title and bar come back when the run settles or the session shuts down.
import { basename } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { SPIN_MS } from "../plugins/atlas/mod/ui/line.ts";
import { clock } from "../plugins/atlas/mod/ui/words.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { pictureNow, spinNow } from "./board.ts";
import { dialogShown } from "./backdrop.ts";
import { button, type Row, row, type Segment, space } from "./kit.ts";
import { can, lead, mix, tokens } from "./look.ts";
import { current, subscribe } from "./live.ts";
import { clickable } from "./pointer.ts";
import { bar, type Measure, panel, panelShown } from "./side.ts";
import { stepNow } from "./steps.ts";
import { steps } from "./todos.ts";

type View = { on(event: any, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Snapshot = ReturnType<typeof current>;

const WIDGET = "atlas-working";
const phaseOf = (snap: Snapshot) => snap?.phase ?? "";
const headingText = (asking: boolean, snap: Snapshot) => (asking ? "waiting for you" : phaseOf(snap) || "working");

/** Words with a soft light that passes over them, so a long wait looks alive. */
export function shimmer(text: string, at: number, moving: boolean): Segment[] {
	const { sub, text: bright } = tokens();
	if (!moving || !can().color) return [{ text, ink: "sub" }];
	// an emoji made of several code points stays one letter
	const letters = [...new Intl.Segmenter().segment(text)].map((s) => s.segment);
	const REST = 14; // cells of dark between two passes
	const head = ((at / 1000) * 22) % (letters.length + REST);
	const out: Segment[] = [];
	letters.forEach((letter, i) => {
		const near = Math.max(0, 1 - Math.abs(i - head) / 5);
		const ink = mix(sub, bright, Math.round(near * 4) / 4);
		const last = out.at(-1);
		if (last?.ink === ink) last.text += letter;
		else out.push({ text: letter, ink });
	});
	return out;
}

export interface Doing {
	/** "Editing cart.py", or what it waits for. */
	text: string;
	secs?: number;
	asking: boolean;
	/** How much of the plan is done, where the side panel does not show it. */
	plan?: { done: number; of: number };
	stop?: () => void;
}

export function doingRow({ text, secs, asking, plan, stop }: Doing, width: number, m: Pick<Measure, "visibleWidth" | "truncateToWidth">, now = Date.now()): Row {
	const share: Segment[] = plan ? [{ ...space(2), drop: 2 }, ...bar(plan.done / plan.of, 8, "accent").map((s) => ({ ...s, drop: 2 })), { text: `  ${plan.done} of ${plan.of}  `, ink: "sub", drop: 2 }] : [];
	const end: Segment[] = [...(width < 60 ? [] : share), ...(secs === undefined ? [] : [{ text: clock(secs), ink: "faint", drop: 1 }]), ...(stop ? [{ ...space(2), drop: 1 }, button(`${lead("stop")}Stop`, "plain", stop)] : []), space()];
	const taken = end.reduce((sum, s) => sum + m.visibleWidth(s.text), 0) + 4;
	const words = m.visibleWidth(text) > width - taken ? m.truncateToWidth(text, Math.max(4, width - taken), "…").replace(/\x1b\[[0-9;]*m/g, "") : text;
	const mark: Segment = { text: ` ${asking ? "◆" : spinNow(now)} `, ink: asking ? "warn" : "accent", bold: true };
	return row([mark, ...(asking ? [{ text: words, ink: "text" }] : shimmer(words, now, can().motion)), space(Math.max(1, width - taken + 1 - m.visibleWidth(words))), ...end], width, m.visibleWidth);
}

/** The terminal's own progress bar (OSC 9;4), where one is known: how much of the plan is verified. */
function progress(tui: any, state: "off" | "plan" | "busy" | "paused", share = 0) {
	// Pi has a setting that shows a bar of its own; two would fight
	if (!can().native || !/^on$/i.test(process.env.ATLAS_PI_PROGRESS ?? "") || tui?.terminal?.progressInterval) return;
	const code = { off: "0", plan: `1;${Math.round(share * 100)}`, busy: "3", paused: `4;${Math.round(share * 100)}` }[state];
	tui?.terminal?.write(`\x1b]9;4;${code}\x07`);
}

export function registerWorking(view: View, pi: ExtensionAPI, live = { current, subscribe }) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_WORKING")) return;

	let ctx: ExtensionContext | undefined;
	let tui: any;
	let lib: Measure | undefined;
	let unsubscribe: (() => void) | undefined;
	let ticker: ReturnType<typeof setInterval> | undefined;
	let busy = false;
	let asking = false;
	let heading = "";
	let shared = "";
	const tools = new Map<string, string>(); // call id -> name, for the time before the board has a picture

	// Pi has no "restore the title" call, so this rebuilds its own (interactive-mode updateTerminalTitle).
	const title = (extra?: string) => {
		const project = basename(ctx!.cwd);
		if (extra !== undefined) return ["π", project, extra].filter(Boolean).join(" - ");
		return ["π", pi.getSessionName?.(), project].filter(Boolean).join(" - ");
	};
	const showing = () => busy || asking;

	const doing = (beside = false): Doing => {
		const picture = pictureNow();
		const secs = picture?.secs;
		if (asking && !dialogShown()) return { text: "Waiting for your answer", secs, asking };
		const seats = live.current()?.seats ?? [];
		const step = stepNow();
		if (step) {
			const took = Math.floor((Date.now() - step.since) / 1000);
			// the panel has the clock of the whole request; here it is the step's own, once it takes a while
			return { text: step.text, secs: beside ? (took >= 3 ? took : undefined) : secs, asking, stop: ctx?.abort ? () => ctx?.abort() : undefined };
		}
		const text = picture?.doing && picture.doing !== "Thinking" ? picture.doing : ([...tools.values()].at(-1) ? `Using ${[...tools.values()].at(-1)}` : seats.length ? `Waiting for ${seats.length === 1 ? seats[0] : `${seats.length} agents`}` : "Thinking");
		return { text, secs: beside ? undefined : secs, asking, stop: ctx?.abort ? () => ctx?.abort() : undefined };
	};
	const place = () => {
		if (!ctx || !lib) return;
		const m = lib;
		panel.doing = true;
		ctx.ui.setWidget(WIDGET, (screen: any) => {
			tui = screen;
			return clickable((width) => {
				const beside = panelShown(screen);
				const list = beside ? [] : steps(true);
				const now = doing(beside);
				// without the panel nothing else names the step
				if (now.text === "Thinking") now.text = list.find((s) => s.state === "now")?.text ?? now.text;
				return [row([], width, m.visibleWidth), doingRow({ ...now, ...(list.length ? { plan: { done: list.filter((s) => s.state === "done").length, of: list.length } } : {}) }, width, m)];
			});
		});
	};

	/** What lies outside the frame: the window's title and its progress bar. */
	const paint = () => {
		if (!ctx || !showing()) return;
		try {
			const next = title(headingText(asking, live.current()));
			if (next !== heading) ctx.ui.setTitle((heading = next));
			const plan = steps();
			const share = plan.length ? plan.filter((s) => s.state === "done").length / plan.length : 0;
			const said = `${asking}${share}`;
			if (said !== shared) progress(tui, asking ? "paused" : plan.length ? "plan" : "busy", share);
			shared = said;
		} catch {
			// the UI is gone: cosmetic only
		}
	};

	const restore = () => {
		busy = asking = false;
		tools.clear();
		unsubscribe?.();
		unsubscribe = undefined;
		clearInterval(ticker);
		ticker = undefined;
		panel.doing = false;
		if (!heading) return;
		heading = shared = "";
		try {
			ctx?.ui.setWidget(WIDGET, undefined);
			ctx?.ui.setWorkingVisible(true);
			ctx?.ui.setTitle(title());
			progress(tui, "off");
		} catch {
			// the UI is gone: cosmetic only
		}
	};

	const show = () => {
		if (!ctx || ticker) return paint();
		unsubscribe ??= live.subscribe(paint);
		try {
			ctx.ui.setWorkingVisible(false);
			place();
		} catch {
			// the UI is gone: cosmetic only
		}
		// frames for the spinner; where nothing moves the clock still counts
		ticker = setInterval(() => tui?.requestRender(), can().motion ? SPIN_MS : 1000);
		ticker.unref?.();
		paint();
	};
	const start = (next: ExtensionContext) => {
		ctx = next;
		busy = true;
		show();
	};

	view.on("session_start", async () => {
		lib ??= await import("@earendil-works/pi-tui");
	});
	view.on("agent_start", (_event, next) => start(next));
	view.on("turn_start", (_event, next) => start(next));
	view.on("tool_execution_start", (event, next) => {
		ctx = next;
		tools.set(event.toolCallId, event.toolName);
		paint();
	});
	view.on("tool_execution_end", (event, next) => {
		ctx = next;
		tools.delete(event.toolCallId);
		paint();
	});
	view.on("ui_prompt_start", (event, next) => {
		ctx = next;
		// a screen that opens while nothing runs is one the person opened
		if (event.kind === "custom" && !busy) return;
		asking = true;
		show();
	});
	view.on("ui_prompt_end", (_event, next) => {
		ctx = next;
		asking = false;
		// A command can prompt while nothing runs: then there is no working state to go back to.
		if (busy) paint();
		else restore();
	});
	view.on("agent_settled", (_event, next) => {
		ctx = next;
		restore();
	});
	view.on("session_shutdown", (_event, next) => {
		ctx = next;
		restore();
	});
}
