/**
 * Live terminal view of the lead's atlas channel while `task` subagents run.
 *
 * omp's own `irc:relay` card lives 10s and never shows lead<->child traffic (irc/bus.ts #relayToMainUi), and an
 * extension cannot observe IrcBus (ExtensionAPI has no IRC event). The board is the shared record instead: atlas
 * children post with `atlas_todo.py note`, and index.ts mirrors every delivered `write agent://` message onto it.
 * This view polls that board and paints it with ctx.ui.setWidget, which sits above the editor outside the `task`
 * progress renderer and is only cleared by a session switch (omp extension-ui-controller.ts setHookWidget/clearHookWidgets).
 *
 * Lifecycle: shown when a `task` dispatch opens the channel and polled every POLL_MS for as long as any dispatched
 * member is unfinished (`task` returns right after spawning; children run for minutes). A member is finished when its
 * TERMINAL `yield` sets ended_at in channels.json (stop-bridge.ts isTerminalYield). Polling stops after QUIET_POLLS (3)
 * polls with every member finished and no new note, or after MAX_MS (30 min) regardless; the widget then clears
 * LINGER_MS (15s) later. ATLAS_CHANNELS=off: never shown. Fails soft everywhere.
 * Rendering lives in mission-panel.ts: truecolor Mission Control panel, gates from a 10s-throttled async atlas_gates.py
 * cache; omp widget strings go through pi-tui Text, which is ANSI aware.
 */
import { closeSync, existsSync, fstatSync, mkdirSync, openSync, readFileSync, readSync, readdirSync, writeFileSync } from "node:fs";
import * as nodePath from "node:path";
import { boardRoot } from "./board-root";
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import type { PanelTodo } from "./todo-panel";
import { type GatesCache,type IdleWave, type LaneTool, type PanelModel, type PanelNote, type PanelWorker, createGatesCache, panelMotionOf, renderPanel, spawnText } from "./mission-panel";
import { Motion, reducedMotion } from "../mod/motion/motion";
import { SPINNER_MS } from "../mod/design/atlas-ui";
import { shellTarget } from "./cmd-unwrap";
import { gatesArmed } from "./scope";
import { pluginRoot } from "./plugin-path";
import { knobOff } from "./knobs";
import { stripDeep, stripEscapes } from "./strip-escapes";
import { createCoreSource } from "./core-source";
import { openGateCount } from "../mod/host/gates";
import type { CoreModel } from "../mod/data/core";
import { asksUser, ranWorkers } from "../mod/data/runstate";
import { ownTodos, planCounts, planPhase, settleDispatch, type Outcome } from "../mod/data/todos";

export const WIDGET_KEY = "atlas-channel";
const MAX_LINES = 10; // omp MAX_WIDGET_LINES: title + rail + lanes + ticker + footer, collapsed by renderPanel
const MAX_NOTES = 8;
const MAX_LINE = 110;
const POLL_MS = 1500;
const MOTION_FRAME_MS = 100; // a transition redraws at the spinner's rate, only while it is open
const SPIN_FRAME_MS = SPINNER_MS; // the working spinner steps every frame, on its own timer, only while a member is unfinished (the 1.5 s poll is for data)
const LINGER_MS = 15_000;
const MAX_MS = 30 * 60_000; // hard cap: the view never outlives this even if no member is ever marked finished
const QUIET_POLLS = 3; // polls with every member finished and no new note before the linger starts

