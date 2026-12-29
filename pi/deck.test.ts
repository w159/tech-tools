import { afterAll, beforeEach, expect, test } from "bun:test";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { commandsOf, deckScreen, finishDeck, groupOf, groupsOf, match, noteUse, readStore, registerDeck, search, setStorePath, sortCommands, togglePin, type Choice } from "./deck.ts";
import { can } from "./look.ts";
import * as stub from "./tui-stub.ts";

const dir = mkdtempSync(join(tmpdir(), "atlas-deck-"));
let n = 0;
beforeEach(() => {
	can(process.env);
	setStorePath(join(dir, `${n++}.json`));
});
afterAll(() => {
	setStorePath(undefined);
	rmSync(dir, { recursive: true, force: true });
});

const KEYS: Record<string, string> = { escape: "\x1b", enter: "\r", tab: "\t", up: "\x1b[A", down: "\x1b[B", left: "\x1b[D", right: "\x1b[C", backspace: "\x7f", "ctrl+e": "\x05", "ctrl+p": "\x10", "ctrl+c": "\x03", end: "\x1b[F", home: "\x1b[H" };
const tui = { ...stub, matchesKey: (data: string, key: string) => data === KEYS[key], decodePrintableKey: () => undefined };
const plain = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");

const item = (value: string, description = "") => ({ value, label: value, description });
const info = (name: string, source: string, pkg: string, path = "/x/index.ts") => ({ name, source, sourceInfo: { source: pkg, path, scope: "user" } });
const ITEMS = [
	item("model", "<provider/model> — Select model (opens selector UI)"),
	item("new", "Start a new session"),
	item("settings", "Open settings menu"),
	item("atlas-panel", "[u] The Atlas panel"),
	item("review", "[u:npm:pi-checks] Look over the diff"),
	item("tasks", "[u:npm:pi-tasks] Manage the <id> of a task"),
	item("skill:pdf", "Read PDF files"),
	item("deploy", "Ship it to production"),
	item("deploy", "duplicate"),
];
const INFOS = [info("atlas-panel", "extension", "local", "/r/atlas/pi/index.ts"), info("review", "extension", "npm:pi-checks"), info("tasks", "extension", "npm:@acme/pi-tasks@1.2.0"), info("skill:pdf", "skill", "auto"), info("deploy", "prompt", "local")];
const commands = () => commandsOf(ITEMS, INFOS);

function open(columns: number, seed?: string, rows = 40, list = commands()) {
	const chosen: (Choice | undefined)[] = [];
	const width = Math.min(120, Math.floor(columns * 0.9)) - 4;
	const screen = deckScreen({ tui, commands: list, size: () => ({ rows, columns }), done: (c) => void chosen.push(c), seed });
	const lines = () => screen.render(width).map(plain);
	const click = (text: string) => {
		const all = lines();
		const y = all.findIndex((l) => l.includes(text));
		expect(y).toBeGreaterThanOrEqual(0);
		screen.handleMouse({ type: "click", button: "left", x: stub.visibleWidth(all[y].slice(0, all[y].indexOf(text))), y });
	};
	const type = (text: string) => screen.handleInput(text);
	const press = (key: string) => screen.handleInput(KEYS[key]);
	return { screen, chosen, lines, click, type, press, width };
}

test("groups: one home per command, short package names, no duplicates or empty groups", () => {
	const all = commands();
	expect(all.map((c) => c.name)).toEqual(["model", "new", "settings", "atlas-panel", "review", "tasks", "skill:pdf", "deploy"]);
	expect(Object.fromEntries(all.map((c) => [c.name, c.group]))).toEqual({ model: "Model and settings", new: "Session", settings: "Model and settings", "atlas-panel": "Atlas", review: "Agents and review", tasks: "tasks", "skill:pdf": "Skills", deploy: "Prompts" });
	expect(groupOf("x", info("x", "extension", "git:github.com/a/cool-tools.git@v1"))).toBe("cool-tools");
	expect(groupsOf(all, "used", readStore()).map((g) => g.name)).toEqual(["All", "Session", "Model and settings", "Atlas", "Agents and review", "Skills", "Prompts", "tasks"]);
	noteUse("/new");
	togglePin("deploy");
	expect(groupsOf(all, "used", readStore()).slice(1, 3).map((g) => [g.name, g.commands.map((c) => c.name)])).toEqual([["Frequent", ["new"]], ["Pinned", ["deploy"]]]);
});

