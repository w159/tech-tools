import { expect, test } from "bun:test";
import { resolve } from "node:path";
import { loadContract, paintHeader, registerHeader, themeOf } from "./header";

const root = resolve(import.meta.dir, "..");
const contract = loadContract(root)!;
const strip = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");

test("the contract loads with its phases and pattern", () => {
	expect(contract.phases.map((p) => p.id)).toContain("research");
	expect(contract.headerFirstLinePattern.length).toBeGreaterThan(0);
});

test("a contract header becomes the branded line in the phase tone, the body its own paragraph", () => {
	const out = paintHeader("**ATLAS** | 🔍 research | reading the code\nbody line", contract);
	expect(strip(out)).toBe("▌ ATLAS 🔍 research | reading the code\n\nbody line");
	expect(out).toContain("\x1b[38;2;95;175;215m"); // research is cyan (#5fafd7)
	expect(out).toContain("\x1b[1m▌ ATLAS"); // the head is bold
});

test("every phase takes its own tone; a count is kept", () => {
	const tones = new Set(contract.phases.map((p) => paintHeader(`**ATLAS** | ${p.glyph} ${p.id} | x`, contract).slice(0, 20)));
	expect(tones.size).toBe(contract.phases.length);
	expect(strip(paintHeader("**ATLAS** | 🔧 implement 2/5 | building", contract))).toBe("▌ ATLAS 🔧 implement 2/5 | building");
});

test("text that is not a header, or a header past the first line, is unchanged", () => {
	for (const md of ["plain reply", "intro\n**ATLAS** | 🔍 research | x", "**ATLAS** | 🔍 research |", "ATLAS is a word"]) {
		expect(paintHeader(md, contract)).toBe(md);
	}
});

test("Latte on a light terminal; ATLAS_HEADER=off and NO_COLOR register nothing", () => {
	expect(themeOf({ COLORFGBG: "0;15" })).toBe("latte");
	expect(themeOf({})).toBe("mocha");
	let n = 0;
	const pi = { registerMarkdownTransformer: () => void n++ };
	registerHeader(pi, root, { ATLAS_HEADER: "off" });
	registerHeader(pi, root, { NO_COLOR: "1" });
	expect(n).toBe(0);
	registerHeader(pi, root, {});
	expect(n).toBe(1);
});
