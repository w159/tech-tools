// The badge that opens every line of the conversation: a glyph, a name and a color for each kind of thing that happens.
// All badges are equally wide, so what they are about stands in one column. A phase of the work is a full fill, a step a
// tint; a phase and the step like it (Implement and Edit) share a hue. Cool colors tell the kinds apart; green, amber and
// red are only for how something went.
import type { Segment } from "./kit.ts";
import { can, mix, type Tokens } from "./look.ts";

interface Look {
	label: string;
	/** The Nerd Font glyph, for terminals that draw them (look.ts), the plain sign for the others, and the one for ASCII. */
	rich: string;
	plain: string;
	ascii: string;
	hue(t: Tokens): string;
}
const kind = (label: string, rich: string, plain: string, ascii: string, hue: Look["hue"]): Look => ({ label, rich, plain, ascii, hue });
export const KINDS = {
	// phases
	research: kind("Research", "\uf14e", "○", "o", (t) => t.info),
	theory: kind("Theory", "\uf0eb", "◇", ":", (t) => mix(t.info, t.accent, 0.5)),
	test: kind("Test", "\uf0c3", "◐", "%", (t) => mix(t.info, t.ok, 0.25)),
	validate: kind("Validate", "\uf0ae", "◉", "=", (t) => mix(t.sub, t.info, 0.5)),
	implement: kind("Implement", "\uf0ad", "◆", "*", (t) => t.accent),
	verify: kind("Verify", "\uf132", "◈", "&", (t) => mix(t.info, t.ok, 0.55)),
	done: kind("Done", "\uf00c", "✓", "v", (t) => t.ok),
	blocked: kind("Blocked", "\uf071", "▲", "^", (t) => mix(t.warn, t.bad, 0.5)),
	waiting: kind("Your turn", "\uf059", "?", "?", (t) => t.warn),
	// steps
	read: kind("Read", "\uf15c", "≡", "_", (t) => t.info),
	search: kind("Search", "\uf002", "◎", "/", (t) => mix(t.info, t.ok, 0.25)),
	run: kind("Run", "\uf120", "›", ">", (t) => mix(t.sub, t.info, 0.35)),
	edit: kind("Edit", "\uf040", "±", "~", (t) => t.accent),
	plan: kind("Plan", "\uf03a", "#", "#", (t) => mix(t.info, t.accent, 0.5)),
	agent: kind("Agent", "\uf0c0", "●", "@", (t) => mix(t.info, t.ok, 0.55)),
	tool: kind("Tool", "\uf1e6", "+", "+", (t) => mix(t.info, t.text, 0.45)),
	gate: kind("Gate", "\uf023", "!", "!", (t) => t.warn),
	check: kind("Check", "\uf058", "√", "y", (t) => t.ok),
	atlas: kind("Atlas", "\uf279", "□", "a", (t) => mix(t.sub, t.accent, 0.4)),
	// words
	note: kind("Note", "\uf075", "·", ".", (t) => t.sub),
	reply: kind("Reply", "\uf086", "»", '"', (t) => mix(t.info, t.accent, 0.25)),
	work: kind("Work", "\uf085", "■", "|", (t) => mix(t.sub, t.info, 0.35)),
	loop: kind("Loop", "\uf021", "∞", "0", (t) => mix(t.info, t.accent, 0.75)),
} as const satisfies Record<string, Look>;
export type Kind = keyof typeof KINDS;

const NAME = Math.max(...Object.values(KINDS).map((k) => k.label.length));
/** Below this many cells a badge is its glyph alone. */
const NARROW = 44;
export const isNarrow = (width: number) => width < NARROW;

export interface BadgeOptions {
	/** A full fill, for a phase; a step is a tint. */
	solid?: boolean;
	/** The glyph alone. */
	small?: boolean;
	/** How it went, in place of the kind's own color. */
	tone?: "ok" | "warn" | "bad" | undefined;
}
/** A terminal draws an icon two cells wide when the next cell is blank, so it gets one cell more. */
export function sign(of: Kind): string {
	const { rich, plain, ascii } = KINDS[of];
	return can().ascii ? `${ascii} ` : can().glyphs ? `${rich}  ` : `${plain} `;
}
export function badge(of: Kind, { solid, small, tone }: BadgeOptions = {}): Segment & { kind: Kind } {
	const { label, hue } = KINDS[of];
	return { kind: of, text: ` ${small ? sign(of).trimEnd() : `${sign(of)}${label.padEnd(NAME)}`} `, button: "plain", tint: tone ?? hue, ...(solid ? { solid, bold: true } : {}) };
}
/** Cells before what a badge is about, and before the lines that belong to it. */
export const indent = (width: number): number => (isNarrow(width) ? 5 : 1 + NAME + (can().glyphs ? 3 : 2) + 2 + 2);
