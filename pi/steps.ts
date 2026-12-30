// The work of a turn, kept out of the way of its answer. Every kind of thing that happens has a line of its own that
// opens with its badge (badge.ts): what was read, run and changed, what a gate said, how the checks went. While Atlas
// works those lines stand under the remark they belong to, and older ones gather in the line above. Once the turn is over
// there is one line of each kind for all of it, under the line "Work", with the answer below. A click on a kind lists
// its steps, a click on a step shows all of it, a click on "Work" opens the parts; ctrl+o still opens Pi's own view.
// Pi keeps one component for each call; the first of a run draws for all of them and the others draw nothing.
import type { Theme, ToolRenderers } from "@earendil-works/pi-coding-agent";
import { headerOf } from "../plugins/atlas/mod/ui/header.ts";
import { badge, indent, isNarrow, type Kind, KINDS, sign } from "./badge.ts";
import { spinNow } from "./board.ts";
import { labelOf } from "./header.ts";
import { button, paint, row, type Segment, space } from "./kit.ts";
import { icon } from "./look.ts";
import { checksIn, isCheck } from "./proof.ts";
import { panel } from "./side.ts";
import { beside, type Call, callRow, clean, cut, drawn, heldBack, kindOfVerb, outcomeOf, silent, textOf, under, visibleWidth, wordsOf } from "./tools.ts";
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
	/** The kinds whose steps are listed. */
	open: Set<Kind>;
}
/** Everything between one message of the person and the next. */
interface Turn {
	groups: Group[];
	/** The agent is done with it: what is left to read is its answer. */
	settled: boolean;
	/** Its parts are shown, not one line of each kind for all of it. */
	open: boolean;
	/** The kinds whose steps are listed while it is folded. */
	kinds: Set<Kind>;
	/** The steps shown whole. */
	whole: Set<string>;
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
	// two agents of one role have two jobs, told apart by their names, else by what they were asked
	if (s.args?.agent) return `${s.name} ${String(s.args.agent).replace(/^\w+:/, "")} ${s.args.name ?? s.args.task ?? ""}`;
	const { verb, target } = words(s);
	const command = commandOf(s);
	// a file is tried again with other words; a call to another service is another call
	if (verb !== "Run" || !command) return `${s.name} ${verb} ${FILES.test(s.name) ? target : JSON.stringify(s.args)}`;
	const checks = commandsOf(command).filter((c) => isCheck(c.argv));
	if (!checks.length) return `${s.name} ${command.trim()}`;
	return JSON.stringify(commandsOf(command).filter((c) => c.argv[0] === "cd" || checks.some((k) => k.argv.join(" ") === c.argv.join(" "))).map((c) => [c.env, c.argv]));
}
/** A cut-off agent names the run that a later call may take up again. */
const takesUp = (later: Step, s: Step) => !!later.args?.resume && textOf(s.result?.content).split(/[^\w-]+/).includes(String(later.args.resume));
const sameJob = (later: Step, s: Step) => keyOf(later) === keyOf(s) || takesUp(later, s);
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
/** Everything of one kind: what it was about, and how it went. */
interface Line {
	kind: Kind;
	text: string;
	/** Said after it where there is room. */
	more: string;
	pills: Pill[];
	tone?: "ok" | "warn" | "bad";
}
/** The order of the lines, how soon each goes from a line that tells them all, and its words there. */
const ORDER: [Kind, number, string][] = [["read", 7, "Read"], ["search", 9, "Searched"], ["plan", 6, "Plan"], ["run", 8, "Ran"], ["edit", 2, "Edited"], ["tool", 10, ""], ["atlas", 10, "Atlas"], ["agent", 5, ""], ["gate", 0, "Gate:"], ["check", 1, ""]];

