import { afterEach, beforeEach, expect, mock, test } from "bun:test";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { footerOnScreen, loadCfg, registerFooter, saying, tallies } from "./footer.ts";
import { lendSubmit, resetBoard, setBoard } from "./kit.ts";
import { track } from "./runs.ts";
import { atlasFacts, registerStatusline } from "./statusline.ts";
import * as helpers from "./tui-stub.ts";

const { visibleWidth } = helpers;
// spread: see tui-stub.ts
mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));

const dir = mkdtempSync(join(tmpdir(), "footer-"));
let sent: string[] = [];
beforeEach(() => {
	delete process.env.ATLAS_PI_WORKER;
	process.env.ATLAS_STATUSLINE_CONFIG = join(dir, "no-knobs.json");
	sent = [];
	lendSubmit((line) => void sent.push(line));
	resetBoard();
});
afterEach(() => {
	delete process.env.ATLAS_STATUSLINE_CONFIG;
	delete process.env.ATLAS_PI_FOOTER;
	lendSubmit(undefined);
	resetBoard();
});

const usage = (cost: number) => ({ input: 1200, output: 300, cacheRead: 3600, cacheWrite: 200, cost: { total: cost } });
const entries = [
	{ type: "message", message: { role: "assistant", provider: "anthropic", model: "claude-x-20260101", usage: usage(2) } },
	{ type: "message", message: { role: "assistant", provider: "openai", model: "gpt-x", usage: usage(0.5) } },
	{ type: "message", message: { role: "user" } },
	{ type: "compaction", usage: usage(0.5) },
];
const model = { id: "claude-x", name: "Claude X", provider: "anthropic", reasoning: true, contextWindow: 200_000 };
const baseCtx: any = {
	cwd: "/x/app",
	model,
	modelRegistry: {
		find: (provider: string, id: string) => ({ provider, id }),
		isUsingOAuth: (m: any) => m.provider === "anthropic",
		getProvider: () => ({ auth: { oauth: { isSubscription: true } } }),
	},
	getContextUsage: () => ({ tokens: 24_000, contextWindow: 200_000 }),
	sessionManager: { getSessionId: () => "s1", getLeafId: () => "l1", getEntries: () => entries },
};

type Options = { limits?: unknown; status?: [string, string][]; branch?: string | null; confirm?: boolean; commands?: string[]; ctx?: any };
async function mount(options: Options = {}) {
	const handlers: Record<string, any> = {};
	const limitsFile = join(dir, `limits-${Math.random()}.json`);
	if (options.limits) writeFileSync(limitsFile, JSON.stringify(options.limits));
	let factory: any;
	const set: any[] = [];
	const asked: string[] = [];
	const pi: any = { getThinkingLevel: () => "high", getCommands: () => (options.commands ?? ["home", "proof", "atlas-agents", "atlas-panel"]).map((name) => ({ name })) };
	registerFooter({ on: (name, fn) => void (handlers[name] = fn) }, pi, { limitsFile, countChanges: async () => 3 });
	const ui = {
		setFooter: (f: unknown) => (set.push(f), (factory = f)),
		confirm: async (title: string) => (asked.push(title), options.confirm ?? false),
	};
	const ctx = { ...baseCtx, ...options.ctx, ui };
	// the last mock wins and session_start imports pi-tui, so claim it again here
	mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));
	await handlers.session_start({}, ctx);
	let renders = 0;
	const data = {
		getGitBranch: () => (options.branch === undefined ? "main" : options.branch),
		getExtensionStatuses: () => new Map(options.status ?? []),
		onBranchChange: () => () => {},
	};
	const component = factory({ requestRender: () => void renders++ }, {}, data);
	await Bun.sleep(0); // the change count lands
	const lines = (width: number) => component.render(width).map((line: string) => Bun.stripANSI(line)) as string[];
	const click = (text: string, width = 160) => {
		const all = lines(width);
		const y = all.findIndex((line) => line.includes(text));
		expect(y).toBeGreaterThanOrEqual(0);
		return component.handleMouse({ type: "click", button: "left", x: visibleWidth(all[y]!.slice(0, all[y]!.indexOf(text))), y });
	};
	return { handlers, ctx, set, asked, component, lines, click, limitsFile, renders: () => renders };
}
const later = () => Date.now() + 3_700_000;

