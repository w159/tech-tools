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

async function until(ok: () => boolean) {
	for (let i = 0; i < 400 && !ok(); i++) await Bun.sleep(20);
}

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

test("publishes the board to subscribers", async () => {
	const first = next();
	startLive(context());
	const snap = await first;
	expect(snap.todos.map((t) => t.content).join()).toContain("poll the board");
	expect(snap.phase).toBe("implement"); // no ledger yet: the plan names it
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
	stopLive();
	expect(current()).toBeUndefined();
	const seen: string[] = [];
	const off = subscribe((s) => seen.push(s.sessionId));
	// Two polls of a later loop span a whole period, in which a surviving old timer would have published.
	startLive(context("tui", "s2"));
	await until(() => seen.length >= 2);
	off();
	expect(seen.length).toBeGreaterThanOrEqual(2);
	expect(new Set(seen)).toEqual(new Set(["s2"]));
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

test("a board that cannot be read keeps the last good picture", async () => {
	const board = join(work, ".atlas/.run/todos.json");
	const good = readFileSync(board, "utf8");
	startLive(context());
	const seen = current();
	try {
		writeFileSync(board, "{ half a board");
		await Bun.sleep(1800);
		expect(current()).toBe(seen);
	} finally {
		writeFileSync(board, good);
	}
	await until(() => current() !== seen);
	expect(current()?.todos).toHaveLength(1);
}, 10_000);

test("a project that appears later is found", async () => {
	const later = join(temp, "later");
	mkdirSync(join(later, ".git"), { recursive: true });
	startLive({ ...context(), cwd: later });
	expect(current()?.todos).toEqual([]);
	mkdirSync(join(later, ".atlas/.run"), { recursive: true });
	writeFileSync(join(later, ".atlas/.run/todos.json"), JSON.stringify({ items: [{ id: "1", content: "a", status: "pending", session_id: "s1" }] }));
	await until(() => !!current()?.todos.length);
	expect(current()?.root).toBe(later);
}, 10_000);
