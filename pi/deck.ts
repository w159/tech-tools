// The command deck: every slash command in one floating overlay, grouped, searchable and counted. /deck or ctrl+alt+k.
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { framed, FRAME_ROWS } from "./frame.ts";
import { button, lit, paint, type Row, row, type Segment, space, submitLine } from "./kit.ts";
import { icon, lead } from "./look.ts";
import type { At } from "./pointer.ts";

const SHORTCUT = "ctrl+alt+k"; // no Pi default binds it (docs/keybindings.md)
const FREQUENT = 8;
const NAME_CELLS = 28;

export type DeckItem = { value: string; label: string; description?: string };
export type DeckSource = { items(): Promise<DeckItem[]> };
type CommandInfo = { name: string; description?: string; source: string; sourceInfo?: { path?: string; source?: string; scope?: string; baseDir?: string } };
export interface Command {
	name: string;
	desc: string;
	hint: string;
	/** Needs an argument, so it goes into the prompt instead of running. */
	required: boolean;
	group: string;
	from: string;
}
export type Sort = "used" | "az" | "source";
export const SORTS: Sort[] = ["used", "az", "source"];
const SORT_NAME: Record<Sort, string> = { used: "Most used", az: "A to Z", source: "By source" };

// ---------- usage and pins ----------
export interface Store {
	uses: Record<string, { count: number; last: number }>;
	pins: string[];
}
let storePath: string | undefined;
export const setStorePath = (path: string | undefined) => void (storePath = path);
const storeFile = () => storePath ?? join(process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent"), "atlas-deck.json");

export function readStore(): Store {
	try {
		const raw = JSON.parse(readFileSync(storeFile(), "utf8"));
		const uses: Store["uses"] = {};
		for (const [name, use] of Object.entries<any>(raw?.uses ?? {})) {
			if (Number.isFinite(use?.count)) uses[name] = { count: use.count, last: Number(use.last) || 0 };
		}
		return { uses, pins: Array.isArray(raw?.pins) ? raw.pins.filter((p: unknown) => typeof p === "string") : [] };
	} catch {
		return { uses: {}, pins: [] };
	}
}
function writeStore(store: Store) {
	try {
		const file = storeFile();
		mkdirSync(dirname(file), { recursive: true });
		const tmp = `${file}.${process.pid}.tmp`;
		writeFileSync(tmp, JSON.stringify(store));
		renameSync(tmp, file);
	} catch {
		// counts are a convenience; a read-only agent dir must not break the prompt
	}
}
const recent = new Map<string, number>();
/** Counts one use of a command. The deck and the prompt may both report the same run, so repeats within a second count once. */
export function noteUse(line: string, now = Date.now()) {
	const name = /^\/?([\w:.-]+)(?=\s|$)/.exec(line.trim())?.[1];
	if (!name) return;
	const key = `${storeFile()}\0${name}`;
	if (now - (recent.get(key) ?? -Infinity) < 1000) return;
	recent.set(key, now);
	const store = readStore();
	store.uses[name] = { count: (store.uses[name]?.count ?? 0) + 1, last: now };
	writeStore(store);
}
export function togglePin(name: string): Store {
	const store = readStore();
	store.pins = store.pins.includes(name) ? store.pins.filter((p) => p !== name) : [...store.pins, name];
	writeStore(store);
	return store;
}

// ---------- commands and groups ----------
const SESSION = new Set("new resume fork clone tree compact session name export import share copy quit changelog bug".split(" "));
// Their <argument> is a filter: bare, they open a picker.
const PICKERS = new Set(["model", "thinking", "login"]);

function packageName(info: NonNullable<CommandInfo["sourceInfo"]>): string {
	const source = (info.source ?? "").trim();
	const short = (text: string) => text.replace(/\.git$/, "").split("/").filter(Boolean).pop()?.replace(/^pi-/, "") ?? "";
	if (source.startsWith("npm:")) return short(source.slice(4).replace(/(?<=.)@[^@/]*$/, ""));
	if (/^(git:|https?:|ssh:|git@)/.test(source)) return short(source.replace(/(?<=[^/])@[^@/:]*$/, ""));
	const inModules = /node_modules\/(?:@[^/]+\/)?([^/]+)/.exec(info.path ?? "")?.[1];
	if (inModules) return inModules.replace(/^pi-/, "");
	if (!["", "auto", "local", "cli", "inline"].includes(source)) return short(source);
	return info.scope === "project" ? "Project" : "User";
}
const isBuiltin = (info?: CommandInfo) => !info || /(^| )builtin/.test(`${info.sourceInfo?.source ?? ""} ${info.sourceInfo?.path ?? ""}`);
/** "built-in", the package name, or what it is plus where its file lives. */
function originOf(name: string, info?: CommandInfo): string {
	if (!info || isBuiltin(info)) return "built-in";
	const skill = name.startsWith("skill:") || info.source === "skill";
	const pack = packageName(info.sourceInfo ?? {});
	if (!skill && pack !== "User" && pack !== "Project") return pack;
	const path = info.sourceInfo?.path ?? "";
	return `${skill ? "skill" : info.source} ${path.startsWith(`${homedir()}/`) ? `~${path.slice(homedir().length)}` : path}`.trim();
}
export function groupOf(name: string, info?: CommandInfo): string {
	if (name.startsWith("skill:") || info?.source === "skill") return "Skills";
	const where = `${info?.sourceInfo?.source ?? ""} ${info?.sourceInfo?.path ?? ""}`;
	if (!info || isBuiltin(info)) return SESSION.has(name) ? "Session" : "Model and settings";
	if (/^(atlas|armada|deck$)/.test(name) || /\/atlas\/|tech-tools/.test(where)) return "Atlas";
	if (/agent|review|fusion|workflow|delegate|audit|^bg\b/i.test(name)) return "Agents and review";
	return info.source === "prompt" && !info.sourceInfo?.source?.includes(":") ? "Prompts" : packageName(info.sourceInfo ?? {});
}
export function commandsOf(items: DeckItem[], infos: CommandInfo[]): Command[] {
	const byName = new Map(infos.map((i) => [i.name, i]));
	const found = new Map<string, Command>();
	for (const item of items) {
		const name = item.value.replace(/^\//, "").trim();
		if (!name || found.has(name)) continue;
		const info = byName.get(name);
		let desc = (item.description ?? info?.description ?? "").replace(/^\[[utp](:[^\]]*)?\]\s*/, "").replace(/\s+/g, " ").trim();
		let hint = "";
		const split = /^([<[].*?[>\]]) — (.*)$/.exec(desc) ?? /^([<[].*[>\]])$/.exec(desc);
		if (split) [hint, desc] = [split[1], split[2] ?? ""];
		// "/kill <id>" inside the description is the argument hint; a trailing usage leaves the description
		const usage = !hint && new RegExp(`(?:\\s*(?:[:(-]|\\bUsage:))*\\s*/${name.replaceAll(".", "\\.")}((?:\\s+(?:<[^<>]+>|\\[[^\\]]*\\]))+)`, "i").exec(desc);
		if (usage) {
			hint = usage[1].trim();
			if (/^[).]*$/.test(desc.slice(usage.index + usage[0].length))) desc = desc.slice(0, usage.index).trim();
		} else if (!hint) hint = (desc.match(/<[^<>]+>/g) ?? []).join(" ");
		const required = !PICKERS.has(name) && /<[^<>]+>/.test(`${hint} ${desc}`.replace(/\[[^\]]*\]/g, ""));
		found.set(name, { name, desc, hint, required, group: groupOf(name, info), from: originOf(name, info) });
	}
	return [...found.values()];
}

