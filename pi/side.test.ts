import { afterAll, beforeEach, expect, test } from "bun:test";
import { can } from "./look.ts";
import { ago, sideRows, sideWidth, type SideFacts, summaryRow } from "./side.ts";
import * as lib from "./tui-stub.ts";

beforeEach(() => void can({ TERM: "xterm-256color" }));
afterAll(() => void can(process.env));

const view = (over: object = {}): any => ({ status: "ready", headline: "", word: "", problems: [], agents: [], ...over });
const facts = (over: object = {}): SideFacts => ({
	project: "shop-api", repo: { branch: "voucher-rounding", files: [" M app.py", "?? new.py"], ahead: 2, behind: 0, unchecked: 0, last: { subject: "Round once", at: Date.now() - 7_200_000 } },
	view: view(), steps: [], planMissing: false, proof: { state: "clean", files: [], check: "" }, agents: [], jobs: [],
	meters: [{ label: "Context", percent: 12, detail: "24k of 200k" }, { label: "5 hours", percent: 80, detail: "resets in 1h" }],
	spent: "$1.20", tokens: "304k tokens", notes: [], spin: "⠋", ...over,
});
const run = (over: object = {}) => view({ status: "working", phase: "implement", secs: 75, about: "Fix the totals", ...over });
const steps = (n: number, done = 1) => Array.from({ length: n }, (_, i) => ({ text: `Step ${i + 1}`, phase: "implement", state: i < done ? "done" : i === done ? "now" : "next" }) as const);
const draw = (f: SideFacts, height = 42, opened: string[] = []) => {
	const rows = sideRows(f, 40, height, lib, (command) => () => void opened.push(command));
	return { rows, text: rows.map((r) => Bun.stripANSI(r.line)) };
};

test("at rest: where the project stands, and nothing about a session that has not begun", () => {
	const { text } = draw(facts({ meters: [], spent: "", tokens: "" }));
	const all = text.join("\n");
	for (const want of ["shop-api", "voucher-rounding  ↑2", "Changes", "2 files", "~ app.py", "+ new.py", "Last commit", "2h ago", "Round once"]) expect(all).toContain(want);
	expect(all).not.toMatch(/Ready|Plan|Agents|Session|Context|--/);
	expect(draw(facts({ repo: undefined, meters: [], spent: "", tokens: "" })).text.join("").trim()).toBe("shop-api");
	expect(draw(facts({ repo: { branch: "main", files: [], unchecked: 0 } })).text.join("\n")).toMatch(/Changes +none/);
	expect(draw(facts({ repo: { branch: "main", unchecked: 0 } })).text.join("\n")).not.toContain("none"); // git could not say
});

test("while work runs every fact is there once, and opens what it is about", () => {
	const opened: string[] = [];
	const f = facts({ view: run(), steps: steps(4, 2), agents: [{ name: "map-rounding", doing: "Reading", secs: 9 }], proof: { state: "unproven", files: ["app.py"], check: "" } });
	const { rows, text } = draw(f, 42, opened);
	const all = text.join("\n");
	expect(all).toMatch(/⠋ Working {2}Implement +1:15/);
	expect(all).toMatch(/Plan +2 of 4/);
	expect(all).toMatch(/Agents +1 working/);
	expect(all).toMatch(/Changes +Not checked/);
	expect(all).not.toContain("Last commit");
	for (const once of ["shop-api", "voucher-rounding", "Fix the totals", "Working", "2 of 4", "map-rounding"]) expect(all.split(once)).toHaveLength(2);
	for (const [word, command] of [["shop-api", "home"], ["Working", "atlas"], ["Plan", "atlas plan"], ["map-rounding", undefined], ["Changes", "proof"], ["Context", "compact"], ["Session", "session"]] as const) {
		opened.length = 0;
		const y = text.findIndex((l) => l.includes(word));
		rows[y]!.click(text[y]!.indexOf(word));
		expect([word, opened[0]]).toEqual([word, command]);
	}
});

test("each end of a run has its own word, and a reply is not called done when a check says otherwise", () => {
	const word = (v: object, proof = "clean") => draw(facts({ view: view(v), proof: { state: proof, files: [], check: "bun test" } })).text.join("\n");
	expect(word({ status: "waiting", about: "Fix it", headline: "Which one?" })).toContain("◆ Waiting for you"); // the question is in the conversation, right there
	expect(word({ status: "failed", headline: "529: overloaded", next: "Try again" })).toMatch(/✕ Failed[\s\S]*529: overloaded[\s\S]*Try again/);
	expect(word({ status: "blocked", problems: [{ title: "No proof", fix: "Run it" }, { title: "No docs", fix: "Write it" }] })).toMatch(/▲ Not finished[\s\S]*No proof\s+Run it\s+No docs\s+Write it/);
	expect(word({ status: "done" }, "proven")).toContain("✓ Done");
	expect(word({ status: "done" }, "unproven")).toContain("Finished, not checked");
	expect(word({ status: "done" }, "failed")).toContain("Finished, check failing");
	expect(word({ status: "stopped", headline: "Stopped by you" })).toContain("■ Stopped");
});