const isCheckRun = (s: Step) => words(s).verb === "Run" && checksIn(commandOf(s)).length > 0;
/** Pi's models read and search with shell commands: they are told apart from the ones that do something. */
function lookKind(s: Step): Kind | undefined {
	const shown = failed(s) ? undefined : looksAt(s);
	return shown && (shown.length ? "read" : "search");
}
const shellKind = (s: Step): Kind | undefined => (isCheckRun(s) ? "check" : lookKind(s));
function outsideKind(s: Step, told: Map<string, Told>): Kind | undefined {
	if (told.has(s.name)) return "agent";
	return held(s) ? "gate" : undefined;
}
/** The kind of a step by itself. */
const kindOf = (s: Step, told: Map<string, Told>): Kind => outsideKind(s, told) ?? shellKind(s) ?? kindOfVerb(words(s).verb);

const flat = (text: string) => clean(text).replace(/\s+/g, " ").trim();
/** The lines while they are put together. */
class Lines {
	readonly found = new Map<Kind, Line>();
	at(kind: Kind): Line {
		return this.found.get(kind) ?? this.found.set(kind, { kind, text: "", more: "", pills: [] }).get(kind)!;
	}
	say(kind: Kind, text: string, more = "") {
		Object.assign(this.at(kind), { text: flat(text), more: flat(more) });
	}
	add(kind: Kind, label: string, drop: number, look: "plain" | "ok" | "warn" | "bad" = "plain") {
		this.at(kind).pills.push({ segment: button(flat(label), look), drop });
	}
}
type Check = NonNullable<ReturnType<typeof checkOf>>;
type Checks = Map<Step, Check>;

/** What steps of one kind were about: each thing once, and its name where there is only one. */
interface About {
	of: Step[];
	targets: string[];
	one: string;
}
function filesShown(s: Step): string[] | undefined {
	const shown = looksAt(s);
	return shown?.length ? shown : undefined;
}
function targetsOf(kind: Kind, s: Step): string[] {
	if (kind === "tool") return [beside(words(s))];
	return (kind === "read" && filesShown(s)) || [words(s).target];
}
const sayFiles = (lines: Lines, kind: Kind, { targets, one }: About) =>
	one ? lines.say(kind, lastPart(one)) : lines.say(kind, several(targets.length, "file"), [...new Set(targets.map(lastPart))].join(", "));
/** Lines added and removed by edits, as `+4 −1`; empty when Pi did not say. */
function changedLines(of: Step[]): string {
	const notes = of.map((s) => outcomeOf(s.name, s.args, s.result, false, 80).note.map((x) => x.text).join(""));
	const count = (sign: RegExp) => notes.reduce((n, note) => n + Number(sign.exec(note)?.[1] ?? 0), 0);
	return Object.entries({ "+": count(/\+(\d+)/), "−": count(/−(\d+)/) }).filter(([, n]) => n).map(([sign, n]) => `${sign}${n}`).join(" ");
}
/** How the line of each kind tells the steps that went well. */
const TELL: Partial<Record<Kind, (lines: Lines, about: About) => void>> = {
	read: (lines, about) => sayFiles(lines, "read", about),
	search: (lines, { one, targets }) => lines.say("search", one || `${targets.length} lookups`),
	run: (lines, { one, of }) => lines.say("run", one || several(of.length, "command")),
	edit(lines, about) {
		sayFiles(lines, "edit", about);
		const changed = changedLines(about.of);
		if (changed) lines.add("edit", changed, 4);
	},
	plan(lines, { of }) {
		if (!panel.off) return; // the panel has the plan, or the row above the prompt
		const last = of.at(-1)!;
		const todos = todosOf(last);
		lines.say("plan", `${todos.filter((x) => x?.status === "completed").length} of ${todos.length}`, words(last).target);
	},
	tool: (lines, { one, of, targets }) => lines.say("tool", one || several(of.length, "call"), one ? "" : targets.join(", ")),
};
function tellDone(lines: Lines, kind: Kind, of: Step[]) {
	const targets = [...new Set(of.flatMap((s) => targetsOf(kind, s)))].map(clean);
	TELL[kind]?.(lines, { of, targets, one: targets.length === 1 ? targets[0]! : "" });
}
const MARK = { ok: "✓", warn: "▲", bad: "✕" } as const;
type Came = ReturnType<Told>;
const cameBack = (s: Step, told: Map<string, Told>): Came =>
	told.get(s.name)!({ args: s.args, text: textOf(s.result?.content), details: s.result?.details, isError: !!s.context.isError });
