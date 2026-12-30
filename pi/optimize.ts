// "Optimize", the first button under the prompt: the model in use rewrites what is in
// the prompt box, in one call, with the project's own file names. Nothing is sent.
// While the new words stand there untouched the same button brings the old ones back.
import { basename } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { SPIN_MS } from "../plugins/atlas/mod/ui/line.ts";
import { errorOf } from "../plugins/atlas/mod/ui/sources.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { flat as textOf } from "./claude-shape.ts";
import { board } from "./kit.ts";
import { likely, projectAt, unknownPaths } from "./optimize-files.ts";
import { RULES, requestFor } from "./optimize-rules.ts";
import { stripEscapes } from "./strip-escapes.ts";

/** Characters: shorter than this there is nothing to rework. */
const LEAST = 8;
const ASK_MS = 60_000;

/** A slash command or a shell line, not a request. A path has a second slash. */
const COMMAND = /^\s*(?:!|\/[^\s/]*(?:\s|$))/;

/** The prompt without the wrapping some models put around it. */
export function cleaned(reply: string, draft: string): string {
	let text = stripEscapes(reply).replace(/[\x00-\x08\x0b-\x1f\x7f]/g, "").trim();
	text = /^<(prompt|draft)>\s*([\s\S]*?)\s*<\/\1>$/.exec(text)?.[2] ?? text;
	if (!draft.trimStart().startsWith("```")) text = /^(`{3,})\w*\n([\s\S]*?)\n\1$/.exec(text)?.[2] ?? text;
	// "Sure, here is the improved prompt:" is said to the owner, not to the agent
	text = /^(?:sure|certainly|of course|okay|ok|here(?:'s| is| you go))\b[^\n]*:[ \t]*\n+([\s\S]+)$/i.exec(text)?.[1] ?? text;
	return text.trim();
}
const REFUSED = /^(?:i(?:'|’)?m sorry|sorry,|i (?:can(?:no|'|’)t|am unable|won(?:'|’)t))/i;
/** What the owner put in on purpose and the new words leave out: a file, a link, or most of a long paste. */
export function lost(draft: string, better: string): string | undefined {
	const named = draft.match(/(?<![\w.])@[\w./-]*\w|https?:\/\/[^\s)>"']*[^\s)>"'.,;:]/g) ?? [];
	const gone = named.find((n) => !better.includes(n));
	return gone ?? (draft.length > 2000 && better.length < draft.length / 2 ? "part of what you pasted" : undefined);
}

/** Two words say something that can be said better; one does not. */
const enough = (text: string) => text.trim().length >= LEAST && /\S\s+\S/.test(text.trim());
/** Pi's prompt box changes tabs and line ends, so two texts are compared as it would keep them. */
const same = (a: string, b: string) => a.replace(/\r\n?/g, "\n").replace(/\t/g, "    ") === b.replace(/\r\n?/g, "\n").replace(/\t/g, "    ");
const EMPTY = "Type what you want first. Optimize then rewrites it in place, and nothing is sent.";

/** What the bar under the prompt shows for it. `state` says how loud. */
export interface OptimizeButton {
	label: string;
	state: "idle" | "ready" | "busy" | "undo";
	act: () => void;
}

export function optimizer(ctx: ExtensionContext, pi: Pick<ExtensionAPI, "appendUsage">, redraw: () => void) {
	let running: AbortController | undefined;
	/** The owner's own words, while the box still holds what took their place. */
	let before: { draft: string; better: string } | undefined;
	let spin: ReturnType<typeof setInterval> | undefined;

	async function rework(mine: AbortController, draft: string, origin?: string): Promise<string | undefined> {
		const talk = ctx.sessionManager.getBranch().flatMap((e: any) => (e?.type === "message" ? [e.message] : []));
		const project = await projectAt(ctx.cwd);
		if (mine.signal.aborted) return;
		const request = requestFor(draft, { project: basename(project.cwd), from: project.from, likely: likely(draft, project.files), files: board().proof.files, talk });
		const late = AbortSignal.timeout(ASK_MS);
		// one call a click, and the least effort: every round and every thought is money and waiting
		const reply = await ctx.modelRegistry.streamSimple(ctx.model!, { systemPrompt: RULES, messages: [{ role: "user", content: [{ type: "text", text: request }], timestamp: Date.now() }] }, { reasoning: "low", signal: AbortSignal.any([mine.signal, late]) }).result();
		try {
			pi.appendUsage({ kind: "atlas-optimize", provider: reply.provider, model: reply.model, usage: reply.usage });
		} catch {
			// the footer's totals only
		}
		if (mine.signal.aborted) return;
		// only a whole answer may take the place of what was typed
		if (reply.stopReason !== "stop") return `Not optimized: ${late.aborted ? "the model took too long" : reply.stopReason === "length" ? "the prompt is too long" : errorOf(reply.errorMessage ?? "") || "the model gave no answer"}`;
		const better = cleaned(textOf(reply.content), draft);
		if (!better || COMMAND.test(better)) return "Not optimized: the model gave no usable prompt";
		if (REFUSED.test(better) && !REFUSED.test(draft.trim())) return "Not optimized: the model would not rewrite this";
		const gone = lost(draft, better);
		if (gone) return `Not optimized: the new prompt left out ${gone}`;
		const now = ctx.ui.getEditorText();
		if (!same(now, draft)) return now.trim() ? "Not optimized: you changed the prompt in the meantime" : undefined; // sent or cleared
		if (same(better, draft)) return "The prompt is good as it is.";
		ctx.ui.setEditorText(better);
		before = { draft: origin ?? draft, better };
		// otherwise nothing: the new words are in front of the owner, and the button says Undo
		const unknown = unknownPaths(better, request, project);
		return unknown.length ? `Check the new prompt: the project has no ${unknown.join(", ")}` : undefined;
	}

	function start() {
		if (running) return;
		const draft = ctx.ui.getEditorText();
		if (COMMAND.test(draft) || !enough(draft)) return ctx.ui.notify(COMMAND.test(draft) ? "A command is run as it is: there is nothing to optimize." : draft.trim() ? "That is too short to optimize. Say what you want in a few words." : EMPTY, "info");
		if (!ctx.model) return ctx.ui.notify("Not optimized: no model is selected", "warning");
		const mine = (running = new AbortController());
		// a second round on its own result still goes back to the owner's words, also when it comes to nothing
		const origin = before && same(draft, before.better) ? before.draft : undefined;
		spin = setInterval(redraw, SPIN_MS);
		(spin as { unref?(): void }).unref?.();
		redraw();
		void rework(mine, draft, origin)
			.catch((error) => `Not optimized: ${errorOf(String(error?.message ?? error))}`)
			.then((said) => {
				if (said && !mine.signal.aborted) ctx.ui.notify(said, /^(?:Not|Check) /.test(said) ? "warning" : "info");
			})
			.finally(() => {
				if (running === mine) stop();
				redraw();
			})
			.catch(() => {}); // the session is gone
	}
	function stop() {
		clearInterval(spin);
		running?.abort();
		running = undefined;
		redraw();
	}
	/** The owner's own words are kept until the prompt is sent or emptied. */
	function undo() {
		const draft = before?.draft;
		before = undefined;
		if (draft !== undefined) ctx.ui.setEditorText(draft);
		redraw();
	}

	/** Another request takes the box, so the words kept for the last one go. */
	function take(words: string) {
		if (!words) return;
		before = undefined;
		ctx.ui.setEditorText(words);
	}

	const it = {
		/** The button for the bar now; undefined only when it is switched off. */
		button(): OptimizeButton | undefined {
			if (knobOff("ATLAS_PI_OPTIMIZE")) return;
			if (running) return { label: "Stop optimizing", state: "busy", act: stop };
			const text = ctx.ui.getEditorText();
			if (before && !text.trim()) before = undefined;
			if (before && same(text, before.better)) return { label: "Undo optimize", state: "undo", act: undo };
			return { label: "Optimize", state: !COMMAND.test(text) && enough(text) ? "ready" : "idle", act: start };
		},
		/** Beside it once the new words were changed: back to the owner's first ones. */
		original(): OptimizeButton | undefined {
			if (knobOff("ATLAS_PI_OPTIMIZE") || running || !before) return;
			const text = ctx.ui.getEditorText();
			return text.trim() && !same(text, before.better) ? { label: "My first words", state: "undo", act: undo } : undefined;
		},
		/** The same from the keyboard: starts, or stops what runs. With words of its own those go into the box first. */
		run(words = "") {
			if (knobOff("ATLAS_PI_OPTIMIZE")) return;
			const goOn = !running || words.trim();
			stop();
			take(words.trim());
			if (goOn) start();
		},
		stop() {
			stop();
			if (here === it) here = undefined;
		},
	};
	here = it;
	return it;
}
let here: { run(words?: string): void } | undefined;

/** `/optimize <words>` and the shortcut do what the button does. */
export function registerOptimize(pi: Partial<Pick<ExtensionAPI, "registerCommand" | "registerShortcut">>) {
	if (knobOff("ATLAS_PI_OPTIMIZE")) return;
	pi.registerCommand?.("optimize", { description: "Rewrite a request into a better prompt; nothing is sent (<your request>)", handler: async (words) => here?.run(words) });
	pi.registerShortcut?.("ctrl+alt+o", { description: "Optimize what is in the prompt", handler: async () => here?.run() });
}
