// atlas_ask: a decision for the owner, asked in a dialog they answer with one click. An option may say what it allows
// (a push to one branch, starting on a plan). The dialog shows that, and the pick is recorded as the owner's own answer
// (transcript.ts CHOICE), so the Git guard reads it from there and never has to guess it from prose.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { button, lit, type Row, row, type Segment, space } from "./kit.ts";
import { lead } from "./look.ts";
import type { At } from "./pointer.ts";
import { stripEscapes } from "./strip-escapes.ts";
import { type Allow, CHOICE } from "./transcript.ts";

type Tui = typeof import("@earendil-works/pi-tui");
export interface Option {
	label: string;
	detail?: string;
	recommended?: boolean;
	allows?: Allow[];
}
export interface Question {
	question: string;
	header?: string;
	options: Option[];
	multi?: boolean;
}
export type Picked = { picks: number[] } | "other" | "back" | undefined;

const ACTIONS = ["commit", "push", "merge", "pr", "plan"] as const;
/** A dialog that opens while the owner types must not take their Enter for an answer. */
const SETTLE_MS = 500;
/** The words of the model go to the screen: no escape sequences, one line. */
const clean = (text: unknown) => stripEscapes(String(text ?? "")).replace(/\s+/g, " ").trim();

export function allowText({ action, ref }: Allow): string {
	if (action === "plan") return "start on the plan";
	if (action === "pr") return "open a pull request";
	return action === "commit" ? `commit on ${ref}` : action === "merge" ? `merge into ${ref}` : `push to ${ref}`;
}

/** The questions as they are shown, or what is wrong with them. */
export function questionsOf(raw: unknown): Question[] | string {
	const list = Array.isArray(raw) ? raw : [];
	if (!list.length || list.length > 6) return "Ask one to six questions.";
	const out: Question[] = [];
	for (const q of list) {
		const options: Option[] = [];
		for (const o of Array.isArray(q?.options) ? q.options : []) {
			const allows: Allow[] = [];
			for (const a of Array.isArray(o?.allows) ? o.allows : []) {
				if (!ACTIONS.includes(a?.action)) return `"${clean(a?.action)}" is not something an option can allow. Use ${ACTIONS.join(", ")}.`;
				const ref = clean(a.ref);
				if (a.action !== "plan" && a.action !== "pr" && !/^[\w./-]+$/.test(ref)) return `The option "${clean(o.label)}" allows a ${a.action}: name its one branch in \`ref\`.`;
				allows.push(ref ? { action: a.action, ref } : { action: a.action });
			}
			if (clean(o?.label)) options.push({ label: clean(o.label), detail: clean(o.detail), recommended: o.recommended === true, allows });
		}
		if (!clean(q?.question)) return "A question has no text.";
		if (options.length < 2 || options.length > 8) return `"${clean(q.question)}" needs two to eight options.`;
		out.push({ question: clean(q.question), header: clean(q.header), options, multi: q.multi === true });
	}
	return out;
}

interface Deps extends Pick<Tui, "matchesKey" | "wrapTextWithAnsi" | "visibleWidth"> {
	rows(): number;
	redraw(): void;
	done(result: Picked): void;
	now?(): number;
}

