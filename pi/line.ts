// The statusline on Pi as the owner arranged it (line-config.ts): what each item says, and the rows they are laid out in.
// Pure: facts and a width in, rows out. No row is ever wider than asked, whatever the config says.
import { stripDeep } from "./strip-escapes.ts";
import { MAX_ROWS, type Custom, type Item, type LineConfig, type LineRow, type Motion, type Zone } from "./line-config.ts";
import { type Button, button, type Row, row, type Segment, space } from "./kit.ts";
import { can, mix, type Tone, tokens } from "./look.ts";
import { SPIN } from "../plugins/atlas/mod/ui/marks.ts";
import { textWidth } from "../plugins/atlas/mod/ui/width.ts";
import { loadTone, type Meter } from "./side.ts";
import type { Spend } from "./spend.ts";

type Measure = (text: string) => number;
type Act = (() => void) | undefined;
export interface Pressable {
	label: string;
	state: "idle" | "ready" | "busy" | "undo";
	act: () => void;
}
export interface LineFacts {
	now: number;
	/** The agent is working. */
	busy: boolean;
	usage: { meters: Meter[]; spent: string; tokens: string; spend: Spend };
	model: string;
	provider: string;
	effort: string;
	project: string;
	branch: string;
	openMs: number;
	runMs: number;
	tools: number;
	phase: string;
	tasks: string;
	notes: string[];
	alert: string;
	/** Changed files and the distance to the remote; undefined when git could not say. */
	changed?: number;
	ahead?: number;
	behind?: number;
	commit: string;
	host: string;
	session: string;
	runtime: string;
	/** Tokens a second of the last answer. */
	speed: number;
	optimize?: Pressable;
	original?: Pressable;
	toggle?: { act: () => void; open: boolean };
	/** The first line of each of the owner's own outputs. */
	outputs: ReadonlyMap<string, string>;
	run(command: string): Act;
	/** Presses one of the owner's own buttons. */
	press(own: Custom): void;
}

/** Made-up figures, for a preview without a session and for tests. */
export const sampleFacts = (over: Partial<LineFacts> = {}): LineFacts => ({
	now: Date.now(),
	busy: false,
	usage: {
		meters: [{ label: "Context", percent: 38, detail: "76.0k of 200k" }, { label: "5-hour limit", percent: 42, detail: "resets in 2h10m", by: "anthropic" }, { label: "7-day limit", percent: 78, detail: "resets in 3d4h", by: "anthropic" }],
		spent: "$1.20",
		tokens: "304.0k tokens",
		spend: {
			rows: [
				{ provider: "anthropic", model: "claude-opus", plan: false, unknown: false, cost: 1.08, tokens: 262_000, label: "$1.08" },
				{ provider: "openrouter", model: "glm-5", plan: false, unknown: false, cost: 0.12, tokens: 42_000, label: "$0.12" },
			],
			tokens: 304_000, cost: 1.2, label: "$1.20", active: "billed", cachePct: 72,
		},
	},
	model: "Opus", provider: "anthropic", effort: "high", project: "my-project", branch: "main", openMs: 2_520_000, runMs: 0, tools: 0, phase: "implement", tasks: "3/8 tasks",
	notes: [], alert: "", changed: 4, ahead: 2, behind: 0, commit: "Fix the refund rounding", host: "studio", session: "", runtime: "Bun", speed: 64,
	outputs: new Map(), run: () => () => {}, press: () => {},
	...over,
});

