// The tool calls between two replies as one line of colored pills: what was read, run and changed, and how the checks
// went. A click lists the steps, a click on a step shows all of it, ctrl+o still opens Pi's own view of every call.
// Pi keeps one component for each call; the first of a run draws for all of them and the others draw nothing.
import type { Theme, ToolRenderers } from "@earendil-works/pi-coding-agent";
import { spinNow } from "./board.ts";
import { button, row, type Segment, space } from "./kit.ts";
import { mix, tokens } from "./look.ts";
import { checksIn, isCheck } from "./proof.ts";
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
	const suites = lines.filter((l) => /^\s*Test (?:Suites:|Files)\s+\d/.test(l));
	const sum = (of: string[], word: string) => of.reduce((n, l) => n + Number(new RegExp(`(\\d+) ${word}\\b`).exec(l)?.[1] ?? 0), 0);
	const said = [...cargo, ...tests, ...pytest];
	// bun and node give each count a line of its own
	const own = (word: string) => [...output.matchAll(new RegExp(`^\\s*(?:[#ℹ] ${word} (\\d+)|(\\d+) ${word})\\s*$`, "gm"))].map((m) => Number(m[1] ?? m[2]));
	const total = (counts: number[]) => counts.reduce((n, x) => n + x, 0);
	const [pass, fail] = [own("pass"), own("fail")];
	const failed = sum(said, "failed") + total(fail);
	const verdict = {
		passed: sum(said, "passed") + total(pass),
		failed,
		errors: sum(pytest, "errors?") + (pass.length + fail.length ? total(own("errors?")) : 0) + (failed ? 0 : sum(suites, "failed")),
		runs: (cargo.length ? 1 : 0) + tests.length + pytest.length + fail.length,
	};
	return verdict.passed + verdict.failed + verdict.errors ? verdict : undefined;
}

// ---------- the steps ----------
interface Step {
	name: string;
	own: ToolRenderers | undefined;
	args: any;
	theme: Theme;
	context: any;
	result?: any;
}
interface Group {
	ids: string[];
	open: boolean;
	/** The steps shown whole. */
	whole: Set<string>;
	/** Goes up with every change, so that a finished line costs nothing per frame. */
	version: number;
}
type Mouse = { type: string; button: string; y: number };

const running = (s: Step) => !!s.context.isPartial;
const failed = (s: Step) => !running(s) && !!s.context.isError;
const held = (s: Step) => (failed(s) ? heldBack(textOf(s.result?.content)) : undefined);
const several = (n: number, one: string) => `${n} ${n === 1 ? one : `${one}s`}`;

/** The step's words; a plan says the item that is worked on. */
function words(s: Step): Pick<Call, "verb" | "target"> {
	if (s.name !== "todo_write") return wordsOf(s.name, s.args);
	const now = todosOf(s).find((t) => t?.status === "in_progress");
	return { verb: "Plan", target: String(now?.content ?? "").replace(/^\[\w+\]\s*/, "") };
}
const commandOf = (s: Step) => String(s.args?.command ?? s.args?.code ?? s.args?.commands?.join?.("\n") ?? "");
/** Two steps with the same key tried the same thing: the same file, the same command, or the same checks in the same folder. */
function keyOf(s: Step): string {
	const { verb, target } = words(s);
	const command = commandOf(s);
	if (verb !== "Run" || !command) return `${s.name} ${verb} ${target}`;
	const checks = commandsOf(command).filter((c) => isCheck(c.argv));
	if (!checks.length) return `${s.name} ${command.trim()}`;
	return JSON.stringify(commandsOf(command).filter((c) => c.argv[0] === "cd" || checks.some((k) => k.argv.join(" ") === c.argv.join(" "))).map((c) => [c.env, c.argv]));
}
const todosOf = (s: Step): any[] => (Array.isArray(s.args?.todos) ? s.args.todos : []);

