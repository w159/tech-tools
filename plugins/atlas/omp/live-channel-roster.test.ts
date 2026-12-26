// The registry the real scripts/atlas_todo.py writes is the one the panels read: a lead finds its own channel and the
// workers in it, in a repo with a branch and in a folder without one, and a second lead's workers stay out.
import { expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, realpathSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { leadChannel, leadName, sessionMembers } from "../mod/ui/workers";
import { DiskFiles } from "./live";

const SCRIPTS = join(import.meta.dir, "..", "scripts");

/** A repo dir named `folder`, git-initialised or not, with the lead channel opened by the real script (lead `lead-104043`, two subagents). */
function scenario(folder: string, git: boolean): { root: string; cleanup: () => void } {
	const base = mkdtempSync(join(tmpdir(), "live-channel-"));
	const root = join(realpathSync(base), folder);
	mkdirSync(join(root, ".atlas", ".run"), { recursive: true });
	if (git) spawnSync("git", ["init", "-q", "-b", "main"], { cwd: root });
	const py = [
		"import sys; sys.path.insert(0, sys.argv[1]); import atlas_todo",
		"atlas_todo.open_lead_channel(sys.argv[2], 'lead-104043', ['alpha-explorer', 'beta-explorer'])",
	].join("\n");
	const run = spawnSync("python3", ["-c", py, SCRIPTS, root], { cwd: root, encoding: "utf8", env: { ...process.env, ATLAS_LEAD_NAME: "", ATLAS_WORKER_NAME: "", ATLAS_CHANNEL: "" } });
	if (run.status !== 0) throw new Error(`atlas_todo.open_lead_channel failed: ${run.stderr}`);
	return { root, cleanup: () => rmSync(base, { recursive: true, force: true }) };
}

for (const git of [true, false])
	test(`${git ? "a repo with a branch" : "a folder without git"}: the lead's channel and its workers`, () => {
		const { root, cleanup } = scenario("lc-shop", git);
		try {
			const files = new DiskFiles();
			const run = join(root, ".atlas", ".run");
			const lead = leadName("104043-session", {});
			expect(lead).toBe("lead-104043");
			expect(leadChannel(files, run, lead)).toBe(`${git ? "lc-shop@main" : "lc-shop"}/lead-104043`);
			expect(sessionMembers(files, run, lead).map((m) => m.name).sort()).toEqual(["alpha-explorer", "beta-explorer"]);
			expect(sessionMembers(files, run, "lead-ffffff")).toEqual([]);
		} finally {
			cleanup();
		}
	});
