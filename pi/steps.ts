// The work of a turn, kept out of the way of its answer. While Atlas works, the calls between two remarks are one line of
// colored pills (what was read, run and changed, how the checks went) under the remark they belong to, and older ones
// gather in the line above. Once the turn is over all of it is that one line, with the answer below. A click opens it, a
// click on a line lists its steps, a click on a step shows all of it; ctrl+o still opens Pi's own view of every call.
// Pi keeps one component for each call; the first of a run draws for all of them and the others draw nothing.
import type { Theme, ToolRenderers } from "@earendil-works/pi-coding-agent";
import { headerOf } from "../plugins/atlas/mod/ui/header.ts";
import { spinNow } from "./board.ts";
import { labelOf } from "./header.ts";
import { button, paint, row, type Segment, space } from "./kit.ts";
import { icon, mix, tokens } from "./look.ts";
import { checksIn, isCheck } from "./proof.ts";
import { panel } from "./side.ts";
import { type Call, callRow, clean, cut, drawn, heldBack, outcomeOf, silent, textOf, under, visibleWidth, wordsOf } from "./tools.ts";
import { commandsOf } from "./window-guard.ts";

// ---------- words ----------
const VALUE = `(?:"[^"]*"|'[^']*'|[^\\s"';&|]*)`;
/** ${A:-a default}, also with one more inside, that no command makes. */
const BRACED = `\\$\\{(?:[^{}$\\x60]|\\$(?![({])|\\$\\{[^{}$\\x60]*\\})*\\}`;
/** A value that no command makes: without $(...) and backticks. */
const PLAIN = `(?:"(?:[^"$\\x60]|\\$(?!\\())*"|'[^']*'|(?:\\\\.|[^\\s"';&|$(\\\\\\x60]|${BRACED}|\\$(?![({]))*)`;
/** "set" with its options, up to where another command begins. */
const SET = `set\\s+[-+](?:[^;&|$(\\x60]|\\$(?!\\())*`;
/** A line that only says where or how the others run. */
const SETUP = new RegExp(`^(?:${SET}|cd\\s[^;&|]*)$`);
/** The end of a line whose command goes on in the next. */
const OPEN = /(?:[;&|({]|\b(?:do|then|else))$/;
/** What comes before the command that matters: where it runs, and what is set for it. */
const LEAD = new RegExp(`^(?:cd\\s+${VALUE}\\s*(?:&&|;)|(?:export\\s+)?[A-Za-z_]\\w*=${PLAIN}(?:\\s*(?:&&|;)|(?=\\s))|env(?=\\s+[A-Z_]+=)|${SET}(?:&&|;))\\s*`);
const ROOT = "(?:~|/(?:Users|home|tmp|private|var|usr|opt|etc|Volumes))/";
const QUOTED = `(?:"(?:\\\\.|[^"\\\\])*"|'[^']*'|[^\\s"'])+`;
/** Stands where a heredoc was opened. */
const HEREDOC = "\uE000";
/** An interpreter that is given its code in the line, up to where that code ends. */
const SCRIPT = new RegExp(`^(?:(python3?|node|bun|ruby|perl|bash|sh|zsh)\\s+(?:-\\s*)?${HEREDOC}|(python3?|bash|sh|zsh)\\s+-c\\s+${QUOTED}|(node|bun|ruby|perl)\\s+-e\\s+${QUOTED})[^;&|]*`);
const lastPart = (path: string) => path.replace(/\/+$/, "").split("/").at(-1)!;

const OPENED = /^<<-?[ \t]*['"\\]?([A-Za-z_][\w-]*)['"]?/;
/** Where a "#" starts a comment: at the beginning of a word. */
const FRESH = /^$|[\s;&|(]/;
/** The commands' own lines, without comments: the text of a heredoc or of a quoted string is not one. */
function linesIn(command: string): string[] {
	const whole = new Set(command.split("\n").map((l) => l.trim()));
	const lineEnd = (i: number) => (command.indexOf("\n", i) < 0 ? command.length : command.indexOf("\n", i));
	/** The heredoc opened at i. Without a line that ends it, "<<" is a shift. */
	const heredocAt = (i: number) => {
		if (!command.startsWith("<<", i) || command[i - 1] === "<") return undefined;
		const opened = OPENED.exec(command.slice(i, i + 80));
		return opened && whole.has(opened[1]!) ? { end: opened[1]!, length: opened[0].length } : undefined;
	};
	/** From the line break at i to the one after the text of the open heredocs. */
	const pastText = (i: number, ends: string[]) => {
		while (ends.length && i < command.length) {
			const stop = lineEnd(i + 1);
			if (command.slice(i + 1, stop).trim() === ends[0]) ends.shift();
			i = stop;
		}
		return i;
	};
	/** The index that closes the quote at i. */
	const quoteEnd = (i: number, depth = 0): number => {
		const quote = command[i];
		const escapes = quote === '"' || command[i - 1] === "$";
		for (i++; i < command.length && command[i] !== quote; i++) {
			if (escapes && command[i] === "\\") i++;
			else if (quote === '"' && command.startsWith("$(", i)) i = parenEnd(i + 1, depth + 1);
		}
		return i;
	};
	/** The index that closes the parenthesis at i. */
	const parenEnd = (i: number, depth: number): number => {
		if (depth > 20) return command.length;
		const ends: string[] = [];
		let open = 0;
		for (; i < command.length; i++) {
			const c = command[i]!;
			const heredoc = heredocAt(i);
			if (heredoc) {
				ends.push(heredoc.end);
				i += heredoc.length - 1;
			} else if (c === "\\") i++;
			else if (c === "'" || c === '"') i = quoteEnd(i, depth);
			else if (c === "#" && FRESH.test(command[i - 1] ?? "")) i = lineEnd(i) - 1;
			else if (c === "\n") {
				if (ends.length) i = pastText(i, ends) - 1;
			} else if (c === "(") open++;
			else if (c === ")" && !--open) return i;
		}
		return i;
	};

	let out = "";
	const ends: string[] = [];
	for (let i = 0; i < command.length; i++) {
		const c = command[i]!;
		const heredoc = heredocAt(i);
		if (heredoc) {
			ends.push(heredoc.end);
			out += HEREDOC;
			i += heredoc.length - 1;
		} else if (c === "\\") {
			const next = command[++i] ?? "";
			out += next === "\n" ? " " : c + next;
		} else if (c === "'" || c === '"') {
			const stop = quoteEnd(i);
			// a message passed through `cat` is the message
			const text = command.slice(i + 1, stop).replace(/^\$\(cat <<-?[ \t]*['"\\]?[\w-]+['"]?[ \t]*\n/, "");
			const line = text.indexOf("\n");
			out += c + (line < 0 ? text : `${text.slice(0, line).trimEnd()}…`) + c;
			i = stop;
		} else if (c === "#" && FRESH.test(out.at(-1) ?? "")) i = lineEnd(i) - 1;
		else {
			out += c;
			if (c === "\n") i = ends.length ? pastText(i, ends) : i;
		}
	}
	// a line is cut far beyond what any row shows, so that a huge one costs nothing
	return out.split("\n").map((l) => l.trim().slice(0, 500).replace(/[ \t]+/g, " ")).filter(Boolean).slice(0, 50);
}

/** A shell command as a person would say it: without the folder, settings, redirects and long paths around it. */
export function tidy(command: string): string {
	const strip = (line: string) => {
		let left = line;
		for (let next = left.replace(LEAD, ""); next !== left; next = left.replace(LEAD, "")) left = next;
		return left;
	};
	const short = (line: string) =>
		line
			.replace(SCRIPT, (_, a, b, c) => `a ${a ?? b ?? c} script `)
			.replace(/\s*(?:\d?>&\d|&?\d?>{1,2}\s*\/dev\/null)/g, "")
			.replace(new RegExp(`\\s*${HEREDOC}`, "g"), "")
			.replace(new RegExp(`(["'])(${ROOT}[^"'{}|*;()^$\\\\]*)\\1`, "g"), (_, _q, path) => lastPart(path))
			.replace(new RegExp(`(?<=^|[\\s=])${ROOT}[^\\s"'|;&]+`, "g"), lastPart)
			.trim();
	const lines = linesIn(command);
	const said = lines.map(strip).filter((l, i, all) => !SETUP.test(l) || OPEN.test(all[i - 1] ?? "")).map(short).filter(Boolean);
	return (said.length ? said : lines.slice(0, 1)).reduce((all, l) => (all ? `${all}${OPEN.test(all) ? " " : "; "}${l}` : l), "");
}

export interface Verdict {
	passed: number;
	failed: number;
	/** What broke without being a test: a file that does not load, a suite that does not start. */
	errors: number;
	/** How many runs told both counts, so that nothing they said can be missing. */
	runs: number;
}
/** What the test runners in an output counted, all runs together. */
export function verdictOf(output: string): Verdict | undefined {
	const lines = output.split("\n");
	const cargo = lines.filter((l) => l.startsWith("test result:"));
	const tests = lines.filter((l) => /^\s*Tests:?\s+\d/.test(l));
	const pytest = lines.filter((l) => /^[=\s]*\d+ [a-z]+(?:, \d+ [a-z]+(?: passed| failed)?)* in [\d.]+s/.test(l));
	// mocha, go and playwright; each count or package on a line of its own
	const mocha = lines.filter((l) => /^\s*\d+ (?:passing|failing|pending)\b/.test(l));
	const go = lines.filter((l) => /^(?:ok|FAIL)\s+\S+\s+[\d.(\[]/.test(l));
	const goLost = lines.filter((l) => /^\s*--- FAIL: /.test(l)).length || go.filter((l) => l.startsWith("FAIL")).length;
	const played = lines.filter((l) => /^\s{2}\d+ (?:passed|failed|flaky)(?: \([\d.]+m?s\))?\s*$/.test(l));
	const suites = lines.filter((l) => /^\s*Test (?:Suites:|Files)\s+\d/.test(l));
	const sum = (of: string[], word: string) => of.reduce((n, l) => n + Number(new RegExp(`(\\d+) ${word}\\b`).exec(l)?.[1] ?? 0), 0);
	const said = [...cargo, ...tests, ...pytest, ...played];
	// bun and node give each count a line of its own
	const own = (word: string) => [...output.matchAll(new RegExp(`^\\s*(?:[#ℹ] ${word} (\\d+)|(\\d+) ${word})\\s*$`, "gm"))].map((m) => Number(m[1] ?? m[2]));
	const total = (counts: number[]) => counts.reduce((n, x) => n + x, 0);
	const [pass, fail] = [own("pass"), own("fail")];
	// unittest: "Ran 3 tests in 0.01s", and what became of them two lines below
	const unit = [...output.matchAll(/^Ran (\d+) tests? in [\d.]+s\s+(OK\b.*|FAILED \(.*\))$/gm)].map((m) => {
		const of = (word: string) => Number(new RegExp(`\\b${word}=(\\d+)`).exec(m[2]!)?.[1] ?? 0);
		const [lost, broken] = [of("failures") + of("unexpected successes"), of("errors")];
		return { passed: Math.max(0, Number(m[1]) - lost - broken - of("skipped")), lost, broken };
	});
	const failed = sum(said, "failed") + sum(mocha, "failing") + goLost + total(fail) + total(unit.map((u) => u.lost));
	const verdict = {
		passed: sum(said, "passed") + sum(mocha, "passing") + total(pass) + total(unit.map((u) => u.passed)),
		failed,
		errors: sum(pytest, "errors?") + (pass.length + fail.length ? total(own("errors?")) : 0) + (failed ? 0 : sum(suites, "failed")) + total(unit.map((u) => u.broken)),
		runs: (cargo.length ? 1 : 0) + mocha.filter((l) => l.includes("passing")).length + played.filter((l) => l.includes("passed")).length + tests.length + pytest.length + fail.length + unit.length,
	};
	return verdict.passed + verdict.failed + verdict.errors ? verdict : undefined;
}

/** A line that only a check that failed prints, for one whose exit code the shell line hides. */
const LOST = /^(?:FAIL(?:ED|URE)?\b|error(?:\[\w+\])?:|\S+\(\d+,\d+\): error |.*:\d+:\d+ - error |\s*✖ \d+ problems? \((?!0 errors)|Found [1-9]\d* errors?\b|make: \*\*\* |npm ERR! |ModuleNotFoundError|ImportError|Traceback )/m;
/** What a runner says when there was nothing to run. */
const NOTHING_RAN = /no tests? (?:ran|found|files|to run)|\[no test files\]|\b0 (?:passed|tests|total|pass)\b|Ran 0 tests|^[=\s]*\d+ (?:skipped|deselected)[^\n]* in [\d.]+s/im;
/** Runs the same check more than once, so one verdict in the output is not all of them. */
const MANY = /(?:^|[;&|\n]\s*)(?:for|while|until)\s|\bxargs\b|\bparallel\b|-exec\b|--workspaces?\b|\s-ws\b|\s(?:-r|--recursive|--all)\b|\b(?:turbo|nx|lerna)\b/;
const TESTS = /^(?:(?:python[\d.]*|uv|poetry) .*)?\b(?:pytest|unittest|jest|vitest|mocha|ava|tox|nose2|nextest|ctest|rspec|phpunit|playwright)\b|^\S+(?: run)? test(?:s|:\S+)?\b|(?:^|\/)(?:run[-_]?)?tests?\.\w+\b| --test\b/;
/** A check in a word or two: "Tests", "tsc", "lint". The whole command is one click away. */
export function checkName(check: string): string {
	if (TESTS.test(check)) return "Tests";
	const words = check.split(" ").filter((w) => !w.startsWith("-"));
	const program = lastPart(words[0] ?? "");
	if (/^(?:npm|pnpm|yarn|bun)$/.test(program)) return lastPart((words[1] === "run" ? words[2] : words[1]) ?? program);
	if (/^(?:python[\d.]*|node|bun|sh|bash|zsh)$/.test(program)) return lastPart(words[1] ?? program);
	return /^(?:make|just|cargo|go|swift|dotnet|deno|gradle|gradlew|mvn)$/.test(program) && words[1] ? `${program} ${words[1]}` : program;
}

// ---------- the steps ----------
interface Step {
	name: string;
	own: ToolRenderers | undefined;
	args: any;
	theme: Theme;
	context: any;
	result?: any;
	/** When it was first seen running. */
	since?: number;
}
/** Calls with no words between them. */
interface Group {
	turn: Turn;
	ids: string[];
	/** What the agent said right before them. */
	heading: string;
	/** One call with a row of its own (an agent), not a line of pills. */
	apart: boolean;
	open: boolean;
	/** The steps shown whole. */
	whole: Set<string>;
}
/** Everything between one message of the person and the next. */
interface Turn {
	groups: Group[];
	/** The agent is done with it: what is left to read is its answer. */
	settled: boolean;
	open: boolean;
	/** Replies without a call, by their time; `back` when a gate sent one back. */
	replies: Map<number, { said: string; back: boolean }>;
	/** Goes up with every change, so that a finished line costs nothing per frame. */
	version: number;
}
type Mouse = { type: string; button: string; y: number };
/** How a call that draws itself went, for the pill that stands for it once the work is folded. */
type Told = (step: { args: any; text: string; details: any; isError: boolean }) => { name: string; word: string; tone: "ok" | "warn" | "bad" };

/** While Atlas works, this many of the newest groups are on screen; older ones are in the line above them. */
const LIVE = 3;

const running = (s: Step) => !!s.context.isPartial;
/** grep and its like say "nothing found" with exit code 1. */
const foundNothing = (s: Step) => {
	if (!/^(?:\(no output\)|0)?\s*(?:Command exited with code 1)?$/.test(textOf(s.result?.content).trim())) return false;
	// a pipe answers with its last command; after && or ; it could be any of them
	const commands = commandsOf(commandOf(s)).filter((c) => c.argv[0] !== "cd");
	return commands.slice(0, -1).every((c) => c.after === "|") && /^(?:rg|grep|egrep|git grep|diff|cmp|test|\[)(?: |$)/.test(commands.at(-1)?.argv.join(" ") ?? "");
};
const failed = (s: Step) => !running(s) && !!s.context.isError && !foundNothing(s);
const held = (s: Step) => (failed(s) ? heldBack(textOf(s.result?.content)) : undefined);
/** The person stopped it: nothing broke. */
const stopped = (s: Step) => failed(s) && /^(?:(?:Operation|Request|Command|Tool execution)(?: was)? aborted|Aborted)\b/i.test(textOf(s.result?.content).trim().split("\n").at(-1) ?? "");
const several = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

/** The step's words; a plan says the item that is worked on. */
function words(s: Step): Pick<Call, "verb" | "target"> {
	if (s.name !== "todo_write") return wordsOf(s.name, s.args);
	const now = todosOf(s).find((t) => t?.status === "in_progress");
	return { verb: "Plan", target: String(now?.content ?? "").replace(/^\[\w+\]\s*/, "") };
}
const commandOf = (s: Step) => String(s.args?.command ?? s.args?.code ?? s.args?.commands?.join?.("\n") ?? "");
const FILES = /^(?:read|edit|write|ls|find|grep|todo_write)$/;
/** Two steps with the same key tried the same thing: the same file, the same command, or the same checks in the same folder. */
function keyOf(s: Step): string {
	if (s.args?.agent) return `${s.name} ${s.args.agent}`;
	const { verb, target } = words(s);
	const command = commandOf(s);
	// a file is tried again with other words; a call to another service is another call
	if (verb !== "Run" || !command) return `${s.name} ${verb} ${FILES.test(s.name) ? target : JSON.stringify(s.args)}`;
	const checks = commandsOf(command).filter((c) => isCheck(c.argv));
	if (!checks.length) return `${s.name} ${command.trim()}`;
	return JSON.stringify(commandsOf(command).filter((c) => c.argv[0] === "cd" || checks.some((k) => k.argv.join(" ") === c.argv.join(" "))).map((c) => [c.env, c.argv]));
}
const todosOf = (s: Step): any[] => (Array.isArray(s.args?.todos) ? s.args.todos : []);

const FINDS = new Set(["grep", "egrep", "rg", "ag", "find", "fd", "ls", "tree", "wc", "which", "stat", "file", "du", "pwd", "sort", "uniq", "cut", "awk", "jq", "echo", "true", "cd"]);
const SHOWS = new Set(["cat", "head", "tail", "nl", "bat", "less", "sed"]);
/** A command that only looks: the files it shows, or none when it searches. Undefined for one that could change something. */
function looksAt(s: Step): string[] | undefined {
	const command = commandOf(s);
	// tidy() cuts a long command, and what it cut could be the part that writes
	if (words(s).verb !== "Run" || !command || command.length > 500 || command.split("\n").length > 20) return undefined;
	if (/>/.test(command.replace(/"(?:\\.|[^"\\])*"|'[^']*'/g, "").replace(/\d?>&\d|&?\d?>{1,2}\s*\/dev\/null/g, ""))) return undefined;
	const files: string[] = [];
	for (const c of commandsOf(command)) {
		const [program = "", ...args] = [c.argv[0]?.split("/").at(-1), ...c.argv.slice(1)];
		const first = args.find((a) => !a.startsWith("-"));
		if (program === "git" ? !/^(?:log|show|diff|status|blame|grep|ls-files|rev-parse|shortlog)$/.test(first ?? "") : !FINDS.has(program) && !SHOWS.has(program)) return undefined;
		if (args.some((a) => /^(?:-exec(?:dir)?|-delete|-ok|-fprint\w*|--output.*|--in-place.*)$/.test(a)) || (program === "sed" && args.some((a) => /^-[a-zA-Z]*i/.test(a)))) return undefined;
		if ((program === "sort" && args.some((a) => /^-[a-zA-Z]*o|^--output/.test(a))) || (program === "uniq" && args.filter((a) => !a.startsWith("-")).length > 1) || (program === "awk" && args.some((a) => /system\s*\(|[>|]/.test(a)))) return undefined;
		if (SHOWS.has(program)) files.push(...args.filter((a) => /[\w-]\.\w+$/.test(a) && !/^[-\d]/.test(a)));
	}
	return files;
}

/** The program a command wanted and this machine does not have. */
function missing(s: Step): string | undefined {
	if (!failed(s)) return undefined;
	const said = clean(textOf(s.result?.content));
	const name = /(?:^|[\s:])([\w.@/-]+): (?:command )?not found\s*$/m.exec(said)?.[1] ?? /command not found: ([\w.@/-]+)/.exec(said)?.[1] ?? /No module named '?([\w.]+)/.exec(said)?.[1];
	if (!name) return undefined;
	// only the program itself: a module the project's own code cannot import, or a line a script printed, is a failure
	const wanted = commandsOf(commandOf(s)).some((c) => (/code 127\s*$/.test(said.trim()) ? c.argv[0] === name : c.argv[c.argv.indexOf("-m") + 1] === name && c.argv.includes("-m")));
	return wanted ? name : undefined;
}

/** What a check said; `good` is undefined when the shell line hides it. Undefined for any other step. */
function checkOf(s: Step): { good: boolean | undefined; label: string } | undefined {
	if (running(s) || held(s) || stopped(s) || missing(s) || words(s).verb !== "Run") return undefined;
	const checks = checksIn(commandOf(s));
	if (!checks.length) return undefined;
	const names = [...new Set(checks.map((c) => clean(checkName(c.check))))];
	const call = (of: string[]) => cut(of.join(" and "), 28);
	const said = clean(textOf(s.result?.content));
	const verdict = verdictOf(said);
	const ran = verdict ? verdict.passed + verdict.failed + verdict.errors : 0;
	if (verdict?.failed) return { good: false, label: verdict.failed === ran ? `${several(ran, "test")} failed` : `${verdict.failed} of ${several(ran, "test")} failed` };
	if (verdict?.errors) return { good: false, label: `${several(verdict.errors, "error")} in the tests` };
	// the tests were counted and passed, so it was another one that failed
	const others = verdict ? names.filter((n) => n !== "Tests") : names;
	if (failed(s)) return { good: false, label: `${call(others.length ? others : names)} failed` };
	const sure = checks.every((c) => c.counts);
	if (!sure && !(verdict && verdict.runs >= checks.length && !MANY.test(commandOf(s)))) return !verdict && LOST.test(said) ? { good: false, label: `${call(names)} failed` } : { good: undefined, label: `${call(names)}: result unclear` };
	if (verdict) return { good: true, label: `${several(verdict.passed, "test")} passed` };
	return names.includes("Tests") && NOTHING_RAN.test(said) ? { good: undefined, label: "No tests ran" } : { good: true, label: `${call(names)} passed` };
}

/** The steps whose failure still stands: nothing after them did the same thing with success. */
function openIn(steps: readonly Step[]): Set<Step> {
	const settled = steps.filter((s) => !running(s));
	const keys = settled.map(keyOf);
	const checks = new Map(settled.map((s) => [s, checkOf(s)] as const));
	const lost = (s: Step) => (checks.get(s) ? checks.get(s)!.good === false : failed(s));
	return new Set(settled.filter((s, i) => lost(s) && !settled.some((later, k) => k > i && keys[k] === keys[i] && !held(later) && !stopped(later) && (!failed(later) || !!checks.get(later)) && (!checks.get(s) || checks.get(later)?.good !== undefined))));
}

/** An edit that a check before it says nothing about; text is not checked. */
const changesCode = (s: Step) => !running(s) && !failed(s) && /^(?:Edit|Write)$/.test(words(s).verb) && !/\.(?:md|mdx|txt|rst)$/i.test(String(s.args?.path ?? s.args?.file_path ?? ""));

/** A pill and how soon it goes when the line is too narrow: the highest number first, and 0, trouble and what runs, never. */
type Pill = { segment: Segment; drop: number };

/** What a line of pills can say about `steps`. `all` are the steps of the whole turn, in which a failure may have been put right. */
function pillsOf(steps: Step[], all: Step[], told: Map<string, Told>): { pills: Pill[]; why?: Step } {
	const t = tokens();
	const pills: Pill[] = [];
	// blue finds out, violet changes, teal is another agent, grey is routine: green, amber and red stay for how it went
	const agent = mix(t.ok, t.info, 0.5);
	const add = (label: string, drop: number, look: Parameters<typeof button>[1] | (string & {}) = "plain") => {
		const text = clean(label).replace(/\s+/g, " ").trim();
		pills.push({ segment: look.startsWith("#") ? { ...button(text), ink: look } : button(text, look as any), drop });
	};
	const seen = steps.filter((s) => !silent(s.name, s.args) || failed(s));
	const settled = seen.filter((s) => !running(s));
	const last = settled.at(-1);
	const checks = new Map(settled.flatMap((s) => {
		const said = checkOf(s);
		return said ? [[s, said] as const] : [];
	}));
	const good = settled.filter((s) => !failed(s) && !checks.has(s) && !told.has(s.name));
	const kinds = new Map<string, Step[]>();
	const files = new Map<Step, string[]>();
	for (const s of good) {
		const { verb } = words(s);
		// Pi's models read and search with shell commands: they are told apart from the ones that do something
		const shown = looksAt(s);
		if (shown?.length) files.set(s, shown);
		const kind = shown ? (shown.length ? "Read" : "Search") : verb === "Write" ? "Edit" : verb === "Find" || verb === "List" ? "Search" : verb;
		kinds.set(kind, [...(kinds.get(kind) ?? []), s]);
	}
	const order = ["Read", "Search", "Run", "Edit"];
	const rank = (kind: string) => (order.indexOf(kind) + 1 || order.length + 1);
	for (const [kind, of] of [...kinds].sort(([a], [b]) => rank(a) - rank(b))) {
		const targets = [...new Set(of.flatMap((s) => files.get(s) ?? [words(s).target]))];
		const one = targets.length === 1 ? cut(clean(targets[0]!), 28) : "";
		if (kind === "Read") add(`Read ${one ? lastPart(one) : several(targets.length, "file")}`, 7, t.info);
		else if (kind === "Search") add(one ? `${words(of[0]!).verb === "Run" ? "Looked:" : "Searched"} ${one}` : `${of.length} lookups`, 9, t.info);
		else if (kind === "Run") add(`Ran ${one || several(of.length, "command")}`, 8);
		else if (kind === "Edit") {
			const count = (sign: RegExp) => of.reduce((n, s) => n + Number(sign.exec(outcomeOf(s.name, s.args, s.result, false, 80).note.map((x) => x.text).join(""))?.[1] ?? 0), 0);
			const [added, removed] = [count(/\+(\d+)/), count(/−(\d+)/)];
			add(`Edited ${one ? lastPart(one) : several(targets.length, "file")}${added || removed ? ` +${added}` : ""}${removed ? ` −${removed}` : ""}`, 2, t.accent);
		} else if (kind === "Plan") {
			// the panel has the plan, or the row above the prompt
			const todos = todosOf(of.at(-1)!);
			if (panel.off) add(`Plan ${todos.filter((x) => x?.status === "completed").length} of ${todos.length}`, 6);
		} else if (kind !== "Atlas") add(of.length === 1 || one ? `${kind} ${one}` : `${kind} ${of.length} times`, 10);
	}
	const open = openIn(all);
	const agents = settled.filter((s) => told.has(s.name)).map((s) => ({ s, ...told.get(s.name)!({ args: s.args, text: textOf(s.result?.content), details: s.result?.details, isError: !!s.context.isError }) }));
	const fine = agents.filter((a) => a.tone === "ok");
	if (fine.length) add(fine.length === 1 ? `✓ ${fine[0]!.name} ${fine[0]!.word}` : `✓ ${fine.length} agents`, 5, agent);
	for (const a of agents.filter((a, i) => a.tone !== "ok" && !agents.some((b, k) => k > i && b.name === a.name && b.tone === "ok"))) add(`${a.tone === "bad" ? "✕" : "▲"} ${a.name} ${a.word}`, a.tone === "bad" ? 0 : 1, a.tone);
	// what was put right later in the turn is no news any more
	const lost = settled.filter((s) => open.has(s) && !told.has(s.name));
	const waiting = lost.filter((s) => held(s) && s !== last).length;
	if (waiting) add(`▲ ${waiting} held back`, 0, "warn");
	if (lost.some(stopped)) add("■ stopped", 0, "warn");
	for (const name of new Set(lost.map(missing).filter(Boolean))) add(`▲ ${name} isn't installed`, 4, "warn");
	const broken = lost.filter((s) => !held(s) && !stopped(s) && !missing(s));
	const bad = broken.filter((s) => checks.get(s)?.good === false).at(-1);
	const before = broken.filter((s) => s !== bad && (s !== last || checks.has(s))).length;
	// the work went on after it, so it is told without alarm; red is for a check that still fails and for what just broke
	if (before) add(`✕ ${several(before, broken.every((s) => words(s).verb === "Run") ? "command" : "step")} failed`, 0);
	if (bad) add(`✕ ${checks.get(bad)!.label}`, 0, "bad");
	// the last word of the checks; a pass beside a failure of another one still says something
	const [final, end] = [...checks].at(-1)?.slice() as [Step, NonNullable<ReturnType<typeof checkOf>>] | undefined ?? [];
	const pass = end?.good ? ([final, end] as const) : [...checks].filter(([, c]) => c.good).at(-1);
	// what was edited after it was not checked by it
	const stale = pass && all.slice(all.indexOf(pass[0]!) + 1).some(changesCode);
	if (pass) add(stale ? `${pass[1].label} before the last edit` : `✓ ${pass[1].label}`, stale ? 3 : 1, stale ? "plain" : "ok");
	if (end && end.good === undefined) add(`▲ ${end.label}`, 1, "warn");
	if (last && held(last) && open.has(last)) add("▲ held back by Atlas", 0, "warn");
	else if (last && broken.includes(last) && !checks.has(last)) {
		const { verb, target } = words(last);
		add(`✕ ${verb === "Run" ? "" : `${verb} `}${cut(clean(target), 28)} failed`, 0, "bad");
	}
	// the row above the prompt says what runs; only without it the line does
	const now = panel.doing ? [] : seen.filter(running);
	if (now[0]) {
		const { verb, target } = words(now[0]);
		add(`${spinNow()} ${verb} ${cut(clean(target), 40)}${now.length > 1 ? ` and ${now.length - 1} more` : ""}`, 0, t.accent);
	}
	return { pills, ...(last && open.has(last) && !missing(last) && !stopped(last) ? { why: last } : {}) };
}

/** The line itself. Pills that do not fit go whole, the least telling first; those that must stay are cut, the widest first. */
function pillRow(open: boolean, pills: Pill[], width: number): string {
	const kept = [...pills];
	const cells = (p: Pill) => visibleWidth(p.segment.text);
	const size = () => kept.reduce((sum, p) => sum + cells(p) + 1, 3);
	while (kept.length > 1 && size() > width) {
		const worst = Math.max(...kept.map((p) => p.drop));
		if (!worst) break;
		kept.splice(kept.findLastIndex((p) => p.drop === worst), 1);
	}
	while (size() > width) {
		const widest = Math.max(...kept.map(cells));
		const at = kept.findIndex((p) => cells(p) === widest);
		if (widest > 5) kept[at] = { ...kept[at]!, segment: { ...kept[at]!.segment, text: ` ${cut(kept[at]!.segment.text.trim(), widest - 3)} ` } };
		else if (kept.length > 1) kept.pop();
		else break;
	}
	return row([{ text: ` ${icon(open ? "opened" : "shut") || (open ? "v" : ">")} `, ink: "sub" }, ...kept.flatMap((p, i) => (i ? [space(), p.segment] : [p.segment]))], width, visibleWidth).line;
}

/** All of one step: Pi's own drawing of the call and its result, or the text. */
function wholeOf(s: Step, width: number): string[] {
	const room = Math.max(1, width - 6);
	const context = { ...s.context, expanded: true, state: (s.context.state.own ??= {}), lastComponent: undefined };
	try {
		const call = s.own?.renderCall?.(s.args, s.theme, context).render(room) ?? [];
		const result = s.result && (s.own?.renderResult ? s.own.renderResult(s.result, { expanded: true, isPartial: running(s) }, s.theme, context).render(room) : undefined);
		// the plan's own first line says what the row above it says
		return [...(s.name === "todo_write" ? call.slice(1) : call), ...(result ?? clean(textOf(s.result?.content)).split("\n").map((l) => cut(l, room)))].map((l) => `     ${l}`);
	} catch {
		return under(clean(textOf(s.result?.content)).split("\n"), width, "sub");
	}
}

const FOR_YOU = /\b(?:careful|caution|warning|beware|heads[- ]up|important|attention|danger|urgent|(?:you(?:\'ll)?|please) (?:have to|need to|must|should|will need|rotate|check|decide|confirm)|DECISION NEEDED)\b/i;
/** Words of the agent short enough to be the heading of the calls below them; undefined for ones that stay as they were said. */
export function headingOf(text: string): string | undefined {
	const said = text.trim();
	const header = headerOf(said);
	if (header && (header.phase.id === "done" || header.phase.id === "blocked")) return undefined;
	const rest = header ? header.rest.trim() : said;
	// a question or a warning is for the person: it stays in the conversation
	if (/\?(?:\s|["')*_]|$)/.test(rest) || FOR_YOU.test(rest)) return undefined;
	return rest.length <= 280 && rest.split("\n").filter((l) => l.trim()).length <= 3 && !/```|^\s*\|/m.test(rest) ? said : undefined;
}
const unmarked = (text: string) => clean(text).replace(/^\s*#+\s+/gm, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/\*\*|__|`/g, "");

/** The heading drawn: the phase as a label with what it is about, or the words themselves. */
function headingRows(heading: string, width: number, now: boolean): string[] {
	const header = headerOf(heading);
	const room = Math.max(1, width - 2);
	const say = (text: string, bold: boolean) => wrapped(unmarked(text), room).slice(0, 5).map((l) => ` ${paint(l, { ink: now ? "text" : "sub", bold })}`);
	if (!header) return say(heading, false);
	const label = labelOf(header);
	const state = cut(unmarked(header.state), Math.max(0, room - visibleWidth(label.text) - 2));
	return [row([space(), label, space(2), { text: state, ink: now ? "text" : "sub", bold: now }], width, visibleWidth).line, ...(header.rest.trim() ? say(header.rest.trim(), false) : [])];
}
function wrapped(text: string, cells: number): string[] {
	const out: string[] = [];
	for (const line of text.split("\n").map((l) => l.trim()).filter(Boolean)) {
		let at = "";
		for (const word of line.split(/\s+/)) {
			if (at && visibleWidth(`${at} ${word}`) > cells) {
				out.push(at);
				at = "";
			}
			at = cut(at ? `${at} ${word}` : word, cells);
		}
		if (at) out.push(at);
	}
	return out;
}

type Spots = ((() => void) | undefined)[];
type Folding = ReturnType<typeof folding>;
let active: Folding | undefined;
/** For a tool that draws itself (cards.ts): its row goes into the line of pills with the rest of a finished turn. */
export const besides = (name: string, own: ToolRenderers, told: Told): ToolRenderers => active?.apart(name, own, told) ?? own;
/** What runs now in words, and since when; undefined between two calls. */
export const stepNow = (): { text: string; since: number } | undefined => active?.now();
/** For Pi's messages (screen.ts): true for one whose words stand as the heading of its calls, or whose place another took. */
export const foldedAway = (message: any): boolean => active?.hides(message) ?? false;
/** The refusal a gate wrote into the conversation, once the turn it belongs to is over. */
export const refusalGone = (card: object, expanded: boolean): boolean => !expanded && (active?.over(card) ?? false);

const DOING: Record<string, string> = { Read: "Reading", Edit: "Editing", Write: "Writing", Run: "Running", Search: "Searching for", Find: "Looking for", List: "Listing", Plan: "Updating the plan", Agent: "Waiting for" };

/** Which calls belong together, and the renderers that draw them so. */
export function folding() {
	const groups = new Map<string, Group>();
	const steps = new Map<string, Step>();
	const told = new Map<string, Told>();
	/** Tools with a row of their own: they end a run of steps. */
	const own = new Set(["atlas_agent", "atlas_team"]);
	const cards = new WeakMap<object, Turn>();
	const answered = new Map<number, Turn>();
	const newTurn = (settled = false): Turn => ({ groups: [], settled, open: false, replies: new Map(), version: 0 });
	let turn = newTurn(true);
	let current: Group | undefined;
	let heading = "";
	/** Where a message that streams in begins: it is walked again with every piece of it. */
	let start: { current: Group | undefined; heading: string } = { current: undefined, heading: "" };

	/** Places the calls of a reply. It is asked again with every piece that streams in, so it starts over each time. */
	function walk(message: any) {
		({ current, heading } = start);
		for (const part of Array.isArray(message?.content) ? message.content : []) {
			if (part?.type === "text" && part.text?.trim()) {
				current = undefined;
				heading = headingOf(part.text) ?? "";
			}
			if (part?.type !== "toolCall") continue;
			const known = groups.get(part.id);
			if (known) {
				current = known.apart ? undefined : known;
				heading = "";
				continue;
			}
			const apart = own.has(part.name);
			if (apart || !current) turn.groups.push((current = { turn, ids: [], heading, apart, open: false, whole: new Set() }));
			heading = "";
			groups.set(part.id, current);
			current.ids.push(part.id);
			turn.version++;
			if (apart) current = undefined;
		}
	}
	/** The last reply, while nothing has happened since that explains another one. */
	let final: { back: boolean } | undefined;
	/** A gate refused it. */
	function refused() {
		if (final) final.back = true;
		final = undefined;
	}
	function begin(message: any) {
		// Pi goes on by itself after a reply only when a gate sent that back; its refusal is no message of its own here
		if (message?.role === "assistant" || message?.customType === "atlas-stop") refused();
		else final = undefined;
		if (message?.role === "user") {
			settle();
			turn = newTurn();
		}
		if (message?.role === "user" || (message?.role === "custom" && message.display !== false)) [current, heading] = [undefined, ""];
		start = { current, heading };
		if (message?.role === "assistant") walk(message);
	}
	function end(message: any) {
		if (message?.role !== "assistant") return;
		walk(message);
		const said = textOf(message.content).trim();
		if (said && message.timestamp && !message.content.some((c: any) => c?.type === "toolCall")) {
			final = { back: false };
			turn.replies.set(message.timestamp, Object.assign(final, { said }));
			answered.set(message.timestamp, turn);
		}
		start = { current, heading };
	}
	function settle() {
		final = undefined;
		if (turn.settled) return;
		turn.settled = true;
		turn.version++;
	}
	/** The conversation as Pi draws it again: after a start, a compaction, a jump in the tree. */
	function again(ctx: any) {
		groups.clear();
		answered.clear();
		turn = newTurn();
		current = undefined;
		heading = "";
		const session = ctx?.sessionManager;
		for (const entry of session?.buildContextEntries?.() ?? session?.getBranch?.() ?? []) {
			if (entry.type === "message") {
				begin(entry.message);
				end(entry.message);
			} else if (entry.type === "custom_message" && entry.customType === "atlas-stop") {
				refused();
				[current, heading] = [undefined, ""];
			} else if (entry.type === "custom_message" ? entry.display !== false : entry.type === "compaction" || entry.type === "branch_summary") [current, heading] = [undefined, ""];
			start = { current, heading };
		}
		// a compaction can come in the middle of the work
		if (ctx?.isIdle?.() !== false) settle();
		for (const id of steps.keys()) if (!groups.has(id)) steps.delete(id);
	}

	const stepsOf = (g: Group) => g.ids.flatMap((id) => (steps.has(id) ? [[id, steps.get(id)!] as const] : []));
	/** The groups of a turn that something is drawn for. */
	const drawnIn = (t: Turn) => t.groups.filter((g) => g.ids.some((id) => steps.has(id)));
	/** How many of the oldest groups stand in one line. A group on its own takes no less room folded. */
	function foldedIn(t: Turn, all = drawnIn(t)): number {
		if (t.settled) return all.length;
		return all.length > LIVE + 1 ? all.length - LIVE : 0;
	}

	/** What the component of call `id` draws: `self` where a call with a row of its own shows it. Undefined: nothing. */
	function linesFor(group: Group, id: string, width: number): { lines: string[]; spots: Spots; self: boolean } {
		const t = group.turn;
		const nothing = { lines: [], spots: [], self: false };
		if (stepsOf(group)[0]?.[0] !== id) return nothing;
		const all = drawnIn(t);
		const at = all.indexOf(group);
		const folded = foldedIn(t, all);
		const whole = all.flatMap((g) => stepsOf(g).map(([, s]) => s));
		const change = (f: () => void) => () => {
			f();
			t.version++;
		};
		const lines: string[] = [];
		const spots: Spots = [];
		// a finished turn of one group needs no second line around it
		const single = t.settled && all.length === 1 && !group.apart;
		if (folded && !single) {
			if (at === 0) {
				const { pills } = pillsOf(all.slice(0, folded).flatMap((g) => stepsOf(g).map(([, s]) => s)), whole, told);
				if (pills.length) {
					spots[lines.length] = change(() => (t.open = !t.open));
					lines.push(pillRow(t.open, pills, width));
				}
			}
			if (at < folded && !t.open) return { lines, spots, self: false };
			if (at === 0 && lines.length) lines.push("");
		}
		const mine = pillsOf(stepsOf(group).map(([, s]) => s), whole, told);
		const newest = !t.settled && at === all.length - 1;
		if (group.heading && !(single && !group.open)) lines.push(...headingRows(group.heading, width, newest));
		if (group.apart) return { lines, spots, self: true };
		if (!mine.pills.length) return { lines, spots, self: false };
		const row = lines.length;
		spots[row] = change(() => (group.open = !group.open));
		lines.push(pillRow(group.open, mine.pills, width));
		if (!group.open) {
			// the reason of a failure matters while it is the last thing that happened
			if (newest && mine.why) lines.push(...outcomeOf(mine.why.name, mine.why.args, mine.why.result, true, width).body);
			return { lines, spots, self: false };
		}
		for (const [each, s] of stepsOf(group)) {
			const state: Call["state"] = running(s) ? "running" : held(s) || stopped(s) || missing(s) ? "warned" : failed(s) ? "failed" : "done";
			const note = running(s) || s.name === "todo_write" ? [] : outcomeOf(s.name, s.args, s.result, failed(s), width).note;
			spots[lines.length] = change(() => void (group.whole.delete(each) || group.whole.add(each)));
			lines.push(`  ${callRow({ ...words(s), state, note, ms: s.context.durationMs }, width - 2)}`);
			if (group.whole.has(each)) lines.push(...wholeOf(s, width));
		}
		return { lines, spots, self: false };
	}

	const groupOf = (context: any) => (context.expanded ? undefined : groups.get(context.toolCallId));
	/** What is known of a call from now on. */
	function keep(context: any, patch: Partial<Step>) {
		const id = context.toolCallId;
		if (!id) return;
		const before = steps.get(id);
		steps.set(id, { ...(before ?? {}), context, ...patch, ...(context.isPartial ? { since: before?.since ?? Date.now() } : {}) } as Step);
		const group = groups.get(id);
		if (group) group.turn.version++;
	}

	/** Draws the lines of a turn in the place of the call that `context` is about; `single` is the call as it draws itself. */
	function placed(context: any, single: any, live: (t: Turn) => boolean) {
		let kept: { version: number; group: Group; spots: Spots; self: boolean; rows: number } | undefined;
		let moving = false;
		const all = drawn(
			(width) => {
				const group = groupOf(context)!;
				const { lines, spots, self } = linesFor(group, context.toolCallId, width);
				kept = { version: group.turn.version, group, spots, self, rows: lines.length };
				moving = live(group.turn);
				return lines;
			},
			() => moving || kept?.group !== groupOf(context) || kept?.version !== kept?.group.turn.version,
		);
		return {
			render(width: number): string[] {
				if (!groupOf(context)) return single.render(width);
				const lines = all.render(width);
				return kept?.self ? [...lines, ...single.render(width)] : lines;
			},
			handleMouse(event: Mouse) {
				if (!groupOf(context)) return single.handleMouse?.(event);
				if (kept?.self && event.y >= kept.rows) return single.handleMouse?.({ ...event, y: event.y - kept.rows });
				if (event.type !== "click" || event.button !== "left") return undefined;
				const act = kept?.spots[event.y];
				act?.();
				if (act) context.invalidate?.();
				// a click on the text does nothing: unanswered, Pi would open the whole call
				return { handled: true };
			},
			invalidate() {
				single.invalidate?.();
				all.invalidate();
			},
		} as any;
	}
	const spinning = (t: Turn) => !panel.doing && t.groups.some((g) => stepsOf(g).some(([, s]) => running(s)));

	/** `alone` draws a call that has no place in a run, and every call while ctrl+o has them open. */
	function fold(name: string, pi: ToolRenderers | undefined, alone: ToolRenderers): ToolRenderers {
		return {
			renderShell: "self",
			renderCall(args: any, theme: Theme, context: any) {
				keep(context, { name, own: pi, args, theme });
				return placed(context, alone.renderCall!(args, theme, context), spinning);
			},
			renderResult(result: any, options: any, theme: Theme, context: any) {
				keep(context, { name, own: pi, args: context.args, theme, result });
				const single = alone.renderResult!(result, options, theme, context);
				return { render: (width: number) => (groupOf(context) ? [] : single.render(width)), invalidate: () => single.invalidate?.() } as any;
			},
		};
	}
	/** A tool that keeps its own row while Atlas works, and is a pill once the turn is folded. */
	function apart(name: string, renderers: ToolRenderers, say?: Told): ToolRenderers {
		own.add(name);
		if (say) told.set(name, say);
		if (!renderers.renderCall) return renderers;
		const shows = (context: any) => {
			const group = groupOf(context);
			if (!group) return true;
			const all = drawnIn(group.turn);
			return group.turn.open || all.indexOf(group) >= foldedIn(group.turn, all);
		};
		return {
			...renderers,
			renderCall(args: any, theme: Theme, context: any) {
				keep(context, { name, own: renderers, args, theme });
				return placed(context, renderers.renderCall!(args, theme, context), spinning);
			},
			...(renderers.renderResult
				? {
						renderResult(result: any, options: any, theme: Theme, context: any) {
							keep(context, { name, own: renderers, args: context.args, theme, result });
							const single: any = renderers.renderResult!(result, options, theme, context);
							return { render: (width: number) => (shows(context) ? single.render(width) : []), handleMouse: (event: any) => single.handleMouse?.(event), invalidate: () => single.invalidate?.() } as any;
						},
					}
				: {}),
		};
	}

	const it = {
		fold,
		apart,
		now(): { text: string; since: number } | undefined {
			const at = turn.groups.flatMap((g) => stepsOf(g).map(([, s]) => s)).filter((s) => running(s) && s.context.executionStarted !== false);
			const s = at.at(-1);
			if (!s) return undefined;
			const { verb, target } = told.has(s.name) ? { verb: "Agent", target: told.get(s.name)!({ args: s.args, text: "", details: undefined, isError: false }).name } : words(s);
			const checks = verb === "Run" ? checksIn(commandOf(s)) : [];
			const what = checks.length ? [...new Set(checks.map((c) => checkName(c.check)))].map((n) => (n === "Tests" ? "the tests" : n)).join(" and ") : clean(target).replace(/\s+/g, " ").trim();
			return { text: `${verb === "Plan" ? DOING.Plan : `${DOING[verb] ?? verb} ${what}`}${at.length > 1 ? ` and ${at.length - 1} more` : ""}`.trim(), since: s.since ?? Date.now() };
		},
		hides(message: any): boolean {
			const parts: any[] = Array.isArray(message?.content) ? message.content : [];
			const ids = parts.filter((p) => p?.type === "toolCall").map((p) => p.id);
			if (!ids.length) {
				// a gate sent this reply back; the one that came instead says as much
				const mine = message?.timestamp;
				const t = answered.get(mine);
				return !!t && t.settled && !t.open && replaced(t, mine);
			}
			const group = groups.get(ids[0]);
			if (!group || ids.some((id) => steps.get(id)?.context.expanded || !steps.has(id))) return false;
			if (message.stopReason === "length") return false;
			return parts.every((p) => p?.type !== "text" || !p.text?.trim() || headingOf(p.text) !== undefined) && parts.findLastIndex((p) => p?.type === "text" && p.text?.trim()) < parts.findLastIndex((p) => p?.type === "toolCall");
		},
		over(card: object): boolean {
			if (!cards.has(card)) cards.set(card, turn);
			const t = cards.get(card)!;
			return t.settled && !t.open;
		},
		listen(view: { on?(event: string, handler: (event: any, ctx: any) => unknown): void } | undefined) {
			active = it;
			view?.on?.("session_start", (_event, ctx) => {
				// the steps say what happens; a "Thinking..." line between two of them says nothing
				ctx?.ui?.setHiddenThinkingLabel?.("");
				again(ctx);
			});
			view?.on?.("session_tree", (_event, ctx) => again(ctx));
			view?.on?.("session_compact", (_event, ctx) => {
				again(ctx);
				[current, heading] = [undefined, ""]; // Pi puts its notice at the end, and what comes next stands below it
				start = { current, heading };
			});
			view?.on?.("message_start", (event) => begin(event.message));
			view?.on?.("message_update", (e) => void (e.message?.role === "assistant" && walk(e.message)));
			view?.on?.("message_end", (e) => end(e.message));
			view?.on?.("agent_start", () => {
				// a gate sent the work back, or a loop goes on: the same turn is open again
				if (turn.settled) [turn.settled, turn.version] = [false, turn.version + 1];
			});
			view?.on?.("agent_settled", settle);
		},
	};
	/** A reply that a gate sent back goes when the last one says what it said. */
	function replaced(t: Turn, time: number): boolean {
		const mine = t.replies.get(time)!;
		const [last, final] = [...t.replies].at(-1)!;
		if (time === last || !mine.back) return false;
		const wordsIn = (text: string) => new Set(text.toLowerCase().match(/[\p{L}\p{N}_./-]{3,}/gu));
		const [old, now] = [wordsIn(mine.said), wordsIn(final.said)];
		return [...old].filter((w) => now.has(w)).length >= 0.6 * old.size;
	}
	return it;
}
