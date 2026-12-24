import { expect, mock, test } from "bun:test";
import { execSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

// Pi provides its package to extensions at run time; under bun the real truncate functions come from the installed Pi.
const pkg = process.env.ATLAS_PI_PACKAGE ?? join(execSync("npm root -g").toString().trim(), "@earendil-works/pi-coding-agent");
const installed = [join(process.env.HOME!, ".pi/agent/install/releases/1.11.0/node_modules/@earendil-works/pi-coding-agent"), pkg].find((p) =>
	existsSync(join(p, "dist/core/tools/truncate.js")),
)!;
const real = await import(join(installed, "dist/core/tools/truncate.js"));
mock.module("@earendil-works/pi-coding-agent", () => ({ ...real }));
const { registerTruncation, takeFullText } = await import("./truncate.ts");
const { registerHooks } = await import("./hooks.ts");

function fake() {
	const handlers: Array<(e: any, ctx: any) => any> = [];
	const pi = { on: (_: string, h: any) => handlers.push(h) } as any;
	/** Pi chains tool_result handlers: each sees the content the one before returned. */
	const emit = async (event: any) => {
		const current = { input: {}, isError: false, ...event };
		for (const h of handlers) Object.assign(current, (await h(current, {})) ?? {});
		return current;
	};
	return { pi, emit };
}
const lines = (n: number) => Array.from({ length: n }, (_, i) => `line ${i}`).join("\n");
const text = (t: string) => [{ type: "text", text: t }];
const fileOf = (out: string) => /Full output: (.+)\]$/.exec(out)![1]!;

test("head for reports, tail for command output, full text saved privately", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	const head = (await emit({ toolName: "atlas_team", content: text(lines(5000)) })).content[0].text;
	expect(head.startsWith("line 0\n")).toBe(true);
	expect(head).not.toContain("line 4999");
	expect(head).toContain("first part shown: 2000 of 5000 lines");
	const path = fileOf(head);
	expect(readFileSync(path, "utf8")).toBe(lines(5000));
	expect(statSync(path).mode & 0o777).toBe(0o600);
	expect(statSync(dirname(path)).mode & 0o077).toBe(0);
	const tail = (await emit({ toolName: "mcp__lean_ctx__ctx_shell", content: text(lines(5000)) })).content[0].text;
	expect(tail).toContain("line 4999\n");
	expect(tail).not.toContain("line 0\n");
});

test("old saved files are pruned", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	const first = fileOf((await emit({ toolName: "x", content: text(lines(3000)) })).content[0].text);
	const old = join(dirname(first), "old.txt");
	writeFileSync(old, "x");
	utimesSync(old, new Date(0), new Date(0));
	await emit({ toolName: "x", content: text(lines(3000)) });
	expect(existsSync(old)).toBe(false);
	expect(existsSync(first)).toBe(true);
});

test("one huge line is still cut, a STATUS line beyond the cut survives, images stay", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	const one = (await emit({ toolName: "x", content: text("é".repeat(100_000)) })).content[0].text;
	expect(Buffer.byteLength(one)).toBeLessThan(52_000);
	expect(one).not.toContain("\uFFFD");
	const image = { type: "image", data: "abc", mimeType: "image/png" };
	const out = await emit({ toolName: "atlas_team", content: [...text(`${lines(4000)}\nSTATUS: FAILED`), image] });
	expect(out.content[0].text).toContain("\nSTATUS: FAILED\n");
	expect(out.content[1]).toEqual(image);
});

test("left alone: short, self-truncating, nested, skill and already cut results", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	const long = text(lines(3000));
	for (const event of [
		{ toolName: "atlas_agent", content: text("STATUS: DONE") },
		{ toolName: "read", content: long },
		{ toolName: "bash", content: long },
		{ toolName: "x", content: long, parentToolCallId: "p" },
		{ toolName: "mcp__lean_ctx__ctx_read", content: long, input: { path: "/a/skills/b/SKILL.md" } },
		{ toolName: "mcp__s__t", content: long, details: { fullOutputPath: "/tmp/f" } },
		{ toolName: "atlas_agent", content: long, details: { fullOutput: "/tmp/f" } },
	])
		expect((await emit(event)).content).toBe(event.content);
});

test("context a later handler adds is not cut", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	pi.on("tool_result", (e: any) => ({ content: [...e.content, { type: "text", text: `HOOK ${"h".repeat(60_000)}` }] }));
	const out = await emit({ toolName: "x", content: text(lines(3000)) });
	expect(out.content.at(-1).text.length).toBe(60_005);
});

test("ATLAS_PI_TRUNCATE=0 turns it off", async () => {
	const { pi, emit } = fake();
	process.env.ATLAS_PI_TRUNCATE = "0";
	try {
		registerTruncation(pi);
	} finally {
		delete process.env.ATLAS_PI_TRUNCATE;
	}
	const content = text(lines(3000));
	expect((await emit({ toolName: "x", content })).content).toBe(content);
});

