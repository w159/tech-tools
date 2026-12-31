// One list of themes for the terminal and for Pi. The themes are Ghostty theme files: those Bratty ships and the owner's
// own. A picked one goes into Bratty's config, and Pi gets a theme made from the same colors.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync } from "node:fs";
import { basename, dirname, isAbsolute, join } from "node:path";
import { brattyFile, configHome, fileStep, inBratty, readBratty, replaceFile, saveBratty, valuesOf } from "./bratty.ts";
import { agentDir } from "./line-config.ts";
import { contrast, mix } from "./look.ts";

type Env = Record<string, string | undefined>;
export interface TermTheme {
	name: string;
	file: string;
	/** From the owner's own folder. */
	own: boolean;
	dark: boolean;
	bg: string;
	fg: string;
	cursor: string;
	selection: string;
	selected: string;
	palette: string[];
}

const SHIPPED = "/Applications/Bratty.app/Contents/Resources/ghostty/themes";
export const themeDirs = (env: Env = process.env): { dir: string; own: boolean }[] => [
	{ dir: join(configHome(env), "ghostty", "themes"), own: true },
	{ dir: inBratty(env) && env.GHOSTTY_RESOURCES_DIR ? join(env.GHOSTTY_RESOURCES_DIR, "themes") : SHIPPED, own: false },
];

const HEX = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i;
const hexFrom = (value: string | undefined): string | undefined => {
	const m = HEX.exec((value ?? "").replace(/^"|"$/g, ""));
	if (!m) return undefined;
	return `#${(m[1]!.length === 3 ? [...m[1]!].map((c) => c + c).join("") : m[1]!).toLowerCase()}`;
};
/** The colors of a theme file; undefined when it lacks a background, a foreground or one of the first eight colors. */
export function parseTheme(text: string, name: string, file: string, own = false): TermTheme | undefined {
	const one = new Map<string, string>();
	const palette: string[] = [];
	for (const line of text.split(/\r?\n/)) {
		const m = /^\s*([a-z-]+)\s*=\s*(.+?)\s*$/.exec(line);
		if (!m) continue;
		if (m[1] !== "palette") one.set(m[1]!, m[2]!);
		else {
			const [index, color] = m[2]!.split("=").map((s) => s.trim());
			const hex = hexFrom(color);
			if (hex && /^\d+$/.test(index!) && Number(index) < 16) palette[Number(index)] = hex;
		}
	}
	const bg = hexFrom(one.get("background"));
	const fg = hexFrom(one.get("foreground"));
	if (!bg || !fg || Array.from({ length: 8 }).some((_, i) => !palette[i])) return undefined;
	for (let i = 8; i < 16; i++) palette[i] ??= palette[i - 8]!;
	const dark = contrast(bg, "#ffffff") > contrast(bg, "#000000");
	return { name, file, own, dark, bg, fg, cursor: hexFrom(one.get("cursor-color")) ?? fg, selection: hexFrom(one.get("selection-background")) ?? mix(bg, fg, 0.25), selected: hexFrom(one.get("selection-foreground")) ?? fg, palette };
}
const load = (file: string, own: boolean) => {
	try {
		return parseTheme(readFileSync(file, "utf8"), basename(file), file, own);
	} catch {
		return undefined;
	}
};
/** The owner's own first, then the shipped ones; a name that is in both is the owner's, as in Ghostty. */
export function listThemes(env: Env = process.env): TermTheme[] {
	const seen = new Set<string>();
	return themeDirs(env).flatMap(({ dir, own }) => {
		let names: string[] = [];
		try {
			names = readdirSync(dir).filter((n) => !n.startsWith("."));
		} catch {
			// no such folder
		}
		return names
			.sort((a, b) => a.localeCompare(b, "en", { sensitivity: "base" }))
			.flatMap((name) => {
				const theme = seen.has(name) ? undefined : load(join(dir, name), own);
				if (theme) seen.add(name);
				return theme ?? [];
			});
	});
}

