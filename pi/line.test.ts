import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { lstatSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { filled, ITEMS, layout, moved, sampleFacts } from "./line.ts";
import { fromPreset, type Item, type LineConfig, loadLine, MOTIONS, PRESETS, readLine, saveLine } from "./line-config.ts";
import { can } from "./look.ts";
import { textWidth } from "../plugins/atlas/mod/ui/width.ts";

const COLOR = { TERM_PROGRAM: "ghostty", TERM: "xterm-ghostty", LANG: "en_US.UTF-8" };
beforeEach(() => void can({ ...COLOR, ATLAS_GLYPHS: "off" }));
afterEach(() => void can(process.env));

const act = () => {};
const full = (over = {}) => sampleFacts({ optimize: { label: "Optimize", state: "ready", act }, original: { label: "First words", state: "undo", act }, toggle: { act, open: false }, alert: "The reply has no Atlas header", notes: ["lint: 3 warnings", "調査担当🧑‍🚀é"], session: "refund work", busy: true, runMs: 83_000, tools: 12, ...over });
const text = (config: LineConfig, width: number, facts = full(), room = {}) => layout(config, facts, width, textWidth, { tall: true, ...room }).rows.map((r) => Bun.stripANSI(r.line));
const one = (...items: (Partial<Item> & { id: string })[]): LineConfig => ({ ...fromPreset("atlas"), margin: 0, rows: [{ gap: 2, sep: "", items: items.map((i) => ({ zone: "left", narrow: "drop", leave: 5, icon: "none", ...i })) }] });

describe("layout", () => {
	for (const env of [{ ...COLOR }, { ...COLOR, ATLAS_GLYPHS: "off" }, { ATLAS_ASCII: "1" }, { NO_COLOR: "1" }])
		test.each(PRESETS.map((p) => p.id))(`preset %s never breaks out of its width (${JSON.stringify(env)})`, (id) => {
			can(env);
			for (const facts of [full(), full({ project: "調査担当".repeat(20), branch: "feature/".repeat(12), model: "M".repeat(90) }), sampleFacts({ project: "", branch: "", usage: { meters: [], spent: "", tokens: "", spend: { rows: [], tokens: 0, label: "" } as any } })])
				for (let width = 1; width <= 220; width += width < 40 ? 1 : 7)
					for (const line of text(fromPreset(id), width, facts)) {
						expect([id, width, textWidth(line) <= width]).toEqual([id, width, true]);
						if ("ATLAS_ASCII" in env) expect(line.replace(/[調査担当🧑‍🚀é]/gu, "")).toMatch(/^[\x20-\x7e]*$/);
					}
		});

	test("narrow, medium and wide keep what the owner ranked first", () => {
		const config = fromPreset("minimal");
		const facts = full({ alert: "", optimize: undefined, original: undefined });
		expect(text(config, 24, facts)[0]).toMatch(/Opus/);
		expect(text(config, 24, facts)[0]).not.toMatch(/my-project|main/);
		expect(text(config, 60, facts)[0]).toMatch(/my-project.*38%.*Opus/);
		expect(text(config, 160, facts)[0]).toMatch(/my-project +main.*38% context +\$1\.20 spent +Opus $/);
	});

	test("shorten, drop, wrap and keep each do what they say", () => {
		const facts = full({ project: "a-long-project-name", branch: "a-long-branch-name" });
		const both = (narrow: Item["narrow"]) => text(one({ id: "project", narrow: "keep", leave: 0 }, { id: "branch", narrow, leave: 9 }), 30, facts);
		expect(both("shorten")).toEqual(["a-long-project-name  a-long-b…"]);
		expect(both("drop")).toEqual(["a-long-project-name"]);
		expect(both("wrap")).toEqual(["a-long-project-name", "a-long-branch-name"]);
		expect(both("keep")[0]).toContain("a-long-project-name  ");
	});

	test("order, position, a fixed width and the words' place in it", () => {
		expect(text(one({ id: "effort" }, { id: "branch", zone: "center" }, { id: "model", zone: "right" }), 41)).toEqual([`high effort${" ".repeat(7)}main${" ".repeat(15 - 1)} Opus`]);
		expect(text(one({ id: "branch", width: 10 }, { id: "model", width: 10, text: "right" }), 40)[0]!.trimEnd()).toBe("main              Opus");
		expect(text(one({ id: "model" }, { id: "branch" }), 40)).toEqual(["Opus  main"]);
		expect(text(one({ id: "model" }, { id: "branch", hide: true }), 40)).toEqual(["Opus"]);
	});

	test("fixed columns line up under each other", () => {
		const rows = text(fromPreset("columns"), 160);
		expect(rows).toHaveLength(3);
		expect(new Set(rows.map((r) => r.indexOf("│"))).size).toBe(1);
	});

	test("a small window has the first row only", () => {
		expect(layout(fromPreset("atlas"), full(), 160, textWidth, { tall: false }).rows).toHaveLength(1);
		expect(text(fromPreset("everything"), 40, full(), { most: 3 })).toHaveLength(3);
	});

	test("a click reaches the item under it, and in the settings it names the item", () => {
		let ran = "";
		const facts = full({ run: (c: string) => () => void (ran = c) });
		const config = one({ id: "branch" }, { id: "model", zone: "right" });
		layout(config, facts, 40, textWidth, { tall: true }).rows[0]!.click(38);
		expect(ran).toBe("model");
		layout(config, facts, 40, textWidth, { tall: true, pick: (id) => void (ran = `picked ${id}`), mark: "model" }).rows[0]!.click(1);
		expect(ran).toBe("picked branch");
	});
});

describe("cost", () => {
	const spend = (label: string) => ({ ...sampleFacts().usage, spent: label });
	test.each(["plan", "cost unknown", "$1.20 + unknown"])("%s is shown as it is, never as a number spent", (label) => {
		expect(text(one({ id: "cost" }), 60, full({ usage: spend(label) }))).toEqual([label]);
	});
	test("where the spend table has no room the cost is said elsewhere, once, in every layout that has it", () => {
		const facts = full({ alert: "", notes: [], busy: false });
		for (const id of ["atlas", "classic"])
			for (let width = 60; width <= 200; width++) expect([id, width, text(fromPreset(id), width, facts).join("\n").split("$1.20").length - 1]).toEqual([id, width, 1]);
	});
	test("an own text with {cost} says the same as the item", () => {
		expect(filled("{model}: {cost} {nope}", full({ usage: spend("plan") }))).toBe("Opus: plan {nope}");
	});
});

describe("look", () => {
	test("an icon is the font's, a plain sign without it, the owner's when set, or none", () => {
		const config = one({ id: "model", icon: undefined }, { id: "branch", icon: "*" }, { id: "effort" });
		expect(text(config, 80)).toEqual(["◆ Opus  * main  high effort"]);
		can(COLOR);
		expect(text(config, 80)).toEqual(["\uf2db  Opus  * main  high effort"]);
		can({ ATLAS_ASCII: "1" });
		expect(text(config, 80)).toEqual(["Opus  * main  high effort"]);
	});

	test.each(MOTIONS.filter((m) => m !== "none"))("%s moves while the agent works, keeps its cells, and stops", (motion) => {
		const config = one({ id: "project", motion });
		const frame = (now: number, busy: boolean, c = config) => layout(c, full({ now, busy }), 60, textWidth, { tall: true });
		const seen = new Set(Array.from({ length: 12 }, (_, i) => frame(1000 + i * 250, true).rows[0]!.line));
		expect(seen.size).toBeGreaterThan(1);
		expect(new Set([...seen].map((l) => textWidth(Bun.stripANSI(l)))).size).toBe(1);
		expect(frame(1000, true).moving).toBe(true);
		expect(frame(1000, false).moving).toBe(false);
		expect(frame(1000, false, one({ id: "project", motion, always: true })).moving).toBe(true);
		expect(frame(1000, true, { ...config, motion: false }).moving).toBe(false);
		can({ ...COLOR, ATLAS_REDUCED_MOTION: "1" });
		expect(frame(1000, true).moving).toBe(false);
	});

	test("an emoji of several code points is not torn apart by an animation", () => {
		expect(moved([{ text: "a🧑‍🚀b" }], "rainbow", 0).map((s) => s.text)).toEqual(["a", "🧑‍🚀", "b"]);
	});

	test("every item says something with full facts, and has a name and a group", () => {
		const facts = full({ usage: { ...sampleFacts().usage, spend: { ...sampleFacts().usage.spend, rows: [] } } });
		for (const id of Object.keys(ITEMS)) expect([id, text(one({ id, narrow: "keep" }), 200, facts).join("").trim().length > 0]).toEqual([id, true]);
	});
});

describe("own items", () => {
	const custom: LineConfig["custom"] = [
		{ id: "my-1", kind: "prompt", label: "Review", run: "Review the diff" },
		{ id: "my-2", kind: "text", label: "on {branch}", run: "" },
		{ id: "my-3", kind: "output", label: "k8s", run: "kubectl config current-context", every: 60 },
	];
	test("a button is pressed, a text fills its fields, an output shows its line", () => {
		const pressed: string[] = [];
		const config = { ...one({ id: "my-1" }, { id: "my-2" }, { id: "my-3" }), custom };
		const facts = full({ press: (own: any) => void pressed.push(own.run), outputs: new Map([["my-3", "prod\x1b[2J"]]) });
		expect(text(config, 80, facts)[0]!.trim()).toMatch(/^Review +on main +prod$/);
		layout(config, facts, 80, textWidth, { tall: true }).rows[0]!.click(2);
		expect(pressed).toEqual(["Review the diff"]);
	});
});

describe("the file", () => {
	const dir = mkdtempSync(join(tmpdir(), "line-"));
	test("every preset survives a save and a load", () => {
		for (const { id } of PRESETS) {
			const file = join(dir, `${id}.json`);
			saveLine(fromPreset(id), file);
			expect(loadLine(file)).toEqual({ config: fromPreset(id) });
		}
	});
	test("anything unusable in it becomes a usable layout", () => {
		for (const raw of [null, 1, [], {}, { rows: [] }, { rows: "x" }, { rows: [{ items: [{ id: 4 }, null, { id: "model", leave: 99, zone: "up", ink: "red;", icon: "\x1b[2J", width: 1e9, motion: "x" }, { id: "model" }] }], cells: -1, bar: "?", custom: [{ id: "model", kind: "shell", run: "x" }, 5] }]) {
			const config = readLine(raw);
			expect(config.rows.length).toBeGreaterThan(0);
			for (const line of text(config, 50)) expect(textWidth(line)).toBeLessThanOrEqual(50);
		}
		const { rows, custom } = readLine({ rows: [{ items: [{ id: "model", leave: 99, zone: "up", ink: "red;", icon: "\x1b[2J" }, { id: "model" }] }], custom: [{ id: "model", kind: "shell", label: "x", run: "x" }] });
		expect(rows[0]!.items).toEqual([{ id: "model", leave: 9, zone: "left", narrow: "drop" }]);
		expect(custom).toEqual([]); // an own item cannot take the name of a built-in one
	});
	test("a file that is not JSON is reported and kept aside before it is written over", () => {
		const file = join(dir, "broken.json");
		writeFileSync(file, "{ my layout");
		expect(loadLine(file).bad).toContain("not valid JSON");
		saveLine(fromPreset("pills"), file);
		expect(readFileSync(`${file}.unreadable`, "utf8")).toBe("{ my layout");
		expect(loadLine(file).config.preset).toBe("pills");
	});
});

test("words from outside cannot send the terminal a command", () => {
	const evil = "a\x1b]52;c;aGk=\x07b\x1b[2J\u202ec";
	const facts = full({ commit: evil, session: evil, host: evil, project: evil, branch: evil, outputs: new Map([["my-x", evil]]) });
	const rows = layout(one({ id: "commit" }, { id: "session" }, { id: "host" }, { id: "project" }, { id: "branch" }), facts, 200, textWidth, { tall: true }).rows.map((r) => r.line).join("");
	expect(rows).not.toMatch(/\x1b\]|\x07|\x1b\[2J/);
	expect(Bun.stripANSI(rows)).toContain("abc");
});

test("tabs and line breaks from outside stay on one row", () => {
	const facts = full({ project: "a\tb\nc", branch: "x\ny" });
	for (const { line } of layout(one({ id: "project" }, { id: "branch" }), facts, 200, textWidth, { tall: true }).rows) expect(Bun.stripANSI(line)).not.toMatch(/[\t\n]/);
});

test("a layout file that is a link stays one", () => {
	const dir = mkdtempSync(join(tmpdir(), "atlas-link-"));
	writeFileSync(join(dir, "real.json"), "{}");
	symlinkSync(join(dir, "real.json"), join(dir, "link.json"));
	saveLine(fromPreset("pills"), join(dir, "link.json"));
	expect(lstatSync(join(dir, "link.json")).isSymbolicLink()).toBe(true);
	expect(loadLine(join(dir, "real.json")).config.preset).toBe("pills");
	rmSync(dir, { recursive: true });
});

describe("the two-column grid", () => {
	const none = (label: string, provider = "anthropic") => sampleFacts({ provider, usage: { meters: [], spent: "", tokens: "", spend: { rows: [], tokens: 0, cost: 0, label, active: label === "plan" ? "plan" : "billed", cachePct: 0 } } as any });
	test.each(["classic", "atlas", "everything"])("%s: three meters beside the session and each provider", (id) => {
		const rows = text(fromPreset(id), 150, sampleFacts()).filter((r) => r.includes("│"));
		expect(rows).toHaveLength(3);
		expect(new Set(rows.map((r) => textWidth(r.split("│")[0]!))).size).toBe(1);
		expect(rows[0]).toMatch(/38%.*│.*[Ss]ession/);
		expect(rows[1]).toMatch(/42%.*│.*anthropic/);
		expect(rows[2]).toMatch(/78%.*│.*openrouter/);
	});
	test.each(["classic", "atlas"])("%s: the grid is there before anything was used, without a made-up figure", (id) => {
		const rows = text(fromPreset(id), 150, none("plan")).filter((r) => r.includes("│"));
		expect(rows).toHaveLength(3);
		for (const r of rows) expect(r).toContain("--%");
		expect(rows[0]).toMatch(/│.*[Ss]ession +plan/);
		expect(rows[1]).toMatch(/│.*anthropic +plan/);
		expect(rows.join()).not.toContain("$");
	});
	test("classic has the older icons, bars and short words", () => {
		can({ ...COLOR });
		const rows = text(fromPreset("classic"), 150, sampleFacts());
		expect(rows[0]).toMatch(/📁 +my-project.*42m.*👾 +Opus.*high/);
		expect(rows[1]).toMatch(/📚 +ctx +38% ▅+▁+ +76\.0k \/ 200k .*│ +💰 +session/);
		expect(rows[2]).toMatch(/⏳ +5h +42% ▅+▁+ +2h10m .*│ +🔌 +anthropic/);
		expect(rows[3]).toMatch(/📅 +7d +78% ▅+▁+ +3d4h .*│ +🔌 +openrouter/);
	});
});

test("without a model there is no provider row to make up", () => {
	const usage = { meters: [], spent: "", tokens: "", spend: { rows: [], tokens: 0, cost: 0, label: "unknown", active: "unknown", cachePct: 0 } } as any;
	const rows = text(fromPreset("classic"), 150, sampleFacts({ provider: "", model: "no model", usage }));
	expect(rows.join("\n")).not.toMatch(/🔌|unknown +unknown/);
});