// ---------- words ----------
export const fmtTokens = (t: number) => (t >= 1e6 ? `${(Math.floor(t / 1e5) / 10).toFixed(1)}M` : t >= 1e3 ? `${(Math.floor(t / 100) / 10).toFixed(1)}k` : `${Math.round(t)}`);
export function span(seconds: number) {
	if (seconds >= 86400) return `${Math.floor(seconds / 86400)}d${Math.floor((seconds % 86400) / 3600)}h`;
	const m = Math.floor(seconds / 60);
	return m >= 60 ? `${Math.floor(m / 60)}h${m % 60}m` : `${m}m`;
}
const clock = (ms: number) => `${Math.floor(ms / 60_000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;
const many = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
const oneLine = (text: string) => text.replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, "").replace(/[\x00-\x1f\x7f]+/g, " ").replace(/ +/g, " ").trim();

// one for all: making a Segmenter is slow
const clusters = new Intl.Segmenter(undefined, { granularity: "grapheme" });
const split = (text: string) => [...clusters.segment(text)].map((s) => s.segment);
export function cut(text: string, cells: number, width: Measure): string {
	if (width(text) <= cells) return text;
	if (cells < 1) return "";
	let out = "";
	for (const c of split(text)) {
		if (width(`${out}${c}…`) > cells) break;
		out += c;
	}
	return `${out.trimEnd()}…`;
}

// ---------- the items ----------
/** What an item says now. `short` is its words when room is scarce. */
interface Said {
	text: string;
	short?: string;
	/** May be cut to this many cells; absent means whole or not at all. */
	min?: number;
	ink?: string;
	act?: Act;
	/** Something to act on: it keeps its color and gives way late. */
	urgent?: boolean;
	/** The share a bar shows, 0 to 100. */
	share?: number;
	bar?: boolean;
}
interface Def {
	name: string;
	about: string;
	group: "Buttons" | "Place" | "Usage" | "Model" | "Work" | "Yours";
	/** [Nerd Font, any font]. ASCII terminals get the second when it is ASCII, else none. */
	icon: readonly [string, string];
	/** The figures it shows, so that a `spare` item can stand back. */
	says?: string[];
	button?: Button;
	say?(f: LineFacts): Said | undefined;
	/** More than one line, or more than one icon: from the widest to the narrowest. */
	block?(f: LineFacts, look: { terse: boolean; heat: boolean; sign(name: keyof typeof SIGNS): string; bar(share: number, cells: number, tone: string): Segment[]; cells: number; width: Measure }): Segment[][][];
}
const SIGNS = {
	context: ["\uf1c0", "◔"],
	five: ["\uf252", "◷"],
	seven: ["\uf073", "▦"],
	cost: ["\uf155", "◈"],
	provider: ["\uf1b2", "◇"],
} as const;

/** Each meter: its label, its short one, its icon. */
const METERS = [["Context", "ctx", "context"], ["5-hour limit", "5h", "five"], ["7-day limit", "7d", "seven"]] as const;
/** The emoji set: by item, and by icon of the two tables. What has none keeps its plain sign. */
const EMOJI: Readonly<Record<string, string>> = {
	context: "📚", five: "⏳", seven: "📅", provider: "🔌", cost: "💰", limit5h: "⏳", limit7d: "📅", tokens: "🔢", cache: "⚡",
	project: "📁", where: "📁", branch: "🌿", changes: "📝", sync: "🔄", commit: "📌", host: "💻", session: "🔖", runtime: "🧩",
	model: "👾", effort: "🧠", speed: "🚀", phase: "🎯", tasks: "✅", run: "🏃", tools: "🔧", open: "⏱", clock: "🕒", notes: "📣", alert: "🚨",
	optimize: "✨", original: "⏪", commands: "⌘", home: "🏠", panel: "📋", settings: "⚙", compact: "📦", new: "➕", sessions: "📂", tree: "🌳", copy: "📄", agents: "🤖", proof: "🔍", moves: "📨",
};

const command = (name: string, about: string, icon: readonly [string, string], run: string, kind: Button = "ghost"): Def => ({ name, about, group: "Buttons", icon, button: kind, say: (f) => { const act = f.run(run); return act && { text: name, act }; } });
const limit = (label: string, short: string, icon: readonly [string, string]): Def => ({
	name: label,
	about: `How much of the ${label.replace(" limit", "")} plan window is used`,
	group: "Usage",
	icon,
	says: [label],
	say(f) {
		const m = f.usage.meters.find((x) => x.label === label);
		if (!m) return undefined;
		const p = Math.round(m.percent);
		return { text: `${label} ${p}%`, short: `${short} ${p}%`, ink: p >= 75 ? loadTone(m.percent) : "faint", urgent: p >= 75, share: m.percent, act: f.run("session") };
	},
});

export const ITEMS: Readonly<Record<string, Def>> = {
	optimize: { name: "Optimize", about: "Rewrites what is in the prompt box, with an undo", group: "Buttons", icon: ["\u{f0674}", "✦"], button: "plain", say: (f) => f.optimize && { text: f.optimize.label, act: f.optimize.act } },
	original: { name: "First words", about: "Brings back what you typed before Optimize", group: "Buttons", icon: ["\uf1da", ""], button: "ghost", say: (f) => f.original && { text: f.original.label, act: f.original.act } },
	commands: command("Commands", "Opens the command deck", ["\uf120", ""], "deck"),
	home: command("Home", "Opens the home screen", ["\uf015", ""], "home"),
	panel: { name: "Panel", about: "Opens or closes the side panel", group: "Buttons", icon: ["\uebf3", ""], button: "ghost", say: (f) => f.toggle && { text: f.toggle.open ? "Hide panel" : "Panel", act: f.toggle.act } },
	alert: { name: "Header warning", about: "Shows only when a reply has a missing or wrong Atlas header", group: "Buttons", icon: ["\uf071", ""], button: "warn", say: (f) => (f.alert ? { text: f.alert, act: f.run("atlas"), urgent: true, min: 12 } : undefined) },
	settings: command("Settings", "Opens these settings", ["\uf013", ""], "atlas-settings"),
	compact: command("Compact", "Turns older messages into a summary, after asking", ["\uf066", ""], "compact"),
	new: command("New", "Starts a new session", ["\uf067", "+"], "new"),
	sessions: command("Sessions", "Opens an earlier session", ["\uf1da", ""], "resume"),
	tree: command("Tree", "Goes back to an earlier point of this session", ["\uf0e8", ""], "tree"),
	copy: command("Copy", "Copies the last answer", ["\uf0c5", ""], "copy"),
	agents: command("Agents", "Opens the agents and background jobs", ["\uf544", ""], "atlas-agents"),
	proof: command("Proof", "Opens the changed files and the last checks", ["\uf058", ""], "proof"),
	moves: command("Moves", "Opens the requests you often send", ["\uf1d8", ""], "moves"),

	where: { name: "Project and branch", about: "Both as one item", group: "Place", icon: ["\uf07b", ""], says: ["where"], say: (f) => (f.project ? { text: cut([f.project, f.branch].filter(Boolean).join("  "), 36, textWidth), min: 8, ink: "sub", act: f.run("home") } : undefined) },
	project: { name: "Project", about: "The folder this session works in", group: "Place", icon: ["\uf07b", ""], says: ["where"], say: (f) => (f.project ? { text: cut(f.project, 24, textWidth), min: 8, ink: "text", act: f.run("home") } : undefined) },
	branch: { name: "Branch", about: "The Git branch", group: "Place", icon: ["\uf418", ""], say: (f) => (f.branch ? { text: cut(f.branch, 24, textWidth), min: 4, ink: "sub", act: f.run("home") } : undefined) },
	changes: { name: "Changed files", about: "Files with uncommitted changes", group: "Place", icon: ["\uf044", "±"], say: (f) => (f.changed ? { text: `${f.changed} changed`, short: `${f.changed}`, ink: "warn", act: f.run("proof") } : undefined) },
	sync: { name: "Ahead and behind", about: "Commits the remote does not have, and the other way round", group: "Place", icon: ["\uf0ec", ""], say: (f) => (f.ahead || f.behind ? { text: [f.ahead && `↑${f.ahead}`, f.behind && `↓${f.behind}`].filter(Boolean).join(" "), ink: "info" } : undefined) },
	commit: { name: "Last commit", about: "The first line of the newest commit", group: "Place", icon: ["\uf417", ""], say: (f) => (f.commit ? { text: cut(f.commit, 40, textWidth), min: 10, ink: "faint" } : undefined) },
	host: { name: "Computer", about: "The name of this computer", group: "Place", icon: ["\uf109", "@"], say: (f) => (f.host ? { text: f.host, min: 6, ink: "faint" } : undefined) },
	session: { name: "Session name", about: "The name you gave the session", group: "Place", icon: ["\uf02b", "#"], say: (f) => (f.session ? { text: cut(f.session, 30, textWidth), min: 6, ink: "sub", act: f.run("session") } : undefined) },
	runtime: { name: "Language", about: "What the project is written in, from its files", group: "Place", icon: ["\uf121", ""], say: (f) => (f.runtime ? { text: f.runtime, ink: "faint" } : undefined) },

	context: {
		name: "Context",
		about: "How full the model's context is",
		group: "Usage",
		icon: SIGNS.context,
		says: ["Context"],
		say(f) {
			const m = f.usage.meters.find((x) => x.label === "Context");
			if (!m) return undefined;
			const p = Math.round(m.percent);
			return { text: `${p}% context`, short: `${p}%`, ink: p >= 75 ? loadTone(m.percent) : "sub", urgent: p >= 75, share: m.percent, bar: true, act: f.run("compact") };
		},
	},
	limit5h: limit("5-hour limit", "5h", SIGNS.five),
	limit7d: limit("7-day limit", "7d", SIGNS.seven),
	cost: { name: "Cost", about: "What was billed. A plan says plan, and what is not known says unknown", group: "Usage", icon: SIGNS.cost, says: ["cost"], say: (f) => (f.usage.spent ? { text: /plan|unknown/.test(f.usage.spent) ? f.usage.spent : `${f.usage.spent} spent`, short: f.usage.spent, ink: "sub", act: f.run("session") } : undefined) },
	tokens: { name: "Tokens", about: "All tokens of the session", group: "Usage", icon: ["\uf080", "Σ"], says: ["tokens"], say: (f) => (f.usage.tokens ? { text: f.usage.tokens, short: f.usage.tokens.replace(/ tokens$/, ""), ink: "sub", act: f.run("session") } : undefined) },
	cache: { name: "Cache", about: "The share of the input that came from the cache", group: "Usage", icon: ["\uf0e7", ""], say: (f) => (f.usage.spend.cachePct ? { text: `${f.usage.spend.cachePct}% from cache`, short: `${f.usage.spend.cachePct}%`, ink: "faint", act: f.run("session") } : undefined) },
	meters: {
		name: "Meters",
		about: "Context and limits under each other, with what they are a share of",
		group: "Usage",
		icon: SIGNS.context,
		says: ["Context", "5-hour limit", "7-day limit"],
		block(f, { sign, bar, cells, width, terse, heat }) {
			// a figure that is not there yet keeps its line, so the grid does not jump
			const meters = METERS.map(([label, short, icon]) => ({ label, short, icon, m: f.usage.meters.find((x) => x.label === label) }));
			const detailOf = (m: Meter) => (terse ? [m.detail.replace("resets in ", "").replace(" of ", " / "), m.by].filter(Boolean).join(" ") : m.detail);
			const form = (n: number, detail: boolean) =>
				meters.map(({ label, short, icon, m }): Segment[] => {
					const tone = m ? loadTone(m.percent) : "faint";
					const act = f.run(label === "Context" ? "compact" : "session");
					const loud = !!m && (heat || m.percent >= 75);
					return [
						{ text: sign(icon), ink: loud ? tone : m ? "accent" : "faint", act },
						{ text: terse ? pad(short, 3, width) : pad(label, 12, width), ink: "sub", act },
						{ text: pad(m ? `${Math.round(m.percent)}%` : "--%", terse ? 5 : 6, width, "right"), ink: loud ? tone : m ? "text" : "faint", act },
						{ ...space(), act },
						...bar(m?.percent ?? 0, n, tone).map((s) => ({ ...s, act })),
						...(detail ? [{ text: `  ${pad(m ? detailOf(m) : "", 17, width)}`, ink: "faint", act }] : []),
					];
				});
			return [form(cells, true), form(cells, false), form(Math.min(cells, 6), false)];
		},
	},
	spend: {
		name: "Spend table",
		about: "Cost and tokens of the session and of each provider",
		group: "Usage",
		icon: SIGNS.cost,
		says: ["cost", "tokens"],
		block(f, { sign, width, terse }) {
			const { spend } = f.usage;
			const act = f.run("session");
			const used = spend.rows.filter((r) => r.tokens);
			const rows = used.length || !f.provider ? used : [{ provider: f.provider, label: spend.label, tokens: 0, model: "" }];
			const table = [
				{ name: terse ? "session" : "Session", cost: spend.label, tokens: fmtTokens(spend.tokens), extra: spend.cachePct ? (terse ? `cache ${spend.cachePct}%` : `${spend.cachePct}% from cache`) : "" },
				...rows.map((r) => ({ name: oneLine(r.provider), cost: r.label, tokens: fmtTokens(r.tokens), extra: oneLine(r.model).split("/").pop()!.replace(/-\d{8}$/, "") })),
			];
			const shown = table.length > SPEND_ROWS ? table.slice(0, SPEND_ROWS - 1) : table;
			const widest = (values: string[], most: number) => Math.min(most, Math.max(0, ...values.map(width)));
			const [nameW, costW, tokensW] = [widest(shown.map((r) => r.name), 16), widest(shown.map((r) => r.cost), 18), widest(shown.map((r) => r.tokens), 7)];
			const form = (extra: boolean) => [
				...shown.map((r, i): Segment[] => [
					{ text: sign(i ? "provider" : "cost"), ink: i ? "faint" : "ok", act },
					{ text: pad(r.name, nameW, width), ink: i ? "sub" : "text", act },
					{ text: costW ? `  ${pad(r.cost, costW, width, "right")}` : "", ink: i ? "sub" : "text", act },
					{ text: `  ${pad(r.tokens, tokensW, width, "right")} ${terse ? "tok" : "tokens"}`, ink: "sub", act },
					...(extra && r.extra ? [{ text: `  ${cut(r.extra, 24, width)}`, ink: "faint", act }] : []),
				]),
				...(shown.length < table.length ? [[{ text: `${table.length - shown.length} more providers`, ink: "faint", act }]] : []),
			];
			return [form(true), form(false)];
		},
	},

	model: { name: "Model", about: "The model in use; a click picks another", group: "Model", icon: ["\uf2db", "◆"], say: (f) => ({ text: cut(f.model, 28, textWidth), min: 6, ink: "sub", act: f.run("model") }) },
	provider: { name: "Provider", about: "Who serves the model", group: "Model", icon: SIGNS.provider, say: (f) => (f.provider ? { text: f.provider, min: 4, ink: "faint", act: f.run("model") } : undefined) },
	effort: { name: "Effort", about: "How hard the model thinks; a click changes it", group: "Model", icon: ["\uf0e4", ""], say: (f) => (f.effort ? { text: `${f.effort} effort`, short: f.effort, ink: "faint", act: f.run("thinking") } : undefined) },
	speed: { name: "Speed", about: "Tokens a second in the last answer", group: "Model", icon: ["\uf135", ""], say: (f) => (f.speed ? { text: `${f.speed} tokens/s`, short: `${f.speed}/s`, ink: "faint" } : undefined) },

	phase: { name: "Phase", about: "The Atlas phase this session is in", group: "Work", icon: ["\uf140", "●"], say: (f) => (f.phase ? { text: f.phase, ink: "accent", act: f.run("atlas") } : undefined) },
	tasks: { name: "Tasks", about: "Finished tasks out of all", group: "Work", icon: ["\uf0ae", ""], say: (f) => (f.tasks ? { text: f.tasks, ink: "sub", act: f.run("atlas") } : undefined) },
	run: { name: "Working time", about: "How long the current run has taken", group: "Work", icon: ["\uf04b", "▸"], say: (f) => (f.runMs ? { text: `working ${clock(f.runMs)}`, short: clock(f.runMs), ink: "accent" } : undefined) },
	tools: { name: "Tool calls", about: "Tool calls of the current run", group: "Work", icon: ["\uf0ad", ""], say: (f) => (f.tools ? { text: many(f.tools, "tool call"), short: `${f.tools}`, ink: "faint" } : undefined) },
	open: { name: "Session time", about: "How long this session has been open", group: "Work", icon: ["\uf017", "◷"], say: (f) => ({ text: `open ${span(f.openMs / 1000)}`, short: span(f.openMs / 1000), ink: "faint" }) },
	clock: { name: "Clock", about: "The time now", group: "Work", icon: ["\uf017", "◷"], say: (f) => ({ text: new Date(f.now).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), ink: "faint" }) },
	notes: { name: "Notes", about: "What other extensions report, and checks still open", group: "Work", icon: ["\uf0a1", ""], says: ["notes"], say: (f) => (f.notes.length ? { text: f.notes.join("  "), min: 8, ink: "faint" } : undefined) },
};
/** The session and three providers. */
const SPEND_ROWS = 4;

/** The value of each {name} an own text may hold. */
export const FIELDS = ["project", "branch", "model", "provider", "effort", "context", "cost", "tokens", "phase", "tasks", "time", "open", "session", "host"] as const;
export function filled(text: string, f: LineFacts): string {
	const context = f.usage.meters.find((m) => m.label === "Context");
	const values: Record<(typeof FIELDS)[number], string> = { project: f.project, branch: f.branch, model: f.model, provider: f.provider, effort: f.effort, context: context ? `${Math.round(context.percent)}%` : "", cost: f.usage.spent, tokens: f.usage.tokens, phase: f.phase, tasks: f.tasks, time: ITEMS.clock!.say!(f)!.text, open: span(f.openMs / 1000), session: f.session, host: f.host };
	return oneLine(text.replace(/\{(\w+)\}/g, (all, name) => values[name as keyof typeof values] ?? all));
}
export function defOf(id: string, custom: readonly Custom[]): Def | undefined {
	if (Object.hasOwn(ITEMS, id)) return ITEMS[id];
	const own = custom.find((c) => c.id === id);
	if (!own) return undefined;
	const icon = [own.icon ?? "", own.icon ?? ""] as const;
	const about = own.kind === "text" ? "Your own words" : own.kind === "output" ? `The first line of: ${own.run}` : own.kind === "prompt" ? `Sends: ${own.run}` : `Runs: ${own.run}`;
	const base = { name: own.label, about: oneLine(about), group: "Yours" as const, icon };
	if (own.kind === "text") return { ...base, say: (f) => { const text = filled(own.label, f); return text ? { text, min: 4, ink: "sub" } : undefined; } };
	if (own.kind === "output") return { ...base, say: (f) => { const text = oneLine(f.outputs.get(own.id) ?? ""); return text ? { text, min: 4, ink: "sub" } : undefined; } };
	return { ...base, button: "ghost", say: (f) => ({ text: own.label, act: () => f.press(own) }) };
}

// ---------- drawing ----------
const BARS = { line: ["━", "━"], lower: ["▅", "▁"], block: ["█", "░"], slant: ["▰", "▱"], dots: ["●", "○"], squares: ["■", "□"], thin: ["─", "╌"] } as const;
const hexOf = (color: string) => (color.startsWith("#") ? color : tokens()[color as Tone]);

export function barOf(percent: number, cells: number, tone: string, config: Pick<LineConfig, "bar" | "heat">): Segment[] {
	const on = percent <= 0 ? 0 : Math.max(1, Math.min(cells, Math.round((percent / 100) * cells)));
	const { color, ascii } = can();
	const [full, empty] = ascii ? ["=", "-"] : BARS[config.bar];
	const off = !color && full === empty ? "─" : empty; // without color the weight tells the two apart
	const t = tokens();
	const heat = (at: number) => (at < 0.6 ? mix(t.ok, t.warn, at / 0.6) : mix(t.warn, t.bad, (at - 0.6) / 0.4));
	const filledPart = config.heat && color ? Array.from({ length: on }, (_, i) => ({ text: full, ink: heat(i / Math.max(1, cells - 1)) })) : [{ text: full.repeat(on), ink: tone }];
	return [...filledPart, { text: off.repeat(cells - on), ink: "line" }];
}
function pad(text: string, cells: number, width: Measure, side: Zone = "left"): string {
	const shown = cut(text, cells, width);
	const left = side === "left" ? 0 : side === "right" ? cells - width(shown) : Math.floor((cells - width(shown)) / 2);
	return " ".repeat(left) + shown + " ".repeat(Math.max(0, cells - width(shown) - left));
}
const PRIVATE = /[\ue000-\uf8ff\u{f0000}-\u{ffffd}]/u;
/** The icon with the room after it, or nothing where the terminal cannot draw it. */
export function signOf(icon: readonly [string, string], own?: string, emoji?: string): string {
	if (own === "none") return "";
	const { glyphs, ascii } = can();
	const drawable = (sign: string) => !!sign && (!ascii || /^[\x21-\x7e]+$/.test(sign)) && (glyphs || !PRIVATE.test(sign));
	const sign = [own ?? "", emoji ?? "", glyphs ? icon[0] : "", icon[1]].find(drawable);
	// a terminal draws a Nerd Font icon two cells wide when the next cell is blank
	return sign ? `${sign}${PRIVATE.test(sign) || textWidth(sign) > 1 ? "  " : " "}` : "";
}

const RATE = { slow: 0.5, normal: 1, fast: 2 } as const;
const hue = (h: number, dark: boolean) => {
	const [s, l] = dark ? [0.75, 0.72] : [0.75, 0.36];
	const channel = (n: number) => {
		const k = (n + h * 12) % 12;
		return Math.round(255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, "0");
	};
	return `#${channel(0)}${channel(8)}${channel(4)}`;
};
/** The segments as they are at `at` ms. Only colors move, so nothing around them does. */
export function moved(segments: Segment[], motion: Motion, at: number, speed: LineConfig["speed"] = "normal"): Segment[] {
	const t = tokens();
	const time = (at / 1000) * RATE[speed];
	const ink = (s: Segment) => hexOf(s.ink ?? "text");
	const wave = 0.5 - 0.5 * Math.cos(time * Math.PI);
	if (motion === "pulse") return segments.map((s) => (s.text.trim() ? { ...s, ink: mix(ink(s), t.bg, wave * 0.5) } : s));
	if (motion === "blink") return segments.map((s) => (s.text.trim() && time % 2 >= 1 ? { ...s, ink: "faint" } : s));
	if (motion !== "shimmer" && motion !== "rainbow") return segments;
	const total = segments.reduce((sum, s) => sum + s.text.length, 0);
	const head = (time * 14) % (total + 12);
	let i = 0;
	return segments.flatMap((s) => {
		const color = (n: number) => {
			if (motion === "rainbow") return hue((((n / 24 - time / 4) % 1) + 1) % 1, t.dark);
			const base = ink(s);
			return mix(base, base === t.text ? t.accent : t.text, Math.max(0, 1 - Math.abs(n - head) / 4));
		};
		if (s.button) {
			const one = motion === "rainbow" ? color(0) : mix(ink(s), t.accent, wave);
			i += s.text.length;
			return [{ ...s, ink: one }];
		}
		return split(s.text).map((c) => ({ ...s, text: c, ink: color(i++) }));
	});
}