// ---------- Bratty's `theme` value ----------
export type Slot = "light" | "dark";
export type Pair = Record<Slot, string | undefined>;
export function readPair(value: string | undefined): Pair {
	const pair: Pair = { light: undefined, dark: undefined };
	if (!value) return pair;
	const parts = value.split(",").map((p) => /^\s*(light|dark)\s*:\s*(.+?)\s*$/.exec(p));
	if (parts.every(Boolean)) for (const p of parts) pair[p![1] as Slot] = p![2]!;
	else pair.light = pair.dark = value.trim();
	return pair;
}
export const writePair = (pair: Pair): string => {
	const light = pair.light ?? pair.dark;
	const dark = pair.dark ?? light;
	return light === dark ? light! : `light:${light},dark:${dark}`;
};
/** The theme a value stands for: a name, or a path to a file. */
export const themeNamed = (themes: readonly TermTheme[], value: string | undefined): TermTheme | undefined =>
	value ? (themes.find((t) => t.file === value || t.name === value) ?? (isAbsolute(value) ? load(value, true) : undefined)) : undefined;
/** What the config calls it: a file of the owner's by name too, since Ghostty looks there first. A path was the owner's way to say it and stays theirs. */
const valueOf = (theme: TermTheme, before: string | undefined, env: Env) => (before === theme.file || !themeDirs(env).some(({ dir }) => dirname(theme.file) === dir) ? theme.file : theme.name);

/** Which of the two macOS shows now. */
export function slotNow(fallback: Slot): Slot {
	if (process.platform !== "darwin") return fallback;
	try {
		return /dark/i.test(execFileSync("/usr/bin/defaults", ["read", "-g", "AppleInterfaceStyle"], { encoding: "utf8", timeout: 2000, stdio: ["ignore", "pipe", "ignore"] })) ? "dark" : "light";
	} catch (error) {
		return (error as any).status === 1 ? "light" : fallback; // the key exists only in dark mode
	}
}

// ---------- Pi's theme ----------
export const piName = (theme: TermTheme) => `atlas-${theme.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "theme"}`;
/** A color moved toward the text until it can be read on `bg`. */
const readable = (color: string, bg: string, fg: string, least = 4.5): string => {
	for (let share = 0; share < 1; share += 0.1) {
		const next = share ? mix(color, fg, share) : color;
		if (contrast(next, bg) >= least) return next;
	}
	return contrast(fg, bg) >= least ? fg : contrast(bg, "#ffffff") > contrast(bg, "#000000") ? "#ffffff" : "#000000";
};
const spread = (hex: string) => {
	const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
	return Math.max(...c) - Math.min(...c);
};
export function piTheme(t: TermTheme): Record<string, unknown> {
	const on = (color: string, least?: number) => readable(color, t.bg, t.fg, least);
	const tint = (color: string, share = 0.16) => mix(t.bg, color, share);
	const [red, green, yellow, blue, violet, cyan] = [1, 2, 3, 4, 5, 6].map((i) => on(t.palette[i]!)) as [string, string, string, string, string, string];
	const text = on(t.fg);
	const muted = on(mix(t.bg, t.fg, 0.68));
	const dim = on(mix(t.bg, t.fg, 0.5), 3.2);
	const line = mix(t.bg, t.fg, 0.28);
	const orange = on(mix(t.palette[1]!, t.palette[3]!, 0.5));
	// a cursor with a hue of its own is the color the theme leads with
	const accent = spread(t.cursor) > 60 ? on(t.cursor) : spread(violet) > 30 ? violet : blue;
	return {
		$schema: "https://pi.dev/schemas/theme.schema.json",
		name: piName(t),
		appearance: t.dark ? "dark" : "light",
		vars: { text, muted, dim, line, accent, red, green, yellow, blue, violet, cyan, orange },
		colors: {
			accent: "accent", border: "line", borderAccent: "accent", borderMuted: "line", success: "green", error: "red", warning: "yellow",
			muted: "muted", dim: "dim", text: "text", thinkingText: "muted",
			selectedBg: tint(blue, 0.22), scrollbarTrack: tint(t.fg, 0.12), scrollbarThumb: "dim", searchMatchBg: tint(yellow, 0.28), searchMatchText: "text",
			userMessageBg: tint(blue), userMessageText: "text", customMessageBg: tint(accent), customMessageText: "text", customMessageLabel: "accent",
			toolPendingBg: tint(t.fg, 0.07), toolSuccessBg: tint(green, 0.12), toolErrorBg: tint(red, 0.14), toolTitle: "text", toolOutput: "muted",
			mdHeading: "yellow", mdLink: "blue", mdLinkUrl: "muted", mdCode: "cyan", mdCodeBlock: "text", mdCodeBlockBorder: "line", mdQuote: "muted", mdQuoteBorder: "line", mdHr: "line", mdListBullet: "accent",
			toolDiffAdded: "green", toolDiffRemoved: "red", toolDiffContext: "muted",
			syntaxComment: "dim", syntaxKeyword: "violet", syntaxFunction: "blue", syntaxVariable: "text", syntaxString: "green", syntaxNumber: "orange", syntaxType: "yellow", syntaxOperator: "cyan", syntaxPunctuation: "muted",
			thinkingOff: "line", thinkingMinimal: "dim", thinkingLow: "blue", thinkingMedium: "cyan", thinkingHigh: "violet", thinkingXhigh: "orange", thinkingMax: "red", bashMode: "green",
		},
		export: { pageBg: t.bg, cardBg: tint(t.fg, 0.06), infoBg: tint(yellow) },
	};
}
const piFile = (name: string) => join(agentDir(), "themes", `${name}.json`);

