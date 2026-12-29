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

const { barRow, registerMoves } = await import("./moves.ts");
const { barOf, missingAlong, momentOf, movesOf, readBoard, readCustom, readGit } = await import("./move-data.ts");
type Habits = import("./move-data.ts").Habits;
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
const gitFacts = { changed: 2, branch: "feature", merged: ["old-work"], trees: [], github: true, ahead: 0, conflicts: [] };
const ready = (f: ReturnType<typeof facts>) => movesOf(f).filter((m) => !m.off).map((m) => m.label);

test("reads the repository", async () => {
	expect(await readGit(repo)).toEqual({ changed: 1, files: ["new.txt"], branch: "feature", merged: ["old-work"], trees: [], github: true, ahead: 0, conflicts: [], release: { tag: "v1.0.0", commits: 1, files: ["package.json"] } });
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

function harness(env: Record<string, string> = {}, habits?: Habits) {
	const all: Record<string, ((e: unknown, ctx: any) => unknown)[]> = {};
	const handlers: Record<string, (e: unknown, ctx: any) => unknown> = {};
	const on = (name: string, handler: (e: any, ctx: any) => unknown) => {
		(all[name] ??= []).push(handler);
		handlers[name] = async (e, at) => {
			for (const one of all[name]!) await one(e, at);
		};
	};
	const told: any[] = [];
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
	registerMoves({ on }, pi as never, async (_root, notes) => {
		told.push(...notes);
		return habits;
	});
	for (const key of Object.keys(env)) delete process.env[key];
	return {
		handlers, sent, told, commands, shortcuts, ctx,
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
	await h.fire("agent_start");
	expect(h.widget()).toBeUndefined();
	setBoard({ push: { cause: "c", fix: "f" } });
	expect(h.widget()).toBeUndefined();
	await h.fire("agent_settled");
	expect(plain(h.widget().render(100)[0])).toContain("Fix push");
	await h.fire("session_shutdown");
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
	// the ones with nothing to send are last
	for (let i = 0; i < 20; i++) h.overlay().handleInput(KEYS.down!);
	h.overlay().handleInput("\r");
	expect(plain(h.overlay().render(100).join("\n"))).toContain("Cannot send: ");
	for (let i = 0; i < 20; i++) h.overlay().handleInput(KEYS.up!);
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

// ---------- what was learned ----------
const none: Habits = { rates: {}, asks: [], words: {}, project: { checks: [], along: [], branch: "", commit: "" } };
const dirty = { git: { ...gitFacts, files: ["pi/a.ts", "x"] }, edited: true };
const labels = (patch: object) => barOf(movesOf(facts(patch) as never)).map((m) => m.id);

test("the moment decides which use counts, and use decides the order", () => {
	setBoard({ proof: { state: "proven", files: ["pi/a.ts"], check: "t" }, asks: [{ id: 1, text: "t", at: 0, done: false }] });
	expect(momentOf(facts(dirty) as never)).toBe("to-commit");
	expect(labels(dirty).slice(0, 2)).toEqual(["finish", "commit"]);
	expect(labels({ ...dirty, habits: { ...none, rates: { "to-commit": { commit: [9, 10], finish: [0, 3] } } } }).slice(0, 2)).toEqual(["commit", "finish"]);
	// use at another moment says nothing about this one
	expect(labels({ ...dirty, habits: { ...none, rates: { quiet: { commit: [9, 10] } } } }).slice(0, 2)).toEqual(["finish", "commit"]);
});

test("a button nobody uses leaves the row, never the one that asks for proof or says what is broken", () => {
	setBoard({ proof: { state: "unproven", files: ["pi/a.ts"], check: "" }, asks: [{ id: 1, text: "t", at: 0, done: false }] });
	const rates = { unproven: { finish: [0, 12], prove: [0, 50], commit: [1, 12] } } as Habits["rates"];
	const moves = movesOf(facts({ ...dirty, habits: { ...none, rates } }) as never);
	expect(moves.find((m) => m.id === "finish")).toMatchObject({ state: "resting", learned: "Not used in the last 12 times it was here, so it left the row." });
	expect(barOf(moves).map((m) => m.id)).toEqual(["prove", "clean", "commit", "alerts"]);
	setBoard({ push: { cause: "c", fix: "f" } });
	expect(labels({ ...dirty, habits: { ...none, rates: { "push-failed": { "fix-push": [0, 99] } } } })[0]).toBe("fix-push");
});

test("the text names what this project uses, and what the owner keeps adding comes after the button's own words", () => {
	setBoard({ proof: { state: "proven", files: ["pi/a.ts"], check: "bun test ./pi/a.test.ts" } });
	const project: Habits["project"] = {
		checks: [{ cmd: "bun test ./pi", kind: "test", secs: 14, whole: false }, { cmd: "scripts/gate.sh full", kind: "test", secs: 449, whole: true }],
		along: [{ when: "pi/", also: "pi/README.md", n: 9, of: 10 }], branch: "develop", commit: "fix(pi): keep the row",
	};
	const at = (patch: object) => movesOf(facts({ ...dirty, ...patch }) as never);
	const text = (moves: ReturnType<typeof at>, id: string) => moves.find((m) => m.id === id)!;
	const moves = at({ habits: { ...none, project } });
	for (const part of ["`bun test ./pi`", "`scripts/gate.sh full`", "`develop`", "`fix(pi): keep the row`", "`pi/README.md` changed in 9 of the last 10 commits"]) expect(text(moves, "commit").text).toContain(part);
	expect(text(moves, "along")).toMatchObject({ label: "Update README.md", state: "ready" });
	expect(text(moves, "check")).toMatchObject({ label: "Full check (7m)", state: "ready" });
	expect(text(moves, "check").text).toContain("in the background");
	expect(missingAlong(facts({ ...dirty, git: { ...dirty.git, files: ["pi/a.ts", "pi/README.md"] }, habits: { ...none, project } }) as never)).toEqual([]);
	const mine = text(at({ habits: { ...none, project, words: { commit: "Update the changelog too." } } }), "commit").text;
	expect(mine).toStartWith("Commit and push this work.");
	expect(mine).toEndWith("\nWhat I usually add to this: Update the changelog too.");
	expect(mine).toContain("Never commit or push to main");
});

test("commits the remote lacks, and files in conflict", () => {
	const git = { ...gitFacts, changed: 0, files: [], ahead: 2 };
	expect(movesOf(facts({ git }) as never)[0]).toMatchObject({ id: "push", label: "Push 2 commits" });
	expect(movesOf(facts({ git: { ...git, branch: "main" } }) as never).find((m) => m.id === "push")!.off).toBe("this branch is yours to push");
	const stopped = movesOf(facts({ git: { ...gitFacts, conflicts: ["a.ts"] } }) as never);
	expect([stopped[0]!.id, stopped.find((m) => m.id === "commit")!.off]).toEqual(["conflicts", "there are conflicts"]);
});

test("a request the owner keeps typing is a button at the moment they type it", () => {
	const ask = { id: "learned:a", label: "Update the docs", text: "update the docs please", moments: { "to-commit": 3 }, times: 3, everywhere: false };
	setBoard({ proof: { state: "proven", files: ["pi/a.ts"], check: "t" } });
	const habits = { ...none, asks: [ask, { ...ask, id: "learned:b", everywhere: true, moments: { quiet: 4 } }] };
	const moves = movesOf(facts({ ...dirty, habits }) as never);
	expect(moves.find((m) => m.id === "learned:a")).toMatchObject({ state: "ready", source: "learned", about: "you asked this 3 times here" });
	expect(moves.find((m) => m.id === "learned:b")).toMatchObject({ state: "resting", source: "everywhere" });
});

test("what is shown, used, typed and rewritten is told, nothing is sent by itself", async () => {
	const h = harness();
	await h.fire("session_start");
	h.handlers.tool_result!({ toolName: "edit", isError: false }, h.ctx);
	await h.fire("agent_settled");
	const line = plain(h.widget().render(100)[0]);
	h.widget().handleMouse(mouse(line.indexOf("Commit and push"), { shift: true }));
	await h.handlers.input!({ source: "extension", text: "not theirs" }, h.ctx);
	await h.handlers.input!({ source: "interactive", text: "/moves" }, h.ctx);
	await h.handlers.input!({ source: "interactive", text: "commit it my way" }, h.ctx);
	h.widget().handleMouse(mouse(line.indexOf("Commit and push")));
	await h.fire("session_shutdown");
	expect(h.sent.length).toBe(1);
	expect(h.told.filter((n) => n.k !== "shown")).toEqual([{ k: "typed", moment: "to-commit", text: "commit it my way", can: ["commit", "release", "clean", "alerts"], from: "commit", base: expect.stringContaining("Commit and push this work.") }, { k: "used", moment: "to-commit", id: "commit" }]);
	expect(h.told.findLast((n) => n.k === "shown")).toMatchObject({ moment: "to-commit", ids: expect.arrayContaining(["commit"]) });
});