/** One question: its options as rows to click, or to reach with the arrow keys. Nothing is selected at first. */
export function askView(q: Question, at: { index: number; total: number }, deps: Deps) {
	const { matchesKey, wrapTextWithAnsi, visibleWidth } = deps;
	const now = deps.now ?? Date.now;
	const opened = now();
	const chosen = new Set<number>();
	const last = q.options.length; // the row for an answer of their own
	let selected = -1;
	let follow = false; // the keys moved the selection: bring it on screen
	let top = 0;
	let drawn: Row[] = [];
	/** Per option the lines that say what it allows, and which lines were on screen at this width. */
	let allowed: number[][] = [];
	const seen = new Set<number>();
	let seenAt = "";

	const pick = (i: number) => {
		selected = i;
		const unseen = allowed[i]?.find((line) => !seen.has(line));
		if (unseen !== undefined) {
			// an approval nobody could read is none: show it first
			follow = false;
			top = unseen;
			return;
		}
		if (i === last) deps.done("other");
		else if (!q.multi) deps.done({ picks: [i] });
		else if (!chosen.delete(i)) chosen.add(i);
	};
	const finish = () => chosen.size && deps.done({ picks: [...chosen].sort((a, b) => a - b) });

	function draw(width: number, pointer?: At): string[] {
		const line = (...segments: Segment[]) => row(segments, width, visibleWidth);
		const wrap = (text: string, room: number) => (text ? wrapTextWithAnsi(text, Math.max(1, room)) : []);
		const asked = [...wrap(q.question, width).map((text) => line({ text, ink: "text", bold: true })), line()];
		const room = Math.floor(deps.rows() * 0.85) - FRAME_ROWS - 2;
		const fits = room - asked.length >= 6;
		// other widths and a question that moves into the list give the lines other numbers
		if (seenAt !== `${width} ${fits}`) seen.clear();
		seenAt = `${width} ${fits}`;
		const head = fits ? asked : []; // a long question scrolls with its options
		const body: Row[] = fits ? [] : [...asked];
		allowed = [];
		const starts: number[] = [];
		const add = (i: number, o: Option) => {
			starts[i] = body.length;
			const here = i === selected;
			const act = () => pick(i);
			const put = (mark: string, text: string, look: Partial<Segment>, tag = "") => {
				const base = { listed: true, act, ...(here ? { fill: "s2" } : {}) };
				const rest = Math.max(0, width - visibleWidth(mark) - visibleWidth(text) - visibleWidth(tag));
				body.push(line({ ...base, text: mark, ink: here || chosen.has(i) ? "accent" : "faint" }, { ...base, text, ...look }, { ...base, text: tag, ink: "ok", drop: 1 }, { ...base, text: " ".repeat(rest) }));
			};
			const mark = q.multi && i < last ? (chosen.has(i) ? "[x] " : "[ ] ") : i < last ? ` ${i + 1}  ` : " +  ";
			const room = width - 4;
			const tag = o.recommended ? "  recommended" : "";
			const label = wrap(o.label, room);
			for (const [n, text] of label.entries()) put(n ? "    " : mark, text, { ink: "text", bold: here }, n === label.length - 1 && visibleWidth(text) + visibleWidth(tag) <= room ? tag : "");
			allowed[i] = [];
			if (o.allows?.length)
				for (const text of wrap(`Allows: ${o.allows.map(allowText).join(", ")}`, room)) {
					allowed[i]!.push(body.length);
					put("    ", text, { ink: "warn" });
				}
			for (const text of wrap(o.detail ?? "", room)) put("    ", text, { ink: "sub" });
			if (i < last) body.push(line());
		};
		for (const [i, o] of q.options.entries()) add(i, o);
		add(last, { label: "Something else", detail: "Type your own answer" });

		const foot = [
			line(),
			line(
				...(q.multi ? [button(`${lead("send")}Continue`, chosen.size ? "main" : "plain", finish), space()] : []),
				...(at.index ? [button("Back", "plain", () => deps.done("back")), space()] : []),
				{ text: at.total > 1 ? `Question ${at.index + 1} of ${at.total}  ` : "", ink: "faint", drop: 1 },
				{ text: q.multi ? "Space marks, Enter continues" : "Click, or arrows and Enter", ink: "faint", drop: 2 },
			),
		];
		const height = Math.max(1, room - head.length);
		if (follow && selected >= 0) {
			const end = (starts[selected + 1] ?? body.length) - 1;
			top = Math.min(starts[selected]!, Math.max(top, end - height + 1));
		}
		follow = false;
		top = Math.max(0, Math.min(top, body.length - height));
		if (body.length > height) foot[0] = line({ text: top + height < body.length ? "More below" : "More above", ink: "faint" });
		for (let i = top; i < Math.min(body.length, top + height); i++) if (room > head.length) seen.add(i); // in a window this low the row is cut off
		drawn = [...head, ...body.slice(top, top + height), ...foot];
		return lit(drawn, pointer);
	}

	return {
		render: draw,
		handleInput(data: string) {
			if (now() - opened < SETTLE_MS) return;
			const is = (key: Parameters<Tui["matchesKey"]>[1]) => matchesKey(data, key);
			const go = (i: number) => {
				selected = (i + last + 1) % (last + 1);
				follow = true;
			};
			if (is("escape") || is("ctrl+c")) return deps.done(undefined);
			if (is("up")) go(selected < 0 ? last : selected - 1);
			else if (is("down") || is("tab")) go(selected + 1);
			else if (is("left") && at.index) return deps.done("back");
			else if (/^[1-9]$/.test(data) && Number(data) <= last) go(Number(data) - 1);
			else if (is("space") && q.multi && selected >= 0) pick(selected);
			else if (is("enter") && q.multi && chosen.size && selected !== last) finish();
			else if (is("enter") && selected >= 0) pick(selected);
			deps.redraw();
		},
		handleMouse(event: TuiMouseEvent): any {
			const hot = !!drawn[event.y]?.hot(event.x);
			if (event.type === "move") return { handled: true, hot };
			if (event.type === "wheel") top += event.wheelDelta ?? 0;
			else if (event.button !== "left" || !hot) return;
			else if (event.type === "press") return { handled: true };
			else if (event.type !== "click" || (event.clickCount ?? 1) > 1) return;
			else drawn[event.y]!.click(event.x);
			deps.redraw();
			return { handled: true };
		},
		invalidate() {},
	};
}