test("the usage stays at the foot at any height, and a long plan keeps the step that runs", () => {
	const f = facts({ view: run(), steps: steps(30, 20), agents: [{ name: "a", doing: "", secs: 1 }], proof: { state: "proven", files: [], check: "bun test" } });
	for (const height of [14, 20, 30, 60]) {
		const { text } = draw(f, height);
		expect(text).toHaveLength(height);
		for (const line of text) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(40);
		expect(text.slice(-10).join("\n")).toMatch(/Session/);
		if (height >= 20) expect(text.join("\n")).toContain("Step 21");
	}
	const spent = draw(facts({ providers: [{ name: "anthropic", label: "plan" }, { name: "openai", label: "$0.50" }] })).text.join("\n");
	expect(spent).toMatch(/anthropic +plan/);
	expect(spent).toMatch(/openai +\$0\.50/);
});

test("one row stays empty above the usage at the foot, however full the panel is", () => {
	const files = Array.from({ length: 9 }, (_, i) => ` M src/file${i}.ts`);
	const f = facts({ view: run(), steps: steps(6, 2), repo: { branch: "main", files, unchecked: 0 } });
	for (let height = 14; height < 40; height++) {
		const { text } = draw(f, height);
		const at = text.findIndex((l) => l.includes("Context"));
		expect(at).toBeGreaterThan(0);
		expect(text[at - 1]!.trim()).toBe("");
	}
});

test("screenshots of the work: how many, what the newest shows, and a way to the board", () => {
	const opened: string[] = [];
	const { rows, text } = draw(facts({ view: run({ looks: { count: 3, newest: ".atlas/.run/looks/03-empty_state.png" } }) }), 42, opened);
	const y = text.findIndex((l) => l.includes("Looks"));
	expect(text[y]).toMatch(/Looks +3 pictures/);
	expect(text[y + 1]).toContain("Empty state");
	rows[y]!.click(text[y]!.indexOf("Looks"));
	expect(opened).toEqual(["atlas"]);
	expect(draw(facts({ view: run() })).text.join("")).not.toContain("Looks");
});

test("a loop can be paused, taken up again and ended from the panel", () => {
	const loop = { status: "running", round: 2, max: 10, last: { exit: 1, said: "FAILED (failures=1)" } };
	for (const [status, words, command] of [["running", "Pause", "atlas-loop pause"], ["running", "End the loop", "atlas-loop stop"], ["paused", "Resume the loop", "atlas-loop resume"]] as const) {
		const opened: string[] = [];
		const { rows, text } = draw(facts({ view: run({ loop: { ...loop, status } }) }), 42, opened);
		expect(text.join("\n")).toMatch(status === "paused" ? /Loop +paused/ : /Loop +round 2 of 10/);
		const y = text.findIndex((l) => l.includes(words));
		rows[y]!.click(text[y]!.indexOf(words));
		expect(opened).toEqual([command]);
	}
});

test("one line says the most important part where there is no panel, and loses the least of it first", () => {
	const f = facts({ view: run(), steps: steps(6, 3), proof: { state: "unproven", files: ["a"], check: "" } });
	const line = (width: number) => Bun.stripANSI(summaryRow(f, width, lib, () => () => {})!.line);
	expect(line(110)).toMatch(/Working {2}Fix the totals .*3 of 6 {2}Not checked {2}1:15/);
	for (const width of [20, 30, 50, 80]) expect(Bun.stringWidth(line(width))).toBeLessThanOrEqual(width);
	expect(line(20)).toContain("Working");
	expect(summaryRow(facts(), 100, lib, () => undefined)).toBeUndefined();
});

test("the panel never takes more than a third of the window, and none of a narrow one", () => {
	expect([80, 117].map(sideWidth)).toEqual([0, 0]);
	for (const columns of [118, 150, 200, 400]) expect(sideWidth(columns) / columns).toBeLessThan(0.34);
	expect([0, 59, 60, 3600, 90_000].map((s) => ago(1000, 1000 + s * 1000))).toEqual(["just now", "just now", "1m ago", "1h ago", "1d ago"]);
});

test("without color a meter's empty part is thinner, and plain ASCII means ASCII", () => {
	const f = facts({ view: run(), steps: steps(4, 2), agents: [{ name: "a", doing: "Reading", secs: 1 }], proof: { state: "proven", files: ["app.py"], check: "bun test" } });
	can({ TERM: "xterm-256color", NO_COLOR: "1" });
	expect(draw(f).text.join("\n")).toContain(`${"━".repeat(18)}${"─".repeat(18)}`);
	can({ TERM: "xterm-256color", NO_COLOR: "1", ATLAS_ASCII: "1" });
	const all = draw(f).text.join("\n");
	expect(all).toContain(`${"=".repeat(18)}${"-".repeat(18)}`);
	expect(all).not.toMatch(/[^\x00-\x7f]/);
});
