// The home screen: "where was I" in one look. It fills an empty session until the first message and, through /home or
// ctrl+alt+h, opens over any other: the sessions to go back to, what was left open, the repository, and how the last
// requests went.
import { readFile } from "node:fs/promises";
import { basename } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import { isStubRow } from "../plugins/atlas/mod/ui/plan.ts";
import { boardRoot } from "../plugins/atlas/omp/board-root.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { stripEscapes } from "./strip-escapes.ts";
import { runsOf } from "../plugins/atlas/mod/ui/sources.ts";
import type { RunRecord } from "../plugins/atlas/mod/ui/model.ts";
import { clock } from "../plugins/atlas/mod/ui/words.ts";
import { framed } from "./frame.ts";
import { button, lit, type Row, row, type Segment, space, submitLine, workspaceHex } from "./kit.ts";
import { icon } from "./look.ts";
import { setupOpen } from "./notices.ts";
import { type At, clickable } from "./pointer.ts";
import { statuslineNow } from "./footer.ts";
import { panelShown } from "./side.ts";
import { type Repo, readRepo } from "./repo.ts";
import { findRuns, type Run, running } from "./runs.ts";
import { VERSION } from "./version.ts";

const SHORTCUT = "ctrl+alt+h"; // no Pi default binds it (docs/keybindings.md), and /home is no built-in
const SESSIONS = 5;
/** Lines of prose and lists are easier to read when they are not as wide as the window. */
const WIDEST = 84;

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
	lately(cwd: string): Promise<RunRecord[]>;
}

/** Open items of the project's Atlas board, read once: the live poller would keep running for a still screen. */
export async function openTodos(cwd: string): Promise<string[]> {
	const raw = await readFile(`${boardRoot(cwd, process.env)}/.atlas/.run/todos.json`, "utf8").catch(() => undefined);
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
	lately: async (cwd) => runsOf(await readFile(`${boardRoot(cwd, process.env)}/.atlas/memory/quality.json`, "utf8").catch(() => undefined)),
};

/** Each source is filled on its own; undefined means not read yet, null that it could not be read. */
interface Data {
	sessions?: Session[] | null;
	/** null also means not a repo. */
	repo?: Repo | null;
	runs?: Run[] | null;
	todos?: string[] | null;
	lately?: RunRecord[] | null;
}

type Action = { kind: "session"; id: string } | { kind: "run"; run: Run } | { kind: "detail"; what: "repo" | "open" } | { kind: "todo"; text: string } | { kind: "start"; text: string };

interface Entry {
	text: string;
	/** At the end of the row, quieter: its age, or what kind of thing it is. */
	note?: string;
	act: Action;
}
interface Section {
	title: string;
	entries: Entry[];
	/** The rest of the entries can be opened from the last row. */
	rest?: boolean;
	/** Said in place of the entries, when there are none and that is worth knowing. */
	empty: string;
}

const clean = (text: string) => stripEscapes(text.slice(0, 400)).replace(/\s+/g, " ").trim();

function age(at: number): string {
	const s = Math.max(0, Math.floor((Date.now() - at) / 1000));
	if (s < 60) return "just now";
	if (s < 3600) return `${Math.floor(s / 60)}m ago`;
	return s < 86400 ? `${Math.floor(s / 3600)}h ago` : `${Math.floor(s / 86400)}d ago`;
}

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

function repoEntry(repo: Repo): Entry {
	const files = repo.files === undefined ? "status unknown" : repo.files.length ? count(repo.files.length, "changed file") : "nothing changed";
	const sync = [repo.ahead ? `${repo.ahead} to push` : "", repo.behind ? `${repo.behind} behind` : ""].filter(Boolean).join(", ");
	const trees = repo.worktrees === undefined ? "worktrees unknown" : repo.worktrees.length ? `${count(repo.worktrees.length, "worktree")} with work` : "";
	const stashes = repo.stashes ? count(repo.stashes, "stash").replace("stashs", "stashes") : "";
	return { text: clean(repo.branch ?? "branch unknown"), note: [files, sync, stashes, trees].filter(Boolean).join(", "), act: { kind: "detail", what: "repo" } };
}