export interface ChannelOpenInfo {
	channel: string;
	members: string[];
	cwd: string;
	sessionId?: string;
	/** atlas_team reap: every member is finished, so the view mounts straight into the idle panel. */
	reaped?: boolean;
}
export interface WidgetUi {
	setWidget(key: string, content: string[] | undefined): void;
}
interface Note {
	owner?: string;
	to?: string;
	text?: string;
	channel?: string;
	seq?: number;
	ts?: number;
	kind?: string;
}
export interface ViewDeps {
	env?: Record<string, string | undefined>;
	pollMs?: number;
	lingerMs?: number;
	maxMs?: number;
	now?: () => number;
	setInterval?: (fn: () => void, ms: number) => unknown;
	clearInterval?: (h: unknown) => void;
	setTimeout?: (fn: () => void, ms: number) => unknown;
	/** The transition frame timer (mod/motion/motion.ts), apart from the poll timer; defaults to setInterval. */
	setFrame?: (fn: () => void, ms: number) => unknown;
	clearFrame?: (h: unknown) => void;
	clearTimeout?: (h: unknown) => void;
	columns?: () => number | undefined; // terminal width; default process.stdout.columns, else 120
	/** Narrowest panel a host can show without wrapping; below it the panel is hidden. Unset: 40, never hidden. */
	minWidth?: number;
	/** Row cap, read at every paint; a host on a short terminal passes fewer than the default 10. */
	maxRows?: () => number;
	gates?: GatesCache; // default: atlas_gates.py through spawnText, armed projects only
	headerPhase?: () => string | undefined; // the lead's latest ATLAS header phase this turn (registerChannelView)
	asksUser?: () => boolean; // the lead's latest reply this turn waits on the person (data/runstate asksUser): the band reads `blocked: needs you`
}
export interface ChannelView {
	/** A `task` dispatch opened (or reused) the lead's channel. */
	open(ui: WidgetUi, info: ChannelOpenInfo): void;
	/** Session shutdown: drop timers and the widget. */
	stop(): void;
}

/** `from > to: text`, whitespace collapsed to one line and cut to `max`. */
export function formatNote(n: Note, max = MAX_LINE): string {
	const line = stripEscapes(`${n.owner ?? "?"} > ${n.to ?? "all"}: ${(n.text ?? "").replace(/\s+/g, " ")}`).trim();
	return line.length > max ? `${line.slice(0, max - 1)}…` : line;
}

// Mirror of SPIN in mod/design/theme.ts (module-private there); channel-view.test.ts asserts equality via spin(). One set for every phase: the circle quarters.
const SPIN = ["◐", "◓", "◑", "◒"];

export function spinFrame(n: number, _phase?: string): string {
	const f = Number.isFinite(n) ? Math.floor(n) : 0; // a non-finite counter falls back to the first frame
	return SPIN[((f % SPIN.length) + SPIN.length) % SPIN.length]!;
}

export interface LiveWorker {
	name: string;
	joined?: number;
	role?: string;
}

/** Members of `channel` still running: no ended_at, no exit_code, not the lead. */
export function liveWorkers(root: string, channel: string): LiveWorker[] {
	return (channelMembers(root, channel) ?? [])
		.filter(m => m.ended_at === undefined && m.exit_code === undefined)
		.map(m => ({ name: String(m.name), joined: m.joined, role: m.role }));
}

/** Panel width for a terminal of `columns` (pi-tui Text pads one cell each side); 120 when unknown. */
function panelWidth(columns: number | undefined, floor = 40): number {
	return Math.max(floor, (columns ?? 122) - 2);
}

type RegMember = { name?: string; role?: string; joined?: number; ended_at?: unknown; exit_code?: unknown };

/** channels.json `channels` map; {} when the registry is missing or unreadable. */
type RegChannels = Record<string, { members?: RegMember[] } | undefined>;
function registryChannels(root: string): RegChannels {
	try {
		return asRecord(asRecord(JSON.parse(readFileSync(nodePath.join(root, ".atlas", ".run", "channels.json"), "utf8"))).channels) as RegChannels;
	} catch {
		return {};
	}
}

const workerRows = (members: RegMember[] = []) => members.filter(m => m.name && m.role !== "lead");

/** Worker rows of `channel` in channels.json (the lead excluded); undefined when the channel is not listed. */
function channelMembers(root: string, channel: string): RegMember[] | undefined {
	const chan = registryChannels(root)[channel];
	return chan && workerRows(chan.members);
}

