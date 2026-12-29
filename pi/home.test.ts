import { afterAll, expect, mock, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as tuiStub from "./tui-stub.ts";

// A bun mock is shared by every test file, so the keys are the same ones the other screen tests stand in for.
const KEYS: Record<string, string> = { right: "\x1b[C", left: "\x1b[D", up: "\x1b[A", down: "\x1b[B", tab: "\t", "shift+tab": "\x1b[Z", escape: "\x1b", q: "q", "ctrl+c": "\x03", enter: "\r", s: "s", r: "r", y: "y" };
mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub, matchesKey: (data: string, id: string) => data === KEYS[id] }));

delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_HOME;
const projectRoot = process.env.ATLAS_PROJECT_ROOT;
delete process.env.ATLAS_PROJECT_ROOT;

const { openTodos, registerHome } = await import("./home.ts");
const { lendSubmit } = await import("./kit.ts");
const { noticeOf } = await import("./notices.ts");

const tmp = mkdtempSync(join(tmpdir(), "atlas-pi-home-"));
afterAll(() => {
	lendSubmit(undefined);
	if (projectRoot !== undefined) process.env.ATLAS_PROJECT_ROOT = projectRoot;
	rmSync(tmp, { recursive: true, force: true });
});

const plain = (text: string) => text.replace(/\x1b\[[0-9;]*m/g, "");
const tick = () => new Promise((r) => setTimeout(r, 10));
const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000);
const SESSIONS = [
	{ id: "now", path: "/s/now", firstMessage: "this one", modified: ago(0) },
	{ id: "s1", path: "/s/1", name: "fix the footer", firstMessage: "x", modified: ago(5) },
	{ id: "s2", path: "/s/2", firstMessage: "add a home screen\nwith cards \x1b[2Jand more text that goes on and on and on", modified: ago(90) },
	{ id: "s3", path: "/s/3", firstMessage: "third", modified: ago(3000) },
	{ id: "s4", path: "/s/4", firstMessage: "too old", modified: ago(9000) },
];
const REPO = { branch: "main", files: [" M pi/home.ts", "?? notes.md"], ahead: 2, behind: 1, worktrees: [{ path: "/wt/x", branch: "worker/x", changed: 3, unmerged: 1 }], unchecked: 0, stashes: 1 };
const RUN = { id: "r-77", dir: "/r", agent: "implementer", goal: "wire the header", started: Date.now() - 3_600_000, done: false };
const LATELY = [60, 120, 240, 90].map((secs, i) => ({ asked: `q${i}`, at: i, secs, model: "", effort: "", score: 90, tests: i === 1 ? "red" : "green", ok: i !== 1, gates: 0, tokens: 0, context: 0, start: "" }));
const FULL = { sessions: async () => SESSIONS, repo: async () => REPO, runs: () => [RUN, { ...RUN, id: "old", done: true }], todos: async () => ["[docs] write the docs", "ship it"], lately: async () => LATELY };

function host(deps: any = FULL, { messages = false, mode = "tui", idle = true, confirm = true, command = false } = {}) {
	const events: Record<string, any> = {};
	const commands: Record<string, any> = {};
	const shortcuts: Record<string, any> = {};
	const h: any = { events, commands, shortcuts, editor: "", switched: [], asked: 0, header: undefined, overlay: undefined, closed: 0 };
	registerHome({ on: (e, f) => void (events[e] = f) }, { registerCommand: (n: string, c: any) => (commands[n] = c), registerShortcut: (k: string, s: any) => (shortcuts[k] = s) } as any, deps);
	const tui = { requestRender() {}, terminal: { rows: 30 } };
	h.ctx = {
		mode,
		cwd: "/work/tech-tools",
		isIdle: () => idle,
		sessionManager: { getSessionId: () => "now", getEntries: () => (messages ? [{ type: "message" }] : []) },
		ui: {
			setHeader: (factory: any) => (h.header = factory(tui, {})),
			getEditorText: () => h.editor,
			setEditorText: (t: string) => (h.editor = t),
			notify: (t: string) => (h.note = t),
			confirm: async () => (h.asked++, confirm),
			custom: (factory: any) => new Promise((resolve) => (h.overlay = factory(tui, {}, {}, (v: unknown) => (h.closed++, resolve(v))))),
		},
	};
	h.commandCtx = { ...h.ctx, switchSession: async (path: string) => (h.switched.push(path), { cancelled: false }) };
	if (command) h.ctx = h.commandCtx;
	return h;
}

