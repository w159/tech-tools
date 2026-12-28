import { afterAll, beforeEach, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { registerBoard } from "./board";
import { hexOf, paletteOf } from "./panel";
import { refusal, todoRow } from "./rows";

const repo = resolve(import.meta.dir, "..");
const temp = mkdtempSync(join(tmpdir(), "atlas-pi-board-"));
const work = join(temp, "project"); // the board is never accepted at HOME itself
const saved = { ...process.env };
Object.assign(process.env, { HOME: join(temp, "home"), ATLAS_HOME: join(temp, "atlas-home"), ATLAS_GATES: "off", TERM: "xterm-256color" });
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
function context(mode: string, screen = { rows: 40, tui: "fullscreen" }) {
	const calls: [string, string, unknown][] = [];
	const notes: string[] = [];
	const widgets: Record<string, any> = {};
	let frames = 0;
	const tui = { mode: screen.tui, terminal: { rows: screen.rows }, requestRender: () => void frames++ } as any;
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
	const see = (cols = 120): string => Bun.stripANSI(widgets.atlas.render(cols).join("\n"));
	return { ctx: { mode, hasUI: mode === "tui" || mode === "rpc", cwd: work, ui, sessionManager: { getSessionId: () => "s1" }, getContextUsage: () => ({ tokens: 20_000, contextWindow: 200_000, percent: 10 }) }, calls, notes, widgets, see, opened, frames: () => frames };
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
	expect(row.map((l: string) => Bun.stripANSI(l).trim())).toEqual(["○ Loop round 2 of 10  fix the tests"]);
});

test("the card follows a turn from ready to finished", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("session_start", ctx, { reason: "startup" });
	expect(see()).toContain("Ready");
	await h.emit("input", ctx, { text: "port the mods to Pi", source: "interactive" });
	await h.emit("agent_start", ctx);
	expect(see()).toContain("Port the mods to Pi");
	expect(see()).toMatch(/working 0:0\d/);
	await h.emit("tool_execution_start", ctx, { toolCallId: "1", toolName: "edit", args: { path: "src/app.ts" } });
	expect(see()).toContain("Editing app.ts");
	await h.emit("tool_execution_end", ctx, { toolCallId: "1", toolName: "edit", result: { content: [] }, isError: false });
	await h.emit("tool_execution_start", ctx, { toolCallId: "2", toolName: "bash", args: { command: "bun test" } });
	await h.emit("tool_execution_end", ctx, { toolCallId: "2", toolName: "bash", result: { content: [] }, isError: false });
	expect(see()).toMatch(/2 tool calls\s+1 file changed/);
	expect(see()).toMatch(/Tests\s+✓ passing/);
	await h.emit("message_end", ctx, { message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text: "Which theme do you want, light or dark?" }] } });
	await h.emit("agent_end", ctx);
	expect(see()).toContain("Checking the work");
	await h.emit("agent_settled", ctx, { aborted: false });
	expect(see()).toContain("Which theme do you want, light or dark?");
	expect(see()).toContain("your turn");
	await h.emit("session_shutdown", ctx);
});

test("a provider error and an abort say so", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("agent_start", ctx);
	await h.emit("message_end", ctx, { message: { role: "assistant", stopReason: "error", errorMessage: "529 overloaded", content: [] } });
	await h.emit("agent_settled", ctx, { aborted: false });
	expect(see()).toMatch(/529: overloaded.*✗ failed/);
	await h.emit("agent_start", ctx);
	await h.emit("agent_settled", ctx, { aborted: true });
	expect(see()).toContain("Stopped by you");
	await h.emit("session_shutdown", ctx);
});

test("a subagent shows while it runs, with what it does", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("agent_start", ctx);
	const args = { agent: "atlas:explorer", name: "find-mods", task: "GOAL: list every mod file." };
	await h.emit("tool_execution_start", ctx, { toolCallId: "a", toolName: "atlas_agent", args });
	expect(see()).toMatch(/find-mods\s+List every mod file|find-mods\s+list every mod file/);
	await h.emit("tool_execution_update", ctx, { toolCallId: "a", toolName: "atlas_agent", args, partialResult: { details: { now: { name: "find-mods", calls: 3, doing: "Reading ui.ts" } } } });
	expect(see()).toMatch(/find-mods\s+Reading ui.ts.*3 calls/);
	await h.emit("tool_execution_end", ctx, { toolCallId: "a", toolName: "atlas_agent", result: { content: [] }, isError: false });
	expect(see()).toMatch(/✓ find-mods/);
	await h.emit("session_shutdown", ctx);
});

