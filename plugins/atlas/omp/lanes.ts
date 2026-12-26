/**
 * Every omp and Pi worker writes the tool it is on to <root>/.atlas/.run/logs/<name>.tool.json; the lead's panel reads it
 * (mod/ui/workers.ts laneTool).
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import * as nodePath from "node:path";
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { asRecord, callTimes, LANE_NAME_RE, laneToolOf } from "../mod/ui/workers";
import { boardRoot } from "./board-root";
import { knobOff } from "./knobs";

const MAX_CALLS = 64;
const logsDir = (root: string) => nodePath.join(root, ".atlas", ".run", "logs");
const readRecord = (file: string): Record<string, unknown> => {
	try {
		return asRecord(JSON.parse(readFileSync(file, "utf8")));
	} catch {
		return {}; // the first call of this worker
	}
};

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
