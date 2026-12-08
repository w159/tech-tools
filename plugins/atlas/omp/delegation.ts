/**
 * Shell-written code and the delegation mandate — twin of the Claude Code
 * SessionStart snapshot (hooks/session_boot.py `write_dirty_snapshot`) and the
 * Stop gate's shell check (hooks/completion_gate.py `_shell_dirty_edits`).
 *
 * The omp stop gate counts `edit`/`write` tool calls, so a lead that fixes code
 * with `bash sed -i` is invisible to it. Closing that: snapshot the non-docs
 * paths git reports dirty/untracked (path -> content hash) when the session
 * starts, snapshot again at stop, and count paths that are new or whose content
 * changed as non-docs edits. A file that was already dirty and is left alone
 * hashes the same both times, so inherited dirt never counts.
 *
 * Exemptions come from contracts/native-tools.json via ./contracts (same source
 * as index.ts `isNonDocsPath` and the Python hooks). Everything fails open:
 * not a git repo, git missing, contract unreadable, no baseline → no edits.
 */
import { createHash } from "node:crypto";
import * as fs from "node:fs";
import * as nodePath from "node:path";
import { loadNativeTools } from "./contracts";
import { runCaptureSync } from "./proc";

/** Hash recorded for a path git reports dirty but that no longer exists. */
const DELETED = "deleted";

/**
 * Repo-relative path exempt from the mandate: docs dirs, *.md, and dirs agent
 * tooling writes by itself (`toolStateDirs`, e.g. the .lean-ctx/ state written
 * at session start). Unreadable contract → exempt. Only the shell-dirt snapshot
 * uses this: an explicit edit/write of such a path (index.ts isNonDocsPath) is
 * still a model edit.
 */
function exempt(rel: string): boolean {
	const contract = loadNativeTools();
	if (!contract) return true;
	if (contract.exemptExtensions.some(ext => rel.endsWith(ext))) return true;
	return rel.split("/").some(seg => contract.exemptDirs.includes(seg) || contract.toolStateDirs.includes(seg));
}

function hashOf(abs: string): string {
	try {
		return createHash("sha256").update(fs.readFileSync(abs)).digest("hex");
	} catch {
		return DELETED;
	}
}

const isRegularFile = (abs: string): boolean => {
	try {
		return fs.statSync(abs).isFile();
	} catch {
		return false;
	}
};

/**
 * Content hashes for `abs` paths in one `git hash-object --stdin-paths` call (blob ids: only ever compared
 * between snapshots). Anything git cannot take as one line of a clean batch (missing, non-file, newline in
 * the name) or a failed batch falls back to the per-file read, so one bad path never loses the rest.
 */
function hashAll(abs: string[], cwd: string): Map<string, string> {
	const out = new Map<string, string>();
	const batch = abs.filter(p => !p.includes("\n") && isRegularFile(p));
	if (batch.length) {
		const r = runCaptureSync(["git", "hash-object", "--no-filters", "--stdin-paths"], { cwd, timeoutMs: 20_000, input: `${batch.join("\n")}\n` });
		const ids = r.stdout.split("\n").filter(Boolean);
		if (r.code === 0 && ids.length === batch.length) batch.forEach((p, i) => out.set(p, ids[i]));
	}
	for (const p of abs) if (!out.has(p)) out.set(p, hashOf(p));
	return out;
}

/**
 * Non-docs paths `git status` reports dirty or untracked under `root`, mapped to
 * a content hash. Synchronous. undefined when `root` is not a git work tree
 * (or git is unavailable) — callers then derive no edits.
 */
export function snapshotDirty(root: string): Record<string, string> | undefined {
	try {
		const { code, stdout: out } = runCaptureSync(["git", "status", "--porcelain", "-z", "--untracked-files=all"], {
			cwd: root,
			timeoutMs: 10_000,
		});
		// A non-zero exit (not a git work tree, git missing) or a timeout kill is "unknown", as the old throw was.
		if (code !== 0) return undefined;
		// porcelain paths are relative to the repo root, not to `root` (which may be a subdirectory)
		const top = runCaptureSync(["git", "rev-parse", "--show-toplevel"], { cwd: root, timeoutMs: 10_000 });
		const gitRoot = top.code === 0 && top.stdout.trim() ? top.stdout.trim() : root;
		const rels: string[] = [];
		for (const field of out.split("\0")) {
			// "XY path"; the bare original-path field that follows a rename has no XY prefix.
			if (field.length < 4 || field[2] !== " ") continue;
			const rel = field.slice(3);
			if (!exempt(rel)) rels.push(rel);
		}
		const hashes = hashAll(rels.map(rel => nodePath.join(gitRoot, rel)), gitRoot);
		const snapshot: Record<string, string> = {};
		for (const rel of rels) snapshot[rel] = hashes.get(nodePath.join(gitRoot, rel)) ?? DELETED;
		return snapshot;
	} catch {
		return undefined;
	}
}

/** Paths in `after` that are absent from `before` or whose content changed. Either side unknown → []. */
export function newShellEdits(
	before: Record<string, string> | undefined,
	after: Record<string, string> | undefined,
): string[] {
	if (!before || !after) return [];
	return Object.keys(after)
		.filter(p => before[p] !== after[p])
		.sort();
}

export interface ShellEditTracker {
	/** Snapshot `root`; the first successful capture is the baseline, later calls are no-ops. */
	capture(root: string | undefined): void;
	/** Non-docs paths created or changed since the baseline; [] when there is none. */
	stop(root: string | undefined): string[];
	/** Forget the baseline (new session). */
	reset(): void;
}

/** A non-git (or git-less) dir is re-probed at most this often, so every main tool call does not spawn git. */
const NEGATIVE_TTL_MS = 60_000;

export function createShellEditTracker(now: () => number = Date.now): ShellEditTracker {
	let baseline: Record<string, string> | undefined;
	let failed: { root: string; at: number } | undefined;
	return {
		capture(root) {
			if (baseline !== undefined || root === undefined) return;
			if (failed && failed.root === root && now() - failed.at < NEGATIVE_TTL_MS) return;
			baseline = snapshotDirty(root);
			failed = baseline === undefined ? { root, at: now() } : undefined;
		},
		stop(root) {
			if (baseline === undefined || root === undefined) return [];
			return newShellEdits(baseline, snapshotDirty(root));
		},
		reset() {
			baseline = undefined;
			failed = undefined;
		},
	};
}
