// Run: bun test ./pi/ask.test.ts
import { afterEach, beforeEach, expect, mock, test } from "bun:test";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { piTui, usePi } from "./installed-pi.ts";

await usePi(mock);
const { matchesKey, visibleWidth, wrapTextWithAnsi } = await import(piTui());
const { askAll, askView, questionsOf, registerAsk } = await import("./ask.ts");
const { piStyle } = await import("./style.ts");
const { Transcript } = await import("./transcript.ts");

const plain = (text: string) => text.replace(/\x1b\[[0-9;]*m/g, "");
const ASK = [
	{
		question: "Push the fix to main?",
		options: [
			{ label: "Push it", detail: "Goes live with the next update", recommended: true, allows: [{ action: "push", ref: "main" }] },
			{ label: "Leave it" },
		],
	},
];
const one = (questionsOf(ASK) as any)[0];
const UP = "\x1b[A";
const DOWN = "\x1b[B";
const ENTER = "\r";

function view(q: any, at = { index: 0, total: 1 }, rows = 40) {
	const results: any[] = [];
	let clock = 0;
	const v = askView(q, at, { matchesKey, visibleWidth, wrapTextWithAnsi, rows: () => rows, redraw() {}, done: (r: any) => void results.push(r), now: () => clock });
	const lines = (width = 60) => v.render(width).map(plain);
	lines();
	return { v, results, lines, later: () => (clock = 1000), click: (words: string, extra = {}) => {
		const y = lines().findIndex((l) => l.includes(words));
		return v.handleMouse({ type: "click", button: "left", x: lines()[y]!.indexOf(words), y, clickCount: 1, ...extra } as any);
	} };
}

test("one click picks, a second one of a double click does not pick again", () => {
	const { results, click } = view(one);
	click("Leave it", { type: "press" });
	expect(results).toEqual([]);
	click("Leave it");
	click("Leave it", { clickCount: 2 });
	expect(results).toEqual([{ picks: [1] }]);
});

test("Enter typed while it opens, or before anything is selected, decides nothing", () => {
	const { v, results, later } = view(one);
	v.handleInput(DOWN);
	v.handleInput(ENTER);
	later();
	v.handleInput(ENTER);
	expect(results).toEqual([]);
	v.handleInput(DOWN);
	v.handleInput(ENTER);
	expect(results).toEqual([{ picks: [0] }]);
});

test("a number only moves there; the last row takes an own answer; Escape closes", () => {
	const { v, results, later } = view(one);
	later();
	v.handleInput("2");
	expect(results).toEqual([]);
	v.handleInput(ENTER);
	v.handleInput(DOWN);
	v.handleInput(ENTER);
	v.handleInput("\x1b");
	expect(results).toEqual([{ picks: [1] }, "other", undefined]);
	expect(UP).not.toBe(DOWN);
});

test("several can be marked, in any order, and none sends nothing", () => {
	const { v, results, click, later, lines } = view({ ...one, multi: true }, { index: 1, total: 2 });
	later();
	click("Continue");
	expect(results).toEqual([]);
	click("Leave it");
	click("Push it");
	expect(lines().join("\n")).toContain("[x] Leave it");
	click("Continue");
	click("Back");
	expect(results).toEqual([{ picks: [0, 1] }, "back"]);
	v.handleInput(ENTER);
	expect(results.length).toBe(3);
});

test("what an option allows is on screen, and no line is wider than the dialog at any size", () => {
	const long = { ...one, options: [...one.options, { label: "A label that is far too long for a narrow window and wraps", detail: "x".repeat(90), allows: [{ action: "merge", ref: "release/2" }] }] };
	expect(view(one).lines().join("\n")).toContain("Allows: push to main");
	for (const width of [20, 40, 80, 160]) for (const line of view(long).lines(width)) expect(visibleWidth(line)).toBeLessThanOrEqual(width);
	const small = view(long, { index: 0, total: 1 }, 14);
	small.later();
	expect(small.lines().join("\n")).not.toContain("Something else");
	small.v.handleInput(UP);
	expect(small.lines().join("\n")).toContain("Something else");
});

test("a commit, push or merge without its one branch is refused, and so are odd actions", () => {
	const of = (allows: any) => questionsOf([{ question: "q", options: [{ label: "a", allows }, { label: "b" }] }]);
	expect(of([{ action: "push" }])).toContain("name its one branch");
	expect(of([{ action: "push", ref: "main and dev" }])).toContain("name its one branch");
	expect(of([{ action: "delete", ref: "main" }])).toContain("not something an option can allow");
	expect(of([{ action: "plan" }, { action: "pr" }])).toBeArray();
	expect(questionsOf([{ question: "q", options: [{ label: "only" }] }])).toContain("two to eight");
	expect((questionsOf([{ question: "a\x1b[2Jb", options: [{ label: "x" }, { label: "y" }] }]) as any)[0].question).not.toContain("\x1b");
});

test("back keeps the way, an empty own answer asks again, a closed dialog answers nothing", async () => {
	const two = [one, { ...one, question: "Second?" }];
	const script: any[] = [{ picks: [0] }, "back", { picks: [1] }, "other", "other"];
	const typed = ["", "my way"];
	expect(await askAll(two, async () => script.shift(), async () => typed.shift())).toEqual([{ text: "Leave it", typed: false, allows: [] }, { text: "my way", typed: true, allows: [] }]);
	expect(await askAll(two, async (_q, at) => (at.index ? undefined : { picks: [0] }), async () => "")).toBeUndefined();
});

let home: string;
beforeEach(() => {
	home = mkdtempSync(join(tmpdir(), "pi-ask-"));
	process.env.ATLAS_HOME = home;
});
afterEach(() => {
	delete process.env.ATLAS_HOME;
	rmSync(home, { recursive: true, force: true });
});

function tool(picked: any) {
	let made: any;
	const entries: any[] = [];
	registerAsk({ registerTool: (t: any) => (made = t), appendEntry: (customType: string, data: any) => entries.push({ type: "custom", id: `e${entries.length}`, timestamp: new Date().toISOString(), customType, data }) } as any, (async () => picked) as any);
	return { entries, run: (ctx: any = { mode: "tui" }, questions: any = ASK) => made.execute("1", { questions }, undefined, undefined, ctx) };
}

test("a pick is told to the model and written where the Git guard reads it, as exactly what was shown", async () => {
	const { entries, run } = tool({ picks: [0] });
	const result = await run();
	expect(result.content[0].text).toContain("Answer: Push it");
	expect(result.content[0].text).toContain("This allows: push to main");
	const path = new Transcript().sync(entries, { session: "s1", cwd: "/x" })!;
	expect(existsSync(path)).toBe(true);
	expect(JSON.parse(readFileSync(path, "utf8").trim())).toMatchObject({ type: "atlas-choice", sessionId: "s1", isSidechain: false, allows: [{ action: "push", ref: "main" }] });
});

test("nothing is allowed by the other option, a closed dialog, a run without a screen, or a bad question", async () => {
	for (const [picked, ctx, says] of [[{ picks: [1] }, { mode: "tui" }, "Answer: Leave it"], [undefined, { mode: "tui" }, "Nothing was decided"], [{ picks: [0] }, { mode: "rpc" }, "DECISION NEEDED"]] as const) {
		const { entries, run } = tool(picked);
		expect((await run(ctx)).content[0].text).toContain(says);
		expect(entries.flatMap((e) => e.data.allows)).toEqual([]);
	}
	expect(tool({ picks: [0] }).run({ mode: "tui" }, [])).rejects.toThrow("one to six");
});

test("the style on Pi asks with the tool", () => {
	const source = readFileSync(join(import.meta.dir, "../plugins/atlas/output-styles/atlas-orchestrator.md"), "utf8");
	expect(piStyle(source)).toContain("ask with the `atlas_ask` tool");
});

test("what an option allows must have been on screen before it can be picked, however long its words are", () => {
	const long = { ...one, options: [{ ...one.options[0], detail: "word ".repeat(600) }, one.options[1]] };
	for (const rows of [12, 24, 40]) for (const width of [30, 60, 100]) {
		const h = view(long, undefined, rows);
		h.lines(width);
		h.later();
		h.v.handleInput("1");
		expect(h.lines(width).join("\n")).toContain("Allows: push to main");
		expect(h.lines(width).length).toBeLessThanOrEqual(Math.max(8, Math.floor(rows * 0.9) - 4));
	}
	// a label so long that the line about it is below the edge: Enter goes there first
	const tall = view({ ...one, options: [{ ...one.options[0], label: "label ".repeat(400) }, one.options[1]] }, undefined, 24);
	tall.later();
	tall.v.handleInput("1");
	tall.v.handleInput(ENTER);
	expect(tall.results).toEqual([]);
	expect(tall.lines().join("\n")).toContain("Allows: push to main");
	tall.v.handleInput(ENTER);
	expect(tall.results).toEqual([{ picks: [0] }]);
});

test("a long question scrolls and never pushes the options out of the dialog", () => {
	const h = view({ ...one, question: "why ".repeat(900) }, undefined, 24);
	expect(h.lines().length).toBeLessThanOrEqual(17);
	h.later();
	h.v.handleInput("2");
	expect(h.lines().join("\n")).toContain("Leave it");
});

test("the option not picked is recorded as refused, so an earlier yes to it ends", async () => {
	let tool: any;
	const seen: any[] = [];
	const pi: any = { registerTool: (t: any) => (tool = t), appendEntry: (_t: string, data: any) => seen.push(data) };
	registerAsk(pi, async () => ({ picks: [1] }));
	await tool.execute("x", { questions: ASK }, undefined, undefined, { mode: "tui", ui: {} });
	expect(seen).toEqual([{ allows: [], refuses: [{ action: "push", ref: "main" }], said: [{ text: ASK[0]!.options[1]!.label, typed: false }] }]);
});

test("the words of every answer are kept: a refusal ends an earlier yes even when no option allowed anything", async () => {
	let tool: any;
	const seen: any[] = [];
	const pi: any = { registerTool: (t: any) => (tool = t), appendEntry: (_t: string, data: any) => seen.push(data) };
	const ask = (picked: any, typed?: string) => {
		registerAsk(pi, async () => picked);
		return tool.execute("x", { questions: [{ question: "What next?", options: [{ label: "Go on" }, { label: "No, don't push" }] }] }, undefined, undefined, { mode: "tui", ui: { input: async () => typed } });
	};
	await ask("other", "stop, do not push");
	await ask({ picks: [1] });
	expect(seen).toEqual([
		{ allows: [], refuses: [], said: [{ text: "stop, do not push", typed: true }] },
		{ allows: [], refuses: [], said: [{ text: "No, don't push", typed: false }] },
	]);
});
