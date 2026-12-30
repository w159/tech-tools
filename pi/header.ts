// The lead's header line in Pi's transcript: where the work stands as a badge (badge.ts), and what the reply says about it.
// Pi's Markdown transformer changes what is shown, never the stored message, the model's context or the Stop gate.
// ATLAS_HEADER=off or NO_COLOR skips it. Reading the line is the shared mod/ui/header.ts.
import { type Header, headerOf } from "../plugins/atlas/mod/ui/header.ts";
import { badge, type Kind } from "./badge.ts";
import { paint, row, type Segment } from "./kit.ts";

type Env = Record<string, string | undefined>;

/** The phase of a header line as a full badge. A reply that is blocked on a question is the person's turn. */
export function labelOf(h: Header, small = false): Segment {
	const asks = h.phase.id === "blocked" && /\?|DECISION NEEDED/.test(h.rest);
	return badge(asks ? "waiting" : (h.phase.id as Kind), { solid: true, small });
}

const drawn = (label: Segment) => row([label], 200, (text) => text.length).line;
/** The start of a header line that is still being written. */
const COMING = /^\s*\*{0,2}(?:A(?:T(?:L(?:A(?:S\b.*)?)?)?)?)?$/;
/** Blank lines at the start, which would stand between the badge and the words. */
const trimmed = (text: string) => text.replace(/^(?:[ \t]*\n)*/, "");
/** Nothing is said yet, or it may still become a header line. */
const waits = (said: string, streaming: boolean) => !said.trim() || (streaming && COMING.test(said.split("\n")[0]!));
/** A reply without a header line gets a badge too, so that every answer begins the same way. */
export function paintReply(markdown: string, streaming = false): string {
	if (headerOf(markdown)) return paintHeader(markdown);
	const said = trimmed(markdown);
	return waits(said, streaming) ? markdown : `${drawn(badge("reply", { solid: true }))}\n\n${said}`;
}

const besideBadge = (text: string, style: Parameters<typeof paint>[1]) => (text ? `  ${paint(text, style)}` : "");
/** The markdown with its header line drawn; any other text unchanged. */
export function paintHeader(markdown: string): string {
	const h = headerOf(markdown);
	if (!h) return markdown;
	const line = `${drawn(labelOf(h))}${besideBadge(h.count ?? "", { ink: "sub" })}${besideBadge(h.state, { ink: "text", bold: true })}`;
	// Its own paragraph: a body line straight under the header would otherwise join it.
	const rest = trimmed(h.rest);
	return `${line}${rest ? `\n\n${rest}` : ""}`;
}

export function registerHeader(
	pi: { registerMarkdownTransformer(fn: (markdown: string, ctx: { messageType: string; isStreaming?: boolean }) => string, options?: { messageTypes?: "assistant"[] }): void },
	env: Env = process.env,
) {
	// Pi before the Markdown transformer API: no header paint
	if ((env.ATLAS_HEADER ?? "").toLowerCase() === "off" || env.NO_COLOR || typeof pi.registerMarkdownTransformer !== "function") return;
	pi.registerMarkdownTransformer((markdown, at) => paintReply(markdown, at?.isStreaming), { messageTypes: ["assistant"] });
}
