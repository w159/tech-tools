// The side panel: every fact of the session in one place, beside the conversation instead of on top of the prompt.
// It is there in Pi's full-screen mode from 118 columns on; board.ts opens it and hands it the live session. Below that
// width, in the regular mode and after /atlas hide, summaryRow() says the most important part of it in one line.
import { stripEscapes } from "./strip-escapes.ts";
import { looksName } from "../plugins/atlas/mod/ui/card.ts";
import type { View } from "../plugins/atlas/mod/ui/model.ts";
import { clock, sentence } from "../plugins/atlas/mod/ui/words.ts";
import { type Board, button, type Proof, type Row, row, type Segment, space } from "./kit.ts";
import { can, icon, lead, type Tone } from "./look.ts";
import type { Repo } from "./repo.ts";
import type { Step } from "./todos.ts";

export interface Measure {
	visibleWidth(text: string): number;
	truncateToWidth(text: string, width: number, ellipsis?: string): string;
	wrapTextWithAnsi(text: string, width: number): string[];
}
export interface Meter {
	label: string;
	percent: number;
	/** What it is a share of, or when it starts over. */
	detail: string;
	/** Whose limit it is. */
	by?: string;
}
export interface SideFacts {
	project: string;
	repo?: Repo;
	view: View;
	steps: Step[];
	planMissing: boolean;
	proof: Proof;
	learned?: Board["learned"];
	agents: { name: string; doing: string; secs: number }[];
	/** Commands that run in the background, with the last line each printed. */
	jobs: { name: string; doing: string; secs: number }[];
	meters: Meter[];
	/** "plan", "$1.20", or "" when nothing was spent. */
	spent: string;
	tokens: string;
	/** What each provider cost, where the session used more than one. */
	providers?: { name: string; label: string }[];
	/** What other extensions say. */
	notes: string[];
	/** The spinner's cell now. */
	spin: string;
}
/** What a click on a part opens; undefined when that screen is switched off. */
export type Open = (command: string) => (() => void) | undefined;