async function started(h: any) {
	await h.events.session_start({}, h.ctx);
	await tick();
	return h;
}
const screen = (c: any, width = 100): string[] => c.render(width).map(plain);
/** Clicks the first occurrence of `text`; returns whether something took it. */
function click(c: any, text: string, width = 100) {
	const lines = screen(c, width);
	const y = lines.findIndex((l) => l.includes(text));
	expect(y).toBeGreaterThanOrEqual(0);
	return !!c.handleMouse({ type: "click", button: "left", y, x: Bun.stringWidth(lines[y]!.slice(0, lines[y]!.indexOf(text))) })?.handled;
}
async function overlay(h: any) {
	const done = h.commands.home.handler("", h.commandCtx);
	await tick();
	return { c: h.overlay, done, press: (k: string) => h.overlay.handleInput(k) };
}

test("registers /home and ctrl+alt+h, and draws no header outside the TUI", async () => {
	const h = await started(host(FULL, { mode: "print" }));
	expect(Object.keys(h.commands)).toEqual(["home"]);
	expect(Object.keys(h.shortcuts)).toEqual(["ctrl+alt+h"]);
	expect(h.header).toBeUndefined();
});

test("off in a worker and by knob", () => {
	for (const name of ["ATLAS_PI_WORKER", "ATLAS_PI_HOME"]) {
		process.env[name] = name === "ATLAS_PI_HOME" ? "off" : "1";
		expect(Object.keys(host().commands)).toEqual([]);
		delete process.env[name];
	}
});

test("the header fits the screen, and shows what to go back to, what is open, the repository and how it went", async () => {
	const h = await started(host());
	for (const width of [20, 24, 40, 60, 89, 90, 100, 160]) {
		const lines = screen(h.header, width);
		expect(lines.length).toBeLessThanOrEqual(24); // of the 30 rows, the prompt stays on screen
		for (const line of lines) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(width);
	}
	for (const width of [60, 100, 160]) {
		const text = screen(h.header, width).join("\n");
		for (const want of ["tech-tools", "Pick up where you left off", "fix the footer", "5m ago", "third", "2d ago", "Left open", "implementer: wire the header", "cut off 1h ago", "write the docs", "to do", "Repository", "main", "2 changed files", "Lately", "3 of 4 requests passed the checks"]) expect(text).toContain(want);
		expect(text).not.toMatch(/\[docs\]|ctrl|⌃|\besc\b/i);
		expect(text).not.toContain("this one");
		expect(text).not.toContain("\x1b");
	}
});

test("a first session gets requests to start with; nothing is called clean when git failed, or empty when it could not be read", async () => {
	const none = { sessions: async () => [], repo: async () => undefined, runs: () => [], todos: async () => [], lately: async () => [] };
	const fresh = await started(host(none));
	const first = screen(fresh.header).join("\n");
	expect(first).toContain("A good first request");
	expect(first).not.toMatch(/Left open|Lately|Repository|uncommitted|not committed/);
	expect(click(fresh.header, "Run the checks")).toBe(true);
	await tick();
	expect(fresh.editor).toBe("Run the checks and fix what fails"); // in the prompt, not sent
	const dirty = await started(host({ ...none, repo: async () => REPO }));
	expect(screen(dirty.header).join("\n")).toContain("Review the changes that are not committed yet");

	const broken = await started(host({ ...FULL, repo: async () => ({ branch: "main", unchecked: 0 }), todos: async () => Promise.reject(new Error("bad")) }));
	const text = screen(broken.header).join("\n");
	expect(text).toContain("status unknown");
	expect(text).not.toMatch(/clean|nothing changed/);
	expect(text).toContain("implementer");
	const unread = await started(host({ ...FULL, sessions: async () => Promise.reject(new Error("x")), runs: () => [], todos: async () => Promise.reject(new Error("x")) }));
	const failed = screen(unread.header).join("\n");
	expect(failed).toContain("The earlier sessions could not be read.");
	expect(failed).toContain("What was left open could not be read.");
	expect(failed).not.toContain("first request");
});

