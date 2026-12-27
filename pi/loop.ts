// Atlas loops on Pi, which has none of its own: /atlas-loop and the turns of its rounds. What happens next is decided by
// plugins/atlas/scripts/atlas_rounds.py; a round reaches the model as a message of Atlas, never as the owner's words.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { LOOP, LOOP_HELP, type LoopDriver, loopWords, nodeLoop } from "../plugins/atlas/omp/loop.ts";
import { textOf } from "./rows.ts";

export class Loops {
	#driver: LoopDriver | undefined;
	#ctx: ExtensionContext | undefined;
	#reply = "";
	#error = "";

	constructor(pi: ExtensionAPI, changed: () => void) {
		// A loop needs a session that stays open: print and JSON mode end with their one prompt.
		const stays = (ctx: ExtensionContext) => ctx.mode === "tui" || ctx.mode === "rpc";
		const of = (ctx: ExtensionContext): LoopDriver => {
			this.#ctx = ctx;
			return (this.#driver ??= nodeLoop({
				cwd: ctx.cwd,
				session: ctx.sessionManager.getSessionId(),
				idle: () => ctx.isIdle(),
				abort: () => ctx.abort(),
				send: (text) => pi.sendMessage({ customType: LOOP, content: text, display: true }, { triggerTurn: true, deliverAs: "followUp" }),
				changed,
			}));
		};
		pi.on("session_start", async (_e, ctx) => {
			this.#driver = undefined;
			if (stays(ctx)) void of(ctx).open();
		});
		pi.on("agent_start", async () => {
			this.#error = this.#reply = "";
		});
		pi.on("message_start", async (e) => {
			if (e.message.role === "custom" && e.message.customType === LOOP) this.#driver?.began();
		});
		pi.on("message_end", async (e) => {
			if (e.message.role !== "assistant") return;
			this.#reply = textOf(e.message.content);
			this.#error = e.message.stopReason === "error" ? e.message.errorMessage || "the provider returned an error" : "";
		});
		pi.on("agent_settled", async (e, ctx) => {
			// not awaited: Pi settles first, then the check runs and the next round is sent
			if (stays(ctx)) void of(ctx).settled({ reply: this.#reply, aborted: e.aborted, error: this.#error });
		});
		pi.on("session_shutdown", async () => {
			await this.#driver?.close();
			this.#driver = undefined;
		});
		pi.registerCommand(LOOP, {
			description: LOOP_HELP,
			getArgumentCompletions: loopWords,
			handler: async (args, ctx) => {
				if (stays(ctx)) await this.say(args, of(ctx));
			},
		});
	}
	/** A typed line or a pressed chip. */
	async say(raw: string, driver = this.#driver): Promise<void> {
		const said = await driver?.command(raw);
		if (said) this.#ctx?.ui.notify(said, "info");
	}
}
