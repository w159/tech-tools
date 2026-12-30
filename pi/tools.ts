// Tool calls in the conversation. steps.ts folds a run of them into one line of pills; a call on its own is one quiet
// line (what was done, to what, how it went). An edit shows its changed lines, a failure shows why. A click or ctrl+o still opens Pi's own full view.
// ATLAS_PI_TOOLS=off gives Pi's drawing back. Display only: the message and what the model reads stay as they are.
import type { ExtensionAPI, Theme, ToolRenderers } from "@earendil-works/pi-coding-agent";
import { clip } from "../plugins/atlas/mod/ui/line.ts";
import { textWidth } from "../plugins/atlas/mod/ui/width.ts";
import { doingOf } from "../plugins/atlas/mod/ui/model.ts";
import { denialOf } from "../plugins/atlas/mod/ui/sources.ts";
import { clock } from "../plugins/atlas/mod/ui/words.ts";
import { laneToolOf } from "../plugins/atlas/mod/ui/workers.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { badge, indent, isNarrow, type Kind } from "./badge.ts";
import { spinNow } from "./board.ts";
import { paint, row, type Segment, space } from "./kit.ts";
import { icon, mix, onSurface, type Tone, tokens } from "./look.ts";
import { folding, tidy } from "./steps.ts";
import { stripEscapes } from "./strip-escapes.ts";

/** How a call went, and the words for it. */
export interface Call {
	verb: string;
	target: string;
	state: "running" | "done" | "failed" | "warned";
	/** Beside the target: "+3 −1", "12 lines". */
	note?: Segment[];
	ms?: number;
}
type Drawn = { render(width: number): string[]; invalidate(): void };

export const clean = (text: string) => stripEscapes(text.replace(/\t/g, "  ")).replace(/[\x00-\x08\x0b-\x1f\x7f]/g, "");
/** Pi throws on a line its own measure calls too wide, so that measure is used once Pi has handed it over (screen.ts,
 * cards.ts). Until then, as in tests without Pi, the shared one. */
