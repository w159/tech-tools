// Makes the lead keep its todo list and use the tools that save context, whatever the model tends to do.
// The status header is handled in contract.ts. Workers have a brief instead of a plan, so none of this runs there.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { hasOpenPlan, setPlanMissing } from "./todos.ts";

/** A lookup or a one-line fix ends within this many tool calls and needs no list. */
const FREE_CALLS = 3;
/** Calls between two reminders of the same kind. */
const REPEAT = 10;
const STALE = 15;
/** About 100 lines. Smaller results cost less than the detour. */
const LARGE = 6000;
const CHANGES = new Set(["edit", "write", "ctx_patch", "atlas_agent", "atlas_team"]);
const RAW = new Set(["read", "bash", "powershell", "grep", "find", "ls"]);
/** Instructions are meant to be read whole. */
const WHOLE = /(\.md$|\/skills\/)/;

const NO_LIST = "Atlas: this work has no todo list. Call todo_write now with the whole plan, each item starting with its phase ([research], [theory], [test], [validate], [implement], [verify] or [docs]).";
const STALE_LIST = "Atlas: the todo list has not changed for a while. If an item is finished or new work came up, call todo_write with the whole list; give each completed item its evidence.";
const USE_CONTEXT_TOOLS = "Atlas: that was a large raw result. For logs, long files, searches and test output use ctx_execute (set `file` for a file) and print only the answer; native read stays right for the lines you are about to edit.";

const baseName = (tool: string) => tool.split("__").at(-1)!;

export function registerHabits(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_HABITS")) return;
	let calls = 0;
	let written = false; // in this prompt: a list that is all completed still counts
	let sinceWrite = 0;
	let large = 0;
	const active = (tool: string) => pi.getActiveTools().includes(tool);
	const planned = () => written || hasOpenPlan();

	const reset = () => {
		calls = sinceWrite = large = 0;
		written = false;
		setPlanMissing(false);
	};
	pi.on("session_start", reset);
	pi.on("before_agent_start", (event) => {
		if (event.messageType === "user") reset();
	});

	pi.on("tool_call", (event) => {
		if (event.toolName === "todo_write") {
			// At the call, not its result: an edit in the same message must not be refused.
			written = true;
			sinceWrite = 0;
			return;
		}
		if (!event.parentToolCallId) {
			calls++;
			sinceWrite++;
		}
		if (calls <= FREE_CALLS || !CHANGES.has(baseName(event.toolName)) || planned() || !active("todo_write")) return;
		setPlanMissing(true);
		return { block: true, reason: `${NO_LIST} Then repeat this call.` };
	});

	function planReminder(): string | undefined {
		if (!active("todo_write")) return;
		if (!planned()) {
			if (calls < FREE_CALLS || (calls - FREE_CALLS) % REPEAT) return;
			setPlanMissing(true);
			return NO_LIST;
		}
		if (hasOpenPlan() && sinceWrite && sinceWrite % STALE === 0) return STALE_LIST;
	}

	function contextReminder(event: { toolName: string; input: any; content: any[]; isError?: boolean }): string | undefined {
		if (event.isError || !RAW.has(event.toolName) || !active("ctx_execute") || WHOLE.test(String(event.input?.path ?? ""))) return;
		const size = event.content.reduce((n, part) => n + (part.type === "text" ? part.text.length : 0), 0);
		if (size > LARGE && large++ % 5 === 0) return USE_CONTEXT_TOOLS;
	}

	pi.on("tool_result", (event) => {
		if (event.parentToolCallId || event.toolName === "todo_write") return;
		const said = [planReminder(), contextReminder(event)].filter(Boolean);
		if (said.length) return { content: [...event.content, { type: "text" as const, text: said.join("\n\n") }] };
	});
}
