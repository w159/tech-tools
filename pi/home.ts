// The home screen: "where was I" in one look. It is the header of an empty session and, through /home or
// ctrl+alt+h, an overlay at any time: recent sessions, the repo, and what was left unfinished.
import { readFile, stat } from "node:fs/promises";
import { basename } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import type { FsLike } from "../plugins/atlas/mod/contract.ts";
import { boardRoot } from "../plugins/atlas/mod/data/root.ts";
import { isStubRow } from "../plugins/atlas/mod/data/todos.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { stripEscapes } from "../plugins/atlas/omp/strip-escapes.ts";
import { framed } from "./frame.ts";
import { hexOf, type Ink, pill, type Row, row, type Segment, space, submitLine, workspaceHex } from "./kit.ts";
import { type Repo, readRepo } from "./repo.ts";
import { findRuns, type Run, running } from "./runs.ts";

const SHORTCUT = "ctrl+alt+h"; // no Pi default binds it (docs/keybindings.md), and /home is no built-in
const SIDE_BY_SIDE = 90;
const SESSIONS = 3;
/** Rows of a card; with 3 sessions and 1 repo entry it keeps the numbered entries within the digits 1-9. */
const BODY_ROWS = 5;

export interface Session {
	id: string;
	path: string;
	name?: string;
	firstMessage: string;
	modified: Date;
}

export interface Deps {
	sessions(ctx: ExtensionContext): Promise<Session[]>;
	repo(cwd: string, options: { fresh?: boolean }): Promise<Repo | undefined>;
	runs(cwd: string): Run[];
	todos(cwd: string): Promise<string[]>;
}

const fs: FsLike = {
	read: (path) => readFile(path, "utf8").catch(() => undefined),
	stat: (path) => stat(path).then((s) => ({ size: s.size, mtimeMs: s.mtimeMs }), () => undefined),
	exists: (path) => stat(path).then(() => true, () => false),
	list: async () => [],
};

/** Open items of the project's Atlas board, read once: the live poller would keep running for a still screen. */
export async function openTodos(cwd: string): Promise<string[]> {
	const root = await boardRoot(fs, cwd, { ATLAS_PROJECT_ROOT: process.env.ATLAS_PROJECT_ROOT });
	const raw = root ? await fs.read(`${root}/.atlas/.run/todos.json`) : undefined;
	const items: any[] = raw ? (JSON.parse(raw).items ?? []) : [];
	return items.filter((i) => !i.archived && !isStubRow(i) && ["pending", "in_progress", "blocked"].includes(i.status)).map((i) => String(i.content ?? ""));
}

const defaults: Deps = {
	async sessions(ctx) {
		const { SessionManager } = await import("@earendil-works/pi-coding-agent");
		return SessionManager.list(ctx.cwd, ctx.sessionManager.getSessionDir());
	},
	repo: readRepo,
	runs: findRuns,
	todos: openTodos,
};

/** Each source is filled on its own; undefined means not read yet, null that it could not be read. */
interface Data {
	sessions?: Session[] | null;
	/** null also means not a repo. */
	repo?: Repo | null;
	runs?: Run[] | null;
	todos?: string[] | null;
}

type Action = { kind: "session"; id: string } | { kind: "run"; run: Run } | { kind: "detail"; what: "repo" | "open" } | { kind: "todo"; text: string };

interface Entry {
	text: string;
	age?: string;
	act: Action;
	/** A second line of the entry above: clickable, but no number of its own. */
	more?: boolean;
}

interface Card {
	title: string;
	ink: Ink;
	entries: Entry[];
	empty: string;
}

const clean = (text: string) => stripEscapes(text.slice(0, 400)).replace(/\s+/g, " ").trim();