function tellFine(lines: Lines, fine: Came[]) {
	const [first, ...others] = fine;
	if (!first) return;
	if (others.length) lines.say("agent", `${fine.length} agents`, fine.map((a) => a.name).join(", "));
	else lines.say("agent", first.name);
	lines.add("agent", `✓ ${others.length ? "done" : first.word}`, 5, "ok");
}
/** The role, and the name of its own where it has one. */
const calledAs = (s: Step, a: Came) => [a.name, s.args?.name].filter(Boolean).join(" ");
function tellAgents(lines: Lines, settled: Step[], all: Step[], told: Map<string, Told>) {
	const agents = (of: Step[]) => of.filter((s) => told.has(s.name) && !running(s)).map((s) => ({ s, a: cameBack(s, told) }));
	const fine = agents(all).filter(({ a }) => a.tone === "ok");
	// one that came back well at a second try is no trouble
	const better = (s: Step) => fine.some((f) => all.indexOf(f.s) > all.indexOf(s) && sameJob(f.s, s));
	const [good, bad] = [true, false].map((ok) => agents(settled).filter(({ a }) => (a.tone === "ok") === ok));
	tellFine(lines, good!.map(({ a }) => a));
	for (const { s, a } of bad!.filter(({ s }) => !better(s))) lines.add("agent", `${MARK[a.tone]} ${calledAs(s, a)} ${a.word}`, 0, a.tone);
}

const heldLabel = (n: number) => (n > 1 ? `${n} held back` : "held back");
/** What a gate held back; its reason in words while that is the last thing that happened. */
function tellGated(lines: Lines, gated: Step[], last: Step | undefined) {
	if (!gated.length) return;
	const now = gated.at(-1) === last ? held(last!) : undefined;
	if (!now) return lines.say("gate", `${several(gated.length, "step")} held back`);
	lines.say("gate", now);
	lines.add("gate", heldLabel(gated.length), 0, "warn");
}
function tellStopped(lines: Lines, lost: Step[]) {
	if (lost.some(stopped)) lines.add("run", "■ stopped", 0, "warn");
	for (const name of new Set(lost.map(missing).filter(Boolean))) lines.add("run", `▲ ${name} isn't installed`, 0, "warn");
}
/** Not one that the person stopped, or that wanted a program this machine lacks. */
const broke = (s: Step) => !stopped(s) && !missing(s);
/** What broke. Returns the check that still fails. */
function tellBroken(lines: Lines, broken: Step[], last: Step | undefined, checks: Checks, told: Map<string, Told>): Step | undefined {
	const bad = broken.filter((s) => checks.get(s)?.good === false).at(-1);
	const fresh = (s: Step) => s === last && !checks.has(s);
	// the work went on after it, so it is told without alarm; red is for a check that still fails and for what just broke
	for (const [kind, of] of Map.groupBy(broken.filter((s) => s !== bad && !fresh(s)), (s) => kindOf(s, told)))
		lines.add(kind, `✕ ${several(of.length, of.every((s) => words(s).verb === "Run") ? "command" : "step")} failed`, 0);
	for (const s of broken.filter(fresh)) lines.add(kindOf(s, told), `✕ ${cut(clean(words(s).target), 40)} failed`, 0, "bad");
	return bad;
}

