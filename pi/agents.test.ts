import { afterAll, beforeAll, expect, test } from "bun:test";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as agentsModule from "./agents.ts";
import { registerAgents, unfinishedRuns } from "./agents.ts";
import { loadAgents } from "./agents-defs.ts";
import { tierModel } from "./models.ts";
import { running, runsDir } from "./runs.ts";

const work = mkdtempSync(join(tmpdir(), "atlas-pi-test-"));
const saved = { ...process.env };

// Stands in for `pi --mode json`: one assistant message_end that echoes argv, env and the prompt file.
const FAKE_PI = `#!/usr/bin/env bun
import { appendFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
const argv = process.argv.slice(2);
const mode = process.env.FAKE_PI_MODE;
const emit = (event) => process.stdout.write(JSON.stringify(event) + "\\n");
const session = argv[argv.indexOf("--session-dir") + 1];
const resumed = existsSync(session);
mkdirSync(session, { recursive: true });
appendFileSync(session + "/s.jsonl", "{}\\n");
if (mode === "noisy") {
	process.stderr.write("FIRST-LINE" + "e".repeat(20_000) + "LAST-LINE");
	process.exit(1);
}
if (mode === "stubborn") process.on("SIGTERM", () => {});
if ((mode === "sleep" || mode === "stubborn") && !resumed) {
	await Bun.write(session + "/pid", String(process.pid));
	emit({ type: "tool_execution_start", toolName: "bash", args: { command: "make" } });
	await Bun.sleep(60_000);
}
if (mode === "die" && !resumed) process.kill(process.pid, "SIGKILL");
const at = argv.indexOf("--append-system-prompt");
const env = Object.fromEntries(["ATLAS_HARNESS", "CLAUDE_PLUGIN_ROOT", "ATLAS_LEAD_SESSION", "ATLAS_PI_WORKER", "ATLAS_PI_AGENT", "ATLAS_PI_CONNECTORS"].map((k) => [k, process.env[k]]));
const echo = JSON.stringify({ argv, env, prompt: readFileSync(argv[at + 1], "utf8") });
const text = "STATUS: PARTIAL\\n" + echo + (mode === "big" ? "x".repeat(200_000) + "THE-END" : "");
emit({ type: "session" });
emit({ type: "tool_execution_start", toolName: "read", args: { path: "app.py" } });
emit({ type: "message_end", message: { role: "assistant", provider: "p", model: "m", usage: { input: 7 }, content: [{ type: "text", text }], stopReason: "stop" } });
emit({ type: "agent_settled", aborted: false });
`;

beforeAll(() => {
	const bin = join(work, "pi");
	writeFileSync(bin, FAKE_PI);
	chmodSync(bin, 0o755);
	process.env.ATLAS_PI_BIN = bin;
	process.env.ATLAS_HOME = join(work, "home");
	delete process.env.ATLAS_PI_WORKER;
	// A lead session exports its tier models, which would replace the frontmatter names asserted below.
	for (const name of Object.keys(process.env)) if (name.startsWith("ATLAS_PI_MODEL_")) delete process.env[name];
});
afterAll(() => {
	process.env = saved;
	rmSync(work, { recursive: true, force: true });
});

const usage: any[] = [];
function tool(): any {
	let registered: any;
	registerAgents({ registerTool: (t: any) => (registered = t), appendUsage: (u: any) => usage.push(u) } as any);
	return registered;
}
const ctx = { cwd: work, model: { provider: "prov", id: "lead-model" }, sessionManager: { getSessionId: () => "lead-123" } };
const run = (agent: string, signal?: AbortSignal) => tool().execute("call1", { agent, task: "do it" }, signal, undefined, ctx);
async function echo(agent: string) {
	const result = await run(agent);
	return { result, ...JSON.parse(result.content[0].text.split("\n")[1]) };
}
async function until(ready: () => boolean) {
	for (const end = Date.now() + 10_000; !ready(); await Bun.sleep(20)) if (Date.now() > end) throw new Error("timed out waiting");
}
/** A sleeping worker that is up: its listing and the pid of its Pi. */
async function started(name: string) {
	const call = tool().execute(`call-${name}`, { agent: "explorer", name, task: "do it" }, undefined, undefined, ctx);
	const outcome: Promise<string> = call.then(() => "resolved", (error: Error) => error.message);
	await until(() => running().some((w) => w.name === name && w.tool === "bash"));
	const { id } = running().find((w) => w.name === name)!;
	return { id, outcome, pid: Number(readFileSync(join(runsDir(work), id, "session", "pid"), "utf8")) };
}
const flag = (argv: string[], name: string) => (argv.includes(name) ? argv[argv.indexOf(name) + 1]!.split(",") : []);

