// The quick buttons above the prompt, there when Atlas is at rest. "More", /moves or ctrl+alt+m lists them all.
// Which buttons there are, their order and their words: move-data.ts.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import { textOf } from "./rows.ts";
import { type Answer, answersOf, RESCUE } from "./answers.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { pictureNow } from "./board.ts";
import type { View as Picture } from "../plugins/atlas/mod/ui/model.ts";
import { usageNow } from "./footer.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { board, type Button, button, lit, paint, type Row, row, type Segment, space, submitLine } from "./kit.ts";
import { lead, tokens } from "./look.ts";
import { barOf, type Learn, type Move, startMoves } from "./move-data.ts";
import { cut } from "./tools.ts";
import { type At, claim, over } from "./pointer.ts";
import { steps } from "./todos.ts";
import { newer } from "./version.ts";

const SHORTCUT = "ctrl+alt+m"; // no Pi default binds it (docs/keybindings.md)
const WIDGET = "atlas-moves";
/** The buttons' row in the widget: a blank one keeps them off the conversation. */
const ROW = 1;

// ---------- screen ----------
type Tui = typeof import("@earendil-works/pi-tui");

/** How a button looks: the first one that has something to do leads, trouble has the color of trouble. */
function look(move: Move, first: boolean): Button {
	if (move.state === "urgent") return first ? "bad" : "warn";
	return first && move.state === "ready" ? "main" : "plain";
}

/** The row above the prompt: the answers Atlas waits for, or at most five moves; then "More". */
export function barRow(moves: Move[], width: number, visibleWidth: Tui["visibleWidth"], act: (move: Move) => void, more: () => void, answers: readonly Answer[] = [], answer: (chosen: Answer) => void = () => {}, update?: Answer): Row {
	const segments: Segment[] = [space()];
	// a choice is the owner's: none of the answers to a question is drawn as the one to take
	// They stand out as a group, because the work waits for one of them.
	// every answer has a button: in a narrow window they all get shorter, none goes
	const most = Math.max(4, Math.floor((width - 2) / Math.max(1, answers.length)) - 3);
	const long = 1 + answers.reduce((sum, a) => sum + visibleWidth(a.label) + 3, 0) > width;
	const fit = (label: string) => (long && visibleWidth(label) > most ? cut(label, most) : label);
	const rescue = answers.some((a) => RESCUE.includes(a));
	answers.forEach((a, i) => segments.push(rescue ? button(a.label, i ? "plain" : "main", () => answer(a), i + 1) : { ...button(fit(a.label), "plain", () => answer(a)), ink: tokens().accent }, { ...space(), drop: rescue ? i + 1 : 0 }));
	// while Atlas waits for an answer only trouble is worth a button of its own
	barOf(answers.length ? moves.filter((m) => m.state === "urgent") : moves).forEach((m, i) => segments.push(button(m.label, look(m, i === 0), () => act(m), i + 1), { ...space(), drop: i + 1 }));
	if (update) segments.push({ ...button(update.label, "ok", () => answer(update), 1), drop: 1 }, { ...space(), drop: 1 });
	segments.push(button(`${lead("more")}More`, "plain", more, answers.length && !rescue ? 1 : undefined));
	return row(segments, width, visibleWidth);
}

/** The answers to a question, or the ways out of an error. */
export function offersFor(answers: readonly Answer[], picture: { status: Picture["status"]; next?: string } | undefined, context = 100): readonly Answer[] {
	if (answers.length || picture?.status !== "failed") return answers;
	// the same request into a full context fails again, so there compacting comes first
	const [again, compact, model] = RESCUE as [Answer, Answer, Answer];
	if (!/compact/i.test(picture.next ?? "")) return [again, model];
	// a session that is nearly empty has nothing to compact
	return context >= 20 ? [compact, model, again] : [model, again];
}
/** The moves that fit how the turn ended; the list behind "More" has them all. */
export function fitting(moves: Move[], status: Picture["status"] | undefined, plan: readonly { state: string }[], proof: string): Move[] {
	// after /reload the plan is still there and the state starts over
	const finished = (status === "done" || status === "ready") && proof !== "unproven" && plan.length > 0 && plan.every((s) => s.state === "done");
	const open = status === "blocked" || proof === "unproven";
	return moves.filter((m) => !(m.id === "finish" && finished) && !(m.id === "commit" && open));
}