export function sortCommands(commands: Command[], sort: Sort, store: Store): Command[] {
	const count = (c: Command) => store.uses[c.name]?.count ?? 0;
	return [...commands].sort((a, b) => (sort === "used" ? count(b) - count(a) : sort === "source" ? a.from.localeCompare(b.from) : 0) || a.name.localeCompare(b.name));
}

export interface Match {
	command: Command;
	/** 4 name prefix, 3 name substring, 2 fuzzy name, 1 description or group. */
	tier: number;
	/** Matched positions in the name, and in the description. */
	name: number[];
	desc: number[];
}
const span = (from: number, length: number) => Array.from({ length }, (_, i) => from + i);
/** Where `q` begins a word in `text`: "kill" is not in "skill". */
function wordStart(text: string, q: string): number {
	let at = text.indexOf(q);
	while (at > 0 && /[\p{L}\p{N}]/u.test(text[at - 1])) at = text.indexOf(q, at + 1);
	return at;
}
export function match(command: Command, query: string): Match | undefined {
	const q = query.toLowerCase();
	const name = command.name.toLowerCase();
	const hit = (tier: number, inName: number[], inDesc: number[] = []) => ({ command, tier, name: inName, desc: inDesc });
	const bare = name.indexOf(":") + 1;
	if (name.startsWith(q)) return hit(4, span(0, q.length));
	if (name.startsWith(q, bare)) return hit(4, span(bare, q.length));
	const from = q.includes(":") ? 0 : bare; // else "kill" matches every "skill:" name
	const at = name.indexOf(q, from);
	if (at >= 0) return hit(3, span(at, q.length));
	const letters: number[] = [];
	for (let i = from; i < name.length && letters.length < q.length; i++) if (name[i] === q[letters.length]) letters.push(i);
	if (letters.length === q.length) return hit(2, letters);
	const inDesc = wordStart(command.desc.toLowerCase(), q);
	if (inDesc >= 0) return hit(1, [], span(inDesc, q.length));
	return wordStart(command.group.toLowerCase(), q) >= 0 ? hit(1, []) : undefined;
}
/** Best matches first; equal tiers keep the chosen sort. */
export function search(commands: Command[], query: string, sort: Sort, store: Store): Match[] {
	return sortCommands(commands, sort, store)
		.flatMap((c) => match(c, query) ?? [])
		.sort((a, b) => b.tier - a.tier);
}

