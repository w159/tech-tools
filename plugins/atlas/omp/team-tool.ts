/**
 * `atlas_team`: one model-callable tool for the tmux worker-team flow (spawn-team, wait, reap) so an omp lead runs
 * the same team flow a Claude lead runs from the shell. It shells out to scripts/atlas_mux.py and returns its JSON.
 * Never registered in worker sessions (atlas_mux pins ATLAS_WORKER_NAME in the worker env): workers do not spawn teams.
 */
import { readFileSync } from "node:fs";
import * as nodePath from "node:path";
import type { ChannelOpenInfo, WidgetUi } from "./channel-view";
import { runCapture } from "./proc";

/** The slice of omp's ExtensionAPI this tool needs (structural, so tests and older hosts can stand in). */
/** The slice of typebox's `Type` builder the tool schema uses. */
export interface TypeBuilder {
	Object(props: Record<string, unknown>): unknown;
	Union(items: unknown[]): unknown;
	Literal(value: string): unknown;
	Optional(item: unknown): unknown;
	String(opts?: { description?: string }): unknown;
	Number(): unknown;
	Array(item: unknown): unknown;
}

export interface TeamToolHost {
	registerTool?: (tool: unknown) => void;
	typebox?: { Type: TypeBuilder };
}

export interface TeamParams {
	/** `resume` (Pi hosts): start cut-off Pi seats again in their saved sessions. */
	action: "spawn" | "wait" | "reap" | "resume";
	class?: string;
	name?: string;
	effort?: string;
	harness?: "omp" | "claude" | "codex" | "pi";
	paths?: string[];
	task?: string;
	team?: string;
	timeout?: number;
}

export type TeamRunner = (argv: string[], cwd: string, timeoutMs: number) => Promise<{ code: number | null; stdout: string }>;

const need = (value: string | undefined, label: string): string => {
	if (!value) throw new Error(`atlas_team: ${label} is required`);
	return value;
};

const muxArgv = (pluginRoot: string, ...rest: string[]): string[] => ["python3", nodePath.join(pluginRoot, "scripts", "atlas_mux.py"), ...rest];

function spawnArgv(p: TeamParams, pluginRoot: string, sessionId?: string, host = "omp"): string[] {
	const harness = p.harness ?? host;
	if (!["omp", "claude", "codex", "pi"].includes(harness)) throw new Error(`atlas_team: harness must be omp, claude, codex or pi, got ${harness}`);
	// --json: lastTeamView parses the spawn result (channel + members) to mount the widget; wait and reap print the short summary.
	const argv = muxArgv(pluginRoot, "spawn-team", "--json", "--class",need(p.class, "class"), "--effort", need(p.effort, "effort"), "--task", need(p.task, "task"), "--harness", harness);
	// --session pins the team wave and channel to this lead; without it mux falls back to the latest run (possibly a stale worker's).
	return argv.concat(p.paths?.length ? ["--paths", p.paths.join(",")] : [], p.name ? ["--name", p.name] : [], sessionId ? ["--session", sessionId] : []);
}

/** argv for atlas_mux.py; throws on a missing required field so the model gets a clear message. */
export function teamArgv(p: TeamParams, pluginRoot: string, sessionId?: string, host?: string): string[] {
	if (p.action === "spawn") return spawnArgv(p, pluginRoot, sessionId, host);
	const argv = muxArgv(pluginRoot, p.action, "--team", need(p.team, "team"));
	return argv.concat(p.action === "wait" && p.timeout !== undefined ? ["--timeout", String(p.timeout)] : []);
}

const defaultRunner: TeamRunner = (argv, cwd, timeoutMs) => runCapture(argv, { cwd, timeoutMs, env: { ATLAS_MUX: "tmux" } });

const isWorker = (env: Record<string, string | undefined>): boolean => (env.ATLAS_WORKER_NAME ?? "").trim() !== "";
// older hosts and test doubles expose no registerTool/typebox
const canRegister = (pi: TeamToolHost): boolean => typeof pi.registerTool === "function" && !!pi.typebox?.Type;

/** Mounts the Mission Control widget on the team's channel (channel-view.ts open). */
export type TeamOpen = (ui: WidgetUi, info: ChannelOpenInfo) => void;
type TeamCtx = { cwd: string; ui?: WidgetUi; sessionManager?: { getSessionId?: () => unknown } };
type TeamView = { channel: string; members: string[] };

const TEAM_ID_RE = /^[A-Za-z0-9_-]{1,64}$/; // atlas_mux NAME_RE; also keeps the id inside .atlas/.run/teams

type MemberRow = { name?: unknown; ok?: unknown };
/** Names of members that started (spawn result rows carry ok; team-record rows do not). */
const startedNames = (rows: unknown): string[] =>
	(Array.isArray(rows) ? (rows as MemberRow[]) : []).filter(m => typeof m?.name === "string" && m.ok !== false).map(m => String(m.name));

/** {channel, member names} from a JSON object carrying `channel` and `members[].name`; undefined otherwise. */
function teamView(rec: unknown): TeamView | undefined {
	const r = (rec ?? {}) as { channel?: unknown; members?: unknown };
	const members = startedNames(r.members);
	return typeof r.channel === "string" && members.length ? { channel: r.channel, members } : undefined;
}

