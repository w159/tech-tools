// Run: bun test ./pi/parity.test.ts
// The contract: every hook in every plugin's real hooks.json can be reached on Pi, with the payload it reads, and what it
// decides takes effect. The wiring is the real one; only each command is swapped for a recorder.
import { afterAll, afterEach, beforeAll, beforeEach, expect, mock, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join } from "node:path";
import { NAMES, PLUGINS, readJson } from "./claude-shape.ts";
import { registerHooks } from "./hooks.ts";
import { usePi } from "./installed-pi.ts";

await usePi(mock);

const FAKE = `import json, os, sys, uuid
root = os.path.dirname(os.path.abspath(__file__))
tag = sys.argv[1]
payload = json.load(sys.stdin)
with open(os.path.join(root, "log", uuid.uuid4().hex), "w") as fh:
    json.dump({"tag": tag, "payload": payload}, fh)
try:
    all_ = json.load(open(os.path.join(root, "behaviour.json")))
except OSError:
    all_ = {}
beh = next((v for k, v in all_.items() if k in tag), {})
if "out" in beh:
    print(json.dumps(beh["out"]))
`;

interface Wired {
	tag: string;
	event: string;
	matcher?: string;
	async?: boolean;
	/** hooks.json:line of the command, for the failure message. */
	at: string;
}

const wired: Wired[] = NAMES.flatMap((name) => {
	const file = join(PLUGINS, name, "hooks", "hooks.json");
	if (!existsSync(file)) return [];
	const lines = readFileSync(file, "utf8").split("\n");
	let from = 0;
	return Object.entries<any[]>(readJson(file).hooks ?? {}).flatMap(([event, groups]) =>
		groups.flatMap((group) =>
			group.hooks.map((hook: any) => {
				const script = basename(/([\w./-]+\.py)/.exec(hook.command)![1]!);
				from = lines.findIndex((l, i) => i >= from && l.includes(script)) + 1;
				return { tag: `${name}:${event}:${script}:${group.matcher ?? "*"}`, event, matcher: group.matcher, async: hook.async, at: `plugins/${name}/hooks/hooks.json:${from}` };
			}),
		),
	);
});

/** Tool names a matcher may list that no Pi tool can carry. A new name in hooks.json fails until it is driven or listed here. */
const CLAUDE_ONLY = new Set([
	"TaskCreate", // Pi's one task tool is todo_write (TodoWrite)
	"TaskUpdate",
	"Task", // atlas_agent is Agent
	"collaboration\\.spawn_agent", // Codex
	"NotebookEdit",
	"mcp__mcp_search__work_state_write", // claude-mem under Claude's MCP names; `mcp__.*` covers MCP calls on Pi
	"mcp__plugin_claude-mem_mcp-search__work_state_write",
	"SubagentHandback", // Claude's handback tool: a Pi worker's report is its last message, judged at SubagentStop
]);

const SERVER = Object.keys(readJson(join(PLUGINS, "armada", ".mcp.json")).mcpServers ?? {})[0]!;

/** Matcher alternative to the Pi call that must satisfy it, and the Claude name the hook must see. */
const DRIVERS: Record<string, [string, Record<string, unknown>, string]> = {
	"*": ["bash", { command: "ls" }, "Bash"],
	Bash: ["bash", { command: "ls" }, "Bash"],
	TodoWrite: ["todo_write", { todos: [] }, "TodoWrite"],
	Agent: ["atlas_agent", { agent: "explorer", task: "look" }, "Agent"],
	Edit: ["edit", { path: "a.ts", edits: [{ oldText: "a", newText: "b" }] }, "Edit"],
	Write: ["write", { path: "a.ts", content: "x" }, "Write"],
	MultiEdit: ["edit", { path: "a.ts", edits: [{ oldText: "a", newText: "b" }, { oldText: "c", newText: "d" }] }, "MultiEdit"],
	Read: ["read", { path: "a.ts" }, "Read"],
	read: ["read", { path: "a.ts" }, "Read"],
	Grep: ["grep", { pattern: "x" }, "Grep"],
	Glob: ["find", { pattern: "*.ts" }, "Glob"],
	"mcp__.*ctx_read": ["mcp__lean_ctx__ctx_read", { path: "a.ts" }, "mcp__lean-ctx__ctx_read"],
	"mcp__.*": [`mcp__${SERVER}__list`, {}, `mcp__plugin_armada_${SERVER}__list`],
	Skill: ["read", {}, "Skill"], // input filled in once the temp root exists
};

