// How Atlas looks on Pi: a few surfaces and inks worked out from the theme in use, and what this terminal can draw.
// Every screen names a role (sub, accent, s2), never a color, so one theme change reaches all of them.
// It imports nothing from Pi, so it loads in bun tests; ui.ts hands the live theme over with lookAt().
import { allowed, toAscii } from "../plugins/atlas/mod/ui/marks.ts";

type Env = Record<string, string | undefined>;
/** ATLAS_THEME=latte|mocha wins; else what Pi's theme is made for; else COLORFGBG with a light background (7 or 15). */
export function isDark(env: Env = process.env, own?: "dark" | "light"): boolean {
	const wanted = (env.ATLAS_THEME ?? "").toLowerCase();
	if (/^(latte|light|mocha|dark)$/.test(wanted)) return !/^(latte|light)$/.test(wanted);
	if (own) return own === "dark";
	const back = Number((env.COLORFGBG ?? "").split(";").pop());
	return back !== 7 && back !== 15;
}

export interface Tokens {
	dark: boolean;
	/** The terminal's own background. Never painted, only mixed from. */
	bg: string;
	/** Surfaces: a panel or dialog, a control on it, a control under the pointer. */
	s1: string;
	s2: string;
	s3: string;
	line: string;
	text: string;
	sub: string;
	faint: string;
	/** The one color of Atlas: what runs now, and the button that matters most. */
	accent: string;
	/** Text on a full accent, ok, warn or bad fill. */
	on: string;
	ok: string;
	warn: string;
	bad: string;
	info: string;
}
export type Tone = Exclude<keyof Tokens, "dark">;