/** For a folder without a session to go back to: put in the prompt, where they can still be changed. */
const starts = (repo?: Repo): Entry[] =>
	[
		"Explain how this project is built and where to start reading",
		"Run the checks and fix what fails",
		...(repo?.files?.length ? ["Review the changes that are not committed yet"] : []),
		"Find the one change that would improve this project most",
	].map((text) => ({ text, act: { kind: "start", text } }));

/** The session now open is not somewhere to go back to. */
function sectionsOf(data: Data, current: string, repo: boolean): Section[] {
	const sessions = (data.sessions ?? []).filter((s) => s.id !== current).sort((a, b) => +b.modified - +a.modified).slice(0, SESSIONS);
	const busy = new Set(running().map((w) => w.id));
	const open: Entry[] = [
		...(data.runs ?? []).filter((r) => !r.done && !busy.has(r.id)).map((run): Entry => ({ text: clean(`${run.agent}: ${run.goal.replace(/^Task: /, "")}`), note: `cut off ${age(run.started)}`, act: { kind: "run", run } })),
		...(data.todos ?? []).map((text): Entry => ({ text: clean(text).replace(/^\[\w+\]\s*/, ""), note: "to do", act: { kind: "todo", text } })),
	];
	const first = data.sessions && !sessions.length;
	const unread = data.runs === null || data.todos === null;
	return [
		...(first ? [{ title: "A good first request", entries: starts(data.repo ?? undefined), empty: "" }] : []),
		...(first ? [] : [{
			title: "Pick up where you left off",
			entries: sessions.map((s): Entry => ({ text: clean(s.name || s.firstMessage) || "(empty)", note: age(+s.modified), act: { kind: "session", id: s.id } })),
			empty: data.sessions === null ? "The earlier sessions could not be read." : "",
		}]),
		{ title: "Left open", entries: open, rest: true, empty: unread ? "What was left open could not be read." : "" },
		...(repo ? [{ title: "Repository", entries: data.repo ? [repoEntry(data.repo)] : [], empty: "" }] : []),
	];
}

function clip({ entries, rest }: Section, rows: number): Entry[] {
	if (entries.length <= rows || !rest) return entries.slice(0, rows);
	return [...entries.slice(0, rows - 1), { text: `${entries.length - rows + 1} more`, act: { kind: "detail", what: "open" } }];
}

/** How the last requests in this project went: one mark each, the ones that did not pass in the color of trouble. */
function latelyRow(runs: RunRecord[]): Segment[] {
	const last = runs.slice(-16);
	const times = last.map((r) => r.secs).sort((a, b) => a - b);
	const fine = last.filter((r) => r.ok).length;
	return [
		...last.map((r): Segment => ({ text: "■ ", ink: r.tests === "red" ? "bad" : r.ok ? "accent" : "warn" })),
		{ text: `  ${fine} of ${count(last.length, "request")} passed the checks`, ink: "sub", drop: 1 },
		{ text: `, typically in ${clock(times[Math.floor(times.length / 2)]!)}`, ink: "faint", drop: 2 },
	];
}

type Measure = { visibleWidth: (text: string) => number; truncateToWidth: (text: string, width: number, ellipsis?: string) => string };

const cutTo = (text: string, width: number, m: Measure) => stripEscapes(m.truncateToWidth(text, Math.max(0, width), "…"));

/**
 * The sections as rows of at most `width`. `picked` holds the entries' actions in order, so that keys mean what the screen shows.
 */
