// Transcript cards on Pi: the `atlas-stop` entry hooks.ts writes, and the atlas_agent / atlas_team tool rows.
// Display only: a renderer never changes the stored message or what the model reads. ATLAS_PI_CARDS=off skips it.
import type { ExtensionAPI, ToolRenderers } from "@earendil-works/pi-coding-agent";
import { truncateToWidth, visibleWidth } from "@earendil-works/pi-tui";
import { problemOf } from "../plugins/atlas/mod/ui/model.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { stripEscapes } from "./strip-escapes.ts";
import { badge, indent, isNarrow } from "./badge.ts";
import { button, row, type Segment, space } from "./kit.ts";
import { refusal } from "./rows.ts";
import { besides } from "./steps.ts";
import { callRow, cut, drawn, foldable, foldMark, heldBack, measureWith, under, wrapped } from "./tools.ts";

type Color = "success" | "warning" | "error";

const clean = (s: string) => stripEscapes(s.replace(/\t/g, "  "));

const firstLine = (text: string) => text.split("\n").find((l) => l.trim())?.trim() ?? "";

const textOf = (content: unknown): string =>
	typeof content === "string" ? content : Array.isArray(content) ? content.map((c) => (c?.type === "text" ? c.text : "")).join("\n") : "";

/** The first refusal with each set of open points; one that says the same again takes one line. */
const refused = new Map<string, unknown>();
/** One line: the badge of a gate, and the first thing the gate wants, without its own letters. All of it when opened. */
function stopLines(reason: string, expanded: boolean, width: number, again = false): string[] {
	const [title, ...open] = refusal(reason);
	const lines = open.length ? open.map((o) => problemOf(o)).map((p) => (p.fix ? `${p.title}: ${p.fix}` : p.title)) : [title.replace(/^BLOCK\s*\([a-z]\)\s*-\s*/i, "")];
	const label = badge("gate", { small: isNarrow(width) });
	const head = cut(`Reply sent back${again ? " again" : ""}`, Math.max(1, width - indent(width) - 1));
	const more = lines.length > 1 ? ` and ${lines.length - 1} more` : "";
	const room = width - indent(width) - visibleWidth(head) - visibleWidth(more) - 6;
	const said: Segment[] = again || expanded || room < 12 ? [] : [space(2), { text: cut(clean(lines[0]!), room), ink: "sub" }, { text: more, ink: "faint" }];
	return [row([space(), label, space(2), { text: head, ink: "text", bold: true }, ...said, foldMark(expanded)], width, visibleWidth).line, ...(expanded ? wrapped(reason.trim(), width, "sub") : [])];
}

const shortName = (agent: unknown) => String(agent ?? "").replace(/^(atlas|armada|programmer):/, "");

const agentSubject = (a: any) => [shortName(a.agent), a.name, a.resume && `resume ${a.resume}`];

const teamSubject = (a: any) => [a.action, a.class && `${a.class}/${a.effort ?? "?"}`, a.name ?? a.team];

function goalOf(brief: unknown): string {
	const task = String(brief ?? "");
	// a one-line brief keeps going after GOAL: stop at the next ALL-CAPS label
	return /^\s*GOAL:\s*(.+?)(?=\s+[A-Z][A-Z ]*[A-Z]:|$)/m.exec(task)?.[1] ?? firstLine(task);
}

/** What the report delivered: its DELIVERABLE line, else the first line that says something besides the STATUS word. */
const outcomeOf = (report: string) => /^\s*DELIVERABLE:[ \t]*(\S.*)$/m.exec(report)?.[1] ?? firstLine(report.replace(/^\s*STATUS:[ \t]*[A-Z_]*[ \t.:;-]*/, ""));

