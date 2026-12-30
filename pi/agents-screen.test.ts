import { afterAll, expect, mock, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as tuiStub from "./tui-stub.ts";

// A bun mock is shared by every test file, so the keys are the same ones overlay.test.ts stands in for, plus ours.
const KEYS: Record<string, string> = { right: "\x1b[C", left: "\x1b[D", up: "\x1b[A", down: "\x1b[B", tab: "\t", "shift+tab": "\x1b[Z", escape: "\x1b", q: "q", "ctrl+c": "\x03", enter: "\r", s: "s", r: "r", y: "y" };
mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub, matchesKey: (data: string, id: string) => data === KEYS[id] }));

// The suite may itself run inside a worker, where the screen is off.
delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_AGENTS_SCREEN;

const home = mkdtempSync(join(tmpdir(), "atlas-pi-screen-"));
const before = process.env.ATLAS_HOME;
process.env.ATLAS_HOME = home;

const { registerAgentsScreen } = await import("./agents-screen.ts");
const runs = await import("./runs.ts");

const untrack: (() => void)[] = [];
afterAll(() => {
	for (const done of untrack) done();
	if (before === undefined) delete process.env.ATLAS_HOME;
	else process.env.ATLAS_HOME = before;
	rmSync(home, { recursive: true, force: true });
});

function host(cwd: string, { draft = "", mode = "tui" } = {}) {
	const commands: Record<string, any> = {};
	const shortcuts: Record<string, any> = {};
	const events: Record<string, any> = {};
	const stopped: string[] = [];
	const h = { commands, shortcuts, events, stopped, editor: draft, component: undefined as any, opened: 0, closed: 0 } as any;
	registerAgentsScreen(
		{ on: (e: string, f: any) => void (events[e] = f) },
		{ registerCommand: (n: string, c: any) => (commands[n] = c), registerShortcut: (k: string, s: any) => (shortcuts[k] = s) } as any,
		{ stop: (id: string) => (stopped.push(id), true) },
	);
	h.ctx = {
		mode,
		cwd,
		sessionManager: { getSessionId: () => "s1" },
		ui: {
			getEditorText: () => h.editor,
			setEditorText: (text: string) => (h.editor = text),
			custom: (factory: any, options: any) =>
				new Promise((resolve) => {
					h.opened++;
					expect(options.overlay).toBe(true);
					h.component = factory({ requestRender() {}, terminal: { rows: 20 } }, {}, {}, (value: unknown) => {
						h.closed++;
						resolve(value);
					});
				}),
		},
	};
	return h;
}

async function opened(h: any) {
	const done = h.commands["atlas-agents"].handler("", h.ctx);
	for (let i = 0; i < 200 && !h.component; i++) await new Promise((r) => setTimeout(r, 5));
	return { c: h.component, done, text: (width = 100) => Bun.stripANSI(h.component.render(width).join("\n")) };
}

function project(name: string) {
	const cwd = join(home, name);
	mkdirSync(cwd, { recursive: true });
	return cwd;
}

function seed(cwd: string, id: string, goal: string, { done = false, reply = "" } = {}) {
	const run = runs.createRun(cwd, "implementer", id, `Task: GOAL: ${goal}\nmore of the brief`, "system");
	runs.saveRun({ ...run, done });
	if (!reply) return run;
	mkdirSync(join(run.dir, "session"));
	const message = (role: string, text: string) => JSON.stringify({ type: "message", message: { role, content: [{ type: "text", text }] } });
	writeFileSync(join(run.dir, "session", "a.jsonl"), [message("user", "go"), message("assistant", reply), message("toolResult", "noise"), "{half"].join("\n"));
	return run;
}

test("registers the command and a shortcut, and stays silent outside the TUI", async () => {
	const h = host(project("print"), { mode: "print" });
	expect(Object.keys(h.commands)).toEqual(["atlas-agents"]);
	expect(Object.keys(h.shortcuts)).toEqual(["ctrl+alt+w"]);
	await h.commands["atlas-agents"].handler("", h.ctx);
	expect(h.opened).toBe(0);
});