async function show(ctx: ExtensionContext, q: Question, at: { index: number; total: number }, signal?: AbortSignal): Promise<Picked> {
	const tui = await import("@earendil-works/pi-tui");
	return ctx.ui.custom<Picked>(
		(screen, theme, _keys, done) => {
			signal?.addEventListener("abort", () => done(undefined), { once: true });
			const view = askView(q, at, { matchesKey: tui.matchesKey, wrapTextWithAnsi: tui.wrapTextWithAnsi, visibleWidth: tui.visibleWidth, rows: () => screen.terminal.rows, redraw: () => screen.requestRender(), done });
			return framed(view, theme, tui.visibleWidth, { title: q.header || "Your decision", close: () => done(undefined) });
		},
		{ overlay: true, overlayOptions: { anchor: "center", width: "70%", minWidth: 40, maxHeight: "90%", margin: 1 } },
	);
}

type Answered = { text: string; typed: boolean; allows: Allow[] };
/** Asks them one by one, with a way back. Undefined when the owner closed the dialog. */
export async function askAll(questions: Question[], ask: (q: Question, at: { index: number; total: number }) => Promise<Picked>, type: (q: Question) => Promise<string | undefined>): Promise<Answered[] | undefined> {
	const answers: Answered[] = [];
	for (let index = 0; index < questions.length; ) {
		const q = questions[index]!;
		const picked = await ask(q, { index, total: questions.length });
		if (!picked) return undefined;
		if (picked === "back") {
			index = Math.max(0, index - 1);
			continue;
		}
		if (picked === "other") {
			const text = (await type(q))?.trim();
			if (!text) continue; // changed their mind: the question again
			answers[index] = { text, typed: true, allows: [] };
		} else {
			const options = picked.picks.map((i) => q.options[i]!);
			answers[index] = { text: options.map((o) => o.label).join("; "), typed: false, allows: options.flatMap((o) => o.allows ?? []) };
		}
		index++;
	}
	return answers;
}

const reply = (text: string, allows: Allow[] = []) => ({ content: [{ type: "text" as const, text }], details: { allows } });

export function registerAsk(pi: ExtensionAPI, asker = show) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_ASK")) return;
	pi.registerTool({
		name: "atlas_ask",
		label: "Ask the owner",
		description:
			"Ask the owner one to six decisions in a dialog they answer with a click, and get the answers back in the same turn. Use it in place of a question in your reply. " +
			"Finish the work that does not depend on the answer first. Mark at most one option per question `recommended`. " +
			"When an option means a commit, push, merge or pull request may happen, or that work on a plan may start, say so in `allows`: the owner sees it, and picking it is their approval, so you do not ask again. " +
			"Never put a question here that a file or a command can answer.",
		parameters: {
			type: "object",
			properties: {
				questions: {
					type: "array",
					description: "One to six questions",
					items: {
						type: "object",
						properties: {
							question: { type: "string", description: "The whole question, in plain words" },
							header: { type: "string", description: "Two to four words for the title" },
							multi: { type: "boolean", description: "More than one option may be picked" },
							options: {
								type: "array",
								description: "Two to eight. An answer in the owner's own words is always offered as well.",
								items: {
									type: "object",
									properties: {
										label: { type: "string", description: "A few words" },
										detail: { type: "string", description: "What it means or costs, in one sentence" },
										recommended: { type: "boolean" },
										allows: {
											type: "array",
											items: {
												type: "object",
												properties: { action: { type: "string", enum: [...ACTIONS] }, ref: { type: "string", description: "The one branch it is about; needed for commit, push and merge (the branch merged into)" } },
												required: ["action"],
											},
										},
									},
									required: ["label"],
								},
							},
						},
						required: ["question", "options"],
					},
				},
			},
			required: ["questions"],
		} as any,
		async execute(_id: string, params: any, signal: AbortSignal | undefined, _update: unknown, ctx: ExtensionContext) {
			const questions = questionsOf(params?.questions);
			if (typeof questions === "string") throw new Error(questions);
			if (ctx.mode !== "tui") return reply("Nobody can see a dialog here. Put the question at the top of your reply under `DECISION NEEDED:` with numbered options, and end the turn.");
			const answers = await askAll(questions, (q, at) => (signal?.aborted ? Promise.resolve(undefined) : asker(ctx, q, at, signal)), (q) => ctx.ui.input(q.question, "Your answer"));
			if (!answers || signal?.aborted) return reply("The owner closed the question without an answer. Nothing was decided or allowed. Finish what does not depend on it, then end the turn.");
			const allows = answers.flatMap((a) => a.allows);
			// what the options passed over would have allowed: an earlier yes to it no longer stands
			const refuses = questions.flatMap((q) => q.options.flatMap((o) => o.allows ?? [])).filter((a) => !allows.some((b) => b.action === a.action && b.ref === a.ref));
			// the words too: "stop, don't push" ends an earlier yes, whatever this question was about
			pi.appendEntry(CHOICE, { allows, refuses, said: answers.map(({ text, typed }) => ({ text, typed })) });
			const said = questions.map((q, i) => `${i + 1}. ${q.question}\n   Answer: ${answers[i]!.text}`).join("\n");
			return reply(`The owner answered:\n${said}${allows.length ? `\nThis allows: ${allows.map(allowText).join(", ")}. Go ahead without asking again.` : ""}`, allows);
		},
	} as any);
}
