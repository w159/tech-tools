// What git knows about a folder, for the home screen: read-only, never a shell, never a fetch.
import { stripEscapes } from "./strip-escapes.ts";
import { execFile } from "node:child_process";
import { resolve } from "node:path";

const TIMEOUT_MS = 2000;
const CACHE_MS = 15_000;
// shortcut: worktrees past this are counted as unchecked, raise it if anyone keeps more
const MAX_WORKTREES = 20;

export interface Worktree {
	path: string;
	branch: string;
	/** Changed files; undefined when git could not say. */
	changed?: number;
	/** Commits the main checkout does not have; undefined when git could not say. */
	unmerged?: number;
}

/** A field is undefined when its git call failed: unknown is never shown as zero. */
export interface Repo {
	branch?: string;
	files?: string[];
	ahead?: number;
	behind?: number;
	/** Other worktrees holding uncommitted or unmerged work, or that could not be read. */
	worktrees?: Worktree[];
	unchecked: number;
	stashes?: number;
	/** The newest commit: its first line, and when it was made (ms). */
	last?: { subject: string; at: number };
}

/** stdout, or undefined on any failure (no git, not a repo, timeout, too much output). */
export type Git = (cwd: string, args: string[]) => Promise<string | undefined>;

export const runGit: Git = (cwd, args) =>
	new Promise((done) => {
		const env: NodeJS.ProcessEnv = { ...process.env, GIT_OPTIONAL_LOCKS: "0" };
		// inherited when Pi is started from a git hook: they would point every call at another repo
		delete env.GIT_DIR;
		delete env.GIT_WORK_TREE;
		try {
			// core.fsmonitor is a command a repo's config can name; opening Pi in a folder must not run it
			execFile("git", ["-c", "core.fsmonitor=false", ...args], { cwd, env, timeout: TIMEOUT_MS, killSignal: "SIGKILL", maxBuffer: 8 * 1024 * 1024 }, (error, out) => done(error ? undefined : out));
		} catch {
			done(undefined);
		}
	});

/** `status --porcelain=v2 --branch -z`. */
function parseStatus(out: string) {
	const status: { branch?: string; ahead?: number; behind?: number; files: string[] } = { files: [] };
	const records = out.split("\0");
	for (let i = 0; i < records.length; i++) {
		const record = records[i]!;
		const fields = record.split(" ");
		if (record.startsWith("# branch.head ")) status.branch = fields[2];
		else if (record.startsWith("# branch.ab ")) {
			status.ahead = Math.abs(Number(fields[2]));
			status.behind = Math.abs(Number(fields[3]));
		} else if (record[0] === "?") {
			// Atlas's own notes are no change of the user's
			if (!record.startsWith("? .atlas/")) status.files.push(`?? ${record.slice(2)}`);
		}
		else if (record[0] === "1" || record[0] === "2" || record[0] === "u") {
			const skip = record[0] === "1" ? 8 : record[0] === "2" ? 9 : 10;
			status.files.push(`${fields[1]!.replaceAll(".", " ")} ${fields.slice(skip).join(" ")}`);
			if (record[0] === "2") i++; // the old name of a rename is its own record
		}
	}
	return status;
}

async function worktreesOf(git: Git, cwd: string, top: string, list: string) {
	const all = list
		.split("\n\n")
		.map((block) => {
			const value = (key: string) => block.split("\n").find((l) => l.startsWith(`${key} `))?.slice(key.length + 1);
			return { path: value("worktree"), head: value("HEAD"), branch: value("branch")?.replace("refs/heads/", "") ?? "(detached)", gone: /^(prunable|bare)/m.test(block) };
		})
		.filter((w) => w.path);
	const main = all[0]?.head;
	const others = all.filter((w) => !w.gone && resolve(w.path!) !== resolve(top));
	const read = await Promise.all(
		others.slice(0, MAX_WORKTREES).map(async (w): Promise<Worktree> => {
			const [status, ahead] = await Promise.all([
				git(w.path!, ["status", "--porcelain=v2", "-z"]),
				main && w.head ? git(cwd, ["rev-list", "--count", `${main}..${w.head}`]) : undefined,
			]);
			return { path: w.path!, branch: w.branch, changed: status === undefined ? undefined : parseStatus(status).files.length, unmerged: ahead === undefined ? undefined : Number(ahead) };
		}),
	);
	return { worktrees: read.filter((w) => w.changed !== 0 || w.unmerged !== 0), unchecked: Math.max(0, others.length - MAX_WORKTREES) };
}

async function read(cwd: string, git: Git): Promise<Repo | undefined> {
	const [top, status, list, stash, log] = await Promise.all([
		git(cwd, ["rev-parse", "--show-toplevel"]),
		git(cwd, ["status", "--porcelain=v2", "--branch", "-z"]),
		git(cwd, ["worktree", "list", "--porcelain"]),
		git(cwd, ["stash", "list", "--format=%h"]),
		git(cwd, ["log", "-1", "--format=%ct %s"]),
	]);
	if (top === undefined) return undefined;
	const parsed = status === undefined ? undefined : parseStatus(status);
	const trees = list === undefined ? undefined : await worktreesOf(git, cwd, top.replace(/\n$/, ""), list);
	const [, at, subject] = /^(\d+) (.*)$/m.exec(log ?? "") ?? [];
	// a status too big or too slow still leaves the branch, which costs nothing to ask for
	const branch = parsed?.branch ?? (await git(cwd, ["rev-parse", "--abbrev-ref", "HEAD"]))?.trim();
	return {
		branch: branch && stripEscapes(branch),
		files: parsed?.files,
		ahead: parsed?.ahead,
		behind: parsed?.behind,
		worktrees: trees?.worktrees,
		unchecked: trees?.unchecked ?? 0,
		stashes: stash === undefined ? undefined : stash.split("\n").filter(Boolean).length,
		...(at ? { last: { subject: stripEscapes(subject!), at: Number(at) * 1000 } } : {}),
	};
}

const cache = new Map<string, { at: number; value: Promise<Repo | undefined> }>();

/** Undefined outside a git repo. `fresh` skips the cache: the files just changed. */
export function readRepo(cwd: string, { fresh = false, git = runGit }: { fresh?: boolean; git?: Git } = {}): Promise<Repo | undefined> {
	const hit = cache.get(cwd);
	if (!fresh && hit && Date.now() - hit.at < CACHE_MS) return hit.value;
	const value = read(cwd, git).catch(() => undefined);
	cache.set(cwd, { at: Date.now(), value });
	return value;
}
