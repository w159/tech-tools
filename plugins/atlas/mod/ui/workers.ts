// The workers of a session as every Atlas panel sees them, parsed from <root>/.atlas/.run: who is in the lead's channel,
// what each one is on, what they said. Pure: the caller reads the files (`RunFiles`).
import { shellTarget } from "./shell";

/** The files a panel reads. A missing or unreadable one is "" (a missing folder is empty); both may be cached. */
export interface RunFiles {
	text(path: string): string;
	/** The end of a file that only grows. */
	tail(path: string): string;
	names(dir: string): string[];
}
export interface LaneTool { tool: string; target: string; active: boolean }
export const TAIL_BYTES = 64 * 1024;
const TARGET_MAX = 40;
/** atlas_mux NAME_RE: also keeps a name from escaping logs/. */
export const LANE_NAME_RE = /^[A-Za-z0-9_-]{1,64}$/;

const BAD_NAME = /[^A-Za-z0-9_.-]/g;
/** Same sanitising as atlas_todo._sanitize_owner. */
export const sanitizeName = (n: string): string => n.trim().replace(BAD_NAME, "_") || "anon";
/** ATLAS_LEAD_NAME, else the mux worker name, else `lead-<first 6 of the session id>` (atlas_todo.lead_name). */
export function leadName(sessionId: string | undefined, env: Record<string, string | undefined>): string {
	const named = (env.ATLAS_LEAD_NAME || env.ATLAS_WORKER_NAME || "").trim();
	if (named) return sanitizeName(named);
	return sessionId ? `lead-${sanitizeName(sessionId).slice(0, 6)}` : "lead";
}

/**
 * `mcp__<server>__<tool>` (Claude) -> `<tool>`; omp mints `mcp__<server>_<tool>` (tool-bridge.ts mintMCPToolName), where the
 * server/tool split is ambiguous, so its last `_` word stands in (`mcp__claude_mem_mcp_search_search` -> `search`).
 */
const shortTool = (name: string) => (name.startsWith("mcp__") ? (name.includes("__", 5) ? name.replace(/^mcp__.*__/, "") : (name.split("_").at(-1) || name)) : name);

export const asRecord = (v: unknown): Record<string, unknown> => (v && typeof v === "object" ? (v as Record<string, unknown>) : {});
const firstText = (vals: unknown[]): string | undefined => vals.find((v): v is string => typeof v === "string" && v !== "");

/**
 * Basename of a path argument, else the first TARGET_MAX chars of a command (unwrapped like the pane feeds:
 * no lean-ctx wrapper, env prefixes, or board flags), pattern, or query; "" when none.
 */
function toolTarget(input: unknown): string {
	const i = asRecord(input);
	const p = firstText([i.file_path, i.path]);
	if (p) return p.replace(/\/+$/, "").split("/").pop()!;
	const cmd = firstText([i.command]);
	const text = cmd !== undefined ? shellTarget(cmd) : (firstText([i.pattern, i.query]) ?? "");
	return text.replace(/\s+/g, " ").trim().slice(0, TARGET_MAX);
}

const XD_PREFIX = "xd://";

/** JSON object in a `write` body; {} when it is not one. */
function jsonBody(content: unknown): Record<string, unknown> {
	try {
		return asRecord(JSON.parse(String(content ?? "")));
	} catch {
		return {};
	}
}

/**
 * Chip and target of ONE tool event. omp runs an MCP tool as the bash command `<tool> -j '<JSON>'` (>= 19.1) or as
 * `write xd://<tool>` with the JSON args as the body (older), so that event is <tool> with its own args as the
 * target, not `bash`/`write` of a file named after the tool.
 */
export function laneToolOf(toolName: string, input: unknown): { tool: string; target: string } {
	const i = asRecord(input);
	if (toolName === "write" && typeof i.path === "string" && i.path.startsWith(XD_PREFIX)) {
		return { tool: shortTool(i.path.slice(XD_PREFIX.length)), target: toolTarget(jsonBody(i.content)) };
	}
	const command = typeof i.command === "string" ? i.command.trimStart() : "";
	if (toolName === "bash" && command.startsWith("mcp__")) {
		// omp >= 19.1 runs an MCP tool as the bash command `<minted name> -j '<JSON args>'`
		const [name = "", ...rest] = command.split(/\s+/);
		const json = /(?:^|\s)-j\s+'([^']*)'/.exec(rest.join(" "));
		return { tool: shortTool(name), target: toolTarget(jsonBody(json?.[1])) };
	}
	return { tool: shortTool(toolName), target: toolTarget(input) };
}

type StreamBlock = { type?: string; id?: string; name?: string; input?: unknown; tool_use_id?: string };
type StreamTool = LaneTool & { id?: string };

/** Content blocks of one stream-json line; [] for a torn or non-JSON line (a tail usually starts mid-record). */
function streamBlocks(raw: string): StreamBlock[] {
	try {
		const c = JSON.parse(raw)?.message?.content;
		return Array.isArray(c) ? c.map(asRecord) : [];
	} catch {
		return [];
	}
}

/** A tool_use starts a new current tool; the tool_result answering it makes that tool inactive. */
const isToolUse = (b: StreamBlock): b is StreamBlock & { name: string } => b.type === "tool_use" && !!b.name;
const answers = (b: StreamBlock, last: StreamTool) => b.type === "tool_result" && b.tool_use_id === last.id;
function applyBlock(last: StreamTool | undefined, b: StreamBlock): StreamTool | undefined {
	if (isToolUse(b)) return { ...laneToolOf(b.name, b.input), active: true, id: b.id };
	return last && answers(b, last) ? { ...last, active: false } : last;
}