export function registerMoves(view: Pick<ExtensionAPI, "on"> | { on(event: string, handler: (event: any, ctx: any) => unknown): void }, pi: ExtensionAPI, learn?: Learn) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_MOVES")) return;
	let onScreen = false;
	let tui: Tui | undefined;
	let close: (() => void) | undefined;
	let ctx: ExtensionContext | undefined;
	let answers: Answer[] = [];
	const data = startMoves(view, pi, learn);
	/** An update that came while this Pi runs, read when Atlas comes to rest. */
	let update: Answer | undefined;
	const offers = () => offersFor(answers, pictureNow(), usageNow()?.meters.find((m) => m.label === "Context")?.percent);
	const bar = () => fitting(data.bar(), pictureNow()?.status, steps(), board().proof.state);
	const answer = (chosen: Answer, edit: boolean) => {
		if (!ctx) return;
		if (chosen.command) {
			// what is typed stays: the command goes through the prompt
			const draft = ctx.ui.getEditorText();
			if (submitLine(chosen.text) && draft) ctx.ui.setEditorText(draft);
		} else if (edit) {
			const draft = ctx.ui.getEditorText();
			ctx.ui.setEditorText(draft.trim() ? `${draft}\n${chosen.text}` : chosen.text);
		}
		// through the prompt, so the click counts as the owner's own words
		else if (ctx.isIdle() && !submitLine(chosen.text)) pi.sendUserMessage(chosen.text);
	};

	/** Puts the row up, redraws it, or takes it away. */
	function show() {
		try {
			if (!ctx || !tui) return;
			const ready = newer();
			update = ready ? { label: `Load Atlas ${ready}`, text: "/reload", command: true } : undefined;
			if (!bar().length && !offers().length && !update) {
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
					const part = {
						render(width: number) {
							try {
								drawn = barRow(bar(), width, visibleWidth, (m) => data.use(m, edit), () => void open(at), offers(), (a) => answer(a, edit), update);
								return ["", drawn.draw(over(part)?.x)];
							} catch {
								return [];
							}
						},
						handleMouse(event: TuiMouseEvent) {
							const hot = event.y === ROW && !!drawn?.hot(event.x);
							if (event.type === "move") return { handled: true, render: claim(part, event.x, event.y, hot) };
							if (!hot || (event.button !== "left" && event.button !== "right")) return;
							if (event.type === "press") return { handled: true };
							if (event.type !== "click") return;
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
					return part;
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
					let every = false; // the ones with nothing to send now, too
					const moves = () => {
						const list = data.list();
						// what fits how the turn ended comes first
						const fit = fitting(list.filter((m) => !m.off), pictureNow()?.status, steps(), board().proof.state);
						return [...fit, ...list.filter((m) => !fit.includes(m) && (every || !m.off))];
					};
					let selected = 0;
					let top = 0; // first move on screen
					let shown = 0;
					let scroll = 0; // first line of the text on screen
					let page = 1;
					let note = "";
					const select = (index: number) => {
						selected = Math.max(0, Math.min(moves().length - 1, index));
						scroll = 0;
						note = "";
					};
					const pick = (edit: boolean) => {
						const move = moves()[selected];
						if (!move) return;
						if (move.off) note = `Nothing to send: ${move.off}`;
						else done({ move, edit });
					};

					let list = { from: 0, count: 0 };
					let drawn: Row[] = [];
					const draw = (width: number, at?: At): string[] => {
						const line = (...segments: Segment[]) => row(segments, width, visibleWidth);
						const fit = (text: string, cells: number) => (cells > 1 ? truncateToWidth(text, cells, "…").replace(/\x1b\[[0-9;]*m/g, "") : "");
						const listed = moves();
						const rest = data.list().length - listed.length;
						selected = Math.max(0, Math.min(selected, listed.length - 1));
						const height = Math.max(8, Math.min(Math.floor(screen.terminal.rows * 0.8), screen.terminal.rows - 2) - FRAME_ROWS);
						shown = Math.min(listed.length, Math.max(3, height - 8));
						top = Math.max(0, Math.min(selected, Math.max(top, selected - shown + 1), listed.length - shown));
						const column = Math.min(Math.max(0, ...listed.map((m) => visibleWidth(m.label))) + 3, Math.floor(width / 2));
						const out: Row[] = [];
						list = { from: 0, count: shown };
						listed.slice(top, top + shown).forEach((m, i) => {
							const here = top + i === selected;
							const base = { listed: true, ...(here ? { fill: "s2" } : {}), act: () => select(top + i) };
							const label = fit(m.label, column - 2);
							const about = fit(m.off ?? m.learned ?? m.about, width - column - 2);
							out.push(line({ ...base, text: here ? "▌ " : "  ", ink: "accent" }, { ...base, text: label.padEnd(column), ink: m.off ? "faint" : m.state === "urgent" ? "bad" : "text", bold: here }, { ...base, text: about, ink: m.off ? "faint" : "sub" }, { ...base, text: " ".repeat(Math.max(0, width - column - 2 - visibleWidth(about))) }));
						});
						const move = listed[selected];
						const all = move?.off ? [] : wrapTextWithAnsi(move?.text ?? "", Math.max(1, width));
						page = Math.max(1, height - shown - 5);
						scroll = Math.max(0, Math.min(scroll, all.length - page));
						const text = all.slice(scroll, scroll + page);
						out.push(line());
						if (!listed.length) out.push(line({ text: "Nothing to send right now.", ink: "sub" }));
						else out.push(note || move?.off ? line({ text: fit(note || `Nothing to send: ${move!.off}`, width), ink: note ? "warn" : "faint" }) : line({ text: "Sends", ink: "faint" }, { text: all.length > page ? `  lines ${scroll + 1} to ${scroll + text.length} of ${all.length}` : "", ink: "faint" }));
						for (const t of text) out.push(line({ text: t, ink: "sub" }));
						out.push(line());
						if (move && !move.off) out.push(line(button(`${lead("send")}Send`, "main", () => pick(false)), space(), button(`${lead("edit")}Edit first`, "plain", () => pick(true))));
						else out.push(line());
						if (rest || every) {
							const more = button(every ? "Only what fits now" : `Show ${rest} more`, "ghost", () => { every = !every; select(0); });
							out[out.length - 1] = line(...(move && !move.off ? [button(`${lead("send")}Send`, "main", () => pick(false)), space(), { ...button(`${lead("edit")}Edit first`, "plain", () => pick(true)), drop: 1 }, space()] : []), { ...more, drop: 2 });
						}
						drawn = out;
						return lit(out, at);
					};

					return framed(
						{
							render(width: number, at?: At) {
								try {
									return draw(width, at);
								} catch {
									return [paint("The buttons cannot be drawn.", { ink: "bad" })];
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
							handleMouse(event: TuiMouseEvent): any {
								const hot = !!drawn[event.y]?.hot(event.x);
								if (event.type === "move") return { handled: true, hot };
								if (event.type === "wheel") event.y >= list.from && event.y < list.count ? select(selected + Math.sign(event.wheelDelta ?? 0)) : (scroll += event.wheelDelta ?? 0);
								else if (event.button !== "left" || !hot) return;
								else if (event.type === "press") return { handled: true };
								else if (event.type !== "click") return;
								else {
									const again = event.y < list.count && top + event.y === selected && (event.clickCount ?? 1) === 2;
									if (again) pick(false);
									else drawn[event.y]!.click(event.x);
								}
								screen.requestRender();
								return { handled: true };
							},
							invalidate() {},
						},
						theme,
						visibleWidth,
						{ title: "Quick actions", close: () => done(undefined) },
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
	view.on("agent_start", () => {
		answers = [];
	});
	view.on("message_end", (event) => {
		if (event.message?.role === "assistant") answers = answersOf(textOf(event.message.content));
	});
	view.on("agent_settled", show);
	view.on("session_shutdown", () => {
		answers = [];
		close?.();
		if (onScreen) ctx?.ui.setWidget(WIDGET, undefined);
		onScreen = false;
		ctx = undefined;
	});
	pi.registerCommand("moves", { description: "Send one of your usual requests", handler: async (_args, at) => open(at) });
	pi.registerShortcut(SHORTCUT, { description: "Open the move list", handler: async (at) => open(at) });
}
