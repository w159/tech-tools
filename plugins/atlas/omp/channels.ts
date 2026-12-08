/**
 * IRC channel model for omp `task` dispatches. omp gives a subagent no env of its own, so identity travels in the
 * dispatch spec: the first `task` call of a lead opens its subchannel `<main>/<lead>` (scripts/atlas_todo.py
 * `channel-open`), registers every item as a member with parent=lead, and appends the CHANNEL block (channel, siblings,
 * the exact `atlas_todo.py note --channel ... --owner <name>` command, the inbox command) to that item's `task`.
 * The note-draining PostToolUse hook (hooks/worker_inbox.py) keys on the omp agent id the hook bridge sends as
 * `agent_name`; where an omp release does not expose it the subagent still drains by running the inbox command.
 * Claude Code does the same in hooks/dispatch_tripwire.py. Fail open: a dispatch is never blocked by the board.
 */
import * as fs from "node:fs";
import * as os from "node:os";
import * as nodePath from "node:path";

import { taskItems, recordFault } from "./fault-log";
import { pluginScript } from "./plugin-path";
import { runCaptureSync } from "./proc";
import { knobOff } from "./knobs";

/** Resolved at call time so an `omp plugin upgrade atlas` mid-session is picked up (plugin-path). */
export const todoScript = (): string => pluginScript("atlas_todo.py");
const BAD_NAME = /[^A-Za-z0-9_.-]/g;

/** Same sanitising as atlas_todo._sanitize_owner. */
export const sanitizeName = (n: string): string => n.trim().replace(BAD_NAME, "_") || "anon";

/** ATLAS_LEAD_NAME, else the mux worker name, else `lead-<first 6 of the session id>` (atlas_todo.lead_name). */
export function leadName(sessionId: string | undefined, env: Record<string, string | undefined> = process.env): string {
	const named = (env.ATLAS_LEAD_NAME || env.ATLAS_WORKER_NAME || "").trim();
	if (named) return sanitizeName(named);
	const sid = sanitizeName(sessionId ?? "").slice(0, 6);
	return sessionId ? `lead-${sid}` : "lead";
}

export type ChannelRunner = (argv: string[], cwd: string) => string | undefined;

/** Why the last default run failed (exit code or timeout, plus stderr head); parseOpen folds it into the fault. */
let lastFailure = "";

/** Runs argv with stderr captured to a temp file, so a failure reports its cause instead of "no output". */
export const defaultRun: ChannelRunner = (argv, cwd) => {
	const dir = fs.mkdtempSync(nodePath.join(os.tmpdir(), "atlas-chan-"));
	const errFile = nodePath.join(dir, "err");
	try {
		const { code, stdout } = runCaptureSync(["sh", "-c", '"$@" 2>"$ATLAS_CHANNEL_STDERR"', "sh", ...argv], {
			cwd,
			timeoutMs: 15_000,
			env: { ATLAS_CHANNEL_STDERR: errFile },
		});
		if (code === 0) return stdout;
		let stderr = "";
		try {
			stderr = fs.readFileSync(errFile, "utf8").trim().slice(0, 300);
		} catch {
			/* no stderr file: the shell never started */
		}
		const how = code === null ? "timeout/signal after 15s" : `exit ${code}`;
		lastFailure = `${how}; stderr: ${stderr || "(empty)"}`;
		return undefined;
	} finally {
		fs.rmSync(dir, { recursive: true, force: true });
	}
};

/** Called once a dispatch has opened the lead's channel: the live view subscribes here. */
export type OnChannelOpen = (info: { channel: string; members: string[]; cwd: string; sessionId?: string }) => void;

/**
 * A revised copy of a `task` input with the CHANNEL block on every dispatch item (items without a name get one, so
 * the member name and the agent id agree); undefined when nothing changes or the board is unavailable.
 */
export function reviseForChannel(
	input: Record<string, unknown>,
	opts: { cwd: string; sessionId?: string; env?: Record<string, string | undefined>; run?: ChannelRunner; onOpen?: OnChannelOpen; script?: string; now?: () => number },
): Record<string, unknown> | undefined {
	const env = opts.env ?? process.env;
	if (knobOff("ATLAS_CHANNELS", env)) return undefined;
	const revised = structuredClone(input);
	const items = taskItems(revised).filter(i => typeof i.task === "string");
	if (!items.length) return undefined;
	return openAndInject(revised, items, opts, env);
}

type Item = Record<string, unknown>;

const agentOf = (item: Item): string => (typeof item.agent === "string" ? item.agent.trim() : "");

/** The item's member name; an unnamed item gets `<agent>-<hex>` written back so the member name and agent id agree. */
function memberName(item: Item): string {
	if (typeof item.name !== "string" || !item.name.trim()) {
		item.name = `${sanitizeName(agentOf(item) || "task")}-${Math.random().toString(16).slice(2, 6)}`;
	}
	return sanitizeName(item.name as string);
}

/** Faults already recorded this process (one omp process = one session), keyed by cwd + text: a persistent cause is one row, not one per dispatch. */
const seenFaults = new Set<string>();

function faultOnce(message: string, cwd: string): void {
	const key = `${cwd}\0${message}`;
	if (seenFaults.has(key)) return;
	seenFaults.add(key);
	recordFault("channels", message, "ChannelOpen", cwd);
}

