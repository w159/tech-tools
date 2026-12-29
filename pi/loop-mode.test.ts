// The default loop on Pi, driven through the REAL Atlas hooks (plugins/atlas/omp/loop-mode.test.ts runs the same steps on
// omp, plugins/atlas/hooks/test_loop_mode.py on Claude Code). No Pi install needed: a fake ExtensionAPI and no model.
import { afterAll, beforeAll, expect, mock, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { useCleanEnv } from "../plugins/atlas/omp/test-team-mode.ts";
import { registerHooks } from "./hooks.ts";
import { usePi } from "./installed-pi.ts";

await usePi(mock);

const SPEC = (scope: string) =>
	`GOAL: g\nDELIVERABLE: d\nSUCCESS CRITERIA: s\nOUT OF SCOPE: o\nSTOP CONDITIONS: c\nREPORT: r\nSCOPE: ${scope}\nTOOLS: first load them with ToolSearch, then use lean-ctx for code navigation.\n`;
const TIMEOUT = 60_000;
let dir: string;
let root: string;
useCleanEnv(["ATLAS_MODE", "ATLAS_HOME", "ATLAS_DB", "ATLAS_HOOKSTATE_DIR", "ATLAS_GATES", "ATLAS_DASHBOARD", "ATLAS_UPDATE_CHECK", "ATLAS_ANALYTICS", "ATLAS_CONTRACT_GATE_DIR", "ATLAS_LEAD_SESSION", "ATLAS_PI_WORKER", "ATLAS_TRIPWIRE_HARD"]);

beforeAll(() => {
	dir = mkdtempSync(join(tmpdir(), "pi-loop-"));
	mkdirSync(join(import.meta.dir, "..", ".scratch"), { recursive: true });
	root = mkdtempSync(join(import.meta.dir, "..", ".scratch", "pi-loop-")); // not under the temp dir, whose files are exempt
	for (const d of ["docs", "src"]) mkdirSync(join(root, d));
	writeFileSync(join(root, "docs", "CHANGELOG.md"), "x\n");
	Bun.spawnSync(["git", "init", "-q", root]);
	Object.assign(process.env, {
		ATLAS_HOME: join(dir, "home"), ATLAS_DB: join(dir, "atlas.db"), ATLAS_HOOKSTATE_DIR: join(dir, "hookstate"), ATLAS_GATES: "always",
		ATLAS_DASHBOARD: "off", ATLAS_UPDATE_CHECK: "off", ATLAS_ANALYTICS: "off", ATLAS_CONTRACT_GATE_DIR: join(dir, "markers"),
	});
});
afterAll(() => {
	rmSync(root, { recursive: true, force: true });
	rmSync(dir, { recursive: true, force: true });
});

async function lead(session: string, tokens = 1000) {
	const handlers: Record<string, (event: any, ctx: any) => any> = {};
	registerHooks({ on: (e: string, h: any) => (handlers[e] = h), appendEntry: () => {} } as any);
	const branch = [{ type: "message", id: "m1", parentId: null, timestamp: new Date().toISOString(), message: { role: "assistant", model: "m", content: [{ type: "text", text: "ok" }], usage: { input: tokens, output: 1, cacheRead: 0, cacheWrite: 0 } } }];
	const ctx = { cwd: root, hasUI: false, sessionManager: { getSessionId: () => session, getSessionFile: () => join(dir, `${session}.jsonl`), getBranch: () => branch }, ui: { notify: () => {} } };
	await handlers.session_start!({ reason: "startup" }, ctx); // opens the run row the gates go by
	return async (toolName: string, input: Record<string, unknown>) => {
		const toolCallId = `c${Math.random()}`;
		const verdict = await handlers.tool_call!({ toolName, toolCallId, input }, ctx);
		if (verdict?.block) return { blocked: true, text: String(verdict.reason) };
		const result = await handlers.tool_result!({ toolName, toolCallId, input, content: [{ type: "text", text: "ok" }], isError: false }, ctx);
		return { blocked: false, text: JSON.stringify(result ?? "") };
	};
}
const agent = (name: string, why = "") => ({ agent: `atlas:${name}`, name: `w-${name}`, task: SPEC(name === "explorer" ? "audit/low" : "fix/medium") + why });

test("the lead edits code and runs commands with no limit", async () => {
	const call = await lead("pi-loop-inline");
	const verdicts = [];
	for (let i = 0; i < 8; i++) verdicts.push(await call("bash", { command: `touch src/f${i}.txt` }));
	for (let i = 0; i < 2; i++) verdicts.push(await call("write", { path: `src/m${i}.py`, content: "x = 1\n" }));
	expect(verdicts.filter((v) => v.blocked && !v.text.includes("PHASE"))).toEqual([]);
}, TIMEOUT);

test("a folded role needs a WHY line; with one, or for the verifier, the agent runs", async () => {
	const call = await lead("pi-loop-dispatch");
	const bare = await call("atlas_agent", agent("implementer"));
	expect(bare.blocked).toBe(true);
	expect(bare.text).toContain("LOOP - do this work yourself");
	expect(bare.text).toContain("procedures/implementer.md");
	expect((await call("atlas_agent", agent("explorer", "WHY: context - 40 logs, one answer\n"))).blocked).toBe(false);
	expect((await call("atlas_agent", agent("verifier"))).blocked).toBe(false);
}, TIMEOUT);

test("a large context is mentioned once, from the usage in Pi's own session", async () => {
	process.env.ATLAS_TRIPWIRE_HARD = "off"; // with lean-ctx installed here, `ls` would be refused before it counts
	const call = await lead("pi-loop-context", 150_000);
	await call("atlas_agent", agent("verifier")); // an Atlas run: other sessions get no notes
	const texts = [(await call("bash", { command: "ls src" })).text, (await call("bash", { command: "ls docs" })).text];
	expect(texts.filter((t) => t.includes("WHY: context")).length).toBe(1);
}, TIMEOUT);
