// The lead's header line in Pi's transcript, drawn by the shared mod/ui/header.ts. Pi's Markdown transformer changes what is
// shown, never the stored message, the model's context or the Stop gate. ATLAS_HEADER=off or NO_COLOR skips it.
import { headerLine, headerOf } from "../plugins/atlas/mod/ui/header.ts";

type Env = Record<string, string | undefined>;

/** ATLAS_THEME=latte|mocha wins; else what Pi's theme is made for; else COLORFGBG with a light background (7 or 15). */
export function isDark(env: Env = process.env, own?: "dark" | "light"): boolean {
	const wanted = (env.ATLAS_THEME ?? "").toLowerCase();
	if (/^(latte|light|mocha|dark)$/.test(wanted)) return !/^(latte|light)$/.test(wanted);
	if (own) return own === "dark";
	const back = Number((env.COLORFGBG ?? "").split(";").pop());
	return back !== 7 && back !== 15;
}

const fg = (hex: string) => `\x1b[38;2;${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(";")}m`;

/** The markdown with its header line painted; any other text unchanged. */
export function paintHeader(markdown: string, dark = true): string {
	const h = headerOf(markdown);
	if (!h) return markdown;
	const line = headerLine(h, dark).map((r) => `${fg(r.hex!)}${r.b ? `\x1b[1m${r.t}\x1b[22m` : r.t}\x1b[39m`).join("");
	// Its own paragraph: a body line straight under the header would otherwise join it.
	const rest = h.rest.replace(/^(?:[ \t]*\n)*/, "");
	return `${line}${rest ? `\n\n${rest}` : ""}`;
}

export function registerHeader(
	pi: { registerMarkdownTransformer(fn: (markdown: string, ctx: { messageType: string }) => string, options?: { messageTypes?: "assistant"[] }): void },
	env: Env = process.env,
	appearance: () => "dark" | "light" | undefined = () => undefined,
) {
	// Pi before the Markdown transformer API: no header paint
	if ((env.ATLAS_HEADER ?? "").toLowerCase() === "off" || env.NO_COLOR || typeof pi.registerMarkdownTransformer !== "function") return;
	pi.registerMarkdownTransformer((markdown) => paintHeader(markdown, isDark(env, appearance())), { messageTypes: ["assistant"] });
}
