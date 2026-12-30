import { afterAll, beforeEach, expect, mock, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import * as tuiStub from "./tui-stub.ts";
import { hexOf, paletteOf } from "./panel";
import { refusal, todoRow } from "./rows";
import { panel } from "./side";
import { tokens } from "./look";

mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub }));
const { registerBoard } = await import("./board");

const repo = resolve(import.meta.dir, "..");
const temp = mkdtempSync(join(tmpdir(), "atlas-pi-board-"));
const work = join(temp, "project"); // the board is never accepted at HOME itself
const saved = { ...process.env };
Object.assign(process.env, { HOME: join(temp, "home"), ATLAS_HOME: join(temp, "atlas-home"), ATLAS_GATES: "off", PI_CODING_AGENT_DIR: join(temp, "agent"), TERM: "xterm-256color" });
for (const name of ["ATLAS_PI_WORKER", "ATLAS_WORKER_NAME", "ATLAS_PROJECT_ROOT", "ATLAS_THEME", "NO_COLOR", "ATLAS_REDUCED_MOTION", "ATLAS_STATUSLINE", "ATLAS_CARD"]) delete process.env[name];
mkdirSync(join(work, "docs"), { recursive: true });
const set = execFileSync("python3", [join(repo, "plugins/atlas/scripts/atlas_todo.py"), "set", JSON.stringify([{ content: "[implement] port the mods", status: "in_progress" }, { content: "[verify] look at them", status: "pending" }]), "--session", "s1", "--root", work], { env: { ...process.env }, encoding: "utf8" });
if (!existsSync(join(work, ".atlas/.run/todos.json"))) throw new Error(`board not seeded: ${set}`);

afterAll(() => {
	process.env = saved;
	rmSync(temp, { recursive: true, force: true });
});
beforeEach(() => rmSync(join(work, ".atlas/.run/phase"), { recursive: true, force: true }));

const theme = { appearance: "dark", getColorMode: () => "truecolor", getFgAnsi: () => "\x1b[38;2;220;220;230m" } as any;

function host(broken?: string) {
	const handlers: Record<string, ((e: any, c: any) => unknown)[]> = {};
	const commands: Record<string, any> = {};
	const tools: any[] = [];
	const renderers: Record<string, any> = {};
	const shortcuts: Record<string, any> = {};
	const boom = (name: string) => {
		if (broken === name) throw new Error("boom");
	};
	const pi = {
		getCommands: () => ["atlas", "proof", "home"].map((name) => ({ name })),
		on: (name: string, fn: any) => (handlers[name] ??= []).push(fn),
		registerCommand: (name: string, def: any) => (boom(name), (commands[name] = def)),
		registerShortcut: (key: string, def: any) => (shortcuts[key] = def),
		registerTool: (def: any) => (boom(def.name), tools.push(def)),
		registerMessageRenderer: (name: string, fn: any) => (renderers[name] = fn),
	};
	const emit = async (name: string, ctx: any, event: any = {}) => {
		for (const fn of handlers[name] ?? []) await fn(event, ctx);
	};
	return { pi: pi as any, commands, shortcuts, tools, renderers, emit };
}