// ---------- Pi's settings file ----------
export const piSettingsFile = () => join(agentDir(), "settings.json");
export function readPiSettings(file = piSettingsFile()): Record<string, any> {
	if (!existsSync(file)) return {};
	let all: any;
	try {
		all = JSON.parse(readFileSync(file, "utf8"));
	} catch {} // said below
	if (!all || typeof all !== "object" || Array.isArray(all)) throw new Error(`${file} is not valid JSON settings, so it was left alone`);
	return all;
}
/** Changes these keys and no other, under the lock Pi itself takes. */
export function savePiSettings(changes: Record<string, unknown>, file = piSettingsFile()) {
	const lock = `${file}.lock`;
	mkdirSync(dirname(file), { recursive: true });
	for (let tries = 0; ; tries++) {
		try {
			mkdirSync(lock);
			break;
		} catch (error) {
			if ((error as NodeJS.ErrnoException).code !== "EEXIST") throw error;
			if (Date.now() - (statSync(lock, { throwIfNoEntry: false })?.mtimeMs ?? Date.now()) > 10_000) rmSync(lock, { recursive: true, force: true }); // left by a Pi that died
			else if (tries >= 20) throw new Error("Pi is saving its settings now. Try again.");
			else Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 25);
		}
	}
	try {
		const all = readPiSettings(file);
		for (const [key, value] of Object.entries(changes)) {
			if (value === undefined) delete all[key];
			else all[key] = value;
		}
		replaceFile(file, JSON.stringify(all, null, 2));
	} finally {
		rmSync(lock, { recursive: true, force: true });
	}
}

// ---------- applying ----------
/** The background of the theme applied in this session: the terminal is not asked again until Pi restarts. */
let painted: { name: string; bg: string } | undefined;
export const paintedBg = (name: string | undefined) => (painted && painted.name === name ? painted.bg : undefined);

