// What the owner chose for the statusline on Pi: rows of items, how each looks and what gives way when it is narrow.
// The file is <agent dir>/atlas-statusline.json. It may be edited by hand, so nothing in it is trusted when it is read.
import { copyFileSync, existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { replaceFile } from "./bratty.ts";
import { stripEscapes } from "./strip-escapes.ts";

export const ZONES = ["left", "center", "right"] as const;
export type Zone = (typeof ZONES)[number];
/** What an item does when its row is too narrow. */
export const NARROWS = ["shorten", "drop", "wrap", "keep"] as const;
export type Narrow = (typeof NARROWS)[number];
export const MOTIONS = ["none", "pulse", "shimmer", "rainbow", "blink", "spin"] as const;
export type Motion = (typeof MOTIONS)[number];
export const LOOKS = ["auto", "text", "chip", "button"] as const;
export const BARS = ["line", "lower", "block", "slant", "dots", "squares", "thin"] as const;
export const ICON_SETS = ["auto", "nerd", "emoji", "unicode", "ascii"] as const;
export const SPEEDS = ["slow", "normal", "fast"] as const;

export interface Item {
	/** An item of line.ts, or the id of one of the owner's own. */
	id: string;
	zone: Zone;
	narrow: Narrow;
	/** 9 gives way first, 0 last. */
	leave: number;
	hide?: boolean;
	/** Drawn only when nothing else on screen says the same. */
	spare?: boolean;
	/** "none", or a sign of the owner's; absent is the item's own icon. */
	icon?: string;
	/** A role of look.ts or #rrggbb. */
	ink?: string;
	fill?: string;
	look?: (typeof LOOKS)[number];
	bold?: boolean;
	/** The figure without its words. */
	terse?: boolean;
	/** With a bar, or without; absent is the item's own way. */
	bar?: boolean;
	motion?: Motion;
	/** Moves also while nothing runs. */
	always?: boolean;
	/** A fixed number of cells, so that items under each other line up. */
	width?: number;
	/** Where the words are in that width. */
	text?: Zone;
}
export interface LineRow {
	/** Cells between two items. */
	gap: number;
	/** Drawn between two items; "" for none. */
	sep: string;
	items: Item[];
}
export const KINDS = ["command", "prompt", "shell", "text", "output"] as const;
/** command, prompt and shell are buttons; text and output are words, output from a shell command. */
export interface Custom {
	id: string;
	kind: (typeof KINDS)[number];
	label: string;
	/** What a button runs, or the command whose first line is shown. */
	run: string;
	icon?: string;
	/** Seconds between two runs of an output. */
	every?: number;
}
export interface LineConfig {
	version: 1;
	/** The preset it started from. */
	preset: string;
	rows: LineRow[];
	custom: Custom[];
	icons: (typeof ICON_SETS)[number];
	bar: (typeof BARS)[number];
	/** Bars go from calm to alarming along their length. */
	heat: boolean;
	cells: number;
	motion: boolean;
	speed: (typeof SPEEDS)[number];
	margin: number;
	/** The rows after the first need a window of at least this size. */
	minWidth: number;
	minHeight: number;
	/** Shell commands the owner allowed. */
	trusted: string[];
}

export const MAX_ROWS = 6;
const MAX_ITEMS = 24;

// ---------- presets ----------
type Extra = Partial<Omit<Item, "id" | "zone" | "leave">>;
const item = (id: string, zone: Zone, leave: number, extra: Extra = {}): Item => ({ id, zone, leave, narrow: "drop", ...extra });
const line = (items: Item[], gap = 2, sep = ""): LineRow => ({ gap, sep, items });
const BASE: Omit<LineConfig, "preset" | "rows"> = { version: 1, custom: [], icons: "auto", bar: "line", heat: false, cells: 12, motion: true, speed: "normal", margin: 2, minWidth: 60, minHeight: 24, trusted: [] };
const bare = { icon: "none" } as const;
const spare = { spare: true, icon: "none" } as const;

const buttons = () => [item("optimize", "left", 0, { narrow: "keep" }), item("original", "left", 1), item("commands", "left", 3), item("home", "left", 4), item("panel", "left", 7), item("alert", "left", 0, { narrow: "keep" })];

export interface Preset {
	id: string;
	name: string;
	about: string;
	make(): Omit<LineConfig, "preset" | "version" | "custom" | "trusted">;
}
const preset = (id: string, name: string, about: string, make: () => Partial<LineConfig> & { rows: LineRow[] }): Preset => ({ id, name, about, make: () => ({ ...structuredClone(BASE), ...make() }) });

export const PRESETS: readonly Preset[] = [
	preset("atlas", "Atlas", "Buttons first, then the project, the meters and what each provider used", () => ({
		rows: [
			line([
				...buttons(),
				item("where", "left", 5, { ...spare, narrow: "shorten" }),
				item("notes", "left", 8, { ...spare, narrow: "shorten" }),
				item("context", "right", 2, { ...spare, narrow: "shorten" }),
				item("limit5h", "right", 7, spare),
				item("limit7d", "right", 7, spare),
				item("cost", "right", 3, { ...spare, terse: true }),
				item("model", "right", 1, { ...bare, narrow: "keep" }),
				item("effort", "right", 7, bare),
			]),
			line([
				item("project", "left", 1, { narrow: "shorten" }),
				item("branch", "left", 5, { narrow: "shorten" }),
				item("open", "left", 4, bare),
				item("cost", "left", 0, spare),
				item("tokens", "left", 2, spare),
				item("notes", "left", 8, { ...spare, narrow: "shorten" }),
			]),
			line([item("meters", "left", 0, { ...bare, narrow: "shorten" }), item("spend", "left", 5, { ...bare, narrow: "shorten" })], 2, "│"),
		],
	})),
	preset("classic", "Classic", "Your older statusline: project, time and model over two columns, the meters and what each provider used", () => ({
		icons: "emoji",
		bar: "lower",
		heat: true,
		cells: 9,
		rows: [
			line([item("project", "left", 1, { narrow: "shorten", ink: "info" }), item("open", "left", 4, { ink: "ok", terse: true }), item("model", "left", 2, { narrow: "shorten", ink: "accent" }), item("effort", "left", 6, { ...bare, terse: true }), item("alert", "left", 0, { narrow: "keep" })], 4),
			line([item("meters", "left", 0, { narrow: "shorten", terse: true }), item("spend", "left", 5, { narrow: "shorten", terse: true })], 2, "│"),
			line([item("optimize", "left", 0, { narrow: "keep" }), item("original", "left", 1), item("commands", "left", 3), item("home", "left", 4), item("panel", "left", 7), item("notes", "left", 8, { ...spare, narrow: "shorten" }), item("cost", "right", 1, spare)]),
		],
	})),
	preset("minimal", "Minimal", "One quiet row: where you are, the context and the model", () => ({
		rows: [line([item("optimize", "left", 5), item("original", "left", 6), item("project", "left", 3, { ...bare, narrow: "shorten" }), item("branch", "left", 4, { ...bare, narrow: "shorten" }), item("alert", "left", 0, { narrow: "keep" }), item("context", "right", 1, { ...bare, narrow: "shorten" }), item("cost", "right", 2, bare), item("model", "right", 0, { ...bare, narrow: "keep" })])],
	})),
	preset("pills", "Pills", "Every figure on its own colored pill", () => ({
		bar: "block",
		cells: 8,
		rows: [
			line([...buttons(), item("model", "right", 1, { look: "chip", ink: "accent", narrow: "shorten" }), item("effort", "right", 6, { look: "chip" })], 1),
			line(
				[
					item("project", "left", 1, { look: "chip", ink: "info", narrow: "shorten" }),
					item("branch", "left", 3, { look: "chip", ink: "ok", narrow: "shorten" }),
					item("changes", "left", 7, { look: "chip", ink: "warn" }),
					item("context", "right", 0, { look: "chip", narrow: "shorten" }),
					item("limit5h", "right", 4, { look: "chip" }),
					item("limit7d", "right", 5, { look: "chip" }),
					item("cost", "right", 2, { look: "chip", ink: "ok" }),
				],
				1,
			),
		],
	})),
	preset("columns", "Columns", "Fixed columns under each other, with a rule between them", () => ({
		cells: 8,
		rows: [
			line([item("project", "left", 1, { width: 22, narrow: "shorten" }), item("context", "left", 0, { width: 24, narrow: "shorten" }), item("model", "left", 2, { width: 22, narrow: "shorten" }), item("optimize", "right", 5), item("original", "right", 6), item("alert", "right", 0, { narrow: "keep" })], 2, "│"),
			line([item("branch", "left", 1, { width: 22, narrow: "shorten" }), item("limit5h", "left", 0, { width: 24, bar: true, terse: true, narrow: "shorten" }), item("effort", "left", 2, { width: 22, narrow: "shorten" }), item("commands", "right", 5), item("home", "right", 6)], 2, "│"),
			line([item("changes", "left", 1, { width: 22, narrow: "shorten" }), item("limit7d", "left", 0, { width: 24, bar: true, terse: true, narrow: "shorten" }), item("cost", "left", 2, { width: 22, narrow: "shorten" }), item("panel", "right", 6), item("settings", "right", 5)], 2, "│"),
		],
	})),
	preset("work", "Workbench", "The phase, the tasks, the clock and the speed of the answer, for long runs", () => ({
		rows: [
			line([...buttons(), item("model", "right", 1, { narrow: "keep" }), item("effort", "right", 7)]),
			line([item("phase", "left", 1, { motion: "shimmer", ink: "accent" }), item("tasks", "left", 2), item("run", "left", 3, { motion: "spin" }), item("tools", "left", 6), item("speed", "left", 5), item("notes", "right", 8, { ...spare, narrow: "shorten" })], 2, "·"),
			line([item("project", "left", 1, { narrow: "shorten" }), item("branch", "left", 4, { narrow: "shorten" }), item("changes", "left", 5), item("context", "right", 0, { narrow: "shorten" }), item("limit5h", "right", 6), item("limit7d", "right", 7), item("cost", "right", 2)], 2, "·"),
		],
	})),
	preset("everything", "Everything", "All there is, wrapping to more rows when it must", () => ({
		rows: [
			line([...buttons(), item("compact", "left", 6), item("new", "left", 6), item("sessions", "left", 6), item("settings", "left", 6)].map((i) => (i.leave ? { ...i, narrow: "wrap" as const } : i))),
			line(["project", "branch", "changes", "sync", "commit", "runtime", "host", "session", "model", "provider", "effort", "phase", "tasks", "run", "tools", "speed", "open", "clock", "notes"].map((id, i) => item(id, "left", Math.min(9, 1 + Math.floor(i / 2)), { narrow: "wrap" }))),
			line([item("meters", "left", 0, { narrow: "shorten" }), item("spend", "left", 5, { narrow: "shorten" })], 2, "│"),
		],
	})),
	preset("plain", "Plain ASCII", "No icons, no color needed: for a bare console or a screen reader", () => ({
		icons: "ascii",
		motion: false,
		rows: [line([item("optimize", "left", 4), item("original", "left", 5), item("project", "left", 3, { narrow: "shorten" }), item("branch", "left", 5, { narrow: "shorten" }), item("alert", "left", 0, { narrow: "keep" }), item("context", "right", 1, { narrow: "shorten" }), item("cost", "right", 2), item("model", "right", 0, { narrow: "keep" })], 2, "|")],
	})),
];

/** A preset as a config. What the owner made (own items, allowed commands) stays. */
export function fromPreset(id: string, keep?: Pick<LineConfig, "custom" | "trusted">): LineConfig {
	const found = PRESETS.find((p) => p.id === id) ?? PRESETS[0]!;
	return { version: 1, preset: found.id, ...found.make(), custom: structuredClone(keep?.custom ?? []), trusted: [...(keep?.trusted ?? [])] };
}

// ---------- reading ----------
export const isHex = (value: unknown): value is string => typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value);
export const INKS = ["text", "sub", "faint", "accent", "ok", "warn", "bad", "info"] as const;
export const FILLS = ["s1", "s2", "s3", ...INKS] as const;
const words = (value: unknown, most: number) => (typeof value === "string" ? [...stripEscapes(value).replace(/[\x00-\x1f\x7f-\x9f]+/g, " ")].slice(0, most).join("") : "");
const oneOf = <T extends string>(list: readonly T[], value: unknown, fallback: T): T => (list.includes(value as T) ? (value as T) : fallback);
const whole = (value: unknown, low: number, high: number, fallback: number) => (typeof value === "number" && Number.isFinite(value) ? Math.max(low, Math.min(high, Math.round(value))) : fallback);
const color = (list: readonly string[], value: unknown) => (isHex(value) || list.includes(value as string) ? (value as string) : undefined);

