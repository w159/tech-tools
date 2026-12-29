import { afterEach, expect, mock, test } from "bun:test";
import * as tuiStub from "./tui-stub.ts";

mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub }));
const { doingRow, registerWorking } = await import("./working.ts");
const { panel } = await import("./side.ts");
const { can } = await import("./look.ts");

const saved = { ...process.env };
afterEach(() => {
	process.env = { ...saved };
	can(process.env);
});

function setup(env: Record<string, string> = {}) {
	delete process.env.ATLAS_PI_WORKER;
	delete process.env.ATLAS_PI_WORKING;
	delete process.env.ATLAS_REDUCED_MOTION;
	delete process.env.NO_COLOR;
	Object.assign(process.env, env);
	can(process.env);
	const handlers: Record<string, (e: any, c: any) => unknown> = {};
	const calls: [string, any][] = [];
	const state = { snap: undefined as any, listeners: new Set<() => void>() };
	let widget: any;
	const written: string[] = [];
	const screen = { requestRender() {}, terminal: { write: (text: string) => void written.push(text) } };
	const ui = {
		setWorkingVisible: (v: boolean) => calls.push(["loader", v]),
		setWidget: (_key: string, factory: any) => (widget = factory?.(screen)),
		setTitle: (v: string) => calls.push(["title", v]),
	};
	let stopped = 0;
	const ctx = { cwd: "/x/proj", ui, abort: () => void stopped++ };
	const live = {
		current: () => state.snap,
		subscribe: (cb: () => void) => (state.listeners.add(cb), () => void state.listeners.delete(cb)),
	};
	registerWorking({ on: (name: string, fn: any) => (handlers[name] = fn) }, { getSessionName: () => undefined } as any, live as any);
	const emit = (name: string, event: any = {}) => handlers[name]?.(event, ctx);
	const last = (kind: string) => calls.filter((c) => c[0] === kind).at(-1)?.[1];
	const lines = (width = 100): string[] => widget?.render(width).map(Bun.stripANSI) ?? [];
	const click = (text: string) => {
		const y = lines().findIndex((l) => l.includes(text));
		return widget.handleMouse({ type: "click", button: "left", x: lines()[y]!.indexOf(text), y });
	};
	return { handlers, calls, state, emit, last, lines, click, written, stopped: () => stopped };
}

const snap = { phase: "implement", seats: ["impl-a"] };

test("one row says what happens and stops it; Pi's own line is back when the run ends", async () => {
	const h = setup();
	await h.emit("session_start");
	await h.emit("agent_start");
	expect(h.last("loader")).toBe(false); // two lines that both say "working" would be one too many
	expect(h.lines()[0]!.trim()).toBe("");
	expect(h.lines()[1]).toContain("Thinking");
	expect(panel.doing).toBe(true);
	h.state.snap = snap;
	h.emit("tool_execution_start", { toolCallId: "1", toolName: "bash" });
	expect(h.lines()[1]).toContain("Using bash");
	expect(h.last("title")).toBe("π - proj - implement");
	h.emit("tool_execution_end", { toolCallId: "1" });
	expect(h.lines()[1]).toContain("Waiting for impl-a");
	h.click("Stop");
	expect(h.stopped()).toBe(1);

	h.emit("agent_settled");
	expect(h.lines()).toEqual([]);
	expect([h.last("loader"), h.last("title"), panel.doing, h.state.listeners.size]).toEqual([true, "π - proj", false, 0]);
});

test("a question from an extension shows as waiting; a screen the owner opened at rest does not", async () => {
	const h = setup();
	await h.emit("session_start");
	h.emit("ui_prompt_start", { kind: "custom" });
	expect(h.lines()).toEqual([]);
	h.emit("ui_prompt_end", { kind: "custom" });
	h.emit("ui_prompt_start", { kind: "confirm" });
	expect(h.lines()[1]).toContain("Waiting for your answer");
	expect(h.lines()[1]).not.toContain("Stop");
	expect(h.last("title")).toBe("π - proj - waiting for you");
	h.emit("ui_prompt_end", { kind: "confirm" });
	expect(h.last("title")).toBe("π - proj");
	h.emit("agent_start");
	h.emit("ui_prompt_start", { kind: "select" });
	h.emit("ui_prompt_end", { kind: "select" });
	expect(h.last("title")).toBe("π - proj - working");
	expect(h.lines()[1]).toContain("Thinking");
	h.emit("agent_settled");
});

test("the window's own progress bar only on request and where the terminal has one, and it is cleared", async () => {
	const none = setup({ TERM_PROGRAM: "Apple_Terminal", TERM: "xterm-256color" });
	await none.emit("session_start");
	none.emit("agent_start");
	none.emit("agent_settled");
	expect(none.written).toEqual([]);
	delete process.env.TMUX;
	const h = setup({ TERM_PROGRAM: "ghostty", TERM: "xterm-ghostty", ATLAS_PI_PROGRESS: "on" });
	await h.emit("session_start");
	h.emit("agent_start");
	h.emit("agent_settled");
	expect(h.written.at(0)).toBe("\x1b]9;4;3\x07");
	expect(h.written.at(-1)).toBe("\x1b]9;4;0\x07");
	const off = setup({ TERM_PROGRAM: "ghostty", ATLAS_PI_PROGRESS: "" }); // the panel has the plan: the bar is there for who asks
	await off.emit("session_start");
	off.emit("agent_start");
	expect(off.written).toEqual([]);
	off.emit("agent_settled");
});

test("reduced motion holds the mark still; the off switches register nothing", () => {
	setup({ ATLAS_REDUCED_MOTION: "1" });
	const at = (now: number) => doingRow({ text: "Thinking", asking: false }, 60, tuiStub as any, now).line;
	expect(at(0)).toBe(at(777));
	setup();
	expect(at(0)).not.toBe(at(777));
	expect(Object.keys(setup({ ATLAS_PI_WORKING: "off" }).handlers)).toEqual([]);
	expect(Object.keys(setup({ ATLAS_PI_WORKER: "1" }).handlers)).toEqual([]);
});

test("wide characters, emoji and the plan fit any width, and Stop stays longest", () => {
	setup();
	const WIDE = "調査担当🧑‍🚀é-レビュー👩‍👩‍👧".repeat(6);
	for (const width of [20, 40, 80, 200]) {
		const line = Bun.stripANSI(doingRow({ text: WIDE, secs: 75, asking: false, plan: { done: 2, of: 6 }, stop() {} }, width, tuiStub as any).line);
		expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
		expect(line).toContain("Stop");
		if (width >= 80) expect(line).toMatch(/2 of 6 .*1:15/);
	}
});
