// The lead's header line drawn the way the Claude Code mod draws it (plugins/atlas/mod/view/transcript/leadheader.ts):
// `**ATLAS** | 🔍 research | state` becomes `▌ ATLAS 🔍 research | state`, painted whole in the phase's tone, head in bold.
// Display only: Pi's Markdown transformer never touches the stored message, the model's context or the Stop gate.
// Phases, glyphs, tones and the header pattern come from contracts/operating-contract.json. ATLAS_HEADER=off or NO_COLOR skips it.
import { readFileSync } from "node:fs";
import { join } from "node:path";

type Phase = { id: string; glyph: string; label: string; tone: string };
export type Contract = { phases: Phase[]; headerFirstLinePattern: string };

/** Dark (Mocha) and light (Latte) hexes of the tones the phase table names (plugins/atlas/mod/design/atlas-ui.ts PALETTES). */
const TONES: Record<"mocha" | "latte", Record<string, string>> = {
	mocha: { cyan: "#5fafd7", accent: "#af87ff", warn: "#d7af5f", sub: "#8a8a8a", blue: "#5f87d7", text: "#d0d0d0", ok: "#87d787", bad: "#ff5f5f" },
	latte: { cyan: "#0a7ea4", accent: "#8534ee", warn: "#df8e1d", sub: "#5c5f77", blue: "#4a5fd6", text: "#4c4f69", ok: "#40a02b", bad: "#d20f39" },
};

/** ATLAS_THEME=latte|mocha wins; else COLORFGBG with a light background (7 or 15) is Latte (atlas-ui.ts themeName). */
export function themeOf(env: Record<string, string | undefined> = process.env): "mocha" | "latte" {
	const t = (env.ATLAS_THEME ?? "").toLowerCase();
	if (t === "latte" || t === "light") return "latte";
	if (t === "mocha" || t === "dark") return "mocha";
	const bg = Number((env.COLORFGBG ?? "").split(";").pop());
	return bg === 7 || bg === 15 ? "latte" : "mocha";
}

const fg = (hex: string) => `\x1b[38;2;${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(";")}m`;

/** The markdown with its header line (the first non-empty line, when it matches the contract) painted; anything else unchanged. */
export function paintHeader(markdown: string, contract: Contract, theme: "mocha" | "latte" = "mocha"): string {
	const lead = /^(?:[ \t]*\n)*/.exec(markdown)?.[0] ?? "";
	const body = markdown.slice(lead.length);
	const nl = body.indexOf("\n");
	const first = (nl < 0 ? body : body.slice(0, nl)).replace(/[ \t\r]+$/, "");
	let re: RegExp;
	try {
		re = new RegExp(contract.headerFirstLinePattern);
	} catch {
		return markdown;
	}
	if (!re.test(first)) return markdown;
	const [, mid = "", ...tail] = first.split("|");
	const phase = contract.phases.find((p) => new RegExp(`(^|\\s)${p.id}(\\s|$)`).test(mid.trim()));
	if (!phase) return markdown;
	const count = /(\d+)\s*\/\s*(\d+)/.exec(mid)?.slice(1, 3).join("/");
	const state = tail.join("|").trim();
	const color = fg(TONES[theme][phase.tone] ?? TONES[theme].accent);
	const head = `▌ ATLAS ${phase.glyph} ${phase.label}${count ? ` ${count}` : ""}`;
	const line = `${color}\x1b[1m${head}\x1b[22m${state ? ` | ${state}` : ""}\x1b[39m`;
	// Its own paragraph: a body line straight under the header would otherwise join it.
	const rest = nl < 0 ? "" : body.slice(nl + 1).replace(/^(?:[ \t]*\n)*/, "");
	return `${lead}${line}${rest ? `\n\n${rest}` : ""}`;
}

export function loadContract(root: string): Contract | undefined {
	try {
		const doc = JSON.parse(readFileSync(join(root, "plugins", "atlas", "contracts", "operating-contract.json"), "utf8"));
		return Array.isArray(doc.phases) && typeof doc.headerFirstLinePattern === "string" ? doc : undefined;
	} catch {
		return undefined;
	}
}

export function registerHeader(
	pi: { registerMarkdownTransformer(fn: (markdown: string, ctx: { messageType: string }) => string, options?: { messageTypes?: string[] }): void },
	root: string,
	env: Record<string, string | undefined> = process.env,
	/** What Pi's theme is made for, when it knows; ATLAS_THEME still wins. */
	appearance: () => "dark" | "light" | undefined = () => undefined,
) {
	// Pi before the Markdown transformer API: no header paint
	if ((env.ATLAS_HEADER ?? "").toLowerCase() === "off" || env.NO_COLOR || typeof pi.registerMarkdownTransformer !== "function") return;
	const contract = loadContract(root);
	if (!contract) return;
	const theme = () => {
		const own = env.ATLAS_THEME ? undefined : appearance();
		return own ? (own === "light" ? "latte" : "mocha") : themeOf(env);
	};
	pi.registerMarkdownTransformer((markdown) => paintHeader(markdown, contract, theme()), { messageTypes: ["assistant"] });
}