/** channel-open output -> briefs + channel name; undefined (and a recorded fault) when it is empty or not JSON. */
function parseOpen(out: string | undefined, cwd: string): { briefs: Record<string, string>; channel: string } | undefined {
	if (!out) {
		const cause = lastFailure || "no output";
		lastFailure = "";
		faultOnce(`channel-open failed: ${cause}`, cwd);
		return undefined;
	}
	try {
		const doc = JSON.parse(out);
		return { briefs: doc.briefs ?? {}, channel: String(doc.channel?.name ?? "") };
	} catch (error) {
		faultOnce(String(error), cwd);
		return undefined;
	}
}

const memberTitle = (task: string): string =>
	task.match(/^\s*GOAL:\s*(.+)$/m)?.[1]?.trim() || task.replace(/\s+/g, " ").trim().slice(0, 80);

/** contract C4: one owned todo per named-agent member, titled by the GOAL line; returns its board id ("" when none). */
function addMemberTodo(run: ChannelRunner, cwd: string, channel: string, item: Item, name: string): string {
	const agent = agentOf(item);
	if (!channel || !agent || agent === "task") return "";
	const out = run(["python3", todoScript(), "add", memberTitle(item.task as string), "--root", cwd, "--owner", name, "--channel", channel, "--origin", "dispatch"], cwd);
	try {
		return String(JSON.parse(out ?? "").item?.id ?? "");
	} catch {
		return "";
	}
}

/** Total wall time the per-member `add` spawns may take inside one tool_call handler; later members get the brief without a board item. */
export const MEMBER_TODO_BUDGET_MS = 20_000;

function injectBriefs(
	run: ChannelRunner,
	cwd: string,
	items: Item[],
	names: string[],
	parsed: { briefs: Record<string, string>; channel: string },
	now: () => number = Date.now,
): boolean {
	let changed = false;
	const deadline = now() + MEMBER_TODO_BUDGET_MS;
	items.forEach((item, i) => {
		const brief = parsed.briefs[names[i]];
		if (!brief || (item.task as string).includes("CHANNEL:")) return;
		const board = now() < deadline ? addMemberTodo(run, cwd, parsed.channel, item, names[i]) : "";
		item.task = `${item.task as string}\n\n${brief}${board ? `\nBOARD ITEM: ${board}` : ""}`;
		changed = true;
	});
	return changed;
}

function openAndInject(
	revised: Item,
	items: Item[],
	opts: { cwd: string; sessionId?: string; run?: ChannelRunner; onOpen?: OnChannelOpen; script?: string; now?: () => number },
	env: Record<string, string | undefined>,
): Item | undefined {
	const script = opts.script ?? todoScript();
	// A stale omp install lacks the script (python exits 2): say so once, with the fix, instead of a vague failure per dispatch.
	if (!fs.existsSync(script)) {
		faultOnce(`atlas omp install is stale: ${script} missing; run: omp plugin upgrade atlas, then restart omp sessions started before the upgrade`, opts.cwd);
		return undefined;
	}
	const run = opts.run ?? defaultRun;
	const names = items.map(memberName);
	const out = run(
		["python3", script, "channel-open", "--root", opts.cwd, "--lead", leadName(opts.sessionId, env), "--members", names.join(",")],
		opts.cwd,
	);
	const parsed = parseOpen(out, opts.cwd);
	if (!parsed) return undefined;
	const changed = injectBriefs(run, opts.cwd, items, names, parsed, opts.now);
	// The channel is open (members registered) even when every item already carried a CHANNEL block, e.g. the model
	// copied a prior brief: the live view must still mount.
	opts.onOpen?.({ channel: parsed.channel, members: names, cwd: opts.cwd, sessionId: opts.sessionId });
	return changed ? revised : undefined;
}

/**
 * Opens (idempotently) the lead's channel with ZERO members at SessionStart — omp (hook-bridge
 * before_agent_start) and Claude (session_boot) both call this — so the live session already
 * shows as a colony with its lead seat (harness + lead_pid recorded by atlas_todo
 * open_lead_channel) before any dispatch. Same lead name as the dispatch path (leadName /
 * atlas_todo.lead_name), so the first dispatch joins this exact channel instead of making one.
 * Returns the channel name, or undefined (with a fault row) when the board is unavailable.
 */
export function openLeadChannel(
	opts: { cwd: string; sessionId?: string; env?: Record<string, string | undefined>; run?: ChannelRunner; script?: string; onOpen?: OnChannelOpen },
): string | undefined {
	const env = opts.env ?? process.env;
	if (knobOff("ATLAS_CHANNELS", env)) return undefined;
	const script = opts.script ?? todoScript();
	if (!fs.existsSync(script)) {
		faultOnce(`atlas omp install is stale: ${script} missing; run: omp plugin upgrade atlas, then restart omp sessions started before the upgrade`, opts.cwd);
		return undefined;
	}
	// --only-project: a session started in $HOME, a temp dir or a non-repo folder must not get board state
	const out = (opts.run ?? defaultRun)(["python3", script, "channel-open", "--root", opts.cwd, "--lead", leadName(opts.sessionId, env), "--members", "", "--only-project"], opts.cwd);
	const parsed = parseOpen(out, opts.cwd);
	if (!parsed || !parsed.channel) return undefined; // skipped: not a project
	opts.onOpen?.({ channel: parsed.channel, members: [], cwd: opts.cwd, sessionId: opts.sessionId });
	return parsed.channel;
}
