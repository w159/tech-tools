// What the Atlas screens on Pi share: one palette, one row builder with click targets, one board of live facts.
// It imports nothing from Pi, so it loads in bun tests; callers pass pi-tui's visibleWidth in.
import { readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { isDark } from "./header.ts";

// ---------- palette ----------
const DARK = { pink: "#FF94B1", cyan: "#7FDBFF", green: "#8CE99A", yellow: "#FFD866", orange: "#FFB86C", red: "#FF6B81", purple: "#C4A1FF", blue: "#82AAFF", text: "#ECEFF4", soft: "#C4CBD7", dim: "#94A0B4", line: "#5B677D", fill: "#3B4252" };
const LIGHT: typeof DARK = { pink: "#C2185B", cyan: "#0A6E8F", green: "#2B7A1E", yellow: "#8A6100", orange: "#B34E00", red: "#C4122F", purple: "#7527D9", blue: "#2F4FD0", text: "#24283B", soft: "#4C4F69", dim: "#5C5F77", line: "#9CA0B0", fill: "#DCE0E8" };
export type Ink = keyof typeof DARK;
const palette = () => (isDark() ? DARK : LIGHT);
/** The hex of an ink in the theme now in use. */
export const hexOf = (ink: Ink): string => palette()[ink];

const channels = (hex: string) => [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16)).join(";");
/** `color` is an ink name or a #rrggbb hex. */
const codeOf = (layer: 38 | 48, color: Ink | string) => `\x1b[${layer};2;${channels(color.startsWith("#") ? color : hexOf(color as Ink))}m`;

export interface Look {
	ink?: Ink | string;
	fill?: Ink | string;
	bold?: boolean;
	strike?: boolean;
}
export function paint(text: string, look: Look = {}): string {
	if (!text) return "";
	return `${look.fill ? codeOf(48, look.fill) : ""}${look.ink ? codeOf(38, look.ink) : ""}${look.bold ? "\x1b[1m" : ""}${look.strike ? "\x1b[9m" : ""}${text}\x1b[0m`;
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
export interface Segment extends Look {
	text: string;
	/** Runs when the segment is clicked. */
	act?: () => void;
	/** When the row is too wide, the segment with the highest number goes first. 0 (default) stays longest. */
	drop?: number;
}
export interface Row {
	line: string;
	/** Clicks the segment under a 0-based column; false when nothing is there. */
	click(x: number): boolean;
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
	return {
		line: kept.map((s) => paint(s.text, s)).join(""),
		click(at) {
			const hit = targets.find((t) => at >= t.from && at < t.to);
			hit?.act();
			return !!hit;
		},
	};
}
/** A button: dark text on a bright fill. */
export const pill = (text: string, ink: Ink | string, act?: () => void, drop?: number): Segment => ({ text: ` ${text} `, ink: isDark() ? "#1E222A" : "#FFFFFF", fill: ink, bold: true, act, drop });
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
