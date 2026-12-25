// The default loop on omp, driven through the REAL dispatch_tripwire.py and the real bridge (pi/loop-mode.test.ts runs the
// same steps on Pi, hooks/test_loop_mode.py on Claude Code): the lead edits and runs what it needs, a folded role needs a
// reason, the verifier does not, and a big context is mentioned once.
import { afterAll, beforeAll, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { registerHookBridge } from "./hook-bridge";
import { register } from "./index";
import { teamMode } from "./knobs";
import { resolve } from "./resolve";
import { useCleanEnv } from "./test-team-mode";

type Handler = (event: Record<string, unknown>, ctx: Record<string, unknown>) => unknown;
type Verdict = { blocked: boolean; text: string };
const SPEC = (scope: string) =>
	`GOAL: g\nDELIVERABLE: d\nSUCCESS CRITERIA: s\nOUT OF SCOPE: o\nSTOP CONDITIONS: c\nREPORT: r\nSCOPE: ${scope}\nTOOLS: first load them with ToolSearch, then use lean-ctx for code navigation.\n`;
const TIMEOUT = 60_000; // ~30 real python hooks per test

let dir: string;
let root: string;
const cwd = process.cwd();
useCleanEnv(["ATLAS_MODE", "ATLAS_DB", "ATLAS_HOOKSTATE_DIR", "ATLAS_HARNESS", "ATLAS_GATES", "ATLAS_LOOP_CONTEXT_AT", "HOME"]);

beforeAll(() => {
	dir = mkdtempSync(join(tmpdir(), "omp-loop-"));
	// not under the temp dir: the tripwire exempts temp paths from its edit rules
	let scratch = join(import.meta.dir, "..", "..", "..", ".scratch");
	if ([tmpdir(), "/tmp", "/private/tmp"].some(r => scratch.startsWith(`${r}/`)) || scratch.includes("/.atlas/")) scratch = join(homedir(), ".atlas-test-scratch");
	mkdirSync(scratch, { recursive: true });
	root = mkdtempSync(join(scratch, "omp-loop-"));
	for (const d of [".git", "docs", "src"]) mkdirSync(join(root, d));
	writeFileSync(join(root, "docs", "CHANGELOG.md"), "x\n");
	Object.assign(process.env, { ATLAS_DB: join(dir, "atlas.db"), ATLAS_HOOKSTATE_DIR: join(dir, "hookstate"), ATLAS_HARNESS: "omp", ATLAS_GATES: "always", HOME: dir });
	process.chdir(root);
});
afterAll(() => {
	process.chdir(cwd);
	rmSync(root, { recursive: true, force: true });
	rmSync(dir, { recursive: true, force: true });
});

function lead(session: string, tokens?: number) {
	const runstate = join(import.meta.dir, "..", "scripts", "omp_runstate.py");
	for (const argv of [["begin"], ["arm", "--agent-type", "atlas:implementer"]]) Bun.spawnSync(["python3", runstate, ...argv, "--session-id", session, "--cwd", root], { env: process.env });
	const handlers: Record<string, Handler[]> = {};
	registerHookBridge({ on: (ev: string, fn: Handler) => void (handlers[ev] ??= []).push(fn) } as unknown as ExtensionAPI);
	const ctx = { cwd: root, agent: { kind: "main" }, sessionManager: { getSessionId: () => session }, getContextUsage: () => ({ tokens }) };
	return async (toolName: string, input: Record<string, unknown>): Promise<Verdict> => {
		let text = "";
		for (const h of handlers.tool_call ?? []) {
			const r = (await h({ toolCallId: `c${Math.random()}`, toolName, input }, ctx)) as Record<string, unknown> | undefined;
			if (r?.block) return { blocked: true, text: String(r.reason) };
			if (typeof r?.additionalContext === "string") text += r.additionalContext;
		}
		for (const h of handlers.tool_result ?? []) {
			const r = await h({ toolCallId: "r", toolName, input, content: [{ type: "text", text: "ok" }], isError: false, details: {} }, ctx);
			text += JSON.stringify(r ?? "");
		}
		return { blocked: false, text };
	};
}
const task = (agent: string, why = "") => ({ tasks: [{ name: `W${agent.replace(/\W/g, "")}`, agent, task: SPEC(agent === "explorer" ? "audit/low" : "fix/medium") + why }] });

test("an armed lead edits code and runs commands with no limit", async () => {
	const call = lead("omp-loop-inline");
	const verdicts: Verdict[] = [];
	for (let i = 0; i < 9; i++) verdicts.push(await call("bash", { command: `touch src/f${i}.txt` }));
	for (let i = 0; i < 3; i++) verdicts.push(await call("write", { path: `src/m${i}.py`, content: "x = 1\n" }));
	expect(verdicts.filter(v => v.blocked)).toEqual([]);
}, TIMEOUT);

test("a folded role needs a WHY line; with one, or for the verifier, the task goes through", async () => {
	const call = lead("omp-loop-dispatch");
	const bare = await call("task", task("implementer"));
	expect(bare.blocked).toBe(true);
	expect(bare.text).toContain("LOOP - do this work yourself");
	expect(bare.text).toContain("procedures/implementer.md");
	expect((await call("task", task("explorer", "WHY: context - 40 logs, one answer\n"))).blocked).toBe(false);
	expect((await call("task", task("verifier"))).blocked).toBe(false);
}, TIMEOUT);

test("a large context is mentioned once, from omp's own figure", async () => {
	const call = lead("omp-loop-context", 150_000);
	const texts = [await call("bash", { command: "ls src" }), await call("bash", { command: "ls docs" })].map(v => v.text);
	expect(texts.filter(t => t.includes("WHY: context")).length).toBe(1);
	expect(texts[0]).toContain("150");
}, TIMEOUT);

test("the native delegation Stop gate is silent in the loop and back under ATLAS_MODE=team", () => {
	const stop = (mode?: string) => {
		if (mode) process.env.ATLAS_MODE = mode;
		else delete process.env.ATLAS_MODE;
		const handlers: Record<string, Handler> = {};
		register({ on: (name: string, h: Handler) => { handlers[name] = h; } } as unknown as Pick<ExtensionAPI, "on">, { activeTools: () => ["read", "write", "edit", "bash", "task"], spawnBoardMirror: () => { } });
		const ctx = { cwd: root, agent: { kind: "main" } };
		handlers.session_start({}, ctx);
		handlers.tool_call({ toolName: "write", input: { path: "src/main.ts" } }, ctx);
		return handlers.session_stop({}, ctx) as { decision?: string } | undefined;
	};
	expect(stop()?.decision).toBeUndefined();
	expect(stop("team")?.decision).toBe("block");
	expect(teamMode()).toBe(true);
	delete process.env.ATLAS_MODE;
	expect(teamMode()).toBe(false);
});

test("resolve says what the loop does itself and what it calls after; team mode leaves it out", () => {
	expect(resolve("fix", "medium")).toMatchObject({ loop: { self: ["explorer", "implementer"], after: ["verifier"] } });
	process.env.ATLAS_MODE = "team";
	expect(resolve("fix", "medium")).not.toHaveProperty("loop");
	delete process.env.ATLAS_MODE;
});