/** A checker's answer, when its report opens with one. */
const VERDICT = /^(PASS|FAIL)(?:ED)?\b[\s.:-]*/;
const unmarked = (text: string) => text.replace(/^\s*(?:#+|>)\s+/gm, "").replace(/\*\*|`/g, "");

const TEAM_FAILED = /^\s*\{[^\n]*"ok":\s*false/;

const hasFailed = (tool: string, text: string, isError: boolean) => isError || (tool === "atlas_team" && TEAM_FAILED.test(text));

/** Only an atlas_agent result carries a status worth showing. */
function statusWord(tool: string, status: unknown): string {
	if (tool !== "atlas_agent" || typeof status !== "string" || status === "UNKNOWN") return "done";
	return status.toLowerCase();
}

const WORD_COLORS = new Map<string, Color>([
	["done", "success"],
	["failed", "error"],
]);

function stateOf(tool: string, text: string, status: unknown, isError: boolean): { word: string; color: Color } {
	if (isError && heldBack(text)) return { word: "held back by Atlas", color: "warning" };
	if (isError && /\b(aborted|stopped by the owner)\b/.test(firstLine(text))) return { word: "stopped", color: "warning" };
	if (hasFailed(tool, text, isError)) return { word: "failed", color: "error" };
	const word = statusWord(tool, status);
	const verdict = word === "done" && tool === "atlas_agent" ? VERDICT.exec(outcomeOf(unmarked(text)))?.[1] : undefined;
	if (verdict) return verdict === "PASS" ? { word: "passed", color: "success" } : { word: "not passed", color: "warning" };
	return { word, color: WORD_COLORS.get(word) ?? "warning" };
}

const KIND = { success: "ok", warning: "warn", error: "bad" } as const;
const VERB: Record<string, string> = { atlas_agent: "Agent", atlas_team: "Team" };
/** The same quiet line as every other tool (tools.ts): who was sent, for what, and what came back. */
function renderers(tool: string): ToolRenderers {
	const who = (args: any) => (tool === "atlas_agent" ? agentSubject(args ?? {}) : teamSubject(args ?? {})).filter(Boolean).join("  ");
	return {
		renderShell: "self",
		renderCall: (args: any, _theme, context: any) => {
			const goal = goalOf(args?.task);
			return drawn(
				(width) => {
					const { text = "", status } = context.state;
					const { word, color } = stateOf(tool, text, status, context.isError);
					const state = context.isPartial ? "running" : color === "error" ? "failed" : color === "warning" ? "warned" : "done";
					return [callRow({ verb: VERB[tool]!, target: who(args), state, ms: context.durationMs, ...(context.isPartial ? {} : { note: [button(word, KIND[color])] }) }, width), ...(goal && context.expanded ? under([goal], width) : [])];
				},
				() => context.isPartial,
			);
		},
		renderResult: (result, options, _theme, context: any) => {
			const text = textOf(result.content);
			Object.assign(context.state, { text, status: (result.details as any)?.status });
			return drawn((width) => {
				// the name and the clock are in the row above
				if (options.isPartial) return under([firstLine(text).replace(/^[\w-]+: (?:[\d:hms ]+, )?/, "")].filter(Boolean), width);
				const { word } = stateOf(tool, text, (result.details as any)?.status, context.isError);
				const report = unmarked(text);
				const line = outcomeOf(report);
				// "FAIL" alone on its line: the next one says what
				const said = word === "stopped" ? "" : (heldBack(text) ?? (line.replace(VERDICT, "") || firstLine(report.slice(report.indexOf(line) + line.length))));
				const head = under([said].filter(Boolean), width, "sub");
				return options.expanded ? [...head, ...wrapped(text.trim(), width)] : head;
			});
		},
	};
}

/** The same outcome in two words, for the pill that stands for the row once the turn is over. */
const told = (tool: string) => ({ args, text, details, isError }: { args: any; text: string; details: any; isError: boolean }) => {
	const { word, color } = stateOf(tool, text, details?.status, isError);
	return { name: (tool === "atlas_agent" ? shortName(args?.agent) : `team ${args?.action ?? ""}`).trim() || "agent", word, tone: KIND[color] };
};

export function registerCards(view: { on?(event: string, handler: () => void): void } | undefined, pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_CARDS")) return;
	measureWith({ visibleWidth: (text) => visibleWidth(text), truncateToWidth: (text, cells, end) => truncateToWidth(text, cells, end) });
	view?.on?.("session_start", () => refused.clear());
	pi.registerMessageRenderer("atlas-stop", (message, { expanded }) => {
		const reason = textOf(message.content);
		if (!reason.trim()) return undefined;
		const points = refusal(reason).slice(1).map((o) => problemOf(o).title).sort().join("\n");
		const id = (message as any).timestamp ?? message;
		if (points && !refused.has(points)) refused.set(points, id);
		return foldable(id, expanded, (open) => drawn((width) => stopLines(reason, open, width, !!points && refused.get(points) !== id)));
	});
	pi.registerToolRenderer((name, next) => (name === "atlas_agent" || name === "atlas_team" ? besides(name, { ...next(), ...renderers(name) }, told(name)) : next()));
}