/** A Pi TUI: widgets are kept as the live component, so a test reads what the person sees now. */
const NODE = Symbol.for("@earendil-works/pi-tui/layout-node");
function context(mode: string, { rows = 40, columns = 150, regular = false } = {}) {
	const calls: [string, string, unknown][] = [];
	const notes: string[] = [];
	const widgets: Record<string, any> = {};
	let frames = 0;
	const pis = { render: () => ["Pi"], invalidate() {}, [NODE]: () => ({ type: "vstack", entries: [] }) };
	const tui = { mode: regular ? "regular" : "fullscreen", terminal: { rows, columns }, requestRender: () => void frames++, ...(regular ? {} : { layoutRoot: pis, setLayoutRoot: (root: any) => (tui.layoutRoot = root) }) } as any;
	const opened: any[] = [];
	const ui = {
		theme,
		setWidget: (key: string, value: any) => {
			calls.push(["widget", key, value]);
			widgets[key]?.dispose?.();
			widgets[key] = typeof value === "function" ? value(tui, theme) : value;
		},
		setStatus: (key: string, value: unknown) => calls.push(["status", key, value]),
		notify: (text: string) => notes.push(text),
		custom: (factory: any) => {
			calls.push(["custom", "", undefined]);
			return new Promise<void>((done) => opened.push(factory(tui, theme, {}, () => done())));
		},
	};
	/** The side panel as Pi's layout draws it; undefined where the conversation has the whole window. */
	const side = () => tui.layoutRoot?.[NODE]().entries[0]?.component;
	const lines = (): string[] => (side() ? side().render(columns).map((l: string) => Bun.stripANSI(l).trim()) : widgets.atlas.render(columns).map(Bun.stripANSI));
	const see = (): string => lines().join("\n");
	const press = (word: string) => {
		const drawn = side().render(columns).map(Bun.stripANSI) as string[];
		const y = drawn.findIndex((l) => l.includes(word));
		return side().handleMouse({ type: "click", button: "left", x: drawn[y]!.indexOf(word), y });
	};
	return { ctx: { mode, hasUI: mode === "tui" || mode === "rpc", cwd: work, ui, sessionManager: { getSessionId: () => "s1" }, isIdle: () => true, getContextUsage: () => ({ tokens: 20_000, contextWindow: 200_000, percent: 10 }) }, calls, notes, widgets, tui, side, press, see, opened, frames: () => frames };
}
const click = (component: any, cols: number, word: string) => {
	const lines = component.render(cols).map((l: string) => Bun.stripANSI(l));
	const y = lines.findIndex((l: string) => l.includes(word));
	const event = { button: "left", x: lines[y].indexOf(word) + 1, y };
	component.handleMouse({ ...event, type: "press" });
	return component.handleMouse({ ...event, type: "click" });
};

test("registers the commands and the transcript row of a refusal", () => {
	const h = host();
	registerBoard(h.pi);
	expect(Object.keys(h.commands).sort()).toEqual(["atlas", "atlas-loop"]);
	expect(Object.keys(h.renderers)).toEqual(["atlas-loop", "atlas-stop"]);
	const row = h.renderers["atlas-loop"]({ content: "Atlas loop, round 2 of 10.\n\nTask: fix the tests\n\nThe rest" }, { expanded: false }, theme).render(80);
	expect(row.map((l: string) => Bun.stripANSI(l).trim())).toEqual(["∞ Loop        Round 2 of 10  fix the tests  ▸"]);
});

/** The panel is placed once pi-tui is loaded. */
const placed = async (h: ReturnType<typeof host>, ctx: any, event: any = {}) => {
	await h.emit("session_start", ctx, event);
	await Bun.sleep(5);
};

test("the side panel follows a turn from the project at rest to the question at its end", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see, widgets } = context("tui");
	await placed(h, ctx, { reason: "startup" });
	expect(see()).toContain("project");
	expect(see()).not.toMatch(/Ready|Working|--/); // nothing that has nothing to say
	expect(widgets.atlas.render(100)).toEqual([]); // said once: the line above the prompt is for windows without the panel
	await h.emit("input", ctx, { text: "port the mods to Pi", source: "interactive" });
	await h.emit("agent_start", ctx);
	expect(see()).toMatch(/Working .*0:0\d/);
	expect(see()).toContain("Port the mods to Pi");
	await h.emit("tool_execution_start", ctx, { toolCallId: "1", toolName: "edit", args: { path: "src/app.ts" } });
	await h.emit("tool_execution_end", ctx, { toolCallId: "1", toolName: "edit", result: { content: [] }, isError: false });
	await h.emit("message_end", ctx, { message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text: "Which theme do you want, light or dark?" }] } });
	await h.emit("agent_end", ctx);
	expect(see()).toContain("Checking the work");
	await h.emit("agent_settled", ctx, { aborted: false });
	expect(see()).toContain("Waiting for you");
	expect(see()).not.toContain("Which theme"); // it stands at the end of the conversation
	await h.emit("session_shutdown", ctx);
});

test("a provider error and an abort say so", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await placed(h, ctx);
	await h.emit("agent_start", ctx);
	await h.emit("message_end", ctx, { message: { role: "assistant", stopReason: "error", errorMessage: "529 overloaded", content: [] } });
	await h.emit("agent_settled", ctx, { aborted: false });
	expect(see()).toMatch(/✕ Failed[\s\S]*529: overloaded/);
	await h.emit("agent_start", ctx);
	await h.emit("agent_settled", ctx, { aborted: true });
	expect(see()).toContain("■ Stopped");
	await h.emit("session_shutdown", ctx);
});

