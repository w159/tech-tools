// Run: bun test ./pi/   (no Pi install needed: a fake ExtensionAPI and a temp plugin root)
import { afterEach, beforeEach, expect, mock, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { claudeCall, skillRead } from "./claude-shape.ts";
import { isPackageChild, leadEnded, leadStarted } from "./child.ts";
import { registerGates, registerHooks } from "./hooks.ts";
import { Transcript } from "./transcript.ts";
import { usePi } from "./installed-pi.ts";

await usePi(mock);

const FAKE = `import json, os, sys, time
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
tag = sys.argv[1]
payload = json.load(sys.stdin)
with open(os.path.join(root, "log.jsonl"), "a") as fh:
    env = {k: os.environ.get(k) for k in ("CLAUDE_PLUGIN_ROOT", "ATLAS_HARNESS")}
    fh.write(json.dumps({"tag": tag, "payload": payload, "env": env}) + "\\n")
try:
    beh = json.load(open(os.path.join(root, "behaviour.json"))).get(tag, {})
except OSError:
    beh = {}
time.sleep(beh.get("sleep", 0))
if "out" in beh:
    print(beh["out"] if isinstance(beh["out"], str) else json.dumps(beh["out"]))
sys.stderr.write(beh.get("err", ""))
sys.exit(beh.get("exit", 0))
`;

const cmd = (tag: string, extra: object = {}) => ({ type: "command", command: `python3 "\${CLAUDE_PLUGIN_ROOT}/hooks/fake.py" ${tag}`, timeout: 10, ...extra });
const group = (matcher: string, ...hooks: object[]) => ({ matcher, hooks });

let plugins: string;
let handlers: Record<string, (event: any, ctx: any) => any>;
let ctx: any;
let branch: any[];
let sent: any[];

const behave = (b: object) => writeFileSync(join(plugins, "behaviour.json"), JSON.stringify(b));
const log = (): { tag: string; payload: any; env: any }[] =>
	existsSync(join(plugins, "log.jsonl"))
		? readFileSync(join(plugins, "log.jsonl"), "utf8").trim().split("\n").map((l) => JSON.parse(l))
		: [];
const tags = () => log().map((r) => r.tag).sort();
const put = (path: string, text: string) => {
	mkdirSync(dirname(join(plugins, path)), { recursive: true });
	writeFileSync(join(plugins, path), text);
};
const load = (more: object = {}) => {
	handlers = {};
	registerHooks({ ...more, on: (e: string, h: any) => (handlers[e] = h), sendMessage: (message: any, options: any) => sent.push([message, options]), appendEntry: (customType: string, data: any) => branch?.push({ type: "custom", customType, data, id: `c${branch.length}` }) } as any, plugins);
};

beforeEach(() => {
	plugins = join(mkdtempSync(join(tmpdir(), "pi-hooks-")), "plugins");
	mkdirSync(plugins);
	const hooks = {
		SessionStart: [group("*", cmd("boot"))],
		UserPromptSubmit: [group("*", cmd("prompt"))],
		PreToolUse: [group("*", cmd("pre")), group("Bash", cmd("prebash"))],
		PostToolUse: [group("Edit|Write|MultiEdit", cmd("post")), group("Edit", cmd("fmt", { async: true }))],
		PostToolUseFailure: [group("*", cmd("fail"))],
		Stop: [group("*", cmd("stop"))],
		PreCompact: [group("*", cmd("compact"))],
		SessionEnd: [group("*", cmd("end"))],
	};
	put("atlas/hooks/hooks.json", JSON.stringify({ hooks }));
	put("atlas/hooks/fake.py", FAKE);
	put("atlas/agents/explorer.md", "");
	put("armada/agents/auditor.md", "");
	put("armada/.mcp.json", JSON.stringify({ mcpServers: { ninjaone: {} } }));
	// fake.py finds the log two levels above its own folder's parent
	put("programmer/.keep", "");
	process.env.ATLAS_HOME = join(plugins, "home");
	branch = [];
	sent = [];
	ctx = { cwd: plugins, hasUI: false, sessionManager: { getSessionId: () => "sid-1", getSessionFile: () => "/s.jsonl", getBranch: () => branch } };
	delete process.env.ATLAS_PI_WORKER;
	load();
});
afterEach(() => {
	delete process.env.ATLAS_HOME;
	rmSync(dirname(plugins), { recursive: true, force: true });
});

const call = (toolName: string, input: object, id = "c1") => handlers.tool_call!({ toolName, toolCallId: id, input }, ctx);
const result = (toolName: string, input: object, isError = false, id = "c1") =>
	handlers.tool_result!({ toolName, toolCallId: id, input, content: [{ type: "text", text: "out" }], isError }, ctx);
const prompt = async (text = "hi") => {
	const event = { messageType: "user", prompt: text, systemPromptOptions: { sections: {} as Record<string, string> } };
	await handlers.input?.({ text, source: "interactive" }, ctx);
	await handlers.before_agent_start!(event, ctx);
	return event.systemPromptOptions.sections;
};
const context = (tag: string) => ({ out: { hookSpecificOutput: { additionalContext: `${tag}-context` } } });
const settle = () => handlers.agent_before_settle!({ entries: [], outcome: "completed", context: { contextMessages: [{ role: "assistant", content: [{ type: "text", text: "bye" }] }] } }, ctx);

test("the hook list comes from hooks.json and its matchers apply", async () => {
	await call("read", { path: "a" });
	expect(tags()).toEqual(["pre"]);
	await call("bash", { command: "ls" });
	expect(tags()).toEqual(["pre", "pre", "prebash"]);
	expect(log()[0]!.env).toEqual({ CLAUDE_PLUGIN_ROOT: join(plugins, "atlas"), ATLAS_HARNESS: "pi" });
});

test("a deny, an ask and an exit 2 block", async () => {
	for (const permissionDecision of ["deny", "ask"]) {
		behave({ pre: { out: { hookSpecificOutput: { permissionDecision, permissionDecisionReason: "no" } } } });
		expect(await call("read", { path: "a" })).toEqual({ block: true, reason: "no" });
	}
	behave({ pre: { exit: 2, err: "stop that" } });
	expect(await call("read", { path: "a" })).toEqual({ block: true, reason: "stop that" });
});

test("with a person at the terminal an ask is their choice", async () => {
	behave({ pre: { out: { hookSpecificOutput: { permissionDecision: "ask", permissionDecisionReason: "push?" } } } });
	const asked: string[] = [];
	let answer = true;
	ctx.hasUI = true;
	ctx.ui = { notify() {}, confirm: async (_title: string, text: string) => (asked.push(text), answer) };
	expect(await call("read", { path: "a" })).toBeUndefined();
	answer = false;
	expect(await call("read", { path: "a" })).toEqual({ block: true, reason: "push?" });
	expect(asked).toEqual(["push?", "push?"]);
});

test("a crash, a timeout and unreadable output allow", async () => {
	for (const pre of [{ exit: 1, err: "boom" }, { out: "not json" }, { out: "null" }]) {
		behave({ pre });
		expect(await call("read", { path: "a" })).toBeUndefined();
	}
	// python exits 2 when the script is missing: that is a crash, not a decision
	rmSync(join(plugins, "atlas/hooks/fake.py"));
	expect(await call("read", { path: "a" })).toBeUndefined();
	put("atlas/hooks/fake.py", FAKE);
	put("atlas/hooks/hooks.json", JSON.stringify({ hooks: { PreToolUse: [group("*", cmd("slow", { timeout: 0.3 }))] } }));
	behave({ slow: { sleep: 5 } });
	load();
	const started = Date.now();
	expect(await call("read", { path: "a" })).toBeUndefined();
	expect(Date.now() - started).toBeLessThan(3000);
});

test("a hook that breaks leaves a row in the fault log, and a quiet hook does not", async () => {
	const file = join(plugins, "home", "hook-faults.jsonl");
	const faults = () => (existsSync(file) ? readFileSync(file, "utf8").trim().split("\n").map((l) => JSON.parse(l)) : []);
	await call("read", { path: "a" });
	expect(faults()).toEqual([]);
	behave({ pre: { exit: 1, err: "boom" } });
	await call("read", { path: "a" });
	behave({ pre: { out: "not json" } });
	await call("read", { path: "a" });
	put("atlas/hooks/hooks.json", JSON.stringify({ hooks: { PreToolUse: [group("*", cmd("slow", { timeout: 0.3 }))] } }));
	behave({ slow: { sleep: 5 } });
	load();
	await call("read", { path: "a" });
	await Bun.sleep(200); // the killed child closes too: one fault, not two
	expect(faults().map((f) => f.type)).toEqual(["HookExit", "HookOutput", "HookTimeout"]);
	expect(faults()[0].error).toContain("boom");
	expect(faults()[0].hook).toContain("fake.py");
});
test("Pi tool names map to Claude names", () => {
	const name = (tool: string, input: Record<string, unknown> = {}) => claudeCall(tool, input, "/w", plugins).tool_name;
	for (const [pi, claude] of [["bash", "Bash"], ["read", "Read"], ["edit", "Edit"], ["write", "Write"], ["grep", "Grep"], ["find", "Glob"], ["ls", "LS"], ["powershell", "PowerShell"]])
		expect(name(pi!)).toBe(claude!);
	expect(claudeCall("read", { path: "a" }, "/w", plugins).tool_input.file_path).toBe("/w/a");
	expect(name("mcp__ninjaone__ninjaone_status")).toBe("mcp__plugin_armada_ninjaone__ninjaone_status");
	expect(name("mcp__lean_ctx__ctx_shell")).toBe("mcp__lean-ctx__ctx_shell");
	expect(name("ctx_execute")).toBe("mcp__plugin_context-mode_context-mode__ctx_execute");
	expect(name("ctx_batch")).toBe("mcp__plugin_context-mode_context-mode__ctx_batch_execute");
	expect(name("bg_run")).toBe("bg_run"); // only the gates before a call see it as Bash: its start is not a finished run
});

test("a skill opened with pi-better-skills-tool counts as loaded, like a read of its SKILL.md", () => {
	const file = join(plugins, "atlas", "skills", "atlas-plan", "SKILL.md");
	put("atlas/skills/atlas-plan/SKILL.md", "x");
	expect(skillRead("read", { path: file }, "/w", plugins)).toBe("atlas:atlas-plan");
	expect(skillRead("skills", { command: "read atlas-plan" }, "/w", plugins)).toBe("atlas:atlas-plan");
	for (const command of [undefined, "list", "read docx"]) expect(skillRead("skills", { command }, "/w", plugins)).toBeUndefined();
});

test("several edits reach the hooks as MultiEdit with all of them", () => {
	const edits = [{ oldText: "a", newText: "b" }, { oldText: "c", newText: "d" }];
	const many = claudeCall("edit", { path: "f", edits }, "/w", plugins);
	expect(many.tool_name).toBe("MultiEdit");
	expect(many.tool_input.edits).toEqual([{ old_string: "a", new_string: "b" }, { old_string: "c", new_string: "d" }]);
	const one = claudeCall("edit", { path: "f", edits: edits.slice(0, 1) }, "/w", plugins);
	expect([one.tool_name, one.tool_input.old_string, one.tool_input.new_string]).toEqual(["Edit", "a", "b"]);
});

test("atlas_agent is Agent, and a hook's updatedInput prompt rewrites the task", async () => {
	expect(claudeCall("atlas_agent", { agent: "explorer", task: "look" }, "/w", plugins)).toEqual({
		tool_name: "Agent",
		tool_input: { agent: "explorer", task: "look", subagent_type: "atlas:explorer", prompt: "look", description: "explorer" },
	});
	expect(claudeCall("atlas_agent", { agent: "auditor", task: "t" }, "/w", plugins).tool_input.subagent_type).toBe("armada:auditor");
	behave({ pre: { out: { hookSpecificOutput: { permissionDecision: "allow", updatedInput: { prompt: "look\nCHANNEL: x" } } } } });
	const input = { agent: "explorer", task: "look" };
	await call("atlas_agent", input);
	expect(input.task).toBe("look\nCHANNEL: x");
	const resumed = { resume: "run-1" };
	await call("atlas_agent", resumed);
	expect(resumed).toEqual({ resume: "run-1" }); // a brief beside the id would make atlas_agent refuse it
});

test("a hook's updatedInput command is what bash runs, unless another hook refuses it", async () => {
	const fixed = { out: { hookSpecificOutput: { updatedInput: { command: "python3 -m pytest" } } } };
	behave({ pre: fixed });
	const input = { command: "pytest" };
	expect(await call("bash", input)).toBeUndefined();
	expect(input.command).toBe("python3 -m pytest");
	const other = { path: "f", command: "pytest" };
	await call("read", other);
	expect(other.command).toBe("pytest");
	behave({ pre: { out: { hookSpecificOutput: { permissionDecision: "deny", permissionDecisionReason: "no", updatedInput: { command: "x" } } } } });
	const denied = { command: "pytest" };
	expect(await call("bash", denied)).toMatchObject({ block: true });
	expect(denied.command).toBe("pytest");
});

test("post hooks add context, failures go to PostToolUseFailure, async hooks do not block", async () => {
	behave({ post: context("post"), pre: context("pre"), fmt: { sleep: 3 } });
	await call("edit", { path: "f", edits: [{ oldText: "a", newText: "b" }] });
	const started = Date.now();
	const patched = await result("edit", { path: "f", edits: [{ oldText: "a", newText: "b" }] });
	expect(Date.now() - started).toBeLessThan(2000);
	expect(patched.content.at(-1).text).toBe("pre-context\n\npost-context");
	await result("edit", { path: "f" }, true);
	expect(log().filter((r) => r.tag === "post")).toHaveLength(1);
	expect(log().find((r) => r.tag === "fail")!.payload.hook_event_name).toBe("PostToolUseFailure");
});

test("session boot and prompt context reach the system prompt sections", async () => {
	behave({ boot: context("boot"), prompt: context("prompt") });
	await handlers.session_start!({ reason: "new" }, ctx);
	expect(Object.values(await prompt("do it")).join("\n")).toBe("boot-context\nprompt-context");
	await prompt("again");
	expect(log().filter((r) => r.tag === "boot")).toHaveLength(1);
	expect(log().find((r) => r.tag === "boot")!.payload.source).toBe("clear");
	expect(log().find((r) => r.tag === "prompt")!.payload.prompt).toBe("do it");
});

test("plain text of a session start or prompt hook is context, and a doctor warning is also shown", async () => {
	const said: string[] = [];
	const ui = { ...ctx.ui, notify: (text: string) => said.push(text) };
	behave({ boot: { out: "layout note\nATLAS-DOCTOR WARNING: atlas plugin is unhealthy" }, prompt: { out: "plain prompt note" } });
	await handlers.session_start!({ reason: "new" }, { ...ctx, hasUI: true, ui });
	expect(Object.values(await prompt("do it")).join("\n")).toBe("layout note\nATLAS-DOCTOR WARNING: atlas plugin is unhealthy\nplain prompt note");
	expect(said.join("\n")).toContain("ATLAS-DOCTOR WARNING: atlas plugin is unhealthy");
	expect(said.join("\n")).not.toContain("layout note");
	expect(existsSync(join(plugins, "home", "hook-faults.jsonl"))).toBe(false);
	behave({ boot: { out: '{"broken' } });
	await handlers.session_start!({ reason: "new" }, ctx);
	await prompt("again");
	expect(readFileSync(join(plugins, "home", "hook-faults.jsonl"), "utf8")).toContain("HookOutput");
});

test("Stop lists this process's running bg_run jobs, as Claude's background_tasks", async () => {
	const task = (dir: string, id: string, fields: object) =>
		put(`.pi/tasks/${dir}/${id}.json`, JSON.stringify({ id, name: `job ${id}`, status: "running", pid: process.pid, isAgent: false, ...fields }));
	const mine = `sid-1-${process.pid}`;
	task(mine, "b1", {});
	task(mine, "b2", { isAgent: true });
	task(mine, "b3", { status: "completed" });
	task(mine, "b4", { pid: 2 ** 30 }); // its process is gone
	task("sid-1-1", "b5", {}); // an earlier Pi process of this session
	put(`.pi/tasks/${mine}/b6.json`, "{");
	await settle();
	expect(log().find((r) => r.tag === "stop")!.payload.background_tasks).toEqual([
		{ id: "b1", type: "shell", status: "running", description: "job b1" },
		{ id: "b2", type: "subagent", status: "running", description: "job b2" },
	]);
});

test("Stop lists no background tasks when none were started", async () => {
	await settle();
	expect(log().find((r) => r.tag === "stop")!.payload.background_tasks).toEqual([]);
});

test("a Stop block sends the reply back until the hook lets it through, 8 times at most", async () => {
	behave({ stop: { out: { decision: "block", reason: "run the tests" } } });
	await prompt();
	const first = await settle();
	expect(first.continue).toBe(true);
	expect(first.entries).toEqual([{ type: "custom_message", customType: "atlas-stop", content: "run the tests", display: true }]);
	expect((await settle()).continue).toBe(true);
	expect(log().filter((r) => r.tag === "stop").map((r) => r.payload.stop_hook_active)).toEqual([false, true]);
	expect(log().find((r) => r.tag === "stop")!.payload.last_assistant_message).toBe("bye");
	for (let i = 2; i < 8; i++) expect((await settle()).continue).toBe(true);
	expect(await settle()).toBeUndefined();
	await prompt();
	expect((await settle()).continue).toBe(true);
	behave({});
	expect(await settle()).toBeUndefined();
});

test("compaction and shutdown run, and every event carries one session id", async () => {
	await handlers.session_start!({ reason: "startup" }, ctx);
	await prompt();
	await call("bash", { command: "ls" });
	await result("write", { path: "f" });
	await settle();
	await handlers.session_before_compact!({ reason: "manual" }, ctx);
	await handlers.session_shutdown!({ reason: "quit" }, ctx);
	expect(tags()).toEqual(["boot", "compact", "end", "post", "pre", "prebash", "prompt", "stop"]);
	expect([...new Set(log().map((r) => r.payload.session_id))]).toEqual(["sid-1"]);
	expect([...new Set(log().map((r) => r.payload.transcript_path))]).toEqual([join(plugins, "home", "pi-transcripts", "sid-1.jsonl")]);
	expect([...new Set(log().map((r) => r.payload.cwd))]).toEqual([plugins]);
});

test("a worker shares the lead's session id, carries agent_id and skips lead-only hooks", async () => {
	await prompt(); // the lead publishes its id to its children
	process.env.ATLAS_PI_WORKER = "1";
	process.env.ATLAS_PI_AGENT = "atlas:explorer";
	rmSync(join(plugins, "log.jsonl"));
	ctx.sessionManager.getSessionId = () => "child";
	load();
	await handlers.session_start!({ reason: "startup" }, ctx);
	await prompt();
	await call("read", { path: "a" });
	await settle();
	expect(tags()).toEqual(["pre"]);
	const { session_id, agent_id, agent_type, transcript_path } = log()[0]!.payload;
	expect([session_id, agent_id, agent_type]).toEqual(["sid-1", "child", "atlas:explorer"]);
	expect(transcript_path).toEndWith(join("pi-transcripts", "sid-1", "subagents", "agent-child.jsonl"));
	delete process.env.ATLAS_PI_AGENT;
	delete process.env.ATLAS_PI_WORKER;
	delete process.env.ATLAS_LEAD_SESSION;
});

test("only the owner's own text reaches UserPromptSubmit, as typed", async () => {
	behave({ prompt: context("prompt") });
	await handlers.input!({ text: "from an extension", source: "extension" }, ctx);
	expect(tags()).toEqual([]);
	await handlers.input!({ text: "/skill:x go", source: "rpc" }, ctx);
	expect(log().map((r) => r.payload.prompt)).toEqual(["/skill:x go"]);
	const event = { messageType: "user", prompt: "<skill>expanded</skill>", systemPromptOptions: { sections: {} as Record<string, string> } };
	await handlers.before_agent_start!(event, ctx);
	expect(event.systemPromptOptions.sections.atlas_hooks).toBe("prompt-context");
	expect(tags()).toEqual(["prompt"]);
});

test("context for a message steered into a run arrives with the next tool result", async () => {
	behave({ prompt: context("prompt") });
	await handlers.input!({ text: "also this", source: "interactive", streamingBehavior: "steer" }, ctx);
	const out = await result("read", { path: "a" });
	expect(out.content.at(-1).text).toBe("prompt-context");
});

const turnEnd = () => handlers.turn_end?.({ entries: [] }, ctx);
const steer = () => handlers.input!({ text: "also this", source: "interactive", streamingBehavior: "steer" }, ctx);
const entry = { type: "custom_message", customType: "atlas-hooks", content: "prompt-context", display: false };

test("steered context with no later tool result is appended at the turn boundary, once", async () => {
	behave({ prompt: context("prompt") });
	await prompt();
	await steer();
	expect(await turnEnd()).toEqual({ entries: [entry] });
	expect(await turnEnd()).toBeUndefined();
	expect((await result("read", { path: "a" }))).toBeUndefined();
});

test("steered context that reached a tool result is not repeated at the turn boundary", async () => {
	behave({ prompt: context("prompt") });
	await steer();
	await result("read", { path: "a" });
	expect(await turnEnd()).toBeUndefined();
});

test("context steered while the Stop hooks run is appended at the settle boundary, once", async () => {
	behave({ prompt: context("prompt"), stop: { sleep: 1 } });
	await prompt();
	const settling = settle();
	await steer();
	expect((await settling).entries).toEqual([entry]);
	expect(await turnEnd()).toBeUndefined();
});

test("a spawn-team command in hook text names --harness pi, without doubling it", async () => {
	const reason = 'run python3 "/p/atlas_mux.py" spawn-team --class C\n  atlas_mux.py spawn-team --harness pi --class C';
	behave({ pre: { out: { hookSpecificOutput: { permissionDecision: "deny", permissionDecisionReason: reason } } } });
	expect((await call("read", { path: "a" })).reason).toBe('run python3 "/p/atlas_mux.py" spawn-team --harness pi --class C\n  atlas_mux.py spawn-team --harness pi --class C');
});

test("a tmux seat reports the lead id atlas_mux hands it", async () => {
	process.env.ATLAS_PI_WORKER = "1";
	process.env.ATLAS_LEAD_SESSION = "lead-9";
	load();
	await call("read", { path: "a" });
	expect([log()[0]!.payload.session_id, log()[0]!.payload.agent_id]).toEqual(["lead-9", "sid-1"]);
	delete process.env.ATLAS_PI_WORKER;
	delete process.env.ATLAS_LEAD_SESSION;
});

test("a failing command reaches the hooks in Claude's form, exit code first", async () => {
	await handlers.tool_result!({ toolName: "bash", toolCallId: "c1", input: { command: "t" }, content: [{ type: "text", text: "1 failed\n\nCommand exited with code 3" }], isError: true }, ctx);
	expect(log().find((r) => r.tag === "fail")!.payload.error).toBe("Exit code 3\n1 failed");
});

test("notes another package adds below the exit line do not hide it", async () => {
	const content = ["1 failed\n\nCommand exited with code 3", "a.pyc unconfirmed"].map((text) => ({ type: "text", text }));
	await handlers.tool_result!({ toolName: "bash", toolCallId: "c1", input: { command: "t" }, content, isError: true }, ctx);
	expect(log().find((r) => r.tag === "fail")!.payload.error).toBe("Exit code 3\n1 failed\na.pyc unconfirmed");
});

test("opening a SKILL.md counts as using that skill, and /skill:name arrives as Claude's command", async () => {
	put("atlas/skills/plan/SKILL.md", "x");
	const hooks = JSON.parse(readFileSync(join(plugins, "atlas/hooks/hooks.json"), "utf8"));
	hooks.hooks.PostToolUse.push(group("Skill", cmd("skill")));
	put("atlas/hooks/hooks.json", JSON.stringify(hooks));
	load();
	await result("read", { path: "atlas/skills/plan/SKILL.md" });
	await result("read", { path: "atlas/skills/plan/notes.md" });
	expect(log().filter((r) => r.tag === "skill").map((r) => r.payload.tool_input)).toEqual([{ skill: "atlas:plan" }]);
	await handlers.input!({ text: "/skill:plan the move", source: "interactive" }, ctx);
	expect(log().find((r) => r.tag === "prompt")!.payload.prompt).toBe("/atlas:plan the move");
});

test("the transcript the hooks open is Claude-shaped and grows with the session", async () => {
	const entry = (id: string, message: object) => ({ type: "message", id, parentId: null, timestamp: "2026-12-23T00:00:00.000Z", message });
	branch.push(
		entry("e1", { role: "user", content: "fix it" }),
		entry("e2", { role: "assistant", model: "m", usage: { input: 5, output: 2, cacheRead: 3, cacheWrite: 1 }, content: [{ type: "toolCall", id: "t1", name: "bash", arguments: { command: "pytest" } }] }),
	);
	await call("bash", { command: "pytest" });
	const path = log()[0]!.payload.transcript_path;
	const records = () => readFileSync(path, "utf8").trim().split("\n").map((l) => JSON.parse(l));
	expect(records().map((r) => r.type)).toEqual(["user", "assistant"]);
	expect(records()[1].message.content).toEqual([{ type: "tool_use", id: "t1", name: "Bash", input: { command: "pytest" } }]);
	expect(records()[1].message.usage).toEqual({ input_tokens: 5, output_tokens: 2, cache_read_input_tokens: 3, cache_creation_input_tokens: 1 });
	branch.push(entry("e3", { role: "toolResult", toolCallId: "t1", toolName: "bash", isError: true, content: [{ type: "text", text: "boom\n\nCommand exited with code 1" }] }));
	await call("read", { path: "a" });
	expect(records()[2].message.content[0]).toEqual({ type: "tool_result", tool_use_id: "t1", content: "Exit code 1\nboom", is_error: true });
	// another branch of the session tree replaces the file instead of growing it
	branch = [branch[0], entry("e9", { role: "assistant", content: [{ type: "text", text: "other" }] })];
	await call("read", { path: "a" });
	expect(records().map((r) => r.uuid)).toEqual(["e1", "e9"]);
	// a session Pi keeps in memory leaves nothing behind
	ctx.sessionManager.getSessionFile = () => undefined;
	await handlers.session_shutdown!({ reason: "quit" }, ctx);
	expect(existsSync(path)).toBe(false);
});

test("the transcript shows the command that ran, not the one Atlas corrected", async () => {
	const entry = (id: string, message: object) => ({ type: "message", id, parentId: null, timestamp: "2026-12-23T00:00:00.000Z", message });
	behave({ pre: { out: { hookSpecificOutput: { updatedInput: { command: "python3 -m pytest" } } } } });
	branch.push(entry("e1", { role: "user", content: "test it" }), entry("e2", { role: "assistant", content: [{ type: "text", text: "now" }, { type: "toolCall", id: "t1", name: "bash", arguments: { command: "pytest", timeout: 5 } }] }));
	await call("bash", { command: "pytest", timeout: 5 }, "t1");
	const path = log()[0]!.payload.transcript_path;
	const ran = () => readFileSync(path, "utf8").trim().split("\n").map((l) => JSON.parse(l)).flatMap((r) => (Array.isArray(r.message.content) ? r.message.content : [])).filter((b) => b.type === "tool_use").map((b) => b.input);
	expect(ran()).toEqual([{ command: "python3 -m pytest", timeout: 5 }]);
	branch.push(entry("e3", { role: "toolResult", toolCallId: "t1", toolName: "bash", isError: false, content: [{ type: "text", text: "1 passed" }] }));
	await call("read", { path: "a" }, "t2");
	expect(readFileSync(path, "utf8").trim().split("\n").length).toBe(3);
	// Pi started again: the correction comes from the session's own entries
	const ranEntry = { type: "custom", customType: "atlas-ran", id: "e4", data: { id: "t1", command: "python3 -m pytest" } };
	const again = new Transcript().sync([branch[0], branch[1], branch[2], ranEntry], { session: "again", cwd: "/w" })!;
	expect(readFileSync(again, "utf8")).toContain('"command":"python3 -m pytest"');
	branch = [branch[0], branch[1]]; // written anew from Pi's record
	await call("read", { path: "a" }, "t3");
	expect(ran()).toEqual([{ command: "python3 -m pytest", timeout: 5 }]);
});

test("only what the owner typed counts as the owner's word, and a message typed mid-run is not an answer", async () => {
	const user = (id: string, content: string) => branch.push({ type: "message", id, parentId: null, timestamp: "2026-12-23T00:00:00.000Z", message: { role: "user", content } });
	await handlers.input!({ text: "fix it", source: "interactive" }, ctx);
	user("u1", "fix it");
	await handlers.input!({ text: "yes", source: "extension" }, ctx);
	user("u2", "yes");
	await handlers.input!({ text: "don't push", source: "interactive", streamingBehavior: "steer" }, ctx);
	user("u3", "don't push");
	await handlers.input!({ text: "/skill:plan it", source: "interactive" }, ctx);
	user("u4", "<skill>the whole plan skill</skill> it");
	await call("read", { path: "a" });
	const records = readFileSync(log().at(-1)!.payload.transcript_path, "utf8").trim().split("\n").map((l) => JSON.parse(l));
	expect(records.map((r) => [r.uuid, r.type, (r.origin ?? r.attachment?.origin)?.kind])).toEqual([
		["u1", "user", "human"], ["u2", "user", undefined], ["u3", "user", undefined], ["u3", "attachment", "human"], ["u4", "user", "human"],
	]);
});

test("a skill file reads with real paths, unless the project is the plugin source itself", async () => {
	const text = "run ${CLAUDE_PLUGIN_ROOT}/x and ${CLAUDE_SKILL_DIR}/y";
	const read = (cwd: string) =>
		handlers.tool_result!({ toolName: "read", toolCallId: "c1", input: { path: join(plugins, "atlas/skills/plan/SKILL.md") }, content: [{ type: "text", text }], isError: false }, { ...ctx, cwd });
	const elsewhere = mkdtempSync(join(tmpdir(), "pi-elsewhere-"));
	expect((await read(elsewhere)).content[0].text).toBe(`run ${join(plugins, "atlas")}/x and ${join(plugins, "atlas/skills/plan")}/y`);
	expect((await read(plugins))?.content[0].text ?? text).toBe(text);
	rmSync(elsewhere, { recursive: true });
});

test("a call made by a script is gated, and its context goes up to the caller's result", async () => {
	behave({ pre: { out: { hookSpecificOutput: { permissionDecision: "deny", permissionDecisionReason: "no" } } } });
	const nested = { toolName: "bash", toolCallId: "c1/1", parentToolCallId: "c1", input: { command: "ls" } };
	expect(await handlers.tool_call!(nested, ctx)).toEqual({ block: true, reason: "no" });
	behave({ pre: context("pre"), prompt: context("steer") });
	await handlers.input!({ text: "wait", source: "interactive", streamingBehavior: "steer" }, ctx);
	await handlers.tool_call!(nested, ctx);
	// the script's data stays clean, and the owner's steered context is not spent on it
	expect(await handlers.tool_result!({ ...nested, content: [{ type: "text", text: "out" }], isError: false }, ctx)).toBeUndefined();
	behave({});
	const text = (await result("codemode", {}))!.content.map((c: any) => c.text).join("\n");
	expect(text).toContain("pre-context");
	expect(text).toContain("steer-context");
});

test("a call made by a script tells the hooks which script, so the inline limit counts the script once", async () => {
	const nested = { toolName: "bash", toolCallId: "c1/1", parentToolCallId: "c1", input: { command: "ls" } };
	await handlers.tool_call!(nested, ctx);
	await handlers.tool_result!({ ...nested, toolName: "edit", input: { path: "a" }, content: [{ type: "text", text: "out" }], isError: false }, ctx);
	expect(log().map((r) => [r.tag, r.payload.script_call_id])).toContainEqual(["pre", "c1"]);
	expect(log().map((r) => [r.tag, r.payload.script_call_id])).toContainEqual(["post", "c1"]);
	await call("read", { path: "a" });
	expect(log().at(-1)!.payload).not.toHaveProperty("script_call_id");
});

test("the real git guard refuses a push through every shell another package adds, and in its child agents", async () => {
	const repo = mkdtempSync(join(tmpdir(), "pi-repo-"));
	Bun.spawnSync(["git", "init", "-q", "-b", "main", repo]);
	Bun.spawnSync(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "a"]);
	const push = "git push origin main";
	writeFileSync(join(repo, "flow.js"), `await shell("${push}")`);
	const calls: [string, object][] = [
		["bg_run", { name: "a", command: push, isAgent: false }],
		["exec_command", { cmd: push }],
		["ctx_execute", { language: "shell", code: push }],
		["ctx_batch", { commands: [push], queries: ["x"] }],
		["workflow", { name: "a", script: `const r = await shell("${push}", { timeoutMs: 5 }); return r` }],
		["workflow", { name: "a", scriptPath: "flow.js" }],
	];
	for (const register of [registerHooks, registerGates]) {
		handlers = {};
		register({ on: (e: string, h: any) => (handlers[e] = h), sendMessage: () => {}, appendEntry: () => {} } as any);
		const tried = async (toolName: string, input: object) => (await handlers.tool_call!({ toolName, toolCallId: toolName, input }, { ...ctx, cwd: repo }))?.reason ?? "";
		for (const [toolName, input] of calls) expect([toolName, await tried(toolName, input)]).toEqual([toolName, expect.stringContaining("atlas git policy")]);
		expect(await tried("workflow", { name: "a", script: 'await shell("git status")' })).not.toContain("atlas git policy");
	}
	rmSync(repo, { recursive: true });
}, 30000);

