import { afterAll, expect, mock, spyOn, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as tuiStub from "./tui-stub.ts";

// Pi ships pi-tui; this repo has no node_modules, so stand in for the two helpers the overlay uses.
const KEYS: Record<string, string> = { right: "\x1b[C", left: "\x1b[D", up: "\x1b[A", down: "\x1b[B", tab: "\t", "shift+tab": "\x1b[Z", escape: "\x1b", q: "q", "ctrl+c": "\x03" };
const plain = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");
mock.module("@earendil-works/pi-tui", () => ({
	...tuiStub,
	matchesKey: (data: string, id: string) => data === KEYS[id],
	truncateToWidth: (s: string, w: number) => (Array.from(plain(s)).length <= w ? s : Array.from(plain(s)).slice(0, w).join("")),
}));

// The suite may itself run inside a worker, where the overlay is off.
delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_OVERLAY;
delete process.env.ATLAS_PROJECT_ROOT;

const { registerOverlay } = await import("./overlay.ts");
const { SnapshotBuilder } = await import("../plugins/atlas/mod/data/snapshot.ts");
const live = await import("./live.ts");

const work = mkdtempSync(join(tmpdir(), "atlas-pi-overlay-"));
mkdirSync(join(work, ".atlas", ".run"), { recursive: true });
writeFileSync(join(work, ".atlas", ".run", "todos.json"), JSON.stringify({ items: [{ id: "1", content: "T1 wire the overlay", status: "in_progress", session_id: "s1", origin: "session" }] }));
afterAll(() => {
	live.stopLive();
	rmSync(work, { recursive: true, force: true });
});

function host(mode = "tui", rows = 30) {
	const commands: Record<string, any> = {};
	const shortcuts: Record<string, any> = {};
	const events: Record<string, any> = {};
	let component: any;
	let opened = 0;
	let closed = 0;
	registerOverlay({ on: (e, h) => void (events[e] = h) }, { registerCommand: (n: string, c: any) => (commands[n] = c), registerShortcut: (k: string, s: any) => (shortcuts[k] = s) } as any);
	const ctx = {
		mode,
		cwd: work,
		sessionManager: { getSessionId: () => "s1" },
		getContextUsage: () => undefined,
		ui: {
			custom: (factory: any, options: any) =>
				new Promise<void>((resolve) => {
					opened++;
					expect(options.overlay).toBe(true);
					component = factory({ requestRender() {}, terminal: { rows } }, {}, {}, () => {
						closed++;
						resolve();
					});
				}),
		},
	};
	return { commands, shortcuts, events, ctx, component: () => component, counts: () => ({ opened, closed }) };
}
const tick = () => new Promise((r) => setTimeout(r, 20));
async function until(ok: () => boolean) {
	for (let i = 0; i < 200 && !ok(); i++) await tick();
}

test("registers the command and the shortcut, and stays silent outside the TUI", async () => {
	const h = host("print");
	expect(Object.keys(h.commands)).toEqual(["atlas-panel"]);
	expect(Object.keys(h.shortcuts)).toEqual(["ctrl+alt+a"]);
	await h.commands["atlas-panel"].handler("", h.ctx);
	expect(h.counts().opened).toBe(0);
});

test("one overlay at a time, fits every width, switches tabs, scrolls and closes", async () => {
	const h = host();
	const first = h.commands["atlas-panel"].handler("", h.ctx);
	const second = h.shortcuts["ctrl+alt+a"].handler(h.ctx);
	await until(() => !!h.component() && !!live.current());
	await second;
	expect(h.counts().opened).toBe(1);
	const c = h.component();
	for (const width of [20, 80, 200]) {
		for (const line of c.render(width)) expect(Array.from(plain(line)).length).toBeLessThanOrEqual(width);
	}
	const text = () => plain(c.render(80).join("\n"));
	expect(text()).toContain("wire the overlay");
	const views = new Set([text()]);
	for (let i = 0; i < 3; i++) {
		c.handleInput(KEYS.tab);
		views.add(text());
		expect(text()).not.toContain("unavailable");
		expect(text()).not.toMatch(/Message the lead|to the lead below/);
	}
	expect(views.size).toBe(4);
	// three tabs on from status is health, which once drew no body
	await until(() => text().includes("HEALTH")); // once the gate script has answered
	expect(text()).toContain("HEALTH");
	c.handleInput(KEYS.down);
	c.handleInput(KEYS.up);
	c.handleInput("q");
	await first;
	expect(h.counts()).toEqual({ opened: 1, closed: 1 });

	// reopens after closing, and session_shutdown closes it
	const again = h.commands["atlas-panel"].handler("", h.ctx);
	await until(() => h.counts().opened === 2);
	h.events.session_shutdown({}, h.ctx);
	await again;
	expect(h.counts()).toEqual({ opened: 2, closed: 2 });
});

test("escape codes in todo text never reach the terminal", async () => {
	writeFileSync(join(work, ".atlas", ".run", "todos.json"), JSON.stringify({ items: [{ id: "1", content: "\x1b[2J\x1b]52;c;ZXZpbA==\x07" + "T1 evil", status: "in_progress", session_id: "s1", origin: "session" }] }));
	live.stopLive();
	const h = host();
	const done = h.commands["atlas-panel"].handler("", h.ctx);
	await until(() => !!h.component() && !!live.current()?.todos.some((t: any) => t.content.includes("evil")));
	const c = h.component();
	let all = "";
	for (let i = 0; i < 4; i++) {
		all += c.render(80).join("\n");
		c.handleInput(KEYS.tab);
	}
	expect(all).toContain("evil");
	expect(all).not.toMatch(/\x1b\[2J|\x1b\]|[\x07\x9b]/);
	c.handleInput("q");
	await done;
});

const mouse = (type: string, at: object = {}) => ({ type, button: "left", x: 0, y: 0, ...at });

test("the wheel scrolls and a click on a tab name switches to it", async () => {
	const items = Array.from({ length: 30 }, (_, i) => ({ id: String(i), content: `T${i} item`, status: "in_progress", session_id: "s1", origin: "session" }));
	writeFileSync(join(work, ".atlas", ".run", "todos.json"), JSON.stringify({ items }));
	live.stopLive();
	const h = host("tui", 14);
	const done = h.commands["atlas-panel"].handler("", h.ctx);
	await until(() => !!h.component() && !!live.current()?.todos.length);
	const c = h.component();
	const lines = () => c.render(80).map(plain) as string[];
	const hint = () => lines().at(-2)!; // above the box
	expect(hint()).toMatch(/ 1-\d+\//);
	expect(c.handleMouse?.(mouse("wheel", { button: "none", wheelDelta: 3 }))).toEqual({ handled: true });
	expect(hint()).toMatch(/ 4-\d+\//);
	c.handleMouse(mouse("wheel", { button: "none", wheelDelta: -3 }));
	expect(hint()).toMatch(/ 1-\d+\//);

	const before = lines().join("\n");
	c.handleInput(KEYS.tab);
	const gates = lines().join("\n");
	c.handleInput(KEYS["shift+tab"]);
	const y = lines().findIndex((l) => l.includes("gates") && l.includes("channel"));
	const x = lines()[y]!.indexOf("gates");
	// pi-tui sends a click only after the press was taken
	expect(c.handleMouse(mouse("press", { x, y }))).toEqual({ handled: true });
	expect(c.handleMouse(mouse("click", { x, y }))).toEqual({ handled: true });
	expect(lines().join("\n")).toBe(gates);
	expect(gates).not.toBe(before);
	expect(c.handleMouse(mouse("click", { x, y: y + 3 }))).toBeUndefined();
	c.handleInput("q");
	await done;
});

test("a panel that cannot open tells the owner", async () => {
	const h = host();
	const said: [string, string][] = [];
	Object.assign(h.ctx.ui, {
		custom: () => Promise.reject(new Error("no room")),
		notify: (m: string, level: string) => said.push([m, level]),
	});
	await h.commands["atlas-panel"].handler("", h.ctx);
	expect(said).toEqual([["atlas panel could not open: no room", "error"]]);
});

test("a failing poll shows how old the state is until a poll succeeds", async () => {
	live.stopLive();
	const h = host();
	const done = h.commands["atlas-panel"].handler("", h.ctx);
	await until(() => !!h.component() && !!live.current());
	const c = h.component();
	const text = () => plain(c.render(80).join("\n"));
	expect(text()).not.toContain("state is");
	const broken = spyOn(SnapshotBuilder.prototype, "build").mockRejectedValue(new Error("disk\n\x1b[2Jgone"));
	try {
		await until(() => text().includes("state is"));
		expect(text()).toMatch(/state is \d+s old: disk gone/);
		expect(c.render(80).length).toBeLessThanOrEqual(25);
	} finally {
		broken.mockRestore();
	}
	await until(() => !text().includes("state is"));
	expect(text()).not.toContain("state is");
	c.handleInput("q");
	await done;
}, 15_000);
