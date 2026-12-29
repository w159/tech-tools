// The move bar: the quick buttons as pills above the prompt. /moves or ctrl+alt+m lists them all.
// Which buttons there are, their order and their words: move-data.ts.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { pill, type Row, row, type Segment, space } from "./kit.ts";
import { barOf, type Learn, type Move, startMoves } from "./move-data.ts";

const SHORTCUT = "ctrl+alt+m"; // no Pi default binds it (docs/keybindings.md)
const WIDGET = "atlas-moves";

// ---------- screen ----------
type Tui = typeof import("@earendil-works/pi-tui");

/** The row above the prompt: at most five moves and "more". */
export function barRow(moves: Move[], width: number, visibleWidth: Tui["visibleWidth"], act: (move: Move) => void, more: () => void): Row {
	const segments: Segment[] = [space()];
	barOf(moves).forEach((m, i) => segments.push(pill(m.label, m.ink, () => act(m), i + 1), { ...space(), drop: i + 1 }));
	segments.push(pill("more", "soft", more));
	return row(segments, width, visibleWidth);
}

export function registerMoves(view: Pick<ExtensionAPI, "on"> | { on(event: string, handler: (event: any, ctx: any) => unknown): void }, pi: ExtensionAPI, learn?: Learn) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_MOVES")) return;
	let onScreen = false;
	let tui: Tui | undefined;
	let close: (() => void) | undefined;
	let ctx: ExtensionContext | undefined;
	const data = startMoves(view, pi, learn);

	/** Puts the row up, redraws it, or takes it away. */
	function show() {
		try {
			if (!ctx || !tui) return;
			if (!data.bar().length) {
				if (onScreen) ctx.ui.setWidget(WIDGET, undefined);
				onScreen = false;
				return;
			}
			const at = ctx;
			const { visibleWidth } = tui;
			onScreen = true;
			at.ui.setWidget(
				WIDGET,
				() => {
					let drawn: Row | undefined;
					let edit = false;
					return {
						render(width: number) {
							try {
								drawn = barRow(data.bar(), width, visibleWidth, (m) => data.use(m, edit), () => void open(at));
								return [drawn.line];
							} catch {
								return [];
							}
						},
						handleMouse(event: TuiMouseEvent) {
							if (event.button !== "left" && event.button !== "right") return;
							if (event.type === "press") return { handled: true };
							if (event.type !== "click" || event.y !== 0) return;
							edit = event.shift || event.button === "right";
							try {
								// a double click must not send twice
								if ((event.clickCount ?? 1) === 1) drawn?.click(event.x);
							} catch {
								// never into Pi
							}
							return { handled: true };
						},
						invalidate() {},
					};
				},
				{ placement: "aboveEditor" },
			);
		} catch {
			// cosmetic only
		}
	}

	async function open(at: ExtensionContext) {
		if (at.mode !== "tui" || close) return;
		close = () => {}; // claimed before the first await
		try {
			tui ??= await import("@earendil-works/pi-tui");
			const { matchesKey, truncateToWidth, wrapTextWithAnsi, visibleWidth } = tui;
			const picked = await at.ui.custom<{ move: Move; edit: boolean } | undefined>(
				(screen, theme, _keys, done) => {
					close = () => done(undefined);
					let selected = Math.max(0, data.list().findIndex((m) => !m.off));
					let top = 0; // first move on screen
					let shown = 0;
					let scroll = 0; // first line of the text on screen
					let page = 1;
					let note = "";
					let buttons: Row | undefined;
					let buttonsAt = -1;
					const select = (index: number) => {
						selected = Math.max(0, Math.min(data.list().length - 1, index));
						scroll = 0;
						note = "";
					};
					const pick = (edit: boolean) => {
						const move = data.list()[selected];
						if (!move) return;
						if (move.off) note = `Cannot send: ${move.off}`;
						else done({ move, edit });
					};

					const draw = (width: number): string[] => {
						const moves = data.list();
						selected = Math.min(selected, moves.length - 1);
						const rows = screen.terminal.rows;
						const height = Math.max(8, Math.min(Math.floor(rows * 0.85), rows - 2) - FRAME_ROWS);
						shown = Math.min(moves.length, Math.max(3, height - 7));
						top = Math.max(0, Math.min(selected, Math.max(top, selected - shown + 1), moves.length - shown));
						const column = Math.max(...moves.map((m) => visibleWidth(m.label))) + 2;
						const list = moves.slice(top, top + shown).map((m, i) => {
							const gap = space(Math.max(1, column - visibleWidth(m.label) - 1));
							const tag: Segment = m.off ? { text: ` ${m.label} `, ink: "dim" } : pill(m.label, m.ink);
							const room = width - 2 - visibleWidth(tag.text) - gap.text.length;
							const about = room > 3 ? truncateToWidth(m.off ?? m.about, room) : "";
							return row([{ text: top + i === selected ? "> " : "  ", ink: "pink", bold: true }, tag, gap, { text: about, ink: m.off ? "dim" : "soft" }], width, visibleWidth).line;
						});
						const move = moves[selected];
						const all = move?.off ? [] : wrapTextWithAnsi(move?.text ?? "", Math.max(1, width));
						page = Math.max(1, height - shown - 3);
						scroll = Math.max(0, Math.min(scroll, all.length - page));
						const text = all.slice(scroll, scroll + page);
						const head = row([{ text: "Moves", ink: "cyan", bold: true }], width, visibleWidth).line;
						const title = move?.off ? `${move.label}: ${move.off}` : `Sends${all.length > page ? ` (pgup/pgdn ${scroll + text.length}/${all.length})` : ""}`;
						const label = row([{ text: truncateToWidth(note || title, width), ink: note ? "red" : "purple", bold: true }], width, visibleWidth).line;
						buttons = row(
							[pill("enter send", "green", () => pick(false)), space(), pill("e edit", "yellow", () => pick(true)), space(), pill("esc close", "soft", () => done(undefined)), { text: "  up/down move", ink: "dim", drop: 1 }],
							width,
							visibleWidth,
						);
						const out = [head, ...list, label, ...text];
						buttonsAt = out.length;
						return [...out, buttons.line].map((line) => truncateToWidth(line, width));
					};

					return framed(
						{
							render(width: number) {
								try {
									return draw(width);
								} catch {
									return [truncateToWidth("Moves cannot be drawn. esc closes.", width)];
								}
							},
							handleInput(data: string) {
								const is = (key: Parameters<Tui["matchesKey"]>[1]) => matchesKey(data, key);
								if (is("escape") || is("ctrl+c") || is("q")) return done(undefined);
								if (is("up")) select(selected - 1);
								else if (is("down")) select(selected + 1);
								else if (is("pageUp")) scroll -= page;
								else if (is("pageDown")) scroll += page;
								else if (is("enter")) pick(false);
								else if (is("e")) pick(true);
								screen.requestRender();
							},
							handleMouse(event: TuiMouseEvent) {
								if (event.type === "wheel") select(selected + Math.sign(event.wheelDelta ?? 0));
								else if (event.button !== "left") return;
								else if (event.type === "press") return { handled: true };
								else if (event.type !== "click") return;
								else if (event.y === buttonsAt) buttons?.click(event.x);
								else if (event.y >= 1 && event.y <= shown) select(top + event.y - 1);
								else return;
								screen.requestRender();
								return { handled: true };
							},
							invalidate() {},
						},
						theme,
						visibleWidth,
					);
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: "80%", minWidth: 40, maxHeight: "85%", margin: 1 } },
			);
			if (picked) data.use(picked.move, picked.edit);
		} catch {
			// cosmetic only
		} finally {
			close = undefined;
		}
	}

	data.onChange(show);
	view.on("session_start", async (_event, at) => {
		ctx = at;
		onScreen = false;
		tui ??= await import("@earendil-works/pi-tui");
		show();
	});
	view.on("session_shutdown", () => {
		close?.();
		if (onScreen) ctx?.ui.setWidget(WIDGET, undefined);
		onScreen = false;
		ctx = undefined;
	});
	pi.registerCommand("moves", { description: "Send one of your usual requests", handler: async (_args, at) => open(at) });
	pi.registerShortcut(SHORTCUT, { description: "Open the move list", handler: async (at) => open(at) });
}