interface Cell {
	item: Item;
	/** From the widest to the narrowest; each is a list of lines. */
	forms: Segment[][][];
	form: number;
	/** Cut to this many cells, when it had to be. */
	room?: number;
	min?: number;
	rank: number;
	/** A quiet button has a blank cell on both sides already. */
	airy: boolean;
	says: string[];
}

function cellOf(item: Item, config: LineConfig, f: LineFacts, width: Measure): Cell | undefined {
	const def = defOf(item.id, config.custom);
	if (!def || item.hide) return undefined;
	const active = config.motion && can().motion && !!item.motion && item.motion !== "none" && (!!item.always || f.busy);
	const spin = active && item.motion === "spin" ? `${SPIN[Math.floor((f.now / 100) * RATE[config.speed]) % SPIN.length]} ` : "";
	const cell = { item, form: 0, says: def.says ?? [], airy: false, rank: item.leave };
	const animate = (forms: Segment[][][]) => (active && item.motion !== "spin" ? forms.map((lines) => lines.map((l) => moved(l, item.motion!, f.now, config.speed))) : forms);

	const emoji = (name: string) => (config.icons === "emoji" ? EMOJI[name] : undefined);
	if (def.block) {
		const sign = (name: keyof typeof SIGNS) => (item.icon === "none" ? "" : signOf(SIGNS[name], item.icon, emoji(name)));
		const forms = def.block(f, { terse: !!item.terse, heat: config.heat, sign, bar: (share, cells, tone) => barOf(share, cells, tone, config), cells: config.cells, width }).filter((lines) => lines.length);
		if (!forms.length) return undefined;
		if (item.ink) for (const lines of forms) for (const l of lines) for (const s of l) if (s.ink === "text" || s.ink === "sub") s.ink = item.ink;
		return { ...cell, forms: animate(forms) };
	}

	const said = def.say!(f);
	if (!said?.text) return undefined;
	const sign = spin || signOf(def.icon, item.icon, emoji(item.id));
	const { act } = said;
	const kind = item.look === "text" || item.look === "chip" ? undefined : (def.button ?? (item.look === "button" ? "plain" : undefined));
	let ink = said.urgent ? said.ink : (item.ink ?? said.ink);
	if (item.id === "optimize" && f.optimize && f.optimize.state !== "idle") ink = tokens()[f.optimize.state === "undo" ? "warn" : "accent"];
	const texts = [...new Set(item.terse && said.short ? [said.short] : [said.text, ...(said.short ? [said.short] : [])])];
	const min = said.min === undefined ? undefined : said.min + width(sign);
	const rank = said.urgent ? Math.min(item.leave, 2) : item.leave;

	if (kind) {
		const busy = item.id === "optimize" && f.optimize?.state === "busy" ? `${can().motion ? SPIN[Math.floor(f.now / 100) % SPIN.length] : "●"} ` : "";
		// a filled button takes its color as a hex, a quiet one as an ink
		const tint = item.ink && kind !== "ghost" ? hexOf(item.ink) : item.fill ? hexOf(item.fill) : ink;
		const look = item.fill && kind === "ghost" ? "plain" : kind;
		const make = (text: string): Segment[][] => [[{ ...button(text, look, act), ...(tint ? { ink: tint } : {}), ...(item.bold ? { bold: true } : {}) }]];
		const forms = texts.map((text) => make(`${busy || sign}${text}`));
		if (sign && can().glyphs && item.narrow === "shorten") forms.push(make(sign.trim()));
		return { ...cell, rank, airy: look === "ghost", min: min === undefined ? undefined : min + 2, forms: animate(forms) };
	}

	const withBar = said.share !== undefined && (item.bar ?? said.bar ?? false);
	const words = (text: string): Segment[] => [{ text: `${sign}${text}`, ink, act, ...(item.bold ? { bold: true } : {}) }];
	const tone = said.share === undefined ? "accent" : said.urgent || !item.ink ? loadTone(said.share) : item.ink;
	const barred = (text: string): Segment[] => [{ text: sign, ink, act }, ...barOf(said.share!, Math.max(4, Math.round(config.cells / 2)), tone, config).map((s) => ({ ...s, act })), { text: ` ${text}`, ink, act }];
	const lines = [...(withBar ? [barred(texts[0]!)] : []), ...texts.map(words)];
	const chip = item.look === "chip" || (item.fill && item.look !== "text");
	const dressed = (segments: Segment[]): Segment[] => {
		if (!chip) return segments;
		const fill = item.fill ?? "s2";
		const round = can().glyphs && can().color;
		const inside = segments.map((s) => ({ ...s, fill, listed: !item.fill }));
		return round ? [{ text: "\ue0b6", ink: fill, act }, ...inside, { text: "\ue0b4", ink: fill, act }] : [{ text: can().color ? " " : "[", fill, act }, ...inside, { text: can().color ? " " : "]", fill, act }];
	};
	return { ...cell, rank, min: min === undefined ? undefined : min + (chip ? 2 : 0), forms: animate(lines.map((l) => [dressed(l)])) };
}

