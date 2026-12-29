import { afterAll, afterEach, expect, test } from "bun:test";
import { resetBoard, setBoard } from "./kit.ts";
import { hasOpenPlan, onPlan, planMissing, registerPlan, setPlanMissing, steps } from "./todos.ts";
afterEach(resetBoard);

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
	const ctx = { sessionManager: { getBranch: () => entries, getSessionId: () => "s1" } };
	registerPlan(pi as any);
	const emit = async (name: string, event: any = {}) => {
		for (const fn of on[name] ?? []) await fn(event, ctx);
	};
	await emit("session_start");
	return {
		emit,
		entries,
		write: (todos: any[], over = {}) => emit("tool_result", { toolName: "todo_write", input: { todos }, ...over }),
	};
}
// test files share the module: leave it without a list
afterAll(async () => (await mounted()).emit("session_shutdown"));

const states = () => Object.fromEntries(steps(true).map((s) => [s.text, s.state]));

test("each step names its phase, and is done only when it is verified", async () => {
	const h = await mounted();
	proof("unproven");
	await h.write(list);
	expect(hasOpenPlan()).toBe(true);
	expect(steps(true)).toEqual([
		{ text: "Write it", phase: "implement", state: "unchecked" }, // an edit has no passing check yet
		{ text: "Read it", phase: "research", state: "done" },
		{ text: "Run it", phase: "verify", state: "now" },
		{ text: "Describe it", phase: "docs", state: "next" },
		{ text: "No phase", phase: "other", state: "unchecked" }, // no evidence, never verified
	]);
	expect(steps(false).find((s) => s.text === "Run it")!.state).toBe("held"); // nothing runs now
	await h.emit("session_shutdown");
});

test("code is verified once a check passes after the last edit, and stays so until it is reopened", async () => {
	const h = await mounted();
	proof("unproven");
	await h.write(list);
	proof("proven");
	expect(states()["Write it"]).toBe("done");
	proof("unproven"); // a later edit belongs to a later item
	expect(states()["Write it"]).toBe("done");
	expect(states()["No phase"]).toBe("unchecked");
	await h.write(list.map((t) => ({ ...t, status: "pending" })));
	expect(new Set(Object.values(states()))).toEqual(new Set(["next"]));
	await h.emit("session_shutdown");
});

test("a failed call changes nothing, a reload brings the list back, a new request clears a finished one", async () => {
	const h = await mounted();
	await h.write(list);
	const before = steps();
	await h.write([], { isError: true });
	const again = await mounted(h.entries);
	expect(steps()).toEqual(before);
	await again.emit("before_agent_start", { messageType: "user" });
	expect(steps()).toHaveLength(5); // work is open
	await again.write([list[0]!]);
	await again.emit("before_agent_start", { messageType: "user" });
	expect(steps()).toEqual([]);
	await again.emit("session_shutdown");
	await h.emit("session_shutdown");
});

test("a screen hears of each change, and ATLAS_PI_TODOS=off hides the list but keeps it for the gates", async () => {
	const h = await mounted();
	let heard = 0;
	const stop = onPlan(() => void heard++);
	await h.write(list);
	setPlanMissing(true);
	expect(heard).toBe(2);
	expect(planMissing()).toBe(true);
	process.env.ATLAS_PI_TODOS = "off";
	expect([steps(), planMissing(), hasOpenPlan()]).toEqual([[], false, true]);
	delete process.env.ATLAS_PI_TODOS;
	setPlanMissing(false);
	stop();
	const last = heard;
	await h.write(list);
	expect(heard).toBe(last);
	await h.emit("session_shutdown");
});

test("plan text cannot send control codes to the terminal", async () => {
	const h = await mounted();
	await h.write([{ content: "[docs] a\x1b[2J\x07\nb", status: "pending" }]);
	expect(steps()[0]!.text).toBe("A b");
	await h.emit("session_shutdown");
});