test("an agent another package runs keeps the gates and gets no session, Stop or lead bookkeeping", async () => {
	expect(isPackageChild()).toBe(false);
	leadStarted("sid-1");
	expect(isPackageChild()).toBe(true);
	leadEnded();
	expect(isPackageChild()).toBe(false);
	process.env.PI_SUBAGENT_CHILD = "1";
	expect(isPackageChild()).toBe(true);
	delete process.env.PI_SUBAGENT_CHILD;

	process.env.ATLAS_LEAD_SESSION = "sid-1";
	handlers = {};
	registerGates({ on: (e: string, h: any) => (handlers[e] = h) } as any, plugins);
	expect(Object.keys(handlers).sort()).toEqual(["session_shutdown", "tool_call", "tool_result"]); // shutdown only drops the transcript copy
	ctx.sessionManager.getSessionId = () => "child";
	await call("read", { path: "a" });
	expect(log().find((r) => r.tag === "pre")!.payload).toMatchObject({ session_id: "sid-1", agent_id: "child", agent_type: "pi-package" });
	expect(process.env.ATLAS_LEAD_SESSION).toBe("sid-1");
});

test("the real git guard still refuses a forbidden push made by a script", async () => {
	const repo = mkdtempSync(join(tmpdir(), "pi-repo-"));
	Bun.spawnSync(["git", "init", "-q", "-b", "main", repo]);
	Bun.spawnSync(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "a"]);
	handlers = {};
	registerHooks({ on: (e: string, h: any) => (handlers[e] = h), sendMessage: () => {}, appendEntry: () => {} } as any);
	const push = { toolName: "bash", toolCallId: "c1/1", parentToolCallId: "c1", input: { command: "git push origin main" } };
	const out = await handlers.tool_call!(push, { ...ctx, cwd: repo });
	rmSync(repo, { recursive: true });
	expect(out).toMatchObject({ block: true });
	expect(out.reason).toContain("atlas git policy");
});