test("department agents are offered beside the plugin agents", () => {
	const agents = loadAgents();
	for (const name of ["explorer", "armada-it-ops", "principles-judge", "alert-responder", "discover-brand", "identity-auditor"]) {
		expect(agents.has(name)).toBe(true);
	}
	expect(tool().description).toContain("armada:alert-responder");
});

test("a read-only tools: list gets no bash, edit or write", async () => {
	const { argv } = await echo("programmer:principles-judge");
	expect(flag(argv, "--tools")).toEqual(["read", "grep", "find", "compress", "decompress", "search_context", "acp_status", "acp_cache", "acp_read_original_image"]);
});

test("disallowedTools removes tools, with Claude names mapped to Pi", async () => {
	const { argv, env } = await echo("atlas:explorer");
	const excluded = flag(argv, "--exclude-tools");
	for (const name of ["edit", "write", "atlas_agent", "mcp__lean_ctx__ctx_patch", "mcp__vanta__*"]) expect(excluded).toContain(name);
	expect(flag(argv, "--tools")).toEqual(["+grep", "+find"]);
	expect(env.ATLAS_PI_CONNECTORS).toBe("none");
});

test("child runs in json print mode with model and thinking from frontmatter", async () => {
	const { argv } = await echo("explorer");
	expect(argv[0]).toBe("-p");
	expect(flag(argv, "--mode")).toEqual(["json"]);
	expect(argv).not.toContain("--no-session");
	expect(argv.slice(-2)).toEqual(["--", "Task: do it"]);
	expect(flag(argv, "--model")).toEqual(["haiku"]);
	expect(flag(argv, "--thinking")).toEqual(["low"]);
	const inherit = await echo("armada:alert-responder");
	expect(flag(inherit.argv, "--model")).toEqual(["prov/lead-model"]);
});

test("child is a worker seat of this session", async () => {
	const { env } = await echo("implementer");
	expect(env.ATLAS_HARNESS).toBe("pi");
	expect(env.ATLAS_LEAD_SESSION).toBe("lead-123");
	expect(env.ATLAS_PI_WORKER).toBe("1");
	expect(env.ATLAS_PI_AGENT).toBe("atlas:implementer");
	expect(env.CLAUDE_PLUGIN_ROOT).toEndWith(join("plugins", "atlas"));
});

test("prompts carry Pi tool names and the STATUS contract; status is returned", async () => {
	for (const [name, agent] of loadAgents()) {
		expect([name, /ToolSearch|SendMessage|mcp__plugin_|mcp__[a-z0-9_]*-|`(Read|Grep|Glob|Bash)`|CLAUDE_PLUGIN_ROOT\}/.exec(agent.prompt)?.[0]]).toEqual([name, undefined]);
		expect(agent.prompt).toContain("STATUS: DONE|PARTIAL|FAILED|BLOCKED");
	}
	const { result, prompt } = await echo("explorer");
	expect(prompt).toContain("mcp__lean_ctx__ctx_search");
	expect(result.details.status).toBe("PARTIAL");
});