test("hint and required argument come from the description", () => {
	const by = Object.fromEntries(commands().map((c) => [c.name, c]));
	expect([by.model.hint, by.model.desc, by.model.required]).toEqual(["<provider/model>", "Select model (opens selector UI)", false]);
	expect([by.tasks.desc, by.tasks.required]).toEqual(["Manage the <id> of a task", true]);
	expect(commandsOf([item("a", "[name] — optional"), item("b", "<name> — needed")], []).map((c) => c.required)).toEqual([false, true]);
});

test("search: prefix, then substring, then fuzzy name, then description or group", () => {
	const list = commandsOf([item("xplan", ""), item("plan", ""), item("p-l-a-n", ""), item("other", "a plan here"), item("none", "")], []);
	expect(search(list, "plan", "az", readStore()).map((m) => m.command.name)).toEqual(["plan", "xplan", "p-l-a-n", "other"]);
	// "kill" sits inside every "skill:" prefix, which says nothing about the command
	expect(match({ ...commands()[0], name: "skill:pdf", desc: "" }, "kill")).toBeUndefined();
	expect(match({ ...commands()[0], name: "skill:pdf", desc: "" }, "skill:p")?.tier).toBe(4);
	expect(match({ ...commands()[0], name: "skill:pdf", desc: "Reads many skills", group: "Skills" }, "kill")).toBeUndefined();
	expect(match({ ...commands()[0], name: "skill:pdf", desc: "Reads many skills", group: "Skills" }, "ski")?.desc).toEqual([]);
	expect(search(commands(), "pdf", "az", readStore())[0]).toMatchObject({ tier: 4, name: [6, 7, 8] });
	expect(search(commands(), "session", "az", readStore()).map((m) => m.command.name)).toEqual(["new"]);
});

test("sort: most used then A-Z, A-Z, source", () => {
	noteUse("/tasks 3", 1000);
	noteUse("tasks", 5000);
	noteUse("/new", 1000);
	const names = (sort: "used" | "az" | "source") => sortCommands(commands(), sort, readStore()).map((c) => c.name);
	expect(names("used").slice(0, 3)).toEqual(["tasks", "new", "atlas-panel"]);
	expect(names("az")[0]).toBe("atlas-panel");
	expect(names("source").slice(0, 3)).toEqual(["model", "new", "settings"]);
});

test("store: corrupt file is empty, repeats within a second count once, paths are not commands", () => {
	const file = join(dir, "corrupt.json");
	writeFileSync(file, "{not json");
	setStorePath(file);
	expect(readStore()).toEqual({ uses: {}, pins: [] });
	noteUse("/new", 10_000);
	noteUse("new", 10_200);
	noteUse("/Users/me/file", 20_000);
	expect(readStore().uses).toEqual({ new: { count: 1, last: 10_000 } });
	expect(existsSync(`${file}.${process.pid}.tmp`)).toBe(false);
});

for (const columns of [60, 100, 160]) {
	test(`draws inside the box at ${columns} columns`, () => {
		for (const rows of [16, 40, 80]) {
			const { lines, width } = open(columns, undefined, rows);
			const out = lines();
			expect(out.length + 4).toBeLessThanOrEqual(Math.max(12, Math.floor(rows * 0.8)));
			for (const line of out) expect(stub.visibleWidth(line)).toBeLessThanOrEqual(width);
			expect(out.join("\n")).toContain("Session");
			expect(out.at(-1)).toMatch(/Run .*Edit first .*Pin/);
		}
	});

	test(`mouse at ${columns} columns: group, select, run, sort`, () => {
		const h = open(columns);
		if (columns < 90) h.click("Model and settings 2");
		else h.click("Model and settings");
		h.click("settings  ");
		expect(h.chosen).toEqual([]);
		h.click("▌ settings");
		expect(h.chosen).toEqual([{ name: "settings", insert: false }]);
		h.click("Most used");
		expect(h.lines()[0]).toContain("A to Z");
		h.click("Edit first");
		expect(h.chosen.at(-1)).toMatchObject({ insert: true });
		h.click("Pin");
		expect(readStore().pins).toHaveLength(1);
		h.click("Unpin");
		expect(readStore().pins).toEqual([]);
	});
}