export interface Applied {
	pair: Pair;
	/** The theme now on screen. */
	shown?: TermTheme;
	backup?: string;
	/** Bratty's config was changed; false when there is no Bratty here. */
	bratty: boolean;
	live: boolean;
}
type Ui = { getTheme(name: string): any; setTheme(theme: any): { success: boolean; error?: string } };
/** Puts `theme` in these slots, in Bratty's config and in Pi. The other slot gets a Pi theme too, so the two never part. */
export function applyTheme(theme: TermTheme, slots: readonly Slot[], ui: Ui, now: Slot, env: Env = process.env, themes = listThemes(env)): Applied {
	const file = brattyFile(env);
	const before = readPair(readBratty(env, file).get("theme")?.value);
	const pair: Pair = { ...before };
	for (const slot of slots) pair[slot] = valueOf(theme, before[slot], env);
	const other = readPiPair();
	const picked = (slot: Slot) => (slots.includes(slot) ? theme : themeNamed(themes, pair[slot]));
	remember(env);
	const names = (["light", "dark"] as const).map((slot) => {
		const t = picked(slot);
		if (!t) return pair[slot] === undefined ? piName(theme) : (other[slot] ?? slot);
		replaceFile(piFile(piName(t)), `${JSON.stringify(piTheme(t), null, "\t")}\n`);
		return piName(t);
	});
	savePiSettings({ theme: names[0] === names[1] ? names[0] : names.join("/") });
	const bratty = inBratty(env) || existsSync(dirname(file));
	const { backup } = bratty ? saveBratty({ theme: writePair(pair) }, file) : { backup: undefined };
	const shown = picked(now) ?? (pair[now] === undefined ? theme : undefined);
	let live = false;
	if (shown) {
		// the object, not its name: Pi would save a name over the pair
		const made = ui.getTheme(piName(shown));
		painted = { name: piName(shown), bg: shown.bg };
		live = !!made && ui.setTheme(made).success;
	}
	return { pair, shown, backup, bratty, live };
}
/** What the owner had before the first theme picked here, kept so that it can be put back. */
const beforeFile = () => join(agentDir(), "atlas-theme-before.json");
export const hadBefore = () => existsSync(beforeFile());
function remember(env: Env) {
	if (hadBefore()) return;
	replaceFile(beforeFile(), `${JSON.stringify({ pi: readPiSettings().theme ?? null, bratty: valuesOf(existsSync(brattyFile(env)) ? readFileSync(brattyFile(env), "utf8") : "", "theme").at(-1) ?? null })}\n`);
}
/** Puts both back as they were. False when Pi shows its old theme only after a restart. */
export function putBack(ui: Ui, now: Slot, env: Env = process.env): boolean {
	const had = JSON.parse(readFileSync(beforeFile(), "utf8"));
	const name = typeof had.pi === "string" ? had.pi : undefined;
	savePiSettings({ theme: name });
	if (existsSync(brattyFile(env))) saveBratty({ theme: typeof had.bratty === "string" ? had.bratty : undefined }, brattyFile(env));
	rmSync(beforeFile());
	painted = undefined;
	return showPi(name, ui, now);
}
/** Shows the Pi theme a setting names, one name or a light/dark pair. False when it cannot be done now. */
function showPi(name: string | undefined, ui: Ui, now: Slot): boolean {
	const [light, dark] = (name ?? "system").split("/"); // Pi's own name for its theme when none is set
	const old = ui.getTheme((now === "dark" ? dark : light) ?? light!);
	return !!old && ui.setTheme(old).success;
}
/** Does a change of theme, and says how to take it back in Bratty and in Pi. Undo is false when Pi shows it only after a restart. */
export function themeStep<T>(ui: Ui, now: Slot, env: Env, change: () => T): { done: T; undo(): boolean } {
	const themeOf = () => readPiSettings().theme as string | undefined;
	const had = { theme: themeOf(), painted };
	const terminal = fileStep(brattyFile(env), () => fileStep(beforeFile(), change));
	const set = themeOf();
	return {
		done: terminal.done.done,
		undo() {
			// both or neither
			if (themeOf() !== set) throw new Error("Pi's theme was changed since, so it was left alone");
			terminal.done.check();
			terminal.undo();
			terminal.done.undo();
			savePiSettings({ theme: had.theme });
			painted = had.painted;
			return showPi(had.theme, ui, now);
		},
	};
}
function readPiPair(): Pair {
	try {
		const value = readPiSettings().theme;
		if (typeof value !== "string") return { light: undefined, dark: undefined };
		const [light, dark] = value.split("/");
		return { light, dark: dark ?? light };
	} catch {
		return { light: undefined, dark: undefined };
	}
}

/** Colors for this pane alone, for a Bratty that could not reload; UNPAINT gives it its configured ones back. */
export const paintPane = (t: TermTheme): string => `\x1b]4;${t.palette.map((c, i) => `${i};${c}`).join(";")}\x1b\\\x1b]10;${t.fg}\x1b\\\x1b]11;${t.bg}\x1b\\\x1b]12;${t.cursor}\x1b\\`;
export const UNPAINT = "\x1b]104\x1b\\\x1b]110\x1b\\\x1b]111\x1b\\\x1b]112\x1b\\";
