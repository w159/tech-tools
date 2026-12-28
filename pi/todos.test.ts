import { afterAll, afterEach, expect, mock, test } from "bun:test";
import * as tuiStub from "./tui-stub.ts";

mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub }));
const { hasOpenPlan, registerPlan, registerTodos, setPlanMissing, todoRows } = await import("./todos.ts");
const { resetBoard, setBoard } = await import("./kit.ts");
afterEach(resetBoard);

const cut = (text: string, width: number) => tuiStub.truncateToWidth(text, width, "\u2026");
const list = [
	{ content: "[implement] write it", status: "completed", evidence: "bun test: 3 pass" },
	{ content: "[research] read it", status: "completed", evidence: "pi/todos.ts:1" },
	{ content: "[verify] run it", status: "in_progress" },
	{ content: "[docs] describe it", status: "pending" },
	{ content: "no phase", status: "completed" },
];
const proof = (state: any) => setBoard({ proof: { state, files: [], check: "" } });

async function mounted(entries: any[] = []) {
	const on: Record<string, any[]> = {};
	const pi = { on: (name: string, fn: any) => (on[name] ??= []).push(fn), appendEntry: (customType: string, data: any) => entries.push(structuredClone({ type: "custom", customType, data })) };
	let factory: any;
	const ctx = { sessionManager: { getBranch: () => entries, getSessionId: () => "s1" }, ui: { setWidget: (_key: string, next: any) => (factory = next) } };
	registerPlan(pi as any);
	registerTodos(pi as any);
	const emit = async (name: string, event: any = {}) => {
		for (const fn of on[name] ?? []) await fn(event, ctx);
	};
	await emit("session_start");
	return {
		emit,
		entries,
		write: (todos: any[], over = {}) => emit("tool_result", { toolName: "todo_write", input: { todos }, ...over }),
		rows: (width = 100): string[] => factory?.({}, {}).render(width) ?? [],
	};
}
// test files share the module: leave it without a list
afterAll(async () => (await mounted()).emit("session_shutdown"));

const struck = (rows: string[]) => rows.filter((row) => row.includes("\x1b[9m")).map((row) => Bun.stripANSI(row).trim());

test("groups by gate phase in gate order, and strikes only what is verified", () => {
	const rows = todoRows(list, new Set(["[research] read it"]), 100, 18, cut);
	expect(rows.map((row) => Bun.stripANSI(row).trimEnd())).toEqual([
		" Todo  1 of 5 verified",
		" \u2713 research 1/1",
		"   \u2713 read it",
		expect.stringContaining("implement 0/1"),
		"   \u25d0 write it  done, not verified",
		expect.stringContaining("verify 0/1"),
		"   \u25b8 run it",
		expect.stringContaining("docs 0/1"),
		"   \u25cb describe it",
		expect.stringContaining("other 0/1"),
		"   \u25d0 no phase  done, not verified",
	]);
	expect(struck(rows)).toEqual(["\u2713 research 1/1", "\u2713 read it"]);
});

test("a short or narrow terminal keeps the running item and every line fits", () => {
	for (const max of [4, 6, 9]) {
		const rows = todoRows(list, new Set(), 24, max, cut);
		expect(rows.length).toBeLessThanOrEqual(max);
		expect(rows.join("")).toContain("run it");
		for (const row of rows) expect(Bun.stringWidth(row)).toBeLessThanOrEqual(24);
	}
});

test("the tool fills the list; code is verified only once a check passed after the last edit", async () => {
	const h = await mounted();
	proof("unproven");
	await h.write(list);
	expect(hasOpenPlan()).toBe(true);
	expect(struck(h.rows())).toEqual(["\u2713 research 1/1", "\u2713 read it"]);
	proof("proven");
	expect(struck(h.rows())).toContain("\u2713 write it");
	proof("unproven"); // a later edit belongs to a later item
	expect(struck(h.rows())).toContain("\u2713 write it");
	expect(struck(h.rows()).join()).not.toContain("no phase"); // no evidence, never verified
	await h.write(list.map((t) => ({ ...t, status: "pending" })));
	expect(struck(h.rows())).toEqual([]);
	await h.emit("session_shutdown");
});

test("a failed call changes nothing, a reload brings the list back, a new request clears a finished one", async () => {
	const h = await mounted();
	await h.write(list);
	await h.write([], { isError: true });
	const again = await mounted(h.entries);
	expect(again.rows()).toEqual(h.rows());
	expect(again.rows().length).toBeGreaterThan(5);
	await again.emit("before_agent_start", { messageType: "user" });
	expect(again.rows().length).toBeGreaterThan(5); // work is open
	await again.write([list[0]!]);
	await again.emit("before_agent_start", { messageType: "user" });
	expect(again.rows()).toEqual([]);
	setPlanMissing(true);
	expect(again.rows().join()).toContain("no list yet");
	setPlanMissing(false);
	await again.emit("session_shutdown");
	await h.emit("session_shutdown");
});

test("plan text cannot send control codes to the terminal", () => {
	const rows = todoRows([{ content: "[docs] a\x1b[2J\x07\nb", status: "pending" }], new Set(), 80, 9, cut);
	expect(rows.join("")).toContain("a b");
	expect(rows.join("")).not.toMatch(/\x1b\[2J|\x07|\n/);
});
