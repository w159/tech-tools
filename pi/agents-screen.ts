// The atlas_agent workers and the background jobs as a floating Pi overlay: /atlas-agents or ctrl+alt+w. It lists and
// reads both, and stops and resumes workers.
import { closeSync, fstatSync, openSync, readdirSync, readSync, statSync } from "node:fs";
import { join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { stripEscapes } from "./strip-escapes.ts";
import { spinNow } from "./board.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { button, lit, type Row, row, type Segment, space } from "./kit.ts";
import { lead, type Tone } from "./look.ts";
import { type Job, jobsOf, lastLine, outputOf } from "./jobs.ts";
import type { At } from "./pointer.ts";
import { briefOf, findRuns, type Run, running } from "./runs.ts";

const SHORTCUT = "ctrl+alt+w"; // no Pi default binds it (docs/keybindings.md)
const DONE_SHOWN = 20;
const TAIL_BYTES = 256 * 1024;

interface Item {
	id: string;
	state: "running" | "unfinished" | "done" | "failed";
	title: string;
	/** Elapsed for a running worker, age for a stored run. */
	time: string;
	rest: string;
	run?: Run;
	job?: Job;
}

const clean = (text: string) => stripEscapes(text).replace(/\t/g, "  ");
const oneLine = (text: string) => clean(text).replace(/\n/g, " ");

function span(ms: number): string {
	const s = Math.max(0, Math.floor(ms / 1000));
	if (s < 60) return `${s}s`;
	if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
	return s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`;
}

function itemsOf({ cwd, sessionManager }: ExtensionContext): Item[] {
	const stored = findRuns(cwd);
	const now = Date.now();
	const live = running();
	const workers: Item[] = live.map((w) => ({
		id: w.id,
		state: "running",
		title: oneLine(w.name),
		time: span(now - w.startedAt),
		rest: oneLine(`(${w.role})${w.tool ? ` ${w.tool}` : ""}`),
		run: stored.find((r) => r.id === w.id),
	}));
	const past = stored.filter((r) => !live.some((w) => w.id === r.id));
	const row = (run: Run): Item => ({ id: run.id, state: run.done ? "done" : "unfinished", title: oneLine(run.agent), time: `${span(now - run.started)} ago`, rest: oneLine(run.goal), run });
	const jobs = jobsOf(cwd, sessionManager.getSessionId()).reverse().map((job): Item => ({
		id: job.id,
		state: job.state,
		title: oneLine(job.name),
		time: job.state === "running" ? span(now - job.startedAt) : `${span(now - (job.endedAt ?? job.startedAt))} ago`,
		rest: oneLine(job.state === "running" ? lastLine(outputOf(job)) || job.command : job.how || job.command),
		job,
	}));
	return [...jobs.filter((j) => j.state === "running"), ...workers, ...jobs.filter((j) => j.state !== "running").slice(0, DONE_SHOWN), ...past.filter((r) => !r.done).map(row), ...past.filter((r) => r.done).slice(0, DONE_SHOWN).map(row)];
}

/** The last thing the worker said, from the end of its newest session file: there while it runs and after. */
function latestOutput(dir: string): string {
	try {
		const sessions = join(dir, "session");
		const files = readdirSync(sessions).filter((f) => f.endsWith(".jsonl")).map((f) => join(sessions, f));
		const newest = files.sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
		if (!newest) return "";
		const fd = openSync(newest, "r");
		let tail: string;
		try {
			const size = fstatSync(fd).size;
			const buffer = Buffer.alloc(Math.min(size, TAIL_BYTES));
			tail = buffer.toString("utf8", 0, readSync(fd, buffer, 0, buffer.length, size - buffer.length));
		} finally {
			closeSync(fd);
		}
		for (const line of tail.split("\n").reverse()) {
			try {
				const { message } = JSON.parse(line);
				if (message?.role !== "assistant") continue;
				const text = message.content.map((part: any) => (part.type === "text" ? part.text : "")).join("");
				if (text.trim()) return text;
			} catch {
				// a line cut by the tail or still being written
			}
		}
	} catch {
		// no session saved yet
	}
	return "";
}

function detailOf(item: Item): string {
	if (item.job) return clean(`Command\n${item.job.command || "Not saved."}\n\nOutput\n${outputOf(item.job).replace(/\r\n?/g, "\n").trimEnd() || "Nothing printed yet."}`);
	let brief = "";
	try {
		if (item.run) brief = briefOf(item.run);
	} catch {
		// removed since it was listed
	}
	const output = item.run ? latestOutput(item.run.dir) : "";
	return clean(`Latest output\n${output || "Nothing saved yet."}\n\nBrief\n${brief || "Not saved."}`);
}

/** The runner that stops a worker lives with the runner that starts it; loaded on the first stop. */
async function stopWorker(id: string): Promise<boolean> {
	const agents = (await import("./agents.ts")) as { stopAgent?: (id: string) => boolean };
	return agents.stopAgent?.(id) ?? false;
}

type View = { on(event: string, handler: (event: any, ctx: any) => unknown): void };
type Deps = { stop: (id: string) => boolean | Promise<boolean> };

export function registerAgentsScreen(view: View, pi: ExtensionAPI, deps: Deps = { stop: stopWorker }) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_AGENTS_SCREEN")) return;
	// Set while the overlay is up: it closes it, and keeps a second one from opening.
	let close: (() => void) | undefined;

	async function open(ctx: ExtensionContext) {
		if (ctx.mode !== "tui" || close) return;
		close = () => {}; // claimed before the first await
		let timer: ReturnType<typeof setInterval> | undefined;
		try {
			// Loaded here so the rest of the adapter loads where pi-tui cannot be resolved (bun tests).
			const { matchesKey, truncateToWidth, wrapTextWithAnsi, visibleWidth } = await import("@earendil-works/pi-tui");
			const request = await ctx.ui.custom<string | undefined>(
				(tui, theme, _keys, done) => {
					let items = itemsOf(ctx);
					// held by id, not row: the list reorders as workers finish, and s must not move to another one
					let selected = items[0]?.id;
					let detail: { item: Item; text: string; end?: number } | undefined;
					let confirm: Item | undefined;
					let note = "";
					let scroll = 0;
					let top = 0; // first list row on screen
					let drawn: Row[] = [];

					const index = () => Math.max(0, items.findIndex((i) => i.id === selected));
					const move = (step: number) => {
						selected = items[Math.max(0, Math.min(items.length - 1, index() + step))]?.id;
					};
					const refresh = () => {
						items = itemsOf(ctx);
						if (!items.some((i) => i.id === selected)) selected = items[0]?.id;
						if (detail) {
							detail.item = items.find((i) => i.id === detail!.item.id) ?? detail.item;
							detail.text = detailOf(detail.item);
						}
					};
					timer = setInterval(() => {
						try {
							refresh();
							tui.requestRender();
						} catch {
							// cosmetic only
						}
					}, 1000);
					timer.unref?.();
					close = () => done(undefined);

					const open = (item: Item) => {
						selected = item.id;
						detail = { item, text: detailOf(item) };
						scroll = 0;
						note = "";
					};
					const askStop = (item: Item) => {
						if (item.job && item.state === "running") note = `Type /kill ${item.id} to stop this job`;
						else if (item.state === "running") confirm = item;
						else note = "Only an agent that is working can be stopped";
					};
					const resume = (item: Item) => {
						if (item.state !== "unfinished") note = "Only a run that was cut off can be resumed";
						else done(`Call atlas_agent with resume: "${item.id}" to continue the cut-off ${item.title} run (${item.rest}).`);
					};
					const MARK: Record<Item["state"], [string, Tone, string]> = { running: ["●", "accent", "Working"], unfinished: ["▲", "warn", "Cut off"], done: ["✓", "ok", "Done"], failed: ["✕", "bad", "Failed"] };

					const draw = (width: number): Row[] => {
						const line = (...segments: Segment[]) => row(segments, width, visibleWidth);
						const cut = (text: string, cells: number) => (cells > 1 ? truncateToWidth(text, cells, "…").replace(/\x1b\[[0-9;]*m/g, "") : "");
						const height = Math.max(8, Math.min(Math.floor(tui.terminal.rows * 0.8), tui.terminal.rows - 2) - FRAME_ROWS);
						const room = height - 3;
						const out: Row[] = [];
						const chosen = detail?.item ?? items[index()];
						if (detail) {
							const { item } = detail;
							const [mark, tone, word] = MARK[item.state];
							out.push(line({ text: `${item.state === "running" ? spinNow() : mark} `, ink: tone, bold: true }, { text: item.title, ink: "text", bold: true }, { text: `  ${word}, ${item.time}`, ink: "sub" }), line());
							const all = wrapTextWithAnsi(detail.text, Math.max(1, width));
							const end = Math.max(0, all.length - room + 2);
							// what a job prints is followed until the owner scrolls up
							if (item.job && scroll >= (detail.end ?? 0)) scroll = end;
							detail.end = end;
							scroll = Math.max(0, Math.min(scroll, end));
							const title = /^(Latest output|Brief|Command|Output)$/;
							for (const text of all.slice(scroll, scroll + room - 2)) out.push(line({ text: cut(text, width), ink: title.test(text) ? "text" : "sub", bold: title.test(text) }));
						} else if (!items.length) {
							out.push(line({ text: "No agent or background job has run here yet.", ink: "text" }), line({ text: cut("Atlas sends one when parts can run side by side, or for an independent check.", width), ink: "sub" }));
						} else {
							top = Math.max(0, Math.min(index(), Math.max(top, index() - room + 1), items.length - room));
							items.slice(top, top + room).forEach((i) => {
								const here = i.id === selected;
								const [mark, tone, word] = MARK[i.state];
								const base = { listed: true, ...(here ? { fill: "s2" } : {}), act: () => (here ? open(i) : void ((selected = i.id), (confirm = undefined))) };
								const right = `  ${i.state === "done" || i.state === "failed" || width < 60 ? i.time : `${word}, ${i.time}`} `;
								const title = cut(i.title, Math.floor(width * 0.4));
								const rest = cut(i.rest, width - visibleWidth(title) - right.length - 7);
								out.push(line({ ...base, text: here ? "▌ " : "  ", ink: "accent" }, { ...base, text: `${i.state === "running" ? spinNow() : mark} `, ink: tone, bold: true }, { ...base, text: title, ink: "text", bold: here }, { ...base, text: `  ${rest}`, ink: "sub" }, { ...base, text: " ".repeat(Math.max(0, width - 6 - visibleWidth(title) - visibleWidth(rest) - right.length)) }, { ...base, text: right, ink: "faint" }));
							});
						}
						while (out.length < Math.min(room, 6)) out.push(line());
						out.push(line());
						if (confirm) {
							const item = confirm;
							const answer = (yes: boolean) => () => {
								confirm = undefined;
								if (yes) void stop(item);
							};
							out.push(line({ text: `Stop ${cut(item.title, 40)}?  `, ink: "text", bold: true }, button("Stop it", "bad", answer(true)), space(), button("Keep it working", "plain", answer(false))));
						} else {
							const buttons: Segment[] = [];
							if (detail) buttons.push(button("‹ Back", "plain", () => void (detail = undefined)), space());
							else if (chosen) buttons.push(button("Read", "main", () => open(chosen)), space());
							if (chosen?.state === "running" && !chosen.job) buttons.push(button(`${lead("stop")}Stop`, "plain", () => askStop(chosen)), space());
							if (chosen?.state === "unfinished") buttons.push(button("Resume", detail ? "main" : "plain", () => resume(chosen)), space());
							out.push(line(...buttons, { text: note ? ` ${cut(note, width - 30)}` : "", ink: "warn" }));
						}
						return out;
					};

					const stop = async (item: Item) => {
						try {
							note = (await deps.stop(item.id)) ? `Stopping ${item.title}` : `Could not stop ${item.title}`;
						} catch {
							note = `Could not stop ${item.title}`;
						}
						tui.requestRender();
					};

					const onKey = (data: string) => {
						const is = (key: Parameters<typeof matchesKey>[1]) => matchesKey(data, key);
						if (confirm) {
							const item = confirm;
							confirm = undefined;
							if (is("y")) void stop(item);
							return;
						}
						note = "";
						const item = detail?.item ?? items[index()];
						if (is("ctrl+c") || is("q")) return done(undefined);
						if (is("escape")) {
							if (!detail) return done(undefined);
							detail = undefined;
						} else if (is("up") || is("down")) {
							const step = is("up") ? -1 : 1;
							if (detail) scroll += step;
							else move(step);
						} else if (!item) return;
						else if (is("enter")) detail || open(item);
						else if (is("s")) askStop(item);
						else if (is("r")) resume(item);
					};

					return framed({
						render(width: number, at?: At) {
							try {
								return lit((drawn = draw(width)), at);
							} catch {
								return [truncateToWidth("The agents cannot be drawn.", width)];
							}
						},
						handleInput(data: string) {
							onKey(data);
							tui.requestRender();
						},
						handleMouse(event: { type: string; button: string; x: number; y: number; wheelDelta?: number }): any {
							if (event.type === "move") return { handled: true, hot: !!drawn[event.y]?.hot(event.x) };
							if (event.type === "wheel") {
								if (detail) scroll += event.wheelDelta ?? 0;
								else move(Math.sign(event.wheelDelta ?? 0));
							} else if (event.type !== "click" || event.button !== "left" || !drawn[event.y]?.click(event.x)) return;
							tui.requestRender();
							return { handled: true };
						},
						invalidate() {},
					}, theme, visibleWidth, { title: "Agents and background jobs", close: () => done(undefined) });
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: "80%", minWidth: 40, maxHeight: "85%", margin: 1 } },
			);
			// after the overlay is gone, and behind whatever is already typed: nothing is sent or lost
			if (request) {
				const draft = ctx.ui.getEditorText();
				ctx.ui.setEditorText(draft.trim() ? `${draft}\n${request}` : request);
			}
		} catch {
			// cosmetic only
		} finally {
			clearInterval(timer);
			close = undefined;
		}
	}

	pi.registerCommand("atlas-agents", { description: "Read the background jobs, and read, stop and resume Atlas agents", handler: async (_args, ctx) => open(ctx) });
	pi.registerShortcut(SHORTCUT, { description: "Open the Atlas agents screen", handler: async (ctx) => open(ctx) });
	view.on("session_shutdown", () => close?.());
}
