import { expect, test } from "bun:test";
import { closeOnOutsideClick } from "./click-outside.ts";

/** A TUI with one panel that needs `escs` presses of esc to close. */
function screen(escs = 1) {
	let left = escs;
	const keys: string[] = [];
	const tui: any = { overlayStack: [], requestRender() {}, getTopmostVisibleOverlay: () => tui.overlayStack.at(-1), dispatchMouseToOverlay: (event: any) => ({ hit: !!event.inside }) };
	tui.overlayStack.push({ component: { handleInput: (key: string) => (keys.push(key), --left || tui.overlayStack.pop()) } });
	return { tui, keys };
}
const press = { type: "press", button: "left" };

test("a left press outside closes the panel, and its click goes nowhere", () => {
	const { tui, keys } = screen();
	expect(closeOnOutsideClick(tui)).toBe(true);
	expect(tui.dispatchMouseToOverlay(press)).toEqual({ hit: true });
	expect(keys).toEqual(["\x1b"]);
	expect(tui.overlayStack).toEqual([]);
	expect(tui.dispatchMouseToOverlay({ type: "release", button: "left" })).toEqual({ hit: false });
	expect(tui.dispatchMouseToOverlay({ type: "click", button: "left" })).toEqual({ hit: true });
	// the next click is an ordinary one
	expect(tui.dispatchMouseToOverlay(press)).toEqual({ hit: false });
	expect(tui.dispatchMouseToOverlay({ type: "click", button: "left" })).toEqual({ hit: false });
});

test("a panel on a detail page closes with one click too, a stubborn one gets three tries", () => {
	const deep = screen(2);
	closeOnOutsideClick(deep.tui);
	deep.tui.dispatchMouseToOverlay(press);
	expect(deep.tui.overlayStack).toEqual([]);
	const stuck = screen(9);
	closeOnOutsideClick(stuck.tui);
	stuck.tui.dispatchMouseToOverlay(press);
	expect(stuck.keys.length).toBe(3);
});

test("inside, other buttons and the wheel change nothing", () => {
	const { tui, keys } = screen();
	closeOnOutsideClick(tui);
	closeOnOutsideClick(tui); // twice wraps once
	for (const event of [{ ...press, inside: true }, { type: "press", button: "right" }, { type: "wheel" }]) tui.dispatchMouseToOverlay(event);
	expect(keys).toEqual([]);
});

test("a Pi without these methods is left alone", () => {
	const tui = { overlayStack: [] };
	expect(closeOnOutsideClick(tui)).toBe(false);
	expect(tui).toEqual({ overlayStack: [] });
});
