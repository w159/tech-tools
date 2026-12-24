import { afterAll, afterEach, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { current, type Live, startLive, stopLive, subscribe } from "./live";

const repo = resolve(import.meta.dir, "..");
const temp = mkdtempSync(join(tmpdir(), "atlas-pi-live-"));
const work = join(temp, "project");
const saved = { ...process.env };
Object.assign(process.env, { HOME: join(temp, "home"), ATLAS_HOME: join(temp, "atlas-home") });
delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PROJECT_ROOT;
mkdirSync(join(work, "docs"), { recursive: true });
execFileSync("python3", [join(repo, "plugins/atlas/scripts/atlas_todo.py"), "set", JSON.stringify([{ content: "[implement] poll the board", status: "in_progress" }]), "--session", "s1", "--root", work], { env: { ...process.env } });

afterEach(stopLive);
afterAll(() => {
	process.env = saved;
	rmSync(temp, { recursive: true, force: true });
});

const context = (mode = "tui", session = "s1") =>
	({ mode, cwd: work, sessionManager: { getSessionId: () => session }, getContextUsage: () => ({ percent: 12 }) }) as any;

const next = () =>
	new Promise<Live>((done) => {
		const off = subscribe((s) => {
			off();
			done(s);
		});
	});

test("publishes the board and context use to subscribers", async () => {
	const first = next();
	startLive(context());
	const snap = await first;
	expect(snap.todos.map((t) => t.content).join()).toContain("poll the board");
	expect(snap.contextPct).toBe(12);
	expect(current()).toBe(snap);
});

test("one loop per session: a second start adds no reads", async () => {
	let count = 0;
	const off = subscribe(() => count++);
	const ctx = context();
	startLive(ctx);
	startLive(ctx);
	await Bun.sleep(800);
	off();
	expect(count).toBe(1);
});

test("stop drops the snapshot and ends the polling", async () => {
	const first = next();
	startLive(context());
	await first;
	let count = 0;
	const off = subscribe(() => count++);
	stopLive();
	await Bun.sleep(1800);
	off();
	expect(count).toBe(0);
	expect(current()).toBeUndefined();
});

test.each(["print", "json", "rpc", "worker"])("no polling in %s", async (mode) => {
	if (mode === "worker") process.env.ATLAS_PI_WORKER = "1";
	let count = 0;
	const off = subscribe(() => count++);
	startLive(context(mode === "worker" ? "tui" : mode));
	delete process.env.ATLAS_PI_WORKER;
	await Bun.sleep(300);
	off();
	expect(count).toBe(0);
});

test("a subscriber that throws does not starve the others", async () => {
	const off = subscribe(() => {
		throw new Error("boom");
	});
	const second = next();
	startLive(context());
	expect((await second).sessionId).toBe("s1");
	off();
});

test("outside an atlas project git runs once, not on every poll", async () => {
	const bare = join(temp, "bare");
	const bin = join(temp, "bin");
	const log = join(temp, "git-calls");
	mkdirSync(bare);
	mkdirSync(bin);
	writeFileSync(join(bin, "git"), `#!/bin/sh\necho x >> '${log}'\necho main\n`, { mode: 0o755 });
	const path = process.env.PATH;
	process.env.PATH = `${bin}:${path}`;
	try {
		let polls = 0;
		const off = subscribe(() => polls++);
		startLive({ ...context(), cwd: bare });
		await Bun.sleep(3500);
		off();
		expect(polls).toBeGreaterThan(1);
		expect(readFileSync(log, "utf8")).toBe("x\n");
	} finally {
		process.env.PATH = path;
	}
}, 10_000);
