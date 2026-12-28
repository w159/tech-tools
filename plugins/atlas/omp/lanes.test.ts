// Workers as the panels see them: the tool each one is on, from its own record or its stream log, and who has ended.
import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { laneCalls as callsOf, laneTool as toolOf, phaseFromName, sessionMembers, sessionNotes } from "../mod/ui/workers";
import { registerLaneToolRecorder } from "./lanes";
import { DiskFiles } from "./live";
import { isTerminalYield, registerStopBridge } from "./stop-bridge";

const LEAD = "lead-abc";
const CHAN = `repo@main/${LEAD}`;
const files = new DiskFiles();
const runOf = (root: string) => join(root, ".atlas", ".run");
const laneTool = (root: string, name: string) => toolOf(new DiskFiles(), runOf(root), name);
const laneCalls = (root: string, name: string) => callsOf(new DiskFiles(), runOf(root), name);
const finished = (root: string) => new Set(sessionMembers(new DiskFiles(), runOf(root), LEAD).flatMap((m) => (m.ended ? [m.name] : [])));
function fixture() {
	const root = mkdtempSync(join(tmpdir(), "lanes-"));
	for (const dir of ["board", "logs", "teams"]) mkdirSync(join(runOf(root), dir), { recursive: true });
	return { root, put: (path: string, value: unknown) => writeFileSync(join(runOf(root), path), typeof value === "string" ? value : JSON.stringify(value)) };
}
const toolUse = (id: string, name: string, input: Record<string, unknown>) =>
	`${JSON.stringify({ type: "assistant", message: { content: [{ type: "tool_use", id, name, input }] } })}\n`;
const toolResult = (id: string) => `${JSON.stringify({ type: "user", message: { content: [{ type: "tool_result", tool_use_id: id, content: "ok" }] } })}\n`;
const stripAnsi = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");

test("the stream log of a Claude worker gives its last tool: MCP prefix gone, active until the answer is there, torn lines skipped", () => {
	const f = fixture();
	f.put("logs/audit-1.log", readFileSync(join(import.meta.dir, "..", "scripts", "fixtures", "claude_stream.jsonl"), "utf8")); // a real log: last call `Bash echo hi`, answered
	f.put("logs/audit-2.log", `garbage torn line\n${toolUse("t1", "mcp__plugin_context-mode_context-mode__ctx_search", { query: "where is the card drawn" })}`);
	f.put("logs/audit-3.log", toolUse("t2", "Read", { file_path: "/x/y/shared.ts" }) + toolResult("t2") + toolUse("t3", "Edit", { file_path: "/x/y/card.ts" }));
	expect(laneTool(f.root, "audit-1")).toEqual({ tool: "Bash", target: "echo hi", active: false });
	expect(laneTool(f.root, "audit-2")).toEqual({ tool: "ctx_search", target: "where is the card drawn", active: true });
	expect(laneTool(f.root, "audit-3")).toEqual({ tool: "Edit", target: "card.ts", active: true });
	f.put("logs/audit-3.tool.json", { calls: [1, 2, 3] }); // panefeed writes calls only: the log still names the tool
	expect(laneTool(f.root, "audit-3")?.tool).toBe("Edit");
	expect(laneCalls(f.root, "audit-3")).toHaveLength(3);
});

test("members come from the lead's own channel with role and model from the team record; other leads' workers and the lead stay out", () => {
	const f = fixture();
	f.put("channels.json", { version: 1, channels: { [CHAN]: { members: [{ name: LEAD, role: "lead" }, { name: "explorer-127a", role: "subagent", joined: 1 }, { name: "b", joined: 2, ended_at: 3, exit_code: 1 }] }, "repo@main/lead-zzz": { members: [{ name: "other" }] } } });
	f.put("teams/t1.json", { channel: CHAN, class: "audit", effort: "medium", members: [{ name: "explorer-127a", role: "scout", model: "m-1" }] });
	expect(sessionMembers(files, runOf(f.root), LEAD)).toEqual([
		{ name: "explorer-127a", role: "scout", model: "m-1", joined: 1, ended: undefined, exit: undefined },
		{ name: "b", role: undefined, joined: 2, ended: 3, exit: 1 },
	]);
});

