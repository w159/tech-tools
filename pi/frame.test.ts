import { afterEach, expect, test } from "bun:test";
import { dialogShown, dimBehindDialogs } from "./backdrop.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { button, lit, type Row, row, space } from "./kit.ts";
import { can } from "./look.ts";
import { type At, claim, clickable, letGo, over, watch } from "./pointer.ts";
import { harmonize } from "./look.ts";
import { plainErrors, registerScreen } from "./screen.ts";
import { visibleWidth } from "./tui-stub.ts";

afterEach(() => {
	letGo();
	can(process.env);
});
const click = (x: number, y: number) => ({ type: "click", button: "left", x, y }) as any;
const move = (x: number, y: number) => ({ type: "move", button: "none", x, y }) as any;

function dialog(seen: string[]) {
	let rows: Row[] = [];
	return framed(
		{
			render: (width: number, at?: At) => lit((rows = [row([button("Send", "main", () => void seen.push("send")), space(), { text: "words" }], width, visibleWidth)]), at),
			handleMouse: (event: any): any => (event.type === "move" ? { handled: true, hot: rows[event.y]?.hot(event.x) } : rows[event.y]?.click(event.x) ? { handled: true } : undefined),
		},
		undefined,
		visibleWidth,
		{ title: "A dialog with quite a long title", close: () => void seen.push("close") },
	);
}

test("a dialog has a title, one way out that stays at any width, and clicks land where they show", () => {
	can({ TERM: "xterm-256color" });
	const seen: string[] = [];
	const d = dialog(seen);
	for (const width of [30, 60, 120]) {
		const lines = d.render(width).map((l) => Bun.stripANSI(l));
		expect(lines).toHaveLength(1 + FRAME_ROWS);
		for (const line of lines) expect(visibleWidth(line)).toBe(width);
		for (const word of ["Close", "Send"]) {
			const y = lines.findIndex((l) => l.includes(word));
			expect(d.handleMouse(click(lines[y]!.indexOf(word), y))).toEqual({ handled: true });
		}
	}
	expect(seen).toEqual(["close", "send", "close", "send", "close", "send"]);
	can({ TERM: "xterm-256color", NO_COLOR: "1" });
	expect(d.render(40)[0]).toBe(`╭${"─".repeat(38)}╮`);
	can({ TERM: "xterm-256color", NO_COLOR: "1", ATLAS_ASCII: "1" });
	expect(d.render(40)[0]).toBe(`+${"-".repeat(38)}+`);
});

test("what the pointer is on is lit, the pointer is a hand there, and both end when it leaves", () => {
	can({ TERM_PROGRAM: "ghostty" });
	const written: string[] = [];
	let frames = 0;
	let target: any;
	const tui: any = { requestRender: () => void frames++, terminal: { write: (t: string) => void written.push(t) }, handleMouseEvent: (raw: any) => target?.handleMouse(move(raw.x, raw.y)) };
	watch(tui);
	const part = clickable((width) => [row([button("Go", "plain", () => {}), space(3)], width, visibleWidth)]);
	const rest = part.render(20)[0]!;
	target = part;
	tui.handleMouseEvent({ button: 35, x: 1, y: 0 });
	expect(part.render(20)[0]).not.toBe(rest);
	expect(written).toEqual(["\x1b]22;pointer\x1b\\"]);
	target = undefined;
	tui.handleMouseEvent({ button: 35, x: 9, y: 9 });
	expect(part.render(20)[0]).toBe(rest);
	expect(written.at(-1)).toBe("\x1b]22;default\x1b\\");
	expect(frames).toBe(1);
	expect(over(part)).toBeUndefined();
	expect(claim(part, 1, 0, false)).toBe(true);
	expect(claim(part, 1, 0, false)).toBe(false); // the same cell is no new picture
	expect(part.handleMouse(click(8, 0))).toBeUndefined(); // words are not buttons: selecting them stays Pi's
});

test("the screen behind an Atlas dialog is dimmed, behind anything else it is not", () => {
	can({ TERM: "xterm-256color" });
	let top: any;
	const tui: any = { compositeOverlays: (lines: string[]) => lines, getTopmostVisibleOverlay: () => (top ? { component: top } : undefined) };
	expect(dimBehindDialogs(tui)).toBe(true);
	const line = ["\x1b[38;2;200;200;200mhello\x1b[0m", "\x1b_Ga=p\x1b\\"];
	expect(tui.compositeOverlays(line)).toEqual(line);
	expect(dialogShown()).toBe(false);
	top = {};
	expect(tui.compositeOverlays(line)).toEqual(line);
	top = dialog([]);
	const dimmed = tui.compositeOverlays(line);
	expect(dimmed[0]).not.toBe(line[0]);
	expect(Bun.stripANSI(dimmed[0])).toBe("hello");
	expect(dimmed[1]).toBe(line[1]); // a picture's commands are no text
	expect(dialogShown()).toBe(true);
	expect(dimBehindDialogs({})).toBe(false); // a Pi without these parts: the screen just stays bright
});

test("the module that sets this up survives a Pi whose insides moved", () => {
	const on: Record<string, any> = {};
	registerScreen({ on: (name, fn) => void (on[name] = fn) });
	expect(Object.keys(on)).toEqual(["session_start", "session_shutdown"]);
	expect(harmonize({ name: "system", fgAnsi: {}, bgAnsi: null })).toBe(false);
	expect(() => watch({})).not.toThrow();
	expect(() => on.session_shutdown()).not.toThrow();
});

test("a provider's error shows its message, and the stored message keeps all of it", () => {
	const shown: any[] = [];
	class AssistantMessageComponent {
		updateContent(message: any, streaming?: boolean) {
			shown.push(message.errorMessage, streaming);
		}
	}
	plainErrors({ AssistantMessageComponent });
	plainErrors({ AssistantMessageComponent }); // once is enough
	const raw = '400 {"type":"error","error":{"message":"The request is too large"}}';
	const message = { stopReason: "error", errorMessage: raw };
	const part = new AssistantMessageComponent();
	part.updateContent(message, true);
	part.updateContent({ stopReason: "error", errorMessage: "fetch failed" });
	expect(shown).toEqual(["400: The request is too large", true, "fetch failed", undefined]);
	expect(message.errorMessage).toBe(raw);
	expect(() => plainErrors({})).not.toThrow();
});
