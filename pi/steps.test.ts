import "./tui-stub.ts";
import { afterAll, expect, test } from "bun:test";
import { can } from "./look.ts";
import { besides, checkName, foldedAway, headingOf, stepNow, tidy, verdictOf } from "./steps.ts";
import { panel } from "./side.ts";
import { quiet, registerTools } from "./tools.ts";

const before = { NO_COLOR: process.env.NO_COLOR, ATLAS_GLYPHS: process.env.ATLAS_GLYPHS };
delete process.env.NO_COLOR;
process.env.ATLAS_GLYPHS = "off";
delete process.env.ATLAS_PI_TOOLS;
delete process.env.ATLAS_PI_WORKER;
can(process.env);
afterAll(() => {
	for (const [key, value] of Object.entries(before)) value === undefined ? delete process.env[key] : (process.env[key] = value);
	can(process.env);
});

const theme = {} as any;
const text = (t: string, details?: object) => ({ content: [{ type: "text", text: t }], details });
type Said = { name: string; args: any; result?: any; isError?: boolean };

/** Pi's conversation as far as these rows see it: messages come in, each call gets a component of its own. */
function chat(cards = (_name: string, own: any) => own, bare = false) {
	const on: Record<string, ((event: any, ctx: any) => void)[]> = {};
	let renderer: any;
	registerTools({ on: (name: string, f: any) => (on[name] ??= []).push(f) } as any, { registerToolRenderer: (f: any) => (renderer = f) } as any);
	const branch: any[] = [];
	const ctx = { sessionManager: { getBranch: () => branch } };
	const emit = (name: string, event: object = {}) => on[name]?.forEach((f) => f({ type: name, ...event }, ctx));
	emit("session_start");
	let ids = 0;
	const calls: { id: string; said: Said; state: any; expanded: boolean }[] = [];
	const own = { renderCall: (args: any) => ({ render: () => [`$ ${args.command ?? args.path}`] }), renderResult: (r: any) => ({ render: () => r.content[0].text.split("\n") }) };
	const parts = (c: (typeof calls)[number]) => {
		const r = cards(c.said.name, renderer(c.said.name, () => (bare ? undefined : own)));
		const context = { state: c.state, args: c.said.args, isError: !!c.said.isError, isPartial: !c.said.result, expanded: c.expanded, durationMs: 10, toolCallId: c.id, invalidate() {} };
		const out = [r.renderCall(c.said.args, theme, context)];
		if (c.said.result) out.push(r.renderResult(c.said.result, { expanded: c.expanded, isPartial: false }, theme, context));
		return out;
	};
	const plain = (l: string) => Bun.stripANSI(l).trimEnd();
	let drawn: any[][] = [];
	return {
		emit,
		/** The person asks, and Atlas works until done(). */
		ask(words = "do it") {
			emit("message_start", { message: { role: "user", content: words } });
			emit("agent_start");
		},
		done: () => emit("agent_settled"),
		last: () => branch.at(-1).message,
		say(words: string, ...said: Said[]) {
			const content = [...(words ? [{ type: "text", text: words }] : []), ...said.map((s) => ({ type: "toolCall", id: `call${ids++}`, name: s.name, arguments: s.args }))];
			const message = { role: "assistant", content };
			emit("message_start", { message: { role: "assistant", content: [] } });
			emit("message_update", { message });
			for (const c of content as any[]) if (c.type === "toolCall") calls.push({ id: c.id, said: said.find((s) => s.args === c.arguments)!, state: {}, expanded: false });
			branch.push({ type: "message", message });
		},
		/** What each call draws, one entry per call. */
		see(width = 100): string[][] {
			drawn = calls.map(parts);
			return drawn.map((p) => p.flatMap((c) => c.render(width)).map((l: string) => (expect(Bun.stringWidth(l)).toBeLessThanOrEqual(width), plain(l))));
		},
		raw: (width = 100) => calls.map(parts).flatMap((p) => p.flatMap((c) => c.render(width))).join("\n"),
		click: (call: number, y: number, width = 100) => drawn[call]![0].handleMouse({ type: "click", button: "left", x: 5, y, width, height: 99 }),
		expand: (call: number) => void (calls[call]!.expanded = true),
		/** Pi draws the conversation again: new components for the same calls. */
		again: () => calls.forEach((c) => (c.state = {})),
	};
}
const read = (path: string): Said => ({ name: "read", args: { path }, result: text("a\nb") });
const ran = (command: string, out = "ok", isError = false): Said => ({ name: "bash", args: { command }, result: text(out), isError });
const edited = (path: string): Said => ({ name: "edit", args: { path }, result: text("ok", { diff: "-1 a\n+1 b\n+2 c" }) });

