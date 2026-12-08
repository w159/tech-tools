import { expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync, utimesSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import * as nodePath from "node:path";

import { loadAgentDisallowed } from "./agent-guard";
import { reviseForChannel, MEMBER_TODO_BUDGET_MS } from "./channels";
import { loadNativeTools } from "./contracts";
import { snapshotDirty } from "./delegation";
import { atlasKnob } from "./knobs";
import { registerShellRoute } from "./shell-route";
import { loadToolNames } from "./style";
import { runCaptureSync } from "./proc";

const tmp = () => mkdtempSync(nodePath.join(tmpdir(), "atlas-perf-"));

test("A-091 loadAgentDisallowed does not cache a load failure", () => {
	const dir = tmp();
	try {
		expect(loadAgentDisallowed("late-agent", dir)).toBeUndefined();
		writeFileSync(nodePath.join(dir, "late-agent.md"), "---\ndisallowedTools: [Write]\n---\n");
		expect(loadAgentDisallowed("late-agent", dir)).toEqual(["Write"]);
	} finally {
		rmSync(dir, { recursive: true, force: true });
	}
});

test("A-091 loadNativeTools does not cache a load failure", () => {
	const dir = tmp();
	const file = nodePath.join(dir, "native-tools.json");
	try {
		expect(loadNativeTools(file)).toBeUndefined();
		const real = nodePath.resolve(import.meta.dir, "..", "contracts", "native-tools.json");
		writeFileSync(file, require("node:fs").readFileSync(real, "utf8"));
		expect(loadNativeTools(file)).toBeDefined();
	} finally {
		rmSync(dir, { recursive: true, force: true });
	}
});

test("A-092 atlasKnob re-reads settings.json only when its mtime changes", () => {
	const home = tmp();
	const file = nodePath.join(home, "settings.json");
	const env = { ATLAS_HOME: home };
	try {
		writeFileSync(file, JSON.stringify({ env: { ATLAS_PERF_KNOB: "one" } }));
		utimesSync(file, 1000, 1000);
		expect(atlasKnob("ATLAS_PERF_KNOB", env)).toBe("one");
		// same mtime, different bytes: the cached parse is served
		writeFileSync(file, JSON.stringify({ env: { ATLAS_PERF_KNOB: "two" } }));
		utimesSync(file, 1000, 1000);
		expect(atlasKnob("ATLAS_PERF_KNOB", env)).toBe("one");
		utimesSync(file, 2000, 2000);
		expect(atlasKnob("ATLAS_PERF_KNOB", env)).toBe("two");
		rmSync(file);
		expect(atlasKnob("ATLAS_PERF_KNOB", env)).toBeUndefined();
	} finally {
		rmSync(home, { recursive: true, force: true });
	}
});

test("A-092 loadToolNames caches by mtime and never caches a failure", () => {
	const dir = tmp();
	const file = nodePath.join(dir, "tool-names.json");
	const doc = (prefix: string) => JSON.stringify({ claudeToOmp: {}, mcp: { prefix, separator: "_" } });
	try {
		expect(loadToolNames(file)).toBeUndefined();
		writeFileSync(file, doc("a"));
		utimesSync(file, 1000, 1000);
		expect(loadToolNames(file)?.mcp.prefix).toBe("a");
		writeFileSync(file, doc("b"));
		utimesSync(file, 1000, 1000);
		expect(loadToolNames(file)?.mcp.prefix).toBe("a");
		utimesSync(file, 2000, 2000);
		expect(loadToolNames(file)?.mcp.prefix).toBe("b");
	} finally {
		rmSync(dir, { recursive: true, force: true });
	}
});

test("A-093 reviseForChannel stops spawning per-member adds past the time budget", () => {
	const dir = tmp();
	const script = nodePath.join(dir, "atlas_todo.py");
	writeFileSync(script, "");
	let t = 0;
	const calls: string[] = [];
	const run = (argv: string[]) => {
		calls.push(argv[2]);
		if (argv[2] === "channel-open") return JSON.stringify({ channel: { name: "c" }, briefs: { a: "CHANNEL: c", b: "CHANNEL: c" } });
		t += MEMBER_TODO_BUDGET_MS + 1; // the first add eats the whole budget
		return JSON.stringify({ item: { id: "x" } });
	};
	try {
		const input = { tasks: [{ name: "a", agent: "implementer", task: "GOAL: a" }, { name: "b", agent: "implementer", task: "GOAL: b" }] };
		const revised = reviseForChannel(input, { cwd: dir, script, run, env: {}, now: () => t });
		expect(calls.filter(c => c === "add").length).toBe(1);
		expect(JSON.stringify(revised)).toContain("BOARD ITEM: x");
	} finally {
		rmSync(dir, { recursive: true, force: true });
	}
});

test("A-093 snapshotDirty hashes dirty files in one hash-object call and matches content changes", () => {
	const root = tmp();
	const git = (...a: string[]) => runCaptureSync(["git", ...a], { cwd: root });
	try {
		git("init", "-q");
		mkdirSync(nodePath.join(root, "src"));
		writeFileSync(nodePath.join(root, "src", "a.ts"), "one");
		writeFileSync(nodePath.join(root, "src", "b.ts"), "two");
		const before = snapshotDirty(root) ?? {};
		expect(Object.keys(before).sort()).toEqual(["src/a.ts", "src/b.ts"]);
		writeFileSync(nodePath.join(root, "src", "a.ts"), "changed");
		const after = snapshotDirty(root) ?? {};
		expect(after["src/a.ts"]).not.toBe(before["src/a.ts"]);
		expect(after["src/b.ts"]).toBe(before["src/b.ts"]);
	} finally {
		rmSync(root, { recursive: true, force: true });
	}
});

test("A-094 shell route leaves mcp__ names unwrapped and still wraps ordinary commands", () => {
	const handlers: ((e: unknown) => unknown)[] = [];
	registerShellRoute({ on: (_n: string, h: never) => void handlers.push(h) } as never, {
		leanCtxBin: () => "/bin/lean-ctx",
		activeTools: () => ["ctx_shell"],
		env: {},
	});
	const call = (command: string) => handlers[0]({ toolName: "bash", input: { command } });
	expect(call("mcp__lean-ctx__ctx_read path=x")).toBeUndefined();
	expect(call("ls -la")).toEqual({ input: { command: "/bin/lean-ctx -c 'ls -la'" } });
});
