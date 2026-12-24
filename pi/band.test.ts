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
