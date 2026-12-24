import { afterAll, beforeEach, expect, test } from "bun:test";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { commandsOf, deckScreen, finishDeck, groupOf, groupsOf, noteUse, readStore, registerDeck, search, setStorePath, sortCommands, togglePin, type Choice } from "./deck.ts";
import * as stub from "./tui-stub.ts";

const dir = mkdtempSync(join(tmpdir(), "atlas-deck-"));
let n = 0;
beforeEach(() => setStorePath(join(dir, `${n++}.json`)));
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

function open(columns: number, seed?: string, rows = 40) {
	const chosen: (Choice | undefined)[] = [];
	const width = Math.min(120, Math.floor(columns * 0.9)) - 4;
	const screen = deckScreen({ tui, commands: commands(), size: () => ({ rows, columns }), done: (c) => void chosen.push(c), seed });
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
	expect(groupsOf(all, "used", readStore()).map((g) => g.name)).toEqual(["Session", "Model and settings", "Atlas", "Agents and review", "Skills", "Prompts", "tasks"]);
	noteUse("/new");
	togglePin("deploy");
	expect(groupsOf(all, "used", readStore()).slice(0, 2).map((g) => [g.name, g.commands.map((c) => c.name)])).toEqual([["Frequent", ["new"]], ["Pinned", ["deploy"]]]);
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
			expect(out.length + 2).toBeLessThanOrEqual(Math.max(10, Math.floor(rows * 0.7)));
			for (const line of out) expect(stub.visibleWidth(line)).toBeLessThanOrEqual(width);
			expect(out.join("\n")).toContain("Session");
			expect(out.at(-1)).toContain("enter run");
		}
	});

	test(`mouse at ${columns} columns: group, select, run, sort`, () => {
		const h = open(columns);
		if (columns < 90) h.click("Model and settings 2");
		else h.click("Model and settings");
		h.click("  settings Open");
		expect(h.chosen).toEqual([]);
		h.click("> settings");
		expect(h.chosen).toEqual([{ name: "settings", insert: false }]);
		h.click("sort: most used");
		expect(h.lines()[0]).toContain("sort: A-Z");
		h.click("esc");
		expect(h.chosen.at(-1)).toBeUndefined();
		expect(h.chosen.length).toBe(2);
	});
}

test("keys: typing searches, esc clears then closes, enter inserts a required argument, pin persists", () => {
	const h = open(100);
	h.type("task");
	expect(h.lines().join("\n")).toContain("1 found");
	expect(h.lines().at(-1)).not.toContain("group");
	h.press("enter");
	expect(h.chosen).toEqual([{ name: "tasks", insert: true }]);
	h.press("ctrl+p");
	expect(readStore().pins).toEqual(["tasks"]);
	h.press("escape");
	expect(h.chosen.length).toBe(1);
	h.press("escape");
	expect(h.chosen.length).toBe(2);
});

test("empty search shows no key that does nothing", () => {
	const h = open(100, "/zzzz");
	expect(h.lines().join("\n")).toContain('Nothing matches "zzzz"');
	expect(h.lines().at(-1)!.trim()).toBe("esc clear");
});

test("arrows, wheel and left/right move", () => {
	const h = open(100);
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
