/** The loop driver (mod/ui/loop-driver.ts) on Node, for Pi and omp: it runs scripts/atlas_rounds.py and waits with timers. */
import { existsSync } from "node:fs";
import { LoopDriver, type LoopHost, STEP_TIMEOUT_MS } from "../mod/ui/loop-driver";
import { fileId } from "../mod/ui/sources";
import { boardRoot } from "./board-root";
import { pluginScript } from "./plugin-path";
import { runCapture } from "./proc";

export { LOOP, LOOP_HELP, LoopDriver, roundOf } from "../mod/ui/loop-driver";

export type NodeLoop = Pick<LoopHost, "idle" | "send" | "abort" | "changed" | "taken"> & { cwd: string; session: string };
export function nodeLoop({ cwd, session, ...host }: NodeLoop): LoopDriver {
	const file = `${boardRoot(cwd, process.env)}/.atlas/.run/loops/${fileId(session)}.json`;
	return new LoopDriver({
		...host,
		run: async (verb, args) => (await runCapture(["python3", pluginScript("atlas_rounds.py"), verb, "--root", cwd, "--session", session, ...args], { timeoutMs: STEP_TIMEOUT_MS })).stdout,
		any: () => existsSync(file),
		now: Date.now,
		after: (ms, then) => {
			const timer = setTimeout(then, ms);
			timer.unref?.();
			return { cancel: () => clearTimeout(timer) };
		},
	});
}

/** The words the command completes; never the one already typed, or Enter would complete it instead of sending. */
export const loopWords = (prefix: string) => ["every 5m", "--until", "status", "pause", "resume", "stop"].filter((w) => w !== prefix && w.startsWith(prefix.trim())).map((value) => ({ value, label: value }));