test("after a compaction SessionStart runs again as compact and its context is sent, without a new turn", async () => {
	behave({ boot: context("boot") });
	await handlers.session_compact!({ reason: "threshold" }, ctx);
	expect(log().at(-1)!.payload).toMatchObject({ hook_event_name: "SessionStart", source: "compact" });
	expect(sent).toEqual([[{ customType: "atlas-hooks", content: "boot-context", display: false }, { triggerTurn: false }]]);
	process.env.ATLAS_PI_WORKER = "1";
	load();
	await handlers.session_compact!({ reason: "threshold" }, ctx);
	expect(sent).toHaveLength(1);
});

test("moving in the session tree drops what waited on the old branch", async () => {
	behave({ pre: context("pre"), stop: { out: { decision: "block", reason: "not yet" } } });
	await call("read", { path: "a" });
	await settle();
	await handlers.session_tree!({}, ctx);
	await settle();
	expect(log().at(-1)!.payload.stop_hook_active).toBe(false);
	behave({});
	expect(await result("read", { path: "a" })).toBeUndefined();
});

test("a nested call whose arguments Pi left out keeps the input seen live", () => {
	const transcript = new Transcript();
	transcript.nestedArgs.set("p1/1", { path: "big.ts", content: "x" });
	const calls = [{ id: "p1/1", name: "write", argumentsBytes: 9000, status: "ok" }];
	const entry = { type: "message", id: "e1", message: { role: "toolResult", toolCallId: "p1", toolName: "codemode", content: [], nestedCalls: { complete: false, calls } } };
	const path = transcript.sync([entry], { session: "nested-args", cwd: "/w" })!;
	expect(readFileSync(path, "utf8")).toContain('"file_path":"/w/big.ts"');
	transcript.discard();
});

