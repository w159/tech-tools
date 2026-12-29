import { afterEach, expect, mock, test } from "bun:test";
import * as tuiStub from "./tui-stub.ts";

mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub }));
const { registerWorking } = await import("./working.ts");

const saved = { ...process.env };
afterEach(() => {
	process.env = { ...saved };
});

function setup(env: Record<string, string> = {}) {
	delete process.env.ATLAS_PI_WORKER;
	delete process.env.ATLAS_PI_WORKING;
	delete process.env.ATLAS_REDUCED_MOTION;
	delete process.env.NO_COLOR;
	Object.assign(process.env, env);
	const handlers: Record<string, (e: any, c: any) => unknown> = {};
	const calls: [string, any][] = [];
	const state = { snap: undefined as any, listeners: new Set<() => void>() };
	const ui = {
		setWorkingMessage: (v?: string) => calls.push(["message", v]),
		setWorkingIndicator: (v?: any) => calls.push(["indicator", v]),
		setTitle: (v: string) => calls.push(["title", v]),
	};
	const ctx = { cwd: "/x/proj", ui };
	const live = {
		current: () => state.snap,
		subscribe: (cb: () => void) => (state.listeners.add(cb), () => void state.listeners.delete(cb)),
	};
	registerWorking({ on: (name: string, fn: any) => (handlers[name] = fn) }, { getSessionName: () => undefined } as any, live as any);
	const emit = (name: string, event: any = {}) => handlers[name]?.(event, ctx);
	const last = (kind: string) => calls.filter((c) => c[0] === kind).at(-1)?.[1];
	return { handlers, calls, state, emit, last };
}

const snap = { phase: "implement", seats: ["impl-a"] };

test("shows phase, tool and running seats, then restores Pi's defaults on settle", () => {
	const h = setup();
	h.emit("agent_start");
	expect(h.last("message")).toBeUndefined(); // no snapshot, no tool: Pi's own text
	expect(h.last("indicator").frames.length).toBe(10);
	h.state.snap = snap;
	h.emit("tool_execution_start", { toolCallId: "1", toolName: "bash" });
	expect(h.last("message")).toBe("implement | bash | 1 seat: impl-a");
	expect(h.last("title")).toBe("π - proj - implement");
	h.emit("tool_execution_end", { toolCallId: "1" });
	expect(h.last("message")).toBe("implement | 1 seat: impl-a");

	const before = h.calls.length;
	for (const cb of h.state.listeners) cb(); // an unchanged poll must not restart the spinner
	expect(h.calls.length).toBe(before);

	h.emit("agent_settled");
	expect(h.calls.slice(-3)).toEqual([["message", undefined], ["indicator", undefined], ["title", "π - proj"]]);
	expect(h.state.listeners.size).toBe(0);
});

test("a prompt shows waiting, holds still, and goes back", () => {
	const h = setup();
	h.emit("ui_prompt_start");
	expect(h.last("message")).toBe("waiting for you");
	expect(h.last("indicator").frames.length).toBe(1);
	h.emit("ui_prompt_end");
	expect(h.last("title")).toBe("π - proj"); // idle prompt: back to default
	h.emit("turn_start");
	h.emit("ui_prompt_start");
	h.emit("ui_prompt_end");
	expect(h.last("indicator").frames.length).toBe(10);
	expect(h.last("title")).toBe("π - proj - working");
});

test("reduced motion, width and the off switches", () => {
	const still = setup({ ATLAS_REDUCED_MOTION: "1" });
	still.emit("agent_start");
	expect(still.last("indicator").frames.length).toBe(1);

	const columns = process.stdout.columns;
	for (const width of [20, 80, 200]) {
		process.stdout.columns = width;
		const h = setup();
		h.state.snap = { ...snap, squad: Array.from({ length: 30 }, (_, i) => ({ name: `implementer-${i}`, state: "running" })) };
		h.emit("agent_start");
		expect(h.last("message").length).toBeLessThanOrEqual(width - 6);
	}
	process.stdout.columns = columns;

	expect(Object.keys(setup({ ATLAS_PI_WORKING: "off" }).handlers)).toEqual([]);
	expect(Object.keys(setup({ ATLAS_PI_WORKER: "1" }).handlers)).toEqual([]);
});

test("wide characters and emoji in names fit the working row", () => {
	const columns = process.stdout.columns;
	const WIDE = "調査担当🧑‍🚀é-レビュー👩‍👩‍👧".repeat(6);
	for (const width of [20, 40, 80, 200]) {
		process.stdout.columns = width;
		const h = setup();
		h.state.snap = { ...snap, squad: [{ name: WIDE, state: "running" }] };
		h.emit("agent_start");
		h.emit("tool_execution_start", { toolCallId: "1", toolName: WIDE });
		expect(Bun.stringWidth(h.last("message"))).toBeLessThanOrEqual(width - 6);
	}
	process.stdout.columns = columns;
});