test("a subagent shows while it runs, with what it does", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui", { columns: 180 });
	await placed(h, ctx);
	await h.emit("agent_start", ctx);
	const args = { agent: "atlas:explorer", name: "find-mods", task: "GOAL: list every mod file." };
	await h.emit("tool_execution_start", ctx, { toolCallId: "a", toolName: "atlas_agent", args });
	expect(see()).toMatch(/Agents +1 working/);
	await h.emit("tool_execution_update", ctx, { toolCallId: "a", toolName: "atlas_agent", args, partialResult: { details: { now: { name: "find-mods", calls: 3, doing: "Reading ui.ts" } } } });
	expect(see()).toMatch(/find-mods\s+Reading ui.ts/);
	await h.emit("tool_execution_end", ctx, { toolCallId: "a", toolName: "atlas_agent", result: { content: [] }, isError: false });
	expect(see()).not.toContain("find-mods");
	await h.emit("session_shutdown", ctx);
});

test("a background job shows while the lead rests, with what it prints, and goes when it ends", async () => {
	const dir = join(work, ".pi/tasks", `s1-${process.pid}`);
	const save = (fields: object) => writeFileSync(join(dir, "b1.json"), JSON.stringify({ id: "b1", name: "full gate", command: "scripts/gate.sh full", status: "running", pid: process.pid, isAgent: false, startTime: Date.now() - 65_000, outputPath: ".pi/tasks/b1.log", ...fields }));
	mkdirSync(dir, { recursive: true });
	writeFileSync(join(work, ".pi/tasks/b1.log"), "ok tsc-pi\n\x1b[32mrunning bun-pi\x1b[0m\n");
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await placed(h, ctx);
	await h.emit("agent_start", ctx);
	save({});
	await h.emit("agent_settled", ctx, { aborted: false });
	expect(see()).toMatch(/Running in the background +1:0\d/);
	expect(see()).toMatch(/Background +1 running/);
	expect(see()).toContain("full gate");
	expect(see()).toContain("running bun-pi");
	expect(see()).not.toMatch(/Paused|Nothing runs now|Agents +1/);
	save({ status: "completed", exitCode: 0, endTime: Date.now() });
	await Bun.sleep(1200); // seen without any event of Pi
	expect(see()).not.toContain("full gate");
	expect(see()).toContain("Paused");
	await h.emit("session_shutdown", ctx);
	rmSync(join(work, ".pi"), { recursive: true, force: true });
});

test("a background job the person starts while the lead rests shows by itself", async () => {
	const dir = join(work, ".pi/tasks", `s1-${process.pid}`);
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await placed(h, ctx);
	mkdirSync(dir, { recursive: true });
	writeFileSync(join(dir, "b2.json"), JSON.stringify({ id: "b2", name: "dev server", command: "yarn dev", status: "running", pid: process.pid, isAgent: false, startTime: Date.now(), outputPath: ".pi/tasks/b2.log" }));
	await Bun.sleep(1100); // no event of Pi tells of it
	expect(see()).toContain("dev server");
	await h.emit("session_shutdown", ctx);
	rmSync(join(work, ".pi"), { recursive: true, force: true });
});

test("Pi's own layout stays whole beside the panel, and comes back when it goes", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, tui, side } = context("tui");
	const pis = tui.layoutRoot;
	await placed(h, ctx);
	const node = tui.layoutRoot[NODE]();
	expect([node.type, node.gap, node.entries[0].basis]).toEqual(["hstack", -150, 150]);
	expect(node.entries[1].basis).toBeLessThan(115);
	expect(node.entries[1].component[NODE]()).toEqual(pis[NODE]());
	expect(side().handleMouse({ type: "click", button: "left", x: 20, y: 1 })).toBeUndefined(); // the conversation's cells are Pi's
	await h.commands.atlas.handler("hide", ctx);
	expect(tui.layoutRoot[NODE]()).toEqual(pis[NODE]());
	await h.commands.atlas.handler("show", ctx);
	expect(tui.layoutRoot[NODE]().type).toBe("hstack");
	await h.emit("session_shutdown", ctx);
	expect(tui.layoutRoot).toBe(pis);
});