test("is off by the knob and in workers", () => {
	for (const [name, value] of [["ATLAS_PI_AGENTS_SCREEN", "off"], ["ATLAS_PI_WORKER", "1"]] as const) {
		process.env[name] = value;
		expect(Object.keys(host(project("off")).commands)).toEqual([]);
		delete process.env[name];
	}
});

test("an empty project says what would show here", async () => {
	const h = host(project("empty"));
	const { c, done, text } = await opened(h);
	expect(text()).toContain("No agent or background job has run here yet.");
	for (const key of ["s", "r", "\r", KEYS.down!]) c.handleInput(key);
	expect(h.stopped).toEqual([]);
	c.handleInput(KEYS.escape);
	await done;
	expect(h.closed).toBe(1);
});

test("lists running, unfinished and done by word, fits 40 to 200 columns and strips escapes", async () => {
	const cwd = project("list");
	seed(cwd, "old-1", "cut off work \x1b[2Jwiped");
	seed(cwd, "fin-1", "finished work", { done: true });
	const live = seed(cwd, "live-1", "working now");
	untrack.push(runs.track({ id: live.id, name: "explore-\x1b]52;c;eA==\x07auth", role: "explorer", startedAt: Date.now() - 65_000, tool: "bash" }));
	const h = host(cwd);
	const { c, done, text } = await opened(h);
	const all = text();
	for (const word of ["Working", "Cut off", "explore-auth", "explorer", "bash", "1m 5s"]) expect(all).toContain(word);
	expect(h.component.render(100).join("")).not.toMatch(/\x1b\[2J|\x1b\]52|\x07/);
	expect(all.indexOf("Working")).toBeLessThan(all.indexOf("Cut off"));
	for (const width of [40, 80, 200]) for (const line of c.render(width)) expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
	expect(text(40)).toContain("1m 5s");
	c.handleInput(KEYS.escape);
	await done;
	untrack.pop()!();
});

test("a background job is read as it prints, and one that failed says how", async () => {
	const cwd = project("jobs");
	const dir = join(cwd, ".pi/tasks", `s1-${process.pid}`);
	mkdirSync(dir, { recursive: true });
	const job = (id: string, fields: object) => writeFileSync(join(dir, `${id}.json`), JSON.stringify({ id, name: `job ${id}`, command: "scripts/gate.sh full", status: "running", pid: process.pid, startTime: Date.now() - 65_000, outputPath: `.pi/tasks/${id}.log`, ...fields }));
	const print = (n: number) => writeFileSync(join(cwd, ".pi/tasks/b1.log"), Array.from({ length: n }, (_, i) => `step ${i} \x1b[32mok\x1b[0m`).join("\n"));
	job("b1", {});
	job("b2", { status: "failed", exitCode: 3, endTime: Date.now() });
	print(60);
	const h = host(cwd);
	const { c, done, text } = await opened(h);
	expect(text()).toMatch(/job b1 +step 59 ok +Working, 1m 5s/);
	expect(text()).toMatch(/✕ job b2 +exit 3/);
	c.handleInput("s");
	expect(text()).toContain("Type /kill b1 to stop this job");
	expect(h.stopped).toEqual([]);
	c.handleInput("\r");
	expect(text()).toContain("step 59 ok"); // the newest line, followed as more comes
	print(80);
	await new Promise((r) => setTimeout(r, 1100));
	expect(text()).toContain("step 79 ok");
	for (let i = 0; i < 90; i++) {
		c.handleInput(KEYS.up);
		c.render(100);
	}
	expect(text()).toContain("scripts/gate.sh full");
	c.handleInput(KEYS.escape);
	c.handleInput(KEYS.escape);
	await done;
});

test("enter shows the brief and the latest output, scrolls, and esc goes back before it closes", async () => {
	const cwd = project("detail");
	seed(cwd, "cut-1", "read me", { reply: Array.from({ length: 60 }, (_, i) => `report line ${i} \x1b[31m`).join("\n") });
	const h = host(cwd);
	const { c, done, text } = await opened(h);
	c.handleInput("\r");
	expect(text()).toContain("report line 0"); // what came of it first, what was asked below it
	expect(text()).not.toContain("report line 59");
	for (let i = 0; i < 100; i++) {
		c.handleInput(KEYS.down);
		c.render(100);
	}
	expect(text()).toContain("GOAL: read me");
	for (let i = 0; i < 20; i++) c.handleInput(KEYS.up);
	expect(text()).not.toContain("GOAL: read me");
	c.handleInput(KEYS.escape);
	expect(h.closed).toBe(0);
	expect(text()).toContain("Cut off");
	c.handleInput(KEYS.escape);
	await done;
	expect(h.closed).toBe(1);
});

