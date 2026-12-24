import { afterEach, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { registerChildGuard } from "./guard-children.ts";

const ctx = { sessionManager: { getSessionId: () => "s1" } };
const setup = (load: any, dir = mkdtempSync(join(tmpdir(), "guard-"))) => {
	const handlers: Record<string, any> = {};
	registerChildGuard({ on: (e: string, h: any) => (handlers[e] = h) } as any, load, dir);
	return handlers;
};
afterEach(() => void delete process.env.ATLAS_PI_WORKER);

test("every child must load the gates and the owner's permission gate, registered once per session", async () => {
	const dir = mkdtempSync(join(tmpdir(), "guard-"));
	mkdirSync(join(dir, "extensions"));
	writeFileSync(join(dir, "extensions", "permission-gate.ts"), "");
	const live: any[] = [];
	const h = setup(async () => (host: any) => (live.push(host), { dispose: () => live.splice(live.indexOf(host), 1) }), dir);
	await h.session_start({}, ctx);
	await h.session_start({}, ctx);
	expect(live).toHaveLength(1);
	expect(live[0].sessionId).toBe("s1");
	expect(live[0].extensions.map((e: any) => e.path)).toEqual([join(import.meta.dir, "index.ts"), join(dir, "extensions", "permission-gate.ts")]);
	expect(h.tool_call({ toolName: "subagent" })).toBeUndefined();
	h.session_shutdown();
	expect(live).toHaveLength(0);
});

test("no launch when the gates cannot be put into the children, and none when they were never registered", async () => {
	const broken = setup(async () => () => { throw new Error("second registration"); });
	await broken.session_start({}, ctx);
	expect(broken.tool_call({ toolName: "subagent_workflow" })).toMatchObject({ block: true, reason: expect.stringContaining("second registration") });
	expect(broken.tool_call({ toolName: "bash" })).toBeUndefined();
	const absent = setup(undefined);
	expect(absent.tool_call({ toolName: "subagent" })).toMatchObject({ block: true }); // not even before the session starts
	await absent.session_start({}, ctx);
	expect(absent.tool_call({ toolName: "subagent" })).toMatchObject({ block: true, reason: expect.stringContaining("pi install npm:pi-subagents") });
	expect(absent.tool_call({ toolName: "bash" })).toBeUndefined();
});

test("the registration also refuses runners that cannot load the gates", async () => {
	const seen: any[] = [];
	const h = setup(async () => (host: any) => (seen.push(host), { dispose() {} }));
	await h.session_start({}, ctx);
	expect(seen[0].requireForAllRunners).toBe(true);
});

const fakeSubagents = (version: string) => {
	const root = join(mkdtempSync(join(tmpdir(), "guard-pkg-")), "pi-subagents");
	mkdirSync(root);
	writeFileSync(join(root, "package.json"), JSON.stringify({ name: "pi-subagents", version, type: "module", exports: { "./required-child-extensions": "./api.js" } }));
	writeFileSync(join(root, "api.js"), "export const registerRequiredChildExtensions = () => ({ dispose() {} });\n");
	writeFileSync(join(root, "tool.js"), "");
	return join(root, "tool.js");
};

test("the API comes from the package whose launcher is loaded, and it must honor requireForAllRunners", async () => {
	for (const [version, blocked] of [["0.91.0", false], ["0.74.0", true]] as const) {
		const handlers: Record<string, any> = {};
		const tool = { name: "subagent", sourceInfo: { path: fakeSubagents(version) } };
		registerChildGuard({ on: (e: string, h: any) => (handlers[e] = h), getAllTools: () => [tool] } as any, undefined, mkdtempSync(join(tmpdir(), "guard-")));
		await handlers.session_start({}, ctx);
		expect(Boolean(handlers.tool_call({ toolName: "subagent" }))).toBe(blocked);
	}
});
