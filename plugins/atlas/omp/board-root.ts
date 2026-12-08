/**
 * Board-root resolver shared by the omp extension files. One walk: ATLAS_PROJECT_ROOT, else the nearest ancestor of
 * cwd holding `.atlas` (a linked git worktree maps to its main repo, home/Downloads/temp roots never count), else cwd.
 * Mirrors scripts/atlas_todo.find_root and scripts/atlas_paths.py _is_non_project. index.ts docsRoot and advisor.ts
 * boardRoot still carry their own walks and can adopt this one.
 */
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import * as nodePath from "node:path";

/** Main repo root of a linked git worktree dir (`.git` file -> gitdir -> commondir), else undefined. Mirrors atlas_todo._worktree_main_root. */
function worktreeMainRoot(dir: string): string | undefined {
	try {
		const gitdir = /^gitdir:\s*(.+)$/m.exec(readFileSync(nodePath.join(dir, ".git"), "utf8"))?.[1]?.trim();
		if (!gitdir) return undefined;
		const priv = nodePath.resolve(dir, gitdir);
		const common = readFileSync(nodePath.join(priv, "commondir"), "utf8").trim();
		return common ? nodePath.dirname(nodePath.resolve(priv, common)) : undefined;
	} catch {
		return undefined; // plain repo (`.git` is a directory) or unreadable: fall through
	}
}

/** Home, ~/Downloads and the bare temp roots: a `.atlas` there is a leftover, not a project. */
function nonProject(dir: string): boolean {
	const real = (p: string): string => {
		try {
			return realpathSync(p);
		} catch {
			return nodePath.resolve(p);
		}
	};
	const home = real(homedir());
	return new Set([home, nodePath.join(home, "Downloads"), real("/tmp"), real("/var/folders"), real(tmpdir())]).has(real(dir));
}

/** Board root for a cwd: ATLAS_PROJECT_ROOT, else the nearest ancestor holding `.atlas` that is the cwd or no
 * non-project root (a linked worktree maps to its main repo, like atlas_todo.find_root), else cwd. */
export function boardRoot(cwd: string, env: Record<string, string | undefined>): string {
	return env.ATLAS_PROJECT_ROOT || climbToBoard(cwd, cwd);
}

/** Walks up from `dir`; the filesystem root without a hit falls back to the cwd. */
function climbToBoard(dir: string, cwd: string): string {
	return ancestorRoot(dir, cwd) || (nodePath.dirname(dir) === dir ? cwd : climbToBoard(nodePath.dirname(dir), cwd));
}

/** True when `dir` holds `.atlas` and is the cwd or a project root. */
function holdsBoard(dir: string, cwd: string): boolean {
	return existsSync(nodePath.join(dir, ".atlas")) && (dir === cwd || !nonProject(dir));
}

/** The board root `dir` itself names: its worktree's main repo, else `dir` when it holds the board. */
function ancestorRoot(dir: string, cwd: string): string | undefined {
	return worktreeMainRoot(dir) || (holdsBoard(dir, cwd) ? dir : undefined);
}
