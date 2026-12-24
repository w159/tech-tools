// Where atlas_agent runs live and how one is started. Every run has a folder that outlives the process, so a run that
// was cut off can be resumed: ${ATLAS_HOME:-~/.atlas}/pi-runs/<project>/<run id>/ (Pi's saved session, the brief, and
// the durable record durable-worker.mjs keeps). atlas_mux.py puts tmux seats in the same place.
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join, resolve } from "node:path";

export const WORKER = join(import.meta.dirname, "durable-worker.mjs");
const KEEP_MS = 14 * 24 * 60 * 60 * 1000;

export function runsDir(cwd: string): string {
	const project = `${basename(cwd).replace(/[^\w.-]/g, "_")}-${createHash("sha256").update(resolve(cwd)).digest("hex").slice(0, 8)}`;
	return join(process.env.ATLAS_HOME || join(homedir(), ".atlas"), "pi-runs", project);
}

/** What is known about a run without opening its record. */
export interface Run {
	id: string;
	dir: string;
	agent: string;
	/** First line of the goal, for a list a person or a model picks from. */
	goal: string;
	started: number;
	done: boolean;
	/** When it finished. */
	ended?: number;
	/** The lead session that asked for it. */
	lead?: string;
	/** False until the lead's session is known to hold the report; until then `resume` can hand it over again. */
	delivered?: boolean;
}

export interface Running {
	id: string;
	name: string;
	role: string;
	startedAt: number;
	/** The tool the worker is inside right now. */
	tool?: string;
}

// On globalThis: index.ts imports the UI late, and a second copy of this module must see the same workers.
const host = globalThis as { [key: symbol]: unknown };
const live = (host[Symbol.for("atlas.pi.running")] ??= new Set()) as Set<Running>;

/** The atlas_agent workers of this process that are working now. */
export const running = (): Running[] => [...live].map((worker) => ({ ...worker }));

/** Lists a worker until the returned function is called. */
export function track(worker: Running): () => void {
	live.add(worker);
	return () => void live.delete(worker);
}

export const briefOf = (run: Run) => readFileSync(join(run.dir, "prompt.md"), "utf8");

export function createRun(cwd: string, agent: string, id: string, prompt: string, system: string): Run {
	const run = { id, dir: join(runsDir(cwd), id), agent, goal: (/^\W*GOAL:?\W*(.+)$/m.exec(prompt)?.[1] ?? prompt).split("\n")[0]!.slice(0, 120), started: Date.now(), done: false };
	prune(runsDir(cwd));
	// the brief and the transcript can hold anything the project holds: owner-only
	mkdirSync(run.dir, { recursive: true, mode: 0o700 });
	writeFileSync(join(run.dir, "agent.md"), system);
	writeFileSync(join(run.dir, "prompt.md"), prompt);
	saveRun(run);
	return run;
}

export function saveRun(run: Run) {
	writeFileSync(join(run.dir, "run.json"), JSON.stringify(run));
}

/** Drop runs that ended 14 days ago by their record. Only a new run does this: a read must not delete.
 * shortcut: unfinished runs stay resumable, so they stay for good; add an explicit discard if they pile up. */
function prune(root: string) {
	for (const name of existsSync(root) ? readdirSync(root) : []) {
		try {
			const dir = join(root, name);
			// no run.json is a tmux seat or not ours; unfinished or unread reports can still be resumed
			const run: Run = JSON.parse(readFileSync(join(dir, "run.json"), "utf8"));
			if (run.done && run.delivered !== false && Date.now() - (run.ended ?? run.started) > KEEP_MS) rmSync(dir, { recursive: true, force: true });
		} catch {
			// no record, gone or busy
		}
	}
}

export function findRuns(cwd: string): Run[] {
	const root = runsDir(cwd);
	const runs: Run[] = [];
	for (const name of existsSync(root) ? readdirSync(root) : []) {
		const dir = join(root, name);
		try {
			runs.push({ ...JSON.parse(readFileSync(join(dir, "run.json"), "utf8")), dir });
		} catch {
			// a tmux seat's folder, or one being written: not an atlas_agent run
		}
	}
	return runs.sort((a, b) => b.started - a.started);
}

/** The agent and brief a `resume` stands for: the dispatch gates judge the work, not the id. */
export function resumedBrief(cwd: string, id: unknown): { agent: string; task: string } | undefined {
	const run = typeof id === "string" ? findRuns(cwd).find((r) => r.id === id) : undefined;
	return run && { agent: run.agent, task: briefOf(run).replace(/^Task: /, "") };
}

let node: string | undefined;
/** Node runs the durable worker (node:sqlite). Pi itself may be a Bun-compiled binary, so look on PATH too. */
export function nodeBin(): string | undefined {
	if (node === undefined) {
		const own = /^node(\.exe)?$/.test(basename(process.execPath).toLowerCase()) ? process.execPath : "node";
		node = spawnSync(own, ["-e", "require('node:sqlite')"], { stdio: "ignore" }).status === 0 ? own : "";
	}
	return node || undefined;
}
