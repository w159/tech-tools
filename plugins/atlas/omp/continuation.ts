/**
 * Whether the turn that starts is omp going on by itself (a refused Stop, a retry, a worker's result that wakes the lead)
 * or a new prompt. omp fires `before_agent_start` for both, with the refusal's text as the prompt; the `agent_end` before
 * it says `willContinue`. What is counted or kept per prompt must survive a continuation.
 */
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";

/** Ask the returned function inside a `before_agent_start` handler: true for a continuation. */
export function continuations(pi: Pick<ExtensionAPI, "on">): () => boolean {
	let goesOn = false;
	pi.on("agent_end", (event) => {
		goesOn = (event as { willContinue?: unknown } | undefined)?.willContinue === true;
	});
	return () => goesOn;
}