test("a workflow file is read once, as the runner reads it, and the runner gets the checked text", async () => {
	writeFileSync(join(plugins, "flow.js"), "return 1 // checked");
	const input: any = { name: "a", scriptPath: "  flow.js\n" };
	expect(await call("workflow", input)).toBeUndefined();
	expect(input).toEqual({ name: "a", script: "return 1 // checked" });
	expect(log()[0]!.payload.tool_input.code).toContain("// checked");
	for (const bad of [{ scriptPath: "missing.js" }, { scriptPath: "  " }, { scriptPath: 3 }, { scriptPath: "flow.js", script: "return 2" }])
		expect(await call("workflow", { name: "a", ...bad })).toMatchObject({ block: true, reason: expect.stringContaining("workflow") });
});

test("a child's transcript copy is gone when the child is disposed, with no lead bookkeeping", async () => {
	for (const file of [undefined, "/s.jsonl"]) {
		handlers = {};
		registerGates({ on: (e: string, h: any) => (handlers[e] = h) } as any, plugins);
		ctx.sessionManager.getSessionFile = () => file;
		await call("read", { path: "a" });
		const path = log().at(-1)!.payload.transcript_path;
		expect(existsSync(path)).toBe(true);
		await handlers.session_shutdown!({}, ctx);
		expect(existsSync(path)).toBe(false);
	}
	expect(tags()).not.toContain("end");
});

