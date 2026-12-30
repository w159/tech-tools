// Atlas's own rows in Pi's transcript: one quiet line where Pi would print raw arguments or the gate's full text.
// ctrl+o (Pi's own "expand") still shows everything.
import type { ExtensionAPI, Theme } from "@earendil-works/pi-coding-agent";
import { bold, clip, gap, type Line, run } from "../plugins/atlas/mod/ui/line.ts";
import { M } from "../plugins/atlas/mod/ui/marks.ts";
import { type BoardRow, planRows, problemOf } from "../plugins/atlas/mod/ui/model.ts";
import { plain } from "../plugins/atlas/mod/ui/words.ts";
import { LOOP, roundOf } from "../plugins/atlas/mod/ui/loop-driver.ts";
import { badge, indent, isNarrow } from "./badge.ts";
import { row, space } from "./kit.ts";
import { Lines } from "./panel.ts";
import { flat as textOf } from "./claude-shape.ts";
import { callRow, cut, drawn, foldable, foldMark, under, visibleWidth } from "./tools.ts";

export { textOf };

/** Atlas's own rows in the transcript: a loop's round, and a refusal where cards.ts (registered later) does not draw it. */
export function registerRows(pi: ExtensionAPI) {
	pi.registerMessageRenderer?.(LOOP, (message, options) => {
		const text = textOf(message.content);
		const { n, max, task } = roundOf(text) ?? { task: "" };
		const said = n ? `Round ${n} of ${max}  ` : "";
		return foldable((message as any).timestamp ?? message, options.expanded, (open) => drawn((width) => {
			const cells = width - indent(width) - visibleWidth(said) - 4;
			const head = row([space(), badge("loop", { small: isNarrow(width) }), space(2), { text: said, ink: "text", bold: true }, { text: cut(plain(n ? task : `working out what proves it done: ${task}`), cells), ink: "sub" }, foldMark(open)], width, visibleWidth).line;
			return open ? [head, ...under(text.split("\n").flatMap((l) => wrapTo(l, Math.max(8, width - indent(width) - 1))), width)] : [head];
		}));
	});
	pi.registerMessageRenderer?.("atlas-stop", (message, options, theme) => {
		const text = textOf(message.content);
		const [head, ...items] = refusal(text);
		return foldable((message as any).timestamp ?? message, options.expanded, (open) => new Lines(theme, (cols, _ui) => {
			const rows: Line[] = wrapTo(head!, cols - 5).map((l, i) => [i ? gap(2) : bold(`${M.warn} `, "warn"), bold(l), ...(i ? [] : [run(foldMark(open).text, "faint")])]);
			for (const item of items) {
				const p = problemOf(item);
				rows.push(...wrapTo(p.title, cols - 4).map((l, i): Line => [gap(2), i ? gap(2) : run(`${M.next} `, "warn"), run(l)]));
				if (p.fix && open) rows.push(...wrapTo(p.fix, cols - 4).map((l): Line => [gap(4), run(l, "sub")]));
			}
			if (open) rows.push([], ...text.split("\n").flatMap((l) => wrapTo(l, cols - 2)).map((l): Line => [gap(2), run(l, "faint")]));
			return rows;
		}));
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

/** Renderer of `todo_write` (style.ts): one quiet row, like the other tools' (tools.ts), instead of raw JSON. */
export const todoRow = {
	renderShell: "self" as const,
	renderCall: (args: { todos?: BoardRow[] }, _theme: Theme, context?: { expanded?: boolean }) =>
		drawn((width) => {
			const rows = planRows(args.todos ?? [], true, Date.now());
			const done = rows.filter((r) => r.state === "done").length;
			const now = rows.find((r) => r.state === "now");
			const all = rows.length > 0 && done === rows.length;
			const head = callRow({ verb: "Plan", target: all ? "every step done" : (now?.text ?? ""), state: "done", note: [{ text: `${done} of ${rows.length}`, ink: "faint" }] }, width);
			return context?.expanded ? [head, ...under(rows.map((r) => `${r.state === "done" ? "✓" : r.state === "now" ? "●" : "○"} ${r.text}`), width, "sub")] : [head];
		}),
	renderResult: () => drawn(() => []),
};
