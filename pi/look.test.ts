import "./tui-stub.ts";
import { afterEach, expect, test } from "bun:test";
import { can, contrast, DARK, harmonize, icon, LIGHT, lead, lookAt, onSurface, sgr, tokens, tokensFrom } from "./look.ts";

const saved = { ...process.env };
afterEach(() => {
	process.env = { ...saved };
	lookAt(undefined);
	can(process.env);
});

/** A theme of Pi's whose colors are plain hex words. */
const theme = (name: string, colors: Record<string, string>, appearance = "dark", mode = "truecolor") => ({ name, appearance, colors, getColorMode: () => mode });
const see = (t: ReturnType<typeof theme>, bg?: string) => lookAt({ theme: t, hex: (c) => String(c), background: () => bg });

test("text reads on every surface, in both built-in palettes and on odd backgrounds", () => {
	const odd = tokensFrom({ dark: true, bg: "#002b36", text: "#93a1a1", accent: "#268bd2", ok: "#859900", warn: "#b58900", bad: "#dc322f", info: "#2aa198" });
	for (const t of [DARK, LIGHT, odd]) {
		for (const ink of ["text", "sub", "accent", "ok", "warn", "bad", "info"] as const) expect(contrast(t[ink], t.s1)).toBeGreaterThanOrEqual(4.4);
		expect(contrast(t.faint, t.s1)).toBeGreaterThanOrEqual(3);
		expect(contrast(t.on, t.accent)).toBeGreaterThanOrEqual(4.4);
	}
});

test("the colors follow the theme: its own accent when somebody chose it, Atlas's in Pi's default one", () => {
	delete process.env.ATLAS_THEME;
	const colors = { text: "#eeeeee", accent: "#ff8800", success: "#00cc66" };
	see(theme("mine", colors), "#101010");
	expect([tokens().bg, tokens().accent, tokens().dark]).toEqual(["#101010", "#ff8800", true]);
	see(theme("system", colors), "#101010");
	expect(tokens().accent).toBe(DARK.accent);
	see(theme("paper", { text: "#222222" }, "light"), "#ffffff");
	expect(tokens().dark).toBe(false);
	process.env.ATLAS_THEME = "latte";
	expect(tokens()).toBe(LIGHT);
	delete process.env.ATLAS_THEME;
	lookAt({ theme: theme("x", {}), hex: () => { throw new Error("gone"); }, background: () => { throw new Error("gone"); } });
	expect([tokens() === DARK, tokens() === LIGHT]).toContain(true);
});

test("icons and round ends only where the terminal draws them, native touches never through tmux", () => {
	expect(can({ TERM_PROGRAM: "ghostty", TERM: "xterm-ghostty" })).toMatchObject({ glyphs: true, native: true });
	expect(lead("stop")).toBe("\uf04d  ");
	expect(can({ TERM: "tmux-256color", GHOSTTY_RESOURCES_DIR: "/x", TMUX: "/tmp/t" })).toMatchObject({ glyphs: true, native: false });
	expect(can({ TERM_PROGRAM: "Apple_Terminal", TERM: "xterm-256color" })).toMatchObject({ glyphs: false, native: false });
	expect([icon("stop"), icon("home"), lead("home")]).toEqual(["■", "", ""]);
	expect(can({ TERM: "xterm-256color", ATLAS_GLYPHS: "on" }).glyphs).toBe(true);
	expect(can({ TERM_PROGRAM: "ghostty", ATLAS_GLYPHS: "off" }).glyphs).toBe(false);
	expect(can({ TERM_PROGRAM: "ghostty", ATLAS_ASCII: "1" }).glyphs).toBe(false);
	expect(icon("stop")).toBe("");
	expect(can({ TERM_PROGRAM: "ghostty", NO_COLOR: "1" })).toMatchObject({ color: false, glyphs: false });
	expect(sgr(38, "#ffffff")).toBe("");
});

test("256 colors where the theme says so", () => {
	can({ TERM: "xterm-256color" });
	see(theme("system", {}, "dark", "256color"));
	expect(sgr(48, "#ff0000")).toBe("\x1b[48;5;196m");
	expect(sgr(38, "#808080")).toBe("\x1b[38;5;244m");
});

test("a line on a surface keeps its fill after every reset, and fills its width", () => {
	can({ TERM: "xterm-256color" });
	const fill = sgr(48, "#112233");
	const line = onSurface("\x1b[1ma\x1b[0mb", "#112233", 6, Bun.stringWidth);
	expect(line).toBe(`${fill}\x1b[1ma\x1b[0m${fill}b    \x1b[0m`);
});

test("Pi's default theme joins the design; a chosen theme is never touched", () => {
	can({ TERM: "xterm-256color" });
	const made = () => ({ fgAnsi: new Map([["mdHeading", "yellow"], ["success", "green"]]), bgAnsi: new Map([["userMessageBg", "blue"]]) });
	const own = { name: "system", ...made() };
	expect(harmonize(own)).toBe(true);
	expect(own.bgAnsi.get("userMessageBg")).toStartWith("\x1b[48;2;");
	expect(own.fgAnsi.get("success")).toBe("green");
	expect(own.fgAnsi.has("mdCode")).toBe(false); // only tokens this Pi has
	expect(harmonize(own)).toBe(false); // nothing left to change
	const chosen = { name: "nord", ...made() };
	expect(harmonize(chosen)).toBe(false);
	expect(chosen.bgAnsi.get("userMessageBg")).toBe("blue");
	expect(harmonize({ name: "system" })).toBe(false);
});
