import { afterAll, beforeEach, expect, mock, test } from "bun:test";
import * as tuiStub from "./tui-stub.ts";

mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub }));
const { registerHabits } = await import("./habits.ts");
const { registerPlan } = await import("./todos.ts");
beforeEach(() => void delete process.env.ATLAS_PI_WORKER);

function session(tools = ["todo_write", "ctx_execute", "read", "edit"]) {
	const on: Record<string, any[]> = {};
	const pi: any = { on: (name: string, fn: any) => (on[name] ??= []).push(fn), appendEntry() {}, getActiveTools: () => tools };
	registerPlan(pi);
	registerHabits(pi);
	const ctx = { sessionManager: { getBranch: () => [] } };
	const emit = (name: string, event: any) => (on[name] ?? []).map((fn) => fn(event, ctx)).filter(Boolean)[0];
	emit("session_start", {});
	/** Runs one tool call; returns the refusal, or the text the result gained. */
	const call = (toolName: string, input: any = {}, text = "ok", over: any = {}) => {
		const refused = emit("tool_call", { toolName, input, ...over });
		if (refused) return refused;
		return emit("tool_result", { toolName, input, content: [{ type: "text", text }], ...over })?.content.at(-1).text;
	};
	return { on, emit, call };
}
afterAll(() => void session()); // test files share the plan module: leave it without a list

const plan = (status = "in_progress") => ({ todos: [{ content: "[implement] it", status }] });

test("work without a list is reminded at the third call and refused an edit after it", () => {
	const s = session();
	expect(s.call("read")).toBeUndefined();
	expect(s.call("edit")).toBeUndefined(); // a small fix needs no list
	expect(s.call("read")).toContain("todo_write");
	expect(s.call("read")).toBeUndefined();
	expect(s.call("edit")).toMatchObject({ block: true });
	expect(s.call("mcp__lean_ctx__ctx_patch")).toMatchObject({ block: true });
	expect(s.call("todo_write", plan())).toBeUndefined();
	expect(s.call("edit")).toBeUndefined();
});

test("a new request starts again, and a list still open carries over", () => {
	const s = session();
	s.call("todo_write", plan());
	s.emit("before_agent_start", { messageType: "user" });
	for (let i = 0; i < 5; i++) expect(s.call("edit")).toBeUndefined();
	s.call("todo_write", plan("completed"));
	expect(s.call("edit")).toBeUndefined();
	s.emit("before_agent_start", { messageType: "user" });
	for (let i = 0; i < 3; i++) s.call("read");
	expect(s.call("edit")).toMatchObject({ block: true });
});

test("a list nobody touches for 15 calls is mentioned", () => {
	const s = session();
	s.call("todo_write", plan());
	const said = Array.from({ length: 15 }, () => s.call("read"));
	expect(said.slice(0, 14).every((text) => text === undefined)).toBe(true);
	expect(said[14]).toContain("has not changed");
});

test("a large raw result names ctx_execute, instructions and nested calls do not", () => {
	const s = session();
	s.call("todo_write", plan());
	const big = "x".repeat(7000);
	expect(s.call("read", { path: "docs/a.md" }, big)).toBeUndefined();
	expect(s.call("read", { path: "a.ts" }, big, { parentToolCallId: "p" })).toBeUndefined();
	expect(s.call("read", { path: "a.ts" }, big)).toContain("ctx_execute");
	expect(s.call("read", { path: "b.ts" }, big)).toBeUndefined(); // every fifth, not every one
});

test("silent without the tools, in a worker and when switched off", () => {
	const s = session([]);
	for (let i = 0; i < 6; i++) expect(s.call("edit", {}, "x".repeat(7000))).toBeUndefined();
	for (const [name, value] of [["ATLAS_PI_WORKER", "1"], ["ATLAS_PI_HABITS", "off"]] as const) {
		process.env[name] = value;
		expect(session().on.tool_call).toBeUndefined();
		delete process.env[name];
	}
});