test("a session with messages has no header, and the first message takes it away", async () => {
	let reads = 0;
	const h = await started(host({ ...FULL, sessions: async () => (reads++, SESSIONS) }, { messages: true }));
	expect(screen(h.header)).toEqual([]);
	expect(reads).toBe(0);
	const fresh = await started(host());
	expect(screen(fresh.header).length).toBeGreaterThan(1);
	fresh.events.message_start({}, fresh.ctx);
	expect(screen(fresh.header)).toEqual([]);
});

test("an unfinished setup is a button beside the name", async () => {
	noticeOf("Atlas ready (run /skill:atlas-setup to complete setup)");
	const lines: string[] = [];
	const h = await started(host());
	lendSubmit((line) => void lines.push(line));
	expect(click(h.header, "Finish setting up")).toBe(true);
	expect(lines).toEqual(["/skill:atlas-setup"]);
	lendSubmit(undefined);
});

test("header clicks: session submits /home open and keeps the draft, run fills the prompt, repo opens detail", async () => {
	const lines: string[] = [];
	const h = await started(host());
	lendSubmit((line) => {
		lines.push(line);
		h.editor = "";
	});
	h.editor = "half typed";
	for (const width of [60, 100, 160]) expect(click(h.header, "fix the", width)).toBe(true);
	await tick();
	expect(lines).toEqual(["/home open s1", "/home open s1", "/home open s1"]);
	expect(h.editor).toBe("half typed");
	expect(click(h.header, "implementer")).toBe(true);
	await tick();
	expect(h.editor).toBe('half typed\nCall atlas_agent with resume: "r-77" to continue the cut-off implementer run (wire the header).');
	expect(click(h.header, "Pick up")).toBe(false);
	expect(click(h.header, "changed files")).toBe(true);
	await tick();
	const detail = screen(h.overlay).join("\n");
	for (const want of ["?? notes.md", "worker/x: 3 changed, 1 unmerged", "Stashes: 1"]) expect(detail).toContain(want);
	lendSubmit(undefined);
});

test("overlay: boxed, within width, digits and arrows pick, esc leaves detail then closes", async () => {
	const h = host();
	const o = await overlay(h);
	for (const width of [60, 100, 160]) for (const line of screen(o.c, width)) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(width);
	o.press("8");
	expect(screen(o.c).join("\n")).toContain("Changed files");
	o.press("\x1b");
	expect(h.closed).toBe(0);
	o.press("\x1b[B");
	expect(screen(o.c).join("\n")).toMatch(/▌ ?add a home/);
	o.press("\r");
	await o.done;
	expect(h.switched).toEqual(["/s/2"]);
});

test("overlay: mouse picks through the frame, and close is clickable", async () => {
	for (const width of [60, 100, 160]) {
		const h = host();
		const o = await overlay(h);
		expect(click(o.c, "third", width)).toBe(true);
		await o.done;
		expect(h.switched).toEqual(["/s/3"]);
		const again = await overlay(h);
		expect(click(again.c, "Close", width)).toBe(true);
		await again.done;
		expect(h.closed).toBe(2);
	}
});

test("/home open switches, but asks first during a run", async () => {
	const no = host(FULL, { idle: false, confirm: false });
	await no.commands.home.handler("open s2", no.commandCtx);
	expect([no.asked, no.switched]).toEqual([1, []]);
	const yes = host(FULL, { idle: false });
	await yes.commands.home.handler("open s2", yes.commandCtx);
	expect([yes.asked, yes.switched]).toEqual([1, ["/s/2"]]);
	await yes.commands.home.handler("open nope", yes.commandCtx);
	expect(yes.note).toContain("nope");
});

test("agent_settled reads again only while the overlay shows", async () => {
	const fresh: boolean[] = [];
	const h = host({ ...FULL, repo: async (_cwd: string, o: any) => (fresh.push(!!o.fresh), REPO) });
	h.events.agent_settled({}, h.ctx);
	await tick();
	expect(fresh).toEqual([]);
	await overlay(h);
	h.events.agent_settled({}, h.ctx);
	await tick();
	expect(fresh).toEqual([false, true]);
});

test("open todos come from the project's board, without finished or archived ones", async () => {
	mkdirSync(join(tmp, ".atlas", ".run"), { recursive: true });
	const items = [{ content: "a", status: "pending" }, { content: "b", status: "completed" }, { content: "c", status: "in_progress", archived: true }, { content: "d", status: "blocked" }];
	writeFileSync(join(tmp, ".atlas", ".run", "todos.json"), JSON.stringify({ items }));
	expect(await openTodos(tmp)).toEqual(["a", "d"]);
});
