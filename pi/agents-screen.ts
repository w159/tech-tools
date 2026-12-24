// The atlas_agent workers as a floating Pi overlay: /atlas-agents or ctrl+alt+w. It lists, reads, stops and resumes.
import { closeSync, fstatSync, openSync, readdirSync, readSync, statSync } from "node:fs";
import { join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { stripEscapes } from "../plugins/atlas/omp/strip-escapes.ts";
import { FRAME_ROWS, framed } from "./frame.ts";
import { briefOf, findRuns, type Run, running } from "./runs.ts";

const SHORTCUT = "ctrl+alt+w"; // no Pi default binds it (docs/keybindings.md)
const DONE_SHOWN = 20;
const TAIL_BYTES = 256 * 1024;

interface Item {
	id: string;
	state: "running" | "unfinished" | "done";
	title: string;
	/** Elapsed for a running worker, age for a stored run. */
	time: string;
	rest: string;
	run?: Run;
}

const clean = (text: string) => stripEscapes(text).replace(/\t/g, "  ");
const oneLine = (text: string) => clean(text).replace(/\n/g, " ");

function span(ms: number): string {
	const s = Math.max(0, Math.floor(ms / 1000));
	if (s < 60) return `${s}s`;
	if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
	return s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`;
}

function itemsOf(cwd: string): Item[] {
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
	return [...workers, ...past.filter((r) => !r.done).map(row), ...past.filter((r) => r.done).slice(0, DONE_SHOWN).map(row)];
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
	let brief = "";
	try {
		if (item.run) brief = briefOf(item.run);
	} catch {
		// removed since it was listed
	}
	const output = item.run ? latestOutput(item.run.dir) : "";
	return clean(`BRIEF\n${brief || "(not saved)"}\n\nLATEST OUTPUT\n${output || "(nothing saved yet)"}`);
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
					let items = itemsOf(ctx.cwd);
					// held by id, not row: the list reorders as workers finish, and s must not move to another one
					let selected = items[0]?.id;
					let detail: { item: Item; text: string } | undefined;
					let confirm: Item | undefined;
					let note = "";
					let scroll = 0;
					let top = 0; // first list row on screen
					let shown = 0; // list rows on screen, for clicks

					const index = () => Math.max(0, items.findIndex((i) => i.id === selected));
					const move = (step: number) => {
						selected = items[Math.max(0, Math.min(items.length - 1, index() + step))]?.id;
					};
					const refresh = () => {
						items = itemsOf(ctx.cwd);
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

					const draw = (width: number): string[] => {
						const rows = tui.terminal.rows;
						const height = Math.max(4, Math.min(Math.floor(rows * 0.85), rows - 2) - FRAME_ROWS);
						const room = height - 2; // the heading and the key hint
						let head: string;
						let body: string[];
						let hint: string;
						if (detail) {
							const { item } = detail;
							head = `${item.state}  ${item.title}  ${item.time}`;
							const all = wrapTextWithAnsi(detail.text, Math.max(1, width));
							scroll = Math.max(0, Math.min(scroll, all.length - room));
							body = all.slice(scroll, scroll + room);
							hint = `up/down scroll  esc back  ${scroll + body.length}/${all.length}`;
						} else {
							head = "Atlas agents";
							top = Math.max(0, Math.min(index(), Math.max(top, index() - room + 1), items.length - room));
							const visible = items.slice(top, top + room);
							shown = visible.length;
							body = visible.map((i) => `${i.id === selected ? ">" : " "} ${i.state.padEnd(10)} ${i.time}  ${i.title}  ${i.rest}`);
							if (!items.length) body = ["No agent runs in this project yet.", "Workers started with atlas_agent show here."];
							hint = "enter open  s stop  r resume  esc close";
						}
						if (confirm) hint = `Stop ${confirm.title}? y / n`;
						else if (note) hint = note;
						return [head, ...body, hint].map((line) => truncateToWidth(line, width));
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
						else if (is("enter")) {
							detail ??= { item, text: detailOf(item) };
							scroll = 0;
						} else if (is("s")) {
							if (item.state === "running") confirm = item;
							else note = "Only a running agent can be stopped";
						} else if (is("r")) {
							if (item.state !== "unfinished") note = "Only an unfinished run can be resumed";
							else done(`Call atlas_agent with resume: "${item.id}" to continue the cut-off ${item.title} run (${item.rest}).`);
						}
					};

					return framed({
						render(width: number) {
							try {
								return draw(width);
							} catch {
								return [truncateToWidth("atlas agents unavailable (esc closes)", width)];
							}
						},
						handleInput(data: string) {
							onKey(data);
							tui.requestRender();
						},
						handleMouse(event: { type: string; button: string; y: number; wheelDelta?: number }) {
							if (event.type === "wheel") {
								if (detail) scroll += event.wheelDelta ?? 0;
								else move(Math.sign(event.wheelDelta ?? 0));
							} else if (event.type === "click" && event.button === "left" && !detail && event.y >= 1 && event.y <= shown) {
								selected = items[top + event.y - 1]?.id;
								confirm = undefined;
							} else return;
							tui.requestRender();
							return { handled: true };
						},
						invalidate() {},
					}, theme, visibleWidth);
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

	pi.registerCommand("atlas-agents", { description: "List, read, stop and resume Atlas agents", handler: async (_args, ctx) => open(ctx) });
	pi.registerShortcut(SHORTCUT, { description: "Open the Atlas agents screen", handler: async (ctx) => open(ctx) });
	view.on("session_shutdown", () => close?.());
}
