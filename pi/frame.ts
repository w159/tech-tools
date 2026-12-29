// The one dialog of Atlas: a raised surface with a title and a way out, over the dimmed screen (backdrop.ts).
import { clip } from "../plugins/atlas/mod/ui/line.ts";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import { lead } from "./look.ts";
import { button, paint, row, space, type Row } from "./kit.ts";
import { can, onSurface, tokens } from "./look.ts";
import { type At, claim, over } from "./pointer.ts";

/** Rows the dialog adds; an overlay leaves them free when it works out its own height. */
export const FRAME_ROWS = 4;
/** Cells it adds on each side: the edge and the padding. */
const SIDE = 3;
/** Rows above the content: the edge, the title, a blank one. */
const ABOVE = 3;

type Inner = { render(width: number, at?: At): string[]; handleMouse(event: TuiMouseEvent): { handled: boolean } | undefined };
export interface FrameOptions {
	title?: string;
	/** Closes it: the button at the top right. */
	close?: () => void;
}
/** The components that are dialogs: the screen behind them is dimmed. */
export const dialogs = new WeakSet<object>();

/** The top and bottom edge of a surface: half a cell of it, so the padding is even on all sides and the corners are soft. */
export function edges(width: number, color: string): [top: string, bottom: string] {
	const across = Math.max(0, width - 2);
	if (can().ascii) return [paint(" ".repeat(width), { fill: color }), paint(" ".repeat(width), { fill: color })];
	return [paint(`▗${"▄".repeat(across)}▖`, { ink: color }), paint(`▝${"▀".repeat(across)}▘`, { ink: color })];
}
/** A line on a surface with soft sides. */
export function walled(line: string, width: number, color: string, visibleWidth: (text: string) => number): string {
	if (can().ascii) return onSurface(` ${line}`, color, width, visibleWidth);
	return `${paint("▐", { ink: color })}${onSurface(line, color, width - 2, visibleWidth)}${paint("▌", { ink: color })}`;
}

export function framed<T extends Inner>(inner: T, _theme: unknown, visibleWidth: (text: string) => number, options: FrameOptions = {}): T {
	let head: Row | undefined;
	let headRow = 1;
	const dialog = {
		...inner,
		render(width: number) {
			if (width < 12) return inner.render(width);
			const room = width - 2 * SIDE;
			const at = over(dialog);
			const { color, ascii } = can();
			const close = options.close ? button(`${lead("close")}Close`, "ghost", options.close) : undefined;
			// the way out stays, whatever the title is called
			const title = { text: clip(options.title ?? "Atlas", Math.max(4, room - (close ? visibleWidth(close.text) + 1 : 0))), bold: true, ink: "text" };
			head = row(close ? [title, space(Math.max(1, room - visibleWidth(title.text) - visibleWidth(close.text))), close] : [title], room, visibleWidth);
			const heading = head.draw(at?.y === headRow ? at.x - SIDE : undefined);
			const body = [heading, "", ...inner.render(room, at && { x: at.x - SIDE, y: at.y - ABOVE })];
			if (!color) {
				const [h, v, corners] = ascii ? ["-", "|", "++++"] : ["─", "│", "╭╮╰╯"];
				const line = (text: string) => `${v}  ${text}${" ".repeat(Math.max(0, room - visibleWidth(text)))}  ${v}`;
				return [`${corners[0]}${h.repeat(width - 2)}${corners[1]}`, ...body.map(line), `${corners[2]}${h.repeat(width - 2)}${corners[3]}`];
			}
			const fill = tokens().s1;
			const [top, bottom] = edges(width, fill);
			return [top, ...body.map((line) => walled(`  ${line}`, width, fill, visibleWidth)), bottom];
		},
		handleMouse(event: TuiMouseEvent) {
			const x = event.x - SIDE;
			const y = event.y - ABOVE;
			if (event.type === "move") {
				const result: any = inner.handleMouse({ ...event, x, y });
				const hot = event.y === headRow ? !!head?.hot(x) : result?.hot === true;
				return { handled: true, render: claim(dialog, event.x, event.y, hot) || result?.render === true };
			}
			if (event.y === headRow && head?.hot(x) && event.button === "left") {
				if (event.type === "click") head.click(x);
				return { handled: true };
			}
			return inner.handleMouse({ ...event, x, y });
		},
	};
	dialogs.add(dialog);
	return dialog as T;
}
