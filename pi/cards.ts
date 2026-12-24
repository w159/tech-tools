// Transcript cards on Pi: the `atlas-stop` entry hooks.ts writes, and the atlas_agent / atlas_team tool rows.
// Display only: a renderer never changes the stored message or what the model reads. ATLAS_PI_CARDS=off skips it.
import type { ExtensionAPI, Theme, ToolRenderers } from "@earendil-works/pi-coding-agent";
import { truncateToWidth, visibleWidth } from "@earendil-works/pi-tui";
import { msClock } from "../plugins/atlas/mod/design/atlas-ui.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { stripEscapes } from "../plugins/atlas/omp/strip-escapes.ts";

/** One painted line before clipping: plain text and the theme colour it takes. */
type Line = [color: Parameters<Theme["fg"]>[0], text: string];

const clean = (s: string) => stripEscapes(s.replace(/\t/g, "  "));

// Pi's own measure: it throws on a wider line, and counts emoji with a variation selector as 2 cells.
const graphemes = new Intl.Segmenter();

const fits = (text: string, width: number) => visibleWidth(text) <= width;

/** Cuts a word that is wider than the line across lines; returns the unfinished line. */
function cutWord(out: string[], start: string, word: string, width: number): string {
	let line = start;
	for (const { segment: char } of graphemes.segment(word)) {
		if (!fits(line + char, width)) {
			out.push(line);
			line = "";
		}
		line += char;
	}
	return line;
}

/** Appends a word, pushing full lines to `out`; returns the unfinished line. */
function addWord(out: string[], current: string, word: string, width: number): string {
	let line = current;
	if (line && !fits(line + word.trimEnd(), width)) {
		out.push(line.trimEnd());
		line = "";
	}
	return fits(line + word.trimEnd(), width) ? line + word : cutWord(out, line, word, width);
}

/** Word wrap by terminal cells; a word wider than the line is cut across lines. */
function wrap(text: string, width: number): string[] {
	const out: string[] = [];
	for (const source of clean(text).split("\n")) {
		let line = "";
		for (const word of source.split(/(?<= )/)) line = addWord(out, line, word, width);
		out.push(line.trimEnd());
	}
	return out;
}

/** Theme colour goes on after clipping, so no escape is ever cut. */
const card = (theme: Theme, build: (width: number) => Line[]) => ({
	render: (width: number) => (width < 2 ? [] : build(width).map(([color, text]) => theme.fg(color, truncateToWidth(clean(text).replace(/\n/g, " "), width, "…")))),
	invalidate() {},
});

const full = (text: string, width: number): Line[] => wrap(text.trim(), width).map((line) => ["toolOutput", line]);

const firstLine = (text: string) => text.split("\n").find((l) => l.trim())?.trim() ?? "";

const textOf = (content: unknown): string =>
	typeof content === "string" ? content : Array.isArray(content) ? content.map((c) => (c?.type === "text" ? c.text : "")).join("\n") : "";

/** The first three wrapped lines of the rule, and a hint when there is more to see. */
function collapsedRule(firstDetail: string | undefined, gate: string, detailCount: number, width: number): Line[] {
	const rule = wrap(firstDetail?.trim() ?? gate, width);
	const shown: Line[] = rule.slice(0, 3).map((line) => ["muted", line]);
	if (rule.length > 3 || detailCount > 1) shown.push(["dim", "expand for the full text"]);
	return shown;
}

/** The gate's reason: its headline names the gate, the first line under it names the rule and the fix. */
function stopLines(reason: string, expanded: boolean, width: number): Line[] {
	const [head = "", ...rest] = reason.trim().split("\n");
	const gate = head.replace(/^\[atlas\]\s*/, "");
	const title: Line = ["warning", `■ Atlas sent the reply back: ${gate}`];
	if (expanded) return [title, ...full(reason, width)];
	const body = rest.filter((l) => l.trim());
	return [title, ...collapsedRule(body[0], gate, body.length, width)];
}

const shortName = (agent: unknown) => String(agent ?? "").replace(/^(atlas|armada|programmer):/, "");

const agentSubject = (a: any) => [shortName(a.agent), a.name, a.resume && `resume ${a.resume}`];

const teamSubject = (a: any) => [a.action, a.class && `${a.class}/${a.effort ?? "?"}`, a.name ?? a.team];

function goalOf(brief: unknown): string {
	const task = String(brief ?? "");
	// a one-line brief keeps going after GOAL: stop at the next ALL-CAPS label
	return /^\s*GOAL:\s*(.+?)(?=\s+[A-Z][A-Z ]*[A-Z]:|$)/m.exec(task)?.[1] ?? firstLine(task);
}

function callLines(tool: string, args: any): Line[] {
	const a = args ?? {};
	const who = tool === "atlas_agent" ? agentSubject(a) : teamSubject(a);
	const goal = goalOf(a.task);
	const lines: Line[] = [["toolTitle", [tool, ...who.filter(Boolean)].join(" ")]];
	if (goal) lines.push(["muted", goal]);
	return lines;
}

/** What the report delivered: its DELIVERABLE line, else the first line that says something besides the STATUS word. */
const outcomeOf = (report: string) => /^\s*DELIVERABLE:[ \t]*(\S.*)$/m.exec(report)?.[1] ?? firstLine(report.replace(/^\s*STATUS:[ \t]*[A-Z_]*[ \t.:;-]*/, ""));

const TEAM_FAILED = /^\s*\{[^\n]*"ok":\s*false/;

const hasFailed = (tool: string, text: string, isError: boolean) => isError || (tool === "atlas_team" && TEAM_FAILED.test(text));

/** Only an atlas_agent result carries a status worth showing. */
function statusWord(tool: string, status: unknown): string {
	if (tool !== "atlas_agent" || typeof status !== "string" || status === "UNKNOWN") return "done";
	return status.toLowerCase();
}

const WORD_COLORS = new Map<string, Line[0]>([
	["done", "success"],
	["failed", "error"],
]);

function stateOf(tool: string, text: string, status: unknown, isError: boolean): { word: string; color: Line[0] } {
	if (hasFailed(tool, text, isError)) return { word: "failed", color: "error" };
	const word = statusWord(tool, status);
	return { word, color: WORD_COLORS.get(word) ?? "warning" };
}

const elapsed = (durationMs: number | undefined) => (durationMs === undefined ? "" : ` ${msClock(durationMs)}`);

function renderers(tool: string): ToolRenderers {
	return {
		renderCall: (args, theme) => card(theme, () => callLines(tool, args)),
		renderResult: (result, options, theme, context) =>
			card(theme, (width) => {
				const text = textOf(result.content);
				if (options.isPartial) return [["warning", `● running  ${firstLine(text)}`]];
				const { word, color } = stateOf(tool, text, (result.details as any)?.status, context.isError);
				const head: Line = [color, `● ${word}${elapsed(context.durationMs)}  ${outcomeOf(text)}`.trimEnd()];
				return options.expanded ? [head, ...full(text, width)] : [head];
			}),
	};
}

export function registerCards(_view: unknown, pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_CARDS")) return;
	pi.registerMessageRenderer("atlas-stop", (message, { expanded }, theme) => {
		const reason = textOf(message.content);
		return reason.trim() ? card(theme, (width) => stopLines(reason, expanded, width)) : undefined;
	});
	pi.registerToolRenderer((name, next) => (name === "atlas_agent" || name === "atlas_team" ? { ...next(), ...renderers(name) } : next()));
}
