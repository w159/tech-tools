import { expect, test } from "bun:test";
import { PHASE_TABLE } from "../plugins/atlas/mod/contract-pattern";
import { isDark, paintHeader, registerHeader } from "./header";

const strip = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");

test("a contract header becomes the branded line in the phase tone, the body its own paragraph", () => {
	const out = paintHeader("**ATLAS** | 🔍 research | reading the code\nbody line");
	expect(strip(out)).toBe("▌ ATLAS 🔍 research | reading the code\n\nbody line");
	expect(out).toContain("\x1b[38;2;95;175;215m"); // research is cyan (#5fafd7)
	expect(out).toContain("\x1b[1m▌ ATLAS"); // the head is bold
});

test("every phase takes its own tone; a count is kept", () => {
	const tones = new Set(PHASE_TABLE.map((p) => paintHeader(`**ATLAS** | ${p.glyph} ${p.id} | x`).slice(0, 20)));
	expect(tones.size).toBe(PHASE_TABLE.length);
	expect(strip(paintHeader("**ATLAS** | 🔧 implement 2/5 | building"))).toBe("▌ ATLAS 🔧 implement 2/5 | building");
});

test("text that is not a header, or a header past the first line, is unchanged", () => {
	for (const md of ["plain reply", "intro\n**ATLAS** | 🔍 research | x", "**ATLAS** | 🔍 research |", "ATLAS is a word"]) expect(paintHeader(md)).toBe(md);
});

test("light on a light terminal or theme; ATLAS_THEME wins; ATLAS_HEADER=off and NO_COLOR register nothing", () => {
	expect([isDark({ COLORFGBG: "0;15" }), isDark({}), isDark({}, "light"), isDark({ ATLAS_THEME: "mocha" }, "light")]).toEqual([false, true, false, true]);
	let n = 0;
	const pi = { registerMarkdownTransformer: () => void n++ };
	registerHeader(pi, { ATLAS_HEADER: "off" });
	registerHeader(pi, { NO_COLOR: "1" });
	expect(n).toBe(0);
	registerHeader(pi, {});
	expect(n).toBe(1);
});
