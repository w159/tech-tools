import "./tui-stub.ts";
import { expect, test } from "bun:test";
import { PHASE_TABLE } from "../plugins/atlas/mod/contract-pattern";
import { paintHeader, registerHeader } from "./header";
import { isDark } from "./look";

const strip = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");

test("a contract header becomes a small phase label and the reply's own words, the body its own paragraph", () => {
	const out = paintHeader("**ATLAS** | 🔍 research | reading the code\nbody line");
	expect(strip(out)).toMatch(/^.Research. {2}reading the code\n\nbody line$/);
	expect(out).toContain("\x1b[1mreading the code"); // what it says about the work stands out, not the label
});

test("every phase is named, a count is kept, and the color says which part of the work it is", () => {
	for (const p of PHASE_TABLE) expect(strip(paintHeader(`**ATLAS** | ${p.glyph} ${p.id} | x`)).toLowerCase()).toContain(p.id);
	expect(strip(paintHeader("**ATLAS** | 🔧 implement 2/5 | building"))).toMatch(/Implement 2\/5.*building/);
	const look = (id: string) => /48;2;[\d;]+/.exec(paintHeader(`**ATLAS** | ${PHASE_TABLE.find((p) => p.id === id)!.glyph} ${id} | x`))![0];
	expect(look("research")).toBe(look("theory")); // finding out
	expect(look("test")).toBe(look("implement")); // making it
	expect(new Set(["research", "implement", "verify", "done", "blocked"].map(look)).size).toBe(5);
});

test("a reply blocked on a question waits for you, in the words of the side panel", () => {
	const words = (md: string) => paintHeader(md).replace(/\x1b\[[0-9;]*m/g, "");
	expect(words("**ATLAS** | ⛔ blocked | one choice is yours\n\nWhich one?")).toContain("◆ Waiting for you");
	expect(words("**ATLAS** | ⛔ blocked | the server is down\n\nIt answers 503.")).toContain("▲ Blocked");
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
