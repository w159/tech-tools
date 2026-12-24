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
const FULL = { sessions: async () => SESSIONS, repo: async () => REPO, runs: () => [RUN, { ...RUN, id: "old", done: true }], todos: async () => ["write the docs", "ship it"] };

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

test("the header fits 14 rows and its width, and shows the facts", async () => {
	const h = await started(host());
	for (const width of [20, 24, 40, 60, 89, 90, 100, 160]) {
		const lines = screen(h.header, width);
		expect(lines.length).toBeLessThanOrEqual(14);
		for (const line of lines) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(width);
	}
	for (const width of [60, 100, 160]) {
		const text = screen(h.header, width).join("\n");
		for (const want of ["tech-tools", "CONTINUE", "REPO", "OPEN", "1 fix the", "3 third", "4 main ↑2 ↓1", "2 changed files, 1 stash", "1 worktree with work", "5 implementer", "todo: ship it"]) expect(text).toContain(want);
		expect(text).not.toContain("this one");
		expect(text).not.toContain("too old");
		expect(text).not.toContain("\x1b");
	}
	expect(screen(h.header, 100)[1]).toMatch(/CONTINUE.*REPO.*OPEN/);
});

test("narrow shows only cards with content; nothing is called clean when git failed", async () => {
	const empty = await started(host({ sessions: async () => [], repo: async () => undefined, runs: () => [], todos: async () => [] }));
	expect(screen(empty.header, 60)).toHaveLength(1);
	expect(screen(empty.header, 100).join("\n")).toContain("nothing open");
	const broken = await started(host({ ...FULL, repo: async () => ({ branch: "main", unchecked: 0 }), todos: async () => Promise.reject(new Error("bad")) }));
	const text = screen(broken.header, 100).join("\n");
	expect(text).toContain("status unknown");
	expect(text).not.toContain("clean");
	expect(text).toContain("implementer");
	const unread = await started(host({ ...FULL, sessions: async () => Promise.reject(new Error("x")), runs: () => [], todos: async () => Promise.reject(new Error("x")) }));
	const failed = screen(unread.header, 100).join("\n");
	expect(failed).toContain("could not read");
	expect(failed).not.toContain("no earlier sessions");
	expect(failed).not.toContain("nothing open");
});

test("a session with messages gets one line, and the first message collapses the header", async () => {
	let reads = 0;
	const h = await started(host({ ...FULL, sessions: async () => (reads++, SESSIONS) }, { messages: true }));
	expect(screen(h.header)).toHaveLength(1);
	expect(reads).toBe(0);
	const fresh = await started(host());
	expect(screen(fresh.header).length).toBeGreaterThan(1);
	fresh.events.message_start({}, fresh.ctx);
	expect(screen(fresh.header)).toHaveLength(1);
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
	expect(click(h.header, "CONTINUE")).toBe(false);
	expect(click(h.header, "changed files")).toBe(true);
	await tick();
	const detail = screen(h.overlay).join("\n");
	for (const want of ["?? notes.md", "worker/x: 3 changed, 1 unmerged", "STASHES 1"]) expect(detail).toContain(want);
	lendSubmit(undefined);
});

test("the header's /home pill opens the overlay", async () => {
	const h = await started(host(FULL, { messages: true }));
	expect(click(h.header, "/home")).toBe(true);
	await tick();
	expect(screen(h.overlay).join("\n")).toContain("esc close");
});

test("overlay: boxed, within width, digits and arrows pick, esc leaves detail then closes", async () => {
	const h = host();
	const o = await overlay(h);
	for (const width of [60, 100, 160]) for (const line of screen(o.c, width)) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(width);
	expect(screen(o.c)[0]).toStartWith("╭");
	o.press("4");
	expect(screen(o.c).join("\n")).toContain("CHANGED FILES");
	o.press("\x1b");
	expect(h.closed).toBe(0);
	o.press("\x1b[B");
	expect(screen(o.c).join("\n")).toContain("▸2 add a home");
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
		expect(click(again.c, "esc close", width)).toBe(true);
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
