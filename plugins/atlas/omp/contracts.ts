/**
 * Loader for contracts/native-tools.json — the single source the Python hooks
 * (dispatch_tripwire.py, completion_gate.py) also read. Unreadable or
 * malformed → undefined, and every consumer then allows (fail open).
 */
import * as fs from "node:fs";
import * as os from "node:os";
import * as nodePath from "node:path";
import { pluginRoot } from "./plugin-path";

/** Resolve an edit/write target against cwd, expanding a leading `~`, `~/` and `$HOME`/`${HOME}` first (the shell never did). */
export function resolveTarget(cwd: string, p: string): string {
	const home = os.homedir();
	const expanded = /^~(?=$|[\\/])/.test(p)
		? home + p.slice(1)
		: p.replace(/^\$\{?HOME\}?(?=$|[\\/])/, home);
	return nodePath.resolve(cwd, expanded);
}

export type LeanKind = "search" | "glob" | "read" | "shell";
const KINDS: LeanKind[] = ["search", "glob", "read", "shell"];

export interface KindSpec {
	omp: string;
	mode: "deny" | "nudge";
	replacements: Array<{ tool: string; servers: RegExp[] }>;
}

export interface ExplorationShellSpec {
	commands: string[];
	cases: { deny: string[]; allow: string[] };
}

export interface NativeToolContract {
	exemptDirs: string[];
	exemptExtensions: string[];
	/** Dirs agent tooling writes on its own (.lean-ctx, .context-mode, ...); shell dirt under them is not a model edit. Absent or malformed → [] so older contract files still load. */
	toolStateDirs: string[];
	kinds: Record<LeanKind, KindSpec>;
	/** Bare tool names only lean-ctx registers; proves a bare ctx_search is lean-ctx's, not context-mode's. Absent → [] (no bare tool qualifies; fail open). */
	leanOnlyBareTools: string[];
	/** Absent or malformed → undefined, and nothing is ever classified as exploration (fail open). */
	explorationShell?: ExplorationShellSpec;
}

function parseExplorationShell(raw: unknown): ExplorationShellSpec | undefined {
	if (!raw || typeof raw !== "object") return undefined;
	const { commands, cases } = raw as { commands?: unknown; cases?: unknown };
	if (!strings(commands) || !cases || typeof cases !== "object") return undefined;
	const { deny, allow } = cases as { deny?: unknown; allow?: unknown };
	if (!strings(deny) || !strings(allow)) return undefined;
	return { commands, cases: { deny, allow } };
}

