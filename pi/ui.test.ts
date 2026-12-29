import { afterAll, expect, mock, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { piPackage, piTui } from "./installed-pi.ts";
import { registerUi } from "./ui";

// Pi provides these packages to extensions at run time; under bun they come from the installed Pi.
const tui = piTui();
const agent = join(piPackage(), "dist/index.js");
const realTui = await import(tui);
mock.module("@earendil-works/pi-tui", () => ({ ...realTui }));

const repo = resolve(import.meta.dir, "..");
const temp = mkdtempSync(join(tmpdir(), "atlas-pi-ui-"));
const work = join(temp, "project"); // the board is never accepted at HOME itself
const saved = { ...process.env };
Object.assign(process.env, { HOME: join(temp, "home"), PI_CODING_AGENT_DIR: join(temp, "agent"), ATLAS_HOME: join(temp, "atlas-home"), ATLAS_GATES: "off" });
delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_WORKER_NAME;
delete process.env.ATLAS_PROJECT_ROOT;
mkdirSync(join(work, "docs"), { recursive: true });
mkdirSync(join(temp, "agent"));
const set = execFileSync("python3", [join(repo, "plugins/atlas/scripts/atlas_todo.py"), "set", JSON.stringify([{ content: "[implement] port the mods", status: "in_progress" }]), "--session", "s1", "--root", work], { env: { ...process.env }, encoding: "utf8" });
if (!existsSync(join(work, ".atlas/.run/todos.json"))) throw new Error(`board not seeded: ${set}`);

afterAll(() => {
	process.env = saved;
	rmSync(temp, { recursive: true, force: true });
});

function host(broken?: string) {
	const handlers: Record<string, ((e: any, c: any) => unknown)[]> = {};
	const commands: Record<string, any> = {};
	const shortcuts: any[] = [];
	const tools: any[] = [];
	const boom = (name: string) => {
		if (broken === name) throw new Error("boom");
	};
	const known: Record<string, unknown> = {
		getCommands: () => [],
		on: (name: string, fn: any) => (handlers[name] ??= []).push(fn),
		registerCommand: (name: string, def: any) => (boom(name), (commands[name] = def)),
		registerShortcut: (_key: string, def: any) => shortcuts.push(def),
		registerTool: (def: any) => (boom(def.name), tools.push(def)),
	};
	// Whatever else a module registers or asks for is accepted and ignored.
	const pi = new Proxy(known, { get: (t, p: string) => t[p] ?? (() => undefined) });
	const emit = async (name: string, ctx: any, event: any = {}) => {
		for (const fn of handlers[name] ?? []) await fn(event, ctx);
	};
	return { pi: pi as any, handlers, commands, shortcuts, tools, emit };
}

function context(mode: string) {
	const calls: [string, string, unknown][] = [];
	const notes: string[] = [];
	const known: Record<string, unknown> = {
		setWidget: (key: string, value: unknown) => calls.push(["widget", key, value]),
		setStatus: (key: string, value: unknown) => calls.push(["status", key, value]),
		notify: (text: string) => notes.push(text),
		custom: async () => (calls.push(["custom", "", undefined]), undefined),
	};
	// Any other ui method counts as drawing too.
	const ui = new Proxy(known, { get: (t, p: string) => t[p] ?? (() => void calls.push([p, "", undefined])) });
	return { ctx: { mode, hasUI: mode === "tui" || mode === "rpc", cwd: work, ui, sessionManager: { getSessionId: () => "s1" } }, calls, notes };
}

const until = async (done: () => boolean) => {
	for (let i = 0; i < 100 && !done(); i++) await Bun.sleep(30);
};

const NODE = Symbol.for("@earendil-works/pi-tui/layout-node");
/** A full-screen Pi of this size, for the widget that places the side panel. */
const screenOf = (columns: number, rows = 40) => {
	const screen: any = { requestRender() {}, terminal: { columns, rows }, layoutRoot: { render: () => [], [NODE]: () => ({ entries: [] }) }, setLayoutRoot: (root: any) => (screen.layoutRoot = root) };
	return screen;
};
/** The side panel's lines at `columns`; the line above the prompt in a window too narrow for it. */
const panelOf = (calls: [string, string, unknown][], columns: number, rows?: number): string[] => {
	const factory = calls.findLast((c) => c[0] === "widget" && c[1] === "atlas")?.[2] as any;
	if (!factory) return [];
	const screen = screenOf(columns, rows);
	const line = factory(screen, {});
	const beside = screen.layoutRoot[NODE]().entries[0]?.component;
	return beside ? beside.render(columns) : line.render(columns);
};

test("registers the commands and the team tool", async () => {
	const h = host();
	await registerUi(h.pi);
	expect(Object.keys(h.commands)).toEqual(expect.arrayContaining(["atlas-core", "atlas-tui"]));
	expect(h.tools.map((t) => t.name)).toEqual(["atlas_team"]);
});

test("in the TUI a session start draws the board and the status entry", async () => {
	const h = host();
	await registerUi(h.pi);
	const { ctx, calls } = context("tui");
	await h.emit("session_start", ctx, { reason: "startup" });
	await h.emit("before_agent_start", ctx);
	const panel = () => Bun.stripANSI(panelOf(calls, 150).join("\n"));
	await until(() => /port the mods/i.test(panel())); // the plan comes from the board, read in the background
	expect(panel()).toMatch(/Plan +0 of 1/);
	await until(() => calls.some((c) => c[0] === "status" && typeof c[2] === "string"));
	expect(calls.find((c) => c[0] === "status")?.[1]).toBe("atlas");
	await h.emit("session_shutdown", ctx);
});

test.each([30, 41, 80])("at %i columns every widget line fits", async (columns) => {
	const real = process.stdout.columns;
	process.stdout.columns = columns;
	try {
		const h = host();
		await registerUi(h.pi);
		const { ctx, calls } = context("tui");
		await h.emit("session_start", ctx, { reason: "startup" });
		await until(() => calls.some((c) => c[1] === "atlas" && !!c[2]));
		const widgets = calls.filter((c) => c[0] === "widget" && c[2]);
		expect(widgets.map((c) => c[1])).toContain("atlas");
		// A component factory (the move bar) is drawn at the same width, as Pi would.
		const theme = { fg: (_: string, t: string) => t, bg: (_: string, t: string) => t, bold: (t: string) => t };
		const drawn = (w: unknown) => (typeof w === "function" ? (w(screenOf(columns), theme).render(columns) as string[]) : (w as string[]));
		const widest = Math.max(...widgets.flatMap((c) => drawn(c[2]).map((l) => Bun.stringWidth(l))));
		expect(widest).toBeLessThanOrEqual(columns);
		await h.emit("session_shutdown", ctx);
	} finally {
		process.stdout.columns = real;
	}
});

async function emitEveryEvent(h: ReturnType<typeof host>, ctx: ReturnType<typeof context>["ctx"]) {
	for (const name of Object.keys(h.handlers)) await h.emit(name, ctx, { toolName: "bash", toolCallId: "c1", input: {}, args: {}, content: [], messages: [], message: { role: "assistant", content: [] } });
}

async function runCommands(h: ReturnType<typeof host>, ctx: ReturnType<typeof context>["ctx"]) {
	for (const [name, command] of Object.entries(h.commands)) if (name !== "atlas-core") await command.handler("", ctx);
}

test.each(["print", "json", "rpc"])("%s mode stays silent", async (mode) => {
	const h = host();
	await registerUi(h.pi);
	const { ctx, calls } = context(mode);
	await emitEveryEvent(h, ctx);
	await runCommands(h, ctx);
	for (const shortcut of h.shortcuts) await shortcut.handler(ctx);
	await Bun.sleep(50);
	expect(calls).toEqual([]);
});

test("a worker registers no UI at all", async () => {
	process.env.ATLAS_PI_WORKER = "1";
	const h = host();
	try {
		await registerUi(h.pi);
	} finally {
		delete process.env.ATLAS_PI_WORKER;
	}
	expect([Object.keys(h.handlers), Object.keys(h.commands), h.tools]).toEqual([[], [], []]);
});

// A subprocess, so that the broken modules do not stay broken for the other test files.
function loadAdapter(broken: string) {
	const repoDir = join(temp, "repo");
	execFileSync("git", ["init", "-q", "-b", "main", repoDir]); // the git guard refuses a commit on main
	const script = join(temp, "load.ts");
	writeFileSync(
		script,
		`
const broken = ${JSON.stringify(broken)};
for (const [name, path] of ${JSON.stringify([["@earendil-works/pi-tui", tui], ["@earendil-works/pi-coding-agent", agent]])}) {
	const exports = await import(path);
	Bun.plugin({ name, setup: (b) => b.module(name, () => ({ exports: { ...exports }, loader: "object" })) });
}
if (broken) Bun.plugin({ name: "broken", setup: (b) => b.onLoad({ filter: new RegExp(broken) }, () => ({ contents: 'throw new Error("boom")', loader: "ts" })) });
const handlers = {}, errors = [];
console.error = (...a) => errors.push(a.join(" "));
const known = { on: (n, f) => (handlers[n] ??= []).push(f), getActiveTools: () => [], getAllTools: () => [], getCommands: () => [], events: { on() {}, emit() {} } };
const pi = new Proxy(known, { get: (t, p) => t[p] ?? (() => undefined) });
await (await import(${JSON.stringify(join(repo, "pi/index.ts"))})).default(pi);
const ui = new Proxy({}, { get: () => () => undefined });
const ctx = { mode: "print", hasUI: false, cwd: ${JSON.stringify(repoDir)}, ui, sessionManager: { getSessionId: () => "s1", getBranch: () => [], getEntries: () => [], getSessionFile: () => undefined } };
let verdict;
for (const f of handlers.tool_call ?? []) verdict ??= await f({ toolName: "bash", toolCallId: "c1", input: { command: "git " + "commit --allow-empty -m x" } }, ctx);
process.stdout.write("@@" + JSON.stringify({ errors, verdict }));
process.exit(0);
`,
	);
	const out = execFileSync(process.execPath, [script], { env: { ...process.env }, encoding: "utf8", timeout: 60_000 });
	return JSON.parse(out.slice(out.lastIndexOf("@@") + 2)) as { errors: string[]; verdict?: { block: boolean; reason: string } };
}

test("the whole adapter loads with nothing switched off, and a gate denies", () => {
	const { errors, verdict } = loadAdapter("");
	expect(errors.filter((e) => e.includes(" is off"))).toEqual([]);
	expect(verdict?.block).toBe(true);
}, 60_000);

test("modules that throw on load switch off only themselves and the gates still hold", () => {
	const { errors, verdict } = loadAdapter("pi/(truncate|contract|cards|moves)\\.ts$");
	const off = errors.filter((e) => e.includes(" is off"));
	expect(off.sort()).toEqual(["cards", "moves", "operating contract", "output truncation"].map((n) => `atlas: ${n} is off: boom`));
	expect(verdict?.block).toBe(true);
}, 60_000);

test("ATLAS_STATUSLINE=off draws no status entry", async () => {
	process.env.ATLAS_STATUSLINE = "off";
	const h = host();
	await registerUi(h.pi);
	delete process.env.ATLAS_STATUSLINE;
	const { ctx, calls } = context("tui");
	await h.emit("session_start", ctx);
	await Bun.sleep(300);
	expect(calls.filter((c) => c[0] === "status")).toEqual([]);
	await h.emit("session_shutdown", ctx);
});

test("one mod failing to register leaves the others", async () => {
	const h = host("atlas-core");
	await registerUi(h.pi);
	expect(Object.keys(h.commands)).toContain("atlas-tui");
	expect(Object.keys(h.commands)).not.toContain("atlas-core");
	expect(h.tools).toHaveLength(1);
});

test("/atlas-core reports from the project", async () => {
	const h = host();
	await registerUi(h.pi);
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
	expect([...seen].some((f) => f.endsWith("omp/live-panel.ts"))).toBe(true);
	expect(bad).toEqual([]);
});

test("the status entry shows the gate phase and, on a subscription, the used limits", async () => {
	mkdirSync(join(work, ".atlas/.run/phase"), { recursive: true });
	writeFileSync(join(work, ".atlas/.run/phase/s1.json"), JSON.stringify({ phase: "theory" }));
	const h = host();
	await registerUi(h.pi);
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

test("on a 14-row terminal a long plan leaves the foot of the panel in place, and no line is wider than Pi's measure", async () => {
	const items = Array.from({ length: 12 }, (_, i) => ({ content: `${"\u25b6\ufe0f".repeat(60)} ${i}`, status: i ? "pending" : "in_progress" }));
	execFileSync("python3", [join(repo, "plugins/atlas/scripts/atlas_todo.py"), "set", JSON.stringify(items), "--session", "s2", "--root", work], { env: { ...process.env } });
	try {
		const h = host();
		await registerUi(h.pi);
		const { ctx, calls } = context("tui");
		ctx.sessionManager = { getSessionId: () => "s2" };
		await h.emit("session_start", ctx, { reason: "startup" });
		await until(() => /Plan/.test(Bun.stripANSI(panelOf(calls, 150, 14).join("\n"))));
		const lines = panelOf(calls, 150, 14);
		expect(lines).toHaveLength(14);
		expect(Bun.stripANSI(lines.join("\n"))).toMatch(/\d+ more/);
		for (const line of lines) expect(realTui.visibleWidth(line)).toBeLessThanOrEqual(150);
		await h.emit("session_shutdown", ctx);
	} finally {
		execFileSync("python3", [join(repo, "plugins/atlas/scripts/atlas_todo.py"), "set", "[]", "--session", "s2", "--root", work], { env: { ...process.env } });
	}
});
