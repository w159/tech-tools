import { afterAll, beforeAll, expect, test } from "bun:test";
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { registerAgents } from "./agents";
import { loadAgents } from "./agents-defs";

const work = mkdtempSync(join(tmpdir(), "atlas-pi-test-"));
const saved = { ...process.env };

// Stands in for `pi --mode json`: one assistant message_end that echoes argv, env and the prompt file.
const FAKE_PI = `#!/usr/bin/env bun
import { readFileSync } from "node:fs";
const argv = process.argv.slice(2);
const mode = process.env.FAKE_PI_MODE;
if (mode === "sleep") await Bun.sleep(60_000);
const at = argv.indexOf("--append-system-prompt");
const env = Object.fromEntries(["ATLAS_HARNESS", "CLAUDE_PLUGIN_ROOT", "ATLAS_LEAD_SESSION", "ATLAS_PI_WORKER", "ATLAS_PI_CONNECTORS"].map((k) => [k, process.env[k]]));
const echo = JSON.stringify({ argv, env, prompt: readFileSync(argv[at + 1], "utf8") });
const text = "STATUS: PARTIAL\\n" + echo + (mode === "big" ? "x".repeat(200_000) + "THE-END" : "");
const emit = (event) => process.stdout.write(JSON.stringify(event) + "\\n");
emit({ type: "session" });
emit({ type: "message_end", message: { role: "assistant", content: [{ type: "text", text }], stopReason: "stop" } });
`;

beforeAll(() => {
	const bin = join(work, "pi");
	writeFileSync(bin, FAKE_PI);
	chmodSync(bin, 0o755);
	process.env.ATLAS_PI_BIN = bin;
	delete process.env.ATLAS_PI_WORKER;
});
afterAll(() => {
	process.env = saved;
	rmSync(work, { recursive: true, force: true });
});

function tool(): any {
	let registered: any;
	registerAgents({ registerTool: (t: any) => (registered = t) } as any);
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
	expect(flag(argv, "--tools")).toEqual(["read", "grep", "find"]);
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
	expect(argv.slice(0, 4)).toEqual(["--mode", "json", "-p", "--no-session"]);
	expect(argv.at(-1)).toBe("Task: do it");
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