let plugins: string;
let handlers: Record<string, ((event: any, ctx: any) => any)[]>;
let ctx: any;
let branch: any[];

const put = (path: string, text: string) => {
	mkdirSync(dirname(join(plugins, path)), { recursive: true });
	writeFileSync(join(plugins, path), text);
};
const behave = (b: object) => put("behaviour.json", JSON.stringify(b));
const log = (): { tag: string; payload: any }[] => readdirSync(join(plugins, "log")).map((f) => readJson(join(plugins, "log", f)));
const clear = () => {
	rmSync(join(plugins, "log"), { recursive: true, force: true });
	mkdirSync(join(plugins, "log"));
};
const logged = (w: Wired, tool?: string) => log().find((r) => r.tag === w.tag && r.payload && (!tool || r.payload.tool_name === tool));

const attempts = (w: Wired) => (w.async ? 200 : 1);

/** Async hooks are not awaited by the adapter, so give them a moment to write. */
async function seen(w: Wired, tool?: string) {
	for (let i = 0; i < attempts(w); i++) {
		const hit = logged(w, tool);
		if (hit) return hit.payload;
		if (w.async) await Bun.sleep(25);
	}
}

/** Every handler for the event, in order; the first answer wins, as for one extension. */
async function emit(name: string, event: object) {
	let answer: any;
	for (const handler of handlers[name] ?? []) answer = (await handler(event, ctx)) ?? answer;
	return answer;
}

function load() {
	handlers = {};
	registerHooks(
		{
			on: (e: string, h: any) => (handlers[e] ??= []).push(h),
			appendEntry: (customType: string, data: unknown) => branch.push({ type: "custom", customType, data, id: `c${branch.length}` }),
			sendMessage: (message: any) => branch.push({ type: "custom_message", ...message, id: `c${branch.length}` }),
		} as any,
		plugins,
	);
}

const ENV = ["ATLAS_HOME", "ATLAS_PI_WORKER", "ATLAS_PI_AGENT", "ATLAS_PI_NAME", "ATLAS_LEAD_SESSION"];
const saved = Object.fromEntries(ENV.map((k) => [k, process.env[k]]));

beforeAll(() => {
	for (const k of ENV) delete process.env[k];
});
afterAll(() => {
	for (const k of ENV) if (saved[k] !== undefined) process.env[k] = saved[k];
});
/** Points every hook of one group at the fake script, which logs what it was given. */
function fakeGroup(name: string, event: string, group: any) {
	for (const hook of group.hooks) {
		const script = basename(/([\w./-]+\.py)/.exec(hook.command)![1]!);
		hook.command = `python3 "\${CLAUDE_PLUGIN_ROOT}/../fake.py" '${name}:${event}:${script}:${group.matcher ?? "*"}'`;
	}
}

function fakeHooks(name: string) {
	const real = readJson(join(PLUGINS, name, "hooks", "hooks.json")).hooks ?? {};
	for (const [event, groups] of Object.entries<any[]>(real)) for (const group of groups) fakeGroup(name, event, group);
	put(`${name}/hooks/hooks.json`, JSON.stringify({ hooks: real }));
}

