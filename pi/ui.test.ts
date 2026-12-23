import { afterAll, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { registerUi } from "./ui";

const repo = resolve(import.meta.dir, "..");
const temp = mkdtempSync(join(tmpdir(), "atlas-pi-ui-"));
const work = join(temp, "project"); // the board is never accepted at HOME itself
const saved = { ...process.env };
Object.assign(process.env, { HOME: join(temp, "home"), ATLAS_HOME: join(temp, "atlas-home"), ATLAS_GATES: "off" });
delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_WORKER_NAME;
delete process.env.ATLAS_PROJECT_ROOT;
mkdirSync(join(work, "docs"), { recursive: true });
const set = execFileSync("python3", [join(repo, "plugins/atlas/scripts/atlas_todo.py"), "set", JSON.stringify([{ content: "[implement] port the mods", status: "in_progress" }]), "--session", "s1", "--root", work], { env: { ...process.env }, encoding: "utf8" });
if (!existsSync(join(work, ".atlas/.run/todos.json"))) throw new Error(`board not seeded: ${set}`);

afterAll(() => {
	process.env = saved;
	rmSync(temp, { recursive: true, force: true });
});

function host(broken?: string) {
	const handlers: Record<string, ((e: any, c: any) => unknown)[]> = {};
	const commands: Record<string, any> = {};
	const tools: any[] = [];
	const boom = (name: string) => {
		if (broken === name) throw new Error("boom");
	};
	const pi = {
		on: (name: string, fn: any) => (handlers[name] ??= []).push(fn),
		registerCommand: (name: string, def: any) => (boom(name), (commands[name] = def)),
		registerTool: (def: any) => (boom(def.name), tools.push(def)),
	};
	const emit = async (name: string, ctx: any, event: any = {}) => {
		for (const fn of handlers[name] ?? []) await fn(event, ctx);
	};
	return { pi: pi as any, commands, tools, emit };
}

function context(mode: string) {
	const calls: [string, string, unknown][] = [];
	const notes: string[] = [];
	const ui = {
		setWidget: (key: string, value: unknown) => calls.push(["widget", key, value]),
		setStatus: (key: string, value: unknown) => calls.push(["status", key, value]),
		notify: (text: string) => notes.push(text),
		custom: async () => (calls.push(["custom", "", undefined]), undefined),
	};
	return { ctx: { mode, hasUI: mode === "tui" || mode === "rpc", cwd: work, ui, sessionManager: { getSessionId: () => "s1" } }, calls, notes };
}

const until = async (done: () => boolean) => {
	for (let i = 0; i < 100 && !done(); i++) await Bun.sleep(30);
};

test("registers the commands and the team tool", () => {
	const h = host();
	registerUi(h.pi);
	expect(Object.keys(h.commands).sort()).toEqual(["atlas-core", "atlas-tui"]);
	expect(h.tools.map((t) => t.name)).toEqual(["atlas_team"]);
});

test("in the TUI a session start draws the board and the status entry", async () => {
	const h = host();
	registerUi(h.pi);
	const { ctx, calls } = context("tui");
	await h.emit("session_start", ctx, { reason: "startup" });
	await h.emit("before_agent_start", ctx);
	const widget = calls.find((c) => c[0] === "widget" && c[1] === "atlas-todo")?.[2] as string[];
	// The truecolor shimmer puts colour codes between letters.
	expect(Bun.stripANSI(widget.join("\n"))).toContain("port the mods");
	expect(widget.length).toBeLessThanOrEqual(10); // Pi truncates longer widgets
	await until(() => calls.some((c) => c[0] === "status" && typeof c[2] === "string"));
	expect(calls.find((c) => c[0] === "status")?.[1]).toBe("atlas");
	await h.emit("session_shutdown", ctx);
});

test.each([30, 41, 80])("at %i columns every widget line fits", async (columns) => {
	const real = process.stdout.columns;
	process.stdout.columns = columns;
	try {
		const h = host();
		registerUi(h.pi);
		const { ctx, calls } = context("tui");
		await h.emit("session_start", ctx, { reason: "startup" });
		const widgets = calls.filter((c) => c[0] === "widget" && c[2]);
		expect(widgets.map((c) => c[1])).toContain("atlas-todo");
		const widest = Math.max(...widgets.flatMap((c) => (c[2] as string[]).map((l) => Bun.stringWidth(l))));
		expect(widest).toBeLessThanOrEqual(columns - 2);
		await h.emit("session_shutdown", ctx);
	} finally {
		process.stdout.columns = real;
	}
});

test.each(["print", "json", "rpc"])("%s mode stays silent", async (mode) => {
	const h = host();
	registerUi(h.pi);
	const { ctx, calls } = context(mode);
	for (const name of ["session_start", "before_agent_start", "tool_result", "agent_end", "session_shutdown"]) await h.emit(name, ctx);
	await h.commands["atlas-tui"].handler("", ctx);
	await Bun.sleep(50);
	expect(calls).toEqual([]);
});

test("ATLAS_STATUSLINE=off draws no status entry", async () => {
	process.env.ATLAS_STATUSLINE = "off";
	const h = host();
	registerUi(h.pi);
	delete process.env.ATLAS_STATUSLINE;
	const { ctx, calls } = context("tui");
	await h.emit("session_start", ctx);
	await Bun.sleep(300);
	expect(calls.filter((c) => c[0] === "status")).toEqual([]);
	await h.emit("session_shutdown", ctx);
});

test("one mod failing to register leaves the others", () => {
	const h = host("atlas-core");
	registerUi(h.pi);
	expect(Object.keys(h.commands)).toEqual(["atlas-tui"]);
	expect(h.tools).toHaveLength(1);
});

test("/atlas-core reports from the project", async () => {
	const h = host();
	registerUi(h.pi);
	const { ctx, notes } = context("tui");
	await h.commands["atlas-core"].handler("", ctx);
	expect(notes).toHaveLength(1);
	expect(notes[0]).not.toContain("/atlas-core:");
});

const IMPORTS = /^\s*(?:import|export)\s+(type\s+)?(?:[^"';]*?from\s+)?["']([^"']+)["']|import\(["']([^"']+)["']\)/gm;
const RUNTIME_ONLY_ELSEWHERE: [RegExp, string][] = [
	[/\bBun\.[a-zA-Z]+\(/, "Bun."],
	[/import\.meta\.(dir|path)\b/, "import.meta.dir is Bun only"],
];

const specifiers = (source: string) => [...source.matchAll(IMPORTS)].filter((m) => !m[1]).map((m) => (m[2] ?? m[3])!);

function localFile(from: string, spec: string) {
	const base = resolve(dirname(from), spec);
	return [base, `${base}.ts`, `${base}.tsx`, join(base, "index.ts")].find((p) => /\.tsx?$/.test(p) && existsSync(p));
}

const sourceOf = (file: string) => readFileSync(file, "utf8").replace(/\/\*[\s\S]*?\*\/|(^|\s)\/\/.*$/gm, "$1");

/** Records an import Node cannot load, and queues a local one. */
function visit(file: string, spec: string, seen: Set<string>, bad: string[]) {
	if (/^(bun(:|$)|@oh-my-pi\/)/.test(spec)) bad.push(`${file}: ${spec}`);
	if (!spec.startsWith(".")) return;
	const next = localFile(file, spec);
	if (next) seen.add(next);
}

/** What keeps `file` from loading on Node, adding the local files it imports to `seen`. */
function problems(file: string, seen: Set<string>): string[] {
	const source = sourceOf(file);
	const bad = RUNTIME_ONLY_ELSEWHERE.filter(([pattern]) => pattern.test(source)).map(([, why]) => `${file}: ${why}`);
	for (const spec of specifiers(source)) visit(file, spec, seen, bad);
	return bad;
}

test("nothing Pi loads needs Bun or omp at runtime", () => {
	const seen = new Set([join(repo, "pi/index.ts")]);
	const bad: string[] = [];
	// a Set iterates over what is added during the loop, so this walks the whole graph
	for (const file of seen) bad.push(...problems(file, seen));
	expect([...seen].some((f) => f.endsWith("omp/channel-view.ts"))).toBe(true);
	expect(bad).toEqual([]);
});

test("the status entry shows the gate phase and, on a subscription, the used limits", async () => {
	mkdirSync(join(work, ".atlas/.run/phase"), { recursive: true });
	writeFileSync(join(work, ".atlas/.run/phase/s1.json"), JSON.stringify({ phase: "theory" }));
	const h = host();
	registerUi(h.pi);
	const { ctx, calls } = context("tui");
	const last = () => String(calls.findLast((c) => c[0] === "status")?.[2]);
	await h.emit("before_agent_start", ctx);
	await h.emit("after_provider_response", ctx, { headers: { "anthropic-ratelimit-unified-5h-utilization": "0.42", "anthropic-ratelimit-unified-7d-utilization": "0.071" } });
	await h.emit("tool_result", ctx);
	expect(last()).toMatch(/^theory \| run 0:00, 1 tools \| 5h 42% 7d 7%/);
	await h.emit("after_provider_response", ctx, { headers: {} }); // a reply without the headers keeps the last reading
	await h.emit("tool_result", ctx);
	expect(last()).toContain("5h 42%");
	await h.emit("model_select", ctx);
	await h.emit("tool_result", ctx);
	expect(last()).not.toContain("5h");
	await h.emit("session_shutdown", ctx);
});
