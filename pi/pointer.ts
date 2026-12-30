// The mouse over Atlas's own parts of the screen: what lies under it is lit, and over a button the pointer is a hand.
// Pi hands out move events but never says that the pointer left, so watch() clears what nobody claimed.
import { lit, type Row } from "./kit.ts";
import { can } from "./look.ts";

export interface At {
	x: number;
	y: number;
}
type Screen = { requestRender(): void; terminal?: { write(text: string): void } };

let owner: object | undefined;
let at: At | undefined;
let claimed = false;
let hand = false;
let screen: Screen | undefined;

const shape = (next: boolean) => {
	if (hand === next || !can().native) return;
	hand = next;
	screen?.terminal?.write(`\x1b]22;${next ? "pointer" : "default"}\x1b\\`);
};
/** Where the pointer is inside `part`, or undefined when it is elsewhere. */
export const over = (part: object): At | undefined => (owner === part ? at : undefined);
/** `part` says the pointer is on it; `hot` when a click there does something. True when that changes the picture. */
export function claim(part: object, x: number, y: number, hot: boolean): boolean {
	claimed = true;
	shape(hot);
	const same = owner === part && at?.x === x && at.y === y;
	owner = part;
	at = { x, y };
	return !same;
}
export function letGo() {
	owner = at = undefined;
	shape(false);
}

const WATCHED = Symbol.for("atlas.pointer");
/** Clears the light when a move ends on nothing of ours. */
export function watch(tui: any) {
	screen = tui;
	// shortcut: a Pi internal, checked on 1.12.0; without it a lit button stays lit until the next one.
	if (typeof tui?.handleMouseEvent !== "function") return;
	const known = !!tui[WATCHED];
	// Pi loads this file again for /reload and for another session, on the same screen: the newest load keeps the light
	tui[WATCHED] = (raw: any, handle: (raw: any) => void) => {
		claimed = false;
		handle(raw);
		const moved = (raw?.button & 35) === 35; // motion with no button held
		if (!moved || claimed || !owner) return;
		letGo();
		tui.requestRender();
	};
	if (known) return;
	const handle = tui.handleMouseEvent.bind(tui);
	tui.handleMouseEvent = (raw: any) => tui[WATCHED](raw, handle);
}

/** A component made of rows: it draws them, lights what the pointer is on and passes clicks to them. */
export function clickable(draw: (width: number) => Row[], after: () => void = () => {}) {
	let rows: Row[] = [];
	const part = {
		render(width: number): string[] {
			try {
				rows = draw(width);
				return lit(rows, over(part));
			} catch {
				rows = [];
				return []; // cosmetic only: a part that fails is absent
			}
		},
		handleMouse(event: { type: string; button: string; x: number; y: number; clickCount?: number }) {
			const hot = !!rows[event.y]?.hot(event.x);
			if (event.type === "move") return { handled: true, render: claim(part, event.x, event.y, hot) };
			if (event.button !== "left" || !hot) return undefined; // selecting text stays Pi's
			if (event.type === "press") return { handled: true };
			if (event.type !== "click") return undefined;
			try {
				// a double click must not run it twice
				if ((event.clickCount ?? 1) === 1) rows[event.y]!.click(event.x);
			} catch {
				// never into Pi
			}
			after();
			return { handled: true };
		},
		invalidate() {},
	};
	return part;
}