test("an errored call keeps its end, whatever the tool is called", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	const out = (await emit({ toolName: "mcp__x__deploy", isError: true, content: text(`${lines(5000)}\npermission denied`) })).content[0].text;
	expect(out).toContain("\npermission denied\n");
});

test("the last status lines are the ones kept", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	const steps = Array.from({ length: 25 }, (_, i) => `STATUS: step ${i}`).join("\n");
	const out = (await emit({ toolName: "atlas_team", content: text(`${lines(3000)}\n${steps}\nSTATUS: FAILED`) })).content[0].text;
	expect(out).toContain("\nSTATUS: FAILED\n");
	expect(out).not.toContain("STATUS: step 0\n");
});

test("the full text is handed out once, and the store is bounded", async () => {
	const { pi, emit } = fake();
	registerTruncation(pi);
	await emit({ toolName: "x", toolCallId: "a", content: text(lines(3000)) });
	expect(takeFullText("a")).toBe(lines(3000));
	expect(takeFullText("a")).toBeUndefined();
	const big = `start\n${"x".repeat(3_000_000)}\nend`;
	for (const id of ["b", "c"]) await emit({ toolName: "x", toolCallId: id, content: text(big) });
	expect(takeFullText("b")).toBeUndefined();
	expect(takeFullText("c")).toBe(big);
	await emit({ toolName: "x", toolCallId: "d", content: text(`start\n${"x".repeat(9_000_000)}\n401`) });
	const kept = takeFullText("d")!;
	expect(kept.length).toBeLessThanOrEqual(4_000_100);
	expect(kept.startsWith("start\n") && kept.endsWith("\n401")).toBe(true);
});

test("PostToolUse hooks and the synced transcript see the full output, the model the cut one", async () => {
	const root = mkdtempSync(join(tmpdir(), "pi-trunc-"));
	const plugins = join(root, "plugins");
	const log = join(root, "log.jsonl");
	for (const name of ["atlas/hooks", "atlas/agents", "armada/agents", "programmer"]) mkdirSync(join(plugins, name), { recursive: true });
	const group = [{ matcher: "*", hooks: [{ type: "command", command: `cat >> '${log}'; echo >> '${log}'`, timeout: 10 }] }];
	writeFileSync(join(plugins, "atlas/hooks/hooks.json"), JSON.stringify({ hooks: { PostToolUse: group } }));
	writeFileSync(join(plugins, "armada/.mcp.json"), JSON.stringify({ mcpServers: {} }));
	const before = { home: process.env.ATLAS_HOME, worker: process.env.ATLAS_PI_WORKER, lead: process.env.ATLAS_LEAD_SESSION };
	process.env.ATLAS_HOME = join(root, "home");
	delete process.env.ATLAS_PI_WORKER;
	try {
		const handlers: Record<string, Array<(e: any, ctx: any) => any>> = {};
		const pi = { on: (e: string, h: any) => (handlers[e] ??= []).push(h), sendMessage() {}, appendEntry() {} } as any;
		registerTruncation(pi);
		registerHooks(pi, plugins);
		const branch: any[] = [];
		const ctx = { cwd: root, hasUI: false, sessionManager: { getSessionId: () => "sid-t", getSessionFile: () => "/s.jsonl", getBranch: () => branch } };
		const full = `${lines(5000)}\n{"error":"401 Unauthorized"}`;
		const run = async (id: string) => {
			const event: any = { toolName: "mcp__ninjaone__devices", toolCallId: id, input: {}, content: text(full), isError: false };
			for (const h of handlers.tool_result!) Object.assign(event, (await h(event, ctx)) ?? {});
			return event;
		};
		const first = await run("t1");
		expect(first.content[0].text).not.toContain("401 Unauthorized");
		branch.push({ type: "message", id: "m1", timestamp: new Date().toISOString(), message: { role: "toolResult", toolCallId: "t1", toolName: first.toolName, content: first.content, isError: false } });
		await run("t2"); // the next event syncs the first result
		const payload = JSON.parse(readFileSync(log, "utf8").split("\n")[0]!);
		expect(payload.tool_response).toBe(full);
		const synced = readFileSync(join(root, "home", "pi-transcripts", "sid-t.jsonl"), "utf8");
		expect(synced).toContain("401 Unauthorized");
	} finally {
		for (const [key, value] of [["ATLAS_HOME", before.home], ["ATLAS_PI_WORKER", before.worker], ["ATLAS_LEAD_SESSION", before.lead]] as const)
			if (value === undefined) delete process.env[key];
			else process.env[key] = value;
		rmSync(root, { recursive: true, force: true });
	}
});
