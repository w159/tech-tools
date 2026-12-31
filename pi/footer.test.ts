import { afterEach, beforeEach, expect, mock, test } from "bun:test";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { footerOnScreen, notesNow, registerFooter, saying, statuslineNow, usageNow } from "./footer.ts";
import { tallies } from "./spend.ts";
import { panel } from "./side.ts";
import { layout, sampleFacts } from "./line.ts";
import { fromPreset } from "./line-config.ts";
import { lendSubmit, resetBoard, setBoard } from "./kit.ts";
import { can } from "./look.ts";
import { atlasFacts, registerStatusline } from "./statusline.ts";
import * as helpers from "./tui-stub.ts";

const { visibleWidth } = helpers;
// Drawn the same whatever terminal runs the tests.
delete process.env.NO_COLOR;
process.env.ATLAS_GLYPHS = "off";
// spread: see tui-stub.ts
mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));

const dir = mkdtempSync(join(tmpdir(), "footer-"));
let sent: string[] = [];
beforeEach(() => {
	delete process.env.ATLAS_PI_WORKER;
	sent = [];
	lendSubmit((line) => void sent.push(line));
	resetBoard();
});
/** A footer left open keeps Optimize bound to its session, also in the next test file. */
const mounted: { dispose(): void }[] = [];
afterEach(() => {
	for (const component of mounted.splice(0)) component.dispose();
	can(process.env);
	delete process.env.ATLAS_PI_FOOTER;
	lendSubmit(undefined);
	resetBoard();
});

const usage = (cost: number) => ({ input: 1200, output: 300, cacheRead: 3600, cacheWrite: 200, cost: { total: cost } });
const START = { type: "custom", customType: "atlas-billing", data: { provider: "start", plan: true } }; // Atlas followed the session from its start
const entries = [
	START,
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
		isUsingOAuth: () => false,
		getProvider: () => ({ auth: { oauth: { isSubscription: true } } }),
	},
	getContextUsage: () => ({ tokens: 24_000, contextWindow: 200_000 }),
	sessionManager: { getSessionId: () => "s1", getLeafId: () => "l1", getEntries: () => entries },
};