beforeEach(() => {
	plugins = join(mkdtempSync(join(tmpdir(), "pi-parity-")), "plugins");
	for (const name of NAMES) fakeHooks(name);
	put("fake.py", FAKE);
	put("atlas/agents/explorer.md", "");
	put("atlas/skills/atlas-plan/SKILL.md", "plan");
	put("armada/.mcp.json", JSON.stringify({ mcpServers: { [SERVER]: {} } }));
	mkdirSync(join(plugins, "log"));
	DRIVERS.Skill![1] = { path: join(plugins, "atlas/skills/atlas-plan/SKILL.md") };
	process.env.ATLAS_HOME = join(plugins, "home");
	branch = [];
	ctx = { cwd: plugins, hasUI: false, sessionManager: { getSessionId: () => "sid-1", getSessionFile: () => "/s.jsonl", getBranch: () => branch } };
	load();
});
afterEach(() => {
	for (const k of ENV) delete process.env[k];
	rmSync(dirname(plugins), { recursive: true, force: true });
});

const result = (toolName: string, input: object, extra: object = {}) => ({ toolName, toolCallId: "c1", input, content: [{ type: "text", text: "out" }], isError: false, ...extra });
const settle = (outcome = "completed") => ({
	entries: [],
	continue: false,
	outcome,
	context: { contextMessages: [{ role: "assistant", content: [{ type: "text", text: "bye" }] }] },
});
const prompt = async (text = "hi") => {
	await emit("input", { text, source: "interactive" });
	const event = { messageType: "user", prompt: text, systemPromptOptions: { sections: {} as Record<string, string> } };
	await emit("before_agent_start", event);
	return event.systemPromptOptions.sections;
};

const asWorker = () => {
	Object.assign(process.env, { ATLAS_PI_WORKER: "1", ATLAS_PI_AGENT: "atlas:explorer", ATLAS_PI_NAME: "one" });
	load();
};

/** The fields every hook reads, whatever the event. */
function common(payload: any, event: string) {
	expect(payload).toMatchObject({ hook_event_name: event, session_id: "sid-1", session_file: "/s.jsonl", cwd: plugins });
	expect(existsSync(payload.transcript_path)).toBe(true);
}

const worker = { agent_id: "sid-1", agent_type: "atlas:explorer", agent_name: "one" };
const LIFECYCLE: Record<string, () => Promise<object>> = {
	SessionStart: async () => (await emit("session_start", { reason: "startup" }), { source: "startup" }),
	UserPromptSubmit: async () => (await prompt("/skill:atlas-plan go"), { prompt: "/atlas:atlas-plan go" }),
	Stop: async () => (await emit("agent_before_settle", settle()), { last_assistant_message: "bye", stop_hook_active: false }),
	SubagentStart: async () => (asWorker(), await emit("session_start", { reason: "startup" }), worker),
	SubagentStop: async () => (asWorker(), await emit("agent_before_settle", settle()), { ...worker, last_assistant_message: "bye", stop_hook_active: false }),
	SessionEnd: async () => (await emit("session_shutdown", { reason: "quit" }), {}),
	PreCompact: async () => (await emit("session_before_compact", { reason: "threshold" }), {}),
};

const TOOL_EVENTS = ["PreToolUse", "PostToolUse", "PostToolUseFailure"];

test("every event in hooks.json has a Pi driver", () => {
	expect(wired.length).toBeGreaterThan(0);
	expect(wired.filter((w) => !TOOL_EVENTS.includes(w.event) && !LIFECYCLE[w.event]).map((w) => `${w.event} ${w.at}`)).toEqual([]);
});

test("every matcher name is driven on Pi or listed as Claude only", () => {
	const unknown = wired.filter((w) => TOOL_EVENTS.includes(w.event)).flatMap((w) => (w.matcher ?? "*").split("|").filter((a) => !DRIVERS[a] && !CLAUDE_ONLY.has(a)).map((a) => `${a} ${w.at}`));
	expect(unknown).toEqual([]);
});

async function drive(event: string, toolName: string, input: object) {
	if (event === "PreToolUse") return emit("tool_call", { toolName, toolCallId: "c1", input: { ...input } });
	return emit("tool_result", result(toolName, input, { isError: event === "PostToolUseFailure" }));
}

