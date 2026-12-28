import { expect, mock, test } from "bun:test";

// Pi ships pi-tui; this repo has no node_modules. All three helpers, because a bun mock is shared by every test file.
const visibleWidth = (text: string) => Bun.stringWidth(text);
mock.module("@earendil-works/pi-tui", () => ({
	visibleWidth,
	// the first mock decides which exports exist, and the overlay needs this one
	matchesKey: (data: string, id: string) => data === id,
	truncateToWidth: (text: string, width: number, ellipsis = "...") =>
		visibleWidth(text) <= width ? text : Bun.sliceAnsi(text, 0, Math.max(0, width - ellipsis.length)) + ellipsis.slice(0, width),
	wrapTextWithAnsi: (text: string, width: number) => Bun.wrapAnsi(text, width, { hard: true }).split("\n"),
}));
// The suite may itself run inside a worker, where the band is off.
delete process.env.ATLAS_PI_WORKER;
const { bandRows, registerBand } = await import("./band.ts");
const { keyLabel } = await import("./keys.ts");

const phases = ["research", "theory", "test", "validate", "implement", "verify", "done", "blocked"].map((id) => ({ id }));
const snap = (over: object = {}): any => ({
	root: null,
	sessionId: "s1",
	contract: { phases },
	phase: "implement",
	phaseSource: "todo",
	counts: { done: 1, total: 3 },
	todos: [{ id: "T1", content: "[implement] port the band\nand a second line that is very long ".repeat(8), status: "in_progress" }],
	squad: [{ name: "explorer-1", state: "running" }],
	...over,
});
const failingGate: any = [{ id: "tripwire", title: "Dispatch tripwire", lines: [{ id: "inline", label: "Lead hands work to subagents", ok: false, detail: "" }] }];

test("at most 3 rows, none wider than the terminal", () => {
	for (const width of [20, 80, 200]) {
		const rows = bandRows(snap(), failingGate, true, width);
		expect(rows.length).toBeGreaterThan(0);
		expect(rows.length).toBeLessThanOrEqual(3);
		for (const row of rows) expect(visibleWidth(row)).toBeLessThanOrEqual(width);
	}
});

test("leaves this session's task to the todo widget", () => {
	for (const session_id of [undefined, "s1"]) {
		const text = bandRows(snap({ todos: [{ content: "port it", status: "in_progress", session_id }] }), null, true, 120).join("\n");
		expect(text).not.toContain("port it");
		expect(text).toContain("▸ implement");
	}
});

test("shows state, the rail, a task the widget does not list and a failing gate", () => {
	const text = bandRows(snap({ todos: [{ content: "port it", status: "in_progress", session_id: "other" }] }), null, true, 120).join("\n");
	expect(text).toContain("1/3");
	expect(text).toContain("▸ implement");
	expect(text).toContain("▸ port it");
	expect(bandRows(snap(), failingGate, true, 120).join("\n")).toContain("✗");
});

test("a placeholder phase is not shown", () => {
	const text = bandRows(snap({ phaseSource: "default", counts: { done: 0, total: 0 } }), null, true, 120).join("\n");
	expect(text).not.toContain("phase 1/");
	expect(text).not.toContain("✓ research");
});

test("idle with nothing to report draws nothing", () => {
	expect(bandRows(snap({ todos: [], squad: [], counts: { done: 0, total: 0 }, phaseSource: "default" }), null, false, 80)).toEqual([]);
});

test("an idle header on its own is not drawn; progress keeps it", () => {
	const todos = [{ content: "later", status: "pending", session_id: "s1" }];
	const quiet = { todos, squad: [], phaseSource: "default" };
	expect(bandRows(snap({ ...quiet, counts: { done: 0, total: 0 } }), null, false, 80)).toEqual([]);
	expect(bandRows(snap({ ...quiet, counts: { done: 0, total: 1 } }), null, false, 80).join("")).toContain("0/1");
});

test("shutdown clears the widget; a worker registers nothing", () => {
	const handlers: Record<string, (e: any, c: any) => void> = {};
	const calls: unknown[] = [];
	const ctx = { mode: "print", ui: { setWidget: (key: string, value: unknown) => calls.push([key, value]) } };
	registerBand({ on: (name, fn) => void (handlers[name] = fn) }, {} as any);
	handlers.session_shutdown!({}, ctx);
	expect(calls).toEqual([["atlas-band", undefined]]);
	process.env.ATLAS_PI_WORKER = "1";
	const none: string[] = [];
	registerBand({ on: (name) => void none.push(name) }, {} as any);
	delete process.env.ATLAS_PI_WORKER;
	expect(none).toEqual([]);
});

test("escape codes in board text never reach the terminal", () => {
	const evil = "\x1b[2J\x1b]52;c;ZXZpbA==\x07" + "\u009b2Jevil";
	const rows = (gates: any) => bandRows(snap({ todos: [{ content: evil, status: "in_progress", session_id: "other" }] }), gates, true, 120).join("\n");
	const text = rows(null) + rows([{ id: "g", title: "g", lines: [{ id: "l", label: evil, ok: false, detail: "" }] }]);
	expect(text).toContain("evil");
	expect(text).not.toMatch(/\x1b\[2J|\x1b\]|[\x07\x9b]/);
});

