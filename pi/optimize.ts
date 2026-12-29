// "Optimize", in the bar under the prompt: the model in use rewrites what is in the prompt box, and nothing is sent.
import { basename } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { board } from "./kit.ts";
import { textOf } from "./rows.ts";
import { stripEscapes } from "./strip-escapes.ts";

/** Shorter than this there is nothing to rework. */
const ENOUGH = 50;
const ASK_MS = 90_000;
const TALK = 4; // messages of the conversation that go along
const SAID = 1200; // characters of each

/** A slash command or a shell line, not a request. A path has a second slash. */
const COMMAND = /^\s*(?:!|\/[^\s/]*(?:\s|$))/;

export function requestFor(draft: string, about: { project: string; files: readonly string[]; talk: readonly any[] }): string {
	const talk = about.talk
		.filter((m) => m?.role === "user" || m?.role === "assistant")
		.map((m) => ({ who: m.role === "user" ? "User" : "Agent", said: textOf(m.content).trim() }))
		.filter((m) => m.said)
		.slice(-TALK)
		.map((m) => `${m.who}: ${m.said.length > SAID ? `...${m.said.slice(-SAID)}` : m.said}`);
	return `Rewrite the draft below into the best prompt for a coding agent that works in the project "${about.project}". Do not answer it and do not do the work: your whole reply replaces the draft in the user's prompt box.

Rules:
- Keep what the user wants, all of it. Add no feature, requirement, file name or fact that is not in the draft or the background.
- Keep paths, names, commands, code, URLs, @mentions, pasted text and quoted words exactly as they are.
- Lead with the goal. Then what matters for it: where it is, what is wrong or wanted, limits, and how to tell that it is done, as far as the draft or the background says so.
- Use the background only to say what "it" or "that" in the draft means. Where it does not, leave the user's words. The agent knows which project it is in, so do not name it.
- Fix spelling and grammar, cut repetition and filler, and put several requests in a short list. A simple request stays short.
- Write as the user, in the draft's language and plain words. No heading, preamble, quotes or code fence around the result.

<background>
${[about.files.length ? `Files changed in this session: ${about.files.slice(0, 20).join(", ")}` : "", ...talk].filter(Boolean).join("\n\n") || "Nothing has happened in this session yet."}
</background>

<draft>
${draft}
</draft>`;
}

/** The prompt without the wrapping some models put around it. */
export function cleaned(reply: string, draft: string): string {
	let text = stripEscapes(reply).replace(/[\x00-\x08\x0b-\x1f\x7f]/g, "").trim();
	text = /^<(prompt|draft)>\s*([\s\S]*?)\s*<\/\1>$/.exec(text)?.[2] ?? text;
	if (!draft.trimStart().startsWith("```")) text = /^```\w*\n([\s\S]*?)\n```$/.exec(text)?.[1] ?? text;
	return text.trim();
}

export function optimizer(ctx: ExtensionContext, pi: Pick<ExtensionAPI, "appendUsage">, redraw: () => void) {
	let running: AbortController | undefined;

	async function rework(mine: AbortController): Promise<string | undefined> {
		const draft = ctx.ui.getEditorText();
		const talk = ctx.sessionManager.getBranch().flatMap((e: any) => (e?.type === "message" ? [e.message] : []));
		const text = requestFor(draft, { project: basename(ctx.cwd), files: board().proof.files, talk });
		const reply = await ctx.modelRegistry
			.streamSimple(ctx.model!, { messages: [{ role: "user", content: [{ type: "text", text }], timestamp: Date.now() }] }, { cacheRetention: "none", reasoning: "low", signal: AbortSignal.any([mine.signal, AbortSignal.timeout(ASK_MS)]) })
			.result();
		try {
			pi.appendUsage({ kind: "atlas-optimize", provider: reply.provider, model: reply.model, usage: reply.usage });
		} catch {
			// the footer's totals only
		}
		if (mine.signal.aborted) return;
		// only a whole answer may take the place of what was typed
		if (reply.stopReason !== "stop") return `Not optimized: ${reply.errorMessage ?? (reply.stopReason === "length" ? "the prompt is too long" : reply.stopReason)}`;
		const better = cleaned(textOf(reply.content), draft);
		if (!better || COMMAND.test(better)) return "Not optimized: the model gave no usable prompt";
		if (ctx.ui.getEditorText() !== draft) return "Not optimized: the prompt changed in the meantime";
		ctx.ui.setEditorText(better);
		return "Prompt optimized. Undo (ctrl+-) brings yours back.";
	}

	function start() {
		const mine = (running = new AbortController());
		redraw();
		void rework(mine)
			.catch((error) => `Not optimized: ${error?.message ?? error}`)
			.then((said) => {
				if (said && !mine.signal.aborted) ctx.ui.notify(said, said.startsWith("Not") ? "warning" : "info");
			})
			.finally(() => {
				if (running === mine) running = undefined;
				redraw();
			})
			.catch(() => {}); // the session is gone
	}
	function stop() {
		running?.abort();
		running = undefined;
		redraw();
	}

	return {
		/** The button for the bar now, or undefined while there is too little to work on. */
		button(): { label: string; act: () => void } | undefined {
			if (knobOff("ATLAS_PI_OPTIMIZE")) return;
			if (running) return { label: "Stop optimizing", act: stop };
			const text = ctx.ui.getEditorText();
			return ctx.model && !COMMAND.test(text) && text.trim().length >= ENOUGH ? { label: "Optimize", act: start } : undefined;
		},
		stop,
	};
}
