// The Atlas card and board as Pi components. They draw what plugins/atlas/mod/ui lays out, in the colours of the Pi
// theme in use, and turn clicks into the actions those layouts name. No import of pi-tui at run time: a component is
// any object with render(), and Pi hands over the TUI and the theme.
import type { ExtensionContext, Theme } from "@earendil-works/pi-coding-agent";
import type { Component, TUI, TuiMouseEvent } from "@earendil-works/pi-tui";
import { textWidth } from "../plugins/atlas/mod/design/theme.ts";
import { actionAt, type Depth, paint } from "../plugins/atlas/mod/ui/ansi.ts";
import { board, type Tab, TABS } from "../plugins/atlas/mod/ui/board.ts";
import { card, FOLD } from "../plugins/atlas/mod/ui/card.ts";
import { LATTE, type Line, MOCHA, mix, type Palette, SPIN_MS, type Ui } from "../plugins/atlas/mod/ui/line.ts";
import { allowed } from "../plugins/atlas/mod/ui/marks.ts";
import type { LiveSession } from "../plugins/atlas/omp/live.ts";

type Env = Record<string, string | undefined>;

const XTERM = [0, 95, 135, 175, 215, 255];
const hex = (...rgb: number[]) => `#${rgb.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
/** The colour in an SGR sequence Pi's theme hands out; undefined for the terminal's own default colour. */
export function hexOf(sgr: string): string | undefined {
	const rgb = /[34]8;2;(\d+);(\d+);(\d+)/.exec(sgr);
	if (rgb) return hex(...rgb.slice(1, 4).map(Number));
	const n = Number(/[34]8;5;(\d+)/.exec(sgr)?.[1] ?? Number.NaN);
	if (n >= 232) return hex(8 + (n - 232) * 10, 8 + (n - 232) * 10, 8 + (n - 232) * 10);
	if (n >= 16) return hex(XTERM[Math.floor((n - 16) / 36)]!, XTERM[Math.floor((n - 16) / 6) % 6]!, XTERM[(n - 16) % 6]!);
	return undefined;
}

type ThemeLike = Pick<Theme, "appearance" | "getFgAnsi" | "getColorMode">;
/** Atlas's own violet on the theme's text, success, warning and error colours. ATLAS_THEME=mocha|latte takes Atlas's palette whole. */
export function paletteOf(theme: ThemeLike, env: Env = process.env): Palette {
	const wanted = (env.ATLAS_THEME ?? "").toLowerCase();
	if (/^(latte|light)$/.test(wanted)) return LATTE;
	if (/^(mocha|dark)$/.test(wanted)) return MOCHA;
	const base = theme.appearance === "light" ? LATTE : MOCHA;
	const from = (token: Parameters<Theme["getFgAnsi"]>[0], fallback: string) => {
		try {
			return hexOf(theme.getFgAnsi(token)) ?? fallback;
		} catch {
			return fallback;
		}
	};
	const text = from("text", base.text);
	const back = base.dark ? "#1b1b24" : "#ffffff";
	// Greys are steps of the theme's own text colour, so they stay readable on any theme.
	return { ...base, text, sub: mix(text, back, 0.3), faint: mix(text, back, 0.46), line: mix(text, back, 0.74), ok: from("success", base.ok), warn: from("warning", base.warn), bad: from("error", base.bad) };
}

export type Look = ReturnType<typeof allowed>;
export const lookOf = (env: Env = process.env): Look => allowed(env);

/** Pi takes the pointer in its full-screen mode, unless the person switched the mouse off. */
const pointer = (tui: TUI): boolean => tui.mode !== "regular" && (tui as unknown as { mouseEnabled?: boolean }).mouseEnabled !== false;
const HOVER_MS = 2500;

/** What the panels share for one session: what is open, folded, scrolled. */
export interface PanelState { folded: boolean; tab: Tab | undefined; scroll: number }

export interface PanelOptions {
	tui: TUI;
	theme: Theme;
	live: LiveSession;
	state: PanelState;
	look: Look;
	env: Env;
	/** Set for the board that has the keyboard: how it closes. */
	close?: () => void;
}

export class Panel implements Component {
	#lines: Line[] = [];
	#hover: string | null = null;
	#hoverTimer: ReturnType<typeof setTimeout> | undefined;
	#motion: ReturnType<typeof setInterval> | undefined;
	#palette: { key: string; p: Palette } | undefined;
	readonly #o: PanelOptions;

	constructor(options: PanelOptions) {
		this.#o = options;
	}

	#ui(): Ui {
		const { theme, look, env, tui } = this.#o;
		const key = `${theme.appearance}${theme.getFgAnsi("text")}${theme.getFgAnsi("success")}`;
		if (this.#palette?.key !== key) this.#palette = { key, p: paletteOf(theme, env) };
		return { p: this.#palette.p, ...look, mouse: pointer(tui), hover: this.#hover, tick: Date.now() };
	}
	render(width: number): string[] {
		try {
			const { tui, theme, live, state } = this.#o;
			const ui = this.#ui();
			const tall = tui.terminal.rows;
			const view = live.view(state.tab === "agents" || state.tab === "checks");
			this.#animate(live.moving);
			if (state.tab) {
				const drawn = board(view, { cols: width, rows: Math.max(8, Math.min(36, tall - 12)), tab: state.tab, scroll: state.scroll, close: true }, ui);
				state.scroll = drawn.scroll;
				this.#lines = drawn.lines;
			} else this.#lines = card(view, { cols: width, rows: cardRows(tall), folded: state.folded }, ui);
			const depth: Depth = theme.getColorMode() === "256color" ? "256" : "truecolor";
			return this.#lines.map((line) => paint(line, ui, depth));
		} catch {
			return []; // cosmetic only: a panel that fails is absent, never an error in Pi
		}
	}
	invalidate(): void {
		this.#palette = undefined;
	}
	/** Frames only while something moves; the clock of a still screen comes from the live data. */
	#animate(on: boolean): void {
		if (on && this.#o.look.motion) {
			this.#motion ??= setInterval(() => this.#o.tui.requestRender(), SPIN_MS);
			(this.#motion as { unref?(): void }).unref?.();
		} else if (this.#motion) {
			clearInterval(this.#motion);
			this.#motion = undefined;
		}
	}
	act(action: string): void {
		const { state, close } = this.#o;
		if (action === FOLD) state.folded = !state.folded;
		else if (action === "close") {
			state.tab = undefined;
			close?.();
		} else if (action === "scroll:down") state.scroll += 8;
		else {
			const tab = /^(?:open|tab):(.+)$/.exec(action)?.[1] as Tab | undefined;
			if (tab && TABS.includes(tab)) Object.assign(state, { tab, scroll: 0 });
		}
		this.#o.live.refresh();
	}
	handleMouse(event: TuiMouseEvent) {
		const action = actionAt(this.#lines[event.y], event.x, textWidth);
		if (event.type === "wheel") {
			if (!this.#o.state.tab) return undefined;
			this.#o.state.scroll = Math.max(0, this.#o.state.scroll + (event.wheelDelta ?? 0));
			return { handled: true, render: true };
		}
		if (event.type === "move") {
			clearTimeout(this.#hoverTimer);
			// Nothing says that the pointer left, so the highlight ends by itself.
			if (action) this.#hoverTimer = setTimeout(() => this.#setHover(null), HOVER_MS);
			return { handled: true, render: this.#setHover(action, true) };
		}
		if (!action || event.button !== "left") return undefined; // text selection stays Pi's
		if (event.type === "press") return { handled: true, render: this.#setHover(action, true) };
		if (event.type !== "click") return undefined;
		this.act(action);
		return { handled: true, render: true };
	}
	#setHover(action: string | null, quiet = false): boolean {
		if (this.#hover === action) return false;
		this.#hover = action;
		if (!quiet) this.#o.tui.requestRender();
		return true;
	}
	/** Keys of the board that `/atlas` opens: it holds the keyboard until it closes. */
	handleInput(data: string): void {
		const { state, tui, close } = this.#o;
		if (!close) return;
		const at = TABS.indexOf(state.tab ?? "overview");
		const go = (by: number) => Object.assign(state, { tab: TABS[(at + by + TABS.length) % TABS.length], scroll: 0 });
		if (data === "\x1b" || data === "q" || data === "\x03" || /^\x1b\[27(?:;1)?u$/.test(data)) this.act("close");
		else if (/^(?:\t|\x1b[[O]C|l)$/.test(data)) go(1);
		else if (/^(?:\x1b\[Z|\x1b[[O]D|h)$/.test(data)) go(-1);
		else if (/^(?:\x1b[[O]B|j)$/.test(data)) state.scroll += 1;
		else if (/^(?:\x1b[[O]A|k)$/.test(data)) state.scroll = Math.max(0, state.scroll - 1);
		else if (/^(?:\x1b\[6~| )$/.test(data)) state.scroll += 10;
		else if (data === "\x1b[5~") state.scroll = Math.max(0, state.scroll - 10);
		else return;
		tui.requestRender();
	}
	dispose(): void {
		clearInterval(this.#motion);
		clearTimeout(this.#hoverTimer);
		this.#motion = undefined;
	}
}

/** The card never takes more than a third of the screen, and at least its title line. */
export const cardRows = (rows: number): number => Math.max(1, Math.min(12, Math.floor(rows * 0.32)));

/** Lines for the transcript: `draw` lays them out for the width Pi gives, inside Pi's own padding. */
export class Lines implements Component {
	constructor(
		private readonly theme: Theme,
		private readonly draw: (cols: number, ui: Ui) => Line[],
		private readonly pad = 1,
	) {}
	render(width: number): string[] {
		const look = lookOf();
		const ui: Ui = { p: paletteOf(this.theme), ...look, motion: false, mouse: false, tick: 0 };
		const depth: Depth = this.theme.getColorMode() === "256color" ? "256" : "truecolor";
		const side = " ".repeat(this.pad);
		return this.draw(Math.max(8, width - 2 * this.pad), ui).map((line) => `${side}${paint(line, ui, depth)}`);
	}
	invalidate(): void {}
}

/** Pi counts the tokens of the whole branch for this figure, so it is read once a second at most. */
export function contextOf(ctx: ExtensionContext) {
	let at = 0;
	let last: { percent?: number; tokens?: number; window?: number } | undefined;
	return () => {
		if (Date.now() - at < 1000) return last;
		at = Date.now();
		const used = ctx.getContextUsage?.();
		last = used ? { percent: used.percent ?? undefined, tokens: used.tokens ?? undefined, window: used.contextWindow } : undefined;
		return last;
	};
}