// ---------- the layout ----------
const sum = (segments: readonly Segment[], width: Measure) => segments.reduce((n, s) => n + width(s.text), 0);
/** The first `cells` of them, the last one cut; a chip keeps its end. */
function cutTo(segments: Segment[], cells: number, width: Measure): Segment[] {
	if (sum(segments, width) <= cells) return segments;
	const end = segments.length > 2 && segments.at(-1)!.fill === undefined && segments.at(-1)!.text === "\ue0b4" ? segments.at(-1) : undefined;
	let left = cells - (end ? 1 : 0);
	const out: Segment[] = [];
	for (const s of end ? segments.slice(0, -1) : segments) {
		const w = width(s.text);
		if (w <= left) {
			out.push(s);
			left -= w;
			continue;
		}
		if (s.button) {
			if (left >= 4) out.push({ ...s, text: ` ${cut(s.text.slice(1, -1), left - 2, width)} ` });
		} else if (left >= 1) out.push({ ...s, text: cut(s.text, left, width) });
		break;
	}
	return end && out.length ? [...out, end] : out;
}
const linesOf = (cell: Cell, width: Measure): Segment[][] => {
	const lines = cell.forms[cell.form]!;
	const room = Math.min(cell.room ?? Infinity, cell.item.width ?? Infinity);
	return room === Infinity ? lines : lines.map((l) => cutTo(l, room, width));
};
const widthOf = (cell: Cell, width: Measure): number => Math.max(cell.item.width && cell.room === undefined ? cell.item.width : 0, ...linesOf(cell, width).map((l) => sum(l, width)));

