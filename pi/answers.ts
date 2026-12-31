// The answers a reply offers, for the buttons above the prompt (moves.ts): its numbered options, or yes and no to "Should I ...?".
import { stripEscapes } from "./strip-escapes.ts";

export interface Answer {
	label: string;
	/** What a click sends. */
	text: string;
	/** The text is a command of Pi's. */
	command?: boolean;
}
/** What helps after a request that broke off with an error. */
export const RESCUE: readonly Answer[] = [
	{ label: "Try again", text: "The last request broke off with an error. Continue where you stopped." },
	{ label: "Compact the session", text: "/compact", command: true },
	{ label: "Change model", text: "/model", command: true },
];
const plain = (text: string) => stripEscapes(text).replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/[*_`]/g, "").replace(/\s+/g, " ").trim();
/** A label is a few words: the name before a colon, or as many words as fit. */
function short(text: string, most = 30): string {
	const name = /^(.{2,30}?)(?::| - )\s/.exec(text)?.[1];
	if (name) return name;
	if (text.length <= most) return text.replace(/[.,;]$/, "");
	return `${text.slice(0, most - 1).replace(/\s+\S*$/, "")}…`;
}

/** A question that wants one of several things picked, not one that asks why, or whether there is more. */
const CHOICE = /\b(?:which|pick|choose|choice|prefer|either|option|should (?:i|we)|shall (?:i|we)|(?:do|would) you (?:want|like|prefer|rather)(?! to know| anything| more)|what (?:would|should|do) (?:you|we|i)|where should|how should|what(?:'s| is) next|what next)\b[^?]*\?/i;
/** Up to five answers to what the reply asks; none when it asks nothing, or offers nothing to choose from. */
export function answersOf(reply: string): Answer[] {
	const text = reply.replace(/```[\s\S]*?(```|$)/g, "").trim();
	// Atlas asks with these words for what it may not decide itself, with or without a question mark
	const asks = /\bDECISION NEEDED\b/.test(text);
	if (!text.includes("?") && !asks) return [];
	const lines = text.split("\n");
	const options: string[] = [];
	let from = 0;
	let at = 0;
	// after those words the first list is the decision; one that follows it is something else
	const marked = lines.findLastIndex((line) => /\bDECISION NEEDED\b/.test(line));
	const decides = marked >= 0 && lines.slice(marked).some((line) => /^\s{0,3}1[.)]\s/.test(line));
	for (const [i, line] of lines.entries()) {
		if (decides && i < marked) continue;
		const [, no, words] = /^\s{0,3}(\d)[.)]\s+(.+)$/.exec(line) ?? [];
		if (!no) continue;
		if (decides && no === "1" && options.length) break;
		// a list that starts again is another list: the last one is what is asked about
		if (no === "1") [options.length, from] = [0, i];
		if (Number(no) !== options.length + 1) return [];
		options.push(plain(words!));
		at = i;
	}
	// the question stands right before the options or after them, and the options end the reply or nearly
	const before = lines.slice(Math.max(0, from - 4), from).join(" ");
	const after = lines.slice(at + 1).join(" ").trim();
	if (options.length > 1 && options.length <= 5 && (CHOICE.test(before) || CHOICE.test(after) || (asks && /\bDECISION NEEDED\b/.test(lines.slice(0, from).join("\n")))) && (asks || after.length < 400)) return options.map((o, i) => ({ label: short(o), text: `Option ${i + 1}: ${o}` }));
	const last = plain(text.split(/(?<=[.!?])\s+|\n/).filter((s) => s.trim()).at(-1) ?? "");
	if (/^(should i|shall i|may i|can i|do you want me to|would you like me to|want me to|ok to|okay to)\b[^?]*\?$/i.test(last) && !/\bor\b/i.test(last)) return [{ label: "Yes, go ahead", text: "Yes, go ahead." }, { label: "No", text: "No, leave it as it is." }];
	return [];
}