test("notes: this lead's channel only, by time, the last ones", () => {
	const f = fixture();
	const note = (seq: number, text: string, channel = CHAN) => `${JSON.stringify({ ts: seq, seq, owner: "A", to: "all", text, channel })}\n`;
	f.put("board/A.jsonl", `${note(2, "second")}${note(1, "first")}{not json lead-abc\n${note(3, "elsewhere", "repo@main/lead-zzz")}${note(4, "third")}`);
	expect(sessionNotes(files, runOf(f.root), LEAD).map((n) => n.text)).toEqual(["first", "second", "third"]);
	expect(sessionNotes(files, runOf(f.root), LEAD, 1).map((n) => n.text)).toEqual(["third"]);
	expect(sessionNotes(files, join(f.root, "nope"), LEAD)).toEqual([]);
});

test("a sub's terminal yield marks its member finished in channels.json (real atlas_todo.py), which the panels read", async () => {
	process.env.ATLAS_HOME ??= mkdtempSync(join(tmpdir(), "chan-view-home-"));
	const repo = realpathSync(mkdtempSync(join(tmpdir(), "chan-view-repo-")));
	Bun.spawnSync(["git", "-C", repo, "init", "-q", "-b", "main"]);
	const script = join(import.meta.dir, "..", "scripts", "atlas_todo.py");
	JSON.parse(Bun.spawnSync(["python3", script, "channel-open", "--root", repo, "--lead", "lead-abc", "--members", "Alpha,Beta"], { env: process.env }).stdout.toString());
	type Handler = (e: Record<string, unknown>, c: Record<string, unknown>) => Promise<unknown> | unknown;
	const handlers: Record<string, Handler[]> = {};
	registerStopBridge({ on: (name: string, h: Handler) => void (handlers[name] ??= []).push(h) } as unknown as Parameters<typeof registerStopBridge>[0], { env: {} });
	// omp registry ids are `<n>-<name>` (types.ts ExtensionAgentIdentity.id, e.g. "0-Explore"); member-finish maps it back to the member
	const sub = { cwd: repo, agent: { kind: "sub", id: "0-Alpha" }, sessionManager: { getSessionId: () => "s", getSessionFile: () => "" } };
	await handlers.tool_execution_end[0]({ toolName: "bash", isError: false }, sub); // not a yield: ignored
	expect(finished(repo).size).toBe(0);
	await handlers.tool_execution_end[0]({ toolName: "yield", isError: false }, { ...sub, agent: { kind: "main", id: "Alpha" } }); // lead's yield: ignored
	expect(finished(repo).size).toBe(0);
	await handlers.tool_execution_end[0]({ toolName: "yield", isError: true }, sub); // failed yield: not finished
	expect(finished(repo).size).toBe(0);
	// incremental section yield (omp #isTerminalYieldToolResult: details.status "success" + non-empty string[] type): still working
	const section = { toolName: "yield", isError: false, result: { details: { status: "success", type: ["findings"] } } };
	await handlers.tool_execution_end[0](section, sub);
	expect(finished(repo).size).toBe(0);
	expect(isTerminalYield(section)).toBe(false);
	// terminal shapes: no details, details without the section marker, an empty type list
	for (const result of [undefined, {}, { details: {} }, { details: { status: "success", type: [] } }, { details: { status: "error", type: ["x"] } }]) {
		expect(isTerminalYield({ toolName: "yield", isError: false, result })).toBe(true);
	}
	await handlers.tool_execution_end[0]({ toolName: "yield", isError: false, result: { details: { status: "success" } } }, sub);
	expect([...finished(repo)]).toEqual(["Alpha"]);
});