/** The lines as words: the name of each badge, then what stands beside it. */
const told = (lines: string[]) => lines.map((l) => l.replace(/^ +[○◇◐◉◆◈✓▲?≡◎›±#●+!√□·»■∞] /, "").replace(/ +[▸▾]$/, "").replace(/\s+/g, " ").trim()).join(" | ");

test("while Atlas works the calls between two remarks have a line for each kind, under the remark", () => {
	const c = chat();
	c.ask();
	c.say("I look first.", read("src/a.ts"), read("src/b.ts"));
	c.say("", ran("make all"), edited("src/a.ts"));
	c.say("", ran("bun test ./src", " 12 pass\n 0 fail\nRan 12 tests"));
	const seen = c.see();
	expect(told(seen[0]!)).toBe("Note I look first. | Read 2 files a.ts, b.ts | Run make all | Edit a.ts +2 −1 | Check ✓ 12 tests passed");
	expect(new Set(seen[0]!.slice(0, -1).map((l) => l.search(/(?<=^ +\S \S+ +)\S/))).size).toBe(1); // what they are about stands in one column; a pill has its rim there
	expect(seen.slice(1).flat()).toEqual([]); // a call that draws nothing takes no room in Pi
	c.say("Now the next part.", read("src/c.ts"));
	expect(c.see().filter((l) => l.length)).toHaveLength(2);
	c.ask("wait");
	c.say("", read("src/d.ts"));
	expect(c.see().filter((l) => l.length)).toHaveLength(2); // the turn before folded into one line
});

test("a finished turn is one line of each kind, which opens into its parts and closes again", () => {
	const c = chat();
	c.ask();
	c.say("**ATLAS** | 🔬 research | reading", read("a.ts"));
	c.say("**ATLAS** | 🔨 implement | rounding once", edited("a.ts"));
	c.say("", ran("bun test", " 1 fail\n 4 pass", true));
	expect(c.see().map((l) => l.length)).toEqual([2, 3 + 1, 0]); // the failure says why while it is the newest thing
	c.say("Again.", ran("bun test", " 0 fail\n 5 pass"));
	c.done();
	expect(c.see().map((l) => l.length)).toEqual([4, 0, 0, 0]);
	expect(told(c.see()[0]!)).toBe("Work 4 steps | Read a.ts | Edit a.ts +2 −1 | Check ✓ 5 tests passed"); // what was put right is no news
	c.click(0, 0);
	const open = c.see();
	expect(open[0]![0]).toMatch(/Work +4 steps +▾$/);
	expect(told(open[0]!)).toContain("Research reading | Read a.ts");
	expect(open[1]!.join("\n")).toMatch(/Implement +rounding once/);
	expect(open[3]!.join("\n")).toMatch(/Again\.\n.*✓ 5 tests passed/);
	c.click(0, 0);
	expect(c.see().map((l) => l.length)).toEqual([4, 0, 0, 0]);
	expect(foldedAway(c.last())).toBe(true); // the words stand in the heading, or are folded with it
});

test("a remark above its calls is shown to its last word, however narrow the window", () => {
	const words = `${"The rounding happens on every line and again on the total, ".repeat(4)}so I move it ZZEND`;
	for (const said of [words, `**ATLAS** | 🔨 implement | ${words}`]) {
		for (const width of [100, 60, 50, 40, 30]) {
			const c = chat();
			c.ask();
			c.say(said, read("a.ts"));
			expect([width, c.see(width)[0]!.join("\n").includes("ZZEND")]).toEqual([width, true]);
		}
	}
});

test("a part whose only step failed and was put right later has a line, so the step can be opened", () => {
	const c = chat();
	c.ask();
	c.say("One.", ran("make x", "boom", true));
	c.say("Two.", ran("make x"));
	c.say("Three.", read("a.ts"));
	c.done();
	c.see();
	c.click(0, 0);
	const part = c.see()[0]!;
	const at = part.findIndex((l) => /Run +make x +put right later/.test(l));
	expect(at).toBeGreaterThan(0);
	c.click(0, at);
	c.see();
	c.click(0, at + 1);
	expect(c.see()[0]!.join("\n")).toContain("boom");
});

test("a long run keeps its newest parts in view and gathers the older ones above them", () => {
	const c = chat();
	c.ask();
	for (let i = 1; i <= 6; i++) c.say(`Part ${i}.`, read(`${i}.ts`));
	const seen = c.see();
	expect(seen.map((l) => l.length)).toEqual([1, 0, 0, 2, 2, 2]);
	expect(seen[0]![0]).toContain("Read 3 files");
	c.click(0, 0);
	expect(c.see().map((l) => l.length > 0)).toEqual([true, true, true, true, true, true]);
});

test("a click lists the steps, a click on a step shows all of it, and both close again", () => {
	const c = chat();
	c.say("", read("src/a.ts"), ran("git log", "one\ntwo"));
	c.see();
	expect(c.click(0, 0)).toMatchObject({ handled: true });
	expect(c.see()[0]).toEqual([expect.stringMatching(/Read +a\.ts +▾$/), expect.stringMatching(/^ {10,}✓ src\/a\.ts {2}2 lines +▸$/), expect.stringMatching(/Search +git log +▸$/)]);
	c.click(0, 0);
	c.see();
	c.click(0, 1);
	expect(c.see()[0]).toHaveLength(3);
	c.click(0, 2);
	const open = c.see()[0]!.map((l) => l.trim());
	expect(open.slice(2)).toEqual([expect.stringMatching(/^✓ git log +▾$/), "$ git log", "one", "two"]);
	expect(c.click(0, 4)).toMatchObject({ handled: true }); // the text does nothing, and Pi must not open the whole call over it
	expect(c.see()[0]!.map((l) => l.trim())).toEqual(open);
	c.click(0, 2);
	expect(c.see()[0]).toHaveLength(3);
	c.click(0, 1);
	expect(c.see()[0]).toHaveLength(2);
});

test("a tool without a drawing of its own opens to its whole call and whole output", () => {
	const c = chat(undefined, true);
	const long = `${"word ".repeat(60)}the end`;
	c.say("", { name: "ctx_execute", args: { language: "shell", code: `make all\necho ${long}`, limits: { rows: 5 } }, result: text(`first\n  ${long}`) });
	c.see();
	c.click(0, 0);
	expect(c.see()[0]![1]).toMatch(/ ▸$/); // a step says that it opens, like the line above it
	c.click(0, 1);
	const open = c.see()[0]!;
	expect(open[1]).toMatch(/ ▾$/);
	const words = (lines: string[]) => lines.map((l) => l.trim()).join(" ");
	const all = words(open.slice(2));
	for (const part of ["language: shell", "make all", 'limits: {"rows":5}']) expect(all).toContain(part);
	expect(all.split(long)).toHaveLength(3); // in the call and in the output
	expect(open.some((l) => /^ +first$/.test(l))).toBe(true);
	c.expand(0); // ctrl+o hides nothing either
	expect(words(c.see()[0]!).split(long)).toHaveLength(3);
});

test("a click on the reason under a failure opens the line it belongs to", () => {
	const c = chat();
	c.ask();
	c.say("", ran("make all", "one\ntwo\nthree\nerror: four\nfive", true));
	expect(c.see()[0]).toHaveLength(2);
	c.click(0, 1);
	expect(c.see()[0]![0]).toMatch(/ ▾$/);
	c.click(0, 1);
	expect(c.see()[0]!.map((l) => l.trim())).toContain("three");
});

test("a failure is red and says why while it is the last word; one that was put right is gone", () => {
	const c = chat();
	c.ask();
	c.say("", ran("bun test", "expected 3\n(fail) add [0.10ms]\n(pass) zero\n 4 pass\n 1 fail\n 5 expect() calls\nRan 5 tests across 1 file. [2.00ms]", true));
	const [row, ...why] = c.see()[0]!;
	expect(row).toContain("✕ 1 of 5 tests failed");
	expect(why.map((l) => l.trim())).toEqual(["expected 3", "(fail) add [0.10ms]"]); // the pill has the count, and what passed is no reason
	c.say("", ran("bun test", " 5 pass\n 0 fail"));
	expect(told(c.see()[0]!)).toBe("Check ✓ 5 tests passed");
	expect(c.see()[0]![0]).not.toContain("✕");
	const other = chat();
	other.ask();
	other.say("", ran("cat nope", "no such file", true));
	expect(told(other.see()[0]!)).toBe("Run ✕ cat nope failed | no such file");
	other.say("", read("a.ts"));
	expect(told(other.see()[0]!)).toBe("Read a.ts | Run ✕ 1 command failed");
	// a check that still fails at the end is not folded away with the rest
	const bad = chat();
	bad.ask();
	bad.say("First.", ran("bun test", " 4 pass\n 1 fail", true));
	bad.say("Then.", edited("a.ts"));
	bad.done();
	expect(told(bad.see()[0]!)).toBe("Work 2 steps | Edit a.ts +2 −1 | Check ✕ 1 of 5 tests failed");
});

test("what is no failure is not called one: nothing found, a program that is missing, a stop by the person", () => {
	const line = (command: string, out: string) => {
		const c = chat();
		c.say("", ran(command, out, true));
		return c.see()[0]![0]!;
	};
	expect(line("rg nothing src", "(no output)\n\nCommand exited with code 1")).not.toMatch(/✕|failed/);
	expect(line("ruff check .", "bash: line 1: ruff: command not found\n\nCommand exited with code 127")).toContain("▲ ruff isn't installed");
	expect(line("sleep 90", "Command aborted")).toContain("■ stopped");
	expect(line("grep -q x missing.txt", "grep: missing.txt: No such file or directory\n\nCommand exited with code 2")).toContain("✕");
});

test("a command that only looks counts as looking, one that writes does not", () => {
	const line = (command: string) => {
		const c = chat();
		c.say("", ran(command));
		return told(c.see()[0]!);
	};
	expect(line("cat src/a.ts | head -40")).toBe("Read a.ts");
	expect(line("rg -n total src | head")).toStartWith("Search ");
	for (const command of ["cat a.txt > b.txt", "find . -name '*.pyc' -delete", "sed -i s/a/b/ a.ts", "ls | xargs rm", "git checkout main", "cat a.ts && rm a.ts"]) expect(line(command)).toStartWith("Run ");
});

test("the row above the prompt says what runs, in words", () => {
	const c = chat();
	c.ask();
	c.say("", { name: "bash", args: { command: "cd /x && python3 -m pytest -q tests" } });
	c.see();
	expect(stepNow()?.text).toBe("Running the tests");
	const reads = chat();
	reads.ask();
	reads.say("", { name: "read", args: { path: "src/a.ts" } }, { name: "read", args: { path: "src/b.ts" } });
	reads.see();
	expect(stepNow()?.text).toBe("Reading src/b.ts and 1 more");
	expect(["npm run lint", "python3 -m unittest -v", "cargo clippy --all", "tsc --noEmit", "bun test ./pi"].map(checkName)).toEqual(["lint", "Tests", "cargo clippy", "tsc", "Tests"]);
});

test("short words become the heading of their calls; an answer, a list or code stays as it was said", () => {
	expect(headingOf("I look first.")).toBe("I look first.");
	expect(headingOf("**ATLAS** | 🔨 implement | rounding once")).toBeDefined();
	expect(headingOf("**ATLAS** | ✅ done | proven")).toBeUndefined();
	// what is meant for the person stays in the conversation
	for (const said of ["Careful: the live key is in app.py. You have to rotate it today.", "Should I also change the refunds?", "Warning: this drops the table."]) expect(headingOf(said)).toBeUndefined();
	for (const whole of ["```ts\na\n```", "| a | b |\n|---|---|", "word ".repeat(80), "a\nb\nc\nd"]) expect(headingOf(whole)).toBeUndefined();
	const c = chat();
	c.ask();
	c.say("I look first.", read("a.ts"));
	c.see();
	expect(foldedAway(c.last())).toBe(true);
	c.say(`${"A long word on it. ".repeat(30)}`, read("b.ts"));
	c.see();
	expect(foldedAway(c.last())).toBe(false);
	expect(foldedAway({ role: "assistant", content: [{ type: "text", text: "The answer." }] })).toBe(false);
});

test("a call a gate held back says why while it matters, then is a count until it went through", () => {
	const c = chat();
	c.ask();
	c.say("", ran("git push", "DENY - not on main: use a branch.", true));
	expect(told(c.see()[0]!)).toBe("Gate not on main held back");
	c.say("", ran("make all"));
	expect(told(c.see()[0]!)).toBe("Run make all | Gate 1 step held back");
	c.click(0, 1);
	expect(c.see()[0]![2]).toContain("▲ git push");
	c.click(0, 1);
	c.say("", ran("git push"));
	expect(told(c.see()[0]!)).not.toContain("held back");
});

test("what runs now is named, a plan is a count, Atlas's bookkeeping is silent", () => {
	const c = chat();
	c.say("x", { name: "todo_write", args: { todos: [{ content: "[test] a", status: "completed" }, { content: "[test] b", status: "in_progress" }] }, result: text("saved") });
	expect(told(c.see()[0]!)).toContain("Plan 1 of 2");
	const phase = "python3 /home/me/plugins/atlas/19.3.0/scripts/atlas_phase.py advance --session 0d0b";
	c.say("", ran(phase), { name: "bash", args: { command: "sleep 9" } });
	expect(told(c.see()[0]!)).toMatch(/Plan 1 of 2 .*\| Run \S sleep 9$/);
	const alone = chat();
	alone.say("x", ran(phase));
	expect(alone.see()).toEqual([[]]);
});

test("ctrl+o opens every call, a redrawn conversation folds the same way, a call without a place draws itself", () => {
	const c = chat();
	c.say("x", read("a.ts"), ran("git log", "one"));
	const first = c.see();
	c.again();
	c.emit("session_compact");
	expect(c.see()).toEqual(first);
	c.ask();
	c.say("", read("b.ts")); // a turn of its own, not in the line above it
	expect(c.see().map((l) => l.length)).toEqual([3, 0, 1]);
	c.expand(0);
	c.expand(1);
	expect(c.see().slice(0, 2).map((l) => l.length > 1)).toEqual([true, true]);
	const lone: any = quiet("read", undefined).renderCall!({ path: "z.ts" }, theme, { state: {}, isPartial: false } as any);
	expect(Bun.stripANSI(lone.render(60)[0])).toMatch(/Read +z\.ts/);
});

test("any width fits, and no escape code of a tool reaches the screen", () => {
	const c = chat();
	c.say("x", ran("echo \x1b[2J調査担当🧑‍🚀 ".repeat(9), "\x1b]0;x\x07ok"), read("調査/🧑‍🚀.ts"), edited("b.ts"), ran("bun test", "3 pass"));
	for (const width of [8, 14, 20, 80, 200]) c.see(width);
	expect(c.raw()).not.toMatch(/\x1b\[2J|\x07/);
	c.click(0, 0);
	for (const width of [8, 20, 80]) c.see(width);
});

test("a command is told by what it does, not by its paths and plumbing", () => {
	expect(tidy("cd /x/y && NO_COLOR=1 bun test ./pi 2>&1 | tail -5")).toBe("bun test ./pi | tail -5");
	expect(tidy("set -euo pipefail\n# why\n/usr/local/bin/rg foo '/Users/me/a b/c.ts'")).toBe("rg foo c.ts");
	expect(tidy("python3 - <<'EOF'\nimport os\nEOF")).toBe("a python3 script");
	expect(tidy("curl https://a.b/c/d")).toBe("curl https://a.b/c/d");
});

test("the verdict of a test run is read from its own count", () => {
	expect(verdictOf(" 446 pass\n 0 fail\nRan 446 tests")).toEqual({ passed: 446, failed: 0, errors: 0, runs: 1 });
	expect(verdictOf("==== 1 failed, 5 passed in 0.2s ====")).toEqual({ passed: 5, failed: 1, errors: 0, runs: 1 });
	expect(verdictOf("Test Suites: 1 failed, 1 passed\nTests: 2 failed, 9 passed, 11 total")).toEqual({ passed: 9, failed: 2, errors: 0, runs: 1 });
	expect(verdictOf("retrying: 2 failed requests in 30s\n 5 pass\n 0 fail")).toEqual({ passed: 5, failed: 0, errors: 0, runs: 1 });
	expect(verdictOf("1 failed, 5 passed, 2 subtests passed in 0.2s")).toEqual({ passed: 5, failed: 1, errors: 0, runs: 1 });
	expect(verdictOf("compiled")).toBeUndefined();
});

test("no trouble is lost: another check passing, another folder, a narrow line", () => {
	const line = (width: number, ...said: Said[]) => {
		const c = chat();
		c.say("x", ...said);
		return told(c.see(width)[0]!);
	};
	expect(line(100, ran("bun test", " 3 pass\n 2 fail", true), ran("tsc --noEmit", ""))).toMatch(/✕ 2 of 5 tests failed ✓ tsc passed$/);
	expect(line(100, ran("bun test", " 3 pass\n 0 fail"), ran("tsc --noEmit", "a.ts(1,1): error", true))).toMatch(/✕ tsc failed ✓ 3 tests passed$/);
	expect(line(100, ran("cd /tmp/a && npm install", "boom", true), ran("cd /tmp/b && npm install"))).toContain("✕ 1 command failed");
	expect(line(100, ran("python3 -c 'a'", "boom", true), ran("python3 -c 'b'"))).toContain("✕ 1 command failed");
	expect(line(30, ran("make all", "boom", true), edited("aaaaaaaaaa.py"), read("b.py"))).toContain("✕ 1 command failed");
	expect(line(40, ran("bun test", " 5 pass\n 0 fail"), ran("make docs", "boom", true))).toContain("✕ make docs");
	expect(line(30, ran("bun test", " 5 pass\n 0 fail"), { name: "bash", args: { command: "sleep 100" } })).toContain("sleep");
	const all = line(24, ran("cat a", "x", true), ran("bun test", " 1 pass\n 2 fail", true), { name: "bash", args: { command: "sleep 100" } });
	expect(all.match(/✕/g)).toHaveLength(2);
});

test("a result is never told better than it was", () => {
	const line = (...said: Said[]) => {
		const c = chat();
		c.say("", ...said);
		return told([c.see(160)[0]!.filter((l) => /▸$/.test(l)).join("\n")].flatMap((l) => l.split("\n"))).replace(/^(?:Check|Run) (?=[✕▲✓])/, "");
	};
	const one = (command: string, out: string, isError = false) => line(ran(command, out, isError));
	// a module the project's own code cannot import is a failure, not a program that is missing
	expect(one("python3 -m pytest shop/tests", "ModuleNotFoundError: No module named 'shop'\n3 failed, 20 passed in 0.2s\n\nCommand exited with code 1", true)).toBe("✕ 3 of 23 tests failed");
	expect(one("python3 -m unittest tests.test_refund", "ModuleNotFoundError: No module named 'refund'\n\nCommand exited with code 1", true)).toBe("✕ Tests failed");
	expect(one("python3 -m pytest", "/usr/bin/python3: No module named pytest\n\nCommand exited with code 1", true)).toBe("▲ pytest isn't installed");
	// one verdict of many runs, and an exit code that a pipe hides
	expect(one("for f in pi/*.test.ts; do bun test $f; done 2>&1 | tail -4", " 3 pass\n 0 fail")).toBe("▲ Tests: result unclear");
	expect(one("npm test --workspaces 2>&1 | tail -4", "Tests: 3 passed, 3 total")).toBe("▲ Tests: result unclear");
	expect(one("npx tsc --noEmit | head -5", "src/a.ts(3,1): error TS2304: Cannot find name 'x'.")).toMatch(/✕ .*failed$/);
	expect(one("npx eslint . | tail -3", "✖ 12 problems (12 errors, 0 warnings)")).toMatch(/✕ .*failed$/);
	expect(one("npx mocha 2>&1 | tail -20", "  9 passing (20ms)\n  2 failing")).toBe("✕ 2 of 11 tests failed");
	expect(one("go test ./... 2>&1 | tail -5", "--- FAIL: TestAdd (0.00s)\nFAIL\nFAIL\tshop/cart\t0.01s\nFAIL")).toMatch(/^✕ 1 test failed$/);
	expect(one("bun test || true", "error: Cannot find module './x'")).toBe("✕ Tests failed");
	expect(one("make lint | tail -2", "all good")).toBe("▲ make lint: result unclear");
	// nothing ran
	expect(one("cargo test", "running 0 tests\n\ntest result: ok. 0 passed; 0 failed; 0 ignored")).toBe("▲ No tests ran");
	expect(one("go test ./...", "?   \tshop\t[no test files]")).toBe("▲ No tests ran");
	expect(one("pytest -q", "5 skipped in 0.01s")).toBe("▲ No tests ran");
	// which of them failed
	expect(one("bun test && bun run lint", " 5 pass\n 0 fail\nlint: 3 problems", true)).toBe("✕ lint failed");
	// a pass from before the last edit is not about what stands there now; a text needs no check
	expect(line(ran("bun test", " 5 pass\n 0 fail"), edited("src/a.ts"))).toBe("Edit a.ts +2 −1 | Check 5 tests passed before the last edit");
	expect(line(ran("bun test", " 5 pass\n 0 fail"), edited("README.md"))).toMatch(/✓ 5 tests passed$/);
	expect(line(ran("bun test", " 5 pass\n 0 fail"), edited("src/a.ts"), ran("bun test", " 5 pass\n 0 fail"))).toMatch(/✓ 5 tests passed$/);
	// another service call is another call
	const call = (args: object, isError = false): Said => ({ name: "mcp__crm__update_contact", args, result: text(isError ? "403 forbidden" : "ok"), isError });
	expect(line(call({ id: 1, email: "x" }, true), call({ id: 1, phone: "y" }))).toContain("✕ 1 step failed");
	// a search that finds nothing, and one whose answer decides what runs next
	expect(one("git log --oneline | grep voucher", "(no output)\n\nCommand exited with code 1", true)).not.toContain("✕");
	expect(one("grep -c TODO src/a.ts", "0\n\nCommand exited with code 1", true)).not.toContain("✕");
	expect(one("grep -q ready status.txt && ./deploy.sh", "(no output)\n\nCommand exited with code 1", true)).toContain("✕");
	for (const command of [`echo '${"x".repeat(520)}' > config/prod.json`, `${"echo a\n".repeat(51)}echo x > prod.env`, "sort -u -o words.txt words.txt", "awk 'BEGIN{system(\"rm -rf build\")}'", "uniq a.txt b.txt"]) expect(one(command, "")).toStartWith("Run ");
});

test("in a narrow window how it went outlasts what was looked at", () => {
	const c = chat();
	c.say("", read("a.ts"), ran("make all"), ran("ruff check .", "bash: ruff: command not found\n\nCommand exited with code 127", true), edited("b.ts"), ran("bun test", " 5 pass\n 0 fail"));
	for (const width of [50, 32]) expect(told(c.see(width)[0]!)).toMatch(/▲ ruff.*b\.ts.*✓ 5 tests passed/);
	expect(told(c.see(26)[0]!)).toContain("✓ 5 tests");
});

test("a reply goes only when a gate sent it back and the last one says the same", () => {
	const at = (time: number, words: string) => ({ role: "assistant", timestamp: time, content: [{ type: "text", text: words }] });
	const turn = (back: boolean, first: string, second: string) => {
		const c = chat();
		c.ask();
		c.emit("message_end", { message: at(1, first) });
		if (!back) c.done(); // it was over, and something else starts the next one
		c.emit("message_start", { message: { role: "assistant", content: [] } });
		c.emit("message_end", { message: at(2, second) });
		c.done();
		return [foldedAway(at(1, first)), foldedAway(at(2, second))];
	};
	expect(turn(true, "The totals round once and the test passes.", "The totals round once and the test passes. The changelog has it too.")).toEqual([true, false]);
	expect(turn(true, "The refund test is in tests/test_refund.py.", "All six plan items are closed now.")).toEqual([false, false]);
	expect(turn(false, "The build FAILED: missing symbol foo in x.c.", "The docs upload finished without problems.")).toEqual([false, false]);
});

test("a pass is only said when nothing in the line could hide a failure", () => {
	const said = (command: string, out: string) => {
		const c = chat();
		c.say("x", ran(command, out));
		return told(c.see()[0]!);
	};
	expect(said("pytest -q | tail -3", "3 passed, 2 errors in 0.20s")).toContain("✕ 2 errors in the tests");
	expect(said("bun test a; bun test b", " 1 pass\n 2 fail\n 4 pass\n 0 fail")).toContain("✕ 2 of 7 tests failed");
	expect(said("pytest a; pytest b", "2 failed in 0.1s\n4 passed in 0.1s")).toContain("✕ 2 of 6 tests failed");
	expect(said("npx jest | tail -5", "Test Suites: 1 failed, 1 passed, 2 total\nTests: 3 passed, 3 total")).toContain("✕ 1 error in the tests");
	expect(said("bun test | tail -3", " 0 fail\n 1 error")).toContain("✕ 1 error");
	expect(said("bun test | grep pass", " 4 pass")).not.toContain("✓"); // the count of failures was cut off
	expect(said("bun test a; bun test b", " 4 pass\n 0 fail")).not.toContain("✓"); // the other one said nothing
	expect(said("bun test | tail -5", " 4 pass\n 0 fail\nRan 4 tests")).toContain("✓ 4 tests passed");
	expect(said("cd /tmp/r\nnpm install\nnpm test", "")).toContain("✓ Tests passed");
});

test("a setting never takes a command with it", () => {
	for (const whole of ["set -e || del x; make", "set -x | tee log; make", "set -- $(del x); make", "set -- `del x`; make", "A=${B:-$(del x)} make"]) expect(tidy(whole)).toBe(whole);
	expect(tidy("set -- $(del x)\nmake")).toBe("set -- $(del x); make");
	expect(tidy("A=${B:-x y} make test")).toBe("make test");
	expect(tidy("A=${B:-${C:-x y}}/z make test")).toBe("make test");
	expect(tidy("set -- $A ${B}; make")).toBe("make");
	expect(tidy("set -e; set -x\nmake")).toBe("make");
	expect(tidy("make &&\ncd sub")).toBe("make && cd sub");
	expect(tidy("for d in a b; do\ncd $d\ndone")).toBe("for d in a b; do cd $d; done");
	expect(tidy("cd /x &&\ncd y\nmake")).toBe("make");
});
test("a command of several lines names them all, and a text in it is not a command", () => {
	expect(tidy("echo start\ngit push --force")).toBe("echo start; git push --force");
	expect(tidy("cat > a.txt <<'EOF'\nrm x\nEOF\nbun test")).toBe("cat > a.txt; bun test");
	expect(tidy("python3 -c 'import a; b' && git push")).toBe("a python3 script && git push");
	expect(tidy('echo "shift 1 << 2"\nrm -rf build')).toBe('echo "shift 1 << 2"; rm -rf build');
	expect(tidy("echo $((a<<b))\nmake test")).toBe("echo $((a<<b)); make test");
	expect(tidy("ls # don't stop\nrm -rf dist\necho 'ok'")).toBe("ls; rm -rf dist; echo 'ok'");
	expect(tidy("bash -e ./deploy.sh prod")).toBe("bash -e ./deploy.sh prod");
	expect(tidy("curl a.b/#c \\\n  -o x")).toBe("curl a.b/#c -o x");
	expect(tidy("git commit -m \"$(cat <<'EOF'\nfix: a 5\" pipe\n\nmore\nEOF\n)\"\ngit push --force")).toBe('git commit -m "fix: a 5" pipe…"; git push --force');
	for (const first of ["echo $(( (1 + (2)) << n ))", "let x=1<<n", "echo $[1<<n]", "echo $'it\\'s'", 'echo "$(echo ")" "a")"']) expect(tidy(`${first}\nrm x`)).toBe(`${first}; rm x`);
	// a value that a command makes is a command, not a setting
	expect(tidy("sha=$(git rev-parse HEAD)\necho $sha")).toBe("sha=$(git rev-parse HEAD); echo $sha");
	expect(tidy('out="$(npm test 2>&1)"; echo "$out"')).toBe('out="$(npm test)"; echo "$out"');
	expect(tidy("x=`git status` && export V=$(cat v) && make")).toBe("x=`git status` && export V=$(cat v) && make");
	expect(tidy("set -e; npm ci\nnpm test")).toBe("npm ci; npm test");
	expect(tidy("set -euo pipefail\nset -x && rm old.db\ncd /x\necho ok")).toBe("rm old.db; echo ok");
	expect(tidy("arr=(a b c); make")).toBe("arr=(a b c); make");
	expect(tidy("FOO=a\\ b make")).toBe("make");
	expect(tidy("A=1 B=\"$HOME/x\" C=$D bun test")).toBe("bun test");
	expect(tidy("ls;# don't\nrm x")).toBe("ls; rm x");
	expect(tidy("cat <<\\EOF > f\nsecret\nEOF\nls")).toBe("cat > f; ls");
	for (const piece of [" ", "'", '"', "\n", "<<A\n", "a=b ", "$((", "\"$(", "$(", "/tmp/a ", "${", "A=${B:-", "set -"]) {
		// one quick run in ten will do: a busy machine can hold up some of them, slow code holds up all
		const quick = () => {
			const start = performance.now();
			tidy(`echo "${piece.repeat(20_000)}`);
			tidy(piece.repeat(20_000));
			return performance.now() - start < 100;
		};
		expect([piece, Array(10).fill(0).some(quick)]).toEqual([piece, true]);
	}
	expect(tidy("git commit -m 'one\n\ntwo'")).not.toContain("; ");
});

/** Agents, with how each came back said the way the cards say it. */
function agents() {
	const ways = { failed: "bad", "cut off": "warn", done: "ok" } as const;
	const came = ({ args, text: said, isError }: any) => {
		const word = isError ? "failed" : /cut off/.test(said) ? "cut off" : "done";
		return { name: args.agent ?? "agent", word, tone: ways[word] } as const;
	};
	return chat((name, own) => (name === "atlas_agent" ? besides(name, own, came) : own));
}
const sent = (args: object, out = "DONE", isError = false): Said => ({ name: "atlas_agent", args, result: text(out), isError });

test("an agent that failed stays on screen until the same job came back well, not another one of its role", () => {
	const row = (...steps: Said[]) => {
		const c = agents();
		c.ask();
		c.say("", ...steps);
		c.done();
		return told(c.see()[0]!);
	};
	expect(row(sent({ agent: "implementer", name: "api" }, "boom", true), sent({ agent: "implementer", name: "ui" }))).toBe("Work 2 steps | Agent implementer ✓ done ✕ implementer api failed");
	expect(row(sent({ agent: "verifier", task: "check a" }, "boom", true), sent({ agent: "verifier", task: "check b" }))).toContain("✕ verifier failed");
	expect(row(sent({ agent: "implementer", name: "api" }, "boom", true), sent({ agent: "implementer", name: "api" }))).toBe("Work 2 steps | Agent implementer ✓ done");
	expect(row(sent({ agent: "atlas:explorer", task: "A" }, "boom", true), sent({ agent: "explorer", task: "A" }))).not.toContain("failed");
	expect(row(sent({ agent: "explorer", name: "x" }, 'cut off, resume: "run-12"'), sent({ resume: "run-1" }))).toContain("cut off");
	expect(row(sent({ agent: "implementer", name: "api" }, 'cut off, call atlas_agent with resume: "run-7"'), sent({ resume: "run-7" }))).not.toContain("cut off");
});

test("a program this machine lacks is told at every width", () => {
	for (const width of [30, 45, 75, 120]) {
		const c = chat();
		c.ask();
		c.say("", ran("jq . a", "bash: jq: command not found\n\nCommand exited with code 127", true), ran("make all", "boom", true), ran("sleep 9", "Command aborted", true), ran("bun test", " 0 fail\n 5 pass"));
		c.done();
		expect(told(c.see(width)[0]!)).toMatch(width < 45 ? /▲ / : /▲ jq/);
	}
});

test("a remark keeps names with underscores, sums, addresses and words wider than the window", () => {
	const c = chat();
	c.ask();
	c.say("Now `pkg/__init__.py` and __main__.py get **the fix**, a**2 + b**2, see [the page](https://a.b/c).", read("a.ts"));
	expect(told(c.see(160)[0]!)).toContain("Now pkg/__init__.py and __main__.py get the fix, a**2 + b**2, see the page (https://a.b/c).");
	const globs = chat();
	globs.ask();
	globs.say("I search src/**/*.ts and tests/**/*.ts, then **stop**.", read("a.ts"));
	expect(told(globs.see(160)[0]!)).toContain("I search src/**/*.ts and tests/**/*.ts, then stop.");
	const long = "x".repeat(90);
	c.say(`Look at ${long} now`, read("b.ts"));
	expect(c.see(50)[1]!.join("").replace(/\s/g, "")).toContain(long);
});

test("a click on a line lists its own steps, not one that runs and is told above the prompt", () => {
	const was = panel.doing;
	panel.doing = true as any;
	try {
		const c = chat();
		c.ask();
		c.say("", read("a.ts"), { name: "bash", args: { command: "sleep 100" } });
		c.see();
		c.click(0, 0);
		expect(c.see()[0]!.join("\n")).not.toContain("sleep 100");
	} finally {
		panel.doing = was;
	}
});