interface Frame {
	gap: number;
	sep: string;
	left: number;
	right: number;
}
const between = (a: Cell, b: Cell, { gap, sep }: Frame, width: Measure): Segment[] => {
	const [x, y] = [a.airy ? 1 : 0, b.airy ? 1 : 0];
	if (!sep || a.item.zone !== b.item.zone) return [space(Math.max(a.item.zone === b.item.zone ? 0 : 1, gap - x - y))];
	return [space(Math.max(0, gap - x)), { text: sep, ink: "line" }, space(Math.max(0, gap - y))].filter((s) => width(s.text));
};
const need = (cells: readonly Cell[], frame: Frame, width: Measure): number =>
	!cells.length ? 0
	: frame.left - (cells[0]!.airy && frame.left ? 1 : 0)
		+ cells.reduce((n, c, i) => n + widthOf(c, width) + (i ? sum(between(cells[i - 1]!, c, frame, width), width) : 0), 0)
		+ (cells.at(-1)!.item.zone === "right" ? frame.right : 0);

/** Makes them fit: whoever gives way first does so until it is gone, then the next. Those who wrap come back as another row. */
function fit(all: readonly Cell[], total: number, frame: Frame, width: Measure): { cells: Cell[]; over: Cell[] } {
	let cells = [...all];
	const over: Cell[] = [];
	for (;;) {
		const excess = need(cells, frame, width) - total;
		if (excess <= 0 || !cells.length) break;
		const soft = cells.filter((c) => c.item.narrow !== "keep");
		const from = soft.length ? soft : cells;
		const cell = from.reduce((a, b) => (b.rank >= a.rank ? b : a));
		const alone = cells.length === 1;
		const now = widthOf(cell, width);
		const leave = () => (cells = cells.filter((c) => c !== cell));
		if (cell.item.narrow === "wrap" && !alone) {
			leave();
			over.push(cell);
			continue;
		}
		if (cell.item.narrow === "drop" && !alone) {
			leave();
			continue;
		}
		const next = cell.forms.findIndex((lines, i) => i > cell.form && Math.max(...lines.map((l) => sum(l, width))) < now);
		const least = alone ? 1 : cell.item.narrow === "keep" ? Math.min(cell.min ?? 6, 6) : cell.min;
		if (cell.item.width && cell.room === undefined && Math.max(...cell.forms[cell.form]!.map((l) => sum(l, width))) < now) cell.room = Math.max(least ?? 1, now - excess);
		else if (next > 0) {
			cell.form = next;
			cell.room = undefined;
			if (cell.item.width) cell.room = Math.min(cell.item.width, Math.max(1, now - 1));
		} else if (least !== undefined && now > least) {
			const room = Math.max(least, now - excess);
			// a button is cut no further than its shortest name
			if (room >= now) leave();
			else cell.room = room;
			if (cell.room !== undefined && widthOf(cell, width) >= now) leave();
		} else leave();
	}
	return { cells, over: all.filter((c) => over.includes(c)) };
}

