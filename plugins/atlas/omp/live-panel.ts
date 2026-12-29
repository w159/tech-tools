/**
 * The card and the board as one object that both terminal hosts hold: what is open, folded and scrolled, what a click,
 * a wheel turn or a key does. Pi (pi/panel.ts) and omp (panel.ts) only paint its lines and pass input on. The drawing
 * is mod/ui, the data live.ts. No host API here.
 */
import { textWidth } from "../mod/ui/width";
import { actionAt } from "../mod/ui/ansi";
import { board, type Tab, TABS } from "../mod/ui/board";
import { card, FOLD } from "../mod/ui/card";
import { LATTE, type Line, MOCHA, mix, type Palette, SPIN_MS, type Ui } from "../mod/ui/line";
import type { View } from "../mod/ui/model";
import { clock } from "../mod/ui/words";
import type { LiveSession } from "./live";

/** What the card and the board of one session share. */
export interface PanelState { folded: boolean; tab: Tab | undefined; scroll: number }
export const newState = (): PanelState => ({ folded: false, tab: undefined, scroll: 0 });

export interface LivePanelOptions {
	live: LiveSession;
	state: PanelState;
	/** Ask the host for a repaint. */
	repaint(): void;
	/** Set for the board that has the keyboard: how it closes. */
	close?(): void;
	/** Pause, resume or stop the loop. */
	loop?(verb: string): void;
	/** The board covers the screen instead of standing above the prompt. */
	full?: boolean;
	/** The board stands in a dialog of the host, which has the height for it and a way to close of its own. */
	inside?: boolean;
}

/** The card never takes more than a third of the screen, and at least its title line. */
export const cardRows = (rows: number): number => Math.max(1, Math.min(12, Math.floor(rows * 0.32)));
const HOVER_MS = 2500;

export class LivePanel {
	#lines: Line[] = [];
	hover: string | null = null;
	#hoverTimer: ReturnType<typeof setTimeout> | undefined;
	#motion: ReturnType<typeof setInterval> | undefined;
	constructor(private readonly o: LivePanelOptions) {}

	/** The lines at `cols`, on a screen `tall` rows high. */
	draw(cols: number, tall: number, ui: Ui): Line[] {
		const { live, state, full, inside } = this.o;
		const view = live.view(state.tab === "agents" || state.tab === "checks");
		this.#animate(live.moving && ui.motion);
		if (state.tab) {
			const rows = full || inside ? tall : Math.max(8, Math.min(36, tall - 12));
			const drawn = board(view, { cols, rows, tab: state.tab, scroll: state.scroll, ...(inside ? { bare: true } : { close: true }), ...(full ? { fill: true } : {}) }, ui);
			state.scroll = drawn.scroll;
			this.#lines = drawn.lines;
		} else this.#lines = card(view, { cols, rows: cardRows(tall), folded: state.folded }, ui);
		return this.#lines;
	}
	/** Frames only while something moves; the clock of a still screen comes from the live data. */
	#animate(on: boolean): void {
		if (!on) {
			clearInterval(this.#motion);
			this.#motion = undefined;
		} else if (!this.#motion) {
			this.#motion = setInterval(() => this.o.repaint(), SPIN_MS);
			this.#motion.unref?.();
		}
	}
	at(row: number, col: number): string | null {
		return actionAt(this.#lines[row], col, textWidth);
	}
	act(action: string): void {
		const { state, close, live } = this.o;
		if (action === FOLD) state.folded = !state.folded;
		else if (action === "close") {
			state.tab = undefined;
			close?.();
		} else if (action.startsWith("loop:")) this.o.loop?.(action.slice(5));
		else if (action === "scroll:down") state.scroll += 8;
		else {
			const tab = /^(?:open|tab):(.+)$/.exec(action)?.[1] as Tab | undefined;
			if (tab && TABS.includes(tab)) Object.assign(state, { tab, scroll: 0 });
		}
		live.refresh();
	}
	/** True when the board took it: the card never holds the wheel. */
	wheel(by: number): boolean {
		if (!this.o.state.tab) return false;
		this.o.state.scroll = Math.max(0, this.o.state.scroll + by);
		return true;
	}
	/** Lights what the pointer is on; true when that changed. */
	point(action: string | null): boolean {
		clearTimeout(this.#hoverTimer);
		// Nothing says that the pointer left, so the highlight ends by itself.
		if (action) {
			this.#hoverTimer = setTimeout(() => this.point(null) && this.o.repaint(), HOVER_MS);
			this.#hoverTimer.unref?.();
		}
		if (this.hover === action) return false;
		this.hover = action;
		return true;
	}
	/** Keys of the board that `/atlas` opens; true when it used one. */
	key(data: string): boolean {
		const { state, close } = this.o;
		if (!close) return false;
		const at = TABS.indexOf(state.tab ?? "overview");
		const go = (by: number) => Object.assign(state, { tab: TABS[(at + by + TABS.length) % TABS.length], scroll: 0 });
		if (data === "\x1b" || data === "q" || data === "\x03" || /^\x1b\[27(?:;1)?u$/.test(data)) this.act("close");
		else if (/^(?:\t|\x1b[[O]C|l)$/.test(data)) go(1);
		else if (/^(?:\x1b\[Z|\x1b[[O]D|h)$/.test(data)) go(-1);
		else if (/^(?:\x1b[[O]B|j)$/.test(data)) state.scroll += 1;
		else if (/^(?:\x1b[[O]A|k)$/.test(data)) state.scroll = Math.max(0, state.scroll - 1);
		else if (/^(?:\x1b\[6~| )$/.test(data)) state.scroll += 10;
		else if (data === "\x1b[5~") state.scroll = Math.max(0, state.scroll - 10);
		else return false;
		return true;
	}
	dispose(): void {
		this.#animate(false);
		clearTimeout(this.#hoverTimer);
	}
}

type Env = Record<string, string | undefined>;
/** Atlas's own violet on the host theme's text, success, warning and error colours; `hex` gives one of those, or nothing.
 * Greys are steps of the theme's own text colour, so they stay readable on any theme. ATLAS_THEME=mocha|latte takes
 * Atlas's palette whole. */
export function themed(dark: boolean, hex: (token: "text" | "success" | "warning" | "error") => string | undefined, env: Env = process.env): Palette {
	const wanted = (env.ATLAS_THEME ?? "").toLowerCase();
	if (/^(latte|light)$/.test(wanted)) return LATTE;
	if (/^(mocha|dark)$/.test(wanted)) return MOCHA;
	const base = dark ? MOCHA : LATTE;
	const from = (token: Parameters<typeof hex>[0], fallback: string) => {
		try {
			return hex(token) ?? fallback;
		} catch {
			return fallback;
		}
	};
	const text = from("text", base.text);
	const back = base.dark ? "#1b1b24" : "#ffffff";
	return { ...base, text, sub: mix(text, back, 0.3), faint: mix(text, back, 0.46), line: mix(text, back, 0.74), ok: from("success", base.ok), warn: from("warning", base.warn), bad: from("error", base.bad) };
}

/** One plain line for the host's own footer when the card is switched off (ATLAS_CARD=off). */
export const statusOf = (v: View): string =>
	[
		v.word && `Atlas ${v.word}`,
		v.word && v.phase,
		v.plan.length ? `${v.planDone}/${v.plan.length} steps` : "",
		v.secs !== undefined ? clock(v.secs) : "",
		v.problems.length ? `${v.problems.length} open` : "",
		v.limits.map((l) => `${l.label} ${l.percent}%`).join(" "),
	]
		.filter(Boolean)
		.join(" | ");
