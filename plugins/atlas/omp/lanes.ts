/**
 * What each worker of a session is doing, read from <root>/.atlas/.run, and the recorder that writes it. Pi and omp
 * read it for their panels (live.ts); every omp and Pi worker writes it (registerLaneToolRecorder).
 */
import { closeSync, existsSync, fstatSync, mkdirSync, openSync, readFileSync, readSync, writeFileSync } from "node:fs";
import * as nodePath from "node:path";
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { boardRoot } from "./board-root";
import { shellTarget } from "./cmd-unwrap";
import { knobOff } from "./knobs";

export interface LaneTool { tool: string; target: string; active: boolean }
const MAX_CALLS = 64;

// Two sources, one file layout under <root>/.atlas/.run/logs: a claude team worker's pane log is stream-json
// (<name>.log, atlas_mux harness_argv), so its last tool_use is read from the tail; an omp team worker (`omp -p` prints
// plain text) and an omp `task` sub both load this extension, so registerLaneToolRecorder writes <name>.tool.json.

const LOG_TAIL_BYTES = 64 * 1024;
const TARGET_MAX = 40;
const LANE_NAME_RE = /^[A-Za-z0-9_-]{1,64}$/; // atlas_mux NAME_RE: also keeps a name from escaping logs/

const logsDir = (root: string) => nodePath.join(root, ".atlas", ".run", "logs");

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
	if (p) return nodePath.basename(p);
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
		const [name, ...rest] = command.split(/\s+/);
		const json = /(?:^|\s)-j\s+'([^']*)'/.exec(rest.join(" "));
		return { tool: shortTool(name), target: toolTarget(jsonBody(json?.[1])) };
	}
	return { tool: shortTool(toolName), target: toolTarget(input) };
}

