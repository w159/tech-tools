// Loops on omp: a round is one line with its brief behind it, sent as an agent; omp's own loop and goal come first.
import { expect, test } from "bun:test";
import { registerLoops } from "./loops";

const BRIEF = "Atlas loop, round 2 of 10.\n\nTask: fix the tests\n\nThe loop ends when this command exits 0";

function rig(over: Record<string, unknown> = {}) {
	const handlers: Record<string, ((e: unknown, c: unknown) => unknown)[]> = {};
	const commands: Record<string, any> = {};
	const sent: [string, any][] = [];
	const calls: string[] = [];
	const notes: string[] = [];
	const hosts: any[] = [];
	const pi = { on: (n: string, fn: any) => void (handlers[n] ??= []).push(fn), registerCommand: (n: string, d: any) => void (commands[n] = d), sendUserMessage: (t: string, o: unknown) => void sent.push([t, o]) };
	const driver = (session: string) => ({
		open: async () => void calls.push(`open ${session}`),
		close: async () => void calls.push(`close ${session}`),
		began: () => void calls.push("began"),
		settled: async (how: object) => void calls.push(`settled ${JSON.stringify(how)}`),
		command: async (raw: string) => hosts.at(-1).taken() ?? `ran ${raw}`,
	});
	const loops = registerLoops(pi as never, () => {}, ((o: any) => (hosts.push(o), driver(o.session))) as never);
	let id = "s1";
	const ctx = { cwd: "/x", hasUI: true, agent: { kind: "main" }, sessionManager: { getSessionId: () => id }, isIdle: () => true, ui: { notify: (t: string) => void notes.push(t) }, ...over };
	const emit = async (n: string, e: unknown = {}) => (await Promise.all((handlers[n] ?? []).map((h) => h(e, ctx))))[0];
	return { loops, commands, sent, calls, notes, hosts, ctx, emit, session: (s: string) => void (id = s) };
}

test("a round goes out as one line of an agent, and its brief joins the turn it starts", async () => {
	const r = rig();
	await r.emit("session_start");
	await r.hosts[0].send(BRIEF);
	expect(r.sent).toEqual([["Atlas loop, round 2 of 10: fix the tests", { attribution: "agent" }]]);
	expect(await r.emit("before_agent_start", { prompt: "something the person typed first" })).toBeUndefined();
	expect(await r.emit("before_agent_start", { prompt: r.sent[0]![0] })).toEqual({ message: { customType: "atlas-loop", content: BRIEF, display: false, attribution: "agent" } });
	expect(await r.emit("before_agent_start", { prompt: r.sent[0]![0] })).toBeUndefined(); // once
	expect(r.calls).toEqual(["open s1", "began"]);
});

test("only the real end of a run is reported, with how it ended", async () => {
	const r = rig();
	await r.emit("session_start");
	const end = async (message: object, e: object = {}) => {
		await r.emit("message_end", { message: { role: "assistant", content: [{ type: "text", text: "ok" }], ...message } });
		await r.emit("agent_end", e);
	};
	await end({}, { willContinue: true });
	await end({});
	await end({ stopReason: "aborted" });
	await end({ stopReason: "error", errorMessage: "529" });
	expect(r.calls.slice(1)).toEqual(['settled {"reply":"ok","aborted":false,"error":""}', 'settled {"reply":"ok","aborted":true,"error":""}', 'settled {"reply":"ok","aborted":false,"error":"529"}']);
});

test("omp's own loop or goal keeps an Atlas loop from starting", async () => {
	const r = rig({ sessionModes: { getState: () => ({ loop: { status: "inactive" }, goal: { status: "active" } }) } });
	await r.commands["atlas-loop"].handler("--until true x", r.ctx);
	expect(r.notes[0]).toContain("omp's own /goal is running");
});

test("another session closes the loop of the one before; a subagent and a print run have none", async () => {
	const r = rig();
	await r.emit("session_start");
	r.session("s2");
	await r.emit("session_switch");
	await r.emit("session_shutdown");
	expect(r.calls).toEqual(["open s1", "close s1", "open s2", "close s2"]);
	for (const over of [{ agent: { kind: "sub" } }, { hasUI: false }]) {
		const none = rig(over);
		await none.emit("session_start");
		expect(none.hosts).toEqual([]);
	}
});
