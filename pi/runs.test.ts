import { expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRun, findRuns, runsDir } from "./runs.ts";

test("looking up runs never deletes one", () => {
	const home = mkdtempSync(join(tmpdir(), "atlas-runs-"));
	const before = process.env.ATLAS_HOME;
	process.env.ATLAS_HOME = home;
	try {
		const dir = join(runsDir("/some/project"), "old-run");
		mkdirSync(dir, { recursive: true });
		writeFileSync(join(dir, "run.json"), JSON.stringify({ id: "old-run", agent: "explorer", started: 1, done: false }));
		const old = (Date.now() - 15 * 24 * 3600 * 1000) / 1000;
		utimesSync(dir, old, old);
		findRuns("/some/project");
		expect(existsSync(dir)).toBe(true);
	} finally {
		if (before === undefined) delete process.env.ATLAS_HOME;
		else process.env.ATLAS_HOME = before;
		rmSync(home, { recursive: true, force: true });
	}
});

test("starting a run prunes the ones older than 14 days", () => {
	const home = mkdtempSync(join(tmpdir(), "atlas-runs-"));
	const before = process.env.ATLAS_HOME;
	process.env.ATLAS_HOME = home;
	try {
		const dir = join(runsDir("/some/project"), "old-run");
		mkdirSync(dir, { recursive: true });
		const old = (Date.now() - 15 * 24 * 3600 * 1000) / 1000;
		utimesSync(dir, old, old);
		createRun("/some/project", "explorer", "new-run", "Task: x", "system");
		expect(existsSync(dir)).toBe(false);
		expect(findRuns("/some/project").map((r) => r.id)).toEqual(["new-run"]);
	} finally {
		if (before === undefined) delete process.env.ATLAS_HOME;
		else process.env.ATLAS_HOME = before;
		rmSync(home, { recursive: true, force: true });
	}
});
