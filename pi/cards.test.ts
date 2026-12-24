import { expect, mock, test } from "bun:test";
import { textWidth } from "../plugins/atlas/mod/design/theme.ts";
import * as helpers from "./tui-stub";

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
	const lines = component.render(width);
	for (const line of lines) expect(textWidth(line)).toBeLessThanOrEqual(width);
	return lines;
};

const REASON = `[atlas] Definition-of-done gate: the following condition(s) are not met:
- (b) No verification ran. Run the tests and show the output. ✅ 日本語テキスト ${"long ".repeat(40)}
- (k) Record the lesson.`;

test("the stop card names the gate and the rule, and expands to every word", () => {
	const render = host().messages["atlas-stop"];
	const message = { customType: "atlas-stop", content: REASON };
	for (const width of [20, 80, 200]) {
		const short = draw(render(message, { expanded: false }, theme), width);
		const all = draw(render(message, { expanded: true }, theme), width);
		expect(short.length).toBeLessThanOrEqual(5);
		expect(all.join("").replace(/\s/g, "")).toContain("(k)Recordthelesson.");
	}
	const short = draw(render(message, { expanded: false }, theme), 200).join("\n");
	expect(short).toContain("Definition-of-done gate");
	expect(short).toContain("Run the tests and show the output.");
	expect(short).not.toContain("(k)");
	expect(message.content).toBe(REASON);
	expect(render({ content: "" }, { expanded: false }, theme)).toBeUndefined();
});

const tool = (name: string) => host().resolvers[0](name, () => ({ renderShell: "default" }));
const context = (extra: object = {}) => ({ isError: false, durationMs: 62_000, ...extra });

test("atlas_agent rows show role, name, state, duration and outcome", () => {
	const r = tool("atlas_agent");
	const args = { agent: "atlas:explorer", name: "explore-auth", task: "GOAL: map the auth flow. DELIVERABLE: notes" };
	const report = "STATUS: PARTIAL\nSTEPS: read\nDELIVERABLE: auth lives in src/auth.ts\n\x1b[31mred\x1b[0m\ttab";
	const result = { content: [{ type: "text", text: report }], details: { status: "PARTIAL" } };
	for (const width of [20, 80, 200]) {
		draw(r.renderCall(args, theme), width);
		draw(r.renderResult(result, { expanded: true, isPartial: false }, theme, context()), width);
	}
	expect(draw(r.renderCall(args, theme))).toEqual(["atlas_agent explorer explore-auth", "map the auth flow."]);
	const short = draw(r.renderResult(result, { expanded: false, isPartial: false }, theme, context()));
	expect(short).toHaveLength(1);
	expect(short[0]).toMatch(/^● partial 1:02  auth lives in src\/auth\.ts$/);
	const all = draw(r.renderResult(result, { expanded: true, isPartial: false }, theme, context())).join("\n");
	expect(all).toContain("STEPS: read");
	expect(all).not.toContain("\x1b");
	const live = { content: [{ type: "text", text: "explore-auth: 3 tool calls; now read a.ts" }] };
	expect(draw(r.renderResult(live, { expanded: false, isPartial: true }, theme, context()))[0]).toBe("● running  explore-auth: 3 tool calls; now read a.ts");
	const failed = { content: [{ type: "text", text: "explorer timed out after 900s\n\nresume it" }] };
	expect(draw(r.renderResult(failed, { expanded: false, isPartial: false }, theme, context({ isError: true, durationMs: undefined })))[0]).toBe("● failed  explorer timed out after 900s");
});

test("atlas_team rows read a refused action as failed", () => {
	const r = tool("atlas_team");
	expect(draw(r.renderCall({ action: "spawn", class: "implement", effort: "medium", task: "port it" }, theme))).toEqual(["atlas_team spawn implement/medium", "port it"]);
	const no = { content: [{ type: "text", text: '{"ok": false, "error": "no tmux"}' }] };
	expect(draw(r.renderResult(no, { expanded: false, isPartial: false }, theme, context()))[0]).toStartWith("● failed");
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

const installedTui = `${process.env.HOME}/.pi/agent/install/releases/1.11.0/node_modules/@earendil-works/pi-tui/dist/index.js`;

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
	const lines = tool("atlas_agent").renderCall({ agent: "explorer", name: "a\nb\u009b2J" }, theme).render(80);
	expect(lines).toEqual(["atlas_agent explorer a b"]);
});
