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
		// the age is the record's: a folder without one is not an atlas_agent run
		writeFileSync(join(dir, "run.json"), JSON.stringify({ id: "old-run", agent: "explorer", started: 1, done: true }));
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

test("pruning goes by the run record and keeps everything that is running or resumable", () => {
	const home = mkdtempSync(join(tmpdir(), "atlas-runs-"));
	const before = process.env.ATLAS_HOME;
	process.env.ATLAS_HOME = home;
	try {
		const old = Date.now() - 15 * 24 * 3600 * 1000;
		const make = (id: string, record?: object) => {
			const dir = join(runsDir("/some/project"), id);
			mkdirSync(join(dir, "session"), { recursive: true });
			writeFileSync(join(dir, "session", "s.jsonl"), "{}\n");
			if (record) writeFileSync(join(dir, "run.json"), JSON.stringify({ id, agent: "explorer", goal: "g", ...record }));
			utimesSync(dir, old / 1000, old / 1000);
			return dir;
		};
		const kept = [
			make("unfinished", { started: old, done: false }),
			make("tmux-seat"),
			make("finished-lately", { started: old, ended: Date.now(), done: true }),
			make("report-unread", { started: old, ended: old, done: true, delivered: false }),
		];
		const gone = make("finished-long-ago", { started: old, ended: old, done: true, delivered: true });
		createRun("/some/project", "explorer", "new-run", "Task: x", "system");
		expect(kept.map((dir) => existsSync(dir))).toEqual([true, true, true, true]);
		expect(existsSync(gone)).toBe(false);
	} finally {
		if (before === undefined) delete process.env.ATLAS_HOME;
		else process.env.ATLAS_HOME = before;
		rmSync(home, { recursive: true, force: true });
	}
});