function readTail(file: string, bytes: number): string {
	const fd = openSync(file, "r");
	try {
		const size = fstatSync(fd).size;
		const len = Math.min(size, bytes);
		const buf = Buffer.alloc(len);
		readSync(fd, buf, 0, len, size - len);
		return buf.toString("utf8");
	} finally {
		closeSync(fd);
	}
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

/** <name>.tool.json written by registerLaneToolRecorder; {} when absent or malformed. */
export function readRecord(file: string): Record<string, unknown> {
	try {
		return asRecord(JSON.parse(readFileSync(file, "utf8")));
	} catch {
		return {}; // no recorder file: a claude worker
	}
}
const recordFile = (root: string, name: string) => nodePath.join(logsDir(root), `${name}.tool.json`);
const callTimes = (rec: Record<string, unknown>) => (Array.isArray(rec.calls) ? rec.calls.filter((t): t is number => typeof t === "number") : []);

function recordedTool(root: string, name: string): LaneTool | undefined {
	const rec = readRecord(recordFile(root, name));
	return typeof rec.tool === "string" ? { tool: rec.tool, target: String(rec.target ?? ""), active: rec.active === true } : undefined;
}

/** Recent tool-call times (epoch seconds) of a lane that records its own tools; [] for a claude worker. */
export function laneCalls(root: string, name: string): number[] {
	return LANE_NAME_RE.test(name) ? callTimes(readRecord(recordFile(root, name))) : [];
}

function loggedTool(root: string, name: string): LaneTool | undefined {
	try {
		return lastStreamTool(readTail(nodePath.join(logsDir(root), `${name}.log`), LOG_TAIL_BYTES));
	} catch {
		return undefined; // no log yet
	}
}

/** The tool a lane is running (active) or ran last (inactive): <name>.tool.json first, else the stream-json log tail. */
export function laneTool(root: string, name: string): LaneTool | undefined {
	if (!LANE_NAME_RE.test(name)) return undefined;
	return recordedTool(root, name) ?? loggedTool(root, name);
}

type RecorderCtx = { cwd?: string; agent?: { kind?: string; id?: string; name?: string } };
type ToolEvent = { toolName?: string; input?: unknown };

const isLaneSub = (agent: RecorderCtx["agent"]) => agent?.kind === "sub" && agent.name !== "advisor";
/** A task sub's lane name: its omp id minus the `-<n>` suffix; none for the lead or the advisor. */
const subName = (agent: RecorderCtx["agent"]) => (isLaneSub(agent) ? String(agent?.id ?? "").replace(/-\d+$/, "") : undefined);
const workerName = (env: Record<string, string | undefined>) => (env.ATLAS_WORKER_NAME ?? "").trim();

/** Lane name of this session: the team worker's ATLAS_WORKER_NAME, else a task sub's name; only a safe file name. */
function recorderName(ctx: RecorderCtx, env: Record<string, string | undefined>): string | undefined {
	const name = workerName(env) || subName(ctx.agent);
	return name && LANE_NAME_RE.test(name) ? name : undefined;
}

/** <root>/.atlas/.run/logs for a session that has a lane and an armed (.atlas) tree; undefined otherwise. */
function recorderDir(ctx: RecorderCtx, env: Record<string, string | undefined>): string | undefined {
	if (knobOff("ATLAS_CHANNELS", env) || !ctx.cwd) return undefined;
	const root = boardRoot(ctx.cwd, env);
	return existsSync(nodePath.join(root, ".atlas")) ? logsDir(root) : undefined;
}

/** Workers and subs write their current tool for the lead's lanes; the lead and unarmed trees write nothing. */
export function registerLaneToolRecorder(pi: Pick<ExtensionAPI, "on">, env: Record<string, string | undefined> = process.env): void {
	const record = (active: boolean) => (event: ToolEvent, ctx: RecorderCtx) => {
		try {
			const name = recorderName(ctx, env);
			const dir = name && event.toolName ? recorderDir(ctx, env) : undefined;
			if (!dir) return undefined;
			mkdirSync(dir, { recursive: true });
			const file = nodePath.join(dir, `${name}.tool.json`);
			const ts = Date.now() / 1000;
			const calls = [...callTimes(readRecord(file)), ...(active ? [ts] : [])].slice(-MAX_CALLS); // tool-call history
			writeFileSync(file, JSON.stringify({ ...laneToolOf(String(event.toolName), event.input), active, ts, calls }));
		} catch {
			// fail soft: a lane without a tool still renders "working"
		}
		return undefined;
	};
	pi.on("tool_call", record(true) as never);
	pi.on("tool_result", record(false) as never);
}

/** One worker of this session, as the channel registry and the team record know it. Times are epoch seconds. */
export interface Member { name: string; role?: string; joined?: number; ended?: number; exit?: number; model?: string }
export interface Note { owner?: string; to?: string; text?: string; channel?: string; seq?: number; ts?: number; kind?: string }

/** The run folder as the panels read it; `text` returns "" for a missing file and may cache. */
export interface RunFiles { text(path: string): string; names(dir: string): string[] }

const num = (v: unknown) => (typeof v === "number" ? v : undefined);
const json = (text: string): Record<string, unknown> => {
	try {
		return asRecord(JSON.parse(text));
	} catch {
		return {};
	}
};
const rows = (v: unknown) => (Array.isArray(v) ? v.map(asRecord) : []);

/** The channels of a session: `<project>/lead-<first six of its id>`. */
const ownChannel = (name: string, session: string) => name.split("/").pop() === `lead-${session.slice(0, 6)}`;

/** Workers of this session: its channel's members, joined by the role and model its team records give them. */
export function sessionMembers(files: RunFiles, run: string, session: string): Member[] {
	const out = new Map<string, Member>();
	for (const [name, chan] of Object.entries(asRecord(json(files.text(`${run}/channels.json`)).channels))) {
		if (!ownChannel(name, session)) continue;
		for (const m of rows(asRecord(chan).members)) {
			if (typeof m.name !== "string" || m.role === "lead" || m.name.startsWith("lead-")) continue;
			out.set(m.name, { name: m.name, role: m.role === "subagent" ? undefined : (m.role as string | undefined), joined: num(m.joined), ended: num(m.ended_at), exit: num(m.exit_code) });
		}
	}
	for (const file of files.names(`${run}/teams`).filter((f) => f.endsWith(".json"))) {
		const team = json(files.text(`${run}/teams/${file}`));
		if (!ownChannel(String(team.channel ?? ""), session)) continue;
		for (const m of rows(team.members)) {
			if (typeof m.name !== "string") continue;
			const seen = out.get(m.name);
			out.set(m.name, { ...seen, name: m.name, role: typeof m.role === "string" ? m.role : seen?.role, ...(typeof m.model === "string" ? { model: m.model } : {}) });
		}
	}
	return [...out.values()];
}

/** The last `limit` posts of a session's channels, oldest first. */
export function sessionNotes(files: RunFiles, run: string, session: string, limit = 24): Note[] {
	const out: Note[] = [];
	for (const file of files.names(`${run}/board`).filter((f) => f.endsWith(".jsonl")))
		for (const line of files.text(`${run}/board/${file}`).split("\n")) {
			if (!line.includes("lead-")) continue;
			const note = json(line) as Note;
			if (note.channel && ownChannel(note.channel, session)) out.push(note);
		}
	return out.sort((a, b) => (a.ts ?? 0) - (b.ts ?? 0) || (a.seq ?? 0) - (b.seq ?? 0)).slice(-limit);
}
