import { afterAll, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { readRepo, runGit } from "./repo.ts";

const root = realpathSync(mkdtempSync(join(tmpdir(), "atlas-pi-repo-")));
afterAll(() => rmSync(root, { recursive: true, force: true }));

const git = (cwd: string, ...args: string[]) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", ...args], { cwd, stdio: "pipe" });

function repo(name: string) {
	const dir = join(root, name);
	mkdirSync(dir, { recursive: true });
	git(dir, "init", "-q", "-b", "main");
	writeFileSync(join(dir, "a.txt"), "a");
	git(dir, "add", "a.txt");
	git(dir, "commit", "-qm", "a");
	return dir;
}

test("a folder that is not a git repo gives undefined", async () => {
	const dir = join(root, "plain");
	mkdirSync(dir);
	expect(await readRepo(dir)).toBeUndefined();
});

test("reads branch, changed files, stashes and the worktrees that hold work", async () => {
	const dir = repo("work");
	writeFileSync(join(dir, "a.txt"), "stashed");
	git(dir, "stash");
	git(dir, "worktree", "add", "-q", join(root, "wt-dirty"), "-b", "dirty");
	writeFileSync(join(root, "wt-dirty", "new file.txt"), "x");
	git(dir, "worktree", "add", "-q", join(root, "wt-ahead"), "-b", "ahead");
	git(join(root, "wt-ahead"), "commit", "-qm", "more", "--allow-empty");
	git(dir, "worktree", "add", "-q", join(root, "wt-idle"), "-b", "idle");
	git(dir, "mv", "a.txt", "b c.txt");
	writeFileSync(join(dir, "u.txt"), "u");

	const r = (await readRepo(dir))!;
	expect(r.branch).toBe("main");
	expect(r.files).toEqual(["R  b c.txt", "?? u.txt"]);
	expect(r.stashes).toBe(1);
	expect(r.ahead).toBeUndefined();
	expect(r.worktrees!.map((w) => [w.branch, w.changed, w.unmerged]).sort()).toEqual([["ahead", 0, 1], ["dirty", 1, 0]]);
});

test("ahead and behind come from the upstream", async () => {
	const dir = repo("upstream");
	git(dir, "branch", "base");
	git(dir, "branch", "--set-upstream-to=base");
	git(dir, "commit", "-qm", "b", "--allow-empty");
	const r = (await readRepo(dir))!;
	expect([r.ahead, r.behind]).toEqual([1, 0]);
});

test("a failed status is unknown, never clean", async () => {
	const dir = repo("broken");
	const r = (await readRepo(dir, { git: async (cwd, args) => (args[0] === "status" || args[0] === "stash" ? undefined : runGit(cwd, args)) }))!;
	expect(r.files).toBeUndefined();
	expect(r.stashes).toBeUndefined();
	expect(r.branch).toBe("main");
});

test("answers are cached, and fresh reads again", async () => {
	const dir = repo("cached");
	const first = await readRepo(dir);
	writeFileSync(join(dir, "u.txt"), "u");
	expect((await readRepo(dir))!.files).toEqual(first!.files!);
	expect((await readRepo(dir, { fresh: true }))!.files).toEqual(["?? u.txt"]);
});