test("s stops the selected running agent only after y", async () => {
	const cwd = project("stop");
	untrack.push(runs.track({ id: "a-1", name: "first", role: "explorer", startedAt: Date.now() }));
	untrack.push(runs.track({ id: "b-2", name: "second", role: "explorer", startedAt: Date.now() }));
	const h = host(cwd);
	const { c, done, text } = await opened(h);
	c.handleInput(KEYS.down);
	c.handleInput("s");
	expect(text()).toContain("Stop second?");
	c.handleInput("n");
	expect(h.stopped).toEqual([]);
	c.handleInput("s");
	c.handleInput("y");
	expect(h.stopped).toEqual(["b-2"]);
	c.handleInput(KEYS.escape);
	await done;
	untrack.pop()!();
	untrack.pop()!();
});

test("r puts a resume request after the draft without sending it", async () => {
	const cwd = project("resume");
	seed(cwd, "cut-9", "half done");
	const h = host(cwd, { draft: "my draft" });
	const { c, done } = await opened(h);
	c.handleInput("r");
	await done;
	expect(h.closed).toBe(1);
	expect(h.editor.startsWith("my draft\n")).toBe(true);
	expect(h.editor).toContain('atlas_agent with resume: "cut-9"');
});

test("a click selects the row under it and the wheel moves the selection", async () => {
	const cwd = project("mouse");
	seed(cwd, "m-1", "older");
	await new Promise((r) => setTimeout(r, 5));
	seed(cwd, "m-2", "newer");
	const h = host(cwd);
	const { c, done, text } = await opened(h);
	const lines = (): string[] => text().split("\n");
	const y = lines().findIndex((l) => l.includes("older"));
	expect(c.handleMouse({ type: "click", button: "left", x: 3, y }).handled).toBe(true);
	expect(lines()[y]).toContain("▌ ▲ ");
	c.handleMouse({ type: "wheel", button: "none", x: 0, y: 0, wheelDelta: -1 });
	expect(lines().find((l) => l.includes("▌ ▲"))).toContain("newer");
	c.handleInput(KEYS.escape);
	await done;
});

test("every act is a button: read, back, stop after a second click, resume, close", async () => {
	const cwd = project("buttons");
	seed(cwd, "cut-2", "half done");
	untrack.push(runs.track({ id: "c-3", name: "third", role: "explorer", startedAt: Date.now() + 1000 }));
	const h = host(cwd);
	const { c, done, text } = await opened(h);
	const click = (words: string) => {
		const lines = text().split("\n");
		const y = lines.findIndex((l: string) => l.includes(words));
		expect(c.handleMouse({ type: "click", button: "left", x: lines[y]!.indexOf(words), y }).handled).toBe(true);
	};
	click("Read");
	expect(text()).toContain("Latest output");
	click("Back");
	click("Stop");
	click("Keep it working");
	expect(h.stopped).toEqual([]);
	click("Stop");
	click("Stop it");
	expect(h.stopped).toEqual(["c-3"]);
	click("half done");
	click("Resume");
	await done;
	expect(h.editor).toContain('resume: "cut-2"');
	const again = await opened(Object.assign(h, { component: undefined }));
	const lines = again.text().split("\n");
	const y = lines.findIndex((l: string) => l.includes("Close"));
	again.c.handleMouse({ type: "click", button: "left", x: lines[y]!.indexOf("Close"), y });
	await again.done;
	untrack.pop()!();
});

test("the dialog fills its width at any size", async () => {
	const { c } = await opened(host(project("framed")));
	for (const width of [40, 100]) for (const line of c.render(width)) expect(tuiStub.visibleWidth(line)).toBe(width);
});
