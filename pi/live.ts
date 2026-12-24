// One shared, read-only poller of the atlas state on disk, for every Pi UI module.
// The builder is the mod's own (mod/data/snapshot.ts); only the file access is ours.
import { execFile } from "node:child_process";
import { readdir, readFile, stat } from "node:fs/promises";
import { basename } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { FsLike } from "../plugins/atlas/mod/contract.ts";
import { boardRoot } from "../plugins/atlas/mod/data/root.ts";
import { SnapshotBuilder } from "../plugins/atlas/mod/data/snapshot.ts";
import type { LiveSnapshot } from "../plugins/atlas/mod/orchestra-types.ts";

export type Live = LiveSnapshot;

const POLL_MS = 1500;
const PLUGIN = fileURLToPath(new URL("../plugins/atlas", import.meta.url));

const fs: FsLike = {
	read: (path) => readFile(path, "utf8").catch(() => undefined),
	stat: (path) => stat(path).then((s) => ({ size: s.size, mtimeMs: s.mtimeMs }), () => undefined),
	exists: (path) => stat(path).then(() => true, () => false),
	list: (path) => readdir(path).catch(() => []),
};

const branchOf = (cwd: string) =>
	new Promise<string>((done) => {
		execFile("git", ["rev-parse", "--abbrev-ref", "HEAD"], { cwd, timeout: 3000 }, (error, out) => done(error ? "" : out.trim()));
	});

const subscribers = new Set<(s: Live) => void>();
const failureSubscribers = new Set<() => void>();
let snapshot: Live | undefined;
/** Set while polls fail: when the last good read was (or the loop began), and why the latest one failed. */
let stale: { since: number; reason: string } | undefined;
/** The running poll loop; a new object per session, so a late read from the old one is dropped. */
let loop: { session: string; timer?: ReturnType<typeof setTimeout> } | undefined;

export function current(): Live | undefined {
	return snapshot;
}

export function staleness() {
	return stale;
}

/** `cb` is called on every good poll, `failed` on every failed one. Subscriptions outlive sessions; call the result to drop one. */
export function subscribe(cb: (s: Live) => void, failed?: () => void): () => void {
	subscribers.add(cb);
	if (failed) failureSubscribers.add(failed);
	return () => {
		subscribers.delete(cb);
		if (failed) failureSubscribers.delete(failed);
	};
}

export function stopLive(): void {
	clearTimeout(loop?.timer);
	loop = undefined;
	snapshot = undefined;
	stale = undefined;
}

const percentOf = (usage: ReturnType<ExtensionContext["getContextUsage"]>) => usage?.percent ?? null;

function contextPctOf(ctx: ExtensionContext): number | null {
	try {
		return percentOf(ctx.getContextUsage?.());
	} catch {
		// a replaced session's ctx throws; the loop is about to be stopped
		return null;
	}
}

function notify<A extends unknown[]>(listeners: Set<(...args: A) => void>, ...args: A): void {
	for (const cb of listeners) {
		try {
			cb(...args);
		} catch {
			// one subscriber's drawing error must not stop the others
		}
	}
}

const pollable = (ctx: ExtensionContext) => ctx.mode === "tui" && !process.env.ATLAS_PI_WORKER;

/** Starts the poller in the TUI only. Safe to call again for the same session. */
export function startLive(ctx: ExtensionContext): void {
	if (!pollable(ctx)) return;
	const session = ctx.sessionManager.getSessionId();
	if (loop?.session === session) return;
	stopLive();
	const mine: NonNullable<typeof loop> = (loop = { session });
	const { cwd } = ctx;
	let builder: SnapshotBuilder | undefined;
	let rootless = false;
	let goodAt = Date.now();
	const env = { ATLAS_PROJECT_ROOT: process.env.ATLAS_PROJECT_ROOT };
	// Once per session: a new builder must not spawn git again.
	let branch: Promise<string> | undefined;
	const newBuilder = async () => {
		const next = new SnapshotBuilder(fs, PLUGIN);
		await next.init(cwd, env, session, basename(cwd), await (branch ??= branchOf(cwd)));
		return next;
	};
	const publish = (built: Live) => {
		rootless = !built.root;
		goodAt = Date.now();
		stale = undefined;
		snapshot = built;
		notify(subscribers, built);
	};
	const refresh = async () => {
		// Looking for a root is cheap; loading a whole builder is not, so do that only once one appears.
		if (rootless && (await boardRoot(fs, cwd, env))) builder = undefined;
		builder ??= await newBuilder();
		if (loop !== mine) return;
		const built = await builder.build({ headerPhase: null, taskAgents: [], usage: { contextPct: contextPctOf(ctx) }, now: Date.now() });
		if (loop !== mine) return;
		publish(built);
	};
	// The next read is scheduled when this one ends, so two never overlap.
	const poll = async () => {
		try {
			await refresh();
		} catch (error) {
			// unreadable state: say so, and try again next time
			if (loop !== mine) return;
			stale = { since: goodAt, reason: error instanceof Error ? error.message : String(error) };
			notify(failureSubscribers);
		}
		if (loop !== mine) return;
		mine.timer = setTimeout(poll, POLL_MS);
		mine.timer.unref?.();
	};
	void poll();
}