/** "lean-ctx" → /^lean[-_]?ctx$/i-ish shape match, tolerant of omp's `_` sanitizing. */
function serverPattern(name: string): RegExp {
	const body = name
		.split(/[-_]/)
		.map(part => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
		.join("[-_]?");
	return new RegExp(body, "i");
}

const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(x => typeof x === "string");

function parseKind(raw: unknown): KindSpec | undefined {
	if (!raw || typeof raw !== "object" || !("omp" in raw) || !("mode" in raw) || !("replacements" in raw)) return undefined;
	const { omp, mode, replacements } = raw;
	if (typeof omp !== "string" || (mode !== "deny" && mode !== "nudge") || !Array.isArray(replacements)) return undefined;
	const parsed: KindSpec["replacements"] = [];
	for (const r of replacements) {
		if (!r || typeof r !== "object" || !("tool" in r) || !("servers" in r)) return undefined;
		if (typeof r.tool !== "string" || !strings(r.servers)) return undefined;
		parsed.push({ tool: r.tool, servers: r.servers.map(serverPattern) });
	}
	return { omp, mode, replacements: parsed };
}

let cached: { path: string; value: NativeToolContract | undefined } | undefined;

const asRecord = (v: unknown): Record<string, unknown> | undefined => (v && typeof v === "object" ? (v as Record<string, unknown>) : undefined);
const stringsOr = (v: unknown): string[] => (strings(v) ? v : []);

function exemptionOf(raw: Record<string, unknown>): { dirs: string[]; extensions: string[] } | undefined {
	const exempt = asRecord(raw.delegationExempt);
	if (!exempt) return undefined;
	const { dirs, extensions } = exempt;
	return strings(dirs) && strings(extensions) ? { dirs, extensions } : undefined;
}

function kindsOf(raw: Record<string, unknown>): Record<LeanKind, KindSpec> | undefined {
	const table = asRecord(raw.kinds);
	if (!table) return undefined;
	const parsedKinds = Object.fromEntries(KINDS.map(k => [k, parseKind(table[k])]));
	return KINDS.every(k => parsedKinds[k]) ? (parsedKinds as Record<LeanKind, KindSpec>) : undefined;
}

function parseContract(raw: unknown): NativeToolContract | undefined {
	const rec = asRecord(raw);
	if (!rec) return undefined;
	const exempt = exemptionOf(rec);
	const kinds = kindsOf(rec);
	if (!exempt || !kinds) return undefined;
	return {
		exemptDirs: exempt.dirs,
		exemptExtensions: exempt.extensions,
		toolStateDirs: stringsOr(rec.ompToolStateDirs),
		leanOnlyBareTools: stringsOr(rec.leanOnlyBareTools),
		kinds,
		explorationShell: parseExplorationShell(rec.explorationShell),
	};
}

function readContract(path: string): NativeToolContract | undefined {
	try {
		return parseContract(JSON.parse(fs.readFileSync(path, "utf8")));
	} catch {
		return undefined;
	}
}

export function loadNativeTools(path: string = nodePath.join(pluginRoot(), "contracts", "native-tools.json")): NativeToolContract | undefined {
	if (cached?.path === path) return cached.value;
	const value = readContract(path);
	// Cache successes only: a transient read or parse failure must not turn the guards off for the process.
	if (value) cached = { path, value };
	return value;
}

/** The kind an omp native tool name belongs to, per the contract. */
export function kindOfOmpTool(tool: string, contract: NativeToolContract | undefined): LeanKind | undefined {
	if (!contract) return undefined;
	return KINDS.find(k => contract.kinds[k].omp === tool);
}

/**
 * Words that make a shell command a write regardless of the command that carries
 * them: `tee` and the `find` write/exec predicates. Twin: dispatch_tripwire._WRITE_TOKENS.
 */
const WRITE_TOKENS: Record<string, true> = {
	tee: true, "-delete": true, "-exec": true, "-execdir": true,
	"-ok": true, "-okdir": true, "-fprint": true, "-fprint0": true, "-fprintf": true, "-fls": true,
};

/** Per-tool escape flags matched by prefix (`rg --pre=cmd`, `tree -o f`); scoped so `grep -o` / `ls -o` stay reads. */
const TOOL_WRITE_PREFIXES: Record<string, string[]> = { rg: ["--pre"], tree: ["-o"] };

/** Command/process substitution: `$(..)`, backticks, `<(..)`, `>(..)`. Raw-text match, so quoted forms fail closed too. */
const SHELL_SUBSTITUTION = /\$\(|`|<\(|>\(/;

/** sed program text that writes/executes: a standalone or address-prefixed `w`/`W`/`e` command. */
const SED_WRITE_CMD = /(?<![\w\\])[wWe](?![\w])|(?<=\d)[wWe](?![\w])/;

/** sed `w`/`W` command whose filename follows with no space (`wout.txt`, `1p;wout`, `s/a/b/wout`); matched on the script text only, so a file named `www.txt` stays a read. */
const SED_WRITE_NOSPACE = /(?<![\w\\])[wW](?=[^\s;}'"])/;

/** sed short-flag cluster that includes `i` (`-i`, `-ni`, `-nEi`, `-i.bak`) or a `--in-place[=SUFFIX]` (or unambiguous prefix) long option. */
function sedInPlace(token: string): boolean {
	if (token.startsWith("--")) return token.length > 2 && "--in-place".startsWith(token.split("=")[0]);
	return /^-[^-]*i/.test(token);
}

/** The sed script text: the first non-option token, re-joined across whitespace when it is quoted; quotes stripped. */
function sedScript(args: string[]): string {
	const i = args.findIndex(t => !t.startsWith("-"));
	if (i < 0) return "";
	const first = args[i];
	const q = first[0];
	if (q !== "'" && q !== '"') return first;
	let text = first;
	for (let j = i + 1; j < args.length && !(text.length > 1 && text.endsWith(q)); j++) text += ` ${args[j]}`;
	return text.replace(/^['"]|['"]$/g, "");
}

/** awk program text that can run commands or write: system(), getline, close(), any pipe/redirect, -f/--file/--include/--load. */
const AWK_UNSAFE = /system|getline|close\s*\(|[|>]|^-f|^--file|^--include|^--load/;

/** ctx_* equivalent per exploration command; anything unlisted (wc, stat, file, less, more, sed, awk) → ctx_shell. */
const EXPLORATION_TOOL: Record<string, string> = {
	cat: "ctx_read", head: "ctx_read", tail: "ctx_read",
	grep: "ctx_search", rg: "ctx_search", ag: "ctx_search",
	ls: "ctx_tree", tree: "ctx_tree",
	find: "ctx_glob", fd: "ctx_glob",
};

/**
 * Redirections that write nothing: fd duplications (`2>&1`, `1>&2`) and
 * redirects to exactly /dev/null (`>/dev/null`, `2>/dev/null`, `&>/dev/null`,
 * `>>/dev/null`). Stripped before the "any `>` is a write" check; whatever `>`
 * is left (`> out.txt`, `2>err.log`, `2>1`, `> /dev/nullx`) still counts as a
 * write. Twin: dispatch_tripwire._HARMLESS_REDIRECT.
 */
const HARMLESS_REDIRECT = /\d*>&\d+|(?:\d*|&)>>?\s*\/dev\/null(?![\w./-])/g;

/**
 * The exploration segments of a command as [command, ...args] token lists, or
 * undefined when it is not exploration-only. Splits the RAW text, so quoted
 * operators (`grep 'a && b'`) over-split and every such misparse lands on
 * "not exploration" — the allow direction. Command/process substitution, `&`
 * backgrounding, non-/dev/null redirects, write predicates and per-tool escape
 * flags all fail closed. Twin: dispatch_tripwire._exploration_segments.
 */
function explorationSegments(command: string, contract: NativeToolContract | undefined): string[][] | undefined {
	const spec = contract?.explorationShell;
	if (!spec || typeof command !== "string") return undefined;
	if (SHELL_SUBSTITUTION.test(command)) return undefined;
	const text = command.replace(HARMLESS_REDIRECT, " ");
	if (text.includes(">")) return undefined;
	const segments = text.split(/&&|\|\||[;|\n&]/).map(s => s.trim().split(/\s+/)).filter(t => t[0]);
	while (segments[0]?.[0] === "cd") segments.shift();
	if (segments.length === 0) return undefined;
	for (const tokens of segments) {
		const name = tokens[0].split("/").pop() ?? "";
		if (tokens.some(t => Object.hasOwn(WRITE_TOKENS, t))) return undefined;
		const prefixes = Object.hasOwn(TOOL_WRITE_PREFIXES, name) ? TOOL_WRITE_PREFIXES[name] : undefined;
		if (prefixes && tokens.slice(1).some(t => prefixes.some(p => t.startsWith(p)))) return undefined;
		const inPlaceFlag = tokens.slice(1).some(t => t.startsWith("-i"));
		let ok = spec.commands.includes(name);
		if (name === "sed") {
			const args = tokens.slice(1);
			ok = !!tokens[1]?.startsWith("-n") && !inPlaceFlag && !args.some(sedInPlace) && !args.some(t => SED_WRITE_CMD.test(t)) && !SED_WRITE_NOSPACE.test(sedScript(args));
		} else if (name === "awk") {
			ok = !inPlaceFlag && !tokens.slice(1).some(t => AWK_UNSAFE.test(t));
		}
		if (!ok) return undefined;
		tokens[0] = name;
	}
	return segments;
}

/**
 * True when the command only reads/inspects: every segment is an exploration
 * command (contracts/native-tools.json explorationShell.commands, `sed -n`,
 * `awk`) and nothing writes. The contract argument defaults to the shared file
 * only when OMITTED; an explicit undefined (unreadable contract) → false, fail open.
 */
export function isExplorationShell(command: string, ...contract: [contract?: NativeToolContract | undefined]): boolean {
	return explorationSegments(command, contract.length ? contract[0] : (loadNativeTools() ?? undefined)) !== undefined;
}

/**
 * True when every path argument of every exploration segment is an absolute path
 * outside `root` (neither inside it nor an ancestor): a listing there is not code
 * navigation, so the lean-ctx deny does not apply. A first segment, or any segment
 * after a non-pipe separator, with no path argument reads the cwd and stays denied;
 * a piped later segment (`| head -50`) reads stdin. A relative or flag-valued
 * argument (`grep pat /x`) fails closed. Twin: dispatch_tripwire._outside_project_only.
 */
export function explorationOutsideRoot(command: string, root: string, ...contract: [contract?: NativeToolContract | undefined]): boolean {
	const segments = explorationSegments(command, contract.length ? contract[0] : (loadNativeTools() ?? undefined));
	if (!segments) return false;
	const base = nodePath.posix.normalize(root).replace(/\/+$/, "");
	const pipedOnly = !/&&|\|\||[;\n&]/.test(command);
	return segments.every((tokens, i) => {
		const paths = tokens.slice(1).filter(t => !t.startsWith("-"));
		if (paths.length === 0) return i > 0 && pipedOnly;
		return paths.every(p => {
			if (!p.startsWith("/")) return false;
			const n = nodePath.posix.normalize(p).replace(/\/+$/, "");
			return !(n === base || n.startsWith(`${base}/`) || `${base}/`.startsWith(`${n}/`));
		});
	});
}

const OPERATION_WORD: Record<string, string> = {
	ctx_read: "read",
	ctx_search: "search",
	ctx_tree: "list",
	ctx_glob: "find",
	ctx_shell: "run",
};

/** The lean-ctx replacement a session can reach right now (structurally index.ts LeanReplacement). */
export type ExplorationRoute = { via: "tool"; name: string } | { via: "command"; command: string } | { via: "device"; device: string };

/**
 * The ctx_* tool an exploration-only bash command maps to: ctx_read
 * (cat/head/tail), ctx_search (grep/rg/ag), ctx_tree (ls/tree), ctx_glob
 * (find/fd), else ctx_shell; a mixed pipeline → ctx_shell. undefined when the
 * command is not exploration-only. Twin: dispatch_tripwire._exploration_deny.
 */
export function explorationTool(command: string, ...contract: [contract?: NativeToolContract | undefined]): string | undefined {
	const segments = explorationSegments(command, contract.length ? contract[0] : (loadNativeTools() ?? undefined));
	if (!segments) return undefined;
	const tools = new Set(segments.map(t => EXPLORATION_TOOL[t[0]] ?? "ctx_shell"));
	return tools.size === 1 ? [...tools][0] : "ctx_shell";
}

/**
 * Deny text for an exploration-only bash command, naming the ctx_* equivalent
 * (see explorationTool) and how the session reaches lean-ctx. `route` must be
 * the route to THAT tool. undefined when the command is not exploration-only
 * (caller allows).
 */
export function explorationDenyReason(
	command: string,
	route: ExplorationRoute,
	...contract: [contract?: NativeToolContract | undefined]
): string | undefined {
	const tool = explorationTool(command, ...contract);
	if (!tool) return undefined;
	// Tool route: name only the callable route tool; when it differs from the
	// mapped operation, describe the operation in words so no second tool name
	// appears. Command/device route: the one operation plus the route (no tool is called).
	const verb = OPERATION_WORD[tool] ?? "run";
	let named = "";
	let use: string;
	if (route.via === "tool") {
		use = route.name === tool ? `call ${route.name} directly` : `call ${route.name} directly to ${verb}`;
	} else {
		named = ` ${tool}`;
		use = route.via === "command" ? `run the bash command ${route.command} -j '<JSON>'` : `write JSON to ${route.device}`;
	}
	return `Atlas enforcement: this bash command only reads files, so use lean-ctx${named} instead (${use}). Bash stays allowed for tests, git, builds and writes.`;
}
