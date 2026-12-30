import "./tui-stub.ts";
import { afterEach, expect, test } from "bun:test";
import { can } from "./look.ts";
import { diffLines, heldBack, quiet, registerTools, wrap } from "./tools.ts";

afterEach(() => {
	delete process.env.ATLAS_PI_TOOLS;
	can(process.env);
});
const theme = {} as any;
/** A call and its result, drawn as Pi would. */
function drawn(name: string, args: object, result?: object, { isError = false, expanded = false, durationMs = 10, own = undefined as any, width = 80 } = {}) {
	const renderers = quiet(name, own);
	const context: any = { state: {}, args, isError, isPartial: !result, expanded, durationMs };
	const call: any = renderers.renderCall!(args, theme, context);
	const body: any = result && renderers.renderResult!(result as any, { expanded, isPartial: false }, theme, context);
	const lines: string[] = [...call.render(width), ...(body?.render(width) ?? [])];
	for (const line of lines) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(width);
	return lines.map((l) => Bun.stripANSI(l).trimEnd());
}
const text = (t: string, details?: object) => ({ content: [{ type: "text", text: t }], details });

test("one line says what was done, to what, and how it went", () => {
	expect(drawn("read", { path: "app.py" }, text("a\nb\nc"))).toEqual(["  ≡ Read        app.py  3 lines"]);
	expect(drawn("bash", { command: "# run them\nbun test" }, text("...\n 3 pass\n"), { durationMs: 62_000 })).toEqual([expect.stringMatching(/^ {2}› Run +bun test +1:02$/), "                 3 pass"]);
	expect(drawn("grep", { pattern: "round", path: "shop" }, text("a:1\nb:2"))).toEqual(["  ◎ Search      round in shop  2 matches"]);
	expect(drawn("find", { pattern: "*.md" }, text("No files found"))[0]).toContain("nothing found");
	expect(drawn("write", { path: "a.md", content: "x\ny" }, text("ok"))).toEqual(["  ± Edit        Write a.md  +2"]);
	expect(drawn("bash", { command: "sleep 9" })[0]).toMatch(/^ {2}› Run +\S sleep 9$/);
	expect(drawn("mcp__lean__ctx_read", { path: "src/a.ts" }, text("x"))[0]).toContain("a.ts");
});

test("a failure says why, an edit shows its lines", () => {
	const failed = drawn("bash", { command: "bun test" }, text(Array.from({ length: 20 }, (_, i) => `line ${i}`).join("\n")), { isError: true });
	expect(failed[0]).toMatch(/Run +✕ bun test/);
	expect(failed.at(-1)).toContain("line 19"); // the end of the output has the verdict
	expect(failed.length).toBe(4); // three lines say why; a click shows the rest
	const diff = " 1 def add(a, b):\n-2     return a - b\n+2     return a + b\n 3 \n 4 far";
	const edit = drawn("edit", { path: "app.py" }, text("ok", { diff }));
	expect(edit[0]).toBe("  ± Edit        app.py  +1 −1");
	expect(edit.slice(1).map((l) => l.trim())).toEqual(["1   def add(a, b):", "2 -     return a - b", "2 +     return a + b", "3"]);
	expect(diffLines(Array.from({ length: 40 }, (_, i) => `+${i} x`).join("\n"), 60, 12)).toHaveLength(12);
});

test("a gate's word is steering, and Atlas's own scripts are named without their paths", () => {
	const held = drawn("bash", { command: "git push" }, text("DENY - not on main: use a branch. More."), { isError: true });
	expect(held).toEqual(["  › Run         ▲ git push  held back by Atlas", "                not on main"]);
	expect(heldBack("DENY (phase gate) - editing product code (/x/app.py) needs ledger phase `implement`; at `theory`. Do that.")).toBe("Edits wait for a failing test");
	// the other gates begin in their own way
	expect(heldBack("atlas git policy: refusing a force push of protected branch main (the default branch). That is never automated; the user runs it.")).toBe("refusing a force push of protected branch main (the default branch)");
	expect(heldBack("atlas git policy (prs=ask): opening a pull request is the user's call. Ask.")).toBe("opening a pull request is the user's call");
	expect(heldBack("[atlas gate] Recall first: run one claude-mem search for this project.")).toBe("Recall first");
	expect(heldBack("fallow-gate: blocked by fallow 2.90.0 at /x\n{}")).toBe("blocked by fallow 2.90.0 at /x");
	expect(heldBack("make: *** [atlas] Error 2")).toBeUndefined();
	expect(heldBack("ERROR - disk full")).toBeUndefined();
	for (const said of ["HTTP - 500 server error", "TEST - connection refused"]) expect(heldBack(said)).toBeUndefined();
	expect(heldBack("bash: no such file")).toBeUndefined();
	const script = "python3 /home/me/.claude/plugins/atlas/19.3.0/scripts/atlas_phase.py advance --session 0d0b";
	expect(drawn("bash", { command: script }, text("advanced implement -> verify"))).toEqual([]); // the panel says the phase
	expect(drawn("bash", { command: script }, text("advanced implement -> verify"), { expanded: true })[0]).toBe("  □ Atlas       phase advance  implement to verify");
	expect(drawn("bash", { command: script }, text("needs a failing test"), { isError: true })[0]).toBe("  □ Atlas       ✕ phase advance");
	expect(drawn("bash", { command: script.replace("phase.py advance", "quality.py show") }, text("6 runs"))).toEqual(["  □ Atlas       quality show  6 runs"]);
	expect(drawn("bash", { command: `${script} && rm x` }, text("ok"))[0]).toMatch(/Run +python3/); // more than Atlas's script is shown as it is
});

