// The move bar: what the owner retypes every day, as pills above the prompt. /moves or ctrl+alt+m lists them all.
import { execFile } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import { boardRoot } from "../plugins/atlas/omp/board-root.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { stripEscapes } from "../plugins/atlas/omp/strip-escapes.ts";
import { ownTodos } from "../plugins/atlas/mod/data/todos.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { board, hexOf, type Ink, onBoard, pill, type Row, row, type Segment, space, submitLine } from "./kit.ts";

const SHORTCUT = "ctrl+alt+m"; // no Pi default binds it (docs/keybindings.md)
const WIDGET = "atlas-moves";
const BAR_MOVES = 5;
const PROTECTED = /^(main|master|production|development|develop|dev|release\/.*)$/;

export interface Custom {
	label: string;
	text: string;
	ink: string;
}
export interface Git {
	changed: number;
	/** Their paths, as `git status --porcelain` prints them. */
	files?: string[];
	/** Empty on a detached HEAD. */
	branch: string;
	/** Local branches already merged into the default branch, protected ones and the current one left out. */
	merged: string[];
	/** Extra worktrees that sit on one of those branches. */
	trees: string[];
	github: boolean;
	release?: { tag: string; commits: number; files: string[] };
}
export interface Facts {
	git?: Git;
	todos: string[];
	notes: string[];
	custom: Custom[];
	/** The text proof.ts gives for "prove it", when that module is there. */
	reminder?: () => unknown;
	/** The changed files at session start, and whether an edit tool has succeeded since. */
	before?: string[];
	edited?: boolean;
}
export interface Move {
	label: string;
	ink: string;
	about: string;
	text: string;
	/** Why it cannot be sent now. */
	off?: string;
	/** Always there to send, so it does not by itself put the row on screen. */
	standing?: boolean;
	/** Sendable from /moves, but nothing of this session to offer, so the row leaves it out. */
	quiet?: boolean;
}

/** One line, no control characters, short enough to list. */
const oneLine = (text: unknown, max = 200) => {
	const flat = stripEscapes(String(text ?? "")).replace(/[\x00-\x1f\x7f\s]+/g, " ").trim();
	return flat.length > max ? `${flat.slice(0, max - 3)}...` : flat;
};
const bullets = (items: string[]) => items.slice(0, 20).map((i) => `- ${oneLine(i)}`).join("\n") + (items.length > 20 ? `\n- and ${items.length - 20} more` : "");

function proofText(reminder: Facts["reminder"]): string {
	try {
		const own = reminder?.();
		if (typeof own === "string" && own.trim()) return own;
	} catch {
		// the fallback below
	}
	const { state, files, check } = board().proof;
	if (state === "failed") return `The last check failed${check ? ` (${oneLine(check)})` : ""}. Fix the cause, run the check again and show me the command and its result lines.`;
	return `Prove this work. These files changed with no passing check since:\n${bullets(files)}\nRun the repository's own checks and show me each command and its result lines. Say what you could not check.`;
}

