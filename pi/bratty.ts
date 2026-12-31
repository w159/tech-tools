// Bratty's config file: which settings the owner can change from Pi, how a change is written, and how Bratty is told.
// Bratty is built on libghostty and reads Ghostty's `key = value` format: Ghostty's own files first, then this one.
// Only the lines of a changed key are touched. Comments, order and every other key stay as they are.
import { isUtf8 } from "node:buffer";
import { execFile } from "node:child_process";
import { chmodSync, constants, copyFileSync, existsSync, lstatSync, mkdirSync, readFileSync, readlinkSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join, resolve as resolvePath } from "node:path";

type Env = Record<string, string | undefined>;
const homeOf = (env: Env) => env.HOME || homedir();
export const configHome = (env: Env) => env.XDG_CONFIG_HOME || join(homeOf(env), ".config");
export const brattyFile = (env: Env = process.env) => env.BRATTY_CONFIG_FILE || join(configHome(env), "bratty", "config");
export const inBratty = (env: Env = process.env) => !!env.BRATTY_PANE_ID;
/** What Bratty reads before its own file, first to last. */
export function ghosttyFiles(env: Env = process.env): string[] {
	if (env.BRATTY_IGNORE_GHOSTTY_CONFIG === "1") return []; // as Bratty itself does
	const support = join(homeOf(env), "Library", "Application Support", "com.mitchellh.ghostty");
	return [join(configHome(env), "ghostty"), support].flatMap((dir) => [join(dir, "config"), join(dir, "config.ghostty")]);
}

// ---------- the format ----------
const LINE = /^\s*([a-z][a-z0-9-]*)\s*(?:=\s*(.*?))?\s*$/;
const unquote = (value: string) => (/^".*"$/.test(value) ? value.slice(1, -1) : value);
const linesOf = (text: string) => text.replace(/^\ufeff/, "").split(/\r?\n/);
/** Every value a key has in this text, in order. */
export const valuesOf = (text: string, key: string): string[] =>
	linesOf(text).flatMap((l) => {
		const m = LINE.exec(l);
		return m && m[1] === key ? [unquote(m[2] ?? "")] : [];
	});

/** A font list grows with every line, and an empty line starts it over. */
const LISTS = new Set(["font-family"]);
/** What is left of a list after the last empty line. */
const listOf = (values: string[]) => values.slice(values.lastIndexOf("") + 1);
const NOTE = "# Changed in Atlas settings";
/** An older name of a key, still read by Ghostty. */
const OLD: Record<string, string> = { "scrollback-limit-bytes": "scrollback-limit" };

/** The text with `key` set to `value`, or without it when undefined. */
export function edited(text: string, key: string, value: string | undefined): string {
	if (value !== undefined && /[\r\n\0]/.test(value)) throw new Error(`${key} cannot hold more than one line`);
	const cr = /\r\n/.test(text) ? "\r" : ""; // each line keeps its own ending, a new one gets this
	const lines = text.split("\n");
	const names: (string | undefined)[] = [key, ...(OLD[key] ? [OLD[key]] : [])];
	const at = lines.flatMap((l, i) => (names.includes(LINE.exec(l.replace(/^\ufeff|\r$/g, ""))?.[1]) ? [i] : []));
	// a new first font keeps the owner's fallbacks behind it
	const next = value === undefined ? [] : LISTS.has(key) ? ["\"\"", value, ...listOf(valuesOf(text, key)).slice(1).filter((v) => v !== value)].map((v) => `${key} = ${v}`) : [`${key} = ${value}`];
	if (at.length) {
		// a list is replaced whole; of a plain key the last line is the one that counts
		const last = at.at(-1)!;
		const own = lines[last]!.endsWith("\r") ? "\r" : "";
		const gone = new Set(value === undefined || LISTS.has(key) ? at : [last]);
		return lines.flatMap((l, i) => (i === last ? next.map((n, k) => n + (k < next.length - 1 ? cr : own)) : gone.has(i) ? [] : [l])).join("\n");
	}
	if (!next.length) return text;
	while (lines.length && !lines.at(-1)!.trim()) lines.pop();
	if (lines.length && !lines.at(-1)!.endsWith("\r")) lines.push(`${lines.pop()}${text.trimEnd().length === text.length ? cr : ""}`);
	const noted = lines.some((l) => l.replace(/\r$/, "") === NOTE);
	return [...lines, ...[...(noted ? [] : [...(lines.length ? [""] : []), NOTE]), ...next].map((l) => l + cr), ""].join("\n");
}