function draw(cells: readonly Cell[], total: number, frame: Frame, width: Measure): Row[] {
	const lines = cells.map((c) => linesOf(c, width));
	const widths = cells.map((c) => widthOf(c, width));
	const zone = (z: Zone) => cells.flatMap((c, i) => (c.item.zone === z ? [i] : []));
	const inner = (list: number[]) => list.reduce((n, at, k) => n + widths[at]! + (k ? sum(between(cells[list[k - 1]!]!, cells[at]!, frame, width), width) : 0), 0);
	const [left, center, right] = [zone("left"), zone("center"), zone("right")];
	const firstAiry = cells[left[0] ?? center[0] ?? right[0]!]?.airy;
	const start = Math.max(0, frame.left - (firstAiry && frame.left ? 1 : 0));
	const leftEnd = start + inner(left);
	const rightStart = total - frame.right - inner(right);
	const roomy = (a: number[], b: number[]) => (a.length && b.length ? sum(between(cells[a.at(-1)!]!, cells[b[0]!]!, frame, width), width) : 0);
	const low = leftEnd + roomy(left, center);
	const high = (right.length ? rightStart : total) - inner(center) - roomy(center, right);
	const from: Record<Zone, number> = { left: start, center: Math.max(low, Math.min(high, Math.floor((total - inner(center)) / 2))), right: rightStart };

	return Array.from({ length: Math.max(0, ...lines.map((l) => l.length)) }, (_, y) => {
		const out: Segment[] = [];
		let x = 0;
		const put = (...segments: Segment[]) => {
			for (const s of segments) {
				if (!s.text) continue;
				out.push(s);
				x += width(s.text);
			}
		};
		for (const [z, list] of [["left", left], ["center", center], ["right", right]] as const) {
			let at = from[z];
			for (const [k, i] of list.entries()) {
				if (k) {
					const gap = between(cells[list[k - 1]!]!, cells[i]!, frame, width);
					const tall = lines[i]!.length > 1 || lines[list[k - 1]!]!.length > 1;
					if (!y || tall) {
						put(space(Math.max(0, at - x)));
						put(...gap);
					}
					at += sum(gap, width);
				}
				const line = lines[i]![y];
				if (line) {
					const spare = widths[i]! - sum(line, width);
					const side = cells[i]!.item.text;
					put(space(Math.max(0, at - x + (cells[i]!.item.width ? (side === "right" ? spare : side === "center" ? Math.floor(spare / 2) : 0) : 0))), ...line);
				}
				at += widths[i]!;
			}
		}
		if (right.length && out.length) put(space(Math.max(0, total - x)));
		return row(out, total, width);
	});
}