test("opened, Pi's own view is shown whole; without one the full text", () => {
	const own = { renderCall: () => ({ render: () => ["$ the whole command"] }), renderResult: () => ({ render: () => ["all", "of", "it"] }) };
	expect(drawn("bash", { command: "x" }, text("t"), { expanded: true, own }).slice(-4).map((l) => l.trim())).toEqual(["$ the whole command", "all", "of", "it"]);
	expect(drawn("bash", { command: "x" }, text("a\nb\nc"), { expanded: true }).slice(1).map((l) => l.trim())).toEqual(["command: x", "a", "b", "c"]);
});

test("escape codes in arguments and output never reach the screen; any width fits", () => {
	for (const width of [8, 20, 200]) {
		const lines = drawn("bash", { command: "echo \x1b[2J調査担当🧑‍🚀 ".repeat(9) }, text("\x1b]0;x\x07ok\x1b[31m"), { width });
		expect(lines.join("")).not.toMatch(/\x1b|\x07/);
	}
});

test("a call through an MCP adapter is one of the steps, named by the tool it reaches", () => {
	const seen: any[] = [];
	registerTools(undefined, { registerToolRenderer: (f: any) => seen.push(f) } as any);
	const own = { renderShell: "self", renderCall() {} };
	for (const name of ["mcp", "mcp__tickets"]) expect(seen[0](name, () => own)).not.toBe(own); // MCP adapter
	const args = { board: "Help Desk" };
	expect(drawn("mcp", { tool: "tickets_list_open", args: JSON.stringify(args) }, text("x"))[0]).toBe("  + Tool        Tickets list open Help Desk");
	expect(drawn("mcp__tickets", { tool: "list_open", args }, text("x"))[0]).toBe("  + Tool        List open Help Desk");
	expect(drawn("mcp", { tool: "list_open", args: "{torn" }, text("x"))[0]!.trim()).toBe("+ Tool        List open");
	expect(drawn("mcp", { search: "open tickets" }, text("x"))[0]).toBe("  ◎ Search      open tickets");
	expect(drawn("mcp", {}, text("x"))[0]).toBe("  ◎ Search      MCP servers");
});

test("off switches, and tools that draw themselves, keep their own look", () => {
	const seen: any[] = [];
	registerTools(undefined, { registerToolRenderer: (f: any) => seen.push(f) } as any);
	const own = { renderShell: "self" };
	expect(seen[0]("other_tool", () => own)).toBe(own);
	expect(seen[0]("atlas_agent", () => own)).toBe(own);
	const plan = { ...own, renderCall() {}, renderResult() {} };
	expect(seen[0]("todo_write", () => plan)).not.toBe(plan); // the plan is one of the steps (steps.ts)
	expect(seen[0]("bash", () => ({}))).not.toEqual({});
	process.env.ATLAS_PI_TOOLS = "off";
	registerTools(undefined, { registerToolRenderer: (f: any) => seen.push(f) } as any);
	expect(seen).toHaveLength(1);
});

test("a word that exactly fills the line leaves no space or empty line behind", () => {
	expect(wrap("abcdefghij kl", 5)).toEqual(["abcde", "fghij", "kl"]);
	expect(wrap("abcdefghij ", 5)).toEqual(["abcde", "fghij"]);
	expect(wrap("abcdefg kl m", 5)).toEqual(["abcde", "fg kl", "m"]);
	expect(wrap("a\n\nb", 5)).toEqual(["a", "", "b"]);
	expect(wrap("abcd  ef", 4)).toEqual(["abcd", "ef"]);
	expect(wrap("abcd  ", 4)).toEqual(["abcd"]);
	expect(wrap("    longword", 8)).toEqual(["longword"]);
	expect(wrap("  if x", 8)).toEqual(["  if x"]);
});