function age(at: number): string {
	const s = Math.max(0, Math.floor((Date.now() - at) / 1000));
	if (s < 60) return "now";
	if (s < 3600) return `${Math.floor(s / 60)}m`;
	return s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`;
}

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

function repoEntries(repo: Repo): Entry[] {
	const act: Action = { kind: "detail", what: "repo" };
	const sync = `${repo.ahead ? ` ↑${repo.ahead}` : ""}${repo.behind ? ` ↓${repo.behind}` : ""}`;
	const files = repo.files === undefined ? "status unknown" : repo.files.length ? count(repo.files.length, "changed file") : "clean";
	const trees = repo.worktrees === undefined ? "worktrees unknown" : repo.worktrees.length ? `${count(repo.worktrees.length, "worktree")} with work` : "";
	const stashes = repo.stashes ? count(repo.stashes, "stash").replace("stashs", "stashes") : "";
	const lines = [`${clean(repo.branch ?? "branch unknown")}${sync}`, [files, stashes].filter(Boolean).join(", "), trees];
	return lines.filter(Boolean).map((text, i) => ({ text, act, more: i > 0 }));
}

/** The session now open is not somewhere to go back to. */
function cardsOf(data: Data, current: string): Card[] {
	const sessions = (data.sessions ?? []).filter((s) => s.id !== current).sort((a, b) => +b.modified - +a.modified).slice(0, SESSIONS);
	const busy = new Set(running().map((w) => w.id));
	const open: Entry[] = [
		...(data.runs ?? []).filter((r) => !r.done && !busy.has(r.id)).map((run): Entry => ({ text: clean(`${run.agent}: ${run.goal.replace(/^Task: /, "")}`), age: age(run.started), act: { kind: "run", run } })),
		...(data.todos ?? []).map((text): Entry => ({ text: `todo: ${clean(text)}`, act: { kind: "todo", text } })),
	];
	return [
		{
			title: "CONTINUE",
			ink: "cyan",
			entries: sessions.map((s) => ({ text: clean(s.name || s.firstMessage) || "(empty)", age: age(+s.modified), act: { kind: "session", id: s.id } })),
			empty: data.sessions === null ? "could not read" : data.sessions ? "no earlier sessions" : "reading...",
		},
		{ title: "REPO", ink: "green", entries: data.repo ? repoEntries(data.repo) : [], empty: data.repo === null ? "no git status here" : "reading..." },
		{ title: "OPEN", ink: "orange", entries: open, empty: data.runs === null || data.todos === null ? "could not read" : data.runs && data.todos ? "nothing open" : "reading..." },
	];
}

function clip(entries: Entry[], rows: number): Entry[] {
	if (entries.length <= rows) return entries;
	return [...entries.slice(0, rows - 1), { text: `+${entries.length - rows + 1} more`, act: { kind: "detail", what: "open" } }];
}

type Measure = { visibleWidth: (text: string) => number; truncateToWidth: (text: string, width: number, ellipsis?: string) => string };

/** `text` cut and padded to exactly `width` cells. */
function fit(text: string, width: number, m: Measure): string {
	const cut = stripEscapes(m.truncateToWidth(text, Math.max(0, width), "…"));
	return cut + " ".repeat(Math.max(0, width - m.visibleWidth(cut)));
}

/**
 * The cards as rows of at most `width`: side by side, or one box with a section each below 90 columns.
 * `picked` holds the numbered actions in order, so digits and arrows mean what the screen shows.
 */
function drawCards(cards: Card[], width: number, m: Measure, run: (action: Action) => void, selected: number): { rows: Row[]; picked: Action[] } {
	const picked: Action[] = [];
	const side = width >= SIDE_BY_SIDE;
	const shown = side ? cards : cards.filter((c) => c.entries.length);
	if (!shown.length || width < 24) return { rows: [], picked };
	const cell = side ? Math.floor((width - 2) / 3) : width;
	const widths = shown.map((_, i) => (side && i === 2 ? width - 2 - cell * 2 : cell));
	const rule = (left: string, title: string, right: string, size: number, ink: Ink): Segment[] => [
		{ text: `${left}─ `, ink },
		{ text: title, ink, bold: true },
		{ text: ` ${"─".repeat(Math.max(0, size - title.length - 5))}${right}`, ink },
	];
	const bodies = shown.map((card, c) => {
		const inner = widths[c]! - 4;
		const clipped = card.title === "REPO" ? card.entries : clip(card.entries, side ? BODY_ROWS : SESSIONS);
		const lines = clipped.map((entry): Segment[] => {
			const n = entry.more ? picked.length : picked.push(entry.act);
			const on = !entry.more && n - 1 === selected;
			const act = () => run(entry.act);
			const fill: Ink | undefined = on ? "fill" : undefined;
			const num = entry.more ? "  " : `${n} `;
			const tail = entry.age ? ` ${entry.age}` : "";
			return [
				{ text: "│", ink: card.ink },
				{ text: on ? "▸" : " ", ink: card.ink, fill, bold: true, act },
				{ text: num, ink: card.ink, fill, bold: true, act },
				{ text: fit(entry.text, inner - num.length - tail.length, m), ink: "text", fill, bold: on, act },
				{ text: tail, ink: "soft", fill, act },
				{ text: " │", ink: card.ink },
			];
		});
		if (!lines.length) lines.push([{ text: "│ ", ink: card.ink }, { text: fit(card.empty, inner, m), ink: "soft" }, { text: " │", ink: card.ink }]);
		return lines;
	});
	let lines: Segment[][];
	if (side) {
		const height = Math.max(...bodies.map((b) => b.length));
		const blank = (c: number): Segment[] => [{ text: "│", ink: shown[c]!.ink }, space(widths[c]! - 2), { text: "│", ink: shown[c]!.ink }];
		const across = (of: (c: number) => Segment[]) => shown.flatMap((_, c) => (c ? [space(), ...of(c)] : of(c)));
		lines = [
			across((c) => rule("╭", shown[c]!.title, "╮", widths[c]!, shown[c]!.ink)),
			...Array.from({ length: height }, (_, i) => across((c) => bodies[c]![i] ?? blank(c))),
			across((c) => [{ text: `╰${"─".repeat(widths[c]! - 2)}╯`, ink: shown[c]!.ink }]),
		];
	} else {
		lines = shown.flatMap((card, c) => [rule(c ? "├" : "╭", card.title, c ? "┤" : "╮", width, card.ink), ...bodies[c]!]);
		lines.push([{ text: `╰${"─".repeat(width - 2)}╯`, ink: shown.at(-1)!.ink }]);
	}
	return { rows: lines.map((segments) => row(segments, width, m.visibleWidth)), picked };
}

/** The mark and project name; `open` adds the way into the overlay. */
function titleRow(cwd: string, width: number, m: Measure, open?: () => void): Row {
	const segments: Segment[] = [
		{ text: "▚▞ ", ink: workspaceHex() ?? hexOf("pink"), bold: true },
		{ text: m.truncateToWidth(clean(basename(cwd)) || "/", Math.max(1, width - 3), "…"), ink: "text", bold: true },
	];
	if (open) segments.push({ ...space(2), drop: 1 }, pill("/home", "purple", open, 1), { text: `  ${SHORTCUT}`, ink: "soft", drop: 2 });
	return row(segments.map((s) => ({ ...s, text: stripEscapes(s.text) })), width, m.visibleWidth);
}

function repoDetail(repo: Repo): string[] {
	const sync = repo.ahead === undefined ? "no upstream known" : `${repo.ahead} ahead, ${repo.behind} behind upstream`;
	const list = (items: string[] | undefined, none: string) => (items === undefined ? ["unknown (git failed or took over 2 s)"] : items.length ? items : [none]);
	const trees = repo.worktrees?.map((w) => `${w.branch}: ${w.changed ?? "?"} changed, ${w.unmerged ?? "?"} unmerged  ${w.path}`);
	return [
		`Branch ${repo.branch ?? "unknown"}, ${sync}`,
		"",
		"CHANGED FILES",
		...list(repo.files, "none"),
		"",
		"WORKTREES WITH WORK",
		...list(trees, "none"),
		...(repo.unchecked ? [`${repo.unchecked} more not checked`] : []),
		"",
		`STASHES ${repo.stashes ?? "unknown"}`,
	];
}

function detailOf(action: Action, data: Data): { title: string; lines: string[] } {
	if (action.kind === "todo") return { title: "Open todo", lines: [action.text] };
	if (action.kind === "detail" && action.what === "repo" && data.repo) return { title: "Repo", lines: repoDetail(data.repo) };
	const busy = new Set(running().map((w) => w.id));
	const runs = (data.runs ?? []).filter((r) => !r.done && !busy.has(r.id)).map((r) => `run ${r.id}  ${r.agent}: ${r.goal}`);
	return { title: "Open work", lines: [...runs, ...(data.todos ?? []).map((t) => `todo: ${t}`)] };
}

function addToPrompt(ctx: ExtensionContext, text: string) {
	const draft = ctx.ui.getEditorText();
	ctx.ui.setEditorText(draft.trim() ? `${draft}\n${text}` : text);
}

type View = { on(event: string, handler: (event: any, ctx: any) => unknown): void };

export function registerHome(view: View, pi: ExtensionAPI, deps: Deps = defaults) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_HOME")) return;
	let data: Data = {};
	let started = false;
	let headerDraw: (() => void) | undefined;
	let overlayDraw: (() => void) | undefined;
	// Set while the overlay is up: it closes it, and keeps a second one from opening.
	let close: (() => void) | undefined;

	const redraw = () => {
		try {
			headerDraw?.();
			overlayDraw?.();
		} catch {
			// a screen that is gone
		}
	};

	/** Fills `data` source by source; one that fails shows as empty or unknown and never stops the others. */
	function load(ctx: ExtensionContext, fresh = false) {
		const into = data;
		const { cwd } = ctx;
		const put = <K extends keyof Data>(key: K, read: () => Data[K] | Promise<Data[K]>) =>
			void Promise.resolve()
				.then(read)
				.catch(() => null)
				.then((value) => {
					into[key] = value;
					redraw();
				});
		put("sessions", () => deps.sessions(ctx));
		put("repo", async () => (await deps.repo(cwd, { fresh })) ?? null);
		put("runs", () => deps.runs(cwd));
		put("todos", () => deps.todos(cwd));
	}

	/** Only for a command context: nothing else can switch. */
	async function switchTo(ctx: any, id: string) {
		const target = (await deps.sessions(ctx)).find((s) => s.id === id);
		if (!target) return ctx.ui.notify(`No session ${id} in this folder`, "warning");
		if (!ctx.isIdle() && !(await ctx.ui.confirm("Switch session?", "A run is in progress; switching stops it."))) return;
		await ctx.switchSession(target.path);
	}

	async function perform(action: Action, ctx: any) {
		if (action.kind === "run") {
			const { id, agent, goal } = action.run;
			addToPrompt(ctx, `Call atlas_agent with resume: "${id}" to continue the cut-off ${agent} run (${clean(goal)}).`);
		} else if (action.kind === "session") {
			if (ctx.switchSession) return switchTo(ctx, action.id);
			// from the header or the shortcut: only a command may switch, so run one
			const draft = ctx.ui.getEditorText();
			if (!submitLine(`/home open ${action.id}`)) return addToPrompt(ctx, `/home open ${action.id}`);
			if (draft) ctx.ui.setEditorText(draft);
		} else await open(ctx, action);
	}

	async function open(ctx: any, start?: Action) {
		if (ctx.mode !== "tui" || close) return;
		close = () => {}; // claimed before the first await
		try {
			const { matchesKey, truncateToWidth, visibleWidth, wrapTextWithAnsi } = await import("@earendil-works/pi-tui");
			const m = { truncateToWidth, visibleWidth };
			load(ctx);
			const chosen: Action | undefined = await ctx.ui.custom(
				(tui: any, theme: any, _keys: unknown, done: (action?: Action) => void) => {
					let selected = 0;
					let picked: Action[] = [];
					let rows: Row[] = [];
					// kept as the action, not its lines: the data may still be arriving
					let detail: Action | undefined = start;
					let scroll = 0;
					overlayDraw = () => tui.requestRender();
					close = () => done(undefined);

					const run = (action: Action) => {
						if (action.kind === "session" || action.kind === "run") return done(action);
						detail = action;
						scroll = 0;
					};
					const back = () => {
						detail = undefined;
					};

					const draw = (width: number): string[] => {
						if (detail) {
							const { title, lines } = detailOf(detail, data);
							const room = Math.max(3, (tui.terminal?.rows ?? 30) - 8);
							const all = lines.flatMap((line) => wrapTextWithAnsi(stripEscapes(line).replace(/[\t\r\n]+/g, " ") || " ", Math.max(1, width)));
							scroll = Math.max(0, Math.min(scroll, all.length - room));
							rows = [
								row([{ text: title, ink: "cyan", bold: true }], width, visibleWidth),
								...all.slice(scroll, scroll + room).map((line) => row([{ text: truncateToWidth(line, width, "…"), ink: "text" }], width, visibleWidth)),
								row([pill("esc back", "purple", back), { text: all.length > room ? `  ↑↓ scroll ${scroll + room}/${all.length}` : "", ink: "soft" }], width, visibleWidth),
							];
						} else {
							const cards = drawCards(cardsOf(data, ctx.sessionManager.getSessionId()), width, m, run, selected);
							picked = cards.picked;
							if (selected >= picked.length && picked.length) {
								selected = picked.length - 1;
								return draw(width);
							}
							const keys = picked.length ? `  ↑↓ move  enter open  1-${Math.min(9, picked.length)} pick` : "";
							rows = [titleRow(ctx.cwd, width, m), ...cards.rows, row([pill("esc close", "purple", () => done(undefined)), { text: keys, ink: "soft", drop: 1 }], width, visibleWidth)];
						}
						return rows.map((r) => r.line);
					};

					const onKey = (key: string) => {
						const is = (name: Parameters<typeof matchesKey>[1]) => matchesKey(key, name);
						if (is("ctrl+c") || is("q")) return done(undefined);
						if (is("escape")) return detail ? back() : done(undefined);
						if (is("up") || is("down")) {
							const step = is("up") ? -1 : 1;
							if (detail) scroll += step;
							else selected = Math.max(0, Math.min(picked.length - 1, selected + step));
							return;
						}
						if (detail) return;
						const action = is("enter") ? picked[selected] : /^[1-9]$/.test(key) ? picked[Number(key) - 1] : undefined;
						if (action) run(action);
					};

					return framed(
						{
							render(width: number) {
								try {
									return draw(width);
								} catch {
									return [truncateToWidth("home unavailable (esc closes)", width)];
								}
							},
							handleInput(key: string) {
								onKey(key);
								tui.requestRender();
							},
							handleMouse(event: TuiMouseEvent) {
								if (event.type === "wheel") {
									const step = event.wheelDelta ?? 0;
									if (detail) scroll += step;
									else selected = Math.max(0, Math.min(picked.length - 1, selected + Math.sign(step)));
								} else if (event.type !== "click" || event.button !== "left" || !rows[event.y]?.click(event.x)) return;
								tui.requestRender();
								return { handled: true };
							},
							invalidate() {},
						},
						theme,
						visibleWidth,
					);
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: "96%", minWidth: 40, maxHeight: "90%" } },
			);
			overlayDraw = undefined;
			close = undefined;
			if (chosen) await perform(chosen, ctx);
		} catch (error) {
			ctx.ui.notify?.(`Home: ${error instanceof Error ? error.message : String(error)}`, "warning");
		} finally {
			overlayDraw = undefined;
			close = undefined;
		}
	}

	view.on("session_start", async (_event, ctx: ExtensionContext) => {
		if (ctx.mode !== "tui") return;
		close?.();
		data = {};
		started = ctx.sessionManager.getEntries().some((e) => e.type === "message");
		const { truncateToWidth, visibleWidth } = await import("@earendil-works/pi-tui");
		const m = { truncateToWidth, visibleWidth };
		const current = ctx.sessionManager.getSessionId();
		ctx.ui.setHeader((tui) => {
			headerDraw = () => tui.requestRender();
			let rows: Row[] = [];
			const run = (action: Action) => void perform(action, ctx).catch(() => {});
			return {
				render(width: number) {
					try {
						const title = titleRow(ctx.cwd, width, m, () => void open(ctx));
						rows = started ? [title] : [title, ...drawCards(cardsOf(data, current), width, m, run, -1).rows];
						return rows.map((r) => r.line);
					} catch {
						return [];
					}
				},
				handleMouse(event: TuiMouseEvent) {
					if (event.type !== "click" || event.button !== "left" || !rows[event.y]?.click(event.x)) return;
					return { handled: true };
				},
				invalidate() {},
			};
		});
		if (!started) load(ctx);
	});
	view.on("message_start", () => {
		if (started) return;
		started = true;
		headerDraw?.();
	});
	// The files just changed. Nothing is read unless the overlay shows: the header is one line by now.
	view.on("agent_settled", (_event, ctx: ExtensionContext) => {
		if (overlayDraw) load(ctx, true);
	});
	view.on("session_shutdown", () => {
		close?.();
		headerDraw = undefined;
	});

	pi.registerCommand("home", {
		description: "Where was I: recent sessions, repo state, unfinished work",
		handler: async (args, ctx) => {
			const id = /^open\s+(\S+)/.exec(args.trim())?.[1];
			if (id) await switchTo(ctx, id);
			else await open(ctx);
		},
	});
	pi.registerShortcut(SHORTCUT, { description: "Open the Atlas home screen", handler: async (ctx) => open(ctx) });
}