/** What a check said. Undefined for any other step, and for a check whose result the shell line hides. */
function checkOf(s: Step): { good: boolean; label: string } | undefined {
	if (running(s) || held(s) || words(s).verb !== "Run") return undefined;
	const command = commandOf(s);
	const checks = checksIn(command);
	if (!checks.length) return undefined;
	const verdict = verdictOf(clean(textOf(s.result?.content)));
	if (verdict?.failed) return { good: false, label: `${verdict.failed} of ${several(verdict.passed + verdict.failed, "test")} failed` };
	if (verdict?.errors) return { good: false, label: `${several(verdict.errors, "error")} in the tests` };
	if (failed(s)) return { good: false, label: `${cut(clean(tidy(command)), 50)} failed` };
	const sure = checks.every((c) => c.counts);
	if (!sure && !(verdict && verdict.runs >= checks.length)) return undefined;
	return { good: true, label: verdict ? `${several(verdict.passed, "test")} passed` : `${cut(clean(checks.map((c) => tidy(c.check)).join(" and ")), 50)} passed` };
}

/** A pill and how soon it goes when the line is too narrow: the highest number first, and 0, trouble and what runs, never. */
type Pill = { segment: Segment; drop: number };

function pillsOf(steps: Step[]): { pills: Pill[]; why?: Step } {
	const t = tokens();
	const pills: Pill[] = [];
	const add = (label: string, drop: number, look: Parameters<typeof button>[1] | (string & {}) = "plain") => {
		const text = clean(label).replace(/\s+/g, " ").trim();
		pills.push({ segment: look.startsWith("#") ? { ...button(text), ink: look } : button(text, look as any), drop });
	};
	const seen = steps.filter((s) => !silent(s.name, s.args) || failed(s));
	const settled = seen.filter((s) => !running(s));
	const last = settled.at(-1);
	const checks = settled.flatMap((s) => {
		const said = checkOf(s);
		return said ? [{ step: s, ...said }] : [];
	});
	const check = checks.at(-1);
	const checked = new Set(checks.map((c) => c.step));
	const good = settled.filter((s) => !failed(s) && !checked.has(s));
	const kinds = new Map<string, Step[]>();
	for (const s of good) {
		const { verb } = words(s);
		const kind = verb === "Write" ? "Edit" : verb === "Find" || verb === "List" ? "Search" : verb;
		kinds.set(kind, [...(kinds.get(kind) ?? []), s]);
	}
	for (const [kind, of] of kinds) {
		const targets = [...new Set(of.map((s) => words(s).target))];
		const one = targets.length === 1 ? cut(clean(targets[0]!), 40) : "";
		if (kind === "Read") add(`Read ${one ? lastPart(one) : several(targets.length, "file")}`, 7, t.info);
		else if (kind === "Search") add(one ? `Searched ${one}` : several(of.length, "search").replace(/searchs$/, "searches"), 6, t.info);
		else if (kind === "Run") add(`Ran ${one || several(of.length, "command")}`, 5, t.accent);
		else if (kind === "Edit") {
			const count = (sign: RegExp) => of.reduce((n, s) => n + Number(sign.exec(outcomeOf(s.name, s.args, s.result, false, 80).note.map((x) => x.text).join(""))?.[1] ?? 0), 0);
			const [added, removed] = [count(/\+(\d+)/), count(/−(\d+)/)];
			add(`Edited ${one ? lastPart(one) : several(targets.length, "file")}${added || removed ? ` +${added}` : ""}${removed ? ` −${removed}` : ""}`, 2, mix(t.ok, t.info, 0.5));
		} else if (kind === "Plan") {
			const todos = todosOf(of.at(-1)!);
			add(`Plan ${todos.filter((x) => x?.status === "completed").length} of ${todos.length}`, 4);
		} else add(of.length === 1 || one ? `${kind} ${one}` : `${kind} ${of.length} times`, 6);
	}
	// a step that went through when it was tried again is no news any more
	const keys = settled.map(keyOf);
	const open = settled.filter((s, i) => {
		if (!failed(s) && !checked.has(s)) return false;
		if (checks.some((c) => c.step === s && c.good)) return false;
		return !settled.some((later, k) => k > i && keys[k] === keys[i] && !held(later) && (!failed(later) || checked.has(later)) && (!checked.has(s) || checked.has(later)));
	});
	const stopped = open.filter(held);
	const lost = open.filter((s) => !held(s));
	const bad = checks.filter((c) => lost.includes(c.step)).at(-1);
	const before = lost.filter((s) => s !== bad?.step && (s !== last || checked.has(s))).length;
	const waiting = stopped.filter((s) => s !== last).length;
	if (waiting) add(`▲ ${waiting} held back`, 0, "warn");
	if (before) add(`✕ ${before} failed`, 0, "bad");
	if (bad) add(`✕ ${bad.label}`, 0, "bad");
	if (check?.good) add(`✓ ${check.label}`, 1, "ok");
	if (last && held(last)) add("▲ held back by Atlas", 0, "warn");
	else if (last && lost.includes(last) && !checked.has(last)) {
		const { verb, target } = words(last);
		add(`✕ ${verb === "Run" ? "" : `${verb} `}${cut(clean(target), 40)} failed`, 0, "bad");
	}
	const now = seen.filter(running);
	if (now[0]) {
		const { verb, target } = words(now[0]);
		add(`${spinNow()} ${verb} ${cut(clean(target), 50)}${now.length > 1 ? ` and ${now.length - 1} more` : ""}`, 0, t.accent);
	}
	return { pills, ...(last && failed(last) ? { why: last } : {}) };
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
	return row([{ text: open ? " ▾ " : " ▸ ", ink: "faint" }, ...kept.flatMap((p, i) => (i ? [space(), p.segment] : [p.segment]))], width, visibleWidth).line;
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

/** Which calls belong together, and the renderers that draw them so. */
export function folding() {
	const groups = new Map<string, Group>();
	const steps = new Map<string, Step>();
	/** Tools with a row of their own: they end a run of steps. */
	const apart = new Set(["atlas_agent", "atlas_team"]);
	let current: Group | undefined;
	let atStart: Group | undefined;

	/** Places the calls of a reply. It is asked again with every piece that streams in, so it starts over each time. */
	function walk(message: any) {
		current = atStart;
		for (const part of Array.isArray(message?.content) ? message.content : []) {
			if (part?.type === "text" && part.text?.trim()) current = undefined;
			if (part?.type !== "toolCall") continue;
			if (apart.has(part.name)) {
				current = undefined;
				continue;
			}
			current = groups.get(part.id) ?? current ?? { ids: [], open: false, whole: new Set(), version: 0 };
			if (groups.has(part.id)) continue;
			groups.set(part.id, current);
			current.ids.push(part.id);
			current.version++;
		}
	}
	function begin(message: any) {
		if (message?.role === "user" || (message?.role === "custom" && message.display !== false)) current = undefined;
		atStart = current;
		if (message?.role === "assistant") walk(message);
	}
	/** The conversation as Pi draws it again: after a start, a compaction, a jump in the tree. */
	function again(ctx: any) {
		groups.clear();
		current = undefined;
		const session = ctx?.sessionManager;
		for (const entry of session?.buildContextEntries?.() ?? session?.getBranch?.() ?? []) {
			if (entry.type === "message") begin(entry.message);
			else if (entry.type === "custom_message" ? entry.display !== false : entry.type === "compaction" || entry.type === "branch_summary") current = undefined;
		}
		for (const id of steps.keys()) if (!groups.has(id)) steps.delete(id);
	}

	function lines(group: Group, width: number): { lines: string[]; spots: ((() => void) | undefined)[] } {
		const all = group.ids.flatMap((id) => (steps.has(id) ? [[id, steps.get(id)!] as const] : []));
		const { pills, why } = pillsOf(all.map(([, s]) => s));
		if (!pills.length) return { lines: [], spots: [] };
		const change = (f: () => void) => () => {
			f();
			group.version++;
		};
		const out = [pillRow(group.open, pills, width)];
		const spots: ((() => void) | undefined)[] = [change(() => (group.open = !group.open))];
		if (!group.open) return { lines: [...out, ...(why ? outcomeOf(why.name, why.args, why.result, true, width).body : [])], spots };
		for (const [id, s] of all) {
			const state: Call["state"] = running(s) ? "running" : held(s) ? "warned" : failed(s) ? "failed" : "done";
			const note = running(s) || s.name === "todo_write" ? [] : outcomeOf(s.name, s.args, s.result, failed(s), width).note;
			spots[out.length] = change(() => void (group.whole.delete(id) || group.whole.add(id)));
			out.push(`  ${callRow({ ...words(s), state, note, ms: s.context.durationMs }, width - 2)}`);
			if (group.whole.has(id)) out.push(...wholeOf(s, width));
		}
		return { lines: out, spots };
	}

	/** `alone` draws a call that has no place in a run, and every call while ctrl+o has them open. */
	function fold(name: string, own: ToolRenderers | undefined, alone: ToolRenderers): ToolRenderers {
		const keep = (context: any, patch: Partial<Step>) => {
			const id = context.toolCallId;
			if (!id) return;
			steps.set(id, { ...(steps.get(id) ?? {}), name, own, context, ...patch } as Step);
			const group = groups.get(id);
			if (group) group.version++;
		};
		const groupOf = (context: any) => (context.expanded ? undefined : groups.get(context.toolCallId));
		return {
			renderShell: "self",
			renderCall(args: any, theme: Theme, context: any) {
				keep(context, { args, theme });
				const single: any = alone.renderCall!(args, theme, context);
				let kept: { version: number; group: Group; spots: ((() => void) | undefined)[] } | undefined;
				let live = false;
				const all = drawn(
					(width) => {
						const group = groupOf(context)!;
						const made = lines(group, width);
						kept = { version: group.version, group, spots: made.spots };
						live = group.ids.some((id) => steps.has(id) && running(steps.get(id)!));
						return made.lines;
					},
					() => live || kept?.group !== groupOf(context) || kept?.version !== kept?.group.version,
				);
				return {
					render(width: number): string[] {
						const group = groupOf(context);
						if (!group) return single.render(width);
						return group.ids.find((id) => steps.has(id)) === context.toolCallId ? all.render(width) : [];
					},
					handleMouse(event: Mouse) {
						if (!groupOf(context)) return single.handleMouse?.(event);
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
			},
			renderResult(result: any, options: any, theme: Theme, context: any) {
				keep(context, { args: context.args, theme, result });
				const single = alone.renderResult!(result, options, theme, context);
				return { render: (width: number) => (groupOf(context) ? [] : single.render(width)), invalidate: () => single.invalidate?.() } as any;
			},
		};
	}

	return {
		fold,
		apart: (name: string) => void apart.add(name),
		listen(view: { on?(event: string, handler: (event: any, ctx: any) => unknown): void } | undefined) {
			view?.on?.("session_start", (_event, ctx) => {
				// the steps say what happens; a "Thinking..." line between two of them says nothing
				ctx?.ui?.setHiddenThinkingLabel?.("");
				again(ctx);
			});
			view?.on?.("session_tree", (_event, ctx) => again(ctx));
			view?.on?.("session_compact", (_event, ctx) => {
				again(ctx);
				current = atStart = undefined; // Pi puts its notice at the end, and what comes next stands below it
			});
			view?.on?.("message_start", (event) => begin(event.message));
			for (const event of ["message_update", "message_end"]) view?.on?.(event, (e) => void (e.message?.role === "assistant" && walk(e.message)));
		},
	};
}