// ---------- the file ----------
const read = (file: string): string => {
	try {
		return readFileSync(file, "utf8");
	} catch (error) {
		if ((error as NodeJS.ErrnoException).code === "ENOENT") return "";
		throw error;
	}
};
/** The file a link stands for, also when that file is not there yet. */
function targetOf(file: string): string {
	let at = file;
	for (let i = 0; i < 40; i++) {
		if (existsSync(at)) return realpathSync(at);
		if (!lstatSync(at, { throwIfNoEntry: false })?.isSymbolicLink()) return at;
		at = resolvePath(dirname(at), readlinkSync(at));
	}
	throw new Error(`${file} is a link that leads back to itself`);
}
const bytesOf = (file: string): Buffer | undefined => (existsSync(file) ? readFileSync(file) : undefined);
/** Does a change to a file, and says how to take it back: only while the file is as the change left it. */
export function fileStep<T>(file: string, change: () => T): { done: T; check(): void; undo(): void } {
	const before = bytesOf(file);
	const done = change();
	const after = bytesOf(file);
	const check = () => {
		const now = bytesOf(file);
		if (now && after ? !now.equals(after) : now !== after) throw new Error(`${file} was changed since, so it was left alone`);
	};
	return {
		done,
		check,
		undo() {
			check();
			if (before) replaceFile(file, before);
			else rmSync(targetOf(file), { force: true });
		},
	};
}
/** Whole or not at all, through a link to the file it stands for, and with the mode it had. */
export function replaceFile(file: string, text: string | Uint8Array) {
	const real = targetOf(file);
	mkdirSync(dirname(real), { recursive: true });
	const next = `${real}.${process.pid}.tmp`;
	try {
		writeFileSync(next, text, { mode: 0o600 });
		chmodSync(next, existsSync(real) ? statSync(real).mode & 0o777 : 0o644);
		renameSync(next, real);
	} finally {
		rmSync(next, { force: true });
	}
}
export const backupOf = (file = brattyFile()) => `${file}.before-atlas`;

/** Writes the changes; undefined takes a key out. The first time ever, the file is copied aside as it was. */
export function saveBratty(changes: Record<string, string | undefined>, file = brattyFile()): { changed: boolean; backup?: string } {
	const bytes = bytesOf(file); // read now, not when the screen opened: the owner may have edited it since
	// a file with other bytes than UTF-8 is edited byte by byte, so that they stay as they are
	const as = !bytes || isUtf8(bytes) ? "utf8" : "latin1";
	const before = bytes?.toString(as) ?? "";
	const after = Object.entries(changes).reduce((text, [key, value]) => edited(text, key, value && Buffer.from(value, "utf8").toString(as)), before);
	if (after === before) return { changed: false };
	let backup: string | undefined;
	if (!existsSync(backupOf(file))) {
		if (bytes) {
			copyFileSync(file, backupOf(file), constants.COPYFILE_EXCL);
			backup = backupOf(file);
		} else {
			// no file before Atlas: an empty one stands for that, else the next write would keep our own as the owner's
			mkdirSync(dirname(file), { recursive: true });
			writeFileSync(backupOf(file), "", { flag: "wx" });
		}
	}
	replaceFile(file, Buffer.from(after, as));
	return { changed: true, backup };
}
/** The config as it was before Atlas first wrote to it. The backup stays. */
export function restoreBratty(file = brattyFile()) {
	replaceFile(file, readFileSync(backupOf(file)));
}

