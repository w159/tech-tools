import { afterAll, beforeEach, expect, mock, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as tuiStub from "./tui-stub.ts";

const KEYS: Record<string, string> = { right: "\x1b[C", left: "\x1b[D", up: "\x1b[A", down: "\x1b[B", tab: "\t", "shift+tab": "\x1b[Z", enter: "\r", escape: "\x1b", "ctrl+c": "\x03" };
mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub, matchesKey: (data: string, id: string) => data === (KEYS[id] ?? id) }));

// The suite may itself run inside a worker, where the bar is off.
delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_MOVES;

const { movesOf, barRow, readCustom, readGit, readBoard, registerMoves } = await import("./moves.ts");
const { setBoard, resetBoard } = await import("./kit.ts");

const dir = mkdtempSync(join(tmpdir(), "moves-"));
const saved = { agent: process.env.PI_CODING_AGENT_DIR, root: process.env.ATLAS_PROJECT_ROOT };
process.env.PI_CODING_AGENT_DIR = dir;
delete process.env.ATLAS_PROJECT_ROOT;
afterAll(() => {
	rmSync(dir, { recursive: true, force: true });
	for (const [key, value] of [["PI_CODING_AGENT_DIR", saved.agent], ["ATLAS_PROJECT_ROOT", saved.root]] as const) {
		if (value === undefined) delete process.env[key];
		else process.env[key] = value;
	}
	resetBoard();
});
beforeEach(() => resetBoard());

const run = (cwd: string, ...args: string[]) => execFileSync("git", ["-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", ...args], { cwd, stdio: "pipe" });
const repo = join(dir, "repo");
mkdirSync(repo);
run(repo, "init", "-b", "main");
writeFileSync(join(repo, "package.json"), '{"version":"1.0.0"}');
writeFileSync(join(repo, "CHANGELOG.md"), "# Changes\n");
run(repo, "add", ".");
run(repo, "commit", "-m", "one");
run(repo, "tag", "v1.0.0");
run(repo, "branch", "old-work");
run(repo, "checkout", "-b", "feature");
run(repo, "commit", "--allow-empty", "-m", "two");
run(repo, "remote", "add", "origin", "git@github.com:o/r.git");
writeFileSync(join(repo, "new.txt"), "x");

const plain = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "");
const facts = (patch = {}) => ({ todos: [] as string[], notes: [] as string[], custom: [], ...patch });
const gitFacts = { changed: 2, branch: "feature", merged: ["old-work"], trees: [], github: true };
const ready = (f: ReturnType<typeof facts>) => movesOf(f).filter((m) => !m.off).map((m) => m.label);

test("reads the repository", async () => {
	expect(await readGit(repo)).toEqual({ changed: 1, files: ["new.txt"], branch: "feature", merged: ["old-work"], trees: [], github: true, release: { tag: "v1.0.0", commits: 1, files: ["package.json"] } });
	expect(await readGit(dir)).toBeUndefined();
});

test("shows a move only when there is something to do", () => {
	expect(ready(facts())).toEqual([]);
	setBoard({ proof: { state: "failed", files: ["a.ts"], check: "bun test" }, push: { cause: "rejected", fix: "pull first" }, asks: [{ id: 1, text: "add the thing", at: 0, done: false }] });
	const moves = movesOf(facts({ git: gitFacts }));
	expect(ready(facts({ git: gitFacts }))).toEqual(["Fix push", "Prove it", "Finish the rest", "Clean up branches", "Security alerts"]);
	expect(moves.find((m) => m.label === "Commit and push")?.off).toBe("the last check failed");
	expect(moves.find((m) => m.label === "Finish the rest")?.text).toContain("- add the thing");
	expect(moves.find((m) => m.label === "Fix push")?.text).toContain("rejected");
});

test("commit leaves the bar when every change predates the session, and /moves says why", () => {
	const git = { ...gitFacts, files: ["b", "a"] };
	const commit = (patch = {}) => movesOf(facts({ git, before: ["a", "b"], ...patch })).find((m) => m.label === "Commit and push")!;
	const inBar = (m: ReturnType<typeof commit>) => plain(barRow([m], 100, tuiStub.visibleWidth, () => {}, () => {}).line).includes("Commit and push");
	expect([commit().off, commit().quiet, inBar(commit())]).toEqual([undefined, true, false]);
	expect(commit().about).toContain("before this session");
	for (const patch of [{ edited: true }, { before: ["a"] }, { before: undefined }]) expect(inBar(commit(patch))).toBe(true);
	setBoard({ proof: { state: "proven", files: ["a"], check: "t" } });
	expect(inBar(commit())).toBe(true);
});