/** Every move in order of urgency, the unavailable ones with their reason. */
export function movesOf(facts: Facts): Move[] {
	const { proof, asks, push } = board();
	const git = facts.git;
	const noGit = "not a git repository";
	const open = asks.filter((a) => !a.done).map((a) => a.text);
	const unproven = proof.state === "unproven" || proof.state === "failed";
	const branch = git?.branch ?? "";
	const rest = [open.length && `These requests are still open:\n${bullets(open)}`, facts.todos.length && `These todos are still open:\n${bullets(facts.todos)}`].filter(Boolean);
	const release = git?.release;
	// Changes that were all there before the session, with nothing edited since, are not this session's to commit.
	const untouched = !facts.edited && proof.state === "clean" && !!facts.before && !!git?.files && [...git.files].sort().join("\n") === [...facts.before].sort().join("\n");
	const stale = git ? [...git.trees.map((t) => `worktree ${t}`), ...git.merged.map((b) => `branch ${b}`)] : [];
	return [
		{
			label: "Fix push",
			ink: "red",
			about: "the last push failed",
			text: push ? `The last git push failed: ${oneLine(push.cause)}. Suggested fix: ${oneLine(push.fix)}. Fix the cause and push again, without --force and without skipping hooks, then report the remote result.` : "",
			off: push ? undefined : "no failed push",
		},
		{
			label: "Prove it",
			ink: "yellow",
			about: proof.state === "failed" ? "the last check failed" : "edits with no check since",
			text: unproven ? proofText(facts.reminder) : "",
			off: unproven ? undefined : proof.state === "proven" ? "already proven" : "nothing edited",
		},
		{
			label: "Finish the rest",
			ink: "orange",
			about: `open asks: ${open.length}, open todos: ${facts.todos.length}`,
			text: rest.length ? `Finish the rest of the work.\n${rest.join("\n")}\nDo each one, or say why it cannot be done.` : "",
			off: rest.length ? undefined : "no open asks or todos",
		},
		{
			label: "Advisor notes",
			ink: "purple",
			about: `notes not addressed: ${facts.notes.length}`,
			text: facts.notes.length ? `Address these advisor notes. Fix each one or say why it does not apply, then mark it done on the board:\n${bullets(facts.notes)}` : "",
			off: facts.notes.length ? undefined : "no open advisor notes in this session",
		},
		{
			label: "Commit and push",
			ink: "green",
			about: untouched ? "changed before this session, the agent edited nothing" : `${git?.changed ?? 0} changed files${branch ? ` on ${branch}` : ""}`,
			quiet: untouched,
			text: git
				? `Commit and push this work. ${branch ? `The current branch is "${branch}".` : "HEAD is detached."} Commit only the changes that belong to this work, nothing else in the tree. Never commit or push to main, master or production: create or use the development branch this repository already uses. Run the repository's own checks first and stop if they fail. No AI attribution. Push, then report the remote result.`
				: "",
			off: !git ? noGit : !git.changed ? "nothing changed" : proof.state === "failed" ? "the last check failed" : undefined,
		},
		{
			label: "Release",
			ink: "pink",
			about: release ? `${release.commits} commits since ${release.tag}` : "bump, changelog, commit",
			text: release
				? `Prepare a release: ${release.commits} commits since tag ${release.tag}. Bump the version in ${release.files.join(", ")}, write the CHANGELOG entry from those commits, run the checks and commit. Then ask me before you create or push a tag.`
				: "",
			off: !git ? noGit : release ? undefined : "needs a version file, a CHANGELOG and commits since a tag",
		},
		...facts.custom.map((c) => ({ label: c.label, ink: c.ink, about: "your own move", text: c.text })),
		{
			label: "Clean up branches",
			ink: "blue",
			about: `worktrees: ${git?.trees.length ?? 0}, merged branches: ${git?.merged.length ?? 0}`,
			text: stale.length
				? `Clean up merged worktrees and branches. Candidates:\n${bullets(stale)}\nFirst list what you would remove and check each for unmerged commits and uncommitted changes, then wait for my go-ahead. Never delete unmerged work and never use --force.`
				: "",
			off: !git ? noGit : stale.length ? undefined : "nothing merged to remove",
		},
		{
			label: "Security alerts",
			ink: "cyan",
			about: "GitHub alerts for this repository",
			text: "Check the open security alerts of this GitHub repository (Dependabot, code scanning, secret scanning) with gh. List them by severity and fix what can be fixed safely. Do not dismiss any without asking me.",
			off: git?.github ? undefined : "no GitHub remote",
			standing: true,
		},
	];
}

// ---------- facts from disk ----------
const git = (cwd: string, ...args: string[]) =>
	new Promise<string | undefined>((resolve) => {
		try {
			execFile("git", args, { cwd, timeout: 2000, maxBuffer: 4 << 20, env: { ...process.env, GIT_OPTIONAL_LOCKS: "0" } }, (error, out) => resolve(error ? undefined : out.trimEnd()));
		} catch {
			resolve(undefined);
		}
	});
const lines = (text: string | undefined) => (text ? text.split("\n") : []);
const VERSION_FILES = ["package.json", "pyproject.toml", "Cargo.toml", "VERSION", ".claude-plugin/plugin.json"];