interface Word {
	text: string;
	drop: number;
	look: keyof typeof MARK;
}
const failing = (c: Check | undefined): Word | undefined => c && { text: `✕ ${c.label}`, drop: 0, look: "bad" };
const unclear = (c: Check | undefined): Word | undefined => (c && c.good === undefined ? { text: `▲ ${c.label}`, drop: 1, look: "warn" } : undefined);
function passing(checks: Checks, all: Step[]): Word | undefined {
	const pass = [...checks].filter(([, c]) => c.good).at(-1);
	if (!pass) return undefined;
	const [step, { label }] = pass;
	// what was edited after it was not checked by it
	return all.slice(all.indexOf(step) + 1).some(changesCode) ? { text: `${label} before the last edit`, drop: 3, look: "warn" } : { text: `✓ ${label}`, drop: 1, look: "ok" };
}
/** The last word of the checks; a pass beside a failure of another one still says something. The first gives the color. */
function tellChecks(lines: Lines, checks: Checks, bad: Step | undefined, all: Step[]) {
	const said = [failing(bad && checks.get(bad)), unclear([...checks.values()].at(-1)), passing(checks, all)].filter((v) => v !== undefined);
	for (const { text, drop, look } of said) lines.add("check", text, drop, look);
	if (said[0]) lines.at("check").tone = said[0].look;
}
/** For a part with nothing left to say: its steps can still be opened. */
function tellMended(lines: Lines, mended: Step[], told: Map<string, Told>) {
	const last = mended.at(-1);
	if (!last || lines.found.size) return;
	lines.say(kindOf(last, told), mended.length === 1 ? words(last).target : several(mended.length, "step"), "put right later");
}
function tellLive(lines: Lines, [now, ...others]: Step[], told: Map<string, Told>) {
	if (now) lines.add(kindOf(now, told), `${spinNow()} ${cut(clean(beside(words(now))), 40)}${others.length ? ` and ${others.length} more` : ""}`, 0);
}
function checksOf(settled: Step[]): Checks {
	return new Map(settled.flatMap((s) => {
		const said = checkOf(s);
		return said ? [[s, said] as const] : [];
	}));
}

/** What the lines say about `steps`. `all` are the steps of the whole turn, in which a failure may have been put right. */
function linesOf(steps: Step[], all: Step[], told: Map<string, Told>): { lines: Line[]; why?: Step } {
	const lines = new Lines();
	const seen = steps.filter((s) => !silent(s.name, s.args) || failed(s));
	const settled = seen.filter((s) => !running(s));
	const last = settled.at(-1);
	const checks = checksOf(settled);
	const fine = settled.filter((s) => !failed(s) && !checks.has(s) && !told.has(s.name));
	for (const [kind, of] of Map.groupBy(fine, (s) => kindOf(s, told))) tellDone(lines, kind, of);
	tellAgents(lines, settled, all, told);
	// what was put right later in the turn is no news any more
	const open = openIn(all);
	const lost = settled.filter((s) => open.has(s) && !told.has(s.name));
	tellGated(lines, lost.filter(held), last);
	tellStopped(lines, lost);
	const bad = tellBroken(lines, lost.filter((s) => !held(s) && broke(s)), last, checks, told);
	tellChecks(lines, checks, bad, all);
	tellMended(lines, settled.filter((s) => failed(s) && !open.has(s)), told);
	// the row above the prompt says what runs; only without it the lines do
	if (!panel.doing) tellLive(lines, seen.filter(running), told);
	const why = settled.slice(-1).find((s) => open.has(s) && broke(s));
	return { lines: ORDER.flatMap(([kind]) => lines.found.get(kind) ?? []), ...(why ? { why } : {}) };
}

const cellsOf = (p: Pill) => visibleWidth(p.segment.text);
const roomFor = (pills: Pill[]) => pills.reduce((sum, p) => sum + cellsOf(p) + 1, 0);
/** Pills that do not fit go whole, the least telling first; the ones with 0 stay. */
function dropped(pills: Pill[], width: number): Pill[] {
	let kept = pills;
	while (kept.length > 1 && roomFor(kept) > width) {
		const worst = Math.max(...kept.map((p) => p.drop));
		if (!worst) break;
		kept = kept.toSpliced(kept.findLastIndex((p) => p.drop === worst), 1);
	}
	return kept;
}
/** One cut: the widest pill loses a few letters, or the last one goes once all are as short as they get. */
function shorter(pills: Pill[]): Pill[] {
	const widest = Math.max(...pills.map(cellsOf));
	if (widest <= 5) return pills.slice(0, -1);
	const at = pills.findIndex((p) => cellsOf(p) === widest);
	const { segment, drop } = pills[at]!;
	return pills.with(at, { drop, segment: { ...segment, text: ` ${cut(segment.text.trim(), widest - 3)} ` } });
}
/** The ones that must stay are cut. */
function shortened(pills: Pill[], width: number): Pill[] {
	let kept = pills;
	while (roomFor(kept) > width && (kept.length > 1 || kept.some((p) => cellsOf(p) > 5))) kept = shorter(kept);
	return kept;
}
const fitting = (pills: Pill[], width: number): Segment[] => shortened(dropped(pills, width), width).flatMap((p, i) => (i ? [space(), p.segment] : [p.segment]));
/** The mark of a line that a click opens or closes. */
const fold = (open: boolean): Segment => ({ text: `  ${icon(open ? "opened" : "shut") || (open ? "v" : ">")}`, ink: "faint", drop: 1 });
const sizeOf = (segments: Segment[]) => segments.reduce((sum, s) => sum + visibleWidth(s.text), 0);