const FIXED = ["Frequent", "Pinned", "Session", "Model and settings", "Atlas", "Agents and review", "Skills"];
export interface Group {
	name: string;
	commands: Command[];
}
/** Non-empty groups in display order. All holds every command; Frequent and Pinned repeat commands that also sit in their own group. */
export function groupsOf(commands: Command[], sort: Sort, store: Store): Group[] {
	const sorted = sortCommands(commands, sort, store);
	const frequent = sortCommands(commands.filter((c) => store.uses[c.name]?.count && c.name !== "deck"), "used", store).slice(0, FREQUENT);
	const packages = [...new Set(commands.map((c) => c.group))].filter((g) => !FIXED.includes(g)).sort();
	const members = (name: string) => (name === "Frequent" ? frequent : name === "Pinned" ? sorted.filter((c) => store.pins.includes(c.name)) : sorted.filter((c) => c.group === name));
	const rest = [...FIXED, ...packages].map((name) => ({ name, commands: members(name) }));
	return [{ name: "All", commands: sorted }, ...rest].filter((g) => g.commands.length);
}

// ---------- the screen ----------
export interface Tui {
	visibleWidth(text: string): number;
	truncateToWidth(text: string, width: number, ellipsis?: string): string;
	wrapTextWithAnsi(text: string, width: number): string[];
	matchesKey(data: string, key: any): boolean;
	decodePrintableKey(data: string): string | undefined;
}
export type Choice = { name: string; insert: boolean };
export interface ScreenOptions {
	tui: Tui;
	commands: Command[];
	size(): { rows: number; columns: number };
	done(choice?: Choice): void;
	seed?: string;
}

const ago = (ms: number) => {
	const min = Math.floor(ms / 60000);
	return min < 1 ? "just now" : min < 60 ? `${min}m ago` : min < 1440 ? `${Math.floor(min / 60)}h ago` : `${Math.floor(min / 1440)}d ago`;
};

