// Stops a shell tool from opening a window on the owner's screen without being asked. Also the one shell
// parser proof.ts and push-doctor.ts share: a word only counts in command position, never inside quotes.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";

export interface Command {
	/** argv with quotes removed, wrappers (env, sudo, npx...) and assignments stripped. */
	argv: string[];
	env: string[];
	/** The operator that follows: "", "&&", "||", ";", "\n", "|" or "&". */
	after: string;
	/** Text of a heredoc fed to this command. */
	heredoc: string;
}

const base = (path: string) => path.slice(path.lastIndexOf("/") + 1);
export const programOf = (c: Command) => base(c.argv[0] ?? "");

const WRAPPERS = new Set(["if", "then", "else", "elif", "do", "while", "until", "{", "}", "time", "exec", "command", "builtin", "nohup", "sudo", "env", "nice", "stdbuf", "timeout", "gtimeout", "xargs", "caffeinate", "npx", "bunx"]);
const RUNNERS: Record<string, string> = { uv: "run", poetry: "run", pnpm: "exec", yarn: "dlx", bun: "x" };
const SHELLS = new Set(["sh", "bash", "zsh", "dash"]);

function normalize(words: string[]): { argv: string[]; env: string[] } {
	const env: string[] = [];
	let i = 0;
	while (i < words.length) {
		const word = words[i]!;
		if (/^[A-Za-z_]\w*=/.test(word)) env.push(word);
		else if (WRAPPERS.has(base(word))) {
			// the wrapper's own flags and a timeout's duration are not the program
			while (words[i + 1]?.startsWith("-") || /^\d+(\.\d+)?[smhd]?$/.test(words[i + 1] ?? "")) i++;
		} else if (RUNNERS[base(word)] && words[i + 1] === RUNNERS[base(word)]) i++;
		else break;
		i++;
	}
	return { argv: words.slice(i), env };
}

