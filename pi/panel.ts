// The Atlas card and board as Pi components. They draw what plugins/atlas/mod/ui lays out, in the colours of the Pi
// theme in use, and turn clicks into the actions those layouts name. No import of pi-tui at run time: a component is
// any object with render(), and Pi hands over the TUI and the theme.
import type { ExtensionContext, Theme } from "@earendil-works/pi-coding-agent";
import type { Component, TUI, TuiMouseEvent } from "@earendil-works/pi-tui";
import { type Depth, paint, toneHex } from "../plugins/atlas/mod/ui/ansi.ts";
import type { Line, Palette, Ui } from "../plugins/atlas/mod/ui/line.ts";
import { allowed } from "../plugins/atlas/mod/ui/marks.ts";
import type { LiveSession } from "../plugins/atlas/omp/live.ts";
import { can, tokens } from "./look.ts";
import { LivePanel, type PanelState, themed } from "../plugins/atlas/omp/live-panel.ts";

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
export const paletteOf = (theme: ThemeLike, env: Env = process.env): Palette => {
	const base = themed(theme.appearance !== "light", (token) => hexOf(theme.getFgAnsi(token)), env);
	const { text, sub, faint, line, accent, ok, warn, bad, info, s2, s3, on } = tokens();
	// the shared board in the colors of every other Atlas screen on Pi
	return env.ATLAS_THEME ? base : { ...base, text, sub, faint, line, accent, accent2: accent, ok, warn, bad, info, chip: s2, hover: s3, ink: on };
};

export type Look = ReturnType<typeof allowed>;
export const lookOf = (env: Env = process.env): Look => allowed(env);

/** Pi takes the pointer in its full-screen mode, unless the person switched the mouse off. */
const pointer = (tui: TUI): boolean => tui.mode !== "regular" && (tui as unknown as { mouseEnabled?: boolean }).mouseEnabled !== false;

export interface PanelOptions {
	tui: TUI;
	theme: Theme;
	live: LiveSession;
	state: PanelState;
	look: Look;
	env: Env;
	/** Set for the board that has the keyboard: how it closes. */
	close?: () => void;
	/** Pause, resume or stop the loop. */
	loop?: (verb: string) => void;
	/** The height it may take; the terminal's when not said. */
	rows?: () => number;
}

/** The shared board's chips with the round ends of Pi's other buttons, in the cells of room they already have. */
function rounded(line: Line, ui: Ui): Line {
	if (!can().glyphs || !ui.color) return line;
	return line.flatMap((r): Line => {
		if (!r.bg || !/^ .+ $/.test(r.t)) return [r];
		const end = { hex: toneHex(ui.p, r.bg), ...(r.act ? { act: r.act } : {}) };
		return [{ t: "\ue0b6", ...end }, { ...r, t: r.t.slice(1, -1) }, { t: "\ue0b4", ...end }];
	});
}

export class Panel implements Component {
	#palette: { key: string; p: Palette } | undefined;
	readonly #o: PanelOptions;
	readonly #panel: LivePanel;

	constructor(options: PanelOptions) {
		this.#o = options;
		this.#panel = new LivePanel({ live: options.live, state: options.state, repaint: () => options.tui.requestRender(), ...(options.close ? { close: options.close } : {}), ...(options.loop ? { loop: options.loop } : {}), ...(options.rows ? { inside: true } : {}) });
	}

	#ui(): Ui {
		const { theme, look, env, tui } = this.#o;
		const key = `${theme.appearance}${theme.getFgAnsi("text")}${theme.getFgAnsi("success")}`;
		if (this.#palette?.key !== key) this.#palette = { key, p: paletteOf(theme, env) };
		return { p: this.#palette.p, ...look, mouse: pointer(tui), hover: this.#panel.hover, tick: Date.now() };
	}
	render(width: number): string[] {
		try {
			const ui = this.#ui();
			const depth: Depth = this.#o.theme.getColorMode() === "256color" ? "256" : "truecolor";
			return this.#panel.draw(width, this.#o.rows?.() ?? this.#o.tui.terminal.rows, ui).map((line) => paint(rounded(line, ui), ui, depth));
		} catch {
			return []; // cosmetic only: a panel that fails is absent, never an error in Pi
		}
	}
	invalidate(): void {
		this.#palette = undefined;
	}
	handleMouse(event: TuiMouseEvent) {
		const panel = this.#panel;
		if (event.type === "wheel") return panel.wheel(event.wheelDelta ?? 0) ? { handled: true, render: true } : undefined;
		const action = panel.at(event.y, event.x);
		if (event.type === "move") return { handled: true, render: panel.point(action), hot: !!action };
		if (!action || event.button !== "left") return undefined; // text selection stays Pi's
		if (event.type === "press") return { handled: true, render: panel.point(action) };
		if (event.type !== "click") return undefined;
		panel.act(action);
		return { handled: true, render: true };
	}
	handleInput(data: string): void {
		if (this.#panel.key(data)) this.#o.tui.requestRender();
	}
	dispose(): void {
		this.#panel.dispose();
	}
}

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