function readItem(raw: any): Item | undefined {
	const id = words(raw?.id, 40).trim();
	if (!id) return undefined;
	const out: Item = { id, zone: oneOf(ZONES, raw.zone, "left"), narrow: oneOf(NARROWS, raw.narrow, "drop"), leave: whole(raw.leave, 0, 9, 5) };
	for (const key of ["hide", "spare", "bold", "terse", "always"] as const) if (raw[key] === true) out[key] = true;
	if (typeof raw.bar === "boolean") out.bar = raw.bar;
	const icon = words(raw.icon, 4).trim();
	const ink = color(INKS, raw.ink);
	const fill = color(FILLS, raw.fill);
	if (icon) out.icon = icon;
	if (ink) out.ink = ink;
	if (fill) out.fill = fill;
	if (LOOKS.includes(raw.look) && raw.look !== "auto") out.look = raw.look;
	if (MOTIONS.includes(raw.motion) && raw.motion !== "none") out.motion = raw.motion;
	const width = whole(raw.width, 0, 80, 0);
	if (width) out.width = width;
	if (raw.text === "center" || raw.text === "right") out.text = raw.text;
	return out;
}
function readOwn(raw: any): Custom | undefined {
	const id = words(raw?.id, 40).trim();
	const label = words(raw?.label, 60).trim();
	const run = typeof raw?.run === "string" ? stripEscapes(raw.run).replace(/[\x00-\x08\x0b-\x1f\x7f]/g, "").slice(0, 4000).trim() : "";
	if (!/^my-/.test(id) || !KINDS.includes(raw?.kind) || (raw.kind === "text" ? !label : !run)) return undefined;
	const icon = words(raw.icon, 4).trim();
	return { id, kind: raw.kind, label: label || run.slice(0, 20), run, ...(icon ? { icon } : {}), ...(raw.kind === "output" ? { every: whole(raw.every, 5, 3600, 30) } : {}) };
}

