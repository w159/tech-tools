// The live picture of one session: what the host reports, joined with what Atlas writes on disk.
import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { LiveSession } from "./live";

const SID = "abcdef123456";
const CHAN = "shop@main/lead-abcdef";

function rig(options: { gates?: () => unknown[] } = {}) {
	const root = join(mkdtempSync(join(tmpdir(), "live-")), "shop");
	const run = join(root, ".atlas", ".run");
	for (const dir of ["phase", "teams", "board", "logs"]) mkdirSync(join(run, dir), { recursive: true });
	const clock = { now: 1_700_000_000_000 };
	const put = (path: string, value: unknown) => writeFileSync(join(run, path), typeof value === "string" ? value : JSON.stringify(value));
	const live = new LiveSession({ cwd: root, session: SID, env: { ATLAS_PROJECT_ROOT: root }, now: () => clock.now, gates: async () => (options.gates?.() ?? []) as never });
	const after = (secs: number) => void (clock.now += secs * 1000);
	return { root, put, live, clock, after, done: () => (live.dispose(), rmSync(join(root, ".."), { recursive: true, force: true })) };
}
const call = (r: ReturnType<typeof rig>, id: string, name: string, input: unknown, failed = false, text = "") => {
	r.live.tool(id, name, input);
	r.live.toolEnd(id, name, input, failed, text);
};

test("a turn: the goal, the clock, what it does and what it took; at rest nothing polls", () => {
	const r = rig();
	expect(r.live.view().status).toBe("ready");
	expect(r.live.moving).toBe(false);
	r.live.prompt("Fix the cart total rounding\nmore words");
	r.live.start();
	r.after(5);
	r.live.tool("1", "read", { path: "src/cart.ts" });
	const now = r.live.view();
	expect([now.status, now.secs, r.live.raw().goal]).toEqual(["working", 5, "Fix the cart total rounding"]);
	expect(now.doing).toContain("cart.ts");
	r.live.toolEnd("1", "read", {}, false);
	call(r, "2", "edit", { path: "src/cart.ts" });
	r.live.prompt("and keep the exports"); // a message mid-turn only steers
	expect(r.live.view().secs).toBe(5);
	r.live.check();
	expect(r.live.view().status).toBe("checking");
	r.after(7);
	r.live.end();
	const end = r.live.view();
	expect([end.status, end.secs, end.toolCount, end.files]).toEqual(["done", 12, 2, 1]);
	r.after(100);
	expect(r.live.view().secs).toBe(12);
	expect(r.live.moving).toBe(false);
	r.done();
});

test("a failed and a stopped turn say so; the next prompt starts clean", () => {
	const r = rig();
	r.live.prompt("a");
	r.live.end({ error: '529 {"type":"error","error":{"message":"Overloaded"}}' });
	expect(r.live.view().status).toBe("failed");
	expect(r.live.view().headline).toContain("Overloaded");
	r.live.prompt("b");
	expect(r.live.view().status).toBe("working");
	r.live.end({ aborted: true });
	expect(r.live.view().status).toBe("stopped");
	r.done();
});

test("tests: red before the change, green after it, stale once code moved again", () => {
	const r = rig();
	const state = () => r.live.raw().proof?.state;
	r.live.prompt("x");
	call(r, "1", "bash", { command: "python3 -m pytest -q" }, true, "1 failed in 0.1s");
	expect(state()).toBe("red");
	r.after(1);
	call(r, "2", "edit", { path: "app.py" });
	r.after(1);
	call(r, "3", "bash", { command: "python3 -m pytest -q" }, false, "2 passed in 0.1s");
	expect(state()).toBe("green");
	r.after(1);
	call(r, "4", "edit", { path: "docs/notes.md" }); // words are not code
	expect(state()).toBe("green");
	call(r, "5", "edit", { path: "app.py" });
	expect(state()).toBe("stale");
	r.done();
});

test("the plan is this session's; a half-written board keeps the last good rows", () => {
	const r = rig();
	r.put("todos.json", { items: [{ content: "[implement] mine", status: "in_progress", session_id: SID }, { content: "other", status: "pending", session_id: "zz" }, { content: "old", status: "completed", session_id: SID, archived: true }] });
	r.live.refresh();
	expect(r.live.view().plan.map((p) => p.text)).toEqual(["Mine"]);
	r.put("todos.json", "{ torn");
	r.live.refresh();
	expect(r.live.view().plan).toHaveLength(1);
	r.done();
});

test("workers: queued with their goal once sent, running with their tool once listed, kept after a reap, gone at the next prompt", () => {
	const r = rig();
	r.live.prompt("x");
	r.live.expect([{ name: "scout", role: "explorer", goal: "Find the callers" }, { name: "late" }]);
	expect(r.live.raw().agents.map((a) => [a.name, a.state, a.goal])).toEqual([["scout", "queued", "Find the callers"], ["late", "queued", undefined]]);
	const at = r.clock.now / 1000;
	r.put("channels.json", { channels: { [CHAN]: { members: [{ name: "lead-abcdef", role: "lead" }, { name: "scout", role: "subagent", joined: at }] }, "shop@main/lead-zzzzzz": { members: [{ name: "stranger", joined: at }] } } });
	r.put("logs/scout.tool.json", { tool: "read", target: "cart.ts", active: true, calls: [at, at] });
	r.live.refresh();
	expect(r.live.raw().agents).toMatchObject([{ name: "scout", state: "running", role: "explorer", goal: "Find the callers", calls: 2 }, { name: "late", state: "queued" }]);
	expect(r.live.raw().agents[0]!.doing).toContain("cart.ts");
	expect(r.live.agentsRunning).toBe(true);
	r.live.wait();
	expect(r.live.view().doing).toBe("Waiting for 2 agents");
	r.after(3);
	r.put("channels.json", { channels: {} }); // reaped
	r.live.expect([{ name: "late" }], true);
	r.live.refresh();
	expect(r.live.raw().agents.map((a) => [a.name, a.state])).toEqual([["scout", "done"]]);
	r.live.end();
	expect(r.live.agentsRunning).toBe(false);
	r.live.prompt("y");
	expect(r.live.raw().agents).toEqual([]);
	r.done();
});

test("a lead named by ATLAS_LEAD_NAME finds its workers under that name", () => {
	const r = rig();
	const named = new LiveSession({ cwd: r.root, session: SID, env: { ATLAS_PROJECT_ROOT: r.root, ATLAS_LEAD_NAME: "captain" }, now: () => r.clock.now, gates: async () => [] });
	r.put("channels.json", { channels: { "shop@main/captain": { members: [{ name: "scout", joined: r.clock.now / 1000 }] } } });
	named.refresh();
	expect(named.raw().agents.map((a) => a.name)).toEqual(["scout"]);
	named.dispose();
	r.done();
});

test("gates are read at most once in eight seconds; a refused Stop is this turn's only", async () => {
	let reads = 0;
	const r = rig({ gates: () => (reads++, [{ id: "g", title: "docs changelog", lines: [{ label: "docs changelog", ok: false }] }]) });
	await Bun.sleep(0);
	for (let i = 0; i < 5; i++) r.live.refresh();
	await Bun.sleep(0);
	expect(reads).toBe(1);
	r.after(9);
	r.live.refresh();
	await Bun.sleep(0);
	expect(reads).toBe(2);
	expect(r.live.view().gates.open).toHaveLength(1);
	r.done();
});