const num = (v: unknown) => (typeof v === "number" ? v : undefined);

/** The wave so far from registry rows: workers that ran, first join to last finish (now while running), non-zero exits.
 * Same count rule as the band's `last run` (mod/data/runstate.ts ranWorkers): the burst's names plus every dispatch row's
 * owner, since a finished worker drops out of the registry. */
function waveOf(rows: RegMember[], nowSecs: number, owners: readonly string[] = []): IdleWave {
	const joined = rows.map(m => num(m.joined)).filter((t): t is number => t !== undefined);
	const ends = rows.map(m => num(m.ended_at) ?? nowSecs);
	const secs = joined.length ? Math.max(0, Math.round(Math.max(...ends) - Math.min(...joined))) : undefined;
	return { workers: ranWorkers(rows.flatMap(m => (typeof m.name === "string" ? [m.name] : [])), owners).length, secs, failed: rows.filter(m => (num(m.exit_code) ?? 0) !== 0).length };
}

const maxSeq = (notes: Note[]) => notes.reduce((m, n) => Math.max(m, n.seq ?? 0), 0);

/** Lane rows: the registry's running members, then the dispatched members it does not list yet (queued: the one state rule, mod/data/live.ts). */
function panelWorkers(root: string, live: LiveWorker[], pending: string[], nowMs: number, roles: Record<string, string>): PanelWorker[] {
	const listed = new Set(live.map(w => w.name));
	const src: Array<LiveWorker & { queued?: boolean }> = [...live, ...pending.filter(name => !listed.has(name)).map(name => ({ name, queued: true }))];
	return src.map(w => ({
		name: w.name,
		role: roles[w.name] ?? (w.role === "subagent" ? undefined : w.role), // channels.json says only "subagent"
		secs: w.joined ? Math.max(0, Math.floor(nowMs / 1000 - w.joined)) : 0,
		tool: laneTool(root, w.name),
		spark: sparkBuckets(laneCalls(root, w.name), nowMs / 1000),
		...(w.queued ? { state: "queued" as const } : {}),
	}));
}

const SPARK_BUCKETS = 12;
const SPARK_SPAN_S = 120;
const MAX_CALLS = 64;

/** Tool-call counts per SPARK_SPAN_S/SPARK_BUCKETS-second bucket over the last SPARK_SPAN_S, oldest first. */
export function sparkBuckets(calls: number[], nowSecs: number): number[] {
	const out = Array(SPARK_BUCKETS).fill(0) as number[];
	const step = SPARK_SPAN_S / SPARK_BUCKETS;
	for (const ts of calls) {
		const back = Math.floor((nowSecs - ts) / step);
		if (back >= 0 && back < SPARK_BUCKETS) out[SPARK_BUCKETS - 1 - back]++;
	}
	return out;
}

/** `<class>/<effort>` and member roles from the live team record (.atlas/.run/teams/<id>.json) of `channel`. */
function teamInfo(root: string, channel: string): { team?: string; roles: Record<string, string> } {
	const rec = teamRecords(root).find(r => r.channel === channel);
	if (!rec) return { roles: {} }; // task subs have no team record: no class/effort, roles from names
	return { team: rec.class && rec.effort ? `${rec.class}/${rec.effort}` : undefined, roles: memberRoles(rec.members) };
}

/** Live team records; a torn record reads as {} and an absent teams dir as []. */
function teamRecords(root: string): Record<string, unknown>[] {
	const dir = nodePath.join(root, ".atlas", ".run", "teams");
	try {
		return readdirSync(dir)
			.filter(f => f.endsWith(".json"))
			.map(f => readRecord(nodePath.join(dir, f)));
	} catch {
		return [];
	}
}

