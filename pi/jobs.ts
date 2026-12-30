// The jobs that bg_run, bg_delegate and Fusion run in the background. pi-background-tasks records them as one JSON file
// each, in a folder per session and Pi process; the output is a file beside them.
import { closeSync, fstatSync, openSync, readdirSync, readSync } from "node:fs";
import { join, resolve } from "node:path";
import { readJson } from "./claude-shape.ts";

const TAIL_BYTES = 64 * 1024;

export interface Job {
	id: string;
	name: string;
	command: string;
	isAgent: boolean;
	state: "running" | "done" | "failed";
	/** How it ended, for one that failed. */
	how: string;
	startedAt: number;
	endedAt?: number;
	/** Where it prints; "" when that is not known. */
	output: string;
}

/** The jobs this Pi process started in the session, the oldest first. */
export function jobsOf(cwd: string, session: string): Job[] {
	const dir = join(cwd, ".pi", "tasks", `${session.replace(/[^a-zA-Z0-9_.-]+/g, "-")}-${process.pid}`);
	let files: string[];
	try {
		files = readdirSync(dir).filter((f) => f.endsWith(".json")).sort();
	} catch {
		return []; // no job was started
	}
	const jobs = files.flatMap((file): Job[] => {
		try {
			const task = readJson(join(dir, file));
			if (!task.id) return [];
			const gone = task.status === "running" && task.pid && !alive(task.pid);
			const state = task.status === "running" && !gone ? "running" : task.status === "completed" ? "done" : "failed";
			return [{
				id: String(task.id),
				name: String(task.name || task.id),
				command: String(task.command ?? ""),
				isAgent: task.isAgent === true,
				state,
				how: state !== "failed" ? "" : gone ? "its process is gone" : task.status === "killed" ? "stopped" : task.exitCode != null ? `exit ${task.exitCode}` : "failed",
				startedAt: Number(task.startTime) || Date.now(),
				...(task.endTime ? { endedAt: Number(task.endTime) } : {}),
				output: task.outputPath ? resolve(cwd, task.outputPath) : "",
			}];
		} catch {
			return []; // half written
		}
	});
	return jobs.sort((a, b) => a.startedAt - b.startedAt);
}
function alive(pid: number): boolean {
	try {
		process.kill(pid, 0);
		return true;
	} catch {
		return false;
	}
}

/** The end of what the job printed. */
export function outputOf(job: Job): string {
	if (!job.output) return "";
	try {
		const fd = openSync(job.output, "r");
		try {
			const size = fstatSync(fd).size;
			const buffer = Buffer.alloc(Math.min(size, TAIL_BYTES));
			return buffer.toString("utf8", 0, readSync(fd, buffer, 0, buffer.length, size - buffer.length));
		} finally {
			closeSync(fd);
		}
	} catch {
		return ""; // nothing printed yet
	}
}
/** What it printed last. An agent prints events, which say nothing to a person. */
export const lastLine = (output: string): string => {
	const last = output.split(/[\r\n]+/).filter((l) => l.trim()).at(-1)?.trim() ?? "";
	return last.startsWith("{") ? "" : last;
};
