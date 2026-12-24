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

test("no launch when the gates cannot be put into the children, and nothing blocked without the package", async () => {
	const broken = setup(async () => () => { throw new Error("second registration"); });
	await broken.session_start({}, ctx);
	expect(broken.tool_call({ toolName: "subagent_workflow" })).toMatchObject({ block: true, reason: expect.stringContaining("second registration") });
	expect(broken.tool_call({ toolName: "bash" })).toBeUndefined();
	const absent = setup(undefined);
	await absent.session_start({}, ctx);
	expect(absent.tool_call({ toolName: "subagent" })).toBeUndefined();
});