function memberRoles(members: unknown): Record<string, string> {
	const rows = (Array.isArray(members) ? members : []).map(asRecord);
	return Object.fromEntries(rows.filter(m => typeof m.name === "string" && typeof m.role === "string").map(m => [m.name, m.role])) as Record<string, string>;
}

/** A board note as a ticker entry: one line, cut to 100 code points. */
function panelNote(n: Note): PanelNote {
	const text = (n.text ?? "").replace(/\s+/g, " ").trim();
	return { from: n.owner ?? "?", to: n.to ?? "all", text: [...text].length > 100 ? `${[...text].slice(0, 99).join("")}…` : text, ts: n.ts, kind: n.kind };
}

// ---- per-lane current tool -------------------------------------------------------------------------------------------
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

const asRecord = (v: unknown): Record<string, unknown> => (v && typeof v === "object" ? (v as Record<string, unknown>) : {});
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
function laneToolOf(toolName: string, input: unknown): { tool: string; target: string } {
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
function readRecord(file: string): Record<string, unknown> {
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

/**
 * This session's todo progress, scoped like the Claude mod (mod/data/todos.ts): other sessions' rows and advisor notes
 * never count. `phase` is the in_progress item's contract phase only (mod currentPhase); absent, the header decides.
 */
export type BoardRow = { status?: string; phase?: string; archived?: boolean; origin?: string; session_id?: string; content?: string; owner?: string; evidence?: string; claimed_at?: number | null; completed_at?: number | null };
export function sessionTodos(root: string, sessionId?: string): BoardRow[] {
	let items: BoardRow[] = [];
	try {
		items = JSON.parse(readFileSync(nodePath.join(root, ".atlas", ".run", "todos.json"), "utf8")).items ?? [];
	} catch {
		// no board yet: zeroes
	}
	// one basis with the mod: ownTodos (mod/data/todos.ts) keeps rows without a session_id as the session's own,
	// leaves open carried rows and other sessions' rows out, and keeps a carried row completed this session
	return ownTodos(items.filter(i => !i.archived && i.origin !== "advisor"), sessionId || undefined);
}

export function todoSummary(root: string, sessionId?: string): { done: number; total: number; phase?: string } {
	const items = sessionTodos(root, sessionId);
	// the mod's shared count basis (planCounts) and phase (planPhase): a finished plan reads `done`, never the research default
	return { ...planCounts(items as { status: string }[], sessionId), phase: planPhase(items as { status?: string; phase?: string }[], sessionId) };
}

/** The same session slice as rows for the board panel. A dispatch row whose worker has ended reads done (S1), like the mod's
 * snapshot does through settleDispatch; claimed_at and completed_at carry the `ran m:ss` and elapsed details. */
export const todoItems = (root: string, sessionId?: string, ended: Iterable<string> = []): PanelTodo[] => {
	const gone: Record<string, Outcome> = {};
	for (const n of ended) gone[n] = "done";
	return settleDispatch(sessionTodos(root, sessionId).map(i => ({ ...i, status: i.status ?? "pending", owner: i.owner ?? undefined })), gone).map(i => ({
		content: i.content ?? "", status: i.status, owner: i.owner, evidence: i.evidence ?? undefined, phase: i.phase ?? undefined, origin: i.origin,
		claimed_at: i.claimed_at ?? null, completed_at: i.completed_at ?? null,
	}));
};

/** mod/data/todos.ts currentPhase order (critique 15 B1): this turn's header phase (the chip the transcript draws), else the active todo's phase, else research. */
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
export const railPhase = (todo: string | undefined, header: string | undefined): string => header ?? phaseFromName(todo) ?? todo ?? "research";

export { boardRoot }; // the walk lives in board-root.ts; kept exported here for existing importers

/** Last `limit` notes of `channel`, oldest first, from every <root>/.atlas/.run/board/*.jsonl; [] when unreadable. */
export function readChannelNotes(root: string, channel: string, limit = MAX_NOTES): Note[] {
	const dir = nodePath.join(root, ".atlas", ".run", "board");
	const out: Note[] = [];
	try {
		for (const f of readdirSync(dir)) {
			if (!f.endsWith(".jsonl")) continue;
			for (const raw of readFileSync(nodePath.join(dir, f), "utf8").split("\n")) {
				try {
					const rec = JSON.parse(raw) as Note;
					if (rec && rec.channel === channel) out.push(rec);
				} catch {
					// blank or torn line: skip it, keep the rest
				}
			}
		}
	} catch {
		return [];
	}
	// ponytail: full rescan each poll; tail the files if boards ever grow past a few MB
	return out.sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0) || (a.ts ?? 0) - (b.ts ?? 0)).slice(-limit);
}