/** Last tool_use in a stream-json tail; inactive once its tool_result followed. */
function lastStreamTool(text: string): LaneTool | undefined {
	const last = text.split("\n").flatMap(streamBlocks).reduce(applyBlock, undefined);
	return last && { tool: last.tool, target: last.target, active: last.active };
}

/** Tool-call times (epoch seconds) of a <name>.tool.json. */
export const callTimes = (rec: Record<string, unknown>): number[] => (Array.isArray(rec.calls) ? rec.calls.filter((t): t is number => typeof t === "number") : []);

/** Recent tool-call times of a worker that records its own tools (omp, Pi); [] for a claude worker. */
export const laneCalls = (files: RunFiles, run: string, name: string): number[] => (LANE_NAME_RE.test(name) ? callTimes(json(files.text(`${run}/logs/${name}.tool.json`))) : []);

/**
 * The tool a worker is running (active) or ran last. An omp or Pi worker writes <name>.tool.json (omp/lanes.ts); a claude
 * team worker's pane log is stream-json (<name>.log, atlas_mux harness_argv), so its last tool_use is read from the tail.
 */
export function laneTool(files: RunFiles, run: string, name: string): LaneTool | undefined {
	if (!LANE_NAME_RE.test(name)) return undefined;
	const rec = json(files.text(`${run}/logs/${name}.tool.json`));
	if (typeof rec.tool === "string") return { tool: rec.tool, target: String(rec.target ?? ""), active: rec.active === true };
	return lastStreamTool(files.tail(`${run}/logs/${name}.log`));
}

/** One worker of this session, as the channel registry and the team record know it. Times are epoch seconds. */
export interface Member { name: string; role?: string; joined?: number; ended?: number; exit?: number; model?: string }
export interface Note { owner?: string; to?: string; text?: string; channel?: string; seq?: number; ts?: number; kind?: string }

const num = (v: unknown) => (typeof v === "number" ? v : undefined);
const json = (text: string): Record<string, unknown> => {
	try {
		return asRecord(JSON.parse(text));
	} catch {
		return {};
	}
};
const rows = (v: unknown) => (Array.isArray(v) ? v.map(asRecord) : []);

/** The channels of a lead: `<project>/<its name>` (leadName). */
const ownChannel = (name: string, lead: string) => name.split("/").pop() === lead;

/** The full name of a lead's channel once the registry has it. */
export const leadChannel = (files: RunFiles, run: string, lead: string): string | undefined => Object.keys(asRecord(json(files.text(`${run}/channels.json`)).channels)).find((name) => ownChannel(name, lead));

/** Workers of this lead: its channel's members, joined by the role and model its team records give them. */
export function sessionMembers(files: RunFiles, run: string, lead: string): Member[] {
	const out = new Map<string, Member>();
	for (const [name, chan] of Object.entries(asRecord(json(files.text(`${run}/channels.json`)).channels))) {
		if (!ownChannel(name, lead)) continue;
		for (const m of rows(asRecord(chan).members)) {
			if (typeof m.name !== "string" || m.role === "lead" || m.name.startsWith("lead-")) continue;
			out.set(m.name, { name: m.name, role: m.role === "subagent" ? undefined : (m.role as string | undefined), joined: num(m.joined), ended: num(m.ended_at), exit: num(m.exit_code) });
		}
	}
	for (const file of files.names(`${run}/teams`).filter((f) => f.endsWith(".json"))) {
		const team = json(files.text(`${run}/teams/${file}`));
		if (!ownChannel(String(team.channel ?? ""), lead)) continue;
		for (const m of rows(team.members)) {
			if (typeof m.name !== "string") continue;
			const seen = out.get(m.name);
			out.set(m.name, { ...seen, name: m.name, role: typeof m.role === "string" ? m.role : seen?.role, ...(typeof m.model === "string" ? { model: m.model } : {}) });
		}
	}
	return [...out.values()];
}

/** The last `limit` posts of a lead's channels, oldest first. */
export function sessionNotes(files: RunFiles, run: string, lead: string, limit = 24): Note[] {
	const out: Note[] = [];
	for (const file of files.names(`${run}/board`).filter((f) => f.endsWith(".jsonl")))
		for (const line of files.text(`${run}/board/${file}`).split("\n")) {
			if (!line.includes(lead)) continue;
			const note = json(line) as Note;
			if (note.channel && ownChannel(note.channel, lead)) out.push(note);
		}
	return out.sort((a, b) => (a.ts ?? 0) - (b.ts ?? 0) || (a.seq ?? 0) - (b.seq ?? 0)).slice(-limit);
}

const PHASE_WORDS: Array<[string, RegExp]> = [
	["research", /^(setup|plan|research|discover|investigate|explor)/],
	["theory", /^(design|theory)/],
	["test", /^test/],
	["implement", /^(audit|build|implement|fix|execute)/],
	["verify", /^(verify|review|validate)/],
	["done", /^(deliver|ship|release|done|wrap)/],
];
/** Rail phase for a contract name or an omp todo phase name ("Setup", "Audit", "Deliver"); unknown names give undefined. */
export function phaseFromName(name: string | undefined): string | undefined {
	const n = (name ?? "").trim().toLowerCase();
	return PHASE_WORDS.find(([, re]) => re.test(n))?.[0];
}
