/**
 * Atlas loops on omp: /atlas-loop and the turns of its rounds, on the engine all three hosts share (loop.ts,
 * scripts/atlas_rounds.py). omp's own /loop and /goal stay as they are, and only one kind runs at a time. A round goes out
 * as an agent message of one line, with the full brief behind it, so it gets Atlas's context like any prompt but is never
 * taken for the owner's words. Main sessions with a terminal only.
 */
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { headOf } from "../mod/ui/loop-driver";
import { LOOP, LOOP_HELP, type LoopDriver, loopWords, nodeLoop } from "./loop";

interface Modes { goal?: { status?: string }; loop?: { status?: string } }
interface Ctx {
	cwd: string;
	hasUI?: boolean;
	agent?: { kind?: string };
	sessionManager?: { getSessionId?: () => unknown };
	sessionModes?: { getState(): Modes };
	isIdle?(): boolean;
	abort?(): void;
	ui?: { notify?(text: string, kind?: string): void };
}
const IDLE_WAIT_MS = 5000;

/** omp repeats by itself already: two loops would answer each other. */
export function ownLoop(state: Modes | undefined): string | undefined {
	const on = (["loop", "goal"] as const).find((m) => state?.[m]?.status === "active");
	return on ? `omp's own /${on} is running. End it first, then start the Atlas loop.` : undefined;
}
const textOf = (content: unknown): string => (typeof content === "string" ? content : Array.isArray(content) ? content.map((c) => (c?.type === "text" ? String(c.text ?? "") : "")).join("\n") : "");

export interface Loops {
	/** A pressed chip. */
	say(raw: string): Promise<void>;
}

export function registerLoops(pi: ExtensionAPI, changed: () => void, make: typeof nodeLoop = nodeLoop): Loops {
	let driver: LoopDriver | undefined;
	let session = "";
	let now: Ctx | undefined;
	let brief: string | undefined; // the full text of the round whose line was just sent
	let reply = "";
	let error = "";
	let aborted = false;

	const send = async (text: string): Promise<void> => {
		const ctx = now;
		// the turn before is still being put away when its end is reported
		for (let t = 0; t < IDLE_WAIT_MS && ctx?.isIdle?.() === false; t += 100) await new Promise((r) => setTimeout(r, 100));
		brief = text;
		(pi as unknown as { sendUserMessage(t: string, o: object): void }).sendUserMessage(headOf(text), { attribution: "agent", ...(ctx?.isIdle?.() === false ? { deliverAs: "followUp" } : {}) });
	};
	const of = (ctx: Ctx | undefined): LoopDriver | undefined => {
		if (!ctx?.cwd || ctx.agent?.kind !== "main" || ctx.hasUI === false || (process.env.ATLAS_WORKER_NAME ?? "").trim()) return undefined;
		now = ctx;
		const id = String(ctx.sessionManager?.getSessionId?.() ?? "").trim();
		if (driver && id === session) return driver;
		void driver?.close();
		session = id;
		return (driver = make({ cwd: ctx.cwd, session: id, idle: () => now?.isIdle?.() !== false, abort: () => now?.abort?.(), send, changed, taken: () => ownLoop(now?.sessionModes?.getState()) }));
	};
	const on = pi.on.bind(pi) as unknown as (event: string, handler: (event: any, ctx: Ctx) => unknown) => void;
	const guarded = (event: string, handler: (event: any, d: LoopDriver) => unknown) =>
		on(event, (e, ctx) => {
			try {
				const d = of(ctx);
				return d ? handler(e ?? {}, d) : undefined;
			} catch {
				return undefined;
			}
		});
	const open = (_e: unknown, d: LoopDriver): void => void d.open();

	guarded("session_start", open);
	guarded("session_switch", open);
	guarded("before_agent_start", (e, d) => {
		reply = error = "";
		aborted = false;
		if (!brief || e.prompt !== headOf(brief)) return undefined;
		const content = brief;
		brief = undefined;
		d.began();
		if (content === e.prompt) return undefined;
		return { message: { customType: LOOP, content, display: false, attribution: "agent" } };
	});
	guarded("message_end", (e) => {
		if (e.message?.role !== "assistant") return;
		reply = textOf(e.message.content);
		aborted = e.message.stopReason === "aborted";
		error = e.message.stopReason === "error" ? String(e.message.errorMessage || "the provider returned an error") : "";
	});
	guarded("agent_end", (e, d) => {
		if (e.willContinue) return; // a retry, a Stop gate's continuation, or a worker that is still out
		void d.settled({ reply, aborted, error });
	});
	on("session_shutdown", async (_e, ctx) => {
		if (ctx?.agent && ctx.agent.kind !== "main") return undefined;
		await driver?.close();
		driver = undefined;
		return undefined;
	});
	const say = async (raw: string, d = driver): Promise<void> => {
		const said = await d?.command(raw);
		if (said) now?.ui?.notify?.(said, "info");
	};
	(pi as Partial<ExtensionAPI>).registerCommand?.(LOOP, {
		description: LOOP_HELP,
		getArgumentCompletions: loopWords,
		handler: async (args: string, ctx: unknown) => say(args, of(ctx as Ctx)),
	} as never);
	return { say };
}