/** Members of `channel` that carry `ended_at` in .atlas/.run/channels.json (atlas_todo.mark_finished). */
export function finishedMembers(root: string, channel: string): Set<string> {
	try {
		const reg = JSON.parse(readFileSync(nodePath.join(root, ".atlas", ".run", "channels.json"), "utf8"));
		const members: Array<{ name?: string; ended_at?: unknown }> = reg?.channels?.[channel]?.members ?? [];
		return new Set(members.filter(m => m.ended_at !== undefined && m.name).map(m => String(m.name)));
	} catch {
		return new Set();
	}
}

/** Whether channels.json lists `channel`; undefined when the registry is missing or unreadable (not proof of a reap). */
function channelListed(root: string, channel: string): boolean | undefined {
	try {
		return !!JSON.parse(readFileSync(nodePath.join(root, ".atlas", ".run", "channels.json"), "utf8"))?.channels?.[channel];
	} catch {
		return undefined;
	}
}

export function createChannelView(deps: ViewDeps = {}): ChannelView {
	const env = deps.env ?? process.env;
	const pollMs = deps.pollMs ?? POLL_MS;
	const lingerMs = deps.lingerMs ?? LINGER_MS;
	const maxMs = deps.maxMs ?? MAX_MS;
	const now = deps.now ?? Date.now;
	const setIv =
		deps.setInterval ??
		((fn, ms) => {
			const t = setInterval(fn, ms);
			t.unref?.();
			return t;
		});
	const clearIv = deps.clearInterval ?? ((h: unknown) => clearInterval(h as ReturnType<typeof setInterval>));
	const setFrame = deps.setFrame ?? setIv;
	const clearFrame = deps.clearFrame ?? clearIv;
	const setTo =
		deps.setTimeout ??
		((fn, ms) => {
			const t = setTimeout(fn, ms);
			t.unref?.();
			return t;
		});
	const clearTo = deps.clearTimeout ?? ((h: unknown) => clearTimeout(h as ReturnType<typeof setInterval>));

	const gates = deps.gates ?? createGatesCache(spawnText, now, nodePath.join(pluginRoot(), "scripts", "atlas_gates.py"));
	const coreSource = createCoreSource();
	/** Fails soft: a bad scratch file never blocks the panel. */
	const coreOf = (i: ChannelOpenInfo & { root: string }): CoreModel | null => {
		try {
			return coreSource.build(i.root, { sessionId: i.sessionId, openGates: openGateCount(gates.read() ?? []), ...(startedAt > 0 ? { since: startedAt } : {}) }); // startedAt: the panel clock start, so old refuted rows stay out
		} catch {
			return null;
		}
	};
	let ui: WidgetUi | undefined;
	let info: (ChannelOpenInfo & { root: string }) | undefined;
	let poll: unknown;
	let linger: unknown;
	let openedAt = 0;
	let startedAt = 0; // first open of this channel: the title clock survives the re-mount before each team wait
	let lastSeq = -1;
	let quiet = 0;
	let painted = "";
	let tickN = 0;
	const motion = new Motion(!reducedMotion(env));
	let anim: unknown; // the frame timer: runs only while a transition is open
	let spinIv: unknown; // the spinner timer: runs only while a dispatched member is unfinished

	// Sticky: a member once finished stays finished, and a channel that vanishes after it was seen (atlas_team reap
	// drops it from channels.json) finishes everyone. Without this the pending fallback repaints every reaped lane.
	let ended = new Set<string>();
	let seenChannel = false;
	// Outlives clear(): reap closes the channel (registry rows gone) and often lands after the linger already cleared.
	// fallow-ignore-next-line code-duplication -- the stop* closures share their let-bound timer handles with each view's own paint loop; a shared helper would move that state out of the views
	let wave: (IdleWave & { channel: string }) | undefined;

	const stopAnim = () => {
		if (anim !== undefined) clearFrame(anim);
		anim = undefined;
	};
	const stopSpin = () => {
		if (spinIv !== undefined) clearFrame(spinIv);
		spinIv = undefined;
	};
	const stopPoll = () => {
		if (poll !== undefined) clearIv(poll);
		poll = undefined;
		stopAnim();
		stopSpin();
	};
	const goneMembers = (i: ChannelOpenInfo & { root: string }): Iterable<string> => {
		const listed = channelListed(i.root, i.channel);
		if (listed) seenChannel = true;
		return listed === false && seenChannel ? i.members : finishedMembers(i.root, i.channel);
	};
	const finished = () => {
		if (info) for (const m of goneMembers(info)) ended.add(m);
		return ended;
	};

	const columns = () => deps.columns?.() ?? process.stdout.columns;
	const refreshGates = (i: ChannelOpenInfo & { root: string }) => {
		if (deps.gates || gatesArmed(i.cwd, env)) gates.refresh(i.sessionId ?? "-", i.root);
	};
	const header = deps.headerPhase ?? (() => undefined);
	const asks = deps.asksUser ?? (() => false);
	const trackWave = (i: ChannelOpenInfo & { root: string }) => {
		const rows = channelMembers(i.root, i.channel) ?? [];
		if (rows.length) wave = { channel: i.channel, ...waveOf(rows, now() / 1000, dispatchOwners(i)) };
	};
	/** Owners of this session's dispatch rows: the band's other input to `last run` (band.tsx lastRun). */
	const dispatchOwners = (i: ChannelOpenInfo & { root: string }): string[] =>
		sessionTodos(i.root, i.sessionId).flatMap(t => (t.origin === "dispatch" && typeof t.owner === "string" && t.owner ? [t.owner] : []));
	const lastWave = (i: ChannelOpenInfo & { root: string }): IdleWave => (wave?.channel === i.channel ? wave : { workers: ranWorkers(i.members, dispatchOwners(i)).length, failed: 0 });
	/** Track the wave from the registry; once no lane is left, the idle panel shows it (or just the roster size). */
	const idleWave = (i: ChannelOpenInfo & { root: string }, lanes: number): IdleWave | undefined => {
		trackWave(i);
		return lanes ? undefined : lastWave(i);
	};
	/** The disk-backed half of a frame: read on the poll (pollMs), reused by the 100 ms paints in between. */
	interface Snapshot {
		notes: Note[];
		fin: Set<string>;
		pending: string[];
		todos: ReturnType<typeof todoSummary>;
		team: ReturnType<typeof teamInfo>;
		workers: PanelWorker[];
		todoRows: PanelTodo[];
		core: CoreModel | null;
		idle: IdleWave | undefined;
	}
	let snap: Snapshot | undefined;
	let snapAt = 0;
	const readSnapshot = (i: ChannelOpenInfo & { root: string }): Snapshot => {
		const fin = finished();
		const pending = i.members.filter(m => !fin.has(m));
		const team = teamInfo(i.root, i.channel);
		// lane rows read each lane's tool file: part of the poll, not of the 100 ms paint
		const workers = panelWorkers(i.root, liveWorkers(i.root, i.channel), pending, now(), team.roles);
		return {
			notes: readChannelNotes(i.root, i.channel),
			fin,
			pending,
			todos: todoSummary(i.root, i.sessionId),
			team,
			workers,
			todoRows: todoItems(i.root, i.sessionId, fin),
			core: coreOf(i),
			idle: idleWave(i, workers.length),
		};
	};
	/** Paint the widget when its lines changed; returns the highest note seq seen. `fresh` re-reads the data (the poll);
	 * a frame paint reuses the last snapshot unless it is older than pollMs. */
	const paint = (fresh = false): number => {
		if (!ui || !info) return lastSeq;
		if (fresh || !snap || now() - snapAt >= pollMs) {
			snap = readSnapshot(info);
			snapAt = now();
		}
		const { notes, pending, todos, team, workers, todoRows, core } = snap;
		const phase = railPhase(todos.phase, header());
		refreshGates(info);
		const frameAt = now(); // the spinner clock: one frame per SPINNER_MS of the (injectable) clock
		const frame = Math.floor(frameAt / SPINNER_MS);
		const model = stripDeep<PanelModel>({
			width: panelWidth(columns(), deps.minWidth),
			maxLines: deps.maxRows?.() ?? MAX_LINES,
			phase,
			...(asks() ? { blocked: true } : {}), // critique 18 A4: the lead asked the person; the Claude band says the same (mod/register.ts)
			spin: spinFrame(frame, phase),
			laneSpin: spinFrame(frame),
			tick: frame,
			spinMs: frameAt,
			done: todos.done,
			total: todos.total,
			workers,
			notes: notes.map(panelNote),
			gates: gates.read(),
			channel: info.channel,
			team: team.team,
			elapsedSecs: Math.max(0, Math.floor((now() - startedAt) / 1000)),
			idle: workers.length ? undefined : snap.idle,
			todos: todoRows,
			nowSecs: Math.floor(now() / 1000),
			core,
		});
		// Motion: observe what the panel is about to draw, draw it mid-transition, and run the frame timer only while one is open.
		const at = now();
		const seen = panelMotionOf(model);
		motion.observe("board", seen.board, at);
		motion.observe("band", seen.band, at);
		const hidden = deps.minWidth !== undefined && (columns() ?? 122) - 2 < deps.minWidth;
		const lines = hidden ? [] : renderPanel({ ...model, motion: motion.ctx(at) });
		if (motion.animating(at)) anim ??= setFrame(() => { try { paint(); } catch { /* fail soft */ } }, MOTION_FRAME_MS);
		else stopAnim();
		// Working = a dispatched member is unfinished: the spinner steps on its own timer, and the timer is gone on the paint it is not.
		if (pending.length > 0) spinIv ??= setFrame(() => { try { paint(); } catch { /* fail soft */ } }, SPIN_FRAME_MS);
		else stopSpin();
		const key = lines.join("\n");
		if (key !== painted) ui.setWidget(WIDGET_KEY, lines);
		painted = key;
		return maxSeq(notes);
	};
	const clear = () => {
		stopPoll();
		if (linger !== undefined) clearTo(linger);
		linger = undefined;
		try {
			ui?.setWidget(WIDGET_KEY, undefined);
		} catch {
			// UI gone
		}
		ui = info = snap = undefined;
		painted = "";
	};
	const finish = () => {
		stopPoll();
		linger = setTo(clear, lingerMs);
	};
	// `task` returns as soon as the children are spawned and they run for minutes, so the tool call ending says
	// nothing: the view lives while any dispatched member is unfinished (channels.json ended_at, set by the sub's
	// `yield`, stop-bridge.ts) and stops after QUIET_POLLS polls with everyone finished and no new note, or at MAX_MS.
	const tick = () => {
		try {
			tickN++;
			const seq = paint(true);
			const done = finished();
			const allDone = !!info && info.members.every(m => done.has(m));
			quiet = allDone && seq === lastSeq ? quiet + 1 : 0;
			lastSeq = seq;
			if (quiet >= QUIET_POLLS || now() - openedAt >= maxMs) finish();
		} catch {
			// fail soft: a bad board never breaks the session
		}
	};

	return {
		open(u, i) {
			try {
				if (knobOff("ATLAS_CHANNELS", env) || !i.channel) return;
				if (linger !== undefined) clearTo(linger);
				linger = undefined;
				const same = info?.channel === i.channel;
				const members = same && info ? [...new Set([...info.members, ...i.members])] : i.members;
				if (!same) {
					ended = new Set();
					seenChannel = false;
					startedAt = now();
				}
				if (i.reaped) for (const m of members) ended.add(m);
				ui = u;
				info = { ...i, members, root: boardRoot(i.cwd, env) };
				openedAt = now();
				quiet = 0;
				lastSeq = paint(true);
				if (poll === undefined) poll = setIv(tick, pollMs);
			} catch {
				// fail soft
			}
		},
		stop: clear,
	};
}