test("a sub's agent_end (omp parks a finished task worker; yield may never fire) marks its member finished", async () => {
	process.env.ATLAS_HOME ??= mkdtempSync(join(tmpdir(), "chan-view-home-"));
	const repo = realpathSync(mkdtempSync(join(tmpdir(), "chan-view-repo-")));
	Bun.spawnSync(["git", "-C", repo, "init", "-q", "-b", "main"]);
	const script = join(import.meta.dir, "..", "scripts", "atlas_todo.py");
	JSON.parse(Bun.spawnSync(["python3", script, "channel-open", "--root", repo, "--lead", "lead-abc", "--members", "Alpha,Beta"], { env: process.env }).stdout.toString());
	type Handler = (e: Record<string, unknown>, c: Record<string, unknown>) => Promise<unknown> | unknown;
	const handlers: Record<string, Handler[]> = {};
	registerStopBridge({ on: (name: string, h: Handler) => void (handlers[name] ??= []).push(h) } as unknown as Parameters<typeof registerStopBridge>[0], { env: {} });
	// omp 18.10 ids are `<Name>-<n>` (live: "ProbeFin-5"), not only `<n>-<Name>`; the python resolver strips neither the "-n" suffix
	const sub = { cwd: repo, agent: { kind: "sub", id: "Alpha-5" }, sessionManager: { getSessionId: () => "s", getSessionFile: () => "" } };
	await handlers.agent_end.at(-1)!({}, { ...sub, agent: { kind: "main", id: "Main" } }); // lead's agent_end: ignored
	expect(finished(repo).size).toBe(0);
	await handlers.agent_end.at(-1)!({}, sub);
	expect([...finished(repo)]).toEqual(["Alpha"]);
});

test("lane tool chip and target come from one event: an omp `write xd://<mcp tool>` is that tool with its query", () => {
	const f = fixture();
	type H = (e: unknown, c: unknown) => unknown;
	const w: Record<string, H> = {};
	registerLaneToolRecorder({ on: (ev: string, h: H) => void (w[ev] = h) } as never, { ATLAS_WORKER_NAME: "explorer-1903" });
	const main = { cwd: f.root, agent: { kind: "main" } };
	const input = { path: "xd://mcp__claude_mem_mcp_search_search", content: JSON.stringify({ query: "atlas team peer-sync" }) };
	w.tool_call?.({ toolName: "write", input }, main);
	expect(laneTool(f.root, "explorer-1903")).toEqual({ tool: "search", target: "atlas team peer-sync", active: true });
	w.tool_result?.({ toolName: "write", input }, main);
	expect(laneTool(f.root, "explorer-1903")).toEqual({ tool: "search", target: "atlas team peer-sync", active: false });
	w.tool_call?.({ toolName: "bash", input: { command: `mcp__claude_mem_mcp_search_search -j '{"query":"bash route"}'` } }, main); // omp >= 19.1 tool command
	expect(laneTool(f.root, "explorer-1903")).toEqual({ tool: "search", target: "bash route", active: true });
	w.tool_call?.({ toolName: "mcp__claude_mem_mcp_search_search", input: { query: "peer sync" } }, main); // omp mints mcp__<server>_<tool>
	expect(laneTool(f.root, "explorer-1903")).toEqual({ tool: "search", target: "peer sync", active: true });
	w.tool_call?.({ toolName: "write", input: { path: "/x/notes.md", content: "{}" } }, main); // a real file write stays `write`
	expect(laneTool(f.root, "explorer-1903")).toEqual({ tool: "write", target: "notes.md", active: true });
});

