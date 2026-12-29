// The card and the board on omp: who gets them, what the events do to them, the pointer, the keys and the knobs.
import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { LiveSession } from "./live";
import { CARD, mouseOn, registerPanel } from "./panel";

const strip = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");
const theme = { dark: true, depth: "truecolor", hex: () => "#dcdce6" };
const nodes = {
	jsx: (kind: string, props: Record<string, unknown>) => ({ kind, ...props }),
	signal: (v: number) => Object.assign(() => v, { peek: () => v, set: (n: number) => void (v = n) }),
};

function rig(o: { env?: Record<string, string>; mouse?: boolean; nodes?: object; rows?: number } = {}) {
	const cwd = join(mkdtempSync(join(tmpdir(), "omp-panel-")), "shop");
	mkdirSync(join(cwd, ".atlas", ".run"), { recursive: true });
	const env = { TERM: "xterm-256color", ATLAS_PROJECT_ROOT: cwd, ...o.env };
	const handlers: Record<string, ((e: unknown, c: unknown) => unknown)[]> = {};
	const commands: Record<string, { handler: (args: string, ctx: unknown) => Promise<void> }> = {};
	const widgets = new Map<string, any>();
	const lives: LiveSession[] = [];
	const boards: any[] = [];
	const host = { requestRender: () => {}, size: () => ({ columns: 120, rows: o.rows ?? 40 }) };
	const ui = {
		setWidget: (key: string, content: any) => (content ? widgets.set(key, content(host, theme)) : widgets.delete(key)),
		custom: (factory: any, options: unknown) => new Promise<void>((done) => boards.push({ view: factory(host, theme, undefined, done), options })),
	};
	const pi = {
		on: (name: string, fn: any) => void (handlers[name] ??= []).push(fn),
		registerCommand: (name: string, def: any) => void (commands[name] = def),
		pi: { settings: { getProjectSettings: () => ({}), getGlobalSettings: () => ({ tui: { mouse: o.mouse === true } }) } },
	};
	const panel = registerPanel(pi as never, { env, nodes: o.nodes ?? nodes, live: (opt) => (lives.push(new LiveSession({ ...opt, gates: async () => [] })), lives.at(-1)!) } as never);
	const ctx = { cwd, hasUI: true, agent: { kind: "main" }, ui, sessionManager: { getSessionId: () => "s1" } };
	const emit = (name: string, event: unknown = {}, c: unknown = ctx) => handlers[name]?.forEach((h) => h(event, c));
	const show = (cols = 120) => (widgets.get(CARD)?.paint ?? widgets.get(CARD)?.render)?.(cols).map(strip) as string[] | undefined;
	return { panel, ctx, emit, show, widgets, commands, boards, lives, end: () => lives.forEach((l) => l.dispose()) };
}

test("the card opens with the session, follows a turn and closes with the session", () => {
	const r = rig();
	r.emit("session_start");
	expect(r.show()!.join("\n")).toContain("shop");
	r.emit("before_agent_start", { reason: "prompt", prompt: "Fix the cart total" });
	r.emit("agent_start");
	r.emit("tool_execution_start", { toolCallId: "1", toolName: "read", args: { path: "src/cart.ts" } });
	expect(r.show()!.join("\n")).toMatch(/Fix the cart total[\s\S]*working[\s\S]*cart\.ts/);
	r.emit("tool_execution_end", { toolCallId: "1", toolName: "read", result: { content: [{ type: "text", text: "ok" }] } });
	r.emit("agent_end", { willContinue: true }); // a retry or a gate's continuation: the turn goes on
	expect(r.show()!.join("\n")).toContain("working");
	r.emit("message_end", { message: { role: "assistant", content: [{ type: "text", text: "Done." }] } });
	r.emit("session_stop");
	r.emit("agent_end", {});
	expect(r.show()!.join("\n")).toMatch(/✓ done/);
	r.emit("session_shutdown");
	expect(r.widgets.size).toBe(0);
	r.end();
});

test("a provider error is a failed turn, an abort a stopped one", () => {
	for (const [message, word] of [[{ stopReason: "error", errorMessage: "Overloaded" }, "failed"], [{ stopReason: "aborted" }, "stopped"]] as const) {
		const r = rig();
		r.emit("before_agent_start", { reason: "prompt", prompt: "x" });
		r.emit("message_end", { message: { role: "assistant", content: [], ...message } });
		r.emit("agent_end", {});
		expect(r.show()!.join("\n")).toContain(word);
		r.end();
	}
});

test("subagents, tmux workers and sessions without a UI get no card and move nothing", () => {
	const r = rig();
	r.emit("session_start", {}, { ...r.ctx, agent: { kind: "sub" } });
	r.emit("session_start", {}, { ...r.ctx, hasUI: false });
	expect(r.lives).toHaveLength(0);
	r.emit("session_start");
	r.emit("tool_execution_start", { toolCallId: "9", toolName: "bash", args: { command: "x" } }, { ...r.ctx, agent: { kind: "sub" } });
	r.emit("session_shutdown", {}, { ...r.ctx, agent: { kind: "sub" } }); // a finished worker does not close the lead's card
	expect(r.lives[0]!.raw().toolCount).toBe(0);
	expect(r.widgets.size).toBe(1);
	const worker = rig({ env: { ATLAS_WORKER_NAME: "w1" } });
	worker.emit("session_start");
	expect(worker.widgets.size).toBe(0);
	r.end();
});

test("another session in the same omp gets a card of its own", () => {
	const r = rig();
	r.emit("before_agent_start", { reason: "prompt", prompt: "first" });
	r.emit("session_switch", {}, { ...r.ctx, sessionManager: { getSessionId: () => "s2" } });
	expect(r.lives).toHaveLength(2);
	expect(r.show()!.join("\n")).not.toContain("first");
	r.end();
});

