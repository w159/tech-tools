/**
 * omp events in the exact shape hooks/phase_gate.py reads from Claude Code, so one gate judges both tools.
 *
 * hook-bridge.ts runs the hook and sends every other hook its usual payload; the differences below exist only for
 * phase_gate.py. No phase decision is made here.
 *
 *   failed run      omp has no failed-tool event: a failed call is a `tool_result` with isError, and a nonzero exit is
 *                   in `details.exitCode`. It becomes PostToolUseFailure with Claude Code's `Exit code N\n<output>`.
 *   long run        omp moves a bash call to the background after 60 s (at once when the user steers). Its
 *                   `tool_result` then says nothing about the outcome, which arrives later as a
 *                   `tool_execution_update` frame. The run is judged on that frame only.
 *   owner's words   before_agent_start also fires for omp's own prompts (resume after compaction, plan execution), so
 *                   approvals are read from `message_start`, which says who wrote the message.
 *   subagent        an omp subagent has its own session id; Claude Code gives it the lead's id plus agent_id.
 */
import * as fs from "node:fs";
import * as nodePath from "node:path";
import { ATLAS_AGENT_TARGETABLE } from "./atlas-agents";

export const PHASE_SCRIPT = "phase_gate.py";
/** Runs phase_gate.py on the owner's own message (Claude Code reaches it through prompt_optimizer.py). */
export const OWNER_PROMPT_COMMAND = `python3 -S "\${CLAUDE_PLUGIN_ROOT}/hooks/${PHASE_SCRIPT}"`;

type Fields = Record<string, unknown>;
const record = (value: unknown): Fields => (value !== null && typeof value === "object" && !Array.isArray(value) ? (value as Fields) : {});
const str = (value: unknown): string => (typeof value === "string" ? value : "");

/** Text of omp content: a string, or its text blocks joined by newlines. */
export function contentText(content: unknown): string {
	if (typeof content === "string") return content;
	if (!Array.isArray(content)) return "";
	return content.map(block => str(record(block).text)).filter(Boolean).join("\n");
}

/** The notice omp ends a failed bash result with; older versions carry no `details.exitCode`. */
const EXIT_NOTICE = /(?:\[exit code (\d+)\]|Command exited with code (\d+))\s*$/;

/** A failed call as Claude Code reports it: `error` opens with `Exit code N` only when the command itself exited N. */
export function failureFields(details: unknown, content: unknown): Fields {
	const text = contentText(content);
	const { exitCode, timedOut, async: job } = record(details);
	if (timedOut === true) return { error: `Command timed out\n${text}` };
	const notice = EXIT_NOTICE.exec(text);
	const code = typeof exitCode === "number" ? exitCode : notice ? Number(notice[1] ?? notice[2]) : undefined;
	if (code !== undefined) return { error: `Exit code ${code}\n${text}` };
	const interrupted = record(job).state === "cancelled" || /^\[cancelled\]|\[aborted\]\s*$/.test(text);
	return { error: text, ...(interrupted ? { is_interrupt: true } : {}) };
}

const SETTLED = new Set(["completed", "failed", "cancelled"]);
const jobState = (details: unknown): string => str(record(record(details).async).state);

/** One tool call's outcome: what a `tool_result` reports, or the last frame of a run omp moved to the background. */
export interface CallOutcome {
	toolName: string;
	toolCallId: string;
	input: unknown;
	content: unknown;
	details: unknown;
	isError: boolean;
}

/** Pairs a backgrounded call with its last frame, whichever of the two arrives first. */
export function backgroundRuns(limit = 64) {
	const running = new Map<string, CallOutcome>();
	const settled = new Map<string, Fields>();
	const keep = <T>(map: Map<string, T>, id: string, value: T) => {
		map.set(id, value);
		if (map.size > limit) map.delete(map.keys().next().value as string);
	};
	const outcome = (call: CallOutcome, frame: Fields): CallOutcome => ({ ...call, content: frame.content, details: frame.details, isError: jobState(frame.details) !== "completed" });
	return {
		/** For a `tool_result`: itself when it ended, its outcome when the job already settled, undefined while it runs. */
		result(call: CallOutcome): CallOutcome | undefined {
			const frame = settled.get(call.toolCallId);
			settled.delete(call.toolCallId);
			if (jobState(call.details) !== "running") return call;
			if (frame) return outcome(call, frame);
			keep(running, call.toolCallId, call);
			return undefined;
		},
		/** For a `tool_execution_update`: the outcome of a backgrounded call, on its last frame only. */
		update(toolCallId: string, partial: unknown): CallOutcome | undefined {
			const frame = record(partial);
			if (!SETTLED.has(jobState(frame.details))) return undefined;
			const call = running.get(toolCallId);
			if (!call) {
				keep(settled, toolCallId, frame); // the call has not returned yet
				return undefined;
			}
			running.delete(toolCallId);
			return outcome(call, frame);
		},
		clear() {
			running.clear();
			settled.clear();
		},
	};
}