test("the Skill hooks fire for each skill the skills tool says it read, and only those", async () => {
	put("atlas/hooks/hooks.json", JSON.stringify({ hooks: { PostToolUse: [group("Skill", cmd("skill"))] } }));
	const reads = ["atlas/skills/one", "programmer/skills/two"].map((dir) => {
		put(`${dir}/SKILL.md`, "x");
		return { name: dir.split("/").at(-1)!, skillPath: join(plugins, dir, "SKILL.md"), path: join(plugins, dir, "SKILL.md"), kind: "skill" };
	});
	put("atlas/skills/three/SKILL.md", "x");
	const ref = { name: "three", skillPath: join(plugins, "atlas/skills/three/SKILL.md"), path: join(plugins, "atlas/skills/three/references/r.md"), kind: "reference" };
	put("atlas/skills/three/references/r.md", "x");
	load();
	const text = "--- one ---\nroot ${CLAUDE_PLUGIN_ROOT} dir ${CLAUDE_SKILL_DIR}\n\n--- two ---\ndir ${CLAUDE_SKILL_DIR}\n\n--- three/references/r.md ---\ndir ${CLAUDE_SKILL_DIR}";
	const out = await handlers.tool_result!(
		{ toolName: "skills", toolCallId: "c9", input: { command: "read one two" }, content: [{ type: "text", text }], details: { skillReads: { version: 1, reads: [...reads, ref] } }, isError: false },
		{ ...ctx, cwd: tmpdir() }, // outside the checkout, and real: hooks are spawned there
	);
	expect(log().map((r) => r.payload.tool_input.skill)).toEqual(["atlas:one", "programmer:two"]);
	expect(new Set(log().map((r) => r.payload.tool_use_id)).size).toBe(2);
	const at = (dir: string) => join(plugins, dir);
	expect(out.content[0].text).toBe(
		`--- one ---\nroot ${at("atlas")} dir ${at("atlas/skills/one")}\n\n--- two ---\ndir ${at("programmer/skills/two")}\n\n--- three/references/r.md ---\ndir ${at("atlas/skills/three")}`,
	);
});

