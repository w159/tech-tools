// Atlas's own rows in Pi's transcript: one quiet line where Pi would print raw arguments or the gate's full text.
// ctrl+o (Pi's own "expand") still shows everything.
import type { ExtensionAPI, Theme } from "@earendil-works/pi-coding-agent";
import { agentLine, planLine } from "../plugins/atlas/mod/ui/card.ts";
import { bold, clip, ends, gap, type Line, run } from "../plugins/atlas/mod/ui/line.ts";
import { M } from "../plugins/atlas/mod/ui/marks.ts";
import { type BoardRow, planRows, problemOf } from "../plugins/atlas/mod/ui/model.ts";
import { goalOfBrief } from "../plugins/atlas/mod/ui/sources.ts";
import { plain } from "../plugins/atlas/mod/ui/words.ts";
import { roundLine } from "../plugins/atlas/mod/ui/loop.ts";
import { LOOP, roundOf } from "../plugins/atlas/mod/ui/loop-driver.ts";
import { Lines } from "./panel.ts";

export const textOf = (content: unknown): string =>
	typeof content === "string" ? content : Array.isArray(content) ? content.map((c) => (c?.type === "text" ? c.text : "")).filter(Boolean).join("\n") : "";

/** Atlas's own rows in the transcript: what was refused and why, and how the plan moved. */
export function registerRows(pi: ExtensionAPI) {
	pi.registerMessageRenderer?.(LOOP, (message, options, theme) => {
		return new Lines(theme, (cols) => {
			const row = roundLine(roundOf(textOf(message.content)) ?? { task: "" }, cols);
			return options.expanded ? [row, ...textOf(message.content).split("\n").flatMap((l) => wrapTo(l, cols - 2)).map((l): Line => [gap(2), run(l, "faint")])] : [row];
		});
	});
	pi.registerMessageRenderer?.("atlas-stop", (message, options, theme) => {
		const text = textOf(message.content);
		const [head, ...items] = refusal(text);
		return new Lines(theme, (cols, _ui) => {
			const rows: Line[] = wrapTo(head!, cols - 2).map((l, i) => [i ? gap(2) : bold(`${M.warn} `, "warn"), bold(l)]);
			for (const item of items) {
				const p = problemOf(item);
				rows.push(...wrapTo(p.title, cols - 4).map((l, i): Line => [gap(2), i ? gap(2) : run(`${M.next} `, "warn"), run(l)]));
				if (p.fix && options.expanded) rows.push(...wrapTo(p.fix, cols - 4).map((l): Line => [gap(4), run(l, "sub")]));
			}
			if (options.expanded) rows.push([], ...text.split("\n").flatMap((l) => wrapTo(l, cols - 2)).map((l): Line => [gap(2), run(l, "faint")]));
			return rows;
		});
	});
}
const wrapTo = (text: string, cols: number): string[] => {
	const out: string[] = [];
	let line = "";
	for (const word of plain(text).split(" ")) {
		if (line && line.length + word.length + 1 > cols) {
			out.push(line);
			line = "";
		}
		line = line ? `${line} ${word}` : word;
	}
	return [...out, line].map((l) => clip(l, cols));
};
/** The gate's refusal as a sentence and its open conditions. */
export function refusal(text: string): [string, ...string[]] {
	const items = text.split("\n").filter((l) => /^\s*(?:[-*]\s*)?\([a-z]\)/i.test(l) || /still open:/i.test(l)).flatMap((l) => l.replace(/^.*?still open:\s*/i, "").split(/\s(?=\([a-z]\)\s)/i));
	const open = items.map((l) => l.replace(/^\s*[-*]\s*/, "").trim()).filter((l) => l && !/^conditions:/i.test(l));
	// `BLOCK (x) - the header says done but ... (missing: ...)`: one condition with its own words
	const one = open.length ? undefined : /BLOCK\s*\([a-z]\)\s*-\s*([^\n]+)/.exec(text)?.[1];
	if (one) {
		const [what = "", missing] = one.split(/\s*\(missing:\s*/);
		open.push(missing ? `${what.replace(/;/g, ",")}; missing: ${missing.replace(/\)+\.?.*$/, "")}` : what);
	}
	return open.length ? [`Atlas sent the work back: ${open.length} ${open.length === 1 ? "check" : "checks"} still open`, ...open] : [plain(text.split("\n")[0] ?? "") || "Atlas sent the work back"];
}

/** Renderers of `todo_write` (style.ts) and `atlas_agent` (agents.ts): one quiet row instead of raw JSON. */
export const todoRow = {
	renderShell: "self" as const,
	renderCall: (args: { todos?: BoardRow[] }, theme: Theme, context?: { expanded?: boolean }) =>
		new Lines(theme, (cols, ui) => {
			const rows = planRows(args.todos ?? [], true, Date.now());
			const done = rows.filter((r) => r.state === "done").length;
			const now = rows.find((r) => r.state === "now");
			if (context?.expanded) return [[run("Plan  ", "sub"), run(`${done} of ${rows.length} done`)], ...rows.map((r) => [gap(2), ...planLine({ ...r, state: r.state === "now" ? "now" : r.state }, cols - 2, ui)])];
			return [ends([run("Plan  ", "sub"), run(`${done} of ${rows.length} done`), ...(now ? [run("  now  ", "faint"), run(now.text, "sub")] : [])], [], cols)];
		}),
	renderResult: (_result: unknown, _options: unknown, theme: Theme) => new Lines(theme, () => []),
};
export const agentRow = {
	renderShell: "self" as const,
	renderCall: (args: { agent?: string; name?: string; task?: string; resume?: string }, theme: Theme, context?: { isPartial?: boolean; isError?: boolean; durationMs?: number }) =>
		new Lines(theme, (cols, ui) => [
			agentLine({ name: String(args.name || args.agent || args.resume || "agent"), state: context?.isError ? "failed" : context?.isPartial === false ? "done" : "running", goal: goalOfBrief(args.task), doing: goalOfBrief(args.task), ...(context?.durationMs ? { secs: Math.round(context.durationMs / 1000) } : {}) }, cols, ui),
		]),
	renderResult: (result: { content?: unknown; details?: { now?: { calls?: number; doing?: string } } }, options: { expanded: boolean; isPartial: boolean }, theme: Theme) =>
		new Lines(theme, (cols) => {
			const now = result.details?.now;
			if (options.isPartial) return now ? [[gap(2), run(clip(`${now.doing ?? ""}`, cols - 2), "info")]] : [];
			const lines = textOf(result.content).split("\n").filter((l) => l.trim());
			const shown = options.expanded ? lines.flatMap((l) => wrapTo(l, cols - 2)) : lines.slice(0, 3).map((l) => clip(plain(l), cols - 2));
			return shown.map((l): Line => [gap(2), run(l, "sub")]);
		}),
};