test("chips show and work only where omp reports the pointer (tui.mouse)", () => {
	const off = rig();
	off.emit("session_start");
	expect(off.show()!.join("\n")).not.toContain("Details");
	const r = rig({ mouse: true });
	r.emit("session_start");
	const line = r.show()!.findIndex((l) => l.includes("Details"));
	const card = r.widgets.get(CARD);
	const click = { row: line, col: r.show()![line]!.indexOf("Details") + 2, button: "left", action: "press" };
	expect(card.onMouse({ ...click, action: "move", button: "none" })).toBe(false);
	expect(card.onMouse({ ...click, col: 0, row: 99 })).toBe(false); // nothing there: the click stays omp's
	expect(card.onMouse({ ...click, button: "wheel-down" })).toBe(false); // the card leaves the wheel to the transcript
	expect(card.onMouse(click)).toBe(true);
	expect(r.show()!.join("\n")).toMatch(/Overview .*Plan .*Agents .*Checks .*Activity/);
	expect(card.onMouse({ ...click, button: "wheel-down" })).toBe(true);
	off.end();
	r.end();
});

test("/atlas opens the board on the whole screen, with keys and pointer; esc closes it and the card is back", async () => {
	const r = rig();
	r.emit("session_start");
	const closed = r.commands.atlas!.handler("plan", r.ctx);
	const { view, options } = r.boards[0];
	expect(options).toMatchObject({ overlay: true, fullscreen: true, mouse: "any" });
	const rows = () => view.paint(100).map(strip) as string[];
	expect(rows()).toHaveLength(40);
	const before = rows().join("\n");
	expect(view.onKey({ raw: "\t", kind: "press" })).toBe(true);
	expect(rows().join("\n")).not.toBe(before);
	expect(view.onKey({ raw: "z", kind: "press" })).toBe(false);
	expect(view.onKey({ raw: "\x1b", kind: "release" })).toBe(false);
	view.onKey({ raw: "\x1b", kind: "press" });
	await closed;
	expect(r.show()!.length).toBeGreaterThan(2);
	await r.commands.atlas!.handler("hide", r.ctx);
	expect(r.show()).toHaveLength(2);
	await r.commands.atlas!.handler("show", r.ctx);
	expect(r.show()!.length).toBeGreaterThan(2);
	r.end();
});

test("a host without pi-tui nodes draws plain rows", async () => {
	const r = rig({ nodes: {} });
	r.emit("session_start");
	expect(r.show()!.length).toBeGreaterThan(2);
	const closed = r.commands.atlas!.handler("", r.ctx);
	r.boards[0].view.handleInput("\x1b");
	await closed;
	r.end();
});

test("ATLAS_CARD=off: no widget, one line for the statusline; ATLAS_CHANNELS=off: no workers", () => {
	const off = rig({ env: { ATLAS_CARD: "off" } });
	expect(off.panel.line()).toBeUndefined();
	off.emit("before_agent_start", { reason: "prompt", prompt: "x" });
	expect(off.widgets.size).toBe(0);
	expect(off.panel.line()).toContain("Atlas working");
	const on = rig();
	on.emit("before_agent_start", { reason: "prompt", prompt: "x" });
	expect(on.panel.line()).toBeUndefined();
	on.panel.sent([{ name: "scout" }]);
	expect(on.lives[0]!.raw().agents).toHaveLength(1);
	const quiet = rig({ env: { ATLAS_CHANNELS: "off" } });
	quiet.emit("before_agent_start", { reason: "prompt", prompt: "x" });
	quiet.panel.sent([{ name: "scout" }]);
	expect(quiet.lives[0]!.raw().agents).toHaveLength(0);
	for (const x of [off, on, quiet]) x.end();
});

test("omp's mouse setting is read from the project first, then the person's own", () => {
	const s = (project: unknown, own: unknown) => ({ getProjectSettings: () => project, getGlobalSettings: () => own });
	expect(mouseOn(s({}, { tui: { mouse: true } }))).toBe(true);
	expect(mouseOn(s({ tui: { mouse: false } }, { tui: { mouse: true } }))).toBe(false);
	expect(mouseOn(s({}, { "tui.mouse": true }))).toBe(true);
	expect(mouseOn(undefined)).toBe(false);
	expect(mouseOn({ getProjectSettings: () => { throw new Error("not initialized"); } })).toBe(false);
});

test("the card names the newest screenshot of this work, and leaves out those of earlier work", () => {
	const r = rig();
	const looks = join(r.ctx.cwd, ".atlas", ".run", "looks");
	mkdirSync(looks);
	writeFileSync(join(looks, "01-old-page.png"), "");
	mkdirSync(join(r.ctx.cwd, ".atlas", "memory"));
	writeFileSync(join(r.ctx.cwd, ".atlas", "memory", "quality.json"), JSON.stringify({ runs: [{ at: Date.now() / 1000 - 60, secs: 9, ok: true, score: 90 }] }));
	r.emit("session_start");
	expect(r.lives[0]!.view().looks).toBeUndefined();
	r.emit("before_agent_start", { reason: "prompt", prompt: "Build a planner" });
	r.emit("agent_start");
	r.lives[0]!.refresh();
	expect(r.show()!.join("\n")).not.toContain("Looks");
	for (const name of ["02-board-empty.png", "03-board-phone.png", "notes.txt"]) writeFileSync(join(looks, name), "");
	r.lives[0]!.refresh();
	for (const cols of [120, 80]) expect(r.show(cols)!.join("\n")).toMatch(/Looks\s+2\s+board phone/);
	r.end();
});