/** A usable config from anything: what is missing or wrong gets the value of the preset it names. */
export function readLine(raw: any): LineConfig {
	const base = fromPreset(typeof raw?.preset === "string" ? raw.preset : "atlas");
	if (!raw || typeof raw !== "object" || !Array.isArray(raw.rows)) return base;
	const rows = raw.rows.slice(0, MAX_ROWS).map((r: any): LineRow => {
		const seen = new Set<string>();
		const items = (Array.isArray(r?.items) ? r.items : []).slice(0, MAX_ITEMS).flatMap((i: any) => {
			const found = readItem(i);
			if (!found || seen.has(found.id)) return [];
			seen.add(found.id);
			return [found];
		});
		return { gap: whole(r?.gap, 0, 8, 2), sep: words(r?.sep, 3).trim(), items };
	});
	const ids = new Set<string>();
	return {
		version: 1,
		preset: base.preset,
		rows: rows.length ? rows : base.rows,
		custom: (Array.isArray(raw.custom) ? raw.custom : []).slice(0, 40).flatMap((c: any) => {
			const found = readOwn(c);
			if (!found || ids.has(found.id)) return [];
			ids.add(found.id);
			return [found];
		}),
		icons: oneOf(ICON_SETS, raw.icons, base.icons),
		bar: oneOf(BARS, raw.bar, base.bar),
		heat: typeof raw.heat === "boolean" ? raw.heat : base.heat,
		cells: whole(raw.cells, 4, 40, base.cells),
		motion: typeof raw.motion === "boolean" ? raw.motion : base.motion,
		speed: oneOf(SPEEDS, raw.speed, base.speed),
		margin: whole(raw.margin, 0, 8, base.margin),
		minWidth: whole(raw.minWidth, 20, 240, base.minWidth),
		minHeight: whole(raw.minHeight, 10, 100, base.minHeight),
		trusted: (Array.isArray(raw.trusted) ? raw.trusted : []).filter((t: unknown): t is string => typeof t === "string").slice(0, 100),
	};
}

