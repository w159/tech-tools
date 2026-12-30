import { afterAll, afterEach, expect, mock, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import * as tuiStub from "./tui-stub.ts";

const KEYS: Record<string, string> = { right: "\x1b[C", left: "\x1b[D", up: "\x1b[A", down: "\x1b[B", tab: "\t", "shift+tab": "\x1b[Z", escape: "\x1b", enter: "\r", space: " ", "ctrl+c": "\x03", q: "q", s: "s", r: "r", y: "y", n: "n" };
mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub, matchesKey: (data: string, id: string) => data === KEYS[id] }));

const home = mkdtempSync(join(tmpdir(), "atlas-pi-learn-"));
const saved = { ...process.env };
Object.assign(process.env, { HOME: home, ATLAS_HOME: join(home, "atlas-home") });
for (const name of ["ATLAS_PI_WORKER", "ATLAS_PI_LEARN", "ATLAS_LEARN", "ATLAS_PROJECT_ROOT"]) delete process.env[name];
const { board } = await import("./kit.ts");
const { can } = await import("./look.ts");
const { pillOf, registerLearn } = await import("./learn.ts");
afterAll(() => {
	process.env = saved;
	rmSync(home, { recursive: true, force: true });
});

afterEach(() => void can(process.env));

// a round button end is one cell, like the blank of a square one: read as that, a label is found in every look
const plain = (lines: string[]) => lines.map((l) => l.replace(/\x1b\[[0-9;]*m/g, "").replace(/[\ue0b4\ue0b6]/g, " "));
const LOOKS = [["plain", { TERM: "xterm-256color" }], ["icons", { TERM: "xterm-ghostty", TERM_PROGRAM: "ghostty" }]] as const;
const now = Math.floor(Date.now() / 1000);
const rule = (over: object = {}) => ({ id: "r1", text: "Use `uv run pytest`, not `pytest`.", state: "trial", method: "order", about: "`pytest` does not run", on: [0, 3], off: [2, 2], since: null, p: 0.96, by: "", at: now - 999, why: "", history: [{ at: now - 999, from: "", to: "trial", why: "written after it failed in 2 of 2 sessions", by: "atlas" }], ...over });
const failure = (over: object = {}) => ({ key: "cmd:pytest", title: "`pytest` does not run", fix: "uv run pytest", failed: 4, sessions: 7, recent: [1, 1, 0, 1, 1, 0, 0], rule: "r1", stuck: false, closed: false, ...over });
const pic = (over: object = {}): any => ({ file: "/nowhere", on: true, trusted: true, suggest: false, rules: [rule()], failures: [failure()], methods: [{ id: "fact", what: "says what fails", next: 0.25, kept: 0, dropped: 1 }, { id: "order", what: "says what to do", next: 0.75, kept: 2, dropped: 0 }], solved: [{ at: now, rules: 2, sessions: 17 }], habits: [{ id: "checks", title: "Runs this project's own checks, by how long they take", why: "bun test (4 s): after each edit", on: true }], buttons: [], ...over });

/** A project whose script answers `status` with `state.pic` and records every other call. */
async function started(picture: any, model?: (prompt: string) => object) {
	const cwd = mkdtempSync(join(home, "p-"));
	mkdirSync(join(cwd, ".git"));
	const h = { state: { pic: picture, say: "ok" }, ran: [] as string[][], used: [] as any[], notes: [] as string[], events: {} as any, asked: [] as string[], typed: undefined as string | undefined } as any;
	const run = async (_root: string, ...args: string[]) => {
		if (args[0] === "status") return JSON.stringify(h.state.pic);
		h.ran.push(args);
		return args[0] === "ask" ? JSON.stringify(h.state.ask ?? { key: "cmd:pytest", prompt: "WRITE ONE" }) : h.state.say;
	};
	registerLearn({ on: (name: string, fn: any) => void (h.events[name] = fn) } as any, { registerCommand: (name: string, c: any) => (h[name] = c.handler), registerShortcut: () => {}, appendUsage: (u: any) => h.used.push(u) } as any, { run });
	h.ctx = {
		cwd,
		mode: "tui",
		model: { id: "m", provider: "p" },
		modelRegistry: { streamSimple: (_m: any, c: any, o: any) => (h.asked.push(c.messages[0].content[0].text), (h.opts = o), { result: async () => ({ provider: "p", model: "m", usage: { input: 3 }, stopReason: "stop", content: [{ type: "text", text: "Run uv." }], ...model?.(c) }) }) },
		ui: {
			notify: (text: string) => h.notes.push(text),
			input: async () => h.typed,
			custom: (factory: any) => new Promise((done) => (h.screen = factory({ requestRender() {}, terminal: { rows: 40 } }, {}, {}, (v: any) => ((h.screen = undefined), done(v))))),
		},
	};
	await h.events.session_start({}, h.ctx);
	h.open = async (tab = "Rules") => {
		h.done = h["atlas-learn"]("", h.ctx);
		await Bun.sleep(5);
		if (tab && h.state.pic.trusted) await h.click(tab);
	};
	h.lines = (width = 110) => plain(h.screen.render(width));
	h.click = async (label: string) => {
		const lines = h.lines();
		const y = lines.findIndex((l: string) => l.includes(label));
		expect([label, y >= 0, lines]).toEqual([label, true, lines]);
		h.screen.handleMouse({ type: "click", button: "left", x: tuiStub.visibleWidth(lines[y].slice(0, lines[y].indexOf(label))) + 1, y });
		await Bun.sleep(5);
	};
	return h;
}

test("the footer says how many rules there are, and that a trial just ended until the screen was opened", async () => {
	expect(pillOf(undefined, 0)).toBeUndefined();
	expect(pillOf(pic({ rules: [] }), 0)).toBeUndefined();
	expect(pillOf(pic({ on: false }), 0)).toBeUndefined();
	expect(pillOf(pic(), now)).toMatchObject({ text: "1 rule on trial", news: false });
	expect(pillOf(pic({ rules: [rule(), rule({ state: "kept" }), rule({ state: "kept" })] }), now)?.text).toBe("2 rules learned, 1 rule on trial");
	expect(pillOf(pic({ trusted: false }), now)).toMatchObject({ text: "rules not trusted", news: true });
	const kept = rule({ state: "kept", at: now, history: [{ at: now, from: "trial", to: "kept", why: "", by: "atlas" }] });
	const h = await started(pic({ rules: [kept] }));
	expect(board().learned).toMatchObject({ text: "rule kept", ink: "green", news: true });
	await h.open("");
	expect(h.lines().join("\n")).toContain("With it"); // news opens at the rules
	expect(board().learned).toMatchObject({ text: "1 rule learned", news: false });
	// what the owner did is no news to the owner
	expect(pillOf(pic({ rules: [rule({ ...kept, history: [{ at: now, from: "trial", to: "kept", why: "", by: "owner" }] })] }), now - 5)?.news).toBe(false);
});

test("this project: what Atlas does differently here, each with a switch, and the owner's own buttons", async () => {
	const habits = [{ id: "checks", title: "Runs this project's own checks, by how long they take", why: "bun test (4 s): after each edit", on: true }, { id: "along", title: "Says which files usually change together", why: "no files that nearly always change together", on: false }];
	const buttons = [{ id: "learned:e1", label: "Explain the change", text: "explain the change in two sentences", moments: {}, times: 5, everywhere: true, on: true }];
	const h = await started(pic({ habits, buttons, rules: [rule({ id: "e:r9", state: "kept", scope: "everywhere", method: "do", spread: "it is about this machine, not about one project" })] }));
	await h.open("");
	const text = h.lines().join("\n");
	expect(text).toMatch(/▌ Runs this project's own checks, by how long they take\s+On\s/);
	expect(text).toMatch(/Says which files usually change together\s+Off\s/);
	expect(text).toContain("bun test (4 s): after each edit");
	expect(text).toContain("No files that nearly always change together");
	expect(text).toContain("in several projects, so it is in all of them");
	await h.click("No files that nearly"); // anywhere on a thing but its switch only selects it
	expect(h.lines().join("\n")).toMatch(/▌ Says which files/);
	expect(h.ran).toEqual([]);
	await h.click("On ");
	await h.click("Off ");
	await h.click("Remove ");
	expect(h.ran).toEqual([["off", "checks"], ["on", "along"], ["drop", "learned:e1"]]);
	await h.click("Rules 1");
	expect(h.lines().join("\n")).toMatch(/kept\s+pytest does not run\s+all projects/);
	expect(h.lines(160).join("\n")).toContain("Atlas starts the command that way by itself.");
	await h.click(" Drop ");
	expect(h.ran.at(-1)).toEqual(["drop", "e:r9"]);
});

test.each(LOOKS)("a rule shows its evidence, and each button runs one verb on it (%s)", async (look, env) => {
	can(env);
	const h = await started(pic({ rules: [rule(), rule({ id: "r2", state: "kept", text: "Second rule.", about: "`tsc` does not run", since: { on: [0, 6], off: [0, 1] } })] }));
	await h.open();
	const text = h.lines().join("\n");
	expect(text).toContain("Rules 2");
	expect(h.screen.render(110).some((l: string) => l.includes("\ue0b6"))).toBe(look === "icons");
	expect(text).toMatch(/With it\s+■ ■ ■ {2}failed in 0 of 3/);
	expect(text).toMatch(/Without it\s+■ ■ {2}failed in 2 of 2/);
	await h.click(" Keep ");
	expect(h.ran).toEqual([["keep", "r1"]]);
	expect(h.lines().join("\n")).toContain("Done.");
	expect(h.lines().join("\n")).not.toContain(" Undo "); // a rule that was only written has nothing to undo
	await h.click("tsc does not run");
	expect(h.lines().join("\n")).toContain("Second rule.");
	expect(h.lines().join("\n")).toContain("with it failed in 0 of 6, without it failed in 0 of 1");
	h.state.say = "it is already dropped";
	await h.click(" Drop ");
	expect(h.ran.at(-1)).toEqual(["drop", "r2"]);
	expect(h.lines().join("\n")).toContain("it is already dropped");
	await h.click("Close");
	expect(h.screen).toBeUndefined();
});

test("a stuck failure: the owner's model writes a rule on a click, its cost is counted, a refusal is shown", async () => {
	const h = await started(pic({ rules: [], failures: [failure({ rule: "", stuck: true, fix: "" })] }));
	await h.open();
	expect(h.lines().join("\n")).toContain("No rules yet");
	await h.click("Failures 1");
	expect(h.lines().join("\n")).toContain("4 of 7 sessions");
	await h.click("Ask my model for a rule");
	expect(h.asked).toEqual(["WRITE ONE"]);
	expect(h.opts.reasoning).toBe("low"); // without a level Pi turns thinking off, which some models refuse
	expect(h.ran).toEqual([["ask", "--key", "cmd:pytest"], ["propose", "--key", "cmd:pytest", "--text", "Run uv."]]);
	expect(h.used).toEqual([{ kind: "atlas-learn", provider: "p", model: "m", usage: { input: 3 } }]);
	expect(h.lines().join("\n")).toContain("Your model wrote: Run uv.");
	h.state.say = "refused: it is empty";
	await h.click("Ask my model for a rule");
	expect(h.lines().join("\n")).toContain("Not used, refused: it is empty");
});

test.each(LOOKS)("a rule a model wrote waits for the owner's yes (%s)", async (_look, env) => {
	can(env);
	const h = await started(pic({ rules: [rule({ state: "proposed" })] }));
	expect(board().learned).toMatchObject({ text: "1 rule to approve", news: true });
	await h.open();
	expect(h.lines().join("\n")).not.toContain(" Keep ");
	await h.click(" Try it ");
	expect(h.ran).toEqual([["resume", "r1"]]);
});

test("the owner writes a rule in a dialog and lands back on the screen", async () => {
	const h = await started(pic({ failures: [failure({ rule: "" })] }));
	await h.open();
	h.typed = "Run the tests with uv.";
	await h.click("Failures 1");
	await h.click("Write a rule");
	expect(h.ran).toEqual([["propose", "--key", "cmd:pytest", "--text", "Run the tests with uv.", "--by", "owner"]]);
	expect(h.lines().join("\n")).toContain("Your rule is on trial.");
});

test("how it learns: each way's record, the switch for asking by itself", async () => {
	const h = await started(pic());
	await h.open();
	await h.click("How it learns");
	const text = h.lines().join("\n");
	expect(text).toMatch(/order\s+━{15}─{5}\s+75% next\s+kept 2, dropped 0/);
	expect(text).toContain("17 ■■■■■■■■■■■■■■■■■  2 wordings tried");
	await h.click("Ask my model by itself: off");
	expect(h.ran).toEqual([["suggest", "on"]]);
});

test("the model is asked by itself only when the owner turned that on, once a session, for a stuck failure", async () => {
	const stuck = { failures: [failure({ rule: "", stuck: true })], rules: [] };
	const off = await started(pic(stuck));
	await off.events.agent_settled({}, off.ctx);
	const calm = await started(pic({ suggest: true }));
	await calm.events.agent_settled({}, calm.ctx);
	const on = await started(pic({ ...stuck, suggest: true }));
	for (let i = 0; i < 3; i++) await on.events.agent_settled({}, on.ctx);
	await Bun.sleep(5);
	expect([off.asked.length, calm.asked.length, on.asked.length]).toEqual([0, 0, 1]);
	expect(on.notes).toEqual(["Atlas learning: Your model wrote: Run uv."]);
	const failing = await started(pic({ ...stuck, suggest: true }), () => ({ stopReason: "error", errorMessage: "no key", content: [] }));
	await failing.events.agent_settled({}, failing.ctx);
	await Bun.sleep(5);
	expect(failing.ran).toEqual([["ask"]]); // nothing to propose
	expect(failing.notes[0]).toContain("no key");
});

test("a store from elsewhere offers trust and start over, and no rule button", async () => {
	const h = await started(pic({ trusted: false }));
	await h.open();
	const text = h.lines().join("\n");
	expect(text).toContain("something else changed it");
	expect(text).not.toContain(" Keep ");
	await h.click("Trust these rules");
	await h.click("Start over");
	expect(h.ran).toEqual([["trust"], ["reset"]]);
});

test("no line is wider than the screen, at any size, in every tab", async () => {
	const long = "Read the lines you are about to change right before each edit, and copy the old text from that output, every single time. ".repeat(2).slice(0, 240);
	const h = await started(pic({ rules: Array.from({ length: 30 }, (_, i) => rule({ id: `r${i}`, text: long, about: long, state: ["trial", "kept", "paused", "dropped"][i % 4] })), failures: Array.from({ length: 30 }, () => failure({ title: long, fix: long })), habits: Array.from({ length: 9 }, (_, i) => ({ id: `h${i}`, title: long, why: long, on: i % 2 > 0 })), buttons: [{ id: "b", label: long, text: long, moments: {}, times: 3, everywhere: false, on: true }] }));
	await h.open();
	for (let tab = 0; tab < 4; tab++) {
		for (const width of [30, 60, 100, 200]) {
			const lines = h.lines(width);
			for (const line of lines) expect(tuiStub.visibleWidth(line)).toBeLessThanOrEqual(width);
			expect(lines.length).toBeLessThanOrEqual(34);
			expect(lines.join("")).toContain("Close");
		}
		h.screen.handleInput(KEYS.tab);
	}
	for (let i = 0; i < 40; i++) h.screen.handleInput(KEYS.down);
	h.screen.handleInput(KEYS.escape);
	expect(h.screen).toBeUndefined();
});

test("the real script answers what the screen reads", () => {
	const script = resolve(import.meta.dir, "../plugins/atlas/scripts/atlas_learn.py");
	const cwd = mkdtempSync(join(home, "real-"));
	const real = JSON.parse(execFileSync("python3", [script, "--root", cwd, "status", "--json"], { encoding: "utf8", env: process.env as any }));
	expect(Object.keys(real).sort()).toEqual(Object.keys(pic()).sort());
	const source = execFileSync("python3", ["-c", "import re,sys; print(re.search(r'failures = \\[\\{(.*?)\\} for k', open(sys.argv[1]).read(), re.S)[1])", script], { encoding: "utf8" });
	for (const key of Object.keys(failure())) expect(source).toContain(`"${key}"`);
	expect(Object.keys(real.methods[0]).sort()).toEqual(Object.keys(pic().methods[0]).sort());
});

test("the switches and worker processes register nothing", () => {
	for (const name of ["ATLAS_PI_LEARN", "ATLAS_LEARN", "ATLAS_PI_WORKER"]) {
		process.env[name] = name === "ATLAS_PI_WORKER" ? "1" : "off";
		registerLearn({ on: () => { throw new Error(name); } } as any, {} as any);
		delete process.env[name];
	}
});