test("/atlas hide is remembered for the next session, and one line above the prompt says the rest", async () => {
	const h = host();
	registerBoard(h.pi);
	const first = context("tui");
	await placed(h, first.ctx);
	await h.commands.atlas.handler("hide", first.ctx);
	await h.emit("session_shutdown", first.ctx);
	const next = context("tui");
	await placed(h, next.ctx);
	await h.emit("input", next.ctx, { text: "port the mods to Pi", source: "interactive" });
	await h.emit("agent_start", next.ctx);
	expect(next.side()).toBeUndefined();
	expect(next.see()).toMatch(/^ \S Working {2}Port the mods to Pi .*0:0\d *$/);
	panel.doing = true; // working.ts has its row up: one of the two is enough
	expect(next.see()).toBe("");
	panel.doing = false;
	await h.commands.atlas.handler("show", next.ctx);
	expect(next.see()).toContain("project");
	await h.emit("session_shutdown", next.ctx);
});

test("/atlas and ctrl+alt+a open the board as a dialog; tabs, wheel, Close and Esc work", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, opened } = context("tui");
	await placed(h, ctx);
	let open = h.commands.atlas.handler("plan", ctx);
	await Bun.sleep(5);
	const seen = () => Bun.stripANSI(opened.at(-1).render(100).join("\n"));
	expect(seen()).toContain("0 of 2 done");
	opened[0].handleInput("\x1b[C");
	expect(seen()).toContain("No agents in this session");
	click(opened[0], 100, "Checks");
	expect(seen()).toContain("Before Atlas calls it done");
	click(opened[0], 100, "Overview");
	expect(seen()).toContain("Recent runs");
	expect(seen().match(/Close/g)).toHaveLength(1); // the dialog's, not a second one of the board
	click(opened[0], 100, "Close");
	await open;
	open = h.shortcuts["ctrl+alt+a"].handler(ctx);
	await Bun.sleep(5);
	expect(seen()).toContain("Recent runs");
	opened[1].handleInput("\x1b");
	await open;
	await h.emit("session_shutdown", ctx);
});

test("in Pi's regular mode there is no panel, only the line", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui", { regular: true });
	await placed(h, ctx);
	expect(see()).toBe("");
	await h.emit("agent_start", ctx);
	expect(see().split("\n")).toHaveLength(1);
	await h.emit("session_shutdown", ctx);
});

test.each([[30, 12], [41, 24], [80, 24], [118, 14], [150, 24], [240, 60]])("at %i by %i everything fits", async (columns, rows) => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, side, see, widgets } = context("tui", { rows, columns });
	await placed(h, ctx);
	await h.emit("input", ctx, { text: "a request that is long enough to need several lines ".repeat(6), source: "interactive" });
	await h.emit("agent_start", ctx);
	expect(!!side()).toBe(columns >= 118);
	const lines: string[] = side() ? side().render(columns) : widgets.atlas.render(columns);
	expect(lines).toHaveLength(side() ? rows : 1);
	for (const line of lines) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(columns);

	await h.emit("session_shutdown", ctx);
});

test("the screen is repainted while work runs and left alone at rest", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see, frames } = context("tui");
	await placed(h, ctx);
	see();
	/** Waits out the gate reading in flight, however busy the machine, until no frame comes for 1.2 s. */
	const quiet = async () => {
		let last = -1;
		let calm = 0;
		for (let i = 0; i < 40 && calm < 2; i++) {
			calm = frames() === last ? calm + 1 : 0;
			last = frames();
			await Bun.sleep(600);
		}
		expect(calm).toBe(2);
		return last;
	};
	const rest = await quiet();
	await h.emit("agent_start", ctx);
	see();
	await Bun.sleep(500);
	expect(frames() - rest).toBeGreaterThan(3);
	await h.emit("agent_settled", ctx, { aborted: false });
	see();
	await quiet();
	await h.emit("session_shutdown", ctx);
}, 60_000);

test.each(["print", "json", "rpc"])("%s mode stays silent", async (mode) => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, calls } = context(mode);
	for (const name of ["session_start", "input", "agent_start", "tool_execution_start", "agent_settled", "session_shutdown"]) await h.emit(name, ctx);
	await h.commands.atlas.handler("", ctx);
	await Bun.sleep(50);
	expect(calls).toEqual([]);
});