test("a failing gate names the way into the panel, and drops it first when narrow", () => {
	expect(bandRows(snap(), failingGate, true, 120).join("\n")).toContain(`✗ tripwire (/atlas-panel or ${keyLabel("ctrl+alt+a")})`);
	const narrow = bandRows(snap(), failingGate, true, 30).join("\n");
	expect(narrow).toContain("✗ tripwire");
	expect(narrow).not.toContain("atlas-panel");
	expect(narrow).not.toContain("(");
});

const WIDE = "調査担当🧑‍🚀é-レビュー👩‍👩‍👧".repeat(6);

test("every row fits with wide characters and emoji in names", () => {
	const s = snap({ squad: [{ name: WIDE, state: "running" }], todos: [{ content: WIDE, status: "in_progress", session_id: "other" }] });
	const gates: any = [{ id: WIDE, title: WIDE, lines: [{ id: "l", label: WIDE, ok: false, detail: "" }] }];
	for (const width of [20, 40, 80, 200])
		for (const row of bandRows(s, gates, true, width)) expect(visibleWidth(row)).toBeLessThanOrEqual(width);
});

test("a blocked run reads as blocked without colour, down to 20 columns", () => {
	for (const width of [20, 80]) {
		const text = bandRows(snap({ phase: "blocked" }), null, false, width).join("\n");
		expect(text).toContain("blocked");
		expect(text).not.toContain("research 1/");
		expect(text).not.toContain("▸ research");
	}
});

/** The band wired to a hand-driven live feed; `rows` is what the widget last set would draw. */
function mounted(state: any, theme = { fg: (_: string, text: string) => text }) {
	const handlers: Record<string, any> = {};
	let paint: (s: any) => void = () => {};
	let widget: any;
	const live = { current: () => state, subscribe: (cb: any) => ((paint = cb), () => {}), startLive() {}, stopLive() {} };
	const ctx = { ui: { setWidget: (_: string, value: unknown) => (widget = value) } };
	registerBand({ on: (name, fn) => void (handlers[name] = fn) }, {} as any, { gates: { refresh() {}, read: () => null } as any, live });
	handlers.session_start({}, ctx);
	return { poll: () => paint(state), rows: (width = 80): string[] => (widget ? widget({}, theme).render(width) : []) };
}

test("a render that throws shows one line naming the band", () => {
	const themed = mounted(snap(), { fg: () => { throw new Error("theme gone"); } });
	expect(themed.rows()).toEqual(["atlas band: render failed"]);
	expect(visibleWidth(themed.rows(10)[0]!)).toBeLessThanOrEqual(10);
	// bad data fails while the band decides what to draw, before there is a widget
	expect(mounted(snap({ todos: null })).rows()).toEqual(["atlas band: render failed"]);
});

test("a lost footer hands its header warning to the band, never both", async () => {
	const { registerContract } = await import("./contract.ts");
	const { registerFooter } = await import("./footer.ts");
	const on: Record<string, any> = {};
	registerContract({ on: (name: string, fn: any) => (on[name] = fn) } as any);
	on.session_start({});
	const session = { getCwd: () => "/x", getSessionName: () => undefined, getSessionId: () => "s1", getLeafId: () => "l1", getEntries: () => [], getBranch: () => [] };
	const footer: Record<string, any> = {};
	let factory: any;
	registerFooter({ on: (name, fn) => void (footer[name] = fn) }, { getThinkingLevel: () => "off" } as any);
	await footer.session_start({}, { cwd: "/x", sessionManager: session, getContextUsage: () => undefined, ui: { setFooter: (f: unknown) => (factory = f) } });
	const data = { getGitBranch: () => null, getAvailableProviderCount: () => 1, getExtensionStatuses: () => new Map(), onBranchChange: () => () => {} };
	const component = factory({ requestRender() {} }, { fg: (_: string, t: string) => t }, data);
	const idle = snap({ todos: [], squad: [], phaseSource: "default", counts: { done: 0, total: 0 } });
	const band = mounted(idle);
	await Bun.sleep(0); // the band loads the contract module on its own
	process.env.ATLAS_GATE_HEADER = "off"; // otherwise Atlas adds the header itself and nothing is missing
	try {
		on.message_end({ message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text: "no header" }] } }, { cwd: "/x", sessionManager: session });
		const warned = () => (band.poll(), band.rows().join("\n"));
		expect(warned()).toContain("! header missing"); // set but never rendered
		expect(component.render(80).join("\n")).toContain("header missing");
		expect(warned()).not.toContain("header"); // on screen: once is enough
		component.dispose(); // another extension called setFooter
		expect(warned()).toContain("! header missing");
	} finally {
		delete process.env.ATLAS_GATE_HEADER;
		on.session_start({});
	}
});