/** The words after the pills, where there is room for enough of them. */
const restOf = (more: string, room: number): Segment[] => (more && room >= 12 ? [space(2), { text: cut(more, room - 2), ink: "faint", drop: 2 }] : []);
/** One line of the conversation: the badge, what it is about, how it went. */
function lineRow({ kind, text, more, pills, tone }: Line, open: boolean, width: number, solid = false): string {
	const room = width - indent(width) - 4;
	const said = fitting(pills, room - (text ? Math.min(visibleWidth(text), 8) + 2 : 0));
	const between = text && said.length ? [space(2)] : [];
	const left = room - sizeOf([...between, ...said]);
	const about = cut(text, left);
	return row([space(), badge(kind, { small: isNarrow(width), solid, tone }), space(2), { text: about, ink: "text" }, ...between, ...said, ...restOf(more, left - visibleWidth(about)), fold(open)], width, visibleWidth).line;
}
/** What a line is about as a pill in the color of its kind. */
function ownPill(l: Line, drop: number, said: string): Pill[] {
	if (!l.text) return [];
	return [{ segment: { ...button(`${sign(l.kind)}${said ? `${said} ` : ""}${cut(l.text, 28)}`), tint: l.tone ?? KINDS[l.kind].hue }, drop }];
}
/** All kinds in one line, for work that newer work stands under: a pill for each in its color. */
function gathered(lines: Line[], open: boolean, width: number): string {
	const pills = ORDER.flatMap(([kind, drop, said]) => lines.filter((l) => l.kind === kind).flatMap((l) => [...ownPill(l, drop, said), ...l.pills]));
	return row([space(), badge("work", { small: isNarrow(width), solid: true }), space(2), ...fitting(pills, width - indent(width) - 4), fold(open)], width, visibleWidth).line;
}

