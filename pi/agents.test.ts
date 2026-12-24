import { afterAll, beforeAll, expect, test } from "bun:test";
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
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
if (mode === "sleep" && !resumed) {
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
	expect(updates).toEqual(["look: 0s, 1 tool call, now read app.py"]);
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
		await Bun.sleep(2_200);
		const [worker] = running();
		expect(worker).toMatchObject({ name: "slow", role: "explorer", tool: "bash" });
		expect(updates.at(-1)).toMatch(/^slow: [12]s, 1 tool call, now bash make$/);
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
	process.env.ATLAS_PI_AGENT_TIMEOUT_S = "1";
	let id = "";
	try {
		await run("explorer").catch((error: Error) => (id = /resume: "([^"]+)"/.exec(error.message)![1]!));
	} finally {
		delete process.env.FAKE_PI_MODE;
		delete process.env.ATLAS_PI_AGENT_TIMEOUT_S;
	}
	expect(unfinishedRuns(work)).toContain(`${id} (explorer, started`);
	const resume = () => tool().execute("call3", { resume: id }, undefined, undefined, ctx);
	const first = await resume();
	expect(JSON.parse(first.content[0].text.split("\n")[1]).argv.at(-1)).toContain("continuing in the same session");
	expect(unfinishedRuns(work)).not.toContain(id);
	process.env.FAKE_PI_MODE = "big"; // a second child would answer differently
	try {
		expect((await resume()).content).toEqual(first.content);
	} finally {
		delete process.env.FAKE_PI_MODE;
	}
	await expect(tool().execute("call4", { resume: "nope" }, undefined, undefined, ctx)).rejects.toThrow("No run nope");
}, 15_000);