export async function readGit(cwd: string): Promise<Git | undefined> {
	const [root, status, head, remotes, origin, trees, tag] = await Promise.all([
		git(cwd, "rev-parse", "--show-toplevel"),
		git(cwd, "status", "--porcelain"),
		git(cwd, "symbolic-ref", "--short", "-q", "HEAD"),
		git(cwd, "remote", "-v"),
		git(cwd, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD"),
		git(cwd, "worktree", "list", "--porcelain"),
		git(cwd, "describe", "--tags", "--abbrev=0"),
	]);
	if (root === undefined) return undefined;
	const branch = head ?? "";
	const bases = origin ? [origin] : ["main", "master"];
	let merged: string[] = [];
	for (const base of bases) {
		const found = await git(cwd, "for-each-ref", "--format=%(refname:short)", `--merged=${base}`, "refs/heads");
		if (found === undefined) continue;
		merged = lines(found).filter((b) => b !== branch && b !== base && !PROTECTED.test(b));
		break;
	}
	// The first entry is the main checkout, which is never removed.
	const extra = (trees ?? "").split("\n\n").slice(1).flatMap((block) => {
		const path = /^worktree (.+)$/m.exec(block)?.[1];
		const on = /^branch refs\/heads\/(.+)$/m.exec(block)?.[1];
		return path && on && path !== root && merged.includes(on) ? [`${path} (${on})`] : [];
	});
	let release: Git["release"];
	const files = VERSION_FILES.filter((f) => existsSync(join(root, f)));
	if (tag && files.length && existsSync(join(root, "CHANGELOG.md"))) {
		const commits = Number(await git(cwd, "rev-list", "--count", `${tag}..HEAD`));
		if (commits > 0) release = { tag, commits, files };
	}
	const paths = lines(status).map((line) => line.slice(3));
	return { changed: paths.length, files: paths, branch, merged, trees: extra, github: /github\.com[:/]/.test(remotes ?? ""), release };
}

/** Open todos and advisor notes of this session, from the Atlas board. */
export function readBoard(cwd: string, sessionId: string | undefined): { todos: string[]; notes: string[] } {
	try {
		const all: any[] = JSON.parse(readFileSync(join(boardRoot(cwd, process.env), ".atlas", ".run", "todos.json"), "utf8")).items ?? [];
		const live = all.filter((i) => i && !i.archived && i.status !== "completed");
		const advisor = (i: any) => i.origin === "advisor" || String(i.content ?? "").startsWith("advisor[");
		return {
			todos: ownTodos(live.filter((i) => !advisor(i) && i.origin !== "dispatch"), sessionId || undefined).map((i: any) => String(i.content ?? "")),
			notes: live.filter((i) => advisor(i) && !!sessionId && i.session_id === sessionId).map((i) => String(i.content ?? "")),
		};
	} catch {
		return { todos: [], notes: [] };
	}
}

/** The owner's own moves from <agent dir>/atlas-moves.json; `bad` says what was left out. */
export function readCustom(dir = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent")): { custom: Custom[]; bad?: string } {
	let data: unknown;
	try {
		data = JSON.parse(readFileSync(join(dir, "atlas-moves.json"), "utf8"));
	} catch (error) {
		if ((error as NodeJS.ErrnoException).code === "ENOENT") return { custom: [] };
		return { custom: [], bad: "atlas-moves.json is not readable JSON; ignored" };
	}
	if (!Array.isArray(data)) return { custom: [], bad: "atlas-moves.json must be a list of {label, text, ink?}; ignored" };
	const custom: Custom[] = [];
	for (const entry of data) {
		const { label, text, ink = "cyan" } = (entry ?? {}) as Record<string, unknown>;
		if (typeof label !== "string" || typeof text !== "string" || typeof ink !== "string") continue;
		if (!/^#[0-9a-f]{6}$/i.test(ink) && typeof hexOf(ink as Ink) !== "string") continue;
		const name = oneLine(label, 24);
		const body = stripEscapes(text).replace(/[\x00-\x08\x0b-\x1f\x7f]/g, "").trim();
		if (name && body) custom.push({ label: name, text: body, ink });
	}
	const skipped = data.length - custom.length;
	return { custom, bad: skipped ? `atlas-moves.json: ignored ${skipped} bad entr${skipped === 1 ? "y" : "ies"} (each needs label, text, optional ink)` : undefined };
}

// ---------- screen ----------
type View = { on(event: string, handler: (event: any, ctx: any) => unknown): void };
type Tui = typeof import("@earendil-works/pi-tui");

/** The row above the prompt: at most five moves and "more". */
export function barRow(moves: Move[], width: number, visibleWidth: Tui["visibleWidth"], act: (move: Move) => void, more: () => void): Row {
	const ready = moves.filter((m) => !m.off && !m.quiet);
	// standing moves only fill what the urgent ones leave
	const shown = [...ready.filter((m) => !m.standing), ...ready.filter((m) => m.standing)].slice(0, BAR_MOVES);
	const segments: Segment[] = [space()];
	shown.forEach((m, i) => segments.push(pill(m.label, m.ink, () => act(m), i + 1), { ...space(), drop: i + 1 }));
	segments.push(pill("more", "soft", more));
	return row(segments, width, visibleWidth);
}

export function registerMoves(view: View, pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_MOVES")) return;
	const facts: Facts = { todos: [], notes: [], custom: [] };
	let ctx: ExtensionContext | undefined;
	let tui: Tui | undefined;
	let busy = false;
	let onScreen = false;
	let warned = false;
	let asked = 0; // the newest read wins
	let stop: (() => void) | undefined;
	let close: (() => void) | undefined;

	function send(move: Move, edit: boolean, at: ExtensionContext) {
		if (edit) {
			const draft = at.ui.getEditorText();
			at.ui.setEditorText(draft.trim() ? `${draft}\n${move.text}` : move.text);
		} else if (move.text.startsWith("/") && submitLine(move.text)) return;
		else if (at.isIdle()) pi.sendUserMessage(move.text);
		else pi.sendUserMessage(move.text, { deliverAs: "followUp" });
	}

	/** Puts the row up, redraws it, or takes it away. */
	function show() {
		try {
			if (!ctx || !tui) return;
			const due = !busy && !board().busy && movesOf(facts).some((m) => !m.off && !m.standing && !m.quiet);
			if (!due) {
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
								drawn = barRow(movesOf(facts), width, visibleWidth, (m) => send(m, edit, at), () => void open(at));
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

	async function refresh(at: ExtensionContext, first = false) {
		const mine = ++asked;
		tui ??= await import("@earendil-works/pi-tui");
		// written by another part of the adapter; without it the text is built here
		const proof: any = await import("./proof.ts" as string).catch(() => undefined);
		const read = await readGit(at.cwd);
		// kept even when a run has already started and this read is otherwise stale
		if (first) facts.before = read?.files;
		if (mine !== asked) return;
		const own = readCustom();
		if (own.bad && !warned) {
			warned = true;
			at.ui.notify(own.bad, "warning");
		}
		Object.assign(facts, readBoard(at.cwd, at.sessionManager.getSessionId()), { git: read, custom: own.custom, reminder: proof?.proofReminder });
		show();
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
					let selected = Math.max(0, movesOf(facts).findIndex((m) => !m.off));
					let top = 0; // first move on screen
					let shown = 0;
					let scroll = 0; // first line of the text on screen
					let page = 1;
					let note = "";
					let buttons: Row | undefined;
					let buttonsAt = -1;
					const select = (index: number) => {
						selected = Math.max(0, Math.min(movesOf(facts).length - 1, index));
						scroll = 0;
						note = "";
					};
					const pick = (edit: boolean) => {
						const move = movesOf(facts)[selected];
						if (!move) return;
						if (move.off) note = `Cannot send: ${move.off}`;
						else done({ move, edit });
					};

					const draw = (width: number): string[] => {
						const moves = movesOf(facts);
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
			if (picked) send(picked.move, picked.edit, at);
		} catch {
			// cosmetic only
		} finally {
			close = undefined;
		}
	}

	view.on("session_start", async (_event, at) => {
		ctx = at;
		busy = false;
		onScreen = false;
		stop?.();
		stop = onBoard(show);
		facts.before = undefined;
		facts.edited = false;
		await refresh(at, true);
	});
	view.on("tool_result", (event: any) => {
		if (!event?.isError && /(^|__)(edit|write|ctx_patch)$/.test(event?.toolName ?? "")) facts.edited = true;
	});
	view.on("agent_start", () => {
		busy = true;
		asked++; // a read still under way belongs to the run before
		show();
	});
	view.on("agent_settled", async (_event, at) => {
		ctx = at;
		busy = false;
		await refresh(at);
	});
	view.on("session_shutdown", () => {
		asked++;
		stop?.();
		close?.();
		if (onScreen) ctx?.ui.setWidget(WIDGET, undefined);
		onScreen = false;
		ctx = undefined;
	});
	pi.registerCommand("moves", { description: "Send one of your usual requests", handler: async (_args, at) => open(at) });
	pi.registerShortcut(SHORTCUT, { description: "Open the move list", handler: async (at) => open(at) });
}