/** What the Claude shape of each tool's input must hold. */
const INPUT_CHECKS: Record<string, (toolInput: any) => void> = {
	Bash: (toolInput) => expect(toolInput.command).toBe("ls"),
	Edit: (toolInput) => expect(toolInput).toMatchObject({ old_string: "a", new_string: "b" }),
	MultiEdit: (toolInput) => expect(toolInput.edits).toHaveLength(2),
	Agent: (toolInput) => expect(toolInput).toMatchObject({ subagent_type: "atlas:explorer", prompt: "look" }),
};

const RESPONSE_CHECKS: Record<string, (payload: any) => void> = {
	PostToolUse: (payload) => expect(payload.tool_response).toBe("out"),
	PostToolUseFailure: (payload) => expect(payload.error).toBe("out"),
};

function checkToolInput(name: string, input: any, toolInput: any) {
	if (typeof input.path === "string") expect(toolInput.file_path).toBe(join(plugins, "a.ts"));
	INPUT_CHECKS[name]?.(toolInput);
}

for (const w of wired) {
	if (LIFECYCLE[w.event]) {
		test(`${w.tag} fires (${w.at})`, async () => {
			const fields = await LIFECYCLE[w.event]!();
			const payload = await seen(w);
			expect(payload).toBeDefined();
			common(payload, w.event);
			expect(payload).toMatchObject(fields);
		});
		continue;
	}
	for (const alt of (w.matcher ?? "*").split("|").filter((a) => DRIVERS[a])) {
		test(`${w.tag} fires for ${alt} (${w.at})`, async () => {
			const [toolName, input, name] = DRIVERS[alt]!;
			await drive(w.event, toolName, input);
			const payload = await seen(w, name); // a SKILL.md read logs two calls, Read and Skill
			expect(payload).toBeDefined();
			common(payload, w.event);
			expect(payload.tool_name).toBe(name);
			expect(payload.tool_use_id).toStartWith("c1");
			if (name === "Skill") return void expect(payload.tool_input).toEqual({ skill: "atlas:atlas-plan" });
			checkToolInput(name, input, payload.tool_input);
			RESPONSE_CHECKS[w.event]?.(payload);
		});
	}
}

const says = (context: string) => ({ out: { hookSpecificOutput: { additionalContext: context } } });
const denies = { out: { hookSpecificOutput: { permissionDecision: "deny", permissionDecisionReason: "no" } } };
const blocks = { out: { decision: "block", reason: "not done" } };
const bash = () => ({ toolName: "bash", toolCallId: "c1", input: { command: "ls" } });

test("a deny blocks the call", async () => {
	behave({ ":PreToolUse:": denies });
	expect(await emit("tool_call", bash())).toEqual({ block: true, reason: "no" });
});

test("a Stop block continues the run, and the retry says so", async () => {
	behave({ ":Stop:completion_gate": blocks });
	const first = await emit("agent_before_settle", settle());
	expect(first).toMatchObject({ continue: true, entries: [{ customType: "atlas-stop", content: "not done" }] });
	clear();
	await emit("agent_before_settle", settle());
	expect(log()[0]!.payload.stop_hook_active).toBe(true);
});

test("a SubagentStop block continues the worker", async () => {
	behave({ ":SubagentStop:worker_report_gate": blocks });
	asWorker();
	expect(await emit("agent_before_settle", settle())).toMatchObject({ continue: true });
});

// Claude Code runs no Stop hook when the user interrupts; a block here would restart what Escape just stopped.
test("an aborted run is not sent back (pi/hooks.ts agent_before_settle ignores event.outcome)", async () => {
	behave({ ":Stop:completion_gate": blocks });
	const answer = await emit("agent_before_settle", settle("aborted"));
	expect(answer?.continue).toBeFalsy();
});

for (const [event, open] of [["SessionStart", false], ["SubagentStart", true]] as const)
	test(`${event} additionalContext reaches the model`, async () => {
		behave({ [`:${event}:`]: says("ctx-start") });
		if (open) asWorker();
		await emit("session_start", { reason: "startup" });
		expect((await prompt()).atlas_hooks).toContain("ctx-start");
	});

