// The box around an Atlas overlay: without it the transcript behind runs straight into the overlay's text.
import type { Theme } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";

/** Rows the box adds; an overlay leaves them free when it works out its own height. */
export const FRAME_ROWS = 2;

type Inner = { render(width: number): string[]; handleMouse(event: TuiMouseEvent): { handled: boolean } | undefined };

export function framed<T extends Inner>(inner: T, theme: Theme | undefined, visibleWidth: (text: string) => number): T {
	const border = (text: string) => theme?.fg?.("border", text) ?? text;
	return {
		...inner,
		render(width: number) {
			if (width < 8) return inner.render(width);
			const room = width - 4;
			const rows = inner.render(room).map((line) => {
				const end = line.includes("\x1b") ? "\x1b[0m" : ""; // a cut line may leave its color on
				return `${border("│")} ${line}${end}${" ".repeat(Math.max(0, room - visibleWidth(line)))} ${border("│")}`;
			});
			return [border(`╭${"─".repeat(width - 2)}╮`), ...rows, border(`╰${"─".repeat(width - 2)}╯`)];
		},
		handleMouse: (event: TuiMouseEvent) => inner.handleMouse({ ...event, x: event.x - 2, y: event.y - 1 }),
	};
}
