import "./tui-stub.ts";
import { afterAll, expect, test } from "bun:test";
import { PHASE_TABLE } from "../plugins/atlas/mod/contract-pattern";
import { badge, indent, type Kind, KINDS } from "./badge.ts";
import { row } from "./kit.ts";
import { can, contrast, DARK, LIGHT, mix } from "./look.ts";

const theme = process.env.ATLAS_THEME;
afterAll(() => {
	theme === undefined ? delete process.env.ATLAS_THEME : (process.env.ATLAS_THEME = theme);
	can(process.env);
});
const kinds = Object.keys(KINDS) as Kind[];
const drawn = (kind: Kind, solid = false) => row([badge(kind, { solid })], 80, Bun.stringWidth).line;
const plain = (s: string) => Bun.stripANSI(s);

test("every phase of the contract has a badge of its own", () => {
	for (const p of PHASE_TABLE) expect(kinds).toContain(p.id as Kind);
});

test("every badge is as wide as the next, so what follows stands in one column, in every kind of terminal", () => {
	for (const env of [{ TERM_PROGRAM: "ghostty" }, { TERM: "xterm-256color" }, { ATLAS_ASCII: "1" }, { NO_COLOR: "1" }]) {
		can({ TERM: "xterm-256color", ...env });
		expect(new Set(kinds.map((k) => Bun.stringWidth(drawn(k)))).size).toBe(1);
		expect(indent(100)).toBe(Bun.stringWidth(drawn("read")) + 3);
		expect(new Set(kinds.map((k) => Bun.stringWidth(plain(row([badge(k, { small: true })], 80, Bun.stringWidth).line)))).size).toBe(1);
	}
	can({ TERM: "xterm", ATLAS_ASCII: "1" });
	for (const k of kinds) expect(plain(drawn(k))).toMatch(/^[\x20-\x7e]+$/);
	can({ TERM: "xterm", ATLAS_ASCII: "1", NO_COLOR: "1" });
	for (const k of kinds) expect(drawn(k)).toMatch(/^\[[\x20-\x7e]+\]$/);
});

test("a glyph and a name tell a kind apart, with and without color", () => {
	can({ TERM_PROGRAM: "ghostty" });
	const glyphs = kinds.map((k) => KINDS[k].rich);
	expect(new Set(glyphs).size).toBe(kinds.length);
	expect(new Set(kinds.map((k) => KINDS[k].plain)).size).toBe(kinds.length); // a narrow window shows the sign alone
	can({ TERM: "xterm", ATLAS_ASCII: "1" });
	expect(new Set(kinds.map((k) => plain(row([badge(k, { small: true })], 80, Bun.stringWidth).line))).size).toBe(kinds.length);
	expect(new Set(kinds.map((k) => KINDS[k].label)).size).toBe(kinds.length);
	can({ NO_COLOR: "1" });
	expect(drawn("gate")).toMatch(/^\[! Gate +\]$/);
});

test("a phase is a full fill, a step a tint, and the words read on both, dark and light", () => {
	can({ TERM: "xterm-256color" });
	for (const [name, t] of [["mocha", DARK], ["latte", LIGHT]] as const) {
		process.env.ATLAS_THEME = name;
		for (const k of kinds) {
			const hue = KINDS[k].hue(t);
			expect([k, name, contrast(t.on, hue) >= 4.4]).toEqual([k, name, true]);
			expect([k, name, contrast(mix(hue, t.text, 0.15), mix(t.bg, hue, 0.22)) >= 4]).toEqual([k, name, true]);
			expect(drawn(k, true)).not.toBe(drawn(k));
		}
		// what stands side by side in one request never shares a color
		const filled = new Set<Kind>([...PHASE_TABLE.map((p) => p.id as Kind), "waiting", "reply", "work"]);
		for (const same of [kinds.filter((k) => filled.has(k)), kinds.filter((k) => !filled.has(k))]) expect(new Set(same.map((k) => KINDS[k].hue(t))).size).toBe(same.length);
	}
});