test.each([60, 100, 160])("with icons at %p columns: the buttons have them, stay inside, and act from end to end", (columns) => {
	can({ TERM_PROGRAM: "ghostty", TERM: "xterm-ghostty" });
	const h = open(columns);
	const foot = "\ue0b6Run\ue0b4 \ue0b6\uf040  Edit first\ue0b4  \uf08d  Pin "; // Pin has no fill, so blanks for ends
	expect(h.lines().at(-1)).toContain(foot);
	for (const line of h.lines()) expect(stub.visibleWidth(line)).toBeLessThanOrEqual(h.width);
	const y = h.lines().length - 1;
	const from = stub.visibleWidth(h.lines()[y]!.slice(0, h.lines()[y]!.indexOf(foot)));
	const press = (x: number) => h.screen.handleMouse({ type: "click", button: "left", x: from + x, y });
	const does = [...foot].map((_, x) => {
		h.chosen.length = 0;
		const pins = readStore().pins.length;
		press(x);
		const pinned = readStore().pins.length !== pins;
		if (pinned) togglePin(readStore().pins[0]!); // as it was
		return pinned ? "p" : h.chosen[0] ? (h.chosen[0].insert ? "e" : "r") : "-";
	});
	expect(does.join("")).toBe(`${"r".repeat(5)}-${"e".repeat(15)}-${"p".repeat(8)}`);
});

test("keys: typing searches, esc clears then closes, enter inserts a required argument, pin persists", () => {
	const h = open(100);
	h.type("task");
	expect(h.lines().join("\n")).toContain("1 found");
	expect(h.lines().at(-1)).toContain("Write it out"); // it needs an argument, so it is not run as it is
	h.press("enter");
	expect(h.chosen).toEqual([{ name: "tasks", insert: true }]);
	h.press("ctrl+p");
	expect(readStore().pins).toEqual(["tasks"]);
	h.press("escape");
	expect(h.chosen.length).toBe(1);
	h.press("escape");
	expect(h.chosen.length).toBe(2);
});

test("a whole name and a space goes on in the prompt, where the rest of the command is typed", () => {
	const h = open(100);
	const name = commands()[0]!.name;
	for (const key of `${name} `) h.type(key);
	expect(h.chosen).toEqual([{ name, insert: true }]);
	const other = open(100);
	for (const key of "no such command") other.type(key);
	expect(other.chosen).toEqual([]);
});

test("an empty search offers nothing to press", () => {
	const h = open(100, "/zzzz");
	expect(h.lines().join("\n")).toContain('Nothing matches "zzzz"');
	expect(h.lines().at(-1)!.trim()).toBe("");
});

test("arrows, wheel and left/right move", () => {
	const h = open(100);
	h.press("right"); // All -> Session
	h.press("right");
	h.press("down");
	h.press("ctrl+e");
	expect(h.chosen).toEqual([{ name: "settings", insert: true }]);
	h.screen.handleMouse({ type: "wheel", button: "none", x: 0, y: 0, wheelDelta: -1 });
	h.press("enter");
	expect(h.chosen.at(-1)).toEqual({ name: "model", insert: false });
});

test("running keeps the draft; inserting puts it behind the command", () => {
	const run = (text: string, choice: Choice, ok = true) => {
		let editor = text;
		const sent: string[] = [];
		finishDeck({ ui: { getEditorText: () => editor, setEditorText: (t: string) => void (editor = t) } }, choice, (line) => (ok ? (sent.push(line), true) : false));
		return [editor, sent];
	};
	expect(run("fix the bug", { name: "new", insert: false })).toEqual(["fix the bug", ["/new"]]);
	expect(run("/ne", { name: "new", insert: false })).toEqual(["", ["/new"]]);
	expect(run("fix the bug", { name: "tasks", insert: true })).toEqual(["/tasks fix the bug", []]);
	expect(run("", { name: "new", insert: false }, false)).toEqual(["/new ", []]);
});