export interface Drawn {
	rows: Row[];
	/** How many of them the first row of the layout took. */
	first: number;
	/** The ids on screen, whole. */
	shown: Set<string>;
	/** The figures on screen. */
	says: Set<string>;
	/** Something moves, so it must be drawn again soon. */
	moving: boolean;
}
export interface Room {
	/** The rows after the first are drawn too. */
	tall: boolean;
	/** The figures another part of the screen shows. */
	elsewhere?: Iterable<string>;
	/** No more lines than this. */
	most?: number;
	/** The settings screen: a click names the item instead of running it, and one item is marked. */
	pick?: (id: string) => void;
	mark?: string;
}
export function layout(config: LineConfig, f: LineFacts, total: number, width: Measure, room: Room): Drawn {
	f = stripDeep(f); // branch, commit and session names come from outside
	const [drawn, lost] = pass(config, f, total, width, room, new Set());
	// an item that stood back for one that then found no room comes back
	return lost.size ? pass(config, f, total, width, room, lost)[0] : drawn;
}
function pass(config: LineConfig, f: LineFacts, total: number, width: Measure, room: Room, absent: ReadonlySet<string>): [drawn: Drawn, lost: Set<string>] {
	const rows: readonly LineRow[] = room.tall ? config.rows : config.rows.slice(0, 1);
	const cellFor = (i: Item): Cell | undefined => {
		const cell = cellOf(i, config, f, width);
		if (!cell || !room.pick) return cell;
		const act = () => room.pick!(i.id);
		return { ...cell, forms: cell.forms.map((lines) => lines.map((l) => l.map((s) => ({ ...s, act, ...(room.mark === i.id ? (s.button ? { ink: tokens().accent } : { underline: true }) : {}) })))) };
	};
	const firm = rows.map((r) => r.items.filter((i) => !i.spare).flatMap((i) => cellFor(i) ?? []));
	const elsewhere = [...(room.elsewhere ?? [])];
	const shown = new Set<string>();
	const says = new Set<string>();
	const margin = total < 20 ? Math.min(1, config.margin) : config.margin;
	let moving = false;
	const blocks: Row[][] = [];
	// from the last row up: a row above says what one below had no room for
	for (let r = rows.length - 1; r >= 0; r--) {
		const said = new Set([...elsewhere, ...says, ...firm.slice(0, r + 1).flat().flatMap((c) => c.says.filter((x) => !absent.has(x)))]);
		const have = new Map(firm[r]!.map((c) => [c.item, c]));
		const all = rows[r]!.items.flatMap((i) => {
			if (!i.spare) return have.get(i) ?? [];
			const cell = cellFor(i);
			return cell && (!cell.says.length || cell.says.some((s) => !said.has(s))) ? [cell] : [];
		});
		const order = { left: 0, center: 1, right: 2 };
		let left = all.sort((a, b) => order[a.item.zone] - order[b.item.zone]);
		const frame: Frame = { gap: rows[r]!.gap, sep: can().ascii && /[^\x20-\x7e]/.test(rows[r]!.sep) && !["│", "›", "·"].includes(rows[r]!.sep) ? "|" : rows[r]!.sep, left: margin, right: margin ? 1 : 0 };
		const block: Row[] = [];
		while (left.length) {
			const { cells, over } = fit(left, total, frame, width);
			block.push(...draw(cells, total, frame, width));
			for (const c of cells) {
				if (c.room === undefined) shown.add(c.item.id);
				for (const s of c.says) says.add(s);
				if ((c.item.motion && c.item.motion !== "none" && config.motion && can().motion && (c.item.always || f.busy)) || (c.item.id === "optimize" && f.optimize?.state === "busy")) moving = true;
			}
			if (over.length >= left.length) break; // no room for even one
			left = over;
		}
		blocks.unshift(block);
	}
	const lost = new Set(firm.flat().flatMap((c) => c.says).filter((s) => !says.has(s)));
	return [{ first: blocks[0]?.length ?? 0, rows: blocks.flat().slice(0, room.most ?? MAX_ROWS * 4), shown, says, moving }, lost];
}
