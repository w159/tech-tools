/** phase-bridge.ts: omp's events in the shape phase_gate.py reads, with the frames omp 19.8.11 really sends. */
import { afterEach, beforeEach, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { type BridgeDeps, type BridgedHook, type HookRunner, loadBridgedHooks, registerHookBridge } from "./hook-bridge";
import { type CallOutcome, backgroundRuns, callFields, callerFields, failureFields, leadSessionId, ownerPrompt } from "./phase-bridge";

const text = (value: string) => [{ type: "text", text: value }];

test("failureFields: only the command's own exit code opens the error", () => {
	expect(failureFields({ exitCode: 1 }, text("1 failed\n\n[exit code 1]"))).toEqual({ error: "Exit code 1\n1 failed\n\n[exit code 1]" });
	expect(failureFields(undefined, text("boom\nCommand exited with code 2"))).toEqual({ error: "Exit code 2\nboom\nCommand exited with code 2" });
	expect(failureFields({ timedOut: true, exitCode: 1 }, text("1 failed"))).toEqual({ error: "Command timed out\n1 failed" });
	expect(failureFields({ async: { state: "cancelled" } }, text("1 failed"))).toEqual({ error: "1 failed", is_interrupt: true });
	expect(failureFields({}, "Path 'nope.py' not found")).toEqual({ error: "Path 'nope.py' not found" });
	expect(failureFields({}, text("a test printed [exit code 1] and went on"))).toEqual({ error: "a test printed [exit code 1] and went on" });
});

const call = (over: Partial<CallOutcome> = {}): CallOutcome => ({ toolName: "bash", toolCallId: "c1", input: { command: "pytest" }, content: text("out"), details: {}, isError: false, ...over });
const frame = (state: string, extra: Record<string, unknown> = {}) => ({ content: text("1 failed"), details: { async: { state }, ...extra } });

test("backgroundRuns: a call that ended is itself; its own terminal frames are not a second outcome", () => {
	const runs = backgroundRuns();
	expect(runs.update("c1", frame("failed", { exitCode: 1 }))).toBeUndefined(); // omp also sends it for a foreground run, first
	const ended = call({ isError: true, details: { exitCode: 1 } });
	expect(runs.result(ended)).toBe(ended);
	expect(runs.update("c1", frame("failed", { exitCode: 1 }))).toBeUndefined();
});

test("backgroundRuns: a backgrounded call is judged on its last frame, whichever comes first, and once", () => {
	const running = call({ details: { async: { state: "running" } } });
	const runs = backgroundRuns();
	expect(runs.result(running)).toBeUndefined();
	expect(runs.update("c1", frame("running"))).toBeUndefined();
	expect(runs.update("other", frame("failed"))).toBeUndefined();
	expect(runs.update("c1", frame("failed", { exitCode: 1 }))).toMatchObject({ isError: true, input: { command: "pytest" }, details: { exitCode: 1 } });
	expect(runs.update("c1", frame("failed", { exitCode: 1 }))).toBeUndefined();
	expect(runs.result(call({ toolCallId: "c2", details: { async: { state: "running" } } }))).toBeUndefined();
	expect(runs.update("c2", frame("completed"))).toMatchObject({ isError: false });
	const early = backgroundRuns();
	early.update("c1", frame("cancelled"));
	expect(early.result(running)).toMatchObject({ isError: true });
	runs.result(running);
	runs.clear();
	expect(runs.update("c1", frame("failed"))).toBeUndefined();
});

test("ownerPrompt: only words the owner wrote", () => {
	expect(ownerPrompt({ role: "user", content: text("yes"), attribution: "user" })).toBe("yes");
	expect(ownerPrompt({ role: "user", content: "yes" })).toBe("yes");
	expect(ownerPrompt({ role: "user", content: "yes", synthetic: true })).toBeUndefined();
	expect(ownerPrompt({ role: "user", content: "yes", attribution: "agent" })).toBeUndefined();
	expect(ownerPrompt({ role: "user", content: "Atlas loop, round 1 of 3: x", attribution: "agent" })).toBe("Atlas loop, round 1 of 3: x");
	expect(ownerPrompt({ role: "assistant", content: "yes" })).toBeUndefined();
	expect(ownerPrompt({ role: "custom", content: "yes, go ahead", attribution: "user" })).toBe("/skill");
	expect(ownerPrompt({ role: "custom", content: "yes" })).toBeUndefined();
	expect(ownerPrompt(null)).toBeUndefined();
});

test("callFields: omp's names become the names the gate knows", () => {
	expect(callFields("eval", "eval", { code: "x" })).toEqual({ tool_name: "mcp__plugin_context-mode_context-mode__ctx_execute", tool_input: { code: "x" } });
	expect(callFields("atlas_team", "atlas_team", { action: "spawn", class: "fix", effort: "high" })).toEqual({ tool_name: "Bash", tool_input: { command: "python3 atlas_mux.py spawn-team --class fix --effort high" } });
	expect(callFields("atlas_team", "atlas_team", { action: "spawn", class: "fix; rm -rf /" })).toEqual({ tool_name: "Bash", tool_input: { command: "python3 atlas_mux.py spawn-team" } });
	expect(callFields("atlas_team", "atlas_team", { action: "status" })).toEqual({});
	expect(callFields("read", "Read", { file_path: "/r/phase.key:raw" })).toEqual({ tool_input: { file_path: "/r/phase.key" } });
	expect(callFields("read", "Read", { file_path: "/r/a.py:10-20" })).toEqual({ tool_input: { file_path: "/r/a.py" } });
	expect(callFields("x", "mcp__lean_ctx__ctx_shell", {})).toEqual({ tool_name: "mcp__lean-ctx__ctx_shell" });
	expect(callFields("bash", "Bash", { command: "ls" })).toEqual({});
});

let dir: string;
beforeEach(() => {
	dir = mkdtempSync(join(tmpdir(), "atlas-phase-bridge-"));
});
afterEach(() => rmSync(dir, { recursive: true, force: true }));

test("callerFields: a subagent, nested ones too, carries the lead's session id", () => {
	const lead = join(dir, "lead.jsonl");
	writeFileSync(lead, `{"type":"title","title":"x"}\n{"type":"session","id":"lead-1"}\n`);
	mkdirSync(join(dir, "lead", "A"), { recursive: true });
	writeFileSync(join(dir, "lead", "A.jsonl"), `{"type":"session","id":"sub-1"}\n`);
	const nested = join(dir, "lead", "A", "B.jsonl");
	expect(leadSessionId(nested)).toBe("lead-1");
	expect(leadSessionId(lead)).toBe("");
	expect(leadSessionId("")).toBe("");
	expect(callerFields({ kind: "sub", id: "V", name: "verifier" }, nested)).toEqual({ session_id: "lead-1", agent_id: "V", agent_type: "atlas:verifier" });
	expect(callerFields({ kind: "sub", id: "S", name: "scout" }, "")).toEqual({ agent_id: "S", agent_type: "scout" });
	expect(callerFields({ kind: "main" }, lead)).toEqual({});
});

// ---- the wiring in hook-bridge.ts, on the real hook table ----

type Ctx = { cwd: string; agent: Record<string, unknown>; sessionManager: { getSessionId(): string; getSessionFile?(): string } };
type Handler = (event: Record<string, unknown>, ctx: Ctx) => Promise<Record<string, unknown> | undefined>;
const PHASE = "phase_gate.py";
const phaseHooks: BridgedHook[] = loadBridgedHooks().filter(h => h.command.includes(PHASE) || h.command.includes("dispatch_tripwire.py") || h.command.includes("connector_credential_watch.py"));

function harness(answer: (script: string, payload: Record<string, unknown>) => Promise<string> | string = () => "", deps: Partial<BridgeDeps> = {}) {
	const runs: { script: string; payload: Record<string, unknown> }[] = [];
	const handlers: Record<string, Handler> = {};
	const run: HookRunner = async (command, payload) => {
		const script = /([\w.-]+\.py)/.exec(command)?.[1] ?? "";
		runs.push({ script, payload });
		return answer(script, payload);
	};
	registerHookBridge({ on: (name: string, fn: Handler) => void (handlers[name] = fn) } as unknown as Pick<ExtensionAPI, "on">, { hooks: phaseHooks, run, env: {}, ...deps });
	const ctx: Ctx = { cwd: dir, agent: { kind: "main" }, sessionManager: { getSessionId: () => "s-1", getSessionFile: () => join(dir, "s.jsonl") } };
	return { handlers, runs, ctx, phase: () => runs.filter(r => r.script === PHASE).map(r => r.payload) };
}
const deny = JSON.stringify({ hookSpecificOutput: { hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: "too early" } });
const settle = () => new Promise(resolve => setTimeout(resolve, 0));

test("a failed call reaches phase_gate.py as PostToolUseFailure only, a passing one as PostToolUse only", async () => {
	const h = harness();
	await h.handlers.tool_result({ toolName: "bash", toolCallId: "c1", input: { command: "pytest" }, content: text("1 failed"), details: { exitCode: 1 }, isError: true }, h.ctx);
	await h.handlers.tool_result({ toolName: "bash", toolCallId: "c2", input: { command: "pytest" }, content: text("1 passed"), details: {}, isError: false }, h.ctx);
	expect(h.phase()).toMatchObject([
		{ hook_event_name: "PostToolUseFailure", tool_name: "Bash", tool_use_id: "c1", error: "Exit code 1\n1 failed", session_id: "s-1", session_file: join(dir, "s.jsonl") },
		{ hook_event_name: "PostToolUse", tool_name: "Bash", tool_use_id: "c2", tool_response: "1 passed" },
	]);
	expect(h.phase()).toHaveLength(2);
});

test("a run omp moved to the background is judged when it ends, before the next call is", async () => {
	const h = harness();
	await h.handlers.tool_result({ toolName: "bash", toolCallId: "c1", input: { command: "pytest" }, content: text("backgrounded"), details: { async: { state: "running" } }, isError: false }, h.ctx);
	expect(h.phase()).toEqual([]);
	h.handlers.tool_execution_update({ toolCallId: "c1", toolName: "bash", args: {}, partialResult: frame("failed", { exitCode: 1 }) }, h.ctx);
	await h.handlers.tool_call({ toolName: "bash", toolCallId: "c2", input: { command: "ls" } }, h.ctx);
	expect(h.phase().map(p => [p.hook_event_name, p.tool_use_id])).toEqual([["PostToolUseFailure", "c1"], ["PreToolUse", "c2"]]);
	expect(h.phase()[0]).toMatchObject({ error: "Exit code 1\n1 failed", tool_input: { command: "pytest" } });
});

test("the owner's message is judged before the next call; omp's own prompts and subagents never are", async () => {
	const h = harness(async (_script, payload) => {
		await settle();
		return payload.hook_event_name === "UserPromptSubmit" ? JSON.stringify({ hookSpecificOutput: { hookEventName: "UserPromptSubmit", additionalContext: "phase note" } }) : "";
	});
	h.handlers.message_start({ message: { role: "user", content: "yes", synthetic: true } }, h.ctx);
	h.handlers.message_start({ message: { role: "user", content: "yes" } }, { ...h.ctx, agent: { kind: "sub" } });
	h.handlers.message_start({ message: { role: "user", content: "yes" } }, h.ctx);
	const first = await h.handlers.tool_call({ toolName: "bash", toolCallId: "c1", input: { command: "ls" } }, h.ctx);
	expect(h.phase().map(p => p.hook_event_name)).toEqual(["UserPromptSubmit", "PreToolUse"]);
	expect(h.phase()[0]).toMatchObject({ prompt: "yes", session_id: "s-1", cwd: dir });
	expect(first).toEqual({ additionalContext: "phase note" });
	expect(await h.handlers.tool_call({ toolName: "bash", toolCallId: "c2", input: { command: "ls" } }, h.ctx)).toBeUndefined();
});

test("a dispatch the phase gate refuses never reaches dispatch_tripwire.py", async () => {
	const task = { toolName: "task", toolCallId: "c1", input: { agent: "implementer", task: "x" } };
	const refused = harness(script => (script === PHASE ? deny : ""));
	expect(await refused.handlers.tool_call(task, refused.ctx)).toEqual({ block: true, reason: "too early" });
	expect(refused.runs.map(r => r.script)).toEqual([PHASE]);
	const allowed = harness();
	await allowed.handlers.tool_call(task, allowed.ctx);
	expect(allowed.runs.map(r => r.script)).toEqual([PHASE, "dispatch_tripwire.py"]);
});

test("a connector call starts no phase_gate.py; no claude-mem tool is passed on as recall_route false", async () => {
	const h = harness(() => "", { recallRoute: () => false });
	await h.handlers.tool_call({ toolName: "mcp__connectwise_get", toolCallId: "c1", input: {} }, h.ctx);
	await h.handlers.tool_result({ toolName: "mcp__connectwise_get", toolCallId: "c1", input: {}, content: "x", isError: true }, h.ctx);
	expect(h.phase()).toEqual([]);
	await h.handlers.tool_call({ toolName: "bash", toolCallId: "c2", input: { command: "ls" } }, h.ctx);
	expect(h.phase()).toMatchObject([{ recall_route: false }]);
});