test("draws the grid: project line, three meters beside the spend, a gap, the state line", async () => {
	const footer = await mount({ limits: { provider: "anthropic", fiveHour: { pct: 42, resetsAt: later() }, sevenDay: { pct: 90, resetsAt: later() } } });
	const out = footer.lines(160);
	expect(out).toHaveLength(6);
	for (const part of ["app", "X", "high"]) expect(out[0]).toContain(part);
	expect(out[1]).toMatch(/ctx +12% .*24\.0k \/ 200k.*session +\$3\.00/);
	expect(out[2]).toMatch(/5h +42% .*1h1m anthropic.*anthropic +\$2\.00/);
	expect(out[3]).toMatch(/7d +90% .*openai +\$0\.50.*gpt-x/);
	expect(out[4]!.trim()).toBe("");
	expect(out[5]).toContain("⏵⏵ ⎇ main · 3 changed");
	footer.handlers.session_shutdown({}, footer.ctx);
});

test("only an Anthropic subscription login is billed per token; others stay on their plan", () => {
	const registry = { find: (provider: string, id: string) => ({ provider, id }), isUsingOAuth: () => true, getProvider: () => ({ auth: { oauth: { isSubscription: true } } }) };
	const spent = (provider: string) => ({ type: "message", message: { role: "assistant", provider, model: "m", usage: usage(1) } });
	const t = tallies({ modelRegistry: registry, model: undefined, sessionManager: { getEntries: () => [spent("anthropic"), spent("openai-codex")] } } as any);
	expect([t.rows.map((r) => [r.provider, r.plan]).sort(), t.cost]).toEqual([[["anthropic", false], ["openai-codex", true]], 1]);
});

test.each([20, 40, 60, 69, 100, 160])("at %i columns nothing is wider and three meter rows stay", async (width) => {
	const footer = await mount({ status: [["atlas", "verify | run 1:02, 3 tools | tasks 2/6 · gates ✔"], ["other", "調査担当🧑‍🚀é-レビュー".repeat(6)]] });
	setBoard({ proof: { state: "unproven", files: ["a", "b"], check: "" } });
	const out = footer.lines(width);
	for (const line of out) expect(visibleWidth(line)).toBeLessThanOrEqual(width);
	if (width >= 60) for (const label of ["ctx", "5h", "7d"]) expect(out.filter((line) => line.includes(label)).length).toBeGreaterThan(0);
	expect(out.some((line) => line.includes("tok"))).toBe(width >= 100);
});

test("a limit window shows no number once its reset passed, or with no reset time on disk", async () => {
	const footer = await mount({ limits: { fiveHour: { pct: 42, resetsAt: Date.now() - 1000 }, sevenDay: { pct: 90 } } });
	const out = footer.lines(160).join("\n");
	expect(out).toMatch(/5h +--%/);
	expect(out).toMatch(/7d +--%/);
	expect(out).not.toMatch(/42%|90%/);
});

test("response headers update the meters and the cache file", async () => {
	const footer = await mount();
	footer.handlers.after_provider_response({ headers: { "anthropic-ratelimit-unified-5h-utilization": "0.25", "anthropic-ratelimit-unified-5h-reset": String(Math.floor(later() / 1000)) } });
	expect(footer.lines(160).join("\n")).toMatch(/5h +25%/);
	expect(JSON.parse(readFileSync(footer.limitsFile, "utf8")).fiveHour.pct).toBe(25);
	expect(footer.renders()).toBeGreaterThan(0);
});

test("every segment opens its command", async () => {
	const stop = track({ id: "1", name: "n", role: "scout", startedAt: Date.now() });
	setBoard({ proof: { state: "unproven", files: ["a"], check: "" } });
	const footer = await mount({ status: [["atlas", "verify | 5h 42% 7d 7% | 2 live"]] });
	try {
		for (const [text, command] of [
			["app", "/home"],
			["X", "/model"],
			["high", "/thinking"],
			["session", "/session"],
			["5h", "/session"],
			["openai", "/model"],
			["main", "/home"],
			["verify", "/atlas-panel"],
			["1 agent", "/atlas-agents"],
			["unproven 1 file", "/proof"],
		] as const) {
			sent = [];
			expect(footer.click(text)).toEqual({ handled: true });
			expect([text, ...sent]).toEqual([text, command]);
		}
		expect(footer.lines(160).at(-1)).not.toMatch(/2 live|42%/); // the agents pill and the meters already say them
	} finally {
		stop();
	}
});

test.each([true, false])("ctx compacts only when confirmed (%p)", async (confirm) => {
	const footer = await mount({ confirm });
	footer.click("ctx");
	await Bun.sleep(0);
	expect(footer.asked).toEqual(["Compact the context?"]);
	expect(sent).toEqual(confirm ? ["/compact"] : []);
});