function drawSections(sections: Section[], data: Data, width: number, m: Measure, run: (action: Action) => void, selected: number, most: number): { rows: Row[]; picked: Action[] } {
	const picked: Action[] = [];
	const rows: Row[] = [];
	const wide = Math.min(width, WIDEST);
	// on the bare screen a row is a surface of its own; in the dialog, which is one already, only the chosen row is
	const bare = selected < 0;
	const add = (...segments: Segment[]) => rows.push(row(segments, width, m.visibleWidth));
	if (width < 24) return { rows, picked };
	const shown = sections.filter((s) => s.entries.length || s.empty);
	const lately = data.lately && data.lately.length > 2 ? data.lately : undefined;
	// every section keeps its first entries when there is no room for all; what one does not need goes to the others
	let spare = most - 2 * shown.length - (lately ? 3 : 0);
	const rooms = shown.map(() => 0);
	for (let again = true; again && spare > 0; ) {
		again = false;
		shown.forEach((s, i) => {
			if (spare > 0 && rooms[i]! < Math.max(1, s.entries.length)) [rooms[i], spare, again] = [rooms[i]! + 1, spare - 1, true];
		});
	}
	for (const [at, section] of shown.entries()) {
		const { title, entries, empty } = section;
		if (rows.length) add();
		add({ text: ` ${title}`, ink: "text", bold: true });
		if (!entries.length) add({ text: ` ${cutTo(empty, wide - 1, m)}`, ink: "faint" });
		for (const { text, note = "", act } of clip(section, Math.max(rooms[at]!, 1))) {
			const on = picked.push(act) - 1 === selected;
			const base = { listed: true, act: () => run(act), ...(on ? { fill: "s2" } : bare ? { fill: "s1" } : {}) };
			const go = icon("open") ? ` ${icon("open")}` : "";
			const tail = `${note ? `  ${cutTo(note, Math.max(Math.floor(wide * 0.4), wide - 8 - m.visibleWidth(text)), m)}` : ""}${go}`;
			const said = cutTo(text, wide - 3 - m.visibleWidth(tail), m);
			add({ ...base, text: on ? "▌" : " ", ink: "accent" }, { ...base, text: said, ink: on || bare ? "text" : "sub", bold: on }, { ...base, text: " ".repeat(Math.max(0, wide - 2 - m.visibleWidth(said) - m.visibleWidth(tail))) }, { ...base, text: `${tail} `, ink: "faint" });
		}
	}
	if (lately) {
		add();
		add({ text: " Lately", ink: "text", bold: true });
		add(space(), ...latelyRow(lately));
	}
	return { rows, picked };
}

/** The first thing in an empty session: Atlas, and whose place this is when the side panel does not say it. */
function titleRows(cwd: string, width: number, m: Measure, named: boolean, setup: (() => void) | undefined): Row[] {
	const version = VERSION && width >= 40 ? ` ${VERSION}` : "";
	const name = named ? `  ${cutTo(clean(basename(cwd)) || "/", width - 12 - version.length, m)}` : "";
	return [
		row([], width, m.visibleWidth),
		row([{ text: " ◆ ", ink: workspaceHex() ?? "accent" }, { text: "Atlas", ink: "text", bold: true }, { text: version, ink: "faint" }, { text: name, ink: "sub" }, ...(setup ? [space(3), button("Finish setting up", "plain", setup, 1)] : [])], width, m.visibleWidth),
		row([], width, m.visibleWidth),
	];
}

function repoDetail(repo: Repo): string[] {
	const sync = repo.ahead === undefined ? "no upstream known" : `${repo.ahead} ahead, ${repo.behind} behind upstream`;
	const list = (items: string[] | undefined, none: string) => (items === undefined ? ["unknown (git failed or took over 2 s)"] : items.length ? items : [none]);
	const trees = repo.worktrees?.map((w) => `${w.branch}: ${w.changed ?? "?"} changed, ${w.unmerged ?? "?"} unmerged  ${w.path}`);
	return [
		`Branch ${repo.branch ?? "unknown"}, ${sync}`,
		"",
		"Changed files",
		...list(repo.files, "none"),
		"",
		"Worktrees with work",
		...list(trees, "none"),
		...(repo.unchecked ? [`${repo.unchecked} more not checked`] : []),
		"",
		`Stashes: ${repo.stashes ?? "unknown"}`,
	];
}