test("a click opens the board, a tab, and closes it; the wheel scrolls it", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, widgets, see } = context("tui");
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("session_start", ctx);
	expect(click(widgets.atlas, 120, "Details")).toEqual({ handled: true, render: true });
	expect(see()).toContain("Recent runs");
	click(widgets.atlas, 120, "Checks");
	expect(see()).toContain("Before Atlas calls it done");
	expect(widgets.atlas.handleMouse({ type: "wheel", button: "none", x: 1, y: 1, wheelDelta: 2 }).handled).toBe(true);
	click(widgets.atlas, 120, "Close");
	expect(see()).toContain("Details");
	click(widgets.atlas, 120, "Less");
	expect(widgets.atlas.render(120)).toHaveLength(2);
	click(widgets.atlas, 120, "More");
	expect(widgets.atlas.render(120).length).toBeGreaterThan(2);
	expect(widgets.atlas.handleMouse({ type: "press", button: "left", x: 60, y: 1 })).toBeUndefined(); // text selection stays Pi's
	await h.emit("session_shutdown", ctx);
});

test("/atlas opens the board with the keyboard on it, and Esc closes it", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, opened, see } = context("tui");
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("session_start", ctx);
	const open = h.commands.atlas.handler("plan", ctx);
	const board = opened[0];
	const seen = () => Bun.stripANSI(board.render(100).join("\n"));
	expect(seen()).toContain("0 of 2 done");
	expect(see().split("\n")).toHaveLength(2); // the card folds meanwhile
	board.handleInput("\x1b[C");
	expect(seen()).toContain("No agents in this session");
	board.handleInput("\x1b");
	await open;
	expect(see().split("\n").length).toBeGreaterThan(2);
	await h.commands.atlas.handler("hide", ctx);
	expect(see().split("\n")).toHaveLength(2);
	await h.emit("session_shutdown", ctx);
});

test("without the pointer nothing looks like a button, and the way in is written out", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui", { rows: 40, tui: "regular" });
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("session_start", ctx);
	expect(see()).toContain("/atlas for details");
	expect(see()).not.toContain("Details");
	await h.emit("session_shutdown", ctx);
});

test.each([[30, 12], [41, 24], [80, 24], [200, 60]])("at %i by %i the card fits", async (columns, rows) => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, widgets } = context("tui", { rows, tui: "fullscreen" });
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("session_start", ctx);
	await h.emit("agent_start", ctx);
	const lines = widgets.atlas.render(columns) as string[];
	expect(lines.length).toBeLessThanOrEqual(Math.max(1, rows * 0.35));
	expect(Math.max(...lines.map((l) => Bun.stringWidth(l)))).toBeLessThanOrEqual(columns);
	await h.emit("session_shutdown", ctx);
});

test("the screen is repainted while work runs and left alone at rest", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see, frames } = context("tui");
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("session_start", ctx);
	see();
	/** Waits out the gate reading in flight, then proves that no more frames come. */
	const quiet = async () => {
		for (let i = 0, last = -1; i < 40 && last !== frames(); i++) {
			last = frames();
			await Bun.sleep(600);
		}
		const still = frames();
		await Bun.sleep(600);
		expect(frames()).toBe(still);
		return still;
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

test("the card starts folded, and ctrl+alt+a opens the board", async () => {
	const h = host();
	registerBoard(h.pi);
	const { ctx, see, opened } = context("tui");
	await h.emit("session_start", ctx);
	expect(see().split("\n")).toHaveLength(2);
	const open = h.shortcuts["ctrl+alt+a"].handler(ctx);
	expect(Bun.stripANSI(opened[0].render(100).join("\n"))).toContain("Recent runs");
	opened[0].handleInput("\x1b");
	await open;
	await h.emit("session_shutdown", ctx);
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
	expect(text(todoRow.renderCall({ todos }, theme)).trim()).toMatch(/^Plan\s+1 of 2 done\s+now\s+Fix it$/);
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
	expect([light.dark, light.accent]).toEqual([false, "#7c3aed"]);
	expect(paletteOf(theme, {}).text).toBe("#dcdce6");
	expect(paletteOf(theme, { ATLAS_THEME: "latte" }).dark).toBe(false);
});

test("the card shows the phase the gates hold", async () => {
	mkdirSync(join(work, ".atlas/.run/phase"), { recursive: true });
	writeFileSync(join(work, ".atlas/.run/phase/s1.json"), JSON.stringify({ phase: "theory", check: { cmd: "bun test", red: { at: 1 } } }));
	const h = host();
	registerBoard(h.pi);
	const { ctx, see } = context("tui");
	await h.commands.atlas.handler("show", ctx); // the card starts folded
	await h.emit("agent_start", ctx);
	expect(see()).toMatch(/✓ research ─+ ● theory/);
	expect(see()).toContain("fails first, as it should");
	await h.emit("session_shutdown", ctx);
});