const RAIL_PHASES = new Set(["research", "theory", "test", "implement", "verify", "done"]);
let headerRe: RegExp | null | undefined;

/** contracts/operating-contract.json headerFirstLinePattern (group 1 is the phase); null when unreadable. */
function headerPattern(): RegExp | null {
	if (headerRe === undefined) {
		try {
			headerRe = new RegExp(JSON.parse(readFileSync(nodePath.join(pluginRoot(), "contracts", "operating-contract.json"), "utf8")).headerFirstLinePattern);
		} catch {
			headerRe = null; // no contract: the rail falls back to todos, then research
		}
	}
	return headerRe;
}

/** First text block of an assistant message; "" for anything else. */
function assistantText(message: unknown): string {
	const m = asRecord(message);
	const blocks = m.role === "assistant" && Array.isArray(m.content) ? m.content.map(asRecord) : [];
	return firstText(blocks.filter(b => b.type === "text").map(b => b.text)) ?? "";
}

const firstLineOf = (s: string) => s.trimStart().split("\n", 1)[0] ?? "";
const railPhaseName = (p: string | undefined) => (p && RAIL_PHASES.has(p) ? p : undefined);

/** Rail phase an assistant message's ATLAS header pins (mod/register.ts headerPhaseOf); undefined when none. */
function headerPhaseOf(message: unknown): string | undefined {
	return railPhaseName(headerPattern()?.exec(firstLineOf(assistantText(message)))?.[1]);
}

