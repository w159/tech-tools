// The files a draft may mean, found on this machine by their names. No file is opened, and only names go to the model.
import { existsSync } from "node:fs";
import { extname, join, resolve } from "node:path";
import { runGit } from "./repo.ts";

const SHOWN = 25;

export interface Project {
	/** The top folder; `files` are named from here. */
	cwd: string;
	/** The folder in it where Pi was started; empty at the top. */
	from: string;
	files: readonly string[];
}

/** The whole project, also when Pi was started in a folder of it. No files outside a git project. */
export async function projectAt(folder: string): Promise<Project> {
	const [cwd, from = ""] = ((await runGit(folder, ["rev-parse", "--show-toplevel", "--show-prefix"])) ?? "").split("\n");
	if (!cwd) return { cwd: folder, from: "", files: [] };
	const out = (await runGit(cwd, ["ls-files", "-co", "--exclude-standard", "-z"])) ?? "";
	return { cwd, from: from.replace(/\/$/, ""), files: [...new Set(out.split("\0"))].filter(Boolean) };
}

const COMMON = new Set("the and but not you your for with that this these those from into have has had can could should would will please make makes made better properly thing things some any all also when what why how who does dont doesnt isnt its our out off just like want need needs work works working fix fixed add added change changed update new old use used using get gets too very again still there here then than them they are was were been about after before".split(" "));
/** "fileNames" and "file-names" hold the same words; a plural finds the singular ("status" is none). */
const wordsOf = (text: string) => text.replace(/([a-z\d])([A-Z])/g, "$1 $2").toLowerCase().match(/[\p{L}\d]{3,}/gu)?.map((word) => (word.length > 4 ? word.replace(/(?<![sui])s$/, "") : word)) ?? [];

/** With each two neighbors as one word too: "status bar" and "statusbar" are the same thing. */
const paired = (words: string[]) => [...words, ...words.slice(1).map((word, i) => words[i] + word)];

/** The files whose names share words with the draft, best first. A word that few files have says more than a common one. */
export function likely(draft: string, files: readonly string[]): string[] {
	const wanted = new Set(paired(wordsOf(draft).filter((word) => !COMMON.has(word))));
	const named = files.filter((file) => !/(?:^|\/)\.atlas\//.test(file)).map((file) => ({ file, own: new Set(paired(wordsOf(file.slice(file.lastIndexOf("/") + 1)))), all: new Set(paired(wordsOf(file))) }));
	const score = new Map<string, number>();
	for (const word of wanted) {
		const having = named.filter(({ all }) => all.has(word));
		const add = (file: string, points: number) => score.set(file, (score.get(file) ?? 0) + points / Math.sqrt(having.length));
		for (const { file, own } of having) add(file, own.has(word) ? 2 : 1);
	}
	return [...score].sort((a, b) => b[1] - a[1] || a[0].length - b[0].length).slice(0, SHOWN).map(([file]) => file);
}

/** "(src/a.ts" is a path in brackets; in "(app)/page.tsx" they belong to it. */
const bare = (path: string) => (/^\([^)]*(?:\(|$)|^\[[^\]]*(?:\[|$)/.test(path) ? path.slice(1) : path).replace(/^(?:\.?\/)+/, "");

/** Paths in the new prompt that are neither in the project nor in what the model was given. */
// shortcut: only paths with a folder and an extension the project uses; a bare name or a folder is as often an ordinary word
export function unknownPaths(prompt: string, given: string, { cwd, from, files }: Project): string[] {
	const extensions = new Set(files.map((file) => extname(file).toLowerCase()));
	const known = (path: string) => given.includes(path) || files.some((file) => `/${file}`.endsWith(`/${path}`)) || [path, `/${path}`, join(from, path)].some((place) => existsSync(resolve(cwd, place)));
	const paths = prompt.replace(/https?:\/\/\S+/g, "").match(/(?<![\w./@~+-])\/?(?:[\w.@()[\]+$-]+\/)+[\w.@()[\]+$-]*\.[a-z]\w{0,9}\b/gi) ?? [];
	const named = paths.map(bare).filter((path) => !/^[^/.]+\.\w+\//.test(path) && extensions.has(extname(path).toLowerCase()));
	return [...new Set(named)].filter((path) => !known(path));
}