const rgb = (hex: string) => [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16));
/** The color `share` of the way from `a` to `b`. */
export const mix = (a: string, b: string, share: number): string => {
	const [x, y] = [rgb(a), rgb(b)];
	return `#${x.map((v, i) => Math.round(v + (y[i]! - v) * share).toString(16).padStart(2, "0")).join("")}`;
};
const luminance = (hex: string) => {
	const [r, g, b] = rgb(hex).map((v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
	return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
};
/** WCAG contrast, 1 to 21. */
export const contrast = (a: string, b: string): number => {
	const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
	return (x! + 0.05) / (y! + 0.05);
};
/** `ink` pulled toward `text` until it reads on `surface`. */
const readable = (ink: string, surface: string, text: string, least: number) => {
	let out = ink;
	for (let i = 1; i <= 10 && contrast(out, surface) < least; i++) out = mix(ink, text, i / 10);
	return out;
};

type Base = Pick<Tokens, "dark" | "bg" | "text" | "accent" | "ok" | "warn" | "bad" | "info">;
export function tokensFrom(base: Base): Tokens {
	const { dark, bg, text } = base;
	const s1 = mix(bg, text, dark ? 0.05 : 0.035);
	const s2 = mix(bg, text, dark ? 0.12 : 0.085);
	const ink = (color: string, least = 4.5) => readable(color, s1, text, least);
	const accent = ink(base.accent);
	const shade = dark ? mix(bg, "#000000", 0.35) : "#ffffff";
	return {
		...base,
		s1,
		s2,
		s3: mix(bg, text, dark ? 0.2 : 0.15),
		line: mix(bg, text, dark ? 0.22 : 0.2),
		sub: ink(mix(bg, text, 0.66)),
		faint: ink(mix(bg, text, 0.48), 3.2),
		accent,
		on: contrast(shade, accent) >= contrast(text, accent) ? shade : text,
		ok: ink(base.ok),
		warn: ink(base.warn),
		bad: ink(base.bad),
		info: ink(base.info),
	};
}
export const DARK = tokensFrom({ dark: true, bg: "#14151c", text: "#e4e6ef", accent: "#a99bff", ok: "#7fd49a", warn: "#e8bd6d", bad: "#ff7a85", info: "#7db7f5" });
export const LIGHT = tokensFrom({ dark: false, bg: "#fcfcfd", text: "#23252f", accent: "#6a4be0", ok: "#2c8a4b", warn: "#9a6400", bad: "#c8283c", info: "#1f6fc4" });

// ---------- the theme in use ----------
type Source = {
	theme: { name?: string; appearance?: string; colors: Readonly<Record<string, unknown>>; getColorMode(): string };
	hex(color: unknown): string;
	/** The background the terminal reported. */
	background(): string | undefined;
};
let source: Source | undefined;
let seen: { colors: unknown; tokens: Tokens } | undefined;

/** Draw in the colors of this theme from now on; undefined goes back to the built-in ones. */
export function lookAt(next: Source | undefined) {
	source = next;
	seen = undefined;
}
export function tokens(): Tokens {
	const own = source?.theme.appearance;
	const dark = isDark(process.env, own === "light" || own === "dark" ? own : undefined);
	const plain = dark ? DARK : LIGHT;
	// ATLAS_THEME asks for the built-in colors
	if (!source || process.env.ATLAS_THEME) return plain;
	try {
		const { colors } = source.theme;
		if (seen?.colors === colors) return seen.tokens;
		const hex = (name: string, fallback: string) => {
			const found = colors[name] === undefined ? undefined : source!.hex(colors[name]);
			return found && /^#[0-9a-f]{6}$/i.test(found) ? found : fallback;
		};
		const bg = source.background() ?? plain.bg;
		const fits = contrast(bg, dark ? "#ffffff" : "#000000") > 4.5;
		const made = tokensFrom({
			dark,
			bg: fits ? bg : plain.bg,
			text: hex("text", plain.text),
			// Pi's default theme borrows its hues from the terminal's palette, where yellow is often olive; a theme somebody chose keeps its own
			...(source.theme.name === "system"
				? { accent: plain.accent, ok: plain.ok, warn: plain.warn, bad: plain.bad, info: plain.info }
				: { accent: hex("accent", plain.accent), ok: hex("success", plain.ok), warn: hex("warning", plain.warn), bad: hex("error", plain.bad), info: hex("mdLink", plain.info) }),
		});
		seen = { colors, tokens: made };
		return made;
	} catch {
		return plain;
	}
}

/**
 * Pi's default theme takes a hue of the terminal's palette for each part of the conversation: a blue block for what the
 * person says, pink bullets, yellow headings. In that theme, and no other, those parts get the surfaces and inks above, so
 * that the conversation and the screens around it are one design. The setting, and Pi following the terminal between light
 * and dark, stay as they are: only the made theme's escape sequences change. True when something did.
 */
export function harmonize(theme: { name?: string; fgAnsi?: unknown; bgAnsi?: unknown }): boolean {
	if (theme.name !== "system" || !(theme.fgAnsi instanceof Map) || !(theme.bgAnsi instanceof Map) || !can().color) return false;
	const t = tokens();
	// the ``` lines around code are in the color of the ground: they stay as room above and below it
	const inks: Record<string, string> = { mdHeading: t.text, mdListBullet: t.faint, mdCode: mix(t.accent, t.text, 0.35), mdLink: t.info, mdQuote: t.sub, mdQuoteBorder: t.line, mdHr: t.line, mdCodeBlockBorder: t.bg, accent: t.accent, border: t.line, borderAccent: t.accent, borderMuted: t.line, userMessageText: t.text, customMessageLabel: t.accent };
	const fills: Record<string, string> = { userMessageBg: mix(t.bg, t.accent, t.dark ? 0.14 : 0.1), customMessageBg: t.s1, selectedBg: t.s2 };
	let changed = false;
	for (const [map, layer, wanted] of [[theme.fgAnsi, 38, inks], [theme.bgAnsi, 48, fills]] as const) {
		for (const [token, hex] of Object.entries(wanted)) {
			const ansi = sgr(layer, hex);
			if (!map.has(token) || map.get(token) === ansi) continue;
			map.set(token, ansi);
			changed = true;
		}
	}
	return changed;
}

// ---------- what this terminal can do ----------
export interface Able {
	color: boolean;
	motion: boolean;
	ascii: boolean;
	/** Round button ends and icons: terminals that draw the Powerline and Nerd Font glyphs themselves, whatever the font. */
	glyphs: boolean;
	/** The pointer changes shape over a button, and the window shows progress. Not through tmux. */
	native: boolean;
}
export function ableOf(env: Env): Able {
	const base = allowed(env);
	const program = (env.TERM_PROGRAM ?? "").toLowerCase();
	const ghostty = program === "ghostty" || !!env.GHOSTTY_RESOURCES_DIR || /ghostty/.test(env.TERM ?? "");
	const kitty = !!env.KITTY_WINDOW_ID || program === "kitty";
	const known = ghostty || kitty || program === "wezterm" || !!env.WEZTERM_PANE;
	const wanted = (env.ATLAS_GLYPHS ?? "").toLowerCase();
	const glyphs = /^(1|on|true|yes)$/.test(wanted) || (known && !/^(0|off|false|no)$/.test(wanted));
	const muxed = !!env.TMUX || /^(tmux|screen)/.test(env.TERM ?? "");
	return { ...base, glyphs: glyphs && !base.ascii && base.color, native: (ghostty || kitty) && !muxed };
}
let able: Able | undefined;
/** Read once: the terminal does not change under a running Pi. Tests pass an environment to read it again. */
export const can = (env?: Env): Able => (env ? (able = ableOf(env)) : (able ??= ableOf(process.env)));

/** Icons, each one cell, with the plain sign for terminals that lack them ("" draws nothing). */
const ICONS = {
	branch: ["\uf418", ""],
	home: ["\uf015", ""],
	commands: ["\uf120", ""],
	more: ["\uf141", ""],
	stop: ["\uf04d", "■"],
	close: ["\uf00d", "×"],
	open: ["\uf105", "›"],
	folder: ["\uf07b", ""],
	send: ["\uf1d8", ""],
	edit: ["\uf040", ""],
	pin: ["\uf08d", "*"],
	search: ["\uf002", ""],
	panel: ["\uebf3", ""],
	learn: ["\uf0eb", ""],
	history: ["\uf1da", ""],
	agent: ["\uf544", ""],
	optimize: ["\u{f0674}", "✦"],
	shut: ["\uf0da", "▸"],
	opened: ["\uf0d7", "▾"],
} as const;
export type Icon = keyof typeof ICONS;
export const icon = (name: Icon): string => {
	const { glyphs, ascii } = can();
	const [rich, plain] = ICONS[name];
	return glyphs ? rich : ascii ? "" : plain;
};
/** The icon and room for it, or nothing: a terminal draws an icon two cells wide when the next cell is blank. */
export const lead = (name: Icon): string => (icon(name) ? `${icon(name)}${can().glyphs ? "  " : " "}` : "");

// ---------- escape sequences ----------
const STEPS = [0, 95, 135, 175, 215, 255];
/** The nearest of the 256 colors most terminals have. */
function indexOf256(hex: string): number {
	const [r, g, b] = rgb(hex) as [number, number, number];
	const near = (v: number) => STEPS.reduce((best, s, i) => (Math.abs(s - v) < Math.abs(STEPS[best]! - v) ? i : best), 0);
	const [x, y, z] = [near(r), near(g), near(b)];
	const gray = Math.max(0, Math.min(23, Math.round(((r + g + b) / 3 - 8) / 10)));
	const off = (a: number, c: number, d: number) => (a - r) ** 2 + (c - g) ** 2 + (d - b) ** 2;
	const level = 8 + gray * 10;
	return off(level, level, level) < off(STEPS[x]!, STEPS[y]!, STEPS[z]!) ? 232 + gray : 16 + 36 * x + 6 * y + z;
}
/** The sequence that sets a foreground (38) or background (48) color; "" where colors are off. */
export function sgr(layer: 38 | 48, hex: string): string {
	if (!can().color) return "";
	return source?.theme.getColorMode() === "256color" ? `\x1b[${layer};5;${indexOf256(hex)}m` : `\x1b[${layer};2;${rgb(hex).join(";")}m`;
}
export const RESET = "\x1b[0m";
/** A line laid on a surface: `width` cells, the fill behind everything that has none of its own. */
export function onSurface(line: string, hex: string, width: number, visibleWidth: (text: string) => number): string {
	const fill = sgr(48, hex);
	const pad = " ".repeat(Math.max(0, width - visibleWidth(line)));
	return `${fill}${line.replaceAll(RESET, RESET + fill).replaceAll("\x1b[m", RESET + fill).replaceAll("\x1b[49m", fill)}${pad}${RESET}`;
}

/** Every sign the screens use, as plain ASCII of the same width, where the terminal asks for that. */
const SIGNS: Record<string, string> = { "✕": "x", "×": "x", "›": ">", "❯": ">", "◌": "o", "◇": "-", "−": "-", "↑": "^", "↓": "v", "▮": "#", "▯": ".", "▏": "|", "│": "|", "⏎": ">", "‹": "<", "✘": "x", "✖": "x", "▸": ">", "▾": "v", "•": "*", "—": "-" };
export const signs = (text: string): string => (can().ascii ? toAscii(text.replace(/[^\x00-\x7f]/g, (c) => SIGNS[c] ?? c)) : text);