type Options = { limits?: unknown; status?: [string, string][]; branch?: string | null; confirm?: boolean; commands?: string[]; ctx?: any; typed?: string; rows?: number; panel?: boolean; configFile?: string };
async function mount(options: Options = {}) {
	const handlers: Record<string, any> = {};
	const limitsFile = join(dir, `limits-${Math.random()}.json`);
	if (options.limits) writeFileSync(limitsFile, JSON.stringify(options.limits));
	let factory: any;
	const set: any[] = [];
	const asked: string[] = [];
	const appended: [string, unknown][] = [];
	const pi: any = { appendEntry: (type: string, data: unknown) => void appended.push([type, data]), getThinkingLevel: () => "high", getCommands: () => (options.commands ?? ["home", "deck", "atlas"]).map((name) => ({ name })) };
	const all: Record<string, any[]> = {};
	registerFooter({ on: (name, fn) => void (all[name] ??= []).push(fn) }, pi, { limitsFile, configFile: options.configFile ?? join(dir, "no-such.json") });
	for (const [name, list] of Object.entries(all)) handlers[name] = async (event: any, on: any) => { for (const fn of list) await fn(event, on); };
	const ui = {
		getEditorText: () => options.typed ?? "",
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
	const component = factory({ requestRender: () => void renders++, ...(options.rows ? { terminal: { rows: options.rows, columns: 160 } } : {}), ...(options.panel ? { layoutRoot: {}, setLayoutRoot() {} } : {}) }, {}, data);
	mounted.push(component);
	const lines = (width: number) => component.render(width).map((line: string) => Bun.stripANSI(line)) as string[];
	const click = (text: string, width = 160) => {
		const all = lines(width);
		const y = all.findIndex((line) => line.includes(text));
		expect(y).toBeGreaterThanOrEqual(0);
		return component.handleMouse({ type: "click", button: "left", x: visibleWidth(all[y]!.slice(0, all[y]!.indexOf(text))), y });
	};
	return { handlers, ctx, set, asked, appended, component, lines, click, limitsFile, renders: () => renders };
}
const later = () => Date.now() + 3_700_000;

test("one row: what can be opened on the left, the model and what is used on the right", async () => {
	const footer = await mount({ limits: { provider: "anthropic", fiveHour: { pct: 42, resetsAt: later() }, sevenDay: { pct: 90, resetsAt: later() } } });
	const out = footer.lines(160);
	expect(out).toHaveLength(1);
	expect(out[0]).toMatch(/Commands +Home +app  main .*12% context +5-hour limit 42% +7-day limit 90% +\$3\.00 +X +high effort $/);
	// an empty session has the project in its title
	const empty = await mount({ ctx: { sessionManager: { ...(footer.ctx as any).sessionManager, getEntries: () => [] } } });
	expect(empty.lines(160)[0]).not.toMatch(/app|main/);
	empty.handlers.session_shutdown({}, empty.ctx);
	footer.handlers.session_shutdown({}, footer.ctx);
});

test("the panel gets the figures with what they are a share of, and each provider's part", async () => {
	const footer = await mount({ limits: { fiveHour: { pct: 42, resetsAt: later() } } });
	const usage = usageNow()!;
	expect(usage.meters).toEqual([
		{ label: "Context", percent: 12, detail: "24.0k of 200k" },
		{ label: "5-hour limit", percent: 42, detail: "resets in 1h1m" },
	]);
	expect([usage.spent, usage.spend.rows.map((r) => [r.provider, r.label])]).toEqual(["$3.00", [["anthropic", "$2.00"], ["openai", "$1.00"]]]);
	expect(usage.tokens).toMatch(/k tokens$/);
	footer.handlers.session_shutdown({}, footer.ctx);
	expect(usageNow()).toBeUndefined();
});

const spent = (provider: string, cost = 1, id = "m") => ({ type: "message", message: { role: "assistant", provider, model: id, usage: usage(cost) } });
const billing = (provider: string, plan: boolean) => ({ type: "custom", customType: "atlas-billing", data: { provider, plan } });
const tally = (list: unknown[], { oauth = ["anthropic", "openai-codex"], current = undefined as any, rate = 3 } = {}) =>
	tallies({
		modelRegistry: { find: (provider: string, id: string) => ({ provider, id, cost: { input: rate, output: rate } }), isUsingOAuth: (m: any) => oauth.includes(m.provider), getProvider: () => ({ auth: { oauth: { isSubscription: true } } }) },
		model: current,
		sessionManager: { getEntries: () => [billing("start", true), ...list] },
	} as any);
const labels = (t: ReturnType<typeof tallies>) => [t.label, Object.fromEntries(t.rows.map((r) => [r.provider, r.label]))];

test("a subscription login says plan, Anthropic included; an API key shows dollars", () => {
	expect(labels(tally([spent("anthropic"), spent("openai-codex")]))).toEqual(["plan", { anthropic: "plan", "openai-codex": "plan" }]);
	expect(labels(tally([spent("anthropic"), spent("openai", 0.5)]))).toEqual(["$0.50", { anthropic: "plan", openai: "$0.50" }]);
	expect(labels(tally([spent("anthropic")], { oauth: [] }))).toEqual(["$1.00", { anthropic: "$1.00" }]);
});

test("only the usage that was billed counts when billing changes mid-session", () => {
	const list = [billing("anthropic", true), spent("anthropic", 5), billing("anthropic", false), spent("anthropic", 2), billing("anthropic", true), spent("anthropic", 7)];
	expect(labels(tally(list))).toEqual(["$2.00", { anthropic: "$2.00" }]);
	expect(labels(tally(list, { oauth: [] }))).toEqual(["$2.00", { anthropic: "$2.00" }]);
});

test("usage entries and summaries go to the provider that spent them", () => {
	const list = [spent("openai", 0.5), { type: "usage", provider: "anthropic", model: "h", usage: usage(9) }, spent("anthropic", 1), { type: "compaction", usage: usage(4) }];
	expect(labels(tally(list))).toEqual(["$0.50", { openai: "$0.50", anthropic: "plan" }]);
});

test("a model without a token price says its cost is unknown", () => {
	expect(labels(tally([spent("ollama", 0)], { rate: 0 }))).toEqual(["unknown", { ollama: "unknown" }]);
});

test("the provider in use comes first, with the selected model", () => {
	const t = tally([spent("openai"), spent("openai"), spent("anthropic", 1, "old")], { current: { provider: "anthropic", id: "new" } });
	expect(t.rows.map((r) => [r.provider, r.model])).toEqual([["anthropic", "new"], ["openai", "m"]]);
});

test("a response records its billing once, and extra usage as billed", async () => {
	const footer = await mount({ ctx: { modelRegistry: { ...baseCtx.modelRegistry, isUsingOAuth: () => true } } });
	const respond = (headers: Record<string, string>, status = 200) => footer.handlers.after_provider_response({ status, headers }, footer.ctx);
	const claim = "anthropic-ratelimit-unified-representative-claim";
	respond({ [claim]: "seven_day", "anthropic-ratelimit-unified-overage-status": "rejected" });
	respond({ [claim]: "seven_day" });
	respond({ [claim]: "overage" }, 429);
	respond({ [claim]: "overage" });
	respond({ [claim]: "five_hour", "anthropic-ratelimit-unified-overage-in-use": "true" });
	respond({ [claim]: "five_hour" });
	expect(footer.appended).toEqual([{ plan: true }, { plan: false, extra: true, until: expect.any(Number) }, { plan: true }].map((billing) => ["atlas-billing", { provider: "anthropic", ...billing }]));
});

test.each([[-1000, true], [3_600_000, false]])("extra usage ends when the full limit starts over (%i ms from now: plan %p)", async (ms, plan) => {
	const footer = await mount({ ctx: { modelRegistry: { ...baseCtx.modelRegistry, isUsingOAuth: () => true } } });
	const h = "anthropic-ratelimit-unified-";
	footer.handlers.after_provider_response({ status: 200, headers: { [`${h}overage-in-use`]: "true", [`${h}5h-utilization`]: "1", [`${h}5h-reset`]: `${(Date.now() + ms) / 1000}` } }, footer.ctx);
	await footer.handlers.turn_start({}, footer.ctx);
	expect(footer.appended.at(-1)![1]).toEqual({ provider: "anthropic", plan, ...(plan ? {} : { extra: true, until: expect.any(Number) }) });
});

test.each([20, 40, 60, 69, 100, 160])("at %i columns it is one row that fits, and the model stays longest", async (width) => {
	const footer = await mount({ limits: { fiveHour: { pct: 42, resetsAt: later() } }, status: [["other", "調査担当🧑‍🚀é-レビュー".repeat(6)]] });
	const out = footer.lines(width);
	expect(out).toHaveLength(1);
	expect(visibleWidth(out[0]!)).toBeLessThanOrEqual(width);
	expect(out[0]).toContain("X");
	expect(out[0]).toContain(width === 20 ? "Optimize" : "% context"); // the button people look for goes last
});

test("a limit that runs low outlives one that does not", async () => {
	const footer = await mount({ limits: { fiveHour: { pct: 91, resetsAt: later() }, sevenDay: { pct: 7, resetsAt: later() } } });
	expect(footer.lines(70)[0]).toContain("5-hour limit 91%");
	expect(footer.lines(70)[0]).not.toContain("7-day limit");
});

test("a limit window shows no number once its reset passed, and nothing in its place", async () => {
	const footer = await mount({ limits: { fiveHour: { pct: 42, resetsAt: Date.now() - 1000 }, } });
	expect(footer.lines(160)[0]).not.toMatch(/5-hour limit|42%|--/);
});

test("response headers update the meters and the cache file", async () => {
	const footer = await mount();
	footer.handlers.after_provider_response({ headers: { "anthropic-ratelimit-unified-5h-utilization": "0.25", "anthropic-ratelimit-unified-5h-reset": String(Math.floor(later() / 1000)) } }, footer.ctx);
	expect(footer.lines(160).join("\n")).toMatch(/5-hour limit 25%/);
	expect(JSON.parse(readFileSync(footer.limitsFile, "utf8")).fiveHour.pct).toBe(25);
	expect(footer.renders()).toBeGreaterThan(0);
});

test("every part opens its command", async () => {
	const footer = await mount({ limits: { fiveHour: { pct: 42, resetsAt: later() } } });
	for (const [text, command] of [["Commands", "/deck"], ["Home", "/home"], ["5-hour limit", "/session"], ["$3.00", "/session"], ["X", "/model"], ["high", "/thinking"]] as const) {
		sent = [];
		expect(footer.click(text)).toEqual({ handled: true });
		expect([text, ...sent]).toEqual([text, command]);
	}
});

test("with icons the buttons on the left have theirs, and the icon is part of the button", async () => {
	can({ TERM_PROGRAM: "ghostty", TERM: "xterm-ghostty" });
	const footer = await mount();
	expect(footer.lines(160)[0]).toMatch(/^ *\ue0b6\u{f0674}  Optimize\ue0b4 +\uf120  Commands +\uf015  Home +app/u);
	for (const width of [40, 60, 100, 160]) for (const line of footer.lines(width)) expect(visibleWidth(line)).toBeLessThanOrEqual(width);
	for (const [text, command] of [["\uf120", "/deck"], ["Commands", "/deck"], ["\uf015", "/home"], ["Home", "/home"]] as const) {
		sent = [];
		expect(footer.click(text)).toEqual({ handled: true });
		expect([text, ...sent]).toEqual([text, command]);
	}
});

test.each([true, false])("the context compacts only when confirmed (%p)", async (confirm) => {
	const footer = await mount({ confirm });
	footer.click("% context");
	await Bun.sleep(0);
	expect(footer.asked).toEqual(["Compact the context?"]);
	expect(sent).toEqual(confirm ? ["/compact"] : []);
});

test("a command that does not exist is never sent, or the model would be paid to read it", async () => {
	const footer = await mount({ commands: [] });
	expect(footer.lines(160)[0]).not.toMatch(/Commands|Home/);
	expect(sent).toEqual([]);
});

test("another extension's status shows only when it says something", async () => {
	const status: [string, string][] = [["fallow", "fallow impact off"], ["lsp", "LSP Inactive"], ["gates", "gates ?"], ["atl", "atlas  idle"], ["ok", "lint: 3 warnings"], ["atlas", "verify | run 1:02 | gates ✖ 2"]];
	const footer = await mount({ status });
	expect(footer.lines(160)[0]).toContain("lint: 3 warnings");
	expect(notesNow()).toEqual(["2 checks still open", "lint: 3 warnings"]);
	expect(["", "  ", "Sync: idle", "x: unknown", "ctx 40%"].map(saying)).toEqual(["", "", "", "", ""]);
	expect(saying("2 errors off by one")).toBe("2 errors off by one");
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

test("a row that cannot be drawn is absent, never an error in Pi", async () => {
	const footer = await mount({ ctx: { getContextUsage: () => { throw new Error("gone"); } } });
	expect(footer.lines(80)).toEqual([]);
	expect(footerOnScreen()).toBe(false); // so a broken header is told another way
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

test("Optimize comes first in the bar at every width, whatever is typed", async () => {
	for (const typed of ["", "fix the refund rounding please"]) {
		const footer = await mount({ typed });
		expect(footer.lines(160)[0]).toMatch(/^ +\S+ Optimize +.*Commands .*Home/);
		for (const width of [20, 30, 60, 100, 160]) {
			expect(footer.lines(width)[0]).toContain("Optimize");
			expect(visibleWidth(footer.lines(width)[0]!)).toBeLessThanOrEqual(width);
		}
		footer.handlers.session_shutdown({}, footer.ctx);
	}
});

test("Optimize keeps its place while the panel is shown, and says what a click does now", () => {
	const act = () => {};
	const bar = (label: string, state: "idle" | "ready" | "busy" | "undo") =>
		Bun.stripANSI(layout(fromPreset("atlas"), sampleFacts({ toggle: { act, open: true }, optimize: { label, state, act }, run: () => act }), 160, visibleWidth, { tall: false }).rows[0]!.draw());
	expect(bar("Optimize", "ready")).toMatch(/^ +\S+ Optimize .*Hide panel/);
	expect(bar("Stop optimizing", "busy")).toContain("Stop optimizing");
	expect(bar("Undo optimize", "undo")).toContain("Undo optimize");
});

const TALL = 40;
const both = () => ({ provider: "anthropic", fiveHour: { pct: 42, resetsAt: later() }, sevenDay: { pct: 90, resetsAt: later() } });

test("a tall window has the statusline under the bar: where, how long, the meters beside the spend", async () => {
	const footer = await mount({ rows: TALL, limits: both(), status: [["ok", "lint: 3 warnings"]] });
	const out = footer.lines(160);
	expect(out).toHaveLength(5);
	expect(out[0]).toMatch(/Commands +Home +X +high effort $/); // each figure once
	expect(out[1]).toMatch(/^  app  main  open 0m +lint: 3 warnings$/);
	expect(out[2]).toMatch(/^  Context +12% ━+ +24\.0k of 200k +│  Session +\$3\.00 +15\.9k tokens +72% from cache$/);
	expect(out[3]).toMatch(/^  5-hour limit +42% ━+ +resets in 1h1m +│  anthropic +\$2\.00 +5\.3k tokens +claude-x$/);
	expect(out[4]).toMatch(/^  7-day limit +90% ━+ +resets in 1h1m +│  openai +\$1\.00 +10\.6k tokens +gpt-x$/);
	expect(new Set(out.slice(2).map((line) => line.indexOf("│"))).size).toBe(1);
});

test("the statusline stays under the bar beside the panel, and the panel's notes are not repeated", async () => {
	const was = { off: panel.off, wanted: panel.wanted };
	Object.assign(panel, { off: false, wanted: true });
	try {
		const footer = await mount({ rows: 50, panel: true, status: [["lint", "lint: 3 warnings"]] });
		const out = footer.lines(104);
		expect(out[0]).toContain("Hide panel");
		expect(out.slice(1).join("\n")).toMatch(/app +main +open[^]*Context +12%[^]*Session +\$3\.00/);
		expect(out.join("\n")).not.toContain("3 warnings");
		expect(statuslineNow({ terminal: { rows: 50 } })).toBe(true);
		// too narrow for the table: the panel leaves the tokens to the statusline, so they must be on its first line
		expect(footer.lines(82)[1]).toMatch(/\$3\.00 spent  15\.9k tokens/);
		expect(statuslineNow({ terminal: { rows: 20 } })).toBe(false);
		footer.handlers.session_shutdown({}, footer.ctx);
		expect(statuslineNow({ terminal: { rows: 50 } })).toBe(false);
	} finally {
		Object.assign(panel, was);
	}
});

test("the statusline fits every width: the spend goes first, then the whole grid", async () => {
	const footer = await mount({ rows: TALL, limits: both(), branch: "feature/調査担当".repeat(6), status: [["other", "調査担当🧑‍🚀é-レビュー".repeat(6)]] });
	for (let width = 10; width <= 200; width++) for (const line of footer.lines(width)) expect(visibleWidth(line)).toBeLessThanOrEqual(width);
	expect(footer.lines(70).join("\n")).toMatch(/5-hour limit +42%/);
	expect(footer.lines(70).join("\n")).not.toContain("Session");
	expect(footer.lines(50)).toHaveLength(1);
});

test("every part of the statusline opens its command", async () => {
	const footer = await mount({ rows: TALL, limits: both(), confirm: true });
	for (const [text, command] of [["app", "/home"], ["main", "/home"], ["5-hour", "/session"], ["resets in", "/session"], ["Session", "/session"], ["openai", "/session"], ["Context", "/compact"]] as const) {
		sent = [];
		expect(footer.click(text)).toEqual({ handled: true });
		await Bun.sleep(0);
		expect([text, ...sent]).toEqual([text, command]);
	}
});

test("more providers than rows are counted, not dropped without a word", async () => {
	const many = ["a1", "b2", "c3", "d4", "e5"].map((provider, i) => ({ type: "message", message: { role: "assistant", provider, model: "m", usage: usage(i) } }));
	const footer = await mount({ rows: TALL, limits: both(), ctx: { sessionManager: { ...baseCtx.sessionManager, getEntries: () => many } } });
	expect(footer.lines(160).at(-1)).toMatch(/│  3 more providers$/);
});

test("the spend is on screen at every width, once", async () => {
	for (const branch of ["main", "feature/a-branch-with-a-long-name"]) {
		const footer = await mount({ rows: TALL, limits: both(), branch, ctx: { cwd: "/x/a-project-with-a-long-name" } });
		for (let width = 60; width <= 200; width++) expect([width, footer.lines(width).join("\n").split("$3.00").length - 1]).toEqual([width, 1]);
	}
});

test("three providers have a row each, and so does one alone", async () => {
	const by = (...providers: string[]) => ({ sessionManager: { ...baseCtx.sessionManager, getEntries: () => [START, ...providers.map((provider) => ({ type: "message", message: { role: "assistant", provider, model: "m", usage: usage(1) } }))] } });
	const three = (await mount({ rows: TALL, limits: both(), ctx: by("anthropic", "openai", "google") })).lines(160);
	expect(three.slice(2).map((line) => line.split("│")[1]!.trim().split(" ")[0])).toEqual(["Session", "anthropic", "openai", "google"]);
	const one = (await mount({ rows: TALL, limits: both(), ctx: by("anthropic") })).lines(160).join("\n");
	expect(one).toMatch(/Session +\$1\.00/);
	expect(one).toMatch(/│  anthropic +\$1\.00/); // the owner's grid: the provider in use always has its row
	const unpriced = (await mount({ rows: TALL, limits: both(), ctx: { sessionManager: { ...baseCtx.sessionManager, getEntries: () => [{ type: "message", message: { role: "assistant", provider: "anthropic", model: "m", usage: usage(0) } }] } } })).lines(160).join("\n");
	expect(unpriced).toMatch(/│  Session +unknown  5\.3k tokens/);
	expect(unpriced).not.toContain("--");
});

test("the grid keeps the row of a limit that is not known, without a figure, leaves a small window alone and is there before the first message", async () => {
	const reset = await mount({ rows: TALL, limits: { fiveHour: { pct: 42, resetsAt: Date.now() - 1000 } } });
	expect(reset.lines(160).join("\n")).toMatch(/5-hour limit +--%/);
	expect(reset.lines(160).join("\n")).not.toMatch(/42%|resets/);
	expect((await mount({ rows: 20, limits: both() })).lines(160)).toHaveLength(1);
	const empty = await mount({ rows: TALL, limits: both(), ctx: { sessionManager: { ...baseCtx.sessionManager, getEntries: () => [] } } });
	expect(empty.lines(160).slice(1).join("\n")).toMatch(/app +main +open[^]*5-hour limit +42%[^]*7-day limit +90%/);
});

test("ATLAS_STATUSLINE=off leaves the bar alone", async () => {
	process.env.ATLAS_STATUSLINE = "off";
	try {
		expect((await mount({ rows: TALL, limits: both() })).lines(160)).toHaveLength(1);
	} finally {
		delete process.env.ATLAS_STATUSLINE;
	}
});

test("a run records how its account bills before the first answer, also when no headers come", async () => {
	const footer = await mount({ ctx: { sessionManager: { ...baseCtx.sessionManager, getEntries: () => [] } } });
	await footer.handlers.agent_start({}, footer.ctx);
	await footer.handlers.agent_start({}, footer.ctx);
	expect(footer.appended).toEqual([["atlas-billing", { provider: "anthropic", plan: false }]]);
});

test("Pi's stand-in for no model is said as no model, without a provider", async () => {
	const none = { id: "unknown", name: "unknown", provider: "unknown", reasoning: false };
	const text = (await mount({ rows: TALL, limits: both(), ctx: { model: none, sessionManager: { ...baseCtx.sessionManager, getEntries: () => [] } } })).lines(160).join("\n");
	expect(text).toContain("no model");
	expect(text).not.toMatch(/unknown +unknown/);
});