test("ATLAS_CARD=off draws no card and names a loop in the footer, unless ATLAS_STATUSLINE=off", async () => {
	const file = join(work, ".atlas/.run/loops/s1.json");
	process.env.ATLAS_CARD = "off";
	for (const line of ["", "off"]) {
		process.env.ATLAS_STATUSLINE = line;
		const h = host();
		registerBoard(h.pi);
		const { ctx, calls } = context("tui");
		await h.emit("session_start", ctx);
		await h.emit("agent_start", ctx);
		expect(calls).toEqual([]);
		mkdirSync(dirname(file), { recursive: true });
		writeFileSync(file, JSON.stringify({ task: "fix the tests", status: "running", round: 2, max: 10, rounds: [] }));
		await Bun.sleep(1500);
		expect(calls).toEqual(line ? [] : [["status", "atlas-loop", "loop round 2 of 10"]]);
		await h.emit("session_shutdown", ctx);
		if (!line) expect(calls.at(-1)).toEqual(["status", "atlas-loop", undefined]);
		rmSync(file);
	}
	delete process.env.ATLAS_CARD;
	delete process.env.ATLAS_STATUSLINE;
}, 20_000);

test("Atlas's own rows are one quiet line, whole when expanded", () => {
	const text = (component: any, cols = 100) => Bun.stripANSI(component.render(cols).join("\n"));
	const todos = [{ content: "[test] show the bug", status: "completed" }, { content: "[implement] fix it", status: "in_progress" }];
	expect(text(todoRow.renderCall({ todos }, theme)).trim()).toMatch(/^# Plan +Fix it\s+1 of 2$/);
	expect(text(todoRow.renderCall({ todos }, theme, { expanded: true }))).toContain("✓ Show the bug");
	expect(todoRow.renderCall({}, theme).render(40)).toHaveLength(1); // arguments still streaming in
});

test("a refusal reads as a sentence and its open checks", () => {
	const raw = "[atlas] completion-gate: not done yet. Still open:\n(f) docs drift; add a line to docs/CHANGELOG.md\n(i) todos still open; finish them\nconditions: f,i (docs drift, open todos)";
	expect(refusal(raw)).toEqual(["Atlas sent the work back: 2 checks still open", "(f) docs drift; add a line to docs/CHANGELOG.md", "(i) todos still open; finish them"]);
	expect(refusal("[atlas] BLOCK (x) - the header says `done` but the phase ledger is at `verify` (missing: a verified finding). Run it")[1]).toBe("the header says `done` but the phase ledger is at `verify`; missing: a verified finding");
	expect(refusal("Something else is wrong")).toEqual(["Something else is wrong"]);
	const h = host();
	registerBoard(h.pi);
	const message = { content: raw };
	const small = Bun.stripANSI(h.renderers["atlas-stop"](message, { expanded: false }, theme).render(90).join("\n"));
	expect(small).toContain("The docs do not mention this change");
	expect(small).not.toContain("Add a line");
	expect(Bun.stripANSI(h.renderers["atlas-stop"](message, { expanded: true }, theme).render(90).join("\n"))).toContain("Add a line to docs/CHANGELOG.md");
});

test("the palette takes the theme's colours and keeps Atlas's violet", () => {
	expect([hexOf("\x1b[38;2;1;2;255m"), hexOf("\x1b[38;5;141m"), hexOf("\x1b[38;5;244m"), hexOf("\x1b[39m")]).toEqual(["#0102ff", "#af87ff", "#808080", undefined]);
	const light = paletteOf({ appearance: "light", getColorMode: () => "truecolor", getFgAnsi: () => "\x1b[39m" } as any, {});
	expect([light.dark, light.dark]).toEqual([false, false]);
	expect(paletteOf(theme, {}).text).toBe(tokens().text); // one design: the board takes the inks of the other screens
	expect(paletteOf(theme, { ATLAS_THEME: "latte" }).dark).toBe(false);
});

test("the panel names the phase the gates hold, beside the state", async () => {
	mkdirSync(join(work, ".atlas/.run/phase"), { recursive: true });
	writeFileSync(join(work, ".atlas/.run/phase/s1.json"), JSON.stringify({ phase: "theory", check: { cmd: "bun test", red: { at: 1 } } }));
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await placed(h, ctx);
	await h.emit("agent_start", ctx);
	expect(see()).toMatch(/Working {2}Theory/);
	await h.emit("session_shutdown", ctx);
});
