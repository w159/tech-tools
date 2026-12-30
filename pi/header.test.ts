import "./tui-stub.ts";
import { expect, test } from "bun:test";
import { PHASE_TABLE } from "../plugins/atlas/mod/contract-pattern";
import { paintHeader, paintReply, registerHeader } from "./header";
import { isDark } from "./look";

const strip = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");

test("a contract header becomes the badge of its phase and the reply's own words, the body its own paragraph", () => {
	const out = paintHeader("**ATLAS** | 🔍 research | reading the code\nbody line");
	expect(strip(out)).toMatch(/^\S?.*Research +reading the code\n\nbody line$/);
	expect(out).toContain("\x1b[1mreading the code"); // what it says about the work stands out, not the label
});

test("every phase is named, a count is kept, and each has a color of its own", () => {
	for (const p of PHASE_TABLE) expect(strip(paintHeader(`**ATLAS** | ${p.glyph} ${p.id} | x`)).toLowerCase()).toContain(p.id);
	expect(strip(paintHeader("**ATLAS** | 🔧 implement 2/5 | building"))).toMatch(/Implement +2\/5 +building/);
	const look = (id: string) => /48;2;[\d;]+/.exec(paintHeader(`**ATLAS** | ${PHASE_TABLE.find((p) => p.id === id)!.glyph} ${id} | x`))![0];
	expect(new Set(PHASE_TABLE.map((p) => look(p.id))).size).toBe(PHASE_TABLE.length);
});

test("a reply blocked on a question is your turn", () => {
	const words = (md: string) => paintHeader(md).replace(/\x1b\[[0-9;]*m/g, "");
	expect(words("**ATLAS** | ⛔ blocked | one choice is yours\n\nWhich one?")).toContain("Your turn");
	expect(words("**ATLAS** | ⛔ blocked | the server is down\n\nIt answers 503.")).toContain("Blocked");
});

test("a reply without a header gets a badge too, once it is clear that none is coming", () => {
	expect(strip(paintReply("The answer.\n\nMore."))).toMatch(/^\S?.*Reply\s+The answer\.\n\nMore\.$/);
	for (const early of ["", "  \n", "**", "**ATL", "**ATLAS**", "**ATLAS** | 🔍 rese"]) expect(paintReply(early, true)).toBe(early);
	expect(strip(paintReply("\n\nThe answer."))).toMatch(/Reply\s+The answer\.$/); // a blank line first is no header to wait for
	expect(paintReply("\n**ATL", true)).toBe("\n**ATL");
	expect(strip(paintReply("ATLAS is ready."))).toMatch(/Reply\s+ATLAS is ready\.$/); // it is over, and no header came
	expect(paintReply("**ATLAS** | 🔍 research | x")).toBe(paintHeader("**ATLAS** | 🔍 research | x"));
	expect(strip(paintReply("```ts\nlet a = 1\n```"))).toEndWith("\n\n```ts\nlet a = 1\n```"); // code keeps its fence at the start of a line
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
