// Atlas names at the prompt: "%" completes agents, unfinished runs, live teams and open findings.
// "%" because Pi takes "@" (files), "/" (commands), "#" (a default trigger) and "!" (shell); "$" is common in pasted
// shell text and "~" starts paths. A digit before it ("100%") is not a token start.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import type { AutocompleteItem, AutocompleteProvider } from "@earendil-works/pi-tui";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { loadAgents } from "./agents-defs.ts";
import { current } from "./live.ts";
import { findRuns } from "./runs.ts";

const TRIGGER = "%";
const TOKEN = /(?:^|[\s([{<`])%([^\s%]*)$/;
const MAX_PER_KIND = 20;
const CACHE_MS = 2000;
const PLUGINS = join(import.meta.dirname, "..", "plugins");

const list = (dir: string): string[] => {
	try {
		return readdirSync(dir);
	} catch {
		return [];
	}
};

const read = (path: string): string => {
	try {
		return readFileSync(path, "utf8");
	} catch {
		return "";
	}
};

const item = (value: string, description: string): AutocompleteItem => ({ value, label: value, description });

let agentItems: AutocompleteItem[] | undefined;
/** loadAgents() keeps no descriptions, so they are read from the same files' frontmatter; once per process. */
function agents(): AutocompleteItem[] {
	if (agentItems) return agentItems;
	const departments = join(PLUGINS, "armada", "skills", "armada", "departments");
	const dirs = [...["atlas", "armada", "programmer"].map((p) => join(PLUGINS, p, "agents")), ...list(departments).map((d) => join(departments, d, "agents"))];
	const described = new Map<string, string>();
	for (const dir of dirs) {
		for (const file of list(dir).filter((f) => f.endsWith(".md"))) {
			const head = read(join(dir, file)).split(/^---$/m)[1] ?? "";
			const field = (key: string) => {
				// the value, or the indented lines under a `>` or `|`
				const [, value = "", block = ""] = new RegExp(`^${key}:[ \\t]*(.*)((?:\\n[ \\t]+.*)*)`, "m").exec(head) ?? [];
				return (/^[>|][+-]?\s*$/.test(value) ? block.replace(/\s+/g, " ") : value).trim().replace(/^["']|["']$/g, "");
			};
			described.set(field("name") || file.slice(0, -3), field("description"));
		}
	}
	return (agentItems = [...loadAgents().keys()].map((name) => item(name, `agent: ${described.get(name) ?? ""}`)));
}

const runs = (cwd: string): AutocompleteItem[] =>
	findRuns(cwd)
		.filter((run) => !run.done)
		.map((run) => item(run.id, `run: ${run.agent}: ${run.goal}`));

// atlas_mux moves a reaped team's record to teams/archive, so a record directly in teams/ is a live one.
const teams = (root: string): AutocompleteItem[] =>
	list(join(root, ".atlas", ".run", "teams"))
		.filter((file) => file.endsWith(".json"))
		.map((file) => item(file.slice(0, -5), "team: live"));

type Row = { id?: unknown; status?: unknown; title?: unknown; claim?: unknown; verified_by?: unknown };

/** Durable records (.atlas/findings/*.md) overlaid with the run ledger; the last row per id wins. */
function findings(root: string): AutocompleteItem[] {
	const latest = new Map<string, Row>();
	const records = join(root, ".atlas", "findings");
	for (const file of list(records).filter((f) => f.endsWith(".md")).sort()) {
		const text = read(join(records, file));
		const id = /^- id: (.+)$/m.exec(text)?.[1]?.trim();
		if (id) latest.set(id, { status: /^- status: (.+)$/m.exec(text)?.[1]?.trim(), title: /^# .*?: (.*)$/m.exec(text)?.[1] });
	}
	try {
		const data = JSON.parse(read(join(root, ".atlas", ".run", "findings.json")));
		for (const row of (Array.isArray(data) ? data : data.findings) as Row[]) if (typeof row?.id === "string") latest.set(row.id, row);
	} catch {
		// no ledger, or one being written
	}
	// "verified" is a confirmed finding still to act on; the completion gate's own rows are proofs, not findings.
	return [...latest]
		.filter(([, row]) => row.status !== "rejected" && row.verified_by !== "completion-gate")
		.map(([id, row]) => item(id, `finding (${row.status}): ${row.title ?? row.claim ?? ""}`));
}

/** Prefix matches, then other matches in the name, then in the description. */
function filter(items: AutocompleteItem[], query: string): AutocompleteItem[] {
	const q = query.toLowerCase();
	const rank = (i: AutocompleteItem) => {
		const at = i.value.toLowerCase().indexOf(q);
		return at === 0 ? 0 : at > 0 ? 1 : i.description?.toLowerCase().includes(q) ? 2 : 3;
	};
	return items.filter((i) => rank(i) < 3).sort((a, b) => rank(a) - rank(b));
}

export function autocompleteProvider(wrapped: AutocompleteProvider, cwd: string): AutocompleteProvider {
	let cache: { at: number; kinds: AutocompleteItem[][] } | undefined;
	const project = () => {
		if (cache && Date.now() - cache.at < CACHE_MS) return cache.kinds;
		const root = current()?.root || process.env.ATLAS_PROJECT_ROOT || cwd;
		// One unreadable source must not hide the others.
		const kinds = [() => findings(root), () => runs(cwd), () => teams(root), agents].map((source) => {
			try {
				return source();
			} catch {
				return [];
			}
		});
		cache = { at: Date.now(), kinds };
		return kinds;
	};
	// Ours is the token when the cursor ends a "%" word.
	const ours = (lines: string[], line: number, col: number) => TOKEN.exec((lines[line] ?? "").slice(0, col))?.[1];

	return {
		triggerCharacters: [TRIGGER],
		async getSuggestions(lines, cursorLine, cursorCol, options) {
			const query = ours(lines, cursorLine, cursorCol);
			if (query !== undefined) {
				if (options.signal.aborted) return null;
				try {
					const items = project().flatMap((kind) => filter(kind, query).slice(0, MAX_PER_KIND));
					if (items.length) return { items, prefix: TRIGGER + query };
				} catch {
					// fall through to the wrapped provider
				}
			}
			return wrapped.getSuggestions(lines, cursorLine, cursorCol, options);
		},
		applyCompletion(lines, cursorLine, cursorCol, chosen, prefix) {
			if (!prefix.startsWith(TRIGGER)) return wrapped.applyCompletion(lines, cursorLine, cursorCol, chosen, prefix);
			const line = lines[cursorLine] ?? "";
			const head = `${line.slice(0, cursorCol - prefix.length)}${chosen.value} `;
			return { lines: lines.with(cursorLine, head + line.slice(cursorCol)), cursorLine, cursorCol: head.length };
		},
		shouldTriggerFileCompletion: (lines, cursorLine, cursorCol) => wrapped.shouldTriggerFileCompletion?.(lines, cursorLine, cursorCol) ?? true,
	};
}

export function registerAutocomplete(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_AUTOCOMPLETE")) return;
	pi.on("session_start", (_event, ctx) => {
		if (ctx.mode === "tui") ctx.ui.addAutocompleteProvider((current) => autocompleteProvider(current, ctx.cwd));
	});
}