/** All of one step: Pi's own drawing of the call and its result, or the text. */
function wholeOf(s: Step, width: number): string[] {
	const room = Math.max(1, width - indent(width) - 3);
	const context = { ...s.context, expanded: true, state: (s.context.state.own ??= {}), lastComponent: undefined };
	try {
		const call = s.own?.renderCall?.(s.args, s.theme, context).render(room) ?? [];
		const result = s.result && (s.own?.renderResult ? s.own.renderResult(s.result, { expanded: true, isPartial: running(s) }, s.theme, context).render(room) : undefined);
		// the plan's own first line says what the row above it says
		return [...(s.name === "todo_write" ? call.slice(1) : call), ...(result ?? clean(textOf(s.result?.content)).split("\n").map((l) => cut(l, room)))].map((l) => `${" ".repeat(indent(width) + 2)}${l}`);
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
/** Without the marks of markdown. A name like __init__ and a sum like a**2 keep theirs, and a link its address. */
const unmarked = (text: string) => clean(text).replace(/^\s*#+\s+/gm, "").replace(/\[([^\]]+)\]\((https?:[^)\s]*)\)/g, (_all, said, to) => (said === to ? to : `${said} (${to})`)).replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/(?<=^|[\s([{\"'`:,])\*\*(?=\S)([^\n]+?)(?<=\S)\*\*(?=$|[\s)\]}\"'`.,:;!?])/gm, "$1").replace(/`/g, "");

const inkOf = (now: boolean) => (now ? "text" : "sub");
/** The heading drawn: the badge of the phase with what it is about, or of a note with the words themselves. */
function headingRows(heading: string, width: number, now: boolean): string[] {
	const header = headerOf(heading);
	const room = Math.max(1, width - indent(width) - 1);
	const ink = inkOf(now);
	const say = (text: string, cells = room) => wrapped(unmarked(text), cells).map((l) => paint(l, { ink }));
	const below = (lines: string[]) => lines.map((l) => `${" ".repeat(indent(width))}${l}`);
	const lead = (label: Segment, more: Segment[] = []) => row([space(), label, space(2), ...more], width, visibleWidth).line;
	if (!header) {
		const [first, ...rest] = say(heading);
		return [`${lead(badge("note", { small: isNarrow(width) }))}${first}`, ...below(rest)];
	}
	const count = header.count ? `${header.count}  ` : "";
	const [state, ...more] = wrapped(unmarked(header.state), Math.max(1, room - visibleWidth(count)));
	const head = lead(labelOf(header, isNarrow(width)), [{ text: count, ink: "sub" }, { text: `${state ?? ""}`, ink, bold: now }]);
	return [head, ...below([...more.map((l) => paint(l, { ink })), ...say(header.rest)])];
}
const GRAPHEMES = new Intl.Segmenter();
/** A word in pieces that fit: whole, unless the window is narrower than it. */
function pieces(word: string, cells: number): string[] {
	if (visibleWidth(word) <= cells) return [word];
	const out = [""];
	for (const { segment } of GRAPHEMES.segment(word)) {
		if (visibleWidth(out.at(-1)! + segment) > cells) out.push(segment);
		else out[out.length - 1] += segment;
	}
	return out.filter(Boolean);
}
function wrapped(text: string, cells: number): string[] {
	const out: string[] = [];
	for (const line of text.split("\n").map((l) => l.trim()).filter(Boolean)) {
		let at = "";
		for (const word of line.split(/\s+/).flatMap((w) => pieces(w, cells))) {
			if (at && visibleWidth(`${at} ${word}`) > cells) {
				out.push(at);
				at = "";
			}
			at = at ? `${at} ${word}` : word;
		}
		out.push(at);
	}
	return out;
}

type Spots = ((() => void) | undefined)[];
/** Rows as they are drawn, with what a click on each does. */
class Canvas {
	readonly lines: string[] = [];
	readonly spots: Spots = [];
	constructor(private readonly turn: Turn, readonly width: number) {}
	put(line: string, act: () => void) {
		this.spots[this.lines.length] = () => {
			act();
			this.turn.version++;
		};
		this.lines.push(line);
	}
}
const toggle = <T>(set: Set<T>, one: T) => void (set.delete(one) || set.add(one));
const STATES: [(s: Step) => unknown, Call["state"]][] = [[running, "running"], [(s) => held(s) || !broke(s), "warned"], [failed, "failed"]];
const stateOf = (s: Step): Call["state"] => STATES.find(([is]) => is(s))?.[1] ?? "done";
/** Why the newest thing failed, while it is the last thing that happened; a gate's reason is in its line. */
const reasonOf = (why: Step | undefined, newest: boolean): Step | undefined => (newest && why && !held(why) ? why : undefined);
const reasonRows = (s: Step, width: number): string[] => outcomeOf(s.name, s.args, s.result, true, width).body;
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
	const newTurn = (settled = false): Turn => ({ groups: [], settled, open: false, kinds: new Set(), whole: new Set(), replies: new Map(), version: 0 });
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
			if (apart || !current) turn.groups.push((current = { turn, ids: [], heading, apart, open: new Set() }));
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

	/** One step under its open line; a click shows all of it. */
	function stepRow(on: Canvas, whole: Set<string>, id: string, s: Step) {
		const note = running(s) || s.name === "todo_write" ? [] : outcomeOf(s.name, s.args, s.result, failed(s), on.width).note;
		on.put(callRow({ ...words(s), state: stateOf(s), note, ms: s.context.durationMs }, on.width, true), () => toggle(whole, id));
		if (whole.has(id)) on.lines.push(...wholeOf(s, on.width));
	}
	/** Where a step is listed: with its kind, or with the last one when it has nothing to say, like a failure that was put right. One that runs is told above the prompt. */
	function homeIn(kinds: Line[], s: Step): Kind | undefined {
		const own = kindOf(s, told);
		if (kinds.some((l) => l.kind === own)) return own;
		return running(s) ? undefined : kinds.at(-1)?.kind;
	}
	/** A line for each kind in `of`, and under an open one its steps. */
	function section(on: Canvas, t: Turn, of: (readonly [string, Step])[], open: Set<Kind>, newest: boolean) {
		const { lines: kinds, why } = linesOf(of.map(([, s]) => s), everyStep(t), told);
		const reasons = [reasonOf(why, newest)].filter((s) => s !== undefined);
		for (const l of kinds) {
			on.put(lineRow(l, open.has(l.kind), on.width), () => toggle(open, l.kind));
			if (open.has(l.kind)) of.filter(([, s]) => homeIn(kinds, s) === l.kind).forEach(([id, s]) => stepRow(on, t.whole, id, s));
			else on.lines.push(...reasons.filter((s) => homeIn(kinds, s) === l.kind).flatMap((s) => reasonRows(s, on.width)));
		}
	}
	const everyStep = (t: Turn) => drawnIn(t).flatMap((g) => stepsOf(g).map(([, s]) => s));
	/** The oldest groups of a turn in one line; of one that is over all groups, and a line of each kind too. */
	function foldedRows(on: Canvas, t: Turn, older: Group[]) {
		const of = older.flatMap(stepsOf);
		const { lines: kinds } = linesOf(of.map(([, s]) => s), everyStep(t), told);
		if (!kinds.length) return;
		if (t.settled) settledRows(on, t, older, of);
		else on.put(gathered(kinds, t.open, on.width), () => void (t.open = !t.open));
	}
	function settledRows(on: Canvas, t: Turn, older: Group[], of: (readonly [string, Step])[]) {
		const count = several(of.filter(([, s]) => !silent(s.name, s.args)).length, "step");
		// one part without words of its own needs no line around it
		if (older.length > 1 || older[0]!.heading) on.put(lineRow({ kind: "work", text: count, more: "", pills: [] }, t.open, on.width, true), () => void (t.open = !t.open));
		if (!t.open) section(on, t, of, t.kinds, false);
	}
	/** One group: what the agent said before it, and its lines. */
	function partRows(on: Canvas, group: Group, newest: boolean) {
		if (on.lines.length) on.lines.push("");
		if (group.heading) on.lines.push(...headingRows(group.heading, on.width, newest));
		if (!group.apart) section(on, group.turn, stepsOf(group), group.open, newest);
	}
	const isFirst = (group: Group, id: string) => stepsOf(group)[0]?.[0] === id;

	/** What the component of call `id` draws: `self` where a call with a row of its own shows it. Undefined: nothing. */
	function linesFor(group: Group, id: string, width: number): { lines: string[]; spots: Spots; self: boolean } {
		const on = new Canvas(group.turn, width);
		const self = isFirst(group, id) && placeRows(on, group);
		return { lines: on.lines, spots: on.spots, self };
	}
	/** Draws a group where it stands in its turn; true when it is one call that draws itself. */
	function placeRows(on: Canvas, group: Group): boolean {
		const t = group.turn;
		const all = drawnIn(t);
		const at = all.indexOf(group);
		const older = all.slice(0, foldedIn(t, all));
		if (at === 0) foldedRows(on, t, older);
		if (at < older.length && !t.open) return false;
		partRows(on, group, isNewest(t, all, group));
		return group.apart;
	}
	const isNewest = (t: Turn, all: Group[], group: Group) => !t.settled && all.at(-1) === group;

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