function detailOf(action: Action, data: Data): { title: string; lines: string[] } {
	if (action.kind === "todo") return { title: "To do", lines: [action.text] };
	if (action.kind === "detail" && action.what === "repo" && data.repo) return { title: "Repository", lines: repoDetail(data.repo) };
	const busy = new Set(running().map((w) => w.id));
	const runs = (data.runs ?? []).filter((r) => !r.done && !busy.has(r.id)).map((r) => `run ${r.id}  ${r.agent}: ${r.goal}`);
	return { title: "Left open", lines: [...runs, ...(data.todos ?? []).map((t) => `todo: ${t}`)] };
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
		put("lately", () => deps.lately(cwd));
	}

	/** Only for a command context: nothing else can switch. */
	async function switchTo(ctx: any, id: string) {
		const target = (await deps.sessions(ctx)).find((s) => s.id === id);
		if (!target) return ctx.ui.notify(`No session ${id} in this folder`, "warning");
		if (!ctx.isIdle() && !(await ctx.ui.confirm("Switch session?", "A run is in progress; switching stops it."))) return;
		await ctx.switchSession(target.path);
	}

	async function perform(action: Action, ctx: any) {
		if (action.kind === "start") return addToPrompt(ctx, action.text);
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

					const draw = (width: number): Row[] => {
						const most = Math.max(6, Math.floor((tui.terminal?.rows ?? 30) * 0.8) - 6);
						if (detail) {
							const { title, lines } = detailOf(detail, data);
							const room = most - 4;
							const all = lines.flatMap((line) => wrapTextWithAnsi(stripEscapes(line).replace(/[\t\r\n]+/g, " ") || " ", Math.max(1, width)));
							scroll = Math.max(0, Math.min(scroll, all.length - room));
							const shown = all.slice(scroll, scroll + room);
							return [
								row([{ text: title, ink: "text", bold: true }, { text: all.length > room ? `  ${scroll + 1} to ${scroll + shown.length} of ${all.length}` : "", ink: "faint" }], width, visibleWidth),
								...shown.map((line) => row([{ text: truncateToWidth(line, width, "…"), ink: "sub" }], width, visibleWidth)),
								row([], width, visibleWidth),
								row([button(`${icon("open") ? "‹ " : ""}Back`, "plain", back)], width, visibleWidth),
							];
						}
						const drawn = drawSections(sectionsOf(data, ctx.sessionManager.getSessionId(), true), data, width, m, run, selected, most);
						picked = drawn.picked;
						if (selected >= picked.length && picked.length) {
							selected = picked.length - 1;
							return draw(width);
						}
						return drawn.rows;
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
							render(width: number, at?: At) {
								try {
									return lit((rows = draw(width)), at);
								} catch {
									return [truncateToWidth("Home cannot be drawn.", width)];
								}
							},
							handleInput(key: string) {
								onKey(key);
								tui.requestRender();
							},
							handleMouse(event: TuiMouseEvent): any {
								if (event.type === "move") return { handled: true, hot: !!rows[event.y]?.hot(event.x) };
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
						{ title: clean(basename(ctx.cwd)) || "/", close: () => done(undefined) },
					);
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: WIDEST + 6, minWidth: 40, maxHeight: "90%", margin: 1 } },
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
			const run = (action: Action) => void perform(action, ctx).catch(() => {});
			return clickable((width) => {
				// once there is a conversation the project's name is in the side panel, and Home a button under the prompt
				if (started) return [];
				const most = Math.max(8, (tui.terminal?.rows ?? 30) - (statuslineNow(tui) ? 15 : 11)); // the statusline has up to four rows
				return [...titleRows(ctx.cwd, width, m, !panelShown(tui), setupOpen() ? () => submitLine("/skill:atlas-setup") : undefined), ...drawSections(sectionsOf(data, current, !panelShown(tui)), data, width, m, run, -1, most).rows, row([], width, visibleWidth)];
			});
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