type PhaseCtx = { agent?: { kind?: string } };
const isSub = (ctx: PhaseCtx | undefined) => ctx?.agent?.kind === "sub";

export function registerChannelView(pi: Pick<ExtensionAPI, "on">, deps: ViewDeps = {}): ChannelView {
	// The lead's latest header phase this turn; a new prompt (before_agent_start) starts a turn without one.
	let turnPhase: string | undefined;
	let turnAsks = false;
	const view = createChannelView({ headerPhase: () => turnPhase, asksUser: () => turnAsks, ...deps });
	pi.on("session_shutdown", () => {
		view.stop();
		return undefined;
	});
	pi.on("before_agent_start", ((_e: unknown, ctx: PhaseCtx) => {
		if (!isSub(ctx)) { turnPhase = undefined; turnAsks = false; }
		return undefined;
	}) as never);
	pi.on("message_end", ((e: { message?: unknown }, ctx: PhaseCtx) => {
		const phase = isSub(ctx) ? undefined : headerPhaseOf(e?.message);
		if (phase) turnPhase = phase;
		const said = isSub(ctx) ? "" : assistantText(e?.message);
		if (said.trim()) turnAsks = asksUser(said); // a tool-call-only message says nothing: the ask stands until the lead's next words
		return undefined;
	}) as never);
	return view;
}