test("output over the cap is saved whole under .atlas/.run", async () => {
	process.env.FAKE_PI_MODE = "big";
	try {
		const result = await run("explorer");
		const text = result.content[0].text;
		expect(text.length).toBeLessThan(60_000);
		expect(result.details.fullOutput).toStartWith(join(work, ".atlas", ".run"));
		expect(text).toContain(result.details.fullOutput);
		expect(readFileSync(result.details.fullOutput, "utf8")).toEndWith("THE-END");
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
});

test("timeout and abort kill the child", async () => {
	process.env.FAKE_PI_MODE = "sleep";
	try {
		process.env.ATLAS_PI_AGENT_TIMEOUT_S = "1";
		await expect(run("explorer")).rejects.toThrow("timed out after 1s");
		delete process.env.ATLAS_PI_AGENT_TIMEOUT_S;
		const abort = new AbortController();
		setTimeout(() => abort.abort(), 200);
		await expect(run("explorer", abort.signal)).rejects.toThrow("aborted");
	} finally {
		delete process.env.FAKE_PI_MODE;
		delete process.env.ATLAS_PI_AGENT_TIMEOUT_S;
	}
}, 15_000);

test("a worker never gets atlas_agent", () => {
	process.env.ATLAS_PI_WORKER = "1";
	try {
		expect(tool()).toBeUndefined();
	} finally {
		delete process.env.ATLAS_PI_WORKER;
	}
});

const lead = { provider: "openai", id: "gpt-x" };
test("a tier stays on the lead's provider, else it is the lead's own model", () => {
	const available = [{ provider: "bedrock", id: "claude-haiku" }, { provider: "anthropic", id: "claude-haiku-5" }];
	expect(tierModel("haiku", { provider: "anthropic", id: "claude-opus-5" }, available)).toBe("anthropic/haiku");
	expect(tierModel("haiku", lead, available)).toBe("openai/gpt-x");
	expect(tierModel("haiku", undefined, available)).toBe("haiku");
});

test("progress and usage of the child reach the lead", async () => {
	usage.length = 0;
	const updates: any[] = [];
	await tool().execute("call2", { agent: "explorer", name: "look", task: "do it" }, undefined, (u: any) => updates.push(u.content[0].text), ctx);
	expect(updates).toEqual([expect.stringMatching(/^look: \d+s, 1 tool call, now read app\.py$/)]); // the seconds are the machine's
	expect(running()).toEqual([]);
	expect(usage).toEqual([{ kind: "subagent", provider: "p", model: "m", usage: { input: 7 }, note: "explorer" }]);
});

test("a running worker is listed with its tool and elapsed time, and abort leaves no process", async () => {
	process.env.FAKE_PI_MODE = "sleep";
	const abort = new AbortController();
	const updates: string[] = [];
	try {
		const call = tool().execute("call5", { agent: "explorer", name: "slow", task: "do it" }, abort.signal, (u: any) => updates.push(u.content[0].text), { ...ctx, mode: "tui" });
		// not expect().rejects yet: bun waits inside it, and the abort below would never run
		const failed = call.then(() => "resolved", (error: Error) => error.message);
		// the 1 s tick has to move the elapsed time while the one tool still runs
		await until(() => /^slow: [1-9]\d*s, 1 tool call/.test(updates.at(-1) ?? ""));
		const [worker] = running();
		expect(worker).toMatchObject({ name: "slow", role: "explorer", tool: "bash" });
		expect(updates.at(-1)).toMatch(/^slow: [1-9]\d*s, 1 tool call, now bash make$/);
		const pid = Number(readFileSync(join(runsDir(work), worker!.id, "session", "pid"), "utf8"));
		abort.abort();
		expect(await failed).toContain("aborted");
		expect(running()).toEqual([]);
		expect(() => process.kill(pid, 0)).toThrow();
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
}, 15_000);

test("a worker that dies is resumed in its own session, without the lead's help", async () => {
	process.env.FAKE_PI_MODE = "die";
	try {
		const { argv } = await echo("explorer");
		expect(argv.at(-1)).toContain("do not repeat them");
		expect(argv.at(-1)).toContain("may have partly or fully run");
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
});

test("a run that was cut off is listed, resumes by id, and its finished report is not worked out twice", async () => {
	process.env.FAKE_PI_MODE = "sleep";
	const abort = new AbortController();
	let id = "";
	try {
		const failed = run("explorer", abort.signal).then(() => "resolved", (error: Error) => error.message);
		await until(() => running().some((w) => w.tool === "bash")); // a time limit could end it before its session exists
		abort.abort();
		id = /resume: "([^"]+)"/.exec(await failed)![1]!;
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
	expect(unfinishedRuns(work)).toContain(`${id} (explorer, started`);
	const resume = () => tool().execute("call3", { resume: id }, undefined, undefined, ctx);
	const first = await resume();
	expect(JSON.parse(first.content[0].text.split("\n")[1]).argv.at(-1)).toContain("continuing in the same session");
	expect(unfinishedRuns(work)).not.toContain(id);
	await expect(resume()).rejects.toThrow(`Run ${id} already delivered its report`);
	await expect(tool().execute("call4", { resume: "nope" }, undefined, undefined, ctx)).rejects.toThrow("No run nope");
}, 15_000);

test("resume together with task or agent is refused", async () => {
	for (const extra of [{ task: "other" }, { agent: "explorer" }]) {
		await expect(tool().execute("call6", { resume: "any", ...extra }, undefined, undefined, ctx)).rejects.toThrow("resume takes no agent or task");
	}
});

test("a report that cannot be saved is still returned cut, and the run is done", async () => {
	const cwd = join(work, "unwritable");
	mkdirSync(cwd);
	writeFileSync(join(cwd, ".atlas"), "a file where the folder should be");
	process.env.FAKE_PI_MODE = "big";
	try {
		const result = await tool().execute("call7", { agent: "explorer", task: "do it" }, undefined, undefined, { ...ctx, cwd });
		expect(result.content[0].text).toContain("the full report could not be saved");
		expect(result.content[0].text.length).toBeLessThan(60_000);
		expect(result.details.fullOutput).toBeUndefined();
		expect(unfinishedRuns(cwd)).toBe("");
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
});

// finding 8: the lead can die after the worker finished and before the result is in its session
test("a finished report the lead never stored is replayed without running Pi again", async () => {
	const cwd = join(work, "stranded");
	mkdirSync(cwd);
	const entries: any[] = [];
	const lead = { ...ctx, cwd, sessionManager: { getSessionId: () => "lead-9", getEntries: () => entries } };
	const call = (params: object) => tool().execute("call8", params, undefined, undefined, lead);
	const first = await call({ agent: "explorer", task: "do it" });
	const id: string = first.details.run;
	const session = () => readFileSync(join(runsDir(cwd), id, "session", "s.jsonl"), "utf8");
	const before = session();
	expect(unfinishedRuns(cwd, lead.sessionManager)).toContain(id);
	expect((await call({ resume: id })).content[0].text).toBe(first.content[0].text);
	expect(session()).toBe(before);
	entries.push({ type: "message", message: { role: "toolResult", toolName: "atlas_agent", isError: false, details: { run: id } } });
	expect(unfinishedRuns(cwd, lead.sessionManager)).toBe("");
	await expect(call({ resume: id })).rejects.toThrow("already delivered");
});

// a result read through codemode or a workflow has no atlas_agent entry of its own
test("the end of the turn marks its reports as delivered", async () => {
	const cwd = join(work, "turn");
	mkdirSync(cwd);
	const lead = { ...ctx, cwd, sessionManager: { getSessionId: () => "lead-9", getEntries: () => [] } };
	let agent: any;
	let turnEnd: () => void = () => {};
	registerAgents({ registerTool: (t: any) => (agent = t), appendUsage: () => {}, on: (_: string, fn: () => void) => (turnEnd = fn) } as any);
	const { details } = await agent.execute("call9", { agent: "explorer", task: "do it" }, undefined, undefined, lead);
	turnEnd();
	expect(unfinishedRuns(cwd, lead.sessionManager)).toBe("");
	await expect(agent.execute("call10", { resume: details.run }, undefined, undefined, lead)).rejects.toThrow("already delivered");
});

// finding 9
test("a report that cannot be saved in the project still returns its end", async () => {
	const cwd = join(work, "unwritable-end");
	mkdirSync(cwd);
	writeFileSync(join(cwd, ".atlas"), "a file where the folder should be");
	process.env.FAKE_PI_MODE = "big";
	try {
		const result = await tool().execute("call11", { agent: "explorer", task: "do it" }, undefined, undefined, { ...ctx, cwd });
		expect(result.content[0].text).toContain("THE-END");
		expect(result.content[0].text.startsWith("STATUS: PARTIAL")).toBe(true);
		// named, so truncate.ts leaves the result whole instead of cutting the end off again
		expect(readFileSync(result.details.fullOutputPath, "utf8")).toEndWith("THE-END");
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
});

test("a timeout that is not a positive number falls back to the default", async () => {
	try {
		for (const value of ["0", "-5", "soon", "Infinity"]) {
			process.env.ATLAS_PI_AGENT_TIMEOUT_S = value;
			expect([value, (await run("explorer")).details.status]).toEqual([value, "PARTIAL"]);
		}
	} finally {
		delete process.env.ATLAS_PI_AGENT_TIMEOUT_S;
	}
}, 30_000);

// Without Node the child is Pi itself, so its stderr is what atlas_agent keeps; a fresh process, as the lookup is cached.
test("long stderr keeps its start and its end", () => {
	const bin = join(work, "no-node");
	if (!existsSync(bin)) {
		mkdirSync(bin);
		symlinkSync(process.execPath, join(bin, "bun"));
	}
	const script = `import { registerAgents } from ${JSON.stringify(join(import.meta.dirname, "agents.ts"))};
let tool;
registerAgents({ registerTool: (t) => (tool = t), appendUsage() {} });
await tool.execute("call8", { agent: "explorer", task: "do it" }, undefined, undefined, { cwd: ${JSON.stringify(work)}, sessionManager: { getSessionId: () => "s" } }).catch((e) => console.log(e.message));`;
	const out = Bun.spawnSync([process.execPath, "-e", script], { env: { ...process.env, PATH: `${bin}:/usr/bin:/bin`, FAKE_PI_MODE: "noisy" } }).stdout.toString();
	expect(out).toContain("FIRST-LINE");
	expect(out).toContain("LAST-LINE");
	expect(out.length).toBeLessThan(10_000);
});

test("a Pi that ignores SIGTERM is not left behind", async () => {
	process.env.FAKE_PI_MODE = "stubborn";
	const abort = new AbortController();
	try {
		const outcome = run("explorer", abort.signal).then(() => "resolved", (error: Error) => error.message);
		await until(() => running().some((w) => w.tool === "bash"));
		const pid = Number(readFileSync(join(runsDir(work), running()[0]!.id, "session", "pid"), "utf8"));
		abort.abort();
		expect(await outcome).toContain("aborted");
		let alive = true;
		// a busy machine takes a moment to clear a killed process away
		for (let i = 0; alive && i < 30; i++) {
			await Bun.sleep(100);
			try {
				process.kill(pid, 0);
			} catch {
				alive = false;
			}
		}
		if (alive) process.kill(pid, "SIGKILL"); // do not leak it out of a failing test
		expect(alive).toBe(false);
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
}, 30_000);

test("stopAgent stops that worker only, and the call says the owner did it", async () => {
	const { stopAgent } = agentsModule as any;
	process.env.FAKE_PI_MODE = "sleep";
	try {
		const one = await started("one");
		const two = await started("two");
		expect(stopAgent("nope")).toBe(false);
		expect(stopAgent(one.id)).toBe(true);
		expect(await one.outcome).toContain("explorer was stopped by the owner");
		expect(() => process.kill(one.pid, 0)).toThrow();
		expect(stopAgent(one.id)).toBe(false);
		expect(running().map((w) => w.id)).toEqual([two.id]);
		expect(stopAgent(two.id)).toBe(true);
		await two.outcome;
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
}, 15_000);
