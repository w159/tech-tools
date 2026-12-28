// One shared, read-only poller of the atlas state on disk, for every Pi UI module: the plan, the phase and the seats at
// work. The readers are the ones the shared board uses (plugins/atlas/mod/ui), so both say the same.
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import { ownPlan, planPhase, type TodoItem } from "../plugins/atlas/mod/ui/plan.ts";
import { fileId, ledgerOf } from "../plugins/atlas/mod/ui/sources.ts";
import { leadName, sessionMembers } from "../plugins/atlas/mod/ui/workers.ts";
import { boardRoot } from "../plugins/atlas/omp/board-root.ts";
import { DiskFiles } from "../plugins/atlas/omp/live.ts";

export interface Live {
	root: string;
	sessionId: string;
	/** Empty until the ledger or the plan names one. */
	phase: string;
	todos: TodoItem[];
	/** Names of the workers that run now. */
	seats: string[];
}

const POLL_MS = 1500;

const subscribers = new Set<(s: Live) => void>();
let snapshot: Live | undefined;
let loop: { session: string; timer: ReturnType<typeof setInterval> } | undefined;

export function current(): Live | undefined {
	return snapshot;
}

/** `cb` is called on every poll. Subscriptions outlive sessions; call the result to drop one. */
export function subscribe(cb: (s: Live) => void): () => void {
	subscribers.add(cb);
	return () => void subscribers.delete(cb);
}

export function stopLive(): void {
	clearInterval(loop?.timer);
	loop = undefined;
	snapshot = undefined;
}

function read(files: DiskFiles, cwd: string, session: string): Live {
	const root = boardRoot(cwd, process.env);
	const run = `${root}/.atlas/.run`;
	const items = JSON.parse(files.text(`${run}/todos.json`) || "{}").items;
	const todos = ownPlan<TodoItem>((Array.isArray(items) ? items : []).filter((i) => i && !i.archived), session);
	const seats = sessionMembers(files, run, leadName(session, process.env)).filter((m) => m.ended === undefined && m.exit === undefined);
	return { root, sessionId: session, phase: ledgerOf(files.text(`${run}/phase/${fileId(session)}.json`)).phase ?? planPhase(todos) ?? "", todos, seats: seats.map((m) => m.name) };
}

/** Starts the poller in the TUI only. Safe to call again for the same session. */
export function startLive(ctx: ExtensionContext): void {
	if (ctx.mode !== "tui" || process.env.ATLAS_PI_WORKER) return;
	const session = ctx.sessionManager.getSessionId();
	if (loop?.session === session) return;
	stopLive();
	const { cwd } = ctx;
	const files = new DiskFiles();
	const poll = () => {
		try {
			snapshot = read(files, cwd, session);
		} catch {
			return; // a half-written board: the last good picture stays
		}
		for (const cb of [...subscribers]) {
			try {
				cb(snapshot);
			} catch {
				// one subscriber's drawing error must not stop the others
			}
		}
	};
	loop = { session, timer: setInterval(poll, POLL_MS) };
	loop.timer.unref?.();
	poll();
}