test("register: command and shortcut, nothing in a worker or when knobbed off", () => {
	const saved = { ...process.env };
	const register = () => {
		const names: string[] = [];
		registerDeck({ on: () => {} }, { registerCommand: (c: string) => names.push(c), registerShortcut: (k: string) => names.push(k) });
		return names;
	};
	try {
		delete process.env.ATLAS_PI_WORKER;
		delete process.env.ATLAS_PI_DECK;
		process.env.ATLAS_HOME = dir;
		expect(register()).toEqual(["deck", "ctrl+alt+k"]);
		process.env.ATLAS_PI_DECK = "off";
		expect(register()).toEqual([]);
		delete process.env.ATLAS_PI_DECK;
		process.env.ATLAS_PI_WORKER = "1";
		expect(register()).toEqual([]);
	} finally {
		process.env = saved;
	}
});

const screenText = (h: ReturnType<typeof open>) => h.lines().join("\n");

test("All holds every command and opens first until something is used or pinned", () => {
	const all = groupsOf(commands(), "used", readStore())[0];
	expect([all.name, all.commands.length]).toEqual(["All", 8]);
	const fresh = open(100);
	fresh.press("enter");
	expect(fresh.chosen).toEqual([{ name: "atlas-panel", insert: false }]);
	noteUse("/new");
	const used = open(100);
	used.press("enter");
	expect(used.chosen).toEqual([{ name: "new", insert: false }]);
});

for (const columns of [60, 160]) {
	test(`a search hides the groups without a match at ${columns} columns`, () => {
		const h = open(columns);
		h.type("pdf");
		expect(screenText(h)).toContain("Skills");
		expect(screenText(h)).not.toContain("Session");
		expect(screenText(h)).not.toContain("Prompts");
	});

	test(`height follows the content and does not shrink on arrows at ${columns} columns`, () => {
		const list = commandsOf([item("a", "Short"), item("b", "A long description. ".repeat(12))], []);
		const h = open(columns, undefined, 46, list);
		const first = h.lines().length;
		expect(first).toBeLessThan(20);
		h.press("down");
		const tall = h.lines().length;
		h.press("up");
		expect(h.lines().length).toBe(tall);
		h.type("a");
		h.lines(); // the app draws after every key
		h.press("escape");
		expect(h.lines().length).toBe(first);
	});
}

test("names are cut at 28 cells so descriptions line up", () => {
	const list = commandsOf([item("a", "First one"), item("b".repeat(40), "Second one")], []);
	const rows = open(160, undefined, 40, list).lines();
	const first = rows.find((l) => l.includes("First one"))!;
	const second = rows.find((l) => l.includes("Second one"))!;
	expect(second.indexOf("Second one")).toBe(first.indexOf("First one"));
	expect(second).toContain(`${"b".repeat(27)}…`);
});

test("From is built-in, the package, or a one-line skill path", () => {
	const path = join(homedir(), ".pi/agent/git/github.com/somebody/a-very-long-repository-name/plugins/deeply/nested/skills/pdf/SKILL.md");
	const list = commandsOf([item("skill:pdf", "Read PDF files")], [info("skill:pdf", "skill", "auto", path)]);
	expect(list[0].from).toBe(`skill ~${path.slice(homedir().length)}`);
	expect(Object.fromEntries(commands().map((c) => [c.name, c.from]))).toMatchObject({ model: "built-in", review: "checks", tasks: "tasks", deploy: "prompt /x/index.ts" });
	const rows = open(160, undefined, 40, list).lines();
	const at = rows.findIndex((l) => l.includes("From skill ~/"));
	expect(rows[at]).toContain("…");
	expect(rows[at]).toContain("SKILL.md");
	expect(rows[at + 1]?.split("│").at(-1)?.includes("SKILL")).toBeFalsy();
});

test("the argument hint comes out of the description, and an empty one is not shown", () => {
	const [kill, plain_] = commandsOf([item("kill", "Stop a running background task: /kill <id>"), item("plain", "Does a thing")], []);
	expect([kill.hint, kill.desc, kill.required]).toEqual(["<id>", "Stop a running background task", true]);
	expect(commands().find((c) => c.name === "tasks")!.hint).toBe("<id>");
	expect(screenText(open(160, undefined, 40, [kill]))).toContain("Takes <id>, needed");
	expect(screenText(open(160, undefined, 40, [plain_]))).not.toContain("Takes");
});

test("use count and last use show only after a first use", () => {
	expect(screenText(open(160))).not.toContain("Never used");
	noteUse("/new");
	expect(screenText(open(160))).toContain("Used once, last just now");
});