/** The simple commands of a shell line, in order, with what `bash -c`, `eval`, `$(...)` and backticks run. */
export function commandsOf(line: string, depth = 0): Command[] {
	const out: Command[] = [];
	const nested: string[] = [];
	let words: string[] = [];
	let word: string | undefined;
	let redirect = false;
	const heredocs: { delimiter: string; owner?: Command }[] = [];
	let wantsDelimiter = false;

	const endWord = () => {
		if (word === undefined) return;
		if (wantsDelimiter) heredocs.push({ delimiter: word }), (wantsDelimiter = false);
		else if (redirect) redirect = false;
		else words.push(word);
		word = undefined;
	};
	const end = (op: string) => {
		endWord();
		redirect = false;
		const last = out.at(-1);
		if (words.length) {
			const command = { ...normalize(words), after: op, heredoc: "" };
			for (const h of heredocs) h.owner ??= command;
			out.push(command);
		} else if (last && op && (!last.after || op === "||" || op === "|")) last.after = op; // `(a) || true`
		words = [];
	};
	const add = (text: string) => void (word = (word ?? "") + text);
	/** The index of the ")" that closes the "(" just before `from`. */
	const closing = (from: number) => {
		let open = 1;
		let quote = "";
		let delimiter = "";
		for (let j = from; j < line.length; j++) {
			const c = line[j]!;
			// a heredoc body is prose: its quotes and parentheses open nothing
			if (!quote && c === "<") delimiter ||= /^<<-?\s*['"]?([\w-]+)/.exec(line.slice(j, j + 80))?.[1] ?? "";
			if (!quote && c === "\n" && delimiter) {
				const stop = new RegExp(`\n[ \\t]*${delimiter}[ \\t]*(?=\n|$)`).exec(line.slice(j));
				delimiter = "";
				if (stop) j += stop.index + stop[0].length - 1;
				continue;
			}
			if (c === "\\" && quote !== "'") j++;
			else if (quote) quote = c === quote ? "" : quote;
			else if (c === "'" || c === '"') quote = c;
			else if (c === "(") open++;
			else if (c === ")" && !--open) return j;
		}
		return line.length;
	};
	/** `$(...)` or backticks at i: keeps the inner command and returns the last index used, else -1. */
	const substitution = (i: number) => {
		if (line.startsWith("$(", i)) {
			const stop = closing(i + 2);
			nested.push(line.slice(i + 2, stop));
			return stop;
		}
		if (line[i] !== "`") return -1;
		const stop = line.indexOf("`", i + 1);
		nested.push(line.slice(i + 1, stop < 0 ? line.length : stop));
		return stop < 0 ? line.length : stop;
	};

	for (let i = 0; i < line.length; i++) {
		const c = line[i]!;
		const next = line[i + 1];
		const sub = substitution(i);
		if (sub >= 0) {
			add("$()");
			i = sub;
		} else if (c === "'") {
			const stop = line.indexOf("'", i + 1);
			add(line.slice(i + 1, stop < 0 ? line.length : stop));
			i = stop < 0 ? line.length : stop;
		} else if (c === '"') {
			add("");
			for (i++; i < line.length && line[i] !== '"'; i++) {
				const inner = substitution(i);
				if (inner >= 0) i = inner;
				else {
					if (line[i] === "\\" && '"\\$`\n'.includes(line[i + 1] ?? "")) i++;
					add(line[i]!);
				}
			}
		} else if (c === "\\") {
			if (next !== "\n") add(next ?? "");
			i++;
		} else if (c === "#" && word === undefined) {
			while (i + 1 < line.length && line[i + 1] !== "\n") i++;
		} else if (c === " " || c === "\t") endWord();
		else if (c === "\n") {
			end("\n");
			// heredoc bodies are data, not commands
			for (const h of heredocs.splice(0)) {
				const body: string[] = [];
				while (i + 1 < line.length) {
					const stop = line.indexOf("\n", i + 1);
					const text = line.slice(i + 1, stop < 0 ? line.length : stop);
					i = stop < 0 ? line.length : stop;
					if (text.trim() === h.delimiter) break;
					body.push(text);
				}
				if (h.owner) h.owner.heredoc += body.join("\n");
			}
		} else if (c === "<" && next === "<" && line[i + 2] !== "<") {
			endWord();
			wantsDelimiter = true;
			i += line[i + 2] === "-" ? 2 : 1;
		} else if (c === ">" || c === "<" || (c === "&" && next === ">")) {
			if (/^\d+$/.test(word ?? "")) word = undefined;
			endWord();
			while (">&<|".includes(line[i + 1] ?? "\0")) i++;
			redirect = true;
		} else if (c === "&" || c === "|") {
			const double = next === c;
			end(double ? c + c : c);
			if (double || (c === "|" && next === "&")) i++;
		} else if (c === ";") end(";");
		else if (c === "(" || c === ")") end("");
		else add(c);
	}
	end("");
	const tail = out.at(-1);
	if (tail && (tail.after === ";" || tail.after === "\n")) tail.after = "";
	if (depth > 3) return out;

	const flat = out.flatMap((command) => {
		const program = programOf(command);
		const flag = command.argv.findIndex((a) => /^-[a-z]*c$/.test(a));
		const script = SHELLS.has(program) ? (flag > 0 ? command.argv[flag + 1] : command.heredoc) : program === "eval" ? command.argv.slice(1).join(" ") : "";
		if (!script) return [command];
		const inner = commandsOf(script, depth + 1);
		const last = inner.at(-1);
		if (last) last.after ||= command.after;
		return inner;
	});
	// after the line's own commands, so their order and operators stay as written
	for (const script of nested) flat.unshift(...commandsOf(script, depth + 1).map((c) => ({ ...c, after: c.after || "&&" })));
	return flat;
}

export interface ShellCall {
	command: string;
	/** "shell", or the language ctx_execute runs. */
	language: string;
}
/** What a tool call hands to a shell (or to ctx_execute); empty for any other tool. */
export function shellCalls(toolName: string, input: Record<string, unknown>): ShellCall[] {
	const tool = toolName.split("__").at(-1)!;
	const call = (command: unknown, language: unknown = "shell"): ShellCall[] => (typeof command === "string" && command.trim() ? [{ command, language: String(language) }] : []);
	if (tool === "bash" || tool === "powershell" || tool === "ctx_shell" || tool === "bg_run") return call(input.command);
	if (tool === "ctx_execute") return call(input.code, input.language);
	if ((tool === "ctx_batch" || tool === "ctx_batch_execute") && Array.isArray(input.commands)) return input.commands.flatMap((c: any) => call(typeof c === "string" ? c : c?.command));
	return [];
}

const TEXT_ONLY = new Set(["git", "gh", "echo", "printf", "grep", "rg", "cat", "sed", "awk", "man", "which"]);
const HEADED_JS = /headless['"]?\s*[:=]\s*(false|False)\b/;
const BROWSER = /playwright|puppeteer|chromium|webkit|selenium/i;

function reason(c: Command): string | undefined {
	const program = programOf(c);
	const [, ...args] = c.argv;
	const help = args.some((a) => a === "--help" || a === "--version" || a === "-h");
	if (help || !program) return;
	if (program === "open") return "`open` shows an app, page or file";
	if (program === "osascript") {
		const script = `${args.join(" ")}\n${c.heredoc}`;
		if (/\bactivate\b|\btell\s+app(lication)?\b|\bdisplay\s+(dialog|alert)\b|\bchoose\s+(file|folder)\b/i.test(script)) return "AppleScript drives an app on screen";
	}
	if (program === "screencapture") return "`screencapture` takes over the screen";
	if (/(^|\/)\.build\/([^/]+\/)?(debug|release)\/[^/]+$|\.app\/Contents\/MacOS\//.test(c.argv[0]!)) return `runs the app ${program}`;
	if (program === "electron" && args.length) return "Electron opens a window";
	if (TEXT_ONLY.has(program)) return;
	if (args.includes("--headed") || c.env.some((e) => /^(PWDEBUG=(1|console)|HEADLESS=(false|0))$/i.test(e))) return "a headed browser";
	if (program === "playwright" && /^(open|codegen|show-report|show-trace)$/.test(args[0] ?? "")) return `playwright ${args[0]} opens a browser`;
	const code = `${args.join(" ")}\n${c.heredoc}`;
	if (HEADED_JS.test(code) && BROWSER.test(code)) return "a headed browser";
}

/** Why this tool call would open a window; undefined when it would not. */
export function opensWindow(toolName: string, input: Record<string, unknown>): string | undefined {
	for (const { command, language } of shellCalls(toolName, input)) {
		if (language !== "shell") {
			if (HEADED_JS.test(command) && BROWSER.test(command)) return "a headed browser";
			continue;
		}
		for (const c of commandsOf(command)) {
			const why = reason(c);
			if (why) return why;
		}
	}
}

const HEADLESS = "Do it headless instead: build and test from the command line, a headless browser (no --headed, headless: true), `xcrun simctl boot` without Simulator.app, or ask the owner to open it.";

export function registerWindowGuard(pi: ExtensionAPI) {
	// Unlike the other helpers this one also runs in workers: a worker has nobody to ask, so it blocks.
	if (knobOff("ATLAS_PI_WINDOW_GUARD")) return;
	let allowed = false;
	let asking: Promise<unknown> = Promise.resolve();
	pi.on("session_start", () => void (allowed = false));
	pi.on("tool_call", async (event, ctx) => {
		let why: string | undefined;
		try {
			why = opensWindow(event.toolName, event.input as Record<string, unknown>);
		} catch {
			return; // a parser bug must not block every command
		}
		if (!why) return;
		const block = (lead: string) => ({ block: true, reason: `${lead} (${why}). ${HEADLESS}` });
		if (process.env.ATLAS_PI_WORKER || !ctx.hasUI) return block("Blocked: this would open a window and nobody can be asked");
		// one dialog at a time, so parallel calls see "Allow for this session"
		const turn = asking.then(async () => {
			if (allowed) return;
			const [{ command }] = shellCalls(event.toolName, event.input as Record<string, unknown>) as [ShellCall];
			const short = command.replace(/\s+/g, " ").slice(0, 120);
			const choice = await ctx.ui.select(`Open a window? ${why}: ${short}`, ["Allow once", "Allow for this session", "Block"]);
			if (choice === "Allow for this session") allowed = true;
			else if (choice !== "Allow once") return block("The owner did not allow this window");
		});
		asking = turn.catch(() => {});
		return turn.catch(() => block("Blocked: the question could not be shown"));
	});
}
