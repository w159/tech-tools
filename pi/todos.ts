// The todo list of this session, for the side panel (side.ts) and the row above the prompt: an item counts as done only
// once it is completed AND verified. It comes from `todo_write`; a plan written with atlas_todo.py is read from the board.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { join } from "node:path";
import { PLUGINS, readJson } from "./claude-shape.ts";
import { sentence } from "../plugins/atlas/mod/ui/words.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { board, onBoard } from "./kit.ts";
import { current, subscribe } from "./live.ts";

export interface Todo {
	content: string;
	status: string;
	evidence?: string;
	phase?: string;
}

const ENTRY = "atlas-todos";
const contract = readJson(join(PLUGINS, "atlas", "contracts", "operating-contract.json"));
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
	const plan = (current()?.todos ?? []) as Todo[];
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

// ---------- what a screen draws ----------
/** done: finished and verified. unchecked: called finished, with no passing check behind it. held: left open when the run ended. */
export type StepState = "done" | "unchecked" | "now" | "held" | "next";
export interface Step {
	text: string;
	/** The phase of the gates it belongs to; "other" when it names none. */
	phase: string;
	state: StepState;
}
/** Set by ATLAS_PI_TODOS=off: the gates still keep the list, no screen shows it. */
const hidden = () => knobOff("ATLAS_PI_TODOS");

/** The list in the order it was written. `live`: the agent runs, so the item in progress is being worked on. */
export function steps(live = false): Step[] {
	if (hidden()) return [];
	const list = shownItems();
	const sure = items ? verified : new Set(list.filter((t) => isDone(t) && t.evidence?.trim()).map((t) => t.content));
	return list.map((t) => ({
		text: sentence(textOf(t)),
		phase: phaseOf(t),
		state: isDone(t) ? (sure.has(t.content) ? "done" : "unchecked") : t.status === "in_progress" ? (live ? "now" : "held") : "next",
	}));
}
/** The agent works without a list and was told to write one. */
export const planMissing = () => missing && !hidden();
/** Called when the list may have changed; returns the function that stops it. */
export function onPlan(listener: () => void): () => void {
	listeners.add(listener);
	const off = subscribe(listener);
	return () => {
		listeners.delete(listener);
		off();
	};
}
