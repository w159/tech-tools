import { expect, mock, test } from "bun:test";
import { textWidth } from "../plugins/atlas/mod/ui/width.ts";
import { piTui } from "./installed-pi.ts";
import * as helpers from "./tui-stub";

const installedTui = piTui(); // before another test file moves HOME

mock.module("@earendil-works/pi-tui", () => ({ ...helpers, matchesKey: (data: string, id: string) => data === id, }));
const { registerCards } = await import("./cards");

delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_CARDS;

const theme: any = { fg: (_: string, s: string) => s };

function host() {
	const messages: Record<string, any> = {};
	const resolvers: any[] = [];
	const pi = { registerMessageRenderer: (t: string, r: any) => (messages[t] = r), registerToolRenderer: (r: any) => resolvers.push(r) };
	registerCards(undefined, pi as any);
	return { messages, resolvers };
}

const draw = (component: any, width = 80): string[] => {
	const lines = component.render(width).map((l: string) => l.replace(/\x1b\[[0-9;]*m/g, ""));
	for (const line of lines) expect(textWidth(line)).toBeLessThanOrEqual(width);
	return lines;
};

const REASON = `[atlas] Definition-of-done gate: the following condition(s) are not met:
- (b) No verification ran. Run the tests and show the output. ✅ 日本語テキスト ${"long ".repeat(40)}
- (k) Record the lesson.`;

test("the stop card says what is still open, and expands to every word", () => {
	const render = host().messages["atlas-stop"];
	const message = { customType: "atlas-stop", content: REASON };
	for (const width of [20, 80, 200]) {
		const short = draw(render(message, { expanded: false }, theme), width);
		const all = draw(render(message, { expanded: true }, theme), width);
		expect(short).toHaveLength(1);
		expect(all.join("").replace(/\s/g, "")).toContain("(k)Recordthelesson.");
	}
	const short = draw(render(message, { expanded: false }, theme), 200).join("\n");
	expect(short).toMatch(/! Gate +Reply sent back/);
	expect(short).toContain("No independent check is recorded: Have the verifier confirm the change");
	expect(short).toMatch(/ and 1 more +[▸>]$/);
	expect(short).not.toMatch(/\(k\)|\(b\)|\[atlas\]/); // the gate's own letters say nothing to a person
	expect(message.content).toBe(REASON);
	expect(render({ content: "" }, { expanded: false }, theme)).toBeUndefined();
});

test("a click on the stop card opens every word, stays open when Pi draws it again, and closes", () => {
	const render = host().messages["atlas-stop"];
	const message = { content: REASON, timestamp: 77 };
	const card = render(message, { expanded: false }, theme);
	const click = { type: "click", button: "left", x: 4, y: 0 };
	expect(draw(card, 120)).toHaveLength(1);
	expect(draw(card, 120)[0]!.trimEnd()).toMatch(/ [▸>]$/);
	expect(card.handleMouse({ ...click, type: "move" })).toBeUndefined();
	expect(card.handleMouse(click)).toEqual({ handled: true });
	expect(draw(card, 120).join("")).toContain("(k) Record the lesson.");
	const again = render(message, { expanded: false }, theme);
	expect(draw(again, 120).join("")).toContain("(k) Record the lesson.");
	again.handleMouse(click);
	expect(draw(again, 120)).toHaveLength(1);
});

const tool = (name: string) => host().resolvers[0](name, () => ({ renderShell: "default" }));
const context = (extra: object = {}) => ({ isError: false, durationMs: 62_000, state: {}, ...extra });

test("the same refusal again is one line, a new one is told whole", () => {
	const render = host().messages["atlas-stop"];
	const say = (reason: string, timestamp: number, expanded = false) => draw(render({ content: reason, timestamp }, { expanded }, theme), 120);
	const other = `${REASON}\n- (f) docs drift; add it`;
	expect(say(other, 1)[0]).toContain("No independent check is recorded");
	expect(say(other, 2).map((l) => l.trimEnd())).toEqual(["  ! Gate        Reply sent back again  ▸"]);
	expect(say(other, 1)[0]).toContain("No independent check is recorded"); // the first keeps its words when it is drawn again
	expect(say(other, 2, true).length).toBeGreaterThan(3);
});

test("atlas_agent rows show role, name, state, duration and outcome", () => {
	const r = tool("atlas_agent");
	const args = { agent: "atlas:explorer", name: "explore-auth", task: "GOAL: map the auth flow. DELIVERABLE: notes" };
	const report = "STATUS: PARTIAL\nSTEPS: read\nDELIVERABLE: auth lives in src/auth.ts\n\x1b[31mred\x1b[0m\ttab";
	const result = { content: [{ type: "text", text: report }], details: { status: "PARTIAL" } };
	for (const width of [20, 80, 200]) {
		draw(r.renderCall(args, theme, context()), width);
		draw(r.renderResult(result, { expanded: true, isPartial: false }, theme, context()), width);
	}
	const at = context();
	const call = r.renderCall(args, theme, at);
	const short = draw(r.renderResult(result, { expanded: false, isPartial: false }, theme, at));
	expect(short).toEqual(["                auth lives in src/auth.ts"]);
	const rows = draw(call);
	expect(rows).toHaveLength(1); // what it was asked shows when it is opened
	expect(rows[0]).toMatch(/^ {2}● Agent +▲ explorer explore-auth +\W?partial\W? +1:02 $/);
	expect(draw(r.renderCall(args, theme, context({ expanded: true })))[1]).toBe("                map the auth flow.");
	const all = draw(r.renderResult(result, { expanded: true, isPartial: false }, theme, context())).join("\n");
	expect(all).toContain("STEPS: read");
	expect(all).not.toContain("\x1b");
	const live = { content: [{ type: "text", text: "explore-auth: 3 tool calls; now read a.ts" }] };
	expect(draw(r.renderResult(live, { expanded: false, isPartial: true }, theme, context()))[0]).toBe("                3 tool calls; now read a.ts");
	const failed = { content: [{ type: "text", text: "explorer timed out after 900s\n\nresume it" }] };
	const lost = context({ isError: true });
	expect(draw(r.renderResult(failed, { expanded: false, isPartial: false }, theme, lost))[0]).toBe("                explorer timed out after 900s");
	expect(draw(r.renderCall(args, theme, lost))[0]).toMatch(/Agent +✕.*failed/);
	const off = context({ isError: true });
	expect(draw(r.renderResult({ content: [{ type: "text", text: "explorer aborted" }] }, { expanded: false, isPartial: false }, theme, off))).toEqual([]);
	expect(draw(r.renderCall(args, theme, off))[0]).toMatch(/Agent +▲.*stopped/); // the owner stopped it; nothing broke
});

test("a dispatch a gate turned away reads as steering, not as a failure", () => {
	const r = tool("atlas_agent");
	const at = context({ isError: true });
	const no = { content: [{ type: "text", text: "LOOP - do this work yourself in this conversation: you already hold the context. Add a line." }] };
	expect(draw(r.renderResult(no, { expanded: false, isPartial: false }, theme, at))[0]).toBe("                do this work yourself in this conversation");
	expect(draw(r.renderCall({ agent: "atlas:explorer", name: "x" }, theme, at))[0]).toMatch(/Agent +▲.*held back by Atlas/);
});

test("atlas_team rows read a refused action as failed", () => {
	const r = tool("atlas_team");
	const at = context();
	const no = { content: [{ type: "text", text: '{"ok": false, "error": "no tmux"}' }] };
	expect(draw(r.renderResult(no, { expanded: false, isPartial: false }, theme, at))[0]).toContain("no tmux");
	const [head] = draw(r.renderCall({ action: "spawn", class: "implement", effort: "medium", task: "port it" }, theme, at));
	expect(head).toMatch(/✕ Team spawn implement\/medium.*failed/);
});

test("other tools keep their renderers, and the knob and workers register nothing", () => {
	const next = { renderShell: "self" };
	expect(host().resolvers[0]("bash", () => next)).toBe(next);
	for (const name of ["ATLAS_PI_CARDS", "ATLAS_PI_WORKER"]) {
		process.env[name] = name === "ATLAS_PI_CARDS" ? "off" : "1";
		expect(host().resolvers).toHaveLength(0);
		delete process.env[name];
	}
});

function expectLinesFit(lines: string[], width: number, measure: (line: string) => number) {
	for (const line of lines) expect(measure(line)).toBeLessThanOrEqual(width);
}

/** At every width and fold state, no line is too wide, and the open card keeps all 80 emoji. */
function expectCardsFit(r: ReturnType<typeof tool>, result: object, emoji: string, measure: (line: string) => number) {
	for (const width of [20, 80, 200])
		for (const expanded of [false, true]) {
			const lines: string[] = r.renderResult(result, { expanded, isPartial: false }, theme, context()).render(width);
			expectLinesFit(lines, width, measure);
			if (expanded) expect(lines.slice(1).join("").split(emoji).length - 1).toBe(80);
		}
}

test("emoji with a variation selector never makes a card line wider than Pi's measure", async () => {
	const real = await import(installedTui);
	mock.module("@earendil-works/pi-tui", () => ({ ...real }));
	for (const emoji of ["\u25b6\ufe0f", "\u27a1\ufe0f", "\u23f1\ufe0f", "\u00a9\ufe0f"]) {
		const r = tool("atlas_agent");
		const report = `DELIVERABLE: ${emoji.repeat(80)}`;
		const result = { content: [{ type: "text", text: report }] };
		expectCardsFit(r, result, emoji, real.visibleWidth);
	}
});

test("C1 controls and a newline in the name stay out of the line", () => {
	const lines = tool("atlas_agent").renderCall({ agent: "explorer", name: "a\nb\u009b2J" }, theme, context()).render(80);
	expect(lines).toHaveLength(1);
	expect(lines[0]).toMatch(/explorer a b/);
	expect(lines[0]).not.toMatch(/[\u0080-\u009f\n]/);
});

test("a verdict is a pill in its own color, and a report's Markdown marks are not shown", () => {
	const r = tool("atlas_agent");
	const say = (report: string) => {
		const at = context();
		const body = draw(r.renderResult({ content: [{ type: "text", text: report }], details: { status: "DONE" } }, { expanded: false, isPartial: false }, theme, at));
		return [draw(r.renderCall({ agent: "atlas:verifier", name: "v" }, theme, at))[0], ...body];
	};
	expect(say("**FAIL.** The `row` is empty at 20 cells.\n\nmore")).toEqual([expect.stringMatching(/Agent +▲ verifier v +\W?not passed/), "                The row is empty at 20 cells."]);
	expect(say("## PASS - all four hold")).toEqual([expect.stringMatching(/Agent +verifier v +\W?passed/), "                all four hold"]);
});