test("a session without a way to claude-mem tells the gates so, and any doubt leaves it to them", async () => {
	const said = async (more: object) => {
		load(more);
		await handlers.tool_call!({ type: "tool_call", toolName: "read", toolCallId: "t1", input: { path: "a.ts" } }, ctx);
		return log().filter((r) => r.tag === "pre").at(-1)!.payload.recall_route;
	};
	const tools = (...names: string[]) => ({ getActiveTools: () => names });
	expect(await said(tools("read", "bash", "mcp__tickets__list"))).toBe(false);
	for (const way of ["codemode", "tool_search", "claude_mem_search", "mcp", "mcp__claude_mem__search", "mcp__plugin_claude-mem_mcp-search__search"]) expect([way, await said(tools("read", way))]).toEqual([way, undefined]);
	expect(await said({})).toBeUndefined();
	expect(await said({ getActiveTools: () => { throw new Error("not yet"); } })).toBeUndefined();
});

test("picking the plan in the question dialog is the go-ahead; any other pick is not", async () => {
	load();
	const answered = (allows: object[]) => handlers.tool_result!({ toolName: "atlas_ask", toolCallId: "a", input: {}, isError: false, content: [{ type: "text", text: "ok" }], details: { allows } }, ctx);
	await answered([{ action: "push", ref: "main" }]);
	expect(tags()).not.toContain("prompt");
	await answered([{ action: "plan" }]);
	expect(log().filter((r) => r.tag === "prompt").map((r) => r.payload.prompt)).toEqual(["approve"]);
});