export interface BrattyNow {
	file: string;
	/** The value in force, whether Bratty's own file sets it, and the included file that wins over that one. */
	get(key: string): { value: string; own: boolean; by?: string } | undefined;
	/** Colors in the config that win over a theme. */
	warnings: string[];
	backup: boolean;
}
const COLORS = ["background", "foreground", "palette", "cursor-color", "cursor-text", "selection-background", "selection-foreground"];
type Loaded = { file: string; text: string; from: "ghostty" | "own" | "include" };
/** Every file Bratty reads, in its order: Ghostty's, its own, and only then what any of them includes. */
function loaded(env: Env, file: string): Loaded[] {
	const files: Loaded[] = [...ghosttyFiles(env).map((f) => ({ file: f, from: "ghostty" as const })), { file, from: "own" as const }].flatMap(({ file: f, from }) => {
		try {
			return existsSync(f) ? [{ file: f, from, text: read(f) }] : [];
		} catch (error) {
			if (from === "own") throw error;
			return [];
		}
	});
	const seen = new Set(files.map((f) => f.file));
	for (const at of files) // grows while it is walked: an included file can include more
		for (const value of valuesOf(at.text, "config-file")) {
			const next = resolvePath(dirname(at.file), unquote(value.replace(/^\?/, "")).replace(/^~(?=\/)/, homeOf(env)));
			if (!value || seen.has(next) || !existsSync(next)) continue;
			seen.add(next);
			try {
				files.push({ file: next, from: "include", text: read(next) });
			} catch {
				// Bratty cannot read it either
			}
		}
	return files;
}
export function readBratty(env: Env = process.env, file = brattyFile(env)): BrattyNow {
	const files = loaded(env, file);
	const get: BrattyNow["get"] = (key) => {
		const set = files.flatMap((f) => [...(OLD[key] ? valuesOf(f.text, OLD[key]!) : []), ...valuesOf(f.text, key)].map((value) => ({ value, own: f.from === "own", ...(f.from === "include" ? { by: basename(f.file) } : {}) })));
		// the first font of a list leads; of a plain key the last line counts, and an empty one is the default again
		const now = LISTS.has(key) ? set.slice(set.findLastIndex((v) => !v.value) + 1)[0] : set.at(-1);
		return now?.value ? now : undefined;
	};
	const colors = COLORS.filter((key) => get(key));
	return {
		file,
		get,
		warnings: colors.length ? [`${colors.join(", ")} in your config ${colors.length > 1 ? "win" : "wins"} over the theme.`] : [],
		backup: existsSync(backupOf(file)),
	};
}

// ---------- telling Bratty ----------
export type Reloaded = "done" | "old" | "outside" | "failed";
/** Asks the running Bratty to read its config again. Never throws. */
export function reloadBratty(env: Env = process.env): Promise<Reloaded> {
	if (!inBratty(env)) return Promise.resolve("outside");
	return new Promise((resolve) => {
		execFile("bratty", ["reload-config"], { env: env as NodeJS.ProcessEnv, timeout: 5000 }, (error) => resolve(!error ? "done" : [2, "ENOENT"].includes((error as any).code) ? "old" : "failed"));
	});
}
export const reloadWords: Record<Reloaded, string> = {
	done: "Bratty has reloaded it.",
	old: "Press Shift+Cmd+, to reload: this Bratty is older than its reload-config command.",
	outside: "This Pi does not run in Bratty. It applies when Bratty reloads or starts.",
	failed: "Bratty did not answer. Press Shift+Cmd+, there to reload.",
};