test("a command that does not exist is never sent, or the model would be paid to read it", async () => {
	const footer = await mount({ commands: [] });
	expect(footer.click("main")).toBeUndefined();
	expect(sent).toEqual([]);
});

test("proof and statuses: only what says something", async () => {
	const status: [string, string][] = [["fallow", "fallow impact off"], ["lsp", "LSP Inactive"], ["gates", "gates ?"], ["atl", "atlas  idle"], ["ok", "lint: 3 warnings"]];
	const footer = await mount({ status });
	expect(footer.lines(160).join("\n")).not.toMatch(/fallow|LSP|gates|idle|proven|failed/);
	expect(footer.lines(160).join("\n")).toContain("lint: 3 warnings");
	setBoard({ proof: { state: "failed", files: [], check: "" } });
	expect(footer.lines(160).at(-1)).toContain("failed");
	setBoard({ proof: { state: "proven", files: [], check: "" } });
	expect(footer.lines(160).at(-1)).toContain("proven");
	expect(["", "  ", "Sync: idle", "x: unknown", "ctx 40%"].map(saying)).toEqual(["", "", "", "", ""]);
	expect(saying("2 errors off by one")).toBe("2 errors off by one");
});

test("with nothing to say there is no blank line and no state line", async () => {
	const footer = await mount({ branch: null });
	expect(footer.lines(160)).toHaveLength(4);
});

test("sets the footer, forgets it on dispose and restores Pi's on shutdown", async () => {
	const footer = await mount();
	footer.lines(120);
	expect(footerOnScreen()).toBe(true);
	footer.component.dispose();
	expect(footerOnScreen()).toBe(false);
	const before = footer.renders();
	setBoard({ asks: [{ id: 1, text: "a", at: 0, done: false }] });
	expect(footer.renders()).toBe(before);
	footer.handlers.session_shutdown({}, footer.ctx);
	expect(footer.set.at(-1)).toBeUndefined();
});

test("a render that throws shows one line naming the footer", async () => {
	const footer = await mount({ ctx: { getContextUsage: () => { throw new Error("gone"); } } });
	expect(footer.lines(80)).toEqual(["atlas footer: render failed"]);
	expect(visibleWidth(footer.lines(10)[0]!)).toBeLessThanOrEqual(10);
});

test("the knob and a worker process register nothing", () => {
	const names: string[] = [];
	const view = { on: (name: string) => void names.push(name) };
	process.env.ATLAS_PI_FOOTER = "off";
	registerFooter(view, {} as any);
	delete process.env.ATLAS_PI_FOOTER;
	process.env.ATLAS_PI_WORKER = "1";
	registerFooter(view, {} as any);
	delete process.env.ATLAS_PI_WORKER;
	expect(names).toEqual([]);
});

test("the layout knobs file is the statusline's own", () => {
	const file = join(dir, "knobs.json");
	writeFileSync(file, JSON.stringify({ widget: { showRight: false, barStyle: "seg", barCells: 5, nameW: "x" } }));
	expect(loadCfg(file)).toMatchObject({ showRight: false, barStyle: "seg", barCells: 5, nameW: 10 });
	expect(loadCfg(join(dir, "none.json")).showRight).toBe(true);
});

test("the Atlas facts drop what says nothing", () => {
	expect(atlasFacts("atlas  \x1b[36mimplement 2/6\x1b[0m · 1 live · gates ✔")).toBe("tasks 2/6 · 1 live · gates ✔");
	expect(atlasFacts("atlas  idle · 0 live · gates ? · verified never")).toBe("");
	expect(atlasFacts("atlas  gates ✔ · verified 1d · quality 60 (+0)")).toBe("gates ✔");
});

test("the run clock stops when the agent settles", () => {
	const handlers: Record<string, any> = {};
	const seen: (string | undefined)[] = [];
	registerStatusline({ on: (name, fn) => void (handlers[name] = fn) });
	const ctx: any = { cwd: dir, sessionManager: { getSessionId: () => "s1" }, ui: { setStatus: (_: string, text?: string) => seen.push(text) } };
	handlers.before_agent_start({}, ctx);
	expect(seen.at(-1)).toContain("run 0:00");
	handlers.agent_settled({}, ctx);
	expect(seen.at(-1) ?? "").not.toContain("run ");
	handlers.session_shutdown?.({}, ctx);
});
