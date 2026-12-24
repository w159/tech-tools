// Run: bun test ./pi/   (a fake package: what it does to a conversation is measured by tools/atlas-lab/scripts/atlas_pi_rig.py)
import { afterEach, beforeEach, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const RUNNING = Symbol.for("atlas.billion-context");
const saved = { ...process.env };

// context.ts notes at load which of these the owner set, so a session running under billion-context must not leak in.
for (const name of Object.keys(process.env)) if (/^(ATLAS_BILLION|BILLION|BILI|ACP_)/.test(name)) delete process.env[name];
// The query gives a fresh copy even when an earlier test file already loaded the module.
const { registerContext, workerEnv }: typeof import("./context.ts") = await import("./context.ts?clean" as string);
for (const [name, value] of Object.entries(saved)) process.env[name] = value;
let home: string;
let events: string[];
let handlers: Record<string, ((e: any, c: any) => unknown)[]>;

const pi: any = { on: (name: string, fn: any) => (handlers[name] ??= []).push(fn), registerTool() {} };
const load = async () => ({
	default: (host: any) => {
		events.push("loaded");
		process.env.BILLION_CONTEXT_PROXY = "inline";
		host.on("session_start", (e: any) => events.push(`start ${e.reason}`));
		host.on("turn_end", () => events.push("turn"));
	},
});
const emit = async (name: string, tokens: number | null, contextWindow = 200_000) => {
	for (const fn of [...(handlers[name] ?? [])]) await fn({}, { getContextUsage: () => ({ tokens, contextWindow }) });
};

beforeEach(() => {
	home = mkdtempSync(join(tmpdir(), "pi-context-"));
	for (const name of Object.keys(process.env)) if (/^(ATLAS_BILLION|BILLION|BILI|ACP_)/.test(name)) delete process.env[name];
	Object.assign(process.env, { HOME: home, ATLAS_HOME: join(home, "atlas"), PI_CODING_AGENT_DIR: join(home, "agent"), XDG_CONFIG_HOME: join(home, "config") });
	delete (globalThis as any)[RUNNING];
	events = [];
	handlers = {};
});
afterEach(() => {
	delete (globalThis as any)[RUNNING];
	for (const name of Object.keys(process.env)) if (!(name in saved)) delete process.env[name];
	Object.assign(process.env, saved);
	rmSync(home, { recursive: true, force: true });
});

test("it joins once the session is big, and is told about the start it missed", async () => {
	registerContext(pi, load);
	await emit("session_start", null);
	await emit("turn_end", 49_999);
	expect(events).toEqual([]);
	await emit("turn_end", 50_000);
	expect(events).toEqual(["loaded", "start startup"]);
	await emit("turn_end", 60_000);
	expect(events.filter((e) => e === "loaded").length).toBe(1);
});

test("a small window joins before Pi compacts by itself", async () => {
	registerContext(pi, load);
	await emit("turn_end", 13_200, 33_000);
	expect(events[0]).toBe("loaded");
});

test("on, off, and the owner's own install", async () => {
	process.env.ATLAS_BILLION_CONTEXT = "on";
	registerContext(pi, load);
	await emit("session_start", 0);
	expect(events[0]).toBe("loaded");

	delete (globalThis as any)[RUNNING];
	delete process.env.BILLION_CONTEXT_PROXY;
	for (const setup of [
		() => (process.env.ATLAS_BILLION_CONTEXT = "off"),
		() => {
			delete process.env.ATLAS_BILLION_CONTEXT;
			mkdirSync(join(home, "agent"), { recursive: true });
			writeFileSync(join(home, "agent", "settings.json"), JSON.stringify({ packages: ["npm:billion-context"] }));
		},
	]) {
		setup();
		handlers = {};
		registerContext(pi, load);
		expect(handlers).toEqual({});
	}
});

test("its self-update and its limits on bash and waiting are off, the owner's own value stays", async () => {
	process.env.BILI_GUARDRAIL_MAX_OUTPUT_BYTES = "9000";
	registerContext(pi, load);
	await emit("turn_end", 50_000);
	const { ACP_AUTO_UPDATE, BILI_ADVISORY_CHECK, BILI_GUARDRAIL_BASH_TIMEOUT, BILI_GUARDRAIL_REPETITION, BILI_GUARDRAIL_MAX_OUTPUT_BYTES } = process.env;
	expect([ACP_AUTO_UPDATE, BILI_ADVISORY_CHECK, BILI_GUARDRAIL_BASH_TIMEOUT, BILI_GUARDRAIL_REPETITION, BILI_GUARDRAIL_MAX_OUTPUT_BYTES]).toEqual(["0", "0", "0", "0", "9000"]);
	expect(process.env.BILI_CONFIG_FILE).toEndWith("billion-context.json");
});

test("a worker decides for itself: the lead's marks do not reach it", async () => {
	registerContext(pi, load);
	await emit("turn_end", 50_000);
	expect(process.env.BILLION_CONTEXT_PROXY).toBe("inline");
	expect(Object.keys(workerEnv()).filter((name) => /^(BILLION|BILI_|ACP_)/.test(name))).toEqual([]);
});

test("after /reload or /new in the same process it is there from the start", async () => {
	registerContext(pi, load);
	await emit("turn_end", 50_000);
	handlers = {};
	registerContext(pi, load);
	await emit("session_start", 0);
	expect(events.filter((e) => e === "loaded").length).toBe(2);
});

test("a package that is missing or broken leaves the session alone", async () => {
	registerContext(pi, async () => {
		throw new Error("Cannot find module 'billion-context'");
	});
	await emit("turn_end", 50_000);
	expect(events).toEqual([]);
});
