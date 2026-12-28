// The todo list of this session, directly above the prompt: grouped by gate phase, and struck through only once an item
// is completed AND verified. The list comes from `todo_write`; a plan written with atlas_todo.py is read from the board.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { join } from "node:path";
import { PLUGINS, readJson } from "./claude-shape.ts";
import { board, type Ink, onBoard, paint } from "./kit.ts";
import { current, subscribe } from "./live.ts";

type View = { on(event: any, handler: (event: any, ctx: ExtensionContext) => unknown): void };
export interface Todo {
	content: string;
	status: string;
	evidence?: string;
	phase?: string;
}

const KEY = "atlas-todo";
const ENTRY = "atlas-todos";
const contract = readJson(join(PLUGINS, "atlas", "contracts", "operating-contract.json"));
const INKS: Record<string, Ink> = { research: "cyan", theory: "purple", test: "yellow", validate: "soft", implement: "blue", verify: "green", docs: "pink", other: "dim" };
/** Gate order. `docs` closes the loop but is no header phase; `other` holds items without a phase. */
const ORDER: string[] = [...contract.todoPhases, "docs", "other"];
/** Work that a command can check: evidence alone does not verify it while the last edit has no passing check. */
const CHECKED = new Set(["test", "implement", "verify"]);

const PREFIX = /^\s*\[(\w+)\]\s*/;
const phaseOf = (todo: Todo): string => [PREFIX.exec(todo.content)?.[1]?.toLowerCase(), todo.phase].find((p) => p && ORDER.includes(p)) ?? "other";
const textOf = (todo: Todo) => plain(ORDER.includes(PREFIX.exec(todo.content)?.[1]?.toLowerCase() ?? "") ? todo.content.replace(PREFIX, "") : todo.content);
/** Plan text is written by a model: no escape or control codes reach the terminal. */
function plain(text: string) {
	return text.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, "").replace(/[\x00-\x1f\x7f-\x9f]+/g, " ").trim();
}

// ---------- state ----------
let items: Todo[] | undefined; // undefined: todo_write was never used, so the board is asked
let verified = new Set<string>();
let missing = false;
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((listener) => listener());

const isDone = (todo: Todo) => todo.status === "completed";
const unchecked = () => ["unproven", "failed"].includes(board().proof.state);

/** Once verified an item stays so until it is reopened: a later edit belongs to a later item. */
function settle(list: Todo[]): boolean {
	const before = [...verified].join("\n");
	const kept = list.filter((t) => isDone(t) && (verified.has(t.content) || (t.evidence?.trim() && !(CHECKED.has(phaseOf(t)) && unchecked()))));
	verified = new Set(kept.map((t) => t.content));
	return [...verified].join("\n") !== before;
}

/** True while a list with open work exists. */
export const hasOpenPlan = () => shownItems().some((t) => !isDone(t));
/** The agent works without a list: the widget says so. */
export function setPlanMissing(value: boolean) {
	if (missing === value) return;
	missing = value;
	changed();
}

function shownItems(): Todo[] {
	if (items) return items;
	const plan = ((current() as any)?.todos ?? []) as Todo[];
	return plan.some((t) => !isDone(t)) ? plan : [];
}

/** Keeps the list and what is verified. Runs in every mode; only the widget needs a terminal. */
export function registerPlan(pi: ExtensionAPI) {
	const save = () => pi.appendEntry(ENTRY, { items, verified: [...verified] });
	const load = (_event: unknown, ctx: ExtensionContext) => {
		const last: any = ctx.sessionManager.getBranch?.().findLast((e: any) => e.type === "custom" && e.customType === ENTRY);
		items = last?.data?.items;
		verified = new Set(last?.data?.verified ?? []);
		missing = false;
		changed();
	};
	pi.on("session_start", load);
	pi.on("session_tree", load);
	pi.on("tool_result", (event) => {
		const todos = (event.input as any)?.todos;
		if (event.toolName !== "todo_write" || event.isError || !Array.isArray(todos)) return;
		items = todos.map(({ content, status, evidence }: Todo) => ({ content, status, evidence }));
		missing = false;
		settle(items);
		save();
		changed();
	});
	// A finished list is done with once the owner asks for something new.
	pi.on("before_agent_start", (event) => {
		if (event.messageType !== "user" || !items?.length || !items.every(isDone)) return;
		items = [];
		verified.clear();
		save();
		changed();
	});
	onBoard(() => {
		if (!items || !settle(items)) return;
		save();
		changed();
	});
}

// ---------- drawing ----------
type Cut = (text: string, width: number) => string;

