import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { contrast } from "./look.ts";
import { applyTheme, listThemes, paintedBg, parseTheme, piTheme, readPair, savePiSettings, themeStep, writePair } from "./themes.ts";

const theme = (bg: string, fg: string) => `background = ${bg}\nforeground = ${fg}\n${["101010", "f5a191", "90b99f", "e6b99d", "aca1cf", "e29eca", "ea83a5", "a0a0a0"].map((c, i) => `palette = ${i}=#${c}`).join("\n")}\n`;
let env: Record<string, string>;
let dir: string;
const before = process.env.PI_CODING_AGENT_DIR;
beforeEach(() => {
	dir = mkdtempSync(join(tmpdir(), "themes-"));
	for (const d of ["ghostty/themes", "bratty", "agent", "res/themes"]) mkdirSync(join(dir, d), { recursive: true });
	writeFileSync(join(dir, "ghostty/themes/Mine"), theme("#101010", "#ffffff"));
	writeFileSync(join(dir, "res/themes/Day One"), theme("#fafafa", "#222222"));
	writeFileSync(join(dir, "res/themes/Mine"), theme("#333333", "#ffffff"));
	writeFileSync(join(dir, "res/themes/broken"), "background = #000000\n");
	writeFileSync(join(dir, "agent/settings.json"), JSON.stringify({ theme: "old", packages: ["x"] }));
	env = { HOME: dir, XDG_CONFIG_HOME: dir, GHOSTTY_RESOURCES_DIR: join(dir, "res") };
	env.BRATTY_PANE_ID = "1";
	process.env.PI_CODING_AGENT_DIR = join(dir, "agent");
});
afterEach(() => {
	rmSync(dir, { recursive: true, force: true });
	if (before === undefined) delete process.env.PI_CODING_AGENT_DIR;
	else process.env.PI_CODING_AGENT_DIR = before;
});
const settings = () => JSON.parse(readFileSync(join(dir, "agent/settings.json"), "utf8"));
const config = () => readFileSync(join(dir, "bratty/config"), "utf8");
const ui = () => {
	const shown: string[] = [];
	return { shown, getTheme: (name: string) => (existsSync(join(dir, "agent/themes", `${name}.json`)) ? { name } : undefined), setTheme: (t: any) => (shown.push(t.name), { success: true }) };
};

test("the owner's themes come first and win over a shipped one of that name; a broken file is left out", () => {
	expect(listThemes(env).map((t) => [t.name, t.own, t.dark])).toEqual([["Mine", true, true], ["Day One", false, false]]);
});

test("a theme for one mode keeps the other, in Bratty and in Pi, and is live only for the mode in use", () => {
	writeFileSync(join(dir, "bratty/config"), "# keep\ntheme = Mine\nfont-size = 12\n");
	const themes = listThemes(env);
	const day = themes[1]!;
	const at = ui();
	const done = applyTheme(day, ["light"], at, "dark", env, themes);
	expect(config()).toBe("# keep\ntheme = light:Day One,dark:Mine\nfont-size = 12\n");
	expect(settings()).toEqual({ theme: "atlas-day-one/atlas-mine", packages: ["x"] });
	expect(done).toMatchObject({ bratty: true, live: true, shown: { name: "Mine" } });
	expect(done.backup).toEndWith("config.before-atlas");
	expect(at.shown).toEqual(["atlas-mine"]);
	applyTheme(day, ["light", "dark"], at, "dark", env, themes);
	expect(config()).toContain("theme = Day One\n");
	expect(settings().theme).toBe("atlas-day-one");
	expect(paintedBg("atlas-day-one")).toBe("#fafafa");
});

test("without any theme set, one pick sets both modes", () => {
	const themes = listThemes(env);
	applyTheme(themes[0]!, ["dark"], ui(), "dark", env, themes);
	expect(config()).toContain("theme = Mine\n");
	expect(settings().theme).toBe("atlas-mine");
});

test("light and dark values are read and written the way Ghostty does", () => {
	expect(readPair("light:A b,dark:/x/C")).toEqual({ light: "A b", dark: "/x/C" });
	expect(readPair("A")).toEqual({ light: "A", dark: "A" });
	expect(writePair({ light: "A", dark: "A" })).toBe("A");
	expect(writePair({ light: "A", dark: "B" })).toBe("light:A,dark:B");
});

test("a theme's text stays readable even when its own colors are not", () => {
	const t = parseTheme(theme("#a0a0a0", "#a8a8a8"), "Fog", "/f")!;
	const { vars } = piTheme(t) as { vars: Record<string, string> };
	for (const [name, color] of Object.entries(vars)) if (name !== "line") expect([name, contrast(color, t.bg) >= 3]).toEqual([name, true]);
});

test("Pi's settings that are not valid JSON are left as they are", () => {
	const file = join(dir, "agent/settings.json");
	writeFileSync(file, "{ broken");
	expect(() => savePiSettings({ theme: "x" }, file)).toThrow("left alone");
	expect(readFileSync(file, "utf8")).toBe("{ broken");
	expect(existsSync(`${file}.lock`)).toBe(false);
});

test("someone who never picked a Pi theme gets Pi's own one back at once", () => {
	savePiSettings({ theme: undefined });
	const own = ui();
	const screen = { ...own, getTheme: (name: string) => (name === "system" ? { name } : own.getTheme(name)) };
	const step = themeStep(screen, "dark", env, () => applyTheme(listThemes(env)[0]!, ["light", "dark"], screen, "dark", env));
	expect(settings().theme).toBeDefined();
	expect(step.undo()).toBe(true);
	expect(own.shown.at(-1)).toBe("system");
	expect(settings().theme).toBeUndefined();
});