/** A team record under .atlas/.run/teams (`sub` "archive" after reap); undefined when absent or the id is unsafe. */
function teamRecordView(root: string, team: string | undefined, sub = ""): TeamView | undefined {
	if (!team || !TEAM_ID_RE.test(team)) return undefined;
	try {
		return teamView(JSON.parse(readFileSync(nodePath.join(root, ".atlas", ".run", "teams", sub, `${team}.json`), "utf8")));
	} catch {
		return undefined;
	}
}

function sessionIdOf(ctx: TeamCtx): string | undefined {
	const sid = ctx.sessionManager?.getSessionId?.();
	return typeof sid === "string" ? sid : undefined;
}

/** The mux's last stdout line parsed to a TeamView; undefined when it is not JSON or names no started member. */
function lastTeamView(stdout: string): TeamView | undefined {
	try {
		return teamView(JSON.parse(stdout.trim().split("\n").at(-1) ?? ""));
	} catch {
		return undefined;
	}
}

export function registerTeamTool(
	pi: TeamToolHost,
	pluginRoot: string,
	run: TeamRunner = defaultRunner,
	env: Record<string, string | undefined> = process.env,
	onOpen?: TeamOpen,
	/** The host harness: the default for spawned workers. */
	host = "omp",
): boolean {
	if (isWorker(env) || !canRegister(pi)) return false;
	pi.registerTool!(teamToolDef(pi.typebox!.Type, pluginRoot, run, env, onOpen, host));
	return true;
}

function teamToolDef(T: TypeBuilder, pluginRoot: string, run: TeamRunner, env: Record<string, string | undefined>, onOpen?: TeamOpen, host = "omp") {
	// The widget mounts from the `task` channel-open path only, so a tmux team needs its own mount: after spawn (the
	// result names channel + members) and before each wait (it blocks for minutes; the view's poll keeps painting).
	const safeOpen = (ui: WidgetUi, info: ChannelOpenInfo) => {
		try {
			onOpen?.(ui, info);
		} catch {
			// fail soft: the tool result matters more than the widget
		}
	};
	const show = (ctx: TeamCtx, view: TeamView | undefined, reaped = false) => {
		if (view && ctx.ui) safeOpen(ctx.ui, { ...view, cwd: ctx.cwd, sessionId: sessionIdOf(ctx), ...(reaped ? { reaped } : {}) });
	};
	const root = (ctx: TeamCtx) => env.ATLAS_PROJECT_ROOT || ctx.cwd;
	// The lead's wait is its poll: re-mount from the live team record before it blocks.
	const beforeRun = (p: TeamParams, ctx: TeamCtx) => p.action === "wait" && show(ctx, teamRecordView(root(ctx), p.team));
	// Reap archived the record and closed the channel: mount the idle panel (last wave) for the linger window.
	const afterRun = (p: TeamParams, ctx: TeamCtx, stdout: string) => {
		if (p.action === "spawn") show(ctx, lastTeamView(stdout));
		// wait reaps a team that finished cleanly, so an archived record after it means the same as a reap
		if (p.action === "reap" || p.action === "wait") {
			const view = teamRecordView(root(ctx), p.team, "archive");
			if (view) show(ctx, view, true);
		}
	};
	const pi = host === "pi"; // only Pi seats keep a session to continue
	return {
		name: "atlas_team",
		label: "Atlas team",
		description:
			"Run parallel workers as a tmux team. action=spawn {class, effort, task, paths?} sizes a team from the resolver and returns {team_id}; " +
			"action=wait {team, timeout?} blocks until every worker exits and returns each STATUS (it reaps a team whose seats all succeeded); action=reap {team} archives and kills the session. spawn returns JSON; wait and reap return a short text summary." +
			(pi ? " action=resume {team} continues seats that were cut off (a kill, a restart, over budget) where they stopped." : ""),
		parameters: T.Object({
			action: T.Union([T.Literal("spawn"), T.Literal("wait"), T.Literal("reap"), ...(pi ? [T.Literal("resume")] : [])]),
			class: T.Optional(T.String()),
			effort: T.Optional(T.String()),
			harness: T.Optional(T.String({ description: `worker harness: omp, claude, codex or pi (default ${host})` })),
			name: T.Optional(T.String({ description: "human colony name [a-z0-9-], up to 32 chars; derived from the task when omitted" })),
			paths: T.Optional(T.Array(T.String())),
			task: T.Optional(T.String()),
			team: T.Optional(T.String()),
			timeout: T.Optional(T.Number()),
		}),
		async execute(_id: string, params: unknown, _signal: unknown, _onUpdate: unknown, ctx: TeamCtx) {
			const p = params as TeamParams;
			// wait blocks up to its own timeout; give the child a margin so mux reports the timeout itself.
			const ms = ((p.action === "wait" ? (p.timeout ?? 600) : 60) + 30) * 1000;
			beforeRun(p, ctx);
			const { stdout } = await run(teamArgv(p, pluginRoot, sessionIdOf(ctx), host), ctx.cwd, ms);
			afterRun(p, ctx, stdout);
			return { content: [{ type: "text" as const, text: stdout.trim() || '{"ok": false, "error": "no output"}' }], details: undefined };
		},
	};
}