export function deckScreen({ tui, commands, size, done, seed }: ScreenOptions) {
	const { visibleWidth, truncateToWidth, wrapTextWithAnsi, matchesKey } = tui;
	let store = readStore();
	let query = (seed ?? "").replace(/^\//, "").trim();
	let sort: Sort = "used";
	let groupName = "";
	let selected = 0;
	let top = 0;
	let page = 1;
	let drawn: Row[] = [];
	/** The tallest body drawn for this group or search, so arrow keys do not make the box jump. */
	let tall = 0;
	let tallFor = "";

	const groups = () => groupsOf(commands, sort, store);
	// Frequent or Pinned opens once it saves a search; a list of one or two only hides the rest
	groupName = groups().find((g) => g.name === "Pinned" || (g.name === "Frequent" && g.commands.length > 3))?.name ?? "All";
	const current = () => {
		const all = groups();
		return all.find((g) => g.name === groupName) ?? all[0];
	};
	const list = (): Match[] => (query ? search(commands, query, sort, store) : (current()?.commands.map((command) => ({ command, tier: 0, name: [], desc: [] })) ?? []));
	const picked = () => list()[selected]?.command;

	const reset = () => void (selected = top = 0);
	const move = (by: number) => void (selected = Math.max(0, Math.min(list().length - 1, selected + by)));
	const setGroup = (name: string) => {
		groupName = name;
		query = "";
		reset();
	};
	const stepGroup = (by: number) => {
		const all = groups();
		if (all.length) setGroup(all[(all.indexOf(all.find((g) => g.name === current()?.name)!) + by + all.length) % all.length].name);
	};
	const setSort = () => {
		sort = SORTS[(SORTS.indexOf(sort) + 1) % SORTS.length];
		reset();
	};
	const escape = () => {
		if (!query) return done(undefined);
		query = "";
		reset();
	};
	const run = () => {
		const c = picked();
		if (c) done({ name: c.name, insert: c.required });
	};
	const insert = () => {
		const c = picked();
		if (c) done({ name: c.name, insert: true });
	};
	const pin = () => {
		const c = picked();
		if (!c) return;
		const group = current()?.name;
		store = togglePin(c.name);
		groupName = group ?? "";
		move(0);
	};

	/** Segments cut and padded to exactly `width` cells. */
	const cell = (segments: Segment[], width: number): Segment[] => {
		const out: Segment[] = [];
		let left = width;
		for (const s of segments) {
			if (left <= 0) break;
			const text = visibleWidth(s.text) > left ? truncateToWidth(s.text, left, "…").replace(/\x1b\[[0-9;]*m/g, "") : s.text;
			left -= visibleWidth(text);
			out.push({ ...s, text });
		}
		if (left > 0) out.push({ text: " ".repeat(left), act: segments.at(-1)?.act, fill: segments.at(-1)?.fill, listed: segments.at(-1)?.listed });
		return out;
	};
	/** A name with its matched letters lit. */
	const lit_ = (text: string, hits: number[], base: Omit<Segment, "text">): Segment[] => {
		const out: Segment[] = [];
		const on = new Set(hits);
		for (let i = 0; i < text.length; i++) {
			const mark = on.has(i);
			const last = out.at(-1);
			if (last && on.has(i - 1) === mark) last.text += text[i];
			else out.push(mark ? { ...base, ink: "accent", bold: true, text: text[i] } : { ...base, text: text[i] });
		}
		return out;
	};

	const commandRow = (m: Match, index: number, width: number, nameWidth: number): Segment[] => {
		const on = index === selected;
		const base = { listed: true, act: () => (index === selected ? run() : void (selected = index)), ...(on ? { fill: "s2" } : {}) };
		const full = m.command.name;
		const shown = visibleWidth(full) > nameWidth ? truncateToWidth(full, nameWidth, "…").replace(/\x1b\[[0-9;]*m/g, "") : full;
		const hits = shown === full ? m.name : m.name.filter((i) => i < shown.length - 1);
		const mark = { ...base, text: on ? "▌ " : "  ", ink: "accent" };
		const name = lit_(shown, hits, { ...base, ink: "text", bold: on });
		const pad = { ...base, text: " ".repeat(Math.max(1, nameWidth - visibleWidth(shown) + 2)) };
		return cell([mark, ...name, pad, ...lit_(m.command.desc, m.desc, { ...base, ink: "sub" })], width);
	};
	const detail = (command: Command | undefined, width: number): Segment[][] => {
		if (!command) return [];
		const use = store.uses[command.name];
		const lines = (text: string, look: Omit<Segment, "text">) => (text ? wrapTextWithAnsi(text, Math.max(8, width)).map((t) => [{ ...look, text: t }]) : []);
		const from = `From ${command.from}`;
		const room = Math.max(8, width);
		const head = Math.floor((room - 1) / 2);
		// one line: the middle of a long path goes
		const origin = visibleWidth(from) > room ? `${from.slice(0, head)}…${from.slice(head + 1 - room)}` : from;
		return [
			...lines(`/${command.name}`, { ink: "text", bold: true }),
			...lines(command.desc || "No description.", { ink: "sub" }),
			...lines(command.hint && `Takes ${command.hint}${command.required ? ", needed" : ""}`, { ink: "accent" }),
			...lines(use ? `Used ${use.count === 1 ? "once" : `${use.count} times`}, last ${ago(Date.now() - use.last)}` : "", { ink: "faint" }),
			...lines(origin, { ink: "faint" }),
		];
	};

	/** What can be done with the chosen command. */
	const deeds = (items: Match[]): Segment[] => {
		const c = items[selected]?.command;
		if (!c) return [];
		const pinned = store.pins.includes(c.name);
		return [button(c.required ? "Write it out" : "Run", "main", run), space(), ...(c.required ? [] : [{ ...button(`${lead("edit")}Edit first`, "plain", insert, 1) }, { ...space(), drop: 1 }]), button(`${lead("pin")}${pinned ? "Unpin" : "Pin"}`, "ghost", pin, 2)];
	};

	function draw(width: number): Row[] {
		const { rows } = size();
		const height = Math.max(8, Math.min(Math.floor(rows * 0.75), 36) - FRAME_ROWS);
		const wide = width >= 84;
		const items = list();
		selected = Math.max(0, Math.min(selected, items.length - 1));
		// counts follow the search, so the column says where the matches are
		const count = (g: Group) => (query ? g.commands.filter((c) => match(c, query)).length : g.commands.length);
		const all = groups().filter(count);
		const here = query ? undefined : current();
		const out: Row[] = [];
		const add = (segments: Segment[]) => out.push(row(segments, width, visibleWidth));

		// the field that typing goes into
		const order = button(SORT_NAME[sort], "ghost", setSort);
		const field = width - visibleWidth(order.text) - 1;
		const well = { fill: "s2" };
		add([
			...cell([{ ...well, text: ` ${icon("search") ? lead("search") : "› "}`, ink: "faint" }, { ...well, text: query, ink: "text", bold: true }, { ...well, text: "▏", ink: "accent" }, { ...well, text: query ? `  ${items.length} found` : "Search the commands", ink: "faint" }], field),
			space(),
			order,
		]);
		add([]);

		const at = Math.max(0, all.findIndex((g) => g.name === here?.name));
		if (!wide) {
			const tabs = all.map((g) => button(`${g.name} ${count(g)}`, g === here ? "main" : "ghost", () => setGroup(g.name)));
			// start far enough left that the current group is on screen
			let from = at;
			for (let used = visibleWidth(tabs[at]?.text ?? ""); from > 0 && used + visibleWidth(tabs[from - 1].text) <= width - 4; from--) used += visibleWidth(tabs[from - 1].text);
			const strip: Segment[] = from > 0 ? [{ text: "‹ ", ink: "sub", act: () => stepGroup(-1) }] : [];
			let used = visibleWidth(strip[0]?.text ?? "");
			let next = from;
			while (next < tabs.length && used + visibleWidth(tabs[next].text) <= width - 2) used += visibleWidth(tabs[next].text), strip.push(tabs[next++]);
			if (next < tabs.length) strip.push({ text: " ›", ink: "sub", act: () => stepGroup(1) });
			add(strip);
			add([]);
		}

		const footer = 2;
		const body = Math.max(1, height - out.length - footer);
		const GAP = 3;
		const side = Math.min(24, Math.max(0, ...all.map((g) => g.name.length)) + 7);
		const info = wide ? Math.floor((width - side - 2 * GAP) * 0.36) : width;
		const info_ = detail(items[selected]?.command, info);
		const under = wide ? 0 : Math.min(6, Math.max(0, body - 4), info_.length);
		const listed = Math.max(1, items.length);
		const need = wide ? Math.max(all.length, listed, info_.length) : listed + (under ? under + 1 : 0);
		const key = `${query}\0${here?.name}`;
		if (key !== tallFor) [tall, tallFor] = [0, key];
		tall = Math.min(body, Math.max(tall, need));
		page = wide ? tall : Math.max(1, Math.min(listed, tall - (under ? under + 1 : 0)));
		top = Math.max(0, Math.min(top, selected, items.length - page));
		if (selected >= top + page) top = selected - page + 1;
		const nameWidth = Math.min(NAME_CELLS, Math.max(0, ...items.map((m) => visibleWidth(m.command.name))));
		const empty: Segment[] = [{ text: query ? `  Nothing matches "${query}".` : "  No commands.", ink: "sub" }];
		const listCell = (i: number, w: number) => (items[top + i] ? commandRow(items[top + i], top + i, w, Math.min(nameWidth, Math.floor(w * 0.6))) : cell(i === 0 && !items.length ? empty : [], w));

		if (wide) {
			const middle = width - side - info - 2 * GAP;
			const first = Math.max(0, Math.min(at - page + 1, all.length - page));
			for (let i = 0; i < page; i++) {
				const g = all[first + i];
				const on = g && g === here;
				const look = g && { listed: true, ink: on ? "text" : "sub", bold: on, act: () => setGroup(g.name), ...(on ? { fill: "s2" } : {}) };
				const left = g ? cell([{ ...look, text: ` ${truncateToWidth(g.name, side - 6, "…").replace(/\x1b\[[0-9;]*m/g, "")}`.padEnd(side - 5) }, { ...look, bold: false, ink: "faint", text: `${count(g)} `.padStart(5) }], side) : cell([], side);
				add([...left, space(GAP), ...listCell(i, middle), space(GAP), ...cell(info_[i] ?? [], info)]);
			}
		} else {
			for (let i = 0; i < page; i++) add(listCell(i, width));
			// blank lines keep the tallest height when this command has less to say
			const rest = tall - page;
			if (rest > 0 && under) add([]);
			for (let i = 0; i < rest - (under ? 1 : 0); i++) add(cell(info_[i] ?? [], width));
		}
		add([]);
		add(deeds(items));
		return out;
	}

	return {
		render(width: number, at?: At): string[] {
			try {
				return lit((drawn = draw(width)), at);
			} catch {
				drawn = [];
				return [paint(truncateToWidth("The commands cannot be drawn.", width), { ink: "bad" })];
			}
		},
		handleInput(data: string) {
			const is = (key: string) => matchesKey(data, key);
			if (is("escape")) escape();
			else if (is("ctrl+c")) done(undefined);
			else if (is("enter")) run();
			else if (is("ctrl+e")) insert();
			else if (is("ctrl+p")) pin();
			else if (is("tab")) setSort();
			else if (is("up")) move(-1);
			else if (is("down")) move(1);
			else if (is("pageUp")) move(-page);
			else if (is("pageDown")) move(page);
			else if (is("home")) move(-commands.length);
			else if (is("end")) move(commands.length);
			else if (is("left")) query || stepGroup(-1);
			else if (is("right")) query || stepGroup(1);
			else if (is("backspace")) {
				query = query.slice(0, -1);
				reset();
			} else {
				const text = tui.decodePrintableKey(data) ?? data.replace(/\x1b\[20[01]~/g, "");
				if (!text || /[\x00-\x1f\x7f]/.test(text)) return;
				// a whole name and a space: what follows is for the command, so it goes on in the prompt
				if (text === " " && commands.some((c) => c.name === query)) return done({ name: query, insert: true });
				query += text;
				reset();
			}
		},
		handleMouse(event: { type: string; button: string; x: number; y: number; wheelDelta?: number }): any {
			if (event.type === "move") return { handled: true, hot: !!drawn[event.y]?.hot(event.x) };
			if (event.type === "wheel") move(Math.sign(event.wheelDelta ?? 0));
			else if (event.type !== "click" || event.button !== "left" || !drawn[event.y]?.click(event.x)) return undefined;
			return { handled: true };
		},
		invalidate() {},
	};
}

// ---------- opening and running ----------
/** Runs or inserts the chosen command without losing what was already typed. */
export function finishDeck(ctx: any, choice: Choice, submit: (line: string) => boolean = submitLine) {
	const typed: string = ctx.ui.getEditorText() ?? "";
	// a bare "/rev" is the half-typed command that opened the deck, not a draft
	const draft = /^\/[\w:.-]*\s*$/.test(typed) ? "" : typed;
	if (!choice.insert) {
		noteUse(choice.name);
		ctx.ui.setEditorText("");
		if (submit(`/${choice.name}`)) {
			if (draft) ctx.ui.setEditorText(draft);
			return;
		}
	}
	ctx.ui.setEditorText(`/${choice.name} ${draft}`);
}

let showing = false;
let close: (() => void) | undefined;

export async function openDeck(ctx: any, pi: any, source: DeckSource, seed?: string): Promise<void> {
	if (ctx.mode !== "tui" || showing) return;
	showing = true;
	try {
		const commands = commandsOf(await source.items(), pi.getCommands?.() ?? []);
		const tuiModule: any = await import("@earendil-works/pi-tui");
		let terminal: { rows: number; columns: number } = { rows: 24, columns: 80 };
		const choice = await ctx.ui.custom(
			(tui: any, theme: any, _keys: unknown, done: (choice?: Choice) => void) => {
				terminal = tui.terminal;
				close = () => done(undefined);
				const screen = deckScreen({ tui: tuiModule, commands, size: () => tui.terminal, done, seed });
				return framed(
					{
						...screen,
						handleInput(data: string) {
							screen.handleInput(data);
							tui.requestRender();
						},
					},
					theme,
					tuiModule.visibleWidth,
					{ title: "Commands", close: () => done(undefined) },
				);
			},
			{ overlay: true, overlayOptions: () => ({ anchor: "center", width: Math.min(124, Math.max(40, Math.floor(terminal.columns * 0.9))), maxHeight: "80%" }) },
		);
		if (choice) finishDeck(ctx, choice);
	} catch {
		ctx.ui.notify?.("The command deck could not open", "warning");
	} finally {
		showing = false;
		close = undefined;
	}
}

export function registerDeck(view: { on(event: string, handler: (event: any, ctx: any) => void): void }, pi: any): void {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_DECK")) return;
	// Pi's own "/" items: the autocomplete chain is the only place that has built-ins, prompts and skills together.
	let provider: any;
	view.on("session_start", (_event, ctx) => {
		if (ctx.mode === "tui") ctx.ui.addAutocompleteProvider?.((current: any) => (provider = current));
	});
	const source: DeckSource = {
		items: async () => {
			const found = await provider?.getSuggestions(["/"], 0, 1, { signal: new AbortController().signal });
			return found?.items ?? (pi.getCommands?.() ?? []).map((c: CommandInfo) => ({ value: c.name, label: c.name, description: c.description }));
		},
	};
	pi.registerCommand("deck", { description: "Open the command deck: every slash command, grouped and searchable", handler: async (args: string, ctx: any) => openDeck(ctx, pi, source, args) });
	pi.registerShortcut(SHORTCUT, { description: "Open the command deck", handler: async (ctx: any) => openDeck(ctx, pi, source) });
	view.on("session_shutdown", () => close?.());
}
