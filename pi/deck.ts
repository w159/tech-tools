// The command deck: every slash command in one floating overlay, grouped, searchable and counted. /deck or ctrl+alt+k.
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { framed, FRAME_ROWS } from "./frame.ts";
import { type Ink, paint, pill, type Row, row, type Segment, space, submitLine } from "./kit.ts";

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
const SORT_NAME: Record<Sort, string> = { used: "most used", az: "A-Z", source: "source" };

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
const INKS: (Ink | string)[] = ["yellow", "pink", "cyan", "blue", "purple", "green", "orange"];
const PACKAGE_INKS = ["red", "#2AA198", "#C678A8", "#6F94D6", "#8A9A3B", "#C07A3E", "#9A7BD0", "#3F9D6B"];
export interface Group {
	name: string;
	ink: Ink | string;
	commands: Command[];
}
/** Non-empty groups in display order. All holds every command; Frequent and Pinned repeat commands that also sit in their own group. */
export function groupsOf(commands: Command[], sort: Sort, store: Store): Group[] {
	const sorted = sortCommands(commands, sort, store);
	const frequent = sortCommands(commands.filter((c) => store.uses[c.name]?.count), "used", store).slice(0, FREQUENT);
	const packages = [...new Set(commands.map((c) => c.group))].filter((g) => !FIXED.includes(g)).sort();
	const members = (name: string) => (name === "Frequent" ? frequent : name === "Pinned" ? sorted.filter((c) => store.pins.includes(c.name)) : sorted.filter((c) => c.group === name));
	const rest = [...FIXED, ...packages].map((name, i) => ({ name, ink: i < FIXED.length ? INKS[i] : PACKAGE_INKS[(i - FIXED.length) % PACKAGE_INKS.length], commands: members(name) }));
	return [{ name: "All", ink: "text", commands: sorted }, ...rest].filter((g) => g.commands.length);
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
	let hover = -1;
	let hoverX = -1;
	let drawn: (Row | undefined)[] = [];
	/** The tallest body drawn for this group or search, so arrow keys do not make the box jump. */
	let tall = 0;
	let tallFor = "";

	const groups = () => groupsOf(commands, sort, store);
	// All opens only for a first run; after that the first of Frequent and Pinned does
	groupName = groups().find((g) => g.name === "Frequent" || g.name === "Pinned")?.name ?? "All";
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
		if (left > 0) out.push({ text: " ".repeat(left), act: segments.at(-1)?.act, fill: segments.at(-1)?.fill });
		return out;
	};
	/** A name with its matched letters lit. */
	const lit = (text: string, hits: number[], base: Omit<Segment, "text">): Segment[] => {
		const out: Segment[] = [];
		const on = new Set(hits);
		for (let i = 0; i < text.length; i++) {
			const mark = on.has(i);
			const last = out.at(-1);
			if (last && on.has(i - 1) === mark) last.text += text[i];
			else out.push(mark ? { ...base, ink: "yellow", bold: true, text: text[i] } : { ...base, text: text[i] });
		}
		return out;
	};

	const commandRow = (m: Match, index: number, width: number, y: number, x: number, nameWidth: number): Segment[] => {
		const on = index === selected;
		const fill = on || (y === hover && hoverX >= x && hoverX < x + width) ? "fill" : undefined;
		const act = () => (index === selected ? run() : void (selected = index));
		const base = { fill, act };
		const full = m.command.name;
		const shown = visibleWidth(full) > nameWidth ? truncateToWidth(full, nameWidth, "…").replace(/\x1b\[[0-9;]*m/g, "") : full;
		const hits = shown === full ? m.name : m.name.filter((i) => i < shown.length - 1);
		const mark = { ...base, text: on ? "> " : store.pins.includes(m.command.name) ? "* " : "  ", ink: on ? "cyan" : "pink", bold: true };
		const name = lit(shown, hits, { ...base, ink: "text", bold: true });
		const pad = { ...base, text: " ".repeat(Math.max(1, nameWidth - visibleWidth(shown) + 1)) };
		return cell([mark, ...name, pad, ...lit(m.command.desc, m.desc, { ...base, ink: "soft" })], width);
	};
	const detail = (command: Command | undefined, width: number): Segment[][] => {
		if (!command) return [];
		const use = store.uses[command.name];
		const lines = (text: string, look: Omit<Segment, "text">) => (text ? wrapTextWithAnsi(text, Math.max(8, width)).map((t) => [{ ...look, text: t }]) : []);
		const from = `From: ${command.from}`;
		const room = Math.max(8, width);
		const head = Math.floor((room - 1) / 2);
		// one line: the middle of a long path goes
		const origin = visibleWidth(from) > room ? `${from.slice(0, head)}…${from.slice(head + 1 - room)}` : from;
		return [
			...lines(`/${command.name}`, { ink: "cyan", bold: true }),
			...lines(command.desc || "No description.", { ink: "text" }),
			...lines(command.hint && `Arguments: ${command.hint}${command.required ? " (required)" : ""}`, { ink: "orange" }),
			...lines(use ? `Used ${use.count}x, last ${ago(Date.now() - use.last)}` : "", { ink: "green" }),
			...lines(origin, { ink: "soft" }),
		];
	};

	const keys = (items: Match[], width: number): Segment[] => {
		const out: Segment[][] = [];
		const key = (name: string, label: string, act: () => void, drop = 0) => out.push([{ text: name, ink: "cyan", bold: true, act }, { text: label ? ` ${label}  ` : " ", ink: "soft", act, drop }]);
		const c = items[selected]?.command;
		if (c) key("enter", c.required ? "insert" : "run", run);
		key("esc", query ? "clear" : "close", escape);
		if (c && !c.required) key("^e", "insert", insert, 1);
		if (c) key("^p", store.pins.includes(c.name) ? "unpin" : "pin", pin, 2);
		if (items.length) key("tab", "sort", setSort, 3);
		if (items.length > 1) {
			key("up", "", () => move(-1), 4);
			key("dn", "move", () => move(1), 4);
		}
		if (!query && groups().length > 1) {
			key("<-", "", () => stepGroup(-1), 5);
			key("->", "group", () => stepGroup(1), 5);
		}
		if (items.length > page) {
			key("pgup", "", () => move(-page), 6);
			key("pgdn", "page", () => move(page), 6);
			key("home", "", () => move(-items.length), 7);
			key("end", "", () => move(items.length), 7);
		}
		// a key and its label leave together, so a narrow box never shows half a button
		const wide = () => out.flat().reduce((sum, s) => sum + visibleWidth(s.text), 0);
		while (out.length > 1 && wide() > width) {
			const worst = Math.max(...out.map((k) => k[1].drop ?? 0));
			out.splice(out.findLastIndex((k) => (k[1].drop ?? 0) === worst), 1);
		}
		return out.flat();
	};

	function draw(width: number): string[] {
		const { rows, columns } = size();
		const height = Math.max(8, Math.min(Math.floor(rows * 0.7), 34) - FRAME_ROWS);
		const wide = columns >= 90;
		const items = list();
		selected = Math.max(0, Math.min(selected, items.length - 1));
		// counts follow the search, so the column says where the matches are
		const count = (g: Group) => (query ? g.commands.filter((c) => match(c, query)).length : g.commands.length);
		const all = groups().filter(count);
		const here = query ? undefined : current();
		const out: Row[] = [];
		const add = (segments: Segment[]) => out.push(row(segments, width, visibleWidth));
		const rule = () => add([{ text: "─".repeat(width), ink: "line" }]);

		const sortPill = pill(`sort: ${SORT_NAME[sort]}`, "blue", setSort);
		const head = width - visibleWidth(sortPill.text);
		add([...cell([{ text: "Search ", ink: "cyan", bold: true }, { text: query, ink: "text", bold: true }, { text: "▌", ink: "cyan" }, { text: query ? `  ${items.length} found` : " type to filter", ink: "soft" }], head), sortPill]);

		const at = Math.max(0, all.findIndex((g) => g.name === here?.name));
		if (!wide) {
			const pills = all.map((g) => (g === here ? pill(`${g.name} ${count(g)}`, g.ink, () => setGroup(g.name)) : { text: ` ${g.name} ${count(g)} `, ink: g.ink, act: () => setGroup(g.name) }));
			// start far enough left that the current group is on screen
			let from = at;
			for (let used = visibleWidth(pills[at]?.text ?? ""); from > 0 && used + visibleWidth(pills[from - 1].text) <= width - 4; from--) used += visibleWidth(pills[from - 1].text);
			const strip: Segment[] = from > 0 ? [{ text: "< ", ink: "soft", act: () => stepGroup(-1) }] : [];
			let used = visibleWidth(strip[0]?.text ?? "");
			let next = from;
			while (next < pills.length && used + visibleWidth(pills[next].text) <= width - 2) used += visibleWidth(pills[next].text), strip.push(pills[next++]);
			if (next < pills.length) strip.push({ text: " >", ink: "soft", act: () => stepGroup(1) });
			add(strip);
		}
		rule();

		const footer = 2;
		const body = Math.max(1, height - out.length - footer);
		const side = Math.min(24, Math.max(0, ...all.map((g) => g.name.length)) + 6);
		const info = wide ? Math.floor((width - side - 6) * 0.38) : width;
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
		const empty: Segment[] = [{ text: query ? `  Nothing matches "${query}".` : "  No commands.", ink: "text" }];
		const listCell = (i: number, w: number, x: number) => (items[top + i] ? commandRow(items[top + i], top + i, w, out.length, x, Math.min(nameWidth, Math.floor(w * 0.6))) : cell(i === 0 && !items.length ? empty : [], w));

		if (wide) {
			const middle = width - side - info - 6;
			const first = Math.max(0, Math.min(at - page + 1, all.length - page));
			const bar = { text: " │ ", ink: "line" };
			for (let i = 0; i < page; i++) {
				const g = all[first + i];
				const look = g && { ink: g === here ? pill("", g.ink).ink : g.ink, fill: g === here ? g.ink : hover === out.length && hoverX < side ? "fill" : undefined, bold: true, act: () => setGroup(g.name) };
				const left = g ? cell([{ ...look, text: ` ${truncateToWidth(g.name, side - 5, "…").replace(/\x1b\[[0-9;]*m/g, "")}`.padEnd(side - 4) }, { ...look, text: `${count(g)} `.padStart(4) }], side) : cell([], side);
				add([...left, bar, ...listCell(i, middle, side + 3), bar, ...cell(info_[i] ?? [], info)]);
			}
		} else {
			for (let i = 0; i < page; i++) add(listCell(i, width, 0));
			// blank lines keep the tallest height when this command has less to say
			const rest = tall - page;
			if (rest > 0 && under) rule();
			for (let i = 0; i < rest - (under ? 1 : 0); i++) add(cell(info_[i] ?? [], width));
		}
		rule();
		add(keys(items, width));
		drawn = out;
		return out.map((r) => r.line);
	}

	return {
		render(width: number): string[] {
			try {
				return draw(width);
			} catch {
				drawn = [];
				return [paint(truncateToWidth("deck unavailable (esc closes)", width), { ink: "red" })];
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
				query += text;
				reset();
			}
		},
		handleMouse(event: { type: string; button: string; x: number; y: number; wheelDelta?: number }) {
			if (event.type === "move") {
				const changed = event.y !== hover || (hover >= 0 && event.x !== hoverX);
				hover = event.y;
				hoverX = event.x;
				return { handled: true, render: changed };
			}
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
				);
			},
			{ overlay: true, overlayOptions: () => ({ anchor: "center", width: Math.min(120, Math.max(40, Math.floor(terminal.columns * 0.9))), maxHeight: "70%" }) },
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