let measure = { visibleWidth: (text: string) => textWidth(stripEscapes(text)), truncateToWidth: (text: string, cells: number, _end?: string) => clip(text, cells) };
export const measureWith = (lib: typeof measure) => void (measure = lib);
export const visibleWidth = (text: string) => measure.visibleWidth(text);
export const cut = (text: string, cells: number) => (visibleWidth(text) <= cells ? text : cells < 2 ? "" : measure.truncateToWidth(text, cells, "…").replace(/\x1b\[[0-9;]*m/g, ""));
const MARK: Record<Exclude<Call["state"], "running">, [string, Tone]> = { done: ["✓", "ok"], failed: ["✕", "bad"], warned: ["▲", "warn"] };
/** The badge of what `wordsOf` calls a step; any other verb is a tool of its own, named beside the badge. */
const KIND: Record<string, Kind> = { Read: "read", Search: "search", Find: "search", List: "search", Run: "run", Edit: "edit", Write: "edit", Plan: "plan", Agent: "agent", Team: "agent", Atlas: "atlas" };
export const kindOfVerb = (verb: string): Kind => KIND[verb] ?? "tool";
/** The words beside the badge: with the verb where the badge does not say it. */
export const beside = ({ verb, target }: Pick<Call, "verb" | "target">): string => (/^(?:Read|Search|Find|Run|Edit|Plan|Agent|Atlas)$/.test(verb) ? target : `${verb} ${target}`);

/** Drawn again only when something it shows has changed, so that a finished call costs nothing per frame. */
export function drawn(build: (width: number) => string[], live = () => false): Drawn {
	let kept: { width: number; look: unknown; lines: string[] } | undefined;
	return {
		render(width) {
			if (kept && kept.width === width && kept.look === tokens() && !live()) return kept.lines;
			kept = { width, look: tokens(), lines: width < 8 ? [] : build(width) };
			return kept.lines;
		},
		invalidate() {
			kept = undefined;
		},
	};
}

/** The mark of a line that a click opens or closes. */
export const foldMark = (open: boolean): Segment => ({ text: `  ${icon(open ? "opened" : "shut") || (open ? "v" : ">")}`, ink: "faint", drop: 1 });
/** The messages a click has opened; Pi makes a new component for one when it draws the conversation again. */
const opened = new Set<unknown>();
/** A message that a click opens and closes. Pi's own ctrl+o (`expanded`) opens it too, and then a click changes nothing. */
export function foldable(id: unknown, expanded: boolean, make: (open: boolean) => Drawn) {
	let kept: { open: boolean; view: Drawn } | undefined;
	const view = () => {
		const open = expanded || opened.has(id);
		if (kept?.open !== open) kept = { open, view: make(open) };
		return kept.view;
	};
	return {
		render: (width: number) => view().render(width),
		invalidate: () => view().invalidate(),
		handleMouse(event: { type: string; button: string }) {
			if (expanded || event.type !== "click" || event.button !== "left") return undefined;
			if (!opened.delete(id)) opened.add(id);
			return { handled: true };
		},
	};
}

/** One call: its badge and what it was about. `listed` is a line of the list under a badge, which needs none of its own. */
export function callRow(call: Call, width: number, listed = false): string {
	const [mark, tone] = call.state === "running" ? [spinNow(), "accent" as Tone] : MARK[call.state];
	// a quick call needs no clock
	const time = call.ms !== undefined && call.ms >= 1000 ? `${clock(call.ms / 1000)} ` : "";
	const note = call.note ?? [];
	const size = (segments: Segment[]) => segments.reduce((sum, s) => sum + visibleWidth(s.text), 0);
	const head: Segment[] = listed ? [space(indent(width))] : [space(), badge(kindOfVerb(call.verb), { small: isNarrow(width) }), space(2)];
	// the badge stands for a call that went well
	if (listed || call.state !== "done") head.push({ text: `${mark} `, ink: tone });
	const room = width - size(head) - (size(note) ? size(note) + 2 : 0) - time.length - 1;
	const target = cut(clean(beside(call)).replace(/\s+/g, " ").trim(), room);
	const used = size(head) + visibleWidth(target) + (size(note) ? size(note) + 2 : 0);
	return row([...head, { text: target, ink: call.state === "failed" ? "bad" : listed ? "sub" : "text" }, ...(note.length ? [space(2), ...note] : []), space(Math.max(1, width - used - time.length)), { text: time, ink: "faint" }], width, visibleWidth).line;
}
/** Lines under a call, in the column of what it was about. */
export const under = (lines: string[], width: number, ink: Tone = "faint"): string[] => lines.map((l) => `${" ".repeat(indent(width))}${paint(cut(clean(l), width - indent(width) - 1), { ink })}`);

const graphemes = new Intl.Segmenter();
const fits = (text: string, width: number) => visibleWidth(text) <= width;
/** Cuts a word that is wider than the line across lines; returns the unfinished line. */
function cutWord(out: string[], word: string, width: number): string {
	let line = "";
	for (const { segment: char } of graphemes.segment(word)) {
		if (line && !fits(line + char, width)) {
			out.push(line);
			line = "";
		}
		line += char;
	}
	return line;
}
/** Appends a word, pushing full lines to `out`; returns the unfinished line. */
function addWord(out: string[], current: string, word: string, width: number): string {
	// the spaces after a word may hang over the edge: they are trimmed with the line
	const bare = word.trimEnd();
	if (fits(current + bare, width)) return current + word;
	if (current.trim()) out.push(current.trimEnd());
	return (fits(bare, width) ? bare : cutWord(out, bare, width)) + word.slice(bare.length);
}
/** Word wrap by terminal cells; a word wider than the line is cut across lines. */
export function wrap(text: string, width: number): string[] {
	const out: string[] = [];
	for (const source of clean(text).split("\n")) {
		let line = "";
		for (const word of source.split(/(?<= )(?! )/)) line = addWord(out, line, word, width);
		out.push(line.trimEnd());
	}
	return out;
}
/** All of a text under a call: what is opened is never cut. */
export const wrapped = (text: string, width: number, ink: Tone = "faint"): string[] => under(wrap(text, Math.max(1, width - indent(width) - 1)), width, ink);
/** What a tool without a drawing of its own was asked, one argument after the other. */
export const askedOf = (args: any): string => Object.entries(args ?? {}).map(([key, value]) => `${key}: ${typeof value === "string" ? value : JSON.stringify(value)}`).join("\n");

/** How the refusals of Atlas's gates begin: "DENY - ", "NOT_READY (a) - ", or the name of the gate. */
const REFUSALS = [/^(?:DENY|BLOCK|STOP|LOOP|ROUTE|RETRYABLE|NOT_READY|UNAVAILABLE)(?: \([a-z]\))? - ([^\n]+)/, /^\[atlas (?:gate|advisor)\] ([^\n]+)/, /^(?:atlas (?:git policy|learning)|fallow-gate)(?: \([^)\n]*\))?: ([^\n]+)/];
const firstClause = (said: string) => said.replace(/`/g, "").replace(/(?<=[\w)]{3}[.:;])\s.*$/, "").replace(/[.:;]$/, "");
/** What a gate of Atlas said in place of running a call. It steers the model and is no failure of the work. */
export function heldBack(text: string): string | undefined {
	// "DENY (phase gate) - ..." has words of its own in the board
	if (/^\s*DENY\s*\(/.test(text)) return denialOf(text);
	const said = REFUSALS.map((opening) => opening.exec(text.trim())?.[1]).find(Boolean);
	return said && firstClause(said);
}
const linesOf = (text: string) => text.split("\n").map((l) => l.trimEnd()).filter((l) => l.trim());
export const textOf = (content: unknown): string => (Array.isArray(content) ? content.map((c) => (c?.type === "text" ? c.text : "")).join("\n") : "");
const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The changed lines of an edit, on their own ground like in a review. */
export function diffLines(diff: string, width: number, most: number): string[] {
	const t = tokens();
	const all = diff.split("\n");
	// what surrounds a change says where it is; more than one line of it only takes room
	const near = all.filter((l, i) => /^[+-]/.test(l) || [all[i - 1], all[i + 1]].some((n) => /^[+-]/.test(n ?? "")));
	const shown = near.slice(0, near.length > most ? most - 1 : most);
	const IN = indent(width);
	const out = shown.map((l) => {
		const kind = l[0];
		const [, no = "", code = ""] = /^[ +-](\s*\d*) ?(.*)$/.exec(clean(l)) ?? [];
		const text = `${no} ${kind === "+" ? "+" : kind === "-" ? "-" : " "} ${code}`;
		const cells = width - IN - 1;
		if (kind !== "+" && kind !== "-") return `${" ".repeat(IN)}${paint(cut(` ${text}`, cells), { ink: "faint" })}`;
		const tone = kind === "+" ? t.ok : t.bad;
		return `${" ".repeat(IN)}${onSurface(paint(cut(` ${text}`, cells), { ink: mix(tone, t.text, 0.25) }), mix(t.bg, tone, 0.13), cells, visibleWidth)}`;
	});
	if (near.length > shown.length) out.push(...under([`${near.length - shown.length} more changed lines`], width));
	return out;
}

const VERBS: Record<string, string> = { read: "Read", edit: "Edit", write: "Write", bash: "Run", grep: "Search", find: "Find", ls: "List" };
/** "phase advance" for a command that only runs one of Atlas's own scripts: its path and session id tell nobody anything. */
const ownScript = (command: string): string | undefined => {
	const [, script, sub = ""] = /^\s*(?:python3?|uv run)\s+(?:"[^"]*|'[^']*|\S*)\/atlas\/[^\s"']*scripts\/atlas_(\w+)\.py["']?(?:\s+([a-z][\w-]*))?[^;&|\n]*$/.exec(command) ?? [];
	return script && `${script} ${sub}`.replace(/[_-]/g, " ").trim();
};
/** pi-mcp-adapter's own tools: `mcp`, and `mcp__<server>` for one server. Both name the tool they reach in `tool`. */
const ADAPTER = /^mcp(?:__(?!.*__).+)?$/;
function reached(args: unknown): unknown {
	if (typeof args !== "string") return args;
	try {
		return JSON.parse(args);
	} catch {
		return {}; // still being written
	}
}
/** "Editing cart.py" for a call of any tool, as the verb and what it is done to. */
export function wordsOf(name: string, args: any): Pick<Call, "verb" | "target"> {
	const a = args ?? {};
	if (ADAPTER.test(name) && typeof a.tool === "string") return wordsOf(`mcp__${a.server ?? "server"}__${a.tool}`, reached(a.args));
	if (name === "mcp") return { verb: "Search", target: String(a.search ?? a.describe ?? a.instructions ?? a.connect ?? a.server ?? "MCP servers") };
	const own = name === "bash" ? ownScript(String(a.command ?? "")) : undefined;
	if (own) return { verb: "Atlas", target: own };
	if (name === "bash") return { verb: "Run", target: tidy(String(a.command ?? "")) };
	if (Array.isArray(a.commands)) return { verb: "Run", target: a.commands.length === 1 ? tidy(String(a.commands[0])) : `${a.commands.length} commands` };
	if (typeof a.code === "string" && /(execute|codemode)$/.test(name)) return { verb: "Run", target: /^(shell|bash|sh)$/.test(a.language ?? "") ? tidy(a.code) : `a ${a.language ?? "tool"} script` };
	if (typeof a.command === "string" && /shell$/.test(name)) return { verb: "Run", target: tidy(a.command) };
	const path = String(a.path ?? a.file_path ?? "");
	if (name === "grep" || name === "find") return { verb: VERBS[name]!, target: `${a.pattern ?? ""}${path && path !== "." ? ` in ${path}` : ""}` };
	if (VERBS[name]) return { verb: VERBS[name]!, target: path || "." };
	const seen = laneToolOf(name, args);
	const doing = doingOf(seen);
	const known = /^(Reading|Editing|Running|Searching) (.+)$/s.exec(doing);
	if (known) return { verb: { Reading: "Read", Editing: "Edit", Running: "Run", Searching: "Search" }[known[1]!]!, target: known[2]! };
	const first = seen.target || String(Object.values(a).find((v) => typeof v === "string" && v.trim()) ?? "");
	return { verb: name.split("__").at(-1)!.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), target: first };
}

/** At most three lines of a failure: the ones that name what broke, else the last ones of a command, the first ones of another tool. */
export function reasonOf(lines: string[], command: boolean): string[] {
	// what passed, the counts at the end, a ruler and a marker under code are no reason
	const telling = lines.filter((l) => /[\p{L}\p{N}]/u.test(l) && !/^\s*(?:\(pass\)|✓|\d+ (?:pass|fail|skip|expect\(\) calls)$|Ran \d+ tests?\b|FAILED \((?:failures|errors)|Traceback \(|File ".*", line \d+|npm (?:ERR!|error) (?:code|path|A complete log)|(?:FAIL|ERROR): \w+ \()/.test(l));
	const from = telling.length ? telling : lines;
	const named = from.filter((l) => /\b(?:\w*(?:Error|Exception)\b|error\b|fail(?:ed|ure)?\b|expected\b|received\b|cannot\b|can't\b|could not\b|denied\b|not found\b|no such\b|undefined\b|fatal\b|panic\w*)/i.test(l));
	const best = named.length ? named : from;
	return (command ? best.slice(-3) : best.slice(0, 3)).map((l) => l.trim());
}

/** What the result adds to the line, and the lines under it. */
export function outcomeOf(name: string, args: any, result: any, failed: boolean, width: number): { note: Segment[]; body: string[] } {
	const text = textOf(result?.content);
	const lines = linesOf(clean(text)).filter((l, _i, all) => all.length === 1 || !/^Command exited with code \d+$/.test(l));
	const held = failed ? heldBack(text) : undefined;
	if (held) return { note: [{ text: "held back by Atlas", ink: "warn" }], body: under([held], width) };
	if (failed) {
		return { note: [], body: under(reasonOf(lines, name === "bash"), width, "sub") };
	}
	if (name === "edit" && typeof result?.details?.diff === "string") {
		const diff: string = result.details.diff;
		const added = (diff.match(/^\+/gm) ?? []).length;
		const removed = (diff.match(/^-/gm) ?? []).length;
		return { note: [{ text: `+${added}`, ink: "ok" }, { text: ` −${removed}`, ink: "bad" }], body: diffLines(diff, width, 12) };
	}
	if (name === "write") return { note: [{ text: `+${String(args?.content ?? "").split("\n").length}`, ink: "ok" }], body: [] };
	if (name === "read") return { note: result?.content?.some?.((c: any) => c.type === "image") ? [] : [{ text: count(text.split("\n").length, "line"), ink: "faint" }], body: [] };
	if (name === "grep" || name === "find" || name === "ls") return { note: [{ text: /^no /i.test(text.trim()) ? "nothing found" : count(lines.length, name === "ls" ? "entry" : "match", name === "ls" ? "entries" : "matches"), ink: "faint" }], body: [] };
	// the last line of a command is usually its verdict
	if (name === "bash" && ownScript(String(args?.command ?? ""))) {
		// "advanced implement -> verify", "ok", or the first line of what it says
		const [said = ""] = lines;
		const step = /^advanced (\w+) -> (\w+)/.exec(said);
		return { note: [{ text: step ? `${step[1]} to ${step[2]}` : cut(said, 60), ink: "sub" }], body: [] };
	}
	if (name === "bash") return { note: [], body: under(lines.filter((l) => !/^\(no output\)$/i.test(l)).slice(-1), width) };
	return { note: [], body: [] };
}

type Shared = { call?: Call; body?: (width: number) => string[] };
/** Renderers for any tool: `own` are Pi's, for the opened view. */
export function quiet(name: string, own: ToolRenderers | undefined): ToolRenderers {
	return {
		renderShell: "self",
		renderCall(args: any, theme: Theme, context: any) {
			const shared: Shared = context.state;
			const state: Call["state"] = context.isPartial ? "running" : context.isError ? "failed" : "done";
			shared.call = { ...wordsOf(name, args), state, ms: context.durationMs };
			const head = shared.call;
			if (silent(name, args) && !context.isError && !context.expanded) return drawn(() => []);
			if (context.expanded && own?.renderCall) {
				// Pi's own header keeps the whole command or path; it is asked with a state of its own
				const full = own.renderCall(args, theme, { ...context, state: ((context.state as any).own ??= {}), lastComponent: undefined });
				return { render: (width: number) => [callRow({ ...head, target: "" }, width), ...full.render(Math.max(1, width - indent(width) - 1)).map((l) => " ".repeat(indent(width)) + l)], invalidate: () => full.invalidate?.() };
			}
			const asked = context.expanded ? askedOf(args) : "";
			return drawn((width) => [callRow(shared.call ?? head, width), ...(asked ? wrapped(asked, width) : [])], () => head.state === "running" || shared.call !== undefined && shared.call.note !== undefined && head.note === undefined);
		},
		renderResult(result: any, options: any, theme: Theme, context: any) {
			const shared: Shared = context.state;
			if (options.isPartial) {
				const tail = linesOf(clean(textOf(result?.content))).slice(-3);
				return drawn((width) => under(tail, width));
			}
			if (options.expanded && own?.renderResult) {
				const full = own.renderResult(result, options, theme, { ...context, state: ((context.state as any).own ??= {}), lastComponent: undefined });
				return { render: (width: number) => full.render(Math.max(1, width - indent(width) - 1)).map((l) => " ".repeat(indent(width)) + l), invalidate: () => full.invalidate?.() };
			}
			if (shared.call) {
				shared.call.note = outcomeOf(name, context.args, result, context.isError, 80).note;
				if (context.isError && heldBack(textOf(result?.content))) shared.call.state = "warned";
			}
			if (silent(name, context.args) && !context.isError && !options.expanded) return drawn(() => []);
			if (options.expanded) return drawn((width) => wrapped(textOf(result?.content), width, "sub"));
			return drawn((width) => outcomeOf(name, context.args, result, context.isError, width).body);
		},
	};
}

/** Atlas's bookkeeping of its phases: the panel says the phase, so a call that went well is seen only when opened. */
export const silent = (name: string, args: any) => name === "bash" && !!ownScript(String(args?.command ?? ""))?.startsWith("phase ");

/** Tools that draw themselves in one line already, or whose drawing is the point. */
const OWN = new Set(["atlas_agent", "atlas_team"]);

export function registerTools(view: Parameters<ReturnType<typeof folding>["listen"]>[0], pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_TOOLS")) return;
	if (!pi.registerToolRenderer) return;
	const steps = folding();
	steps.listen(view);
	pi.registerToolRenderer((name, next) => {
		const own = next();
		// another package's tool with a drawing of its own keeps it; an MCP call is a step like any other
		if (name === "todo_write" && own?.renderCall && own.renderResult) return steps.fold(name, own, own);
		if (OWN.has(name) || (own?.renderShell === "self" && !VERBS[name] && !name.startsWith("mcp__") && name !== "mcp")) {
			// cards.ts comes after this and draws Atlas's own; it asks for the same itself
			return own && !OWN.has(name) ? steps.apart(name, own) : own;
		}
		return steps.fold(name, own, quiet(name, own));
	});
}
