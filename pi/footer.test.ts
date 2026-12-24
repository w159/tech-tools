import { expect, mock, test } from "bun:test";
import { footerLines, phaseOnce, registerFooter, totalsOf } from "./footer";
import * as helpers from "./tui-stub";

const { visibleWidth } = helpers;

mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));

const theme = { fg: (_: string, text: string) => text };
const usage = { input: 1200, output: 300, cacheRead: 3600, cacheWrite: 200, cost: { total: 0.5 } };
const entries = [
	{ type: "message", message: { role: "assistant", usage } },
	{ type: "message", message: { role: "user" } },
	{ type: "compaction", usage },
];
const ctx: any = {
	cwd: `${process.env.HOME}/code/app`,
	model: { id: "claude-x", provider: "anthropic", reasoning: true, contextWindow: 200_000 },
	modelRegistry: { isUsingOAuth: () => true, getProvider: () => ({ auth: { oauth: { isSubscription: true } } }) },
	getContextUsage: () => ({ percent: 12.34, contextWindow: 200_000 }),
	sessionManager: {
		getCwd: () => `${process.env.HOME}/code/app`,
		getSessionName: () => "port",
		getSessionId: () => "s1",
		getLeafId: () => "l1",
		getEntries: () => entries,
		getBranch: () => entries,
	},
};
const data = {
	getGitBranch: () => "main",
	getAvailableProviderCount: () => 2,
	getExtensionStatuses: () =>
		new Map([
			["zed", "z\nstatus"],
			["atlas", "verify | run 1:02, 3 tools | 5h 12% | atlas  \x1b[36mimplement 2/6\x1b[0m · 1 live · gates ✔ | fallow impact: 3"],
			["abc", "a status"],
		]),
	onBranchChange: () => () => {},
};
const extra = { totals: totalsOf(entries), thinking: "high", auto: true };

test("keeps everything the built-in footer shows, plus the Atlas line once", () => {
	const out = Bun.stripANSI(footerLines(helpers, 200, ctx, data, theme, extra).join("\n"));
	for (const part of ["~/code/app (main) • port", "↑2.4k", "↓600", "R7.2k", "W400", "CH72.0%", "$1.000 (sub)", "12.3%/200k (auto)", "(anthropic) claude-x • high", "a status z status", "▌ ATLAS verify", "gates ✔", "fallow impact: 3"])
		expect(out).toContain(part);
	expect(out.match(/atlas/gi)).toHaveLength(1);
});

test.each([20, 80, 200])("fits %i columns", (width) => {
	for (const line of footerLines(helpers, width, ctx, data, theme, extra)) expect(visibleWidth(line)).toBeLessThanOrEqual(width);
});

test("sets the footer on start and restores the built-in one on shutdown", async () => {
	const handlers: Record<string, any> = {};
	const set: any[] = [];
	// The last mock wins and session_start imports pi-tui, so claim it again here.
	mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));
	registerFooter({ on: (name, fn) => void (handlers[name] = fn) }, { getThinkingLevel: () => "off" } as any);
	const c = { ...ctx, ui: { setFooter: (f: unknown) => set.push(f) } };
	await handlers.session_start({}, c);
	const component = set[0]({ requestRender() {} }, theme, data);
	expect(component.render(120).join("\n")).toContain("thinking off");
	handlers.session_shutdown({}, c);
	expect(set[1]).toBeUndefined();
});

test("the status entry names the phase once", () => {
	const text = "atlas  \x1b[36mimplement 2/6\x1b[0m\x1b[90m · \x1b[0m1 live";
	expect(Bun.stripANSI(phaseOnce(`verify | ${text}`))).toBe("verify | atlas  tasks 2/6 · 1 live");
	expect(Bun.stripANSI(phaseOnce("verify | atlas  \x1b[36midle\x1b[0m\x1b[90m · \x1b[0m0 live"))).toBe("verify | atlas  0 live");
	expect(phaseOnce(text)).toBe(text);
});

test("every line fits with wide characters and emoji in names", () => {
	const WIDE = "調査担当🧑‍🚀é-レビュー👩‍👩‍👧".repeat(6);
	const wide: any = {
		...ctx,
		model: { ...ctx.model, id: WIDE, provider: WIDE },
		sessionManager: { ...ctx.sessionManager, getCwd: () => `/x/${WIDE}`, getSessionName: () => WIDE },
	};
	const named = { ...data, getGitBranch: () => WIDE, getExtensionStatuses: () => new Map([["a", WIDE], ["atlas", `verify | ${WIDE}`]]) };
	// tui-stub.ts overshoots by a cell on a wide character; Pi's own helper does not, so cut by measured width here.
	const truncateToWidth = (text: string, width: number, ellipsis = "...") => {
		let out = text;
		for (let n = width - ellipsis.length; visibleWidth(out) > width; n--) out = n > 0 ? Bun.sliceAnsi(text, 0, n) + ellipsis : Bun.sliceAnsi(text, 0, Math.max(0, n + ellipsis.length));
		return out;
	};
	for (const width of [20, 40, 80, 200])
		for (const line of footerLines({ ...helpers, truncateToWidth }, width, wide, named, theme, { ...extra, contract: { header: "mismatch", phase: WIDE } })) expect(visibleWidth(line)).toBeLessThanOrEqual(width);
});

test("a render that throws shows one line naming the footer", async () => {
	const handlers: Record<string, any> = {};
	let factory: any;
	mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));
	registerFooter({ on: (name, fn) => void (handlers[name] = fn) }, { getThinkingLevel: () => "off" } as any);
	await handlers.session_start({}, { ...ctx, ui: { setFooter: (f: unknown) => (factory = f) } });
	const broken = { ...data, getGitBranch: () => { throw new Error("git gone"); } };
	const component = factory({ requestRender() {} }, theme, broken);
	expect(component.render(80)).toEqual(["atlas footer: render failed"]);
	expect(visibleWidth(component.render(10)[0])).toBeLessThanOrEqual(10);
});
