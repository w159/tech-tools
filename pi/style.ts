// The Atlas output style on Pi. Claude Code applies output-styles/atlas-orchestrator.md itself and omp has omp/style.ts;
// Pi gets the same file as a section of its system prompt, with Claude's tool names replaced by the ones Pi has.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { PLUGINS } from "./claude-shape.ts";
import { todoRow } from "./rows.ts";

const ATLAS = join(PLUGINS, "atlas");
/** Written for Claude, where TodoWrite may be missing. On Pi `todo_write` (below) always exists. */
const TODO_SECTION = /## The todo list is the progress display\n[\s\S]*?(?=\n## )/;
const PI_TODO_SECTION = `## The todo list is the progress display

Keep the plan with the \`todo_write\` tool: the whole list on every call, one item per slice, made before the first
edit or dispatch in any work over three tool calls (a later edit without a list is refused). Start every item with its
phase. The owner sees the list beside the conversation; an item is ticked off only when it is completed
with \`evidence\` (the command and its result, or file:line) and no edit is waiting for a passing check. Shipping code needs \`[implement] \` and \`[verify] \` item prefixes. The list carries done and left, so do not
re-list open items in prose. An item flips to \`completed\` only when verified, not when an agent returns, and a \`done\`
header needs every item completed. Each call is mirrored to the board the gates read, so do not also run
\`atlas_todo.py set\`.
`;

const ASK_WORDS = /ask atop the reply under `DECISION NEEDED:` \(numbered options, a default\) and end the turn\./;
const PI_ASK_WORDS = "ask with the `atlas_ask` tool: every open decision in one call, the option you would take marked `recommended`, and what an option permits in its `allows`. The answer comes back in the same turn and counts as the approval, so never ask for it a second time. Only without that tool, ask atop the reply under `DECISION NEEDED:` (numbered options, a default) and end the turn.";

export function piStyle(source: string): string {
	return source
		.replace(/^---\n[\s\S]*?\n---\n/, "")
		.replace(TODO_SECTION, PI_TODO_SECTION)
		.replace(ASK_WORDS, PI_ASK_WORDS)
		.replaceAll("${CLAUDE_PLUGIN_ROOT}", ATLAS)
		.replaceAll("`TodoWrite`", "`todo_write`")
		.replaceAll("atlas_mux.py spawn-team --", "atlas_mux.py spawn-team --harness pi --")
		.replaceAll("Bash timeout 180000", "bash timeout 180")
		.replace(/native Read, Grep, Glob, Bash, Write and Edit/, "native read, grep, find, bash, write and edit")
		.trim();
}

/** Claude's TodoWrite for Pi, which has no todo tool. The PostToolUse hook (todo_capture.py) writes the board. */
function registerTodo(pi: ExtensionAPI) {
	pi.registerTool({
		...(todoRow as object),
		name: "todo_write",
		label: "Todo list",
		description:
			"Write the plan of this session: pass the WHOLE list on every call, it replaces the last one. Use it for work with several steps or agents, " +
			"start each item with its phase (`[implement] ...`), keep one item in_progress, and mark an item completed only once it is verified, with `evidence`: the command and its result, or file:line. Without it the owner sees 'not verified'.",
		parameters: {
			type: "object",
			properties: {
				todos: {
					type: "array",
					items: {
						type: "object",
						properties: { content: { type: "string" }, status: { type: "string", enum: ["pending", "in_progress", "completed"] }, evidence: { type: "string" } },
						required: ["content", "status"],
					},
				},
			},
			required: ["todos"],
		} as any,
		async execute(_id, params: any) {
			const done = params.todos.filter((todo: any) => todo.status === "completed").length;
			const bare = params.todos.filter((todo: any) => todo.status === "completed" && !todo.evidence?.trim()).length;
			const note = bare ? ` ${bare} completed without evidence, shown as not verified: pass \`evidence\` with the next call.` : "";
			return { content: [{ type: "text" as const, text: `Todo list saved: ${done} of ${params.todos.length} completed.${note}` }], details: undefined };
		},
	});
}

export function registerStyle(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER) return; // the style reaches the main conversation only, as on Claude Code
	registerTodo(pi);
	// Rendered once: the same bytes every turn keep the provider's prompt cache.
	let style: string | undefined;
	pi.on("before_agent_start", (event) => {
		if (knobOff("ATLAS_STYLE")) return;
		style ??= piStyle(readFileSync(join(ATLAS, "output-styles", "atlas-orchestrator.md"), "utf8"));
		event.systemPromptOptions.sections.atlas_style = style;
	});
}
