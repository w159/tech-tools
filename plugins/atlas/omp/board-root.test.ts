// Where a session's .atlas lives.
import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { boardRoot } from "./board-root";

test("boardRoot: a stray .atlas in the temp root or home is no board root (atlas_paths._is_non_project)", () => {
	// a .atlas left in /tmp by any earlier run made every project under /tmp write its lane logs there, and the
	// suite's own fixtures (mkdtemp under tmpdir) then read and wrote that shared tree
	const tree = realpathSync(mkdtempSync(join(tmpdir(), "board-temp-")));
	const prev = process.env.TMPDIR;
	process.env.TMPDIR = tree;
	try {
		mkdirSync(join(tree, ".atlas"), { recursive: true });
		const bare = join(tree, "proj", "x");
		mkdirSync(bare, { recursive: true });
		expect(boardRoot(bare, {})).toBe(bare);
		expect(boardRoot(tree, {})).toBe(tree); // the cwd itself still counts
		mkdirSync(join(tree, "proj", ".atlas"));
		expect(boardRoot(bare, {})).toBe(join(tree, "proj"));
	} finally {
		if (prev === undefined) delete process.env.TMPDIR;
		else process.env.TMPDIR = prev;
		rmSync(tree, { recursive: true, force: true });
	}
});

test("boardRoot: ATLAS_PROJECT_ROOT wins, else the nearest ancestor with .atlas, a linked worktree maps to its main repo, else cwd", () => {
	const tree = realpathSync(mkdtempSync(join(tmpdir(), "board-root-")));
	const proj = join(tree, "proj");
	const deep = join(proj, "a", "b", "c");
	mkdirSync(join(proj, ".atlas"), { recursive: true });
	mkdirSync(deep, { recursive: true });
	expect(boardRoot(deep, {})).toBe(proj);
	expect(boardRoot(proj, {})).toBe(proj);
	expect(boardRoot(deep, { ATLAS_PROJECT_ROOT: "/elsewhere" })).toBe("/elsewhere");
	expect(boardRoot(deep, { ATLAS_PROJECT_ROOT: "" })).toBe(proj); // empty means unset
	mkdirSync(join(proj, "a", ".atlas")); // a nearer .atlas shadows the outer one
	expect(boardRoot(deep, {})).toBe(join(proj, "a"));
	const bare = join(tree, "bare", "x");
	mkdirSync(bare, { recursive: true });
	expect(boardRoot(bare, {})).toBe(bare); // no .atlas anywhere up the tree: the cwd itself
	// linked worktree: `.git` file -> gitdir -> commondir -> the main repo, even with a stray .atlas of its own
	const main = join(tree, "main");
	mkdirSync(join(main, ".git", "worktrees", "wt"), { recursive: true });
	writeFileSync(join(main, ".git", "worktrees", "wt", "commondir"), "../..\n");
	const wt = join(tree, "wt");
	mkdirSync(join(wt, ".atlas"), { recursive: true });
	mkdirSync(join(wt, "sub"));
	writeFileSync(join(wt, ".git"), `gitdir: ${join(main, ".git", "worktrees", "wt")}\n`);
	expect(boardRoot(wt, {})).toBe(main);
	expect(boardRoot(join(wt, "sub"), {})).toBe(main);
	writeFileSync(join(main, ".git", "worktrees", "wt", "commondir"), "\n"); // empty commondir: not a usable link, fall back to .atlas
	expect(boardRoot(wt, {})).toBe(wt);
	writeFileSync(join(wt, ".git"), "not a gitdir pointer\n");
	expect(boardRoot(wt, {})).toBe(wt);
});