// ---------- the settings ----------
export interface Setting {
	key: string;
	name: string;
	about: string;
	group: "Text" | "Cursor" | "Window" | "Mouse" | "Clipboard" | "Keyboard and history";
	/** What Bratty does when the key is not set. */
	fallback: string;
	/** Said in the screen when a reload alone is not enough. */
	limit?: string;
	options?: readonly (readonly [value: string, words: string])[];
	range?: { min: number; max: number; step: number };
	/** Fixed-width fonts on this Mac, or a name typed in. */
	font?: true;
}
const ON_OFF = [["true", "On"], ["false", "Off"]] as const;
const NEW_PANES = "Only panes opened from now on.";
export const SETTINGS: readonly Setting[] = [
	{ key: "font-family", name: "Font", about: "The first font. Signs it lacks come from the system.", group: "Text", fallback: "JetBrains Mono", font: true },
	{ key: "font-size", name: "Font size", about: "In points.", group: "Text", fallback: "13", range: { min: 6, max: 40, step: 0.5 }, limit: "A pane you zoomed by hand keeps its size." },
	{ key: "font-thicken", name: "Thicker strokes", about: "Draws letters a little heavier.", group: "Text", fallback: "false", options: ON_OFF },
	{ key: "adjust-cell-height", name: "Line height", about: "Space added to every line.", group: "Text", fallback: "0%", options: [["0%", "Normal"], ["5%", "+5%"], ["10%", "+10%"], ["15%", "+15%"], ["20%", "+20%"], ["30%", "+30%"]] },
	{ key: "minimum-contrast", name: "Least contrast", about: "Text closer to its background than this is made readable. 1 leaves colors alone.", group: "Text", fallback: "2", range: { min: 1, max: 21, step: 0.5 } },
	{ key: "cursor-style", name: "Shape", about: "A shell can still turn it into a bar at the prompt.", group: "Cursor", fallback: "block", options: [["block", "Block"], ["bar", "Bar"], ["underline", "Underline"], ["block_hollow", "Hollow block"]] },
	{ key: "cursor-style-blink", name: "Blinking", about: "Programs decide unless you set it.", group: "Cursor", fallback: "", options: ON_OFF },
	{ key: "window-padding-x", name: "Space left and right", about: "In points.", group: "Window", fallback: "14", range: { min: 0, max: 60, step: 1 }, limit: NEW_PANES },
	{ key: "window-padding-y", name: "Space above and below", about: "In points.", group: "Window", fallback: "10", range: { min: 0, max: 60, step: 1 }, limit: NEW_PANES },
	{ key: "window-padding-balance", name: "Even space", about: "Shares what is left over between all sides.", group: "Window", fallback: "false", options: ON_OFF },
	{ key: "window-padding-color", name: "Color of the space", about: "The background, or the color of the nearest text.", group: "Window", fallback: "background", options: [["background", "Background"], ["extend", "Nearest text"], ["extend-always", "Nearest text, always"]] },
	{ key: "unfocused-split-opacity", name: "Panes without focus", about: "Lower fades them. 1 leaves them as they are.", group: "Window", fallback: "1", range: { min: 0.15, max: 1, step: 0.05 } },
	{ key: "scrollbar", name: "Scrollbar", about: "In ordinary terminals. Pi's own is under Pi.", group: "Window", fallback: "system", options: [["system", "Like macOS"], ["never", "Never"]] },
	{ key: "mouse-reporting", name: "Mouse capture", about: "Programs such as Pi get clicks and the wheel. Off: every click selects text, and buttons here stop working.", group: "Mouse", fallback: "true", options: ON_OFF },
	{ key: "mouse-shift-capture", name: "Shift and drag", about: "Whether Shift always selects text, even in a program that has the mouse.", group: "Mouse", fallback: "false", options: [["false", "Selects text"], ["never", "Always selects text"], ["true", "Goes to the program"], ["always", "Always to the program"]] },
	{ key: "right-click-action", name: "Right-click", about: "Bratty has no menu in the terminal area, so Menu does nothing you can see. A program that has the mouse gets the click first.", group: "Mouse", fallback: "context-menu", options: [["context-menu", "Menu"], ["paste", "Paste"], ["copy", "Copy"], ["copy-or-paste", "Copy, or paste"], ["ignore", "Nothing"]] },
	{ key: "mouse-hide-while-typing", name: "Hide while typing", about: "The pointer comes back when it moves.", group: "Mouse", fallback: "false", options: ON_OFF },
	{ key: "mouse-scroll-multiplier", name: "Wheel speed", about: "How far one turn scrolls. Unset: 1 for a trackpad, 3 for a wheel.", group: "Mouse", fallback: "", range: { min: 0.25, max: 10, step: 0.25 } },
	{ key: "link-url", name: "Links", about: "Cmd-click opens an address in the text.", group: "Mouse", fallback: "true", options: ON_OFF },
	{ key: "copy-on-select", name: "Copy on select", about: "Text goes to the clipboard as soon as it is selected. In fullscreen Pi its own setting counts.", group: "Clipboard", fallback: "none", options: [["clipboard", "On"], ["none", "Off"]] },
	{ key: "selection-clear-on-copy", name: "Clear after copying", about: "Drops the selection once it is copied.", group: "Clipboard", fallback: "false", options: ON_OFF },
	{ key: "selection-clear-on-typing", name: "Clear when typing", about: "Drops the selection at the next key.", group: "Clipboard", fallback: "true", options: ON_OFF },
	{ key: "clipboard-paste-protection", name: "Warn before a risky paste", about: "Asks when a paste could run a command by itself.", group: "Clipboard", fallback: "true", options: ON_OFF },
	{ key: "clipboard-read", name: "Programs read the clipboard", about: "Allow gives every program, also over ssh, what you copied.", group: "Clipboard", fallback: "ask", options: [["ask", "Ask"], ["deny", "Never"], ["allow", "Allow"]] },
	{ key: "clipboard-write", name: "Programs write the clipboard", about: "How copying over ssh or in tmux reaches the Mac.", group: "Clipboard", fallback: "allow", options: [["allow", "Allow"], ["ask", "Ask"], ["deny", "Never"]] },
	{ key: "macos-option-as-alt", name: "Option key as Alt", about: "For shortcuts such as Option-B. Off types special signs. Unset depends on the keyboard layout.", group: "Keyboard and history", fallback: "", options: [["true", "Both"], ["left", "Left"], ["right", "Right"], ["false", "Off"]] },
	{ key: "scroll-to-bottom", name: "Jump to the end", about: "When a scrolled pane goes back to its last line.", group: "Keyboard and history", fallback: "keystroke, no-output", options: [["keystroke, no-output", "On a key"], ["keystroke, output", "On a key or new text"], ["no-keystroke, no-output", "Never"]] },
	{ key: "scrollback-limit-bytes", name: "History", about: "How much of each pane is kept, in memory.", group: "Keyboard and history", fallback: "50000000", options: [["10000000", "10 MB"], ["50000000", "50 MB"], ["100000000", "100 MB"], ["250000000", "250 MB"]], limit: NEW_PANES },
];
/** Said once in the screen and in the docs. */
export const IGNORED = "Bratty ignores Ghostty's window opacity, blur, title bar and bell settings, so they are not listed.";