test("commit names the branch; prove it prefers proof.ts and falls back", () => {
	setBoard({ proof: { state: "unproven", files: ["a.ts"], check: "" } });
	const text = (label: string, extra = {}) => movesOf(facts({ git: gitFacts, ...extra })).find((m) => m.label === label)!.text;
	expect(text("Commit and push")).toContain('"feature"');
	expect(text("Commit and push")).toContain("Never commit or push to main, master or production");
	expect(text("Prove it")).toContain("- a.ts");
	expect(text("Prove it", { reminder: () => "own reminder" })).toBe("own reminder");
	const broken = () => {
		throw new Error("x");
	};
	expect(text("Prove it", { reminder: broken })).toContain("- a.ts");
});

test("row fits 60, 100 and 160 columns, keeps the most urgent and 'more', and clicks", () => {
	setBoard({ proof: { state: "unproven", files: ["a.ts"], check: "" }, push: { cause: "c", fix: "f" }, asks: [{ id: 1, text: "t", at: 0, done: false }] });
	const moves = movesOf(facts({ git: gitFacts, notes: ["advisor[x] y"] }));
	for (const width of [20, 60, 100, 160]) {
		const sent: string[] = [];
		let more = 0;
		const drawn = barRow(moves, width, tuiStub.visibleWidth, (m) => sent.push(m.label), () => more++);
		const line = plain(drawn.line);
		expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
		expect(line).toContain("more");
		if (width < 60) continue;
		drawn.click(line.indexOf("Fix push"));
		drawn.click(line.indexOf("more"));
		expect([sent, more]).toEqual([["Fix push"], 1]);
		// five moves and no sixth
		expect(line).not.toContain("Clean up");
	}
});

test("own moves: bad entries are dropped and reported once", () => {
	const at = join(dir, "custom");
	mkdirSync(at);
	expect(readCustom(at)).toEqual({ custom: [] });
	writeFileSync(join(at, "atlas-moves.json"), JSON.stringify([{ label: "Ship\n it", text: "ship", ink: "pink" }, { label: "no text" }, { label: "a", text: "b", ink: "nope" }, null]));
	const read = readCustom(at);
	expect(read.custom).toEqual([{ label: "Ship it", text: "ship", ink: "pink" }]);
	expect(read.bad).toContain("3 bad entries");
	writeFileSync(join(at, "atlas-moves.json"), "{");
	expect(readCustom(at).bad).toContain("ignored");
});

test("open todos and this session's advisor notes come from the board", () => {
	const at = join(dir, "boarded");
	mkdirSync(join(at, ".atlas", ".run"), { recursive: true });
	const item = (content: string, extra = {}) => ({ content, status: "pending", session_id: "s", origin: "manual", ...extra });
	writeFileSync(join(at, ".atlas", ".run", "todos.json"), JSON.stringify({ items: [item("do it"), item("done", { status: "completed" }), item("advisor[a] look", { origin: "advisor" }), item("advisor[a] old", { origin: "advisor", session_id: "other" })] }));
	expect(readBoard(at, "s")).toEqual({ todos: ["do it"], notes: ["advisor[a] look"] });
});

function harness(env: Record<string, string> = {}) {
	const handlers: Record<string, (e: unknown, ctx: any) => unknown> = {};
	const sent: unknown[][] = [];
	const commands: Record<string, any> = {};
	const shortcuts: Record<string, any> = {};
	let widget: any;
	let editor = "";
	let overlay: any;
	let idle = true;
	const ctx = {
		mode: "tui",
		cwd: repo,
		isIdle: () => idle,
		sessionManager: { getSessionId: () => "s" },
		ui: {
			setWidget: (_key: string, factory: any) => (widget = factory?.({}, undefined)),
			notify: () => {},
			getEditorText: () => editor,
			setEditorText: (text: string) => (editor = text),
			custom: (factory: any) => new Promise((resolve) => (overlay = factory({ terminal: { rows: 40 }, requestRender() {} }, undefined, undefined, resolve))),
		},
	};
	const pi = {
		sendUserMessage: (...args: unknown[]) => sent.push(args),
		registerCommand: (name: string, c: any) => (commands[name] = c),
		registerShortcut: (key: string, s: any) => (shortcuts[key] = s),
	};
	Object.assign(process.env, env);
	registerMoves({ on: (name, handler) => (handlers[name] = handler) }, pi as never);
	for (const key of Object.keys(env)) delete process.env[key];
	return {
		handlers, sent, commands, shortcuts, ctx,
		widget: () => widget,
		editor: () => editor,
		type: (text: string) => (editor = text),
		overlay: () => overlay,
		busy: () => (idle = false),
		fire: (name: string) => handlers[name]?.({}, ctx),
	};
}
const mouse = (x: number, extra = {}) => ({ type: "click", button: "left", x, y: 0, shift: false, clickCount: 1, ...extra }) as never;

