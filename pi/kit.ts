// What the Atlas screens on Pi share: one palette, one row builder with click targets, one board of live facts.
// It imports nothing from Pi, so it loads in bun tests; callers pass pi-tui's visibleWidth in.
import { readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { can, mix, RESET, sgr, signs, type Tokens, type Tone, tokens } from "./look.ts";

// ---------- inks ----------
/** The names screens and the owner's own buttons use, and the role each has now (look.ts). */
const ROLE = { pink: "accent", cyan: "accent", purple: "accent", green: "ok", yellow: "warn", orange: "warn", red: "bad", blue: "info", text: "text", soft: "sub", dim: "faint", line: "line", fill: "s3" } as const satisfies Record<string, Tone>;
export type Ink = keyof typeof ROLE;
/** The hex of an ink in the theme now in use. */
export const hexOf = (ink: Ink): string => tokens()[ROLE[ink]];
/** `color` is an ink, a role of look.ts or a #rrggbb hex. */
type Color = Ink | Tone | (string & {});
const toHex = (color: Color): string => (color.startsWith("#") ? color : color in ROLE ? hexOf(color as Ink) : tokens()[color as Tone]);

export interface Look {
	ink?: Color;
	fill?: Color;
	bold?: boolean;
	strike?: boolean;
	underline?: boolean;
}
export function paint(words: string, look: Look = {}): string {
	if (!words) return "";
	const text = signs(words);
	const on = `${look.fill ? sgr(48, toHex(look.fill)) : ""}${look.ink ? sgr(38, toHex(look.ink)) : ""}${look.bold ? "\x1b[1m" : ""}${look.strike ? "\x1b[9m" : ""}${look.underline ? "\x1b[4m" : ""}`;
	return on ? `${on}${text}${RESET}` : text;
}

// ---------- the Bratty workspace color ----------
const ACCENTS = ["#8FBCBB", "#D08770", "#B48EAD", "#A3BE8C", "#D27580", "#81A1C1", "#EBCB8B", "#D8DEE9"]; // BrattyTokens workspaceAccents
const LAYOUT = join(homedir(), "Library/Application Support/bratty/layout.json");
let workspace: { mtime: number; hex?: string } = { mtime: -1 };
/** The color of the Bratty workspace this pane is in; undefined outside Bratty. */
export function workspaceHex(): string | undefined {
	const id = process.env.BRATTY_WORKSPACE_ID;
	if (!id) return undefined;
	try {
		const mtime = statSync(LAYOUT).mtimeMs;
		if (mtime !== workspace.mtime) {
			const found = (JSON.parse(readFileSync(LAYOUT, "utf8")).workspaces ?? []).find((w: any) => w?.id === id);
			const custom = /^#?([0-9a-f]{6})$/i.exec(found?.customColor ?? "")?.[1];
			workspace = { mtime, hex: custom ? `#${custom}` : found && ACCENTS[(Number(found.accent) || 0) % ACCENTS.length] };
		}
	} catch {
		workspace = { mtime: -1 };
	}
	return workspace.hex;
}

// ---------- rows with click targets ----------
/** main: the one button that matters most. plain: any other. ghost: words that turn into a button under the pointer. */
export type Button = "main" | "plain" | "ghost" | "ok" | "warn" | "bad";
export interface Segment extends Look {
	text: string;
	/** Runs when the segment is clicked. */
	act?: () => void;
	/** When the row is too wide, the segment with the highest number goes first. 0 (default) stays longest. */
	drop?: number;
	/** Part of a row of a list: the pointer lights the row, not the words. */
	listed?: boolean;
	/** Drawn as a button; `text` holds the cell of room on both sides. */
	button?: Button;
	/** The color a button is tinted in, in place of its kind's; worked out when it is drawn, so a new theme reaches it. */
	tint?: "ok" | "warn" | "bad" | ((t: Tokens) => string);
	/** Filled with its tint, not mixed from it. */
	solid?: boolean;
}
export interface Row {
	/** The row at rest. */
	line: string;
	/** The row with what is under the pointer's column lit. */
	draw(pointer?: number): string;
	/** Clicks the segment under a 0-based column; false when nothing is there. */
	click(x: number): boolean;
	/** True where a click would do something. */
	hot(x: number): boolean;
}

function drawButton(s: Segment, hot: boolean): string {
	const t = tokens();
	const { color, glyphs } = can();
	const label = s.text.slice(1, -1);
	if (!color) return signs(s.button === "ghost" ? s.text : `[${label}]`);
	const kind = s.button!;
	const tone = s.tint ? (typeof s.tint === "string" ? t[s.tint] : s.tint(t)) : kind === "ok" || kind === "warn" || kind === "bad" ? t[kind] : s.ink?.startsWith("#") ? s.ink : undefined;
	const [fill, ink] =
		kind === "main" ? [hot ? mix(t.accent, t.text, 0.25) : t.accent, t.on]
		: tone && s.solid ? [hot ? mix(tone, t.text, 0.25) : tone, t.on]
		: tone ? [mix(t.bg, tone, hot ? 0.36 : 0.22), mix(tone, t.text, hot ? 0.5 : 0.15)]
		: [hot ? t.s3 : kind === "ghost" ? "" : t.s2, kind === "ghost" && !hot ? (s.ink ? toHex(s.ink) : t.sub) : t.text];
	const look = { ink, bold: s.bold ?? kind === "main", ...(fill ? { fill } : {}) };
	// round ends are drawn in the button's color on whatever surface is behind it
	return glyphs && fill ? `${paint("\ue0b6", { ink: fill })}${paint(label, look)}${paint("\ue0b4", { ink: fill })}` : paint(s.text, look);
}

/** Lays segments side by side. One that does not fit is left out whole, so a row never ends in half a button. */
export function row(segments: readonly Segment[], width: number, visibleWidth: (text: string) => number): Row {
	const kept = segments.filter((s) => s.text);
	const total = () => kept.reduce((sum, s) => sum + visibleWidth(s.text), 0);
	while (kept.length && total() > width) {
		const worst = Math.max(...kept.map((s) => s.drop ?? 0));
		kept.splice(kept.findLastIndex((s) => (s.drop ?? 0) === worst), 1);
	}
	const targets: { from: number; to: number; act: () => void }[] = [];
	let x = 0;
	for (const s of kept) {
		const end = x + visibleWidth(s.text);
		if (s.act) targets.push({ from: x, to: end, act: s.act });
		x = end;
	}
	const under = (at: number) => targets.find((t) => at >= t.from && at < t.to);
	const draw = (pointer?: number) => {
		const lit = pointer === undefined ? undefined : under(pointer)?.act;
		return kept
			.map((s) => {
				const hot = !!lit && s.act === lit;
				if (s.button) return drawButton(s, hot);
				if (hot && s.listed) return paint(s.text, { ...s, fill: s.fill === "s2" ? "s3" : "s2" });
				return paint(s.text, hot && !s.fill && s.text.trim() ? { ...s, ink: "text", underline: true } : s);
			})
			.join("");
	};
	return {
		get line() {
			return draw();
		},
		draw,
		click(at) {
			const hit = under(at);
			hit?.act();
			return !!hit;
		},
		hot: (at) => !!under(at),
	};
}
/** Rows as text, with what is under the pointer lit. */
export const lit = (rows: readonly Row[], at?: { x: number; y: number }): string[] => rows.map((r, y) => r.draw(at?.y === y ? at.x : undefined));

const BUTTON: Partial<Record<string, Button>> = { pink: "main", cyan: "main", purple: "main", accent: "main", green: "ok", yellow: "warn", orange: "warn", red: "bad" };
export const button = (text: string, kind: Button = "plain", act?: () => void, drop?: number): Segment => ({ text: ` ${text} `, button: kind, ...(act ? { act } : {}), ...(drop === undefined ? {} : { drop }) });
/** A button whose weight follows from an ink. */
export const pill = (text: string, ink: Ink | string, act?: () => void, drop?: number): Segment => ({ ...button(text, BUTTON[ink] ?? "plain", act, drop), ...(ink.startsWith("#") ? { ink } : {}) });
export const space = (cells = 1): Segment => ({ text: " ".repeat(cells) });

// ---------- the board ----------
export interface Proof {
	/** clean: nothing edited. unproven: edited, no check since. proven: a check passed after the last edit. failed: the last check failed. */
	state: "clean" | "unproven" | "proven" | "failed";
	files: string[];
	/** The last check command that ran after an edit. */
	check: string;
}
export interface Ask {
	id: number;
	text: string;
	at: number;
	done: boolean;
}
export interface Board {
	proof: Proof;
	/** What the owner asked for in this session, oldest first. */
	asks: Ask[];
	/** Why the last git push failed, and what fixes it; undefined after one that worked. */
	push?: { cause: string; fix: string };
	/** The agent is running. */
	busy: boolean;
	/** What the footer says about the rules Atlas learned; `news` when a trial just ended or the owner has to look. */
	learned?: { text: string; ink: Ink; news: boolean };
}
const empty = (): Board => ({ proof: { state: "clean", files: [], check: "" }, asks: [], push: undefined, busy: false, learned: undefined });
let now = empty();
const listeners = new Set<() => void>();
export const board = (): Readonly<Board> => now;
export function setBoard(patch: Partial<Board>) {
	now = { ...now, ...patch };
	for (const listener of listeners) {
		try {
			listener();
		} catch {
			// a screen that is gone must not stop the others
		}
	}
}
export const resetBoard = () => setBoard(empty());
/** Returns the function that stops listening. */
export function onBoard(listener: () => void): () => void {
	listeners.add(listener);
	return () => void listeners.delete(listener);
}

// ---------- the prompt ----------
// Only the editor can run a line the way Enter does, built-in slash commands included, so prompt.ts lends its submit.
let submitter: ((line: string) => void) | undefined;
export const lendSubmit = (submit: ((line: string) => void) | undefined) => void (submitter = submit);
/** Runs a line as if the owner had typed it and pressed Enter. False when no prompt is on screen. */
export function submitLine(line: string): boolean {
	submitter?.(line);
	return !!submitter;
}