test("UserPromptSubmit additionalContext reaches the model", async () => {
	behave({ ":UserPromptSubmit:": says("ctx-prompt") });
	expect((await prompt()).atlas_hooks).toContain("ctx-prompt");
});

for (const [event, isError] of [["PreToolUse", false], ["PostToolUse", false], ["PostToolUseFailure", true]] as const)
	test(`${event} additionalContext reaches the model`, async () => {
		behave({ [`:${event}:`]: says("ctx-tool") });
		await emit("tool_call", bash());
		const out = await emit("tool_result", result("bash", { command: "ls" }, { isError }));
		expect(JSON.stringify(out?.content)).toContain("ctx-tool");
	});

// Claude Code sends another hook's additionalContext to the model along with a deny.
test("a denied call still delivers the other hooks' context (pi/hooks.ts tool_call returns before contexts())", async () => {
	behave({ ":PreToolUse:event_dispatch": denies, ":PreToolUse:fallow_gate": says("ctx-denied") });
	const answer = await emit("tool_call", bash());
	const out = await emit("tool_result", result("bash", { command: "ls" }, { isError: true }));
	expect(answer.block).toBe(true);
	expect(answer.reason + JSON.stringify(out?.content ?? [])).toContain("ctx-denied");
});

// A nested result never reaches the model (docs/extensions.md "Calling Other Tools"): only the calling tool's result does.
test("context for a call made inside codemode reaches the model (pi/hooks.ts tool_result, parentToolCallId)", async () => {
	behave({ ":PostToolUse:": says("ctx-nested") });
	await emit("tool_result", result("bash", { command: "ls" }, { toolCallId: "p1/1", parentToolCallId: "p1" }));
	behave({});
	const parent = await emit("tool_result", result("codemode", { code: "1" }, { toolCallId: "p1" }));
	expect(JSON.stringify(parent?.content ?? [])).toContain("ctx-nested");
});

// Nested calls have no transcript entry, only `nestedCalls` on the caller's result; the Stop gates read the transcript.
test("an edit made inside codemode is in the transcript the gates read (pi/claude-shape.ts claudeRecord)", async () => {
	const call = { type: "toolCall", id: "p1", name: "codemode", arguments: { code: "1" } };
	branch.push({ type: "message", id: "e1", message: { role: "assistant", content: [call] } });
	const nested = { complete: true, calls: [{ id: "p1/1", name: "write", arguments: { path: "a.ts", content: "x" }, status: "ok" }] };
	branch.push({ type: "message", id: "e2", parentId: "e1", message: { role: "toolResult", toolCallId: "p1", toolName: "codemode", content: [], isError: false, nestedCalls: nested } });
	await emit("agent_before_settle", settle());
	expect(readFileSync(log()[0]!.payload.transcript_path, "utf8")).toContain('"name":"Write"');
});

// SessionStart is wired "*", and Claude Code fires it again after a compaction (session_boot_core reads source "compact").
test("a compaction fires SessionStart with source compact, and its context reaches the model (pi/hooks.ts has no session_compact)", async () => {
	behave({ ":SessionStart:session_boot": says("ctx-compact") });
	await emit("session_compact", { reason: "threshold", willRetry: false });
	expect(log().find((r) => r.payload.hook_event_name === "SessionStart")?.payload.source).toBe("compact");
	const late = await emit("turn_end", { entries: [] });
	expect(JSON.stringify([await prompt(), late, branch])).toContain("ctx-compact");
});

// phase_gate.py:208 skips an interrupted failure; without the flag an Escape counts as the test going red.
test("an aborted command is marked is_interrupt (pi/hooks.ts tool_result)", async () => {
	await emit("tool_result", result("bash", { command: "ls" }, { isError: true, content: [{ type: "text", text: "Command aborted" }] }));
	expect(log().find((r) => r.payload.hook_event_name === "PostToolUseFailure")?.payload.is_interrupt).toBe(true);
});