test("off by the knob and in workers", () => {
	for (const env of [{ ATLAS_PI_MOVES: "off" }, { ATLAS_PI_WORKER: "1" }] as Record<string, string>[]) {
		const h = harness(env);
		expect([Object.keys(h.handlers), Object.keys(h.commands)]).toEqual([[], []]);
	}
});

test("row: click sends, shift or right click edits, gone while busy", async () => {
	const h = harness();
	await h.fire("session_start");
	// new.txt was dirty before the session and nothing was edited
	expect(h.widget() ? plain(h.widget().render(100)[0]) : "").not.toContain("Commit and push");
	writeFileSync(join(repo, "later.txt"), "y");
	await h.fire("agent_settled");
	const line = plain(h.widget().render(100)[0]);
	rmSync(join(repo, "later.txt"));
	const x = line.indexOf("Commit and push");
	expect(x).toBeGreaterThan(0);
	expect(h.widget().handleMouse(mouse(x, { type: "press" }))).toEqual({ handled: true });
	h.widget().handleMouse(mouse(x));
	h.widget().handleMouse(mouse(x, { clickCount: 2 }));
	expect(h.sent.length).toBe(1);
	expect(h.sent[0]![0]).toContain('"feature"');
	h.type("draft");
	h.widget().handleMouse(mouse(x, { shift: true }));
	h.widget().handleMouse(mouse(x, { button: "right" }));
	expect(h.editor().startsWith("draft\nCommit and push")).toBe(true);
	expect(h.sent.length).toBe(1);
	h.fire("agent_start");
	expect(h.widget()).toBeUndefined();
	setBoard({ push: { cause: "c", fix: "f" } });
	expect(h.widget()).toBeUndefined();
	await h.fire("agent_settled");
	expect(plain(h.widget().render(100)[0])).toContain("Fix push");
	h.fire("session_shutdown");
	expect(h.widget()).toBeUndefined();
});

test("an edit to an already dirty file puts commit on the bar", async () => {
	const h = harness();
	await h.fire("session_start");
	h.handlers.tool_result!({ toolName: "edit", isError: false }, h.ctx);
	await h.fire("agent_settled");
	expect(plain(h.widget().render(100)[0])).toContain("Commit and push");
});

test("list: keys and mouse send or edit, unavailable says why, busy queues", async () => {
	const h = harness();
	await h.fire("session_start");
	expect(Object.keys(h.shortcuts)).toEqual(["ctrl+alt+m"]);
	let done = h.commands.moves.handler("", h.ctx);
	await Bun.sleep(0);
	for (const width of [60, 100, 160]) for (const line of h.overlay().render(width)) expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
	// opens on the first move that can be sent; the ones above have nothing to send
	for (let i = 0; i < 4; i++) h.overlay().handleInput(KEYS.up!);
	h.overlay().handleInput("\r");
	expect(plain(h.overlay().render(100).join("\n"))).toContain("Cannot send: no failed push");
	for (let i = 0; i < 4; i++) h.overlay().handleInput(KEYS.down!);
	h.busy();
	h.overlay().handleInput("\r");
	await done;
	expect(h.sent[0]![1]).toEqual({ deliverAs: "followUp" });

	done = h.shortcuts["ctrl+alt+m"].handler(h.ctx);
	await Bun.sleep(0);
	const lines = h.overlay().render(100).map(plain);
	const at = (text: string) => lines.findIndex((l: string) => l.includes(text));
	// framed: the overlay takes screen coordinates of the box
	h.overlay().handleMouse(mouse(10, { y: at("Commit and push") }));
	const buttons = at("e edit");
	h.overlay().handleMouse(mouse(lines[buttons]!.indexOf("e edit"), { y: buttons }));
	await done;
	expect(h.editor()).toStartWith("Commit and push");
	expect(h.sent.length).toBe(1);
});