// ---------- the file ----------
export const agentDir = () => process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent");
export const lineFile = () => join(agentDir(), "atlas-statusline.json");

/** The saved config. `bad` when the file is there and cannot be read: it is then kept aside before the next save. */
export function loadLine(file = lineFile()): { config: LineConfig; bad?: string } {
	let text: string;
	try {
		text = readFileSync(file, "utf8");
	} catch (error) {
		if ((error as NodeJS.ErrnoException).code === "ENOENT") return { config: fromPreset("atlas") };
		return { config: fromPreset("atlas"), bad: `${file} could not be read` };
	}
	try {
		return { config: readLine(JSON.parse(text)) };
	} catch {
		return { config: fromPreset("atlas"), bad: `${file} is not valid JSON, so the Atlas layout is shown` };
	}
}
/** Whole or not at all: another Pi may read it now. */
export function saveLine(config: LineConfig, file = lineFile()): void {
	if (existsSync(file) && loadLine(file).bad) copyFileSync(file, `${file}.unreadable`);
	replaceFile(file, `${JSON.stringify(config, null, "\t")}\n`);
}

// ---------- the one in use ----------
let now: LineConfig | undefined;
const listeners = new Set<() => void>();
export const lineNow = (): LineConfig => (now ??= loadLine().config);
/** Shown at once, saved only by saveLine: the settings screen previews with it. Undefined reads the file again. */
export function useLine(config: LineConfig | undefined) {
	now = config;
	for (const listener of listeners) listener();
}
/** Returns the function that stops listening. */
export function onLine(listener: () => void): () => void {
	listeners.add(listener);
	return () => void listeners.delete(listener);
}