const MARK: Record<Step["state"], [mark: string, tone: Tone]> = { done: ["✓", "ok"], unchecked: ["◐", "warn"], now: ["●", "accent"], held: ["◌", "warn"], next: ["○", "faint"] };
/** How long ago, in the largest unit that fits. */
export function ago(at: number, now = Date.now()): string {
	const s = Math.max(0, (now - at) / 1000);
	return s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)}m ago` : s < 86400 ? `${Math.floor(s / 3600)}h ago` : `${Math.floor(s / 86400)}d ago`;
}
const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

/** What the session is doing, as one word a person would use, and its color. */
export function stateOf({ view, proof }: Pick<SideFacts, "view" | "proof">): { word: string; mark: string; tone: Tone } {
	switch (view.status) {
		case "working":
			return { word: "Working", mark: "●", tone: "accent" };
		case "checking":
			return { word: "Checking the work", mark: "●", tone: "accent" };
		case "between":
			return { word: sentence(view.word), mark: "◌", tone: "accent" };
		case "waiting":
			return { word: "Waiting for you", mark: "◆", tone: "warn" };
		case "failed":
			return { word: "Failed", mark: "✕", tone: "bad" };
		case "blocked":
			return { word: "Not finished", mark: "▲", tone: "warn" };
		case "stopped":
			return { word: view.headline.startsWith("Stopped") ? "Stopped" : "Paused", mark: "■", tone: "warn" };
		case "done":
			// a reply that ends the turn is not proof that the change works
			return proof.state === "failed" ? { word: "Finished, check failing", mark: "▲", tone: "bad" } : proof.state === "unproven" ? { word: "Finished, not checked", mark: "▲", tone: "warn" } : { word: "Done", mark: "✓", tone: "ok" };
		default:
			return { word: "Ready", mark: "○", tone: "faint" };
	}
}
/** What was asked, or what the headline says when nothing was. */
const subject = (view: View) => view.about ?? (view.status === "ready" ? "" : view.headline);
/** What the owner should know about the state, when the word alone does not say it. */
function remark(view: View): { text: string; tone: Tone }[] {
	const next = view.next ? [{ text: view.next, tone: "sub" as Tone }] : [];
	switch (view.status) {
		case "failed":
			return [{ text: view.headline, tone: "bad" }, ...next];
		case "waiting":
			return view.about ? [{ text: view.headline, tone: "text" }] : [];
		case "blocked":
			return [...view.problems.slice(0, 2).flatMap((p) => [{ text: p.title, tone: "warn" as Tone }, ...(p.fix ? [{ text: p.fix, tone: "sub" as Tone }] : [])]), ...(view.problems.some((p) => p.fix) ? [] : next)];
		default:
			return [];
	}
}

/** A bar of `cells`: the filled part in `tone`, the rest a quiet track of the same weight. */
export function bar(share: number, cells: number, tone: Tone): Segment[] {
	const on = share <= 0 ? 0 : Math.max(1, Math.min(cells, Math.round(share * cells)));
	return [
		{ text: "━".repeat(on), ink: tone },
		{ text: (can().color ? "━" : "─").repeat(cells - on), ink: "line" }, // without color the weight tells the two apart
	];
}
export const loadTone = (percent: number): Tone => (percent >= 90 ? "bad" : percent >= 75 ? "warn" : "accent");

/** The panel's rows: exactly `height` of them, the usage at the foot. */
export function sideRows(f: SideFacts, width: number, height: number, m: Measure, open: Open): Row[] {
	const PAD = 2;
	const inner = Math.max(1, width - 2 * PAD);
	const cut = (text: string, cells: number) => (m.visibleWidth(text) <= cells ? text : cells < 2 ? "" : m.truncateToWidth(text, cells, "…").replace(/\x1b\[[0-9;]*m/g, ""));
	const line = (...segments: Segment[]) => row([space(PAD), ...segments], width, m.visibleWidth);
	const blank = () => line();
	const size = (segments: readonly Segment[]) => segments.reduce((sum, s) => sum + m.visibleWidth(s.text), 0);
	/** `left` and `right` at the two ends of the row. */
	const ends = (left: Segment[], right: Segment[]) => line(...left, space(Math.max(1, inner - size(left) - size(right))), ...right);
	const wrap = (text: string, cells: number, most: number): string[] => {
		const all = m.wrapTextWithAnsi(text, Math.max(4, cells)).map((l) => l.trimEnd());
		if (all.length <= most) return all;
		// ends on a whole word where there is one
		const last = cut(`${all[most - 1]} ${all[most]}`, cells);
		return [...all.slice(0, most - 1), last.includes(" ") ? last.replace(/[\s,;:]+\S*…$/, "…") : last];
	};
	/** A section's title, which opens what it is about. */
	const head = (title: string, value: Segment[], act: (() => void) | undefined) => ends([{ text: title, ink: "text", bold: true, act }], [...value.map((s) => ({ ...s, act: s.act ?? act })), ...(act && icon("open") ? [{ text: ` ${icon("open")}`, ink: "faint", act }] : [])]);

	// ---- where ----
	const top: Row[] = [blank(), line({ text: cut(f.project, inner), ink: "text", bold: true, act: open("home") })];
	if (f.repo?.branch) {
		const sync = [f.repo.ahead ? `↑${f.repo.ahead}` : "", f.repo.behind ? `↓${f.repo.behind}` : ""].filter(Boolean).join(" ");
		const room = inner - m.visibleWidth(lead("branch")) - (sync ? sync.length + 2 : 0);
		top.push(line({ text: `${lead("branch")}${cut(f.repo.branch, room)}`, ink: "sub", act: open("home") }, { text: sync ? `  ${sync}` : "", ink: "info", act: open("home") }));
	}

	// ---- what happens ----
	const { view } = f;
	const board = open("atlas");
	const state = stateOf(f);
	const now: Row[] = [];
	if (view.status !== "ready") {
		now.push(blank());
		const running = view.status === "working" || view.status === "checking";
		const phase = running && view.phase ? [{ text: `  ${sentence(view.phase)}`, ink: "sub", act: board }] : [];
		now.push(ends([{ text: `${running ? f.spin : state.mark} `, ink: state.tone, bold: true, act: board }, { text: state.word, ink: state.tone, bold: true, act: board }, ...phase], view.secs === undefined ? [] : [{ text: clock(view.secs), ink: "sub", act: board }]));
		for (const text of wrap(subject(view), inner, 2)) if (text) now.push(line({ text, ink: "text", act: board }));
		// the question itself stands at the end of the conversation, with its answers under it
		const said = view.status === "waiting" ? [] : remark(view);
		if (said.length) now.push(blank());
		for (const { text, tone } of said) for (const part of wrap(text, inner, 3)) now.push(line({ text: part, ink: tone }));
	}
	const { loop } = view;
	if (loop && (loop.status === "running" || loop.status === "waiting" || loop.status === "paused")) {
		now.push(blank(), head("Loop", [{ text: loop.status === "paused" ? "paused" : `round ${Math.max(1, loop.round)} of ${loop.max}`, ink: loop.status === "paused" ? "warn" : "sub" }], board));
		const turn = open(`atlas-loop ${loop.status === "paused" ? "resume" : "pause"}`);
		const end = open("atlas-loop stop");
		if (loop.last) now.push(line({ text: cut(loop.last.exit === 0 ? "Last check passed" : `Last check: ${loop.last.said}`, inner), ink: loop.last.exit === 0 ? "ok" : "sub" }));
		if (turn && end) now.push(blank(), line(button(loop.status === "paused" ? "Resume the loop" : "Pause", loop.status === "paused" ? "main" : "plain", turn), space(), button("End the loop", "plain", end)));
	}

	// ---- the foot: what it uses ----
	const foot: Row[] = [];
	for (const note of f.notes.slice(0, 3)) foot.push(line({ text: cut(note, inner), ink: "faint" }));
	if (f.meters.length) {
		if (foot.length) foot.push(blank());
		for (const { label, percent, detail } of f.meters) {
			const act = label === "Context" ? open("compact") : open("session");
			const share = `${Math.round(percent)}%`;
			foot.push(ends([{ text: label, ink: "sub", act }, { text: detail ? `  ${cut(detail, inner - label.length - share.length - 4)}` : "", ink: "faint", act }], [{ text: share, ink: percent >= 75 ? loadTone(percent) : "text", act }]));
			foot.push(line(...bar(percent / 100, inner, loadTone(percent)).map((s) => ({ ...s, act }))));
		}
	}
	const spent = [f.spent === "plan" ? "" : f.spent, f.tokens].filter(Boolean).join("  ");
	if (spent) foot.push(...(f.meters.length ? [blank()] : []), ends([{ text: "Session", ink: "sub", act: open("session") }], [{ text: spent, ink: "sub", act: open("session") }]));
	if ((f.providers?.length ?? 0) > 1) for (const p of f.providers!.slice(0, 3)) foot.push(ends([{ text: cut(p.name, inner - 12), ink: "faint", act: open("session") }], [{ text: p.label, ink: "faint", act: open("session") }]));
	foot.push(blank());

	// ---- the plan, the changes and the agents share what is left ----
	let room = height - top.length - now.length - foot.length - 1; // one row stays empty above the foot
	const middle: Row[] = [];
	const add = (rows: Row[]) => {
		if (rows.length > room) return false;
		middle.push(...rows);
		room -= rows.length;
		return true;
	};

	const agents = f.agents.length
		? [blank(), head("Agents", [{ text: `${f.agents.length} working`, ink: "sub" }], open("atlas-agents")), ...f.agents.slice(0, 4).map((a) => ends([{ text: `${f.spin} `, ink: "accent" }, { text: cut(a.name, inner - 10), ink: "text" }, { text: `  ${cut(a.doing, inner - 14 - m.visibleWidth(a.name))}`, ink: "faint" }], [{ text: clock(a.secs), ink: "faint" }]))]
		: [];
	const jobs = f.jobs.length
		? [blank(), head("Background", [{ text: `${f.jobs.length} running`, ink: "sub" }], open("atlas-agents")), ...f.jobs.slice(0, 3).flatMap((j) => [
				ends([{ text: `${f.spin} `, ink: "accent" }, { text: cut(j.name, inner - 10), ink: "text" }], [{ text: clock(j.secs), ink: "faint" }]),
				...(j.doing ? [line({ text: `  ${cut(j.doing, inner - 2)}`, ink: "faint" })] : []),
			])]
		: [];
	const changes = changeRows();
	const learned = f.learned ? [blank(), line({ text: `${lead("learn")}${cut(sentence(f.learned.text), inner - 2)}`, ink: f.learned.news ? f.learned.ink : "sub", act: open("atlas-learn") })] : [];

	if (f.steps.length) {
		const plan = open("atlas plan");
		const finished = f.steps.filter((s) => s.state === "done").length;
		const heading = [blank(), head("Plan", [{ text: `${finished} of ${f.steps.length}`, ink: "sub" }], plan), line(...bar(finished / f.steps.length, inner, finished === f.steps.length ? "ok" : "accent").map((s) => ({ ...s, act: plan })))];
		const list = Math.max(1, room - heading.length - Math.min(jobs.length + agents.length + changes.length, Math.floor(room * 0.4)));
		add([...heading, ...planRows(list, plan)]);
	} else if (f.planMissing) add([blank(), head("Plan", [{ text: "none yet", ink: "warn" }], open("atlas plan"))]);
	add(jobs);
	add(agents);
	add(changes) || add(changes.slice(0, 3));
	if (view.looks) add([blank(), head("Looks", [{ text: plural(view.looks.count, "picture"), ink: "sub" }], open("atlas")), ...(looksName(view) ? [line({ text: cut(sentence(looksName(view)), inner), ink: "sub" })] : [])]);
	add(learned);

	function planRows(most: number, act: (() => void) | undefined): Row[] {
		const cells = inner - 2;
		const step = (s: Step, lines: number): Row[] => {
			const [mark, tone] = MARK[s.state];
			const live = s.state === "now";
			const ink = live ? "text" : s.state === "done" ? "faint" : s.state === "next" ? "sub" : "text";
			return wrap(s.text, cells, lines).map((text, i) => line({ text: i ? "  " : `${live ? f.spin : mark} `, ink: tone, bold: live, act }, { text, ink, bold: live, act }));
		};
		// whole sentences when they fit, one line each when they do not, a window around the current step when even that is too much
		for (const lines of [3, 2, 1]) {
			const rows = f.steps.flatMap((s) => step(s, lines));
			if (rows.length <= most) return rows;
		}
		const at = Math.max(0, f.steps.findIndex((s) => s.state !== "done"));
		const count = Math.max(1, most - 1);
		const from = Math.max(0, Math.min(count > 2 ? at - 1 : at, f.steps.length - count));
		const shown = f.steps.slice(from, from + count);
		return [...shown.flatMap((s) => step(s, 1)), line({ text: `  ${f.steps.length - shown.length} more`, ink: "faint", act })];
	}

	/** The files that differ from the last commit, and whether a check has passed since they changed. */
	function changeRows(): Row[] {
		const act = open("proof");
		const files = f.repo?.files ?? [];
		if (!files.length && f.proof.state === "clean") return f.repo?.files && view.status === "ready" ? [blank(), head("Changes", [{ text: "none", ink: "sub" }], undefined)] : [];
		const verdict: Segment = f.proof.state === "proven" ? (view.status === "working" ? { text: "Passing so far", ink: "sub" } : { text: "Checked", ink: "ok" }) : f.proof.state === "failed" ? { text: "Check failed", ink: "bad" } : f.proof.state === "unproven" ? { text: "Not checked", ink: "warn" } : { text: plural(files.length, "file"), ink: "sub" };
		const out = [blank(), head("Changes", [verdict], act)];
		if (f.proof.check && f.proof.state !== "unproven") out.push(line({ text: `${f.proof.state === "failed" ? "✕" : "✓"} `, ink: f.proof.state === "failed" ? "bad" : "ok", act }, { text: cut(f.proof.check, inner - 2), ink: "sub", act }));
		const open_ = new Set(f.proof.state === "unproven" || f.proof.state === "failed" ? f.proof.files : []);
		const names = files.map((file) => ({ kind: file.slice(0, 2).trim()[0] ?? "", path: file.slice(3) })).sort((a, b) => Number(open_.has(b.path)) - Number(open_.has(a.path)));
		const MOST = 5;
		for (const { kind, path } of names.slice(0, names.length > MOST ? MOST - 1 : MOST)) {
			const letter = kind === "?" ? "+" : kind === "D" ? "−" : kind === "A" ? "+" : "~";
			out.push(line({ text: `${letter} `, ink: open_.has(path) ? "warn" : letter === "+" ? "ok" : letter === "−" ? "bad" : "faint", act }, { text: shortPath(path, inner - 2, m), ink: "sub", act }));
		}
		if (names.length > MOST) out.push(line({ text: `  ${names.length - MOST + 1} more`, ink: "faint", act }));
		return out;
	}

	// before the first request the panel says where the project stands
	const last = view.status === "ready" ? f.repo?.last : undefined;
	if (last) middle.push(blank(), head("Last commit", [{ text: ago(last.at), ink: "sub" }], undefined), ...wrap(stripEscapes(last.subject), inner, 3).map((text) => line({ text, ink: "sub" })));

	const body = [...top, ...now, ...middle].slice(0, Math.max(0, height - foot.length));
	while (body.length + foot.length < height) body.push(blank());
	return [...body, ...foot].slice(0, height);
}

/** The end of a path says which file it is, so a long one loses its middle folders. */
function shortPath(path: string, cells: number, m: Measure): string {
	if (m.visibleWidth(path) <= cells) return path;
	const parts = path.split("/");
	const file = parts.at(-1)!;
	const short = parts.length > 2 ? `${parts[0]}/…/${file}` : file;
	return m.visibleWidth(short) <= cells ? short : m.truncateToWidth(file, cells, "…").replace(/\x1b\[[0-9;]*m/g, "");
}

/** The session in one line, for a window without the panel. Nothing before the first request. */
export function summaryRow(f: SideFacts, width: number, m: Measure, open: Open): Row | undefined {
	const { view } = f;
	// a question and a finished turn with nothing left to check are told by the reply above it
	if (view.status === "ready" || view.status === "waiting" || (view.status === "done" && (f.proof.state === "proven" || f.proof.state === "clean"))) return undefined;
	const state = stateOf(f);
	const act = open("atlas");
	const right: Segment[] = [];
	const say = (text: string, ink: Tone, command: string, drop: number) => right.push({ ...space(2), drop }, { text, ink, act: open(command), drop });
	if (f.steps.length) {
		const finished = f.steps.filter((s) => s.state === "done").length;
		right.push({ ...space(2), drop: 3 }, ...bar(finished / f.steps.length, 8, finished === f.steps.length ? "ok" : "accent").map((s) => ({ ...s, act: open("atlas plan"), drop: 3 })));
		say(`${finished} of ${f.steps.length}`, "sub", "atlas plan", 1);
	}
	if (f.agents.length) say(plural(f.agents.length, "agent"), "accent", "atlas-agents", 2);
	if (f.jobs.length) say(plural(f.jobs.length, "job"), "accent", "atlas-agents", 2);
	if (f.proof.state !== "clean") say(f.proof.state === "proven" ? (view.status === "working" ? "Passing so far" : "Checked") : f.proof.state === "failed" ? "Check failed" : "Not checked", f.proof.state === "proven" ? "ok" : f.proof.state === "failed" ? "bad" : "warn", "proof", 2);
	if (view.secs !== undefined) say(clock(view.secs), "faint", "atlas", 4);
	const size = (segments: readonly Segment[]) => segments.reduce((sum, s) => sum + m.visibleWidth(s.text), 0);
	const start: Segment[] = [space(), { text: `${view.status === "working" || view.status === "checking" ? f.spin : state.mark} `, ink: state.tone, bold: true, act }, { text: state.word, ink: state.tone, bold: true, act }];
	while (right.length && size(start) + size(right) + 1 > width) {
		const worst = Math.max(...right.map((s) => s.drop ?? 0));
		right.splice(0, right.length, ...right.filter((s) => (s.drop ?? 0) !== worst));
	}
	const cells = width - size(start) - size(right) - 3;
	const about = cells >= 12 ? remark(view)[0]?.text ?? (view.status === "stopped" ? `${sentence(view.headline.replace(/^Paused with /, ""))}. ${view.about ?? ""}` : subject(view)) : "";
	const said = about ? `  ${m.truncateToWidth(about, cells, "…").replace(/\x1b\[[0-9;]*m/g, "")}` : "";
	return row([...start, { text: said, ink: "sub", act }, space(Math.max(0, width - size(start) - size(right) - m.visibleWidth(said) - 1)), ...right], width, m.visibleWidth);
}
// ---------- its place on the screen ----------
const NODE = Symbol.for("@earendil-works/pi-tui/layout-node");
const FROM = 118;
/** The panel's width in a window of `columns`; 0 where the conversation needs all of it. */
export const sideWidth = (columns: number) => (columns < FROM ? 0 : Math.max(36, Math.min(46, Math.floor(columns * 0.27))));

type Part = { render(width: number): string[]; handleMouse?(event: any): any; invalidate?(): void };
/**
 * Puts `panel` to the right of everything Pi draws in its full-screen mode. `shown` is asked on every frame.
 * Returns the function that takes it out again, or undefined where Pi has no such layout.
 */
export function dockSide(tui: any, panel: Part, shown: () => boolean): { keep(): void; remove(): void } {
	let old: any;
	const root = {
		render: (width: number): string[] => old.render(width),
		invalidate: () => old?.invalidate?.(),
		[NODE]() {
			const columns: number = tui.terminal.columns;
			const side = shown() ? sideWidth(columns) : 0;
			const node = old[NODE]();
			if (!side) return node;
			return {
				type: "hstack",
				align: "stretch",
				// The panel's box spans the window and is painted first, the conversation over its left part. A picture in the
				// conversation then keeps its own row, which it would lose if the panel were laid over it.
				gap: -columns,
				entries: [
					{ component: wide, basis: columns, shrink: 0 },
					{ component: left, basis: columns - side, shrink: 0 },
				],
			};
		},
	};
	/** Pi's own layout. Its height is given, so measuring it must not draw the whole conversation once more. */
	const left = { render: () => [], invalidate() {}, [NODE]: () => old[NODE]() };
	const wide = {
		render(columns: number) {
			const side = sideWidth(columns);
			return panel.render(side).map((l) => " ".repeat(columns - side) + l);
		},
		handleMouse(event: any) {
			const from = tui.terminal.columns - sideWidth(tui.terminal.columns);
			return event.x < from ? undefined : panel.handleMouse?.({ ...event, x: event.x - from });
		},
		invalidate: () => panel.invalidate?.(),
	};
	const keep = () => {
		// shortcut: `layoutRoot` is a Pi internal, checked on 1.12.0; without it there is the summary row instead.
		const now = tui.layoutRoot;
		if (!now || now === root || typeof now[NODE] !== "function" || typeof tui.setLayoutRoot !== "function") return;
		old = now;
		tui.setLayoutRoot(root);
	};
	keep();
	return {
		keep,
		remove() {
			if (old && tui.layoutRoot === root) tui.setLayoutRoot(old);
		},
	};
}
/** Whether the panel is there, shared by what draws it (board.ts) and what fills in for it. */
export const panel = {
	/** Switched off with ATLAS_CARD=off. */
	off: true,
	/** The owner's choice: /atlas hide, /atlas show or the button under the prompt. */
	wanted: true,
	/** The row above the prompt that says what happens (working.ts) is on screen: the line of the session makes room for it. */
	doing: false,
	/** Set by board.ts: keeps the choice and redraws. */
	show(wanted: boolean) {
		panel.wanted = wanted;
	},
	/** Pi's full-screen mode, in a window that is wide enough. */
	fits: (tui: any): boolean => typeof tui?.setLayoutRoot === "function" && !!tui.layoutRoot && sideWidth(tui.terminal?.columns ?? 0) > 0,
};
export const panelShown = (tui: any): boolean => !panel.off && panel.wanted && panel.fits(tui);