const SAME: Record<string, Record<string, string>> = { "copy-on-select": { true: "clipboard", both: "clipboard", false: "none", primary: "none" } };
/** The value in words, for a setting that is set or not. */
export function said(setting: Setting, value: string | undefined): string {
	const raw = value ?? setting.fallback;
	const same = SAME[setting.key]?.[raw] ?? raw;
	return setting.options?.find(([v]) => v === same)?.[1] ?? (same || "Not set");
}
/** One step from the value in force, forward or back. A value that is not in the list goes to its first or last entry. */
export function stepped(setting: Setting, value: string | undefined, by: 1 | -1): string | undefined {
	const raw = value ?? setting.fallback;
	const same = SAME[setting.key]?.[raw] ?? raw;
	if (setting.options) {
		const { options } = setting;
		const at = options.findIndex(([v]) => v === same);
		return options[at < 0 ? (by > 0 ? 0 : options.length - 1) : (at + by + options.length) % options.length]![0];
	}
	if (!setting.range) return undefined;
	const { min, max, step } = setting.range;
	const from = same === "" ? 1 : Number(same);
	if (!Number.isFinite(from)) return undefined; // a form such as `precision:1,discrete:3`: the owner's own, not stepped over
	return String(Number(Math.min(max, Math.max(min, from + by * step)).toFixed(2)));
}
/** What is wrong with a value typed in, or undefined. */
export function wrong(setting: Setting, value: string): string | undefined {
	if (/[\x00-\x1f\x7f]/.test(value) || !value.trim()) return "Type a value.";
	if (setting.range && !(value.trim() !== "" && Number(value) >= setting.range.min && Number(value) <= setting.range.max)) return `A number from ${setting.range.min} to ${setting.range.max}.`;
	return undefined;
}

let fonts: Promise<string[]> | undefined;
const FONTS = `ObjC.import("AppKit"); const m = $.NSFontManager.sharedFontManager; const n = ObjC.deepUnwrap(m.availableFontNamesWithTraits($.NSFixedPitchFontMask)) || []; [...new Set(n.map(x => { const f = $.NSFont.fontWithNameSize(x, 12); return f.isNil() ? "" : ObjC.unwrap(f.familyName) }))].filter(x => x && x[0] !== ".").sort().join("\\n")`;
/** The fixed-width font families of this Mac; empty when macOS does not say. */
export const listFonts = (): Promise<string[]> =>
	(fonts ??= new Promise((resolve) => {
		if (process.platform !== "darwin") return resolve([]);
		execFile("/usr/bin/osascript", ["-l", "JavaScript", "-e", FONTS], { timeout: 10_000 }, (error, stdout) => resolve(error ? [] : String(stdout).split("\n").filter(Boolean)));
	}));
