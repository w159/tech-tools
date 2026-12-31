// The settings dialog, with Pi's real key names and widths, on a home of its own.
import { afterEach, beforeEach, describe, expect, mock, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { piTui, usePi } from "./installed-pi.ts";

await usePi(mock);
const tui = await import(piTui());
const { settingsView } = await import("./settings.ts");
const { TABS } = await import("./settings-pages.ts");
const lineModule = await import("./line.ts");
const { readPiSettings } = await import("./themes.ts");
const { fromPreset, lineFile, lineNow, loadLine, PRESETS, readLine, useLine } = await import("./line-config.ts");

const K = { up: "\x1b[A", down: "\x1b[B", right: "\x1b[C", left: "\x1b[D", tab: "\t", back: "\x1b[Z", enter: "\r", escape: "\x1b", space: " ", bksp: "\x7f", lower: "\x1b[1;2B", higher: "\x1b[1;2A" };
const OWN = "# my own notes\ntheme = light:Day,dark:Mine\nfont-size = 12\nkeybind = ctrl+z=close_surface\n";
const colors = (bg: string, fg: string) => `background = ${bg}\nforeground = ${fg}\n${Array.from({ length: 16 }, (_, i) => `palette = ${i}=#${(i * 0x0f0f0f + 0x101010).toString(16).padStart(6, "0")}`).join("\n")}\n`;
const plain = (text: string) => text.replace(/\x1b\[[0-9;]*m|\x1b_[^\x07]*\x07/g, "");
const oldAgent = process.env.PI_CODING_AGENT_DIR;
let dir: string;
let env: Record<string, string>;
const open: { dispose(): void }[] = [];

beforeEach(() => {
	dir = mkdtempSync(join(tmpdir(), "atlas-set-"));
	for (const d of ["ghostty/themes", "bratty", "agent"]) mkdirSync(join(dir, d), { recursive: true });
	writeFileSync(join(dir, "ghostty/themes/Mine"), colors("#101010", "#ffffff"));
	writeFileSync(join(dir, "ghostty/themes/Night"), colors("#0a0a20", "#eeeeff"));
	writeFileSync(join(dir, "ghostty/themes/Day"), colors("#fafafa", "#222222"));
	writeFileSync(join(dir, "bratty/config"), OWN);
	writeFileSync(join(dir, "agent/settings.json"), JSON.stringify({ theme: "old", packages: ["x"] }));
	env = { HOME: dir, XDG_CONFIG_HOME: dir, GHOSTTY_RESOURCES_DIR: join(dir, "none"), BRATTY_PANE_ID: "1" };
	process.env.PI_CODING_AGENT_DIR = join(dir, "agent");
	useLine(fromPreset("atlas"));
});
afterEach(() => {
	for (const v of open.splice(0)) v.dispose();
	useLine(fromPreset("atlas"));
	rmSync(dir, { recursive: true, force: true });
	if (oldAgent === undefined) delete process.env.PI_CODING_AGENT_DIR;
	else process.env.PI_CODING_AGENT_DIR = oldAgent;
});

function mount(tab = "Layout", o: Record<string, any> = {}) {
	const seen = { done: 0, wrote: "", reloads: 0 };
	let width = 100;
	const v = settingsView({
		tui, tab, rows: () => o.rows ?? 45, redraw() {}, done: () => void seen.done++, ui: { getTheme: (name: string) => ({ name }), setTheme: () => ({ success: true }) },
		write: (text: string) => void (seen.wrote += text), env, slot: "dark", fonts: async () => ["Menlo", "Monaco"], reload: async () => (seen.reloads++, o.answer ?? "done"), facts: o.facts,
	} as any);
	open.push(v);
	const lines = (w = width) => v.render((width = w)).map(plain);
	const mark = () => lines().find((l) => l.startsWith("▌")) ?? "";
	return {
		v, seen, lines, mark,
		text: () => lines().join("\n"),
		press: (...keys: string[]) => { for (const k of keys) { lines(); v.handleInput(k); } },
		type: (text: string) => { for (const c of text) v.handleInput(c); v.handleInput(K.enter); },
		to(name: string) {
			lines();
			v.handleInput("\x1b[H");
			for (let i = 0; i < 200 && !mark().includes(name); i++) v.handleInput(K.down);
			expect(mark()).toContain(name);
		},
		click(text: string, nth = 0) {
			const all = lines();
			const y = all.map((l, i) => (l.includes(text) ? i : -1)).filter((i) => i >= 0)[nth]!;
			expect(y).toBeDefined();
			const x = tui.visibleWidth(all[y]!.slice(0, all[y]!.indexOf(text))) + 1;
			for (const type of ["press", "click"]) v.handleMouse({ type, button: "left", x, y, clickCount: 1 } as any);
		},
	};
}
const saved = () => loadLine(lineFile()).config;
const bratty = () => readFileSync(join(dir, "bratty/config"), "utf8");
const wait = (ms = 0) => new Promise((r) => setTimeout(r, ms));

describe("drawing", () => {
	test("no page is wider than the dialog or changes its height while walking, at any size", () => {
		for (const tab of TABS)
			for (const [w, rows] of [[24, 14], [34, 16], [60, 24], [100, 45], [180, 60]] as const) {
				const h = mount(tab, { rows });
				const tall = h.lines(w).length;
				expect(tall).toBeLessThanOrEqual(Math.max(9, rows - 4));
				for (let i = 0; i < 12; i++) {
					h.press(K.down);
					const lines = h.lines(w);
					expect(Math.max(...lines.map((l) => tui.visibleWidth(l)))).toBeLessThanOrEqual(w);
					expect(lines.length).toBe(tall);
					expect(h.mark()).not.toBe("");
				}
			}
	});
	test("Tab and Shift+Tab go through the pages and come back to the same entry", () => {
		const h = mount();
		h.press(K.down, K.down);
		const at = h.mark();
		h.press(K.tab);
		expect(h.text()).toContain("Search");
		h.press(K.back);
		expect(h.mark()).toBe(at);
	});
});

describe("the statusline", () => {
	test("hide, position and order are saved at once, survive a restart, and Z takes each back", () => {
		const h = mount();
		h.press(K.down);
		const { id } = lineNow().rows[0]!.items[0]!;
		h.press(K.space);
		expect(saved().rows[0]!.items[0]!.hide).toBe(true);
		h.press("z");
		expect(saved().rows[0]!.items[0]!.hide).toBeUndefined();
		h.press(K.lower);
		expect(saved().rows[0]!.items[0]!.id).not.toBe(id);
		expect(saved().rows.flatMap((r) => r.items.map((i) => i.id)).sort()).toEqual(fromPreset("atlas").rows.flatMap((r) => r.items.map((i) => i.id)).sort());
		h.press(K.right);
		const file = saved();
		expect(file.rows.flatMap((r) => r.items).find((i) => i.id === id)!.zone).not.toBe(fromPreset("atlas").rows[0]!.items[0]!.zone);
		// what a new Pi reads
		useLine(fromPreset("atlas"));
		expect(loadLine(lineFile())).toEqual({ config: file });
	});
	test("color, icon and animation of one item; a wrong color is refused and nothing is saved", () => {
		const h = mount();
		h.press(K.down, K.enter);
		const id = lineNow().rows[0]!.items[0]!.id;
		h.to("Color");
		h.press(K.enter);
		h.type("purple");
		expect(h.text()).toContain("Type a color such as #7aa2f7.");
		expect(existsSync(lineFile())).toBe(false);
		h.press(K.escape, K.enter);
		h.type("#7aa2f7");
		h.to("Icon");
		h.press(K.enter);
		h.type("★");
		h.to("Moves");
		h.press(K.right);
		expect(saved().rows[0]!.items.find((i) => i.id === id)).toMatchObject({ ink: "#7aa2f7", icon: "★", motion: "pulse" });
	});
	test("a click selects, a second one opens; the buttons on the dialog work by mouse", () => {
		const h = mount();
		h.click("Style");
		expect(h.text()).toContain("Icon set");
		h.click("Heat colors");
		expect(h.mark()).toContain("Heat colors");
		h.click("Heat colors");
		expect(saved().heat).toBe(!fromPreset("atlas").heat);
		h.click("Undo");
		expect(saved().heat).toBe(fromPreset("atlas").heat);
	});
	test("a button of one's own is made by typing, a shell command is not allowed by itself, and delete removes it everywhere", () => {
		const h = mount("Buttons");
		h.to("Runs a shell command");
		h.press(K.enter);
		h.type("Deploy");
		h.type("make deploy");
		expect(saved().custom).toMatchObject([{ id: "my-deploy", kind: "shell", label: "Deploy", run: "make deploy" }]);
		expect(saved().trusted).toEqual([]);
		expect(saved().rows.some((r) => r.items.some((i) => i.id === "my-deploy"))).toBe(true);
		h.to("Delete it");
		h.press(K.enter);
		expect(saved().custom).toEqual([]);
		expect(saved().rows.some((r) => r.items.some((i) => i.id === "my-deploy"))).toBe(false);
	});
	test("another start layout keeps one's own buttons", () => {
		const h = mount("Buttons");
		h.to("Sends a prompt");
		h.press(K.enter);
		h.type("Review");
		h.type("Review the diff");
		h.press(K.escape, K.back, K.back);
		h.to("Start from");
		h.press(K.right);
		expect(saved().preset).toBe("classic");
		expect(saved().custom).toHaveLength(1);
	});
	test("a file that cannot be written says so and does not throw", () => {
		mkdirSync(lineFile(), { recursive: true });
		const h = mount();
		h.press(K.down, K.space);
		expect(h.text()).toContain("Not saved:");
	});
});

describe("Bratty", () => {
	test("a theme goes to Bratty and Pi, the first write keeps a copy, and the rest of the file stays", async () => {
		const h = mount("Themes");
		h.to("Night");
		expect(h.text()).toContain("git diff"); // the sample in its colors
		expect(bratty()).toBe(OWN); // looking changes nothing
		h.press(K.enter);
		await wait();
		expect(bratty()).toContain("Night");
		for (const line of ["# my own notes", "font-size = 12", "keybind = ctrl+z=close_surface"]) expect(bratty()).toContain(line);
		expect(readFileSync(join(dir, "bratty/config.before-atlas"), "utf8")).toBe(OWN);
		const pi = JSON.parse(readFileSync(join(dir, "agent/settings.json"), "utf8"));
		expect(pi.theme).toContain("atlas-night");
		expect(pi.packages).toEqual(["x"]);
		expect(h.seen.reloads).toBe(1);
		expect(h.seen.wrote).toBe("");
	});
	test("a Bratty that cannot reload: this pane is painted and the key to press is named", async () => {
		const h = mount("Themes", { answer: "old" });
		h.to("Night");
		h.press(K.enter);
		await wait();
		expect(h.seen.wrote).toContain("\x1b]");
		expect(h.text().replace(/\s+/g, " ")).toContain("Shift+Cmd+,");
	});
	test("a setting is written, many steps are one reload, and closing does not lose it", async () => {
		const h = mount("Terminal");
		h.to("Font size");
		h.press(K.right, K.right);
		expect(bratty()).toBe(OWN.replace("font-size = 12", "font-size = 13")); // half a point a step
		expect(h.seen.reloads).toBe(0);
		h.v.dispose();
		await wait();
		expect(h.seen.reloads).toBe(1);
	});
	test("putting the file back takes a second Enter", async () => {
		const h = mount("Terminal");
		h.to("Font size");
		h.press(K.right);
		h.to("Put the file back");
		h.press(K.enter);
		expect(bratty()).not.toBe(OWN);
		h.press(K.enter);
		await wait();
		expect(bratty()).toBe(OWN);
	});
	test("a file included later wins, and the dialog says so instead of writing", () => {
		writeFileSync(join(dir, "bratty/more"), "font-size = 20\n");
		writeFileSync(join(dir, "bratty/config"), `${OWN}config-file = more\n`);
		const h = mount("Terminal");
		h.to("Font size");
		expect(h.mark()).toContain("20");
		h.press(K.right);
		expect(bratty()).toBe(`${OWN}config-file = more\n`);
	});
});

describe("taking back", () => {
	const settings = () => JSON.parse(readFileSync(join(dir, "agent/settings.json"), "utf8"));
	test("Z takes back a theme, a terminal setting and a Pi setting, the newest first", async () => {
		const h = mount("Themes");
		h.to("Night");
		h.press(K.enter);
		h.press(K.tab);
		h.to("Font size");
		h.press(K.right);
		h.to("Copy on select in Pi");
		h.press(K.right);
		expect(settings().fullscreenCopyOnSelect).toBe(false);
		h.press("z");
		expect("fullscreenCopyOnSelect" in settings()).toBe(false);
		expect(bratty()).toContain("font-size = 12.5");
		h.press("z");
		expect(bratty()).toContain("font-size = 12\n");
		expect(bratty()).toContain("Night");
		h.click("Undo");
		expect(bratty()).toBe(OWN);
		expect(settings()).toEqual({ theme: "old", packages: ["x"] });
		await wait();
		h.press("z");
		expect(h.text()).toContain("Nothing to take back");
	});
	test("a file edited meanwhile is not overwritten by it", () => {
		const h = mount("Terminal");
		h.to("Font size");
		h.press(K.right);
		writeFileSync(join(dir, "bratty/config"), "font-size = 20\n");
		h.press("z");
		expect(bratty()).toBe("font-size = 20\n");
		expect(h.text()).toContain("changed since");
	});
	test("the default is a click away too", () => {
		const h = mount("Terminal");
		h.to("Font size");
		h.click("Default");
		expect(bratty()).not.toContain("font-size");
	});
});

test("all by mouse: a theme is put to use and an item changes its place from the buttons at the foot", () => {
	const h = mount("Themes");
	h.click("Night");
	expect(bratty()).toBe(OWN);
	h.click("Apply");
	expect(bratty()).toContain("Night");
	h.click("Layout");
	const names = () => lineNow().rows[0]!.items.map((i) => i.id);
	const before = names();
	h.click("Commands", 1);
	h.click("Down");
	expect(names().indexOf("commands")).toBe(before.indexOf("commands") + 1);
	h.click("Up");
	expect(names()).toEqual(before);
});

test("a statusline file that something else changed is neither undone nor written over", () => {
	const h = mount();
	h.press(K.down, K.space);
	const theirs = { ...saved(), margin: 5 };
	writeFileSync(lineFile(), JSON.stringify(theirs));
	h.press("z");
	expect(h.text()).toContain("left alone");
	expect(saved().margin).toBe(5);
	h.press(K.space);
	expect(h.text()).toContain("changed elsewhere");
	expect(saved().margin).toBe(5);
	expect(lineNow().margin).toBe(5);
	h.press(K.space);
	expect(saved().margin).toBe(5);
	expect(saved().rows[0]!.items[0]!.hide).toBeUndefined();
});

test("the preview has keys too, and a text field has buttons", () => {
	const h = mount();
	const cells = () => /Preview\s+(\d+) cells/.exec(h.text())![1];
	const wide = cells();
	h.press("w");
	expect(cells()).not.toBe(wide);
	expect(h.text()).toContain("Sample figures");
	h.press("s");
	expect(h.text()).toContain("This session");
	h.click("Items");
	h.to("Search");
	h.click("Type");
	h.v.handleInput("s");
	h.click("Cancel");
	expect(h.text()).toContain("All items");
	expect(h.text()).not.toContain("Cancel");
	h.click("Type");
	for (const c of "clock") h.v.handleInput(c);
	h.click("Save");
	expect(h.text()).not.toContain("All items");
	expect(h.text()).not.toContain("Cancel");
	// making a button asks for its words at once; Cancel makes nothing, Save makes it and opens its page
	h.click("Buttons");
	h.to("Shows words");
	h.click("Make", 2); // after the hint and the heading
	h.click("Cancel");
	expect(h.text()).toContain("None yet");
	h.click("Make", 2); // after the hint and the heading
	for (const c of "hello") h.v.handleInput(c);
	h.click("Save");
	expect(h.text()).toContain("Back");
	expect(h.text()).toContain("hello");
	h.to("Words");
	h.click("Type");
	h.click("Save");
	expect(h.text()).not.toContain("Cancel");
});

test("a theme that an included file overrides is not applied to Pi alone, and the page says which file", () => {
	writeFileSync(join(dir, "bratty/config"), `${OWN}\nconfig-file = extra\n`);
	writeFileSync(join(dir, "bratty/extra"), "theme = Night\n");
	const before = bratty();
	const h = mount("Themes");
	expect(h.text()).toContain("extra");
	h.to("Mine");
	h.press(K.enter);
	expect(h.text()).toContain("change it there");
	expect(bratty()).toBe(before);
	expect(JSON.parse(readFileSync(join(dir, "agent/settings.json"), "utf8")).theme).toBe("old");
});

test("Pi settings that are not valid JSON are named and left alone", () => {
	const file = join(dir, "agent/settings.json");
	writeFileSync(file, "{ broken");
	expect(() => readPiSettings()).toThrow(`${file} is not valid JSON`);
	expect(readFileSync(file, "utf8")).toBe("{ broken");
});

test("the preview shows the whole grid in a session that has used nothing yet, and says which figures are examples", () => {
	const { sampleFacts } = lineModule;
	const usage = (label: string) => ({ meters: [], spent: "", tokens: "", spend: { rows: [], tokens: 0, cost: 0, label, active: label, cachePct: 0 } });
	const h = mount("Layout", { facts: () => sampleFacts({ project: "real-project", usage: usage("unknown") as any }) });
	expect(h.text()).toContain("real-project");
	expect(h.text()).toMatch(/38%.*│.*Session/);
	expect(h.text()).toMatch(/78%.*│.*openrouter/);
	expect(h.text()).toContain("examples where empty");
	const plan = mount("Layout", { facts: () => sampleFacts({ usage: usage("plan") as any }) });
	expect(plan.text()).toMatch(/│.*Session +plan/);
	expect(plan.lines().filter((l) => l.includes("│")).join()).not.toContain("$");
});

test("the preview of the fullest layout reaches the grid, and says so when rows do not fit", () => {
	useLine(fromPreset("everything"));
	expect(mount("Layout").text()).toMatch(/7-day limit.*│/);
	expect(mount("Layout", { rows: 26 }).text()).toMatch(/\d+ more rows? below/);
});

test("a layout read back from its file is not called changed", () => {
	for (const { id } of PRESETS) {
		useLine(readLine(JSON.parse(JSON.stringify(fromPreset(id)))));
		expect([id, mount("Layout").text().includes(", changed")]).toEqual([id, false]);
	}
});