export function todoRows(list: readonly Todo[], sure: ReadonlySet<string>, width: number, max: number, cut: Cut): string[] {
	const groups = ORDER.map((phase) => ({ phase, todos: list.filter((t) => phaseOf(t) === phase) })).filter((g) => g.todos.length);
	const checked = (g: (typeof groups)[number]) => g.todos.filter((t) => sure.has(t.content)).length;
	const whole = (g: (typeof groups)[number]) => checked(g) === g.todos.length;
	const active = (g: (typeof groups)[number]) => g.todos.some((t) => t.status === "in_progress");

	// Short of room: fold what is finished, then what is furthest away.
	const folded = new Set<string>();
	const size = () => 1 + groups.reduce((n, g) => n + 1 + (folded.has(g.phase) ? 0 : g.todos.length), 0);
	for (const g of [...groups.filter(whole), ...groups.filter((g) => !whole(g) && !active(g)).reverse()]) if (size() > max) folded.add(g.phase);

	const line = (lead: string, text: string, tail: string, look: Parameters<typeof paint>[1], leadInk: Ink) =>
		paint(lead, { ink: leadInk }) + paint(cut(text, Math.max(1, width - lead.length - tail.length)), look) + paint(tail, { ink: "yellow" });
	const itemRow = (t: Todo) => {
		const text = textOf(t);
		if (sure.has(t.content)) return line("   \u2713 ", text, "", { ink: "dim", strike: true }, "green");
		if (isDone(t)) return line("   \u25d0 ", text, width > 50 ? "  done, not verified" : " ?", { ink: "text" }, "yellow");
		if (t.status === "in_progress") return line("   \u25b8 ", text, "", { ink: "text", bold: true }, "cyan");
		return line("   \u25cb ", text, "", { ink: "soft" }, "dim");
	};
	const rows: string[] = [];
	let from = 0;
	for (const g of groups) {
		if (active(g) && !from) from = rows.length;
		const label = `${g.phase} ${checked(g)}/${g.todos.length}`;
		rows.push(whole(g) ? line(" \u2713 ", label, "", { ink: "dim", strike: true }, "green") : line(" \u00b7 ", label, "", { ink: INKS[g.phase], bold: true }, INKS[g.phase]!));
		if (!folded.has(g.phase)) rows.push(...g.todos.map(itemRow));
	}
	const title = paint(cut(` Todo  ${list.filter((t) => sure.has(t.content)).length} of ${list.length} verified`, width), { ink: "pink", bold: true });
	if (rows.length + 1 <= max) return [title, ...rows];
	const room = Math.max(1, max - 2);
	const start = Math.min(from, rows.length - room);
	return [title, ...rows.slice(start, start + room), paint(cut(`   ${rows.length - room} more rows`, width), { ink: "dim" })];
}

/** Half of what a terminal has left after the prompt, footer and band; the team panel gets the other half. */
const maxRows = () => Math.max(4, Math.min(18, Math.floor(((process.stdout.rows || 40) - 12) / 2)));

export function registerTodos(view: View) {
	let ctx: ExtensionContext | undefined;
	let shown = false;
	let stops: (() => void)[] = [];
	let cut: Cut = (text, width) => text.slice(0, width);

	// Pi draws the widget set last nearest to the prompt, so setting it again keeps the list there.
	const place = () => {
		try {
			const any = missing || shownItems().length > 0;
			if (!any && !shown) return;
			shown = any;
			ctx?.ui.setWidget(KEY, any ? () => ({ render, invalidate() {} }) : undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
	};
	const render = (columns: number): string[] => {
		const width = Math.max(1, Math.min(120, columns - 2));
		const list = shownItems();
		if (!list.length) return missing ? [paint(cut(" Todo  no list yet, the agent was told to write one", width), { ink: "yellow" })] : [];
		const sure = items ? verified : new Set(list.filter((t) => isDone(t) && t.evidence?.trim()).map((t) => t.content));
		return todoRows(list, sure, width, maxRows(), cut);
	};
	const stop = () => {
		for (const end of stops.splice(0)) end();
	};
	view.on("session_start", async (_event, next) => {
		stop();
		ctx = next;
		shown = false;
		const { truncateToWidth } = await import("@earendil-works/pi-tui");
		cut = (text, width) => truncateToWidth(text, width, "\u2026");
		listeners.add(place);
		stops = [subscribe(place), () => void listeners.delete(place)];
		place();
	});
	view.on("session_shutdown", () => {
		stop();
		ctx?.ui.setWidget(KEY, undefined);
		ctx = undefined;
	});
}
