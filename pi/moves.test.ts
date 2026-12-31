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
// Drawn the same whatever terminal runs the tests.
delete process.env.NO_COLOR;
process.env.ATLAS_GLYPHS = "off";

const { barRow, fitting, offersFor, registerMoves } = await import("./moves.ts");
const { answersOf, RESCUE } = await import("./answers.ts");
const { barOf, missingAlong, momentOf, movesOf, readBoard, readCustom, readGit } = await import("./move-data.ts");
type Habits = import("./move-data.ts").Habits;
const { setBoard, resetBoard } = await import("./kit.ts");
const { can } = await import("./look.ts");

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
beforeEach(() => {
	can(process.env);
	resetBoard();
});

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
	expect(await readGit(repo)).toEqual({ changed: 1, files: ["new.txt"], branch: "feature", merged: ["old-work"], trees: [], github: true, ahead: 0, conflicts: [], release: { tag: "v1.0.0", commits: 1, files: ["package.json"], logs: ["CHANGELOG.md"] }, work: { files: [], tested: false, last: "two" } });
	expect(await readGit(dir)).toBeUndefined();
});

test("shows a move only when there is something to do", () => {
	expect(ready(facts())).toEqual([]);
	setBoard({ proof: { state: "failed", files: ["a.ts"], check: "bun test" }, push: { cause: "rejected", fix: "pull first" }, asks: [{ id: 1, text: "add the thing", at: 0, done: false }] });
	const moves = movesOf(facts({ git: gitFacts }));
	expect(ready(facts({ git: gitFacts }))).toEqual(["Fix push", "Prove it", "Finish the rest", "Clean up branches", "Security alerts"]);
	expect(moves.find((m) => m.id === "review")?.off).toBe("something is broken, that comes first");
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

test("row fits 60, 100 and 160 columns, keeps the most urgent and 'More', and clicks", () => {
	setBoard({ proof: { state: "unproven", files: ["a.ts"], check: "" }, push: { cause: "c", fix: "f" }, asks: [{ id: 1, text: "t", at: 0, done: false }] });
	const moves = movesOf(facts({ git: gitFacts, notes: ["advisor[x] y"] }));
	for (const width of [20, 60, 100, 160]) {
		const sent: string[] = [];
		let more = 0;
		const drawn = barRow(moves, width, tuiStub.visibleWidth, (m) => sent.push(m.label), () => more++);
		const line = plain(drawn.line);
		expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
		expect(line).toContain("More");
		if (width < 60) continue;
		drawn.click(line.indexOf("Fix push"));
		drawn.click(line.indexOf("More"));
		expect([sent, more]).toEqual([["Fix push"], 1]);
		// five moves and no sixth
		expect(line).not.toContain("Clean up");
	}
});

test("with icons the row has round ends, fits, and each button acts from end to end", () => {
	can({ TERM_PROGRAM: "ghostty", TERM: "xterm-ghostty" });
	const moves = movesOf(facts({ git: gitFacts }));
	for (const width of [20, 60, 100, 160]) {
		const sent: string[] = [];
		const drawn = barRow(moves, width, tuiStub.visibleWidth, (m) => sent.push(m.label), () => sent.push("More"));
		const line = plain(drawn.line);
		expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
		expect(line).toContain("\ue0b6\uf141  More\ue0b4");
		for (const [drawnAs, label] of line.matchAll(/\ue0b6(?:\uf141  )?([^\ue0b4]+)\ue0b4/g)) {
			const from = line.indexOf(drawnAs);
			sent.length = 0;
			for (const x of [from, from + 1, from + drawnAs.length - 1]) expect(drawn.click(x)).toBe(true);
			expect(sent).toEqual([label!, label!, label!]);
			expect(drawn.click(from - 1)).toBe(false);
		}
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
	writeFileSync(join(at, ".atlas", ".run", "todos.json"), JSON.stringify({ items: [item("do it"), item("from before", { origin: "carried" }), item("done", { status: "completed" }), item("advisor[a] look", { origin: "advisor" }), item("advisor[a] old", { origin: "advisor", session_id: "other" })] }));
	expect(readBoard(at, "s")).toEqual({ todos: ["do it"], notes: ["advisor[a] look"], left: ["from before"] });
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
			setWidget: (_key: string, factory: any) => (widget = factory?.({ requestRender() {} }, undefined)),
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
const mouse = (x: number, extra = {}) => ({ type: "click", button: "left", x, y: 1, shift: false, clickCount: 1, ...extra }) as never;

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
	expect(h.widget() ? plain(h.widget().render(100)[1]) : "").not.toContain("Commit and push");
	writeFileSync(join(repo, "later.txt"), "y");
	await h.fire("agent_settled");
	const line = plain(h.widget().render(100)[1]);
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
	expect(plain(h.widget().render(100)[1])).toContain("Fix push");
	await h.fire("session_shutdown");
	expect(h.widget()).toBeUndefined();
});

test("an edit to an already dirty file puts commit on the bar", async () => {
	const h = harness();
	await h.fire("session_start");
	h.handlers.tool_result!({ toolName: "edit", isError: false }, h.ctx);
	await h.fire("agent_settled");
	expect(plain(h.widget().render(100)[1])).toContain("Commit and push");
});

test("list: what can be sent now, the rest on a click with its reason; keys and mouse send or edit, busy queues", async () => {
	const h = harness();
	await h.fire("session_start");
	expect(Object.keys(h.shortcuts)).toEqual(["ctrl+alt+m"]);
	let done = h.commands.moves.handler("", h.ctx);
	await Bun.sleep(0);
	const screen = (width = 100): string[] => h.overlay().render(width).map(plain);
	const click = (text: string, extra = {}) => {
		const y = screen().findIndex((l) => l.includes(text));
		return h.overlay().handleMouse(mouse(screen()[y]!.indexOf(text), { y, ...extra }));
	};
	for (const width of [60, 100, 160]) for (const line of screen(width)) expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
	expect(screen().join("\n")).not.toContain("no failed push");
	click("Show ");
	expect(screen().join("\n")).toContain("no failed push");
	for (let i = 0; i < 20; i++) h.overlay().handleInput(KEYS.down!); // the ones with nothing to send are last
	h.overlay().handleInput("\r");
	expect(screen().join("\n")).toContain("Nothing to send: ");
	for (let i = 0; i < 20; i++) h.overlay().handleInput(KEYS.up!);
	h.busy();
	h.overlay().handleInput("\r");
	await done;
	expect(h.sent[0]![1]).toEqual({ deliverAs: "followUp" });

	done = h.shortcuts["ctrl+alt+m"].handler(h.ctx);
	await Bun.sleep(0);
	click("Commit and push");
	click("Edit first");
	await done;
	expect(h.editor()).toStartWith("Commit and push");
	expect(h.sent.length).toBe(1);

	done = h.shortcuts["ctrl+alt+m"].handler(h.ctx);
	await Bun.sleep(0);
	click("Close");
	await done;
	expect(h.sent.length).toBe(1);
});

test("a reply that asks puts its answers on the row, and a click sends the one chosen", async () => {
	const h = harness();
	const reply = (text: string) => h.handlers.message_end!({ message: { role: "assistant", content: [{ type: "text", text }] } }, h.ctx);
	await h.fire("session_start");
	await reply("Refunds round per line. Which do you want?\n\n1. One rounding for refunds too\n2. Refunds left as they are");
	await h.fire("agent_settled");
	const line = plain(h.widget().render(120)[1]);
	expect(line).toMatch(/One rounding for refunds too.*Refunds left as they are.*More/);
	expect(line).not.toContain("Finish");
	h.widget().handleMouse(mouse(line.indexOf("Refunds left")));
	expect(h.sent).toEqual([["Option 2: Refunds left as they are"]]);
	h.widget().handleMouse(mouse(line.indexOf("One rounding"), { shift: true }));
	expect([h.editor(), h.sent.length]).toEqual(["Option 1: One rounding for refunds too", 1]);
	await h.fire("agent_start"); // answered: they are gone
	await reply("Done.");
	await h.fire("agent_settled");
	expect(plain(h.widget()?.render(120)[1] ?? "")).not.toContain("Refunds");
	await h.fire("session_shutdown");
});

test("an update that came while Pi runs is a button that loads it, beside the moves", () => {
	const done: string[] = [];
	const row = barRow([], 90, tuiStub.visibleWidth, () => {}, () => {}, [], (a) => done.push(a.text), { label: "Load Atlas 99.0.0", text: "/reload", command: true });
	expect(plain(row.line)).toMatch(/Load Atlas 99\.0\.0 .*More/);
	row.click(plain(row.line).indexOf("Load"));
	expect(done).toEqual(["/reload"]);
	expect(plain(barRow([], 12, tuiStub.visibleWidth, () => {}, () => {}, [], () => {}, { label: "Load Atlas 99.0.0", text: "/reload" }).line)).not.toContain("Load");
});

test("every answer has a button, however narrow the window is", () => {
	const answers = ["One rounding for refunds too", "Refunds left as they are", "Something else entirely"].map((label) => ({ label, text: label }));
	for (const width of [40, 60, 80, 120]) {
		const chosen: string[] = [];
		const drawn = barRow([], width, tuiStub.visibleWidth, () => {}, () => {}, answers, (a) => chosen.push(a.label));
		expect(tuiStub.visibleWidth(plain(drawn.line))).toBeLessThanOrEqual(width);
		for (let x = 0; x < width; x++) if (drawn.hot(x)) drawn.click(x);
		expect(new Set(chosen)).toEqual(new Set(answers.map((a) => a.label)));
	}
});

test("which replies offer answers", () => {
	const options = (text: string) => answersOf(text).map((a) => a.label);
	expect(options("Which one?\n1. **Fast:** no checks\n2. **Safe:** all checks")).toEqual(["Fast", "Safe"]);
	expect(options("1. Keep it\n2. Drop it\n\nWhich do you want?")).toEqual(["Keep it", "Drop it"]);
	expect(options("All green. Should I push it to the branch?")).toEqual(["Yes, go ahead", "No"]);
	for (const none of ["I did:\n1. Read it\n2. Fixed it", "Should I use tabs or spaces?", "What is the port?", "```\nShould I push?\n```", "Is it 1. a\n3. b?", ""]) expect(options(none)).toEqual([]);
	const long = answersOf(`Which?\n1. ${"word ".repeat(20)}\n2. b`)[0]!;
	expect(long.label.length).toBeLessThanOrEqual(30);
	expect(long.text.length).toBeGreaterThan(90);
	expect(answersOf("Which?\n1. a\x1b[2J\n2. b")[0]!.text).toBe("Option 1: a");
	// a question near a list is not always about the list
	for (const none of ["Two things changed:\n1. Totals round once\n2. Refunds have a test\n\nAnything else you want to know?", "Why did it fail?\n1. The cache was stale\n2. The retry ran twice\n\nBoth are fixed.", "What changed?\n1. The cart\n2. The refund"]) expect(options(none)).toEqual([]);
	// Atlas asks with these words, with or without a question mark, and may say why after the options
	expect(options(`**DECISION NEEDED**: where the rounding goes.\n1. In the cart\n2. In the invoice\n\n${"Why it matters. ".repeat(40)}`)).toEqual(["In the cart", "In the invoice"]);
	expect(options("What I did:\n1. Read it\n2. Fixed it\n\nNo DECISION NEEDED from you.")).toEqual([]);
});

// ---------- what was learned ----------
const none: Habits = { rates: {}, asks: [], words: {}, project: { checks: [], along: [], branch: "", commit: "" } };
const dirty = { git: { ...gitFacts, files: ["pi/a.ts", "x"] }, edited: true };
const labels = (patch: object) => barOf(movesOf(facts(patch) as never)).map((m) => m.id);

test("the row fits how the turn ended: nothing to finish when all is done, no commit before a check", () => {
	const ids = (status: any, plan: string[], proof: string) => fitting([{ id: "finish" }, { id: "commit" }, { id: "prove" }] as any, status, plan.map((state) => ({ state })), proof).map((m) => m.id);
	expect(ids("done", ["done", "done"], "proven")).toEqual(["commit", "prove"]);
	expect(ids("done", ["done", "now"], "proven")).toEqual(["finish", "commit", "prove"]);
	expect(ids("done", [], "clean")).toEqual(["finish", "commit", "prove"]);
	expect(ids("done", ["done"], "unproven")).toEqual(["finish", "prove"]);
	expect(ids("blocked", ["now"], "clean")).toEqual(["finish", "prove"]);
});

test("after an error the ways out come first, compacting when the request was too large", () => {
	const labels = (picture: any, answers: any[] = []) => offersFor(answers, picture).map((a) => a.label);
	expect(labels({ status: "failed", next: "Compact the session or pick another model, then send it again." })).toEqual(["Compact the session", "Change model", "Try again"]);
	expect(offersFor([], { status: "failed", next: "Compact the session" }, 9).map((a) => a.label)).toEqual(["Change model", "Try again"]);
	expect(labels({ status: "failed" })).toEqual(["Try again", "Change model"]);
	expect(labels({ status: "done" })).toEqual([]);
	const row = barRow([], 90, tuiStub.visibleWidth, () => {}, () => {}, [RESCUE[1]!, RESCUE[0]!]);
	expect(plain(row.line).trim()).toMatch(/^Compact the session +Try again +More$/);
});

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
	expect(barOf(moves).map((m) => m.id)).toEqual(["prove", "clean", "commit", "review", "alerts"]);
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
	const line = plain(h.widget().render(100)[1]);
	h.widget().handleMouse(mouse(line.indexOf("Commit and push"), { shift: true }));
	await h.handlers.input!({ source: "extension", text: "not theirs" }, h.ctx);
	await h.handlers.input!({ source: "interactive", text: "/moves" }, h.ctx);
	await h.handlers.input!({ source: "interactive", text: "commit it my way" }, h.ctx);
	h.widget().handleMouse(mouse(line.indexOf("Commit and push")));
	await h.fire("session_shutdown");
	expect(h.sent.length).toBe(1);
	expect(h.told.filter((n) => n.k !== "shown")).toEqual([{ k: "typed", moment: "to-commit", text: "commit it my way", can: ["commit", "release", "clean", "review", "alerts"], from: "commit", base: expect.stringContaining("Commit and push this work.") }, { k: "used", moment: "to-commit", id: "commit" }]);
	expect(h.told.findLast((n) => n.k === "shown")).toMatchObject({ moment: "to-commit", ids: expect.arrayContaining(["commit"]) });
});

// ---------- the usual tasks, about this project's work ----------
const work = { files: [{ path: "src/big.ts", lines: 640 }, { path: "src/small.ts", lines: 20 }], tested: false, last: "feat: round the refunds" };

test("a quiet project still has its tasks, each about the work at hand", () => {
	const git = { ...gitFacts, changed: 0, files: [], merged: [], work };
	const moves = barOf(movesOf(facts({ git }) as never));
	expect(moves.map((m) => [m.id, m.label, m.state])).toEqual([["review", "Review last commit", "standing"], ["tests", "Test big.ts", "standing"], ["refactor", "Refactor big.ts", "standing"], ["alerts", "Security alerts", "standing"]]);
	expect(moves[0]!.text).toContain("feat: round the refunds");
	expect(moves[2]!.text).toContain("`src/big.ts` (640 lines)");
	// other work, other buttons
	const other = barOf(movesOf(facts({ git: { ...git, changed: 1, files: ["a.py"], work: { files: [{ path: "a.py", lines: 12 }], tested: true, last: "x" } }, edited: true }) as never));
	expect(other.map((m) => m.label)).toEqual(["Commit and push", "Review 1 change", "Security alerts"]);
	expect(barOf(movesOf(facts()))).toEqual([]);
});

test("review, tests and refactor name the project's own checks, and wait while something is broken", () => {
	const project = { ...none.project, checks: [{ cmd: "bun test ./pi", kind: "test", secs: 14, whole: false }] };
	const at = () => movesOf(facts({ git: { ...gitFacts, work }, habits: { ...none, project } }) as never).filter((m) => ["review", "tests", "refactor"].includes(m.id));
	for (const m of at().filter((m) => m.id !== "review")) expect(m.text).toContain("`bun test ./pi`");
	setBoard({ push: { cause: "c", fix: "f" } });
	expect(at().every((m) => m.state === "off")).toBe(true);
});

test("tasks an earlier session left open can be picked up, until this one has its own", () => {
	const left = ["write the docs", "ship it"];
	expect(movesOf(facts({ left }) as never)[0]).toMatchObject({ id: "resume", label: "Pick up 2 open tasks", state: "ready", text: expect.stringContaining("- write the docs") });
	expect(movesOf(facts({ left, todos: ["mine"] }) as never).find((m) => m.id === "resume")!.state).toBe("off");
});

test("the work is found after a merge, and in files with accents and spaces in their names", async () => {
	const at = join(dir, "merged");
	mkdirSync(at);
	run(at, "init", "-b", "main");
	writeFileSync(join(at, "a.ts"), "a\n");
	run(at, "add", ".");
	run(at, "commit", "-m", "one");
	run(at, "checkout", "-b", "side");
	writeFileSync(join(at, "gr\u00f6\u00dfe b.ts"), "b\n");
	run(at, "add", ".");
	run(at, "commit", "-m", "two");
	run(at, "checkout", "main");
	run(at, "merge", "--no-ff", "-m", "merge side", "side");
	const work = { files: [{ path: "gr\u00f6\u00dfe b.ts", lines: 1 }], tested: false };
	expect((await readGit(at))!.work).toEqual({ ...work, last: "merge side" });
	writeFileSync(join(at, "gr\u00f6\u00dfe b.ts"), "b\nc\n");
	expect((await readGit(at))!.work!.files).toEqual([{ path: "gr\u00f6\u00dfe b.ts", lines: 2 }]);
});

test("new folders are looked into, a deleted test is no test, and the longest of many files is found", async () => {
	const at = join(dir, "fresh");
	mkdirSync(at);
	run(at, "init", "-b", "main");
	writeFileSync(join(at, "a.ts"), "a\n");
	writeFileSync(join(at, "a.test.ts"), "a\n");
	run(at, "add", ".");
	run(at, "commit", "-m", "one");
	rmSync(join(at, "a.test.ts"));
	writeFileSync(join(at, "a.ts"), "a\nb\n");
	expect((await readGit(at))!.work).toMatchObject({ files: [{ path: "a.ts", lines: 2 }], tested: false });
	mkdirSync(join(at, "feat"));
	for (let i = 10; i < 60; i++) writeFileSync(join(at, `feat/f${i}.ts`), "x\n");
	writeFileSync(join(at, "feat/z-big.ts"), "x\n".repeat(300));
	writeFileSync(join(at, "feat/z.test.ts"), "x\n");
	const git = (await readGit(at))!;
	expect(git.changed).toBe(54);
	expect(git.work).toMatchObject({ tested: true });
	expect(git.work!.files[0]).toEqual({ path: "feat/z-big.ts", lines: 300 });
});

test("a release covers what is not committed yet, and finds the changelog where it is", async () => {
	const at = join(dir, "nested");
	mkdirSync(join(at, "docs"), { recursive: true });
	mkdirSync(join(at, "tests/fixtures"), { recursive: true });
	run(at, "init", "-b", "main");
	writeFileSync(join(at, "package.json"), "{}");
	writeFileSync(join(at, "docs/CHANGELOG.md"), "# Changes\n");
	writeFileSync(join(at, "tests/fixtures/CHANGELOG.md"), "# Not this one\n");
	writeFileSync(join(at, "app.ts"), "a\nb\nc\n");
	run(at, "add", ".");
	run(at, "commit", "-m", "one");
	run(at, "tag", "v1");
	expect((await readGit(at))!.release).toBeUndefined();
	writeFileSync(join(at, "app.ts"), "a\nb\n");
	mkdirSync(join(at, "tests/new dir"));
	writeFileSync(join(at, "tests/new dir/app.test.ts"), "x\n");
	const git = (await readGit(at))!;
	expect(git.release).toEqual({ tag: "v1", commits: 0, files: ["package.json"], logs: ["docs/CHANGELOG.md"] });
	expect(git.work).toEqual({ files: [{ path: "app.ts", lines: 2 }], tested: true, last: "one" });
	const release = (patch: object) => movesOf(facts({ git, ...patch }) as never).find((m) => m.id === "release")!;
	expect(release({ edited: true })).toMatchObject({ label: "Bump and release", state: "ready" });
	for (const part of ["package.json", "docs/CHANGELOG.md", "ask me before"]) expect(release({ edited: true }).text).toContain(part);
	// packages keep their own: only the ones the last release wrote in are named
	mkdirSync(join(at, "packages/a"), { recursive: true });
	mkdirSync(join(at, "packages/b"), { recursive: true });
	writeFileSync(join(at, "packages/a/CHANGELOG.md"), "# a\n");
	run(at, "add", ".");
	run(at, "commit", "-m", "two");
	writeFileSync(join(at, "packages/b/CHANGELOG.md"), "# b\n");
	run(at, "add", ".");
	run(at, "commit", "-m", "three");
	run(at, "tag", "v2");
	writeFileSync(join(at, "app.ts"), "a\n");
	expect((await readGit(at))!.release).toMatchObject({ tag: "v2", logs: ["packages/b/CHANGELOG.md"] });
	// changes that were there before the session are not this session's to release
	expect(release({ before: git.files }).state).toBe("resting");
});

test("a click on an answer or a move goes through the prompt, so it counts as the owner's own words", async () => {
	const { lendSubmit } = await import("./kit.ts");
	const lines: string[] = [];
	lendSubmit((line) => void lines.push(line));
	try {
		const h = harness();
		await h.fire("session_start");
		await h.handlers.message_end!({ message: { role: "assistant", content: [{ type: "text", text: "DECISION NEEDED: ship it?\n1. Push `main`\n2. Leave it" }] } }, h.ctx);
		await h.fire("agent_settled");
		h.widget().handleMouse(mouse(plain(h.widget().render(120)[1]).indexOf("Push main")));
		await h.fire("agent_start");
		writeFileSync(join(repo, "later.txt"), "y");
		await h.handlers.message_end!({ message: { role: "assistant", content: [{ type: "text", text: "Done." }] } }, h.ctx);
		await h.fire("agent_settled");
		h.widget().handleMouse(mouse(plain(h.widget().render(120)[1]).indexOf("Commit and push")));
		expect(lines[0]).toBe("Option 1: Push main");
		expect(lines[1]).toStartWith("Commit and push");
		expect(h.sent).toEqual([]);
	} finally {
		rmSync(join(repo, "later.txt"), { force: true });
		lendSubmit(undefined);
	}
});
