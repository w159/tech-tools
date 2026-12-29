// The lead's header line in Pi's transcript: where the work stands as a small label, and what the reply says about it.
// Pi's Markdown transformer changes what is shown, never the stored message, the model's context or the Stop gate.
// ATLAS_HEADER=off or NO_COLOR skips it. Reading the line is the shared mod/ui/header.ts.
import { headerOf } from "../plugins/atlas/mod/ui/header.ts";
import { button, paint, row, type Button } from "./kit.ts";

type Env = Record<string, string | undefined>;

const MARK: Record<string, [mark: string, kind: Button]> = { done: ["✓ ", "ok"], blocked: ["▲ ", "warn"] };

/** The markdown with its header line drawn; any other text unchanged. */
export function paintHeader(markdown: string): string {
	const h = headerOf(markdown);
	if (!h) return markdown;
	// a reply that is blocked on a question says so in the words of the side panel
	const asks = h.phase.id === "blocked" && h.rest.includes("?");
	const [mark, kind] = asks ? ["◆ ", "warn" as Button] : (MARK[h.phase.id] ?? ["", "plain"]);
	const label = button(`${mark}${asks ? "Waiting for you" : `${h.phase.label[0]!.toUpperCase()}${h.phase.label.slice(1)}`}${h.count ? ` ${h.count}` : ""}`, kind);
	const line = `${row([label], 200, (text) => text.length).line}${h.state ? `  ${paint(h.state, { ink: "text", bold: true })}` : ""}`;
	// Its own paragraph: a body line straight under the header would otherwise join it.
	const rest = h.rest.replace(/^(?:[ \t]*\n)*/, "");
	return `${line}${rest ? `\n\n${rest}` : ""}`;
}

export function registerHeader(
	pi: { registerMarkdownTransformer(fn: (markdown: string, ctx: { messageType: string }) => string, options?: { messageTypes?: "assistant"[] }): void },
	env: Env = process.env,
) {
	// Pi before the Markdown transformer API: no header paint
	if ((env.ATLAS_HEADER ?? "").toLowerCase() === "off" || env.NO_COLOR || typeof pi.registerMarkdownTransformer !== "function") return;
	pi.registerMarkdownTransformer((markdown) => paintHeader(markdown), { messageTypes: ["assistant"] });
}