test("omp workers and task subs record their own tool: worker env name or sub id, active on call, dim after result", () => {
	const f = fixture();
	type H = (e: unknown, c: unknown) => unknown;
	const worker: Record<string, H> = {};
	registerLaneToolRecorder({ on: (ev: string, h: H) => void (worker[ev] = h) } as never, { ATLAS_WORKER_NAME: "audit-1" });
	const main = { cwd: f.root, agent: { kind: "main", id: "Main", name: "main" } };
	worker.tool_call?.({ toolName: "bash", toolCallId: "c1", input: { command: "sleep 5" } }, main);
	expect(laneTool(f.root, "audit-1")).toEqual({ tool: "bash", target: "sleep 5", active: true });
	worker.tool_result?.({ toolName: "bash", toolCallId: "c1", input: { command: "sleep 5" } }, main);
	expect(laneTool(f.root, "audit-1")).toEqual({ tool: "bash", target: "sleep 5", active: false });
	worker.tool_call?.({ toolName: "read", toolCallId: "c1b", input: { path: "/a" } }, main);
	const calls = laneCalls(f.root, "audit-1"); // sparkline history: one timestamp per call, results add none
	expect(calls).toHaveLength(2);
	expect(Math.abs(calls[1]! - Date.now() / 1000)).toBeLessThan(5);
	expect(laneCalls(f.root, "../evil")).toEqual([]);

	const lead: Record<string, H> = {};
	registerLaneToolRecorder({ on: (ev: string, h: H) => void (lead[ev] = h) } as never, {});
	lead.tool_call?.({ toolName: "read", toolCallId: "c2", input: { path: "/a/b/c.ts" } }, main); // the lead itself: no lane
	expect(laneTool(f.root, "Main")).toBeUndefined();
	lead.tool_call?.({ toolName: "read", toolCallId: "c3", input: { path: "/a/b/c.ts" } }, { cwd: f.root, agent: { kind: "sub", id: "Probe-3", name: "explore" } });
	expect(laneTool(f.root, "Probe")).toEqual({ tool: "read", target: "c.ts", active: true });
	lead.tool_call?.({ toolName: "read", toolCallId: "c4", input: { path: "x" } }, { cwd: f.root, agent: { kind: "sub", id: "../evil", name: "x" } });
	expect(laneTool(f.root, "../evil")).toBeUndefined();
});

test("lane tool names: Claude mcp prefix dropped, omp's ambiguous split takes the last word, plain tools untouched", () => {
	const f = fixture();
	const toolOf = (name: string) => {
		f.put("logs/w.log", toolUse("t", name, {}));
		return laneTool(f.root, "w")?.tool;
	};
	expect(toolOf("mcp__server__do_thing")).toBe("do_thing");
	expect(toolOf("mcp__plugin_context-mode_context-mode__ctx_search")).toBe("ctx_search");
	expect(toolOf("mcp__claude_mem_mcp_search_search")).toBe("search"); // omp: one underscore joins server and tool
	expect(toolOf("mcp____a_b")).toBe("a_b"); // empty server name: the "__" right after the prefix still splits
	expect(toolOf("mcp__")).toBe("mcp__"); // nothing after the prefix: keep the name
	expect(toolOf("Read")).toBe("Read");
	expect(toolOf("my_mcp__x")).toBe("my_mcp__x");
});

test("the tool recorder keeps only the last 64 call times", () => {
	const f = fixture();
	type H = (e: unknown, c: unknown) => unknown;
	const worker: Record<string, H> = {};
	registerLaneToolRecorder({ on: (ev: string, h: H) => void (worker[ev] = h) } as never, { ATLAS_WORKER_NAME: "busy-1" });
	const main = { cwd: f.root, agent: { kind: "main" } };
	for (let i = 0; i < 70; i++) worker.tool_call?.({ toolName: "bash", input: { command: `echo ${i}` } }, main);
	expect(laneCalls(f.root, "busy-1")).toHaveLength(64);
	expect(laneTool(f.root, "busy-1")?.target).toBe("echo 69");
});

test("omp's own todo phase names map to Atlas phases", () => {
	expect(["Setup", "Audit", "Deliver", "implement", "Tasks"].map(phaseFromName)).toEqual(["research", "implement", "done", "implement", undefined]);
});