/**
 * The owner's own words in a message, or undefined when omp, an extension or another agent wrote it (the test omp
 * itself uses for a user-authored task). A skill the owner invoked reads as a slash command: it opens a ledger and
 * never approves anything. A round of an Atlas loop is not the owner's either; it opens the ledger the same way, and
 * phase_gate.py takes no approval from it.
 */
export function ownerPrompt(message: unknown): string | undefined {
	const m = record(message);
	if (m.role === "user") {
		const text = contentText(m.content);
		return m.synthetic === true || (m.attribution === "agent" && !text.startsWith("Atlas loop")) ? undefined : text;
	}
	return m.role === "custom" && m.attribution === "user" ? "/skill" : undefined;
}

const leadIds = new Map<string, string>();

/** The session id of the lead that owns a subagent's session file (`<lead file without .jsonl>/<agent>.jsonl`), or "". */
export function leadSessionId(sessionFile: string): string {
	let lead = sessionFile;
	for (let up = `${nodePath.dirname(lead)}.jsonl`; lead && fs.existsSync(up); up = `${nodePath.dirname(lead)}.jsonl`) lead = up;
	if (!lead || lead === sessionFile) return "";
	const known = leadIds.get(lead);
	if (known !== undefined) return known;
	const fd = fs.openSync(lead, "r");
	try {
		const head = Buffer.alloc(65_536);
		const lines = head.toString("utf8", 0, fs.readSync(fd, head, 0, head.length, 0)).split("\n");
		const session = lines.find(line => line.startsWith("{") && /"type"\s*:\s*"session"/.test(line));
		const id = session ? str(record(JSON.parse(session)).id) : "";
		if (id) leadIds.set(lead, id);
		return id;
	} finally {
		fs.closeSync(fd);
	}
}

/** Who is calling, as Claude Code says it: a subagent carries the lead's session id plus agent_id and agent_type. */
export function callerFields(agent: unknown, sessionFile: string): Fields {
	const { kind, id, name } = record(agent);
	if (kind !== "sub") return {};
	const role = str(name);
	let lead = "";
	try {
		lead = leadSessionId(sessionFile);
	} catch {
		// unreadable session file: the subagent is judged under its own id, where no ledger exists
	}
	return { ...(lead ? { session_id: lead } : {}), agent_id: str(id) || "sub", agent_type: ATLAS_AGENT_TARGETABLE[role] ? `atlas:${role}` : role };
}

const CTX_EXECUTE = "mcp__plugin_context-mode_context-mode__ctx_execute";
/** omp's spelling of the shell MCP servers -> the names Claude Code gives them (hooks/gate_rerun.py SHELL_TOOLS). */
const SERVER_NAMES: ReadonlyArray<readonly [string, string]> = [
	["mcp__lean_ctx__", "mcp__lean-ctx__"],
	["mcp__context_mode_context_mode__", "mcp__plugin_context-mode_context-mode__"],
];
/** An omp read path may end in a line selector (`a.py:10-20`, `a.py:raw`), which is not part of the file name. */
const READ_SELECTOR = /:(?:raw|conflicts|L?\d[\d,+\-L]*)$/;

/** Tool name and input as the gate knows them, for the omp calls that differ from Claude Code's. */
export function callFields(ompTool: string, claudeName: string, toolInput: Fields): Fields {
	if (ompTool === "eval") return { tool_name: CTX_EXECUTE, tool_input: toolInput }; // a code run
	if (ompTool === "atlas_team") {
		if (toolInput.action !== "spawn") return {};
		const flag = (name: string, value: unknown) => (/^[\w-]+$/.test(str(value)) ? ` --${name} ${str(value)}` : "");
		return { tool_name: "Bash", tool_input: { command: `python3 atlas_mux.py spawn-team${flag("class", toolInput.class)}${flag("effort", toolInput.effort)}` } };
	}
	if (claudeName === "Read" && typeof toolInput.file_path === "string") return { tool_input: { ...toolInput, file_path: toolInput.file_path.replace(READ_SELECTOR, "") } };
	const server = SERVER_NAMES.find(([omp]) => claudeName.startsWith(omp));
	return server ? { tool_name: server[1] + claudeName.slice(server[0].length) } : {};
}
