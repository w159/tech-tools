// The pages of the Atlas settings (settings.ts draws them): each one is a list of entries made fresh for every frame.
import { basename } from "node:path";
import { backupOf, type BrattyNow, IGNORED, said, type Setting, SETTINGS, stepped, wrong } from "./bratty.ts";
import { defOf, FIELDS, ITEMS, type LineFacts } from "./line.ts";
import { BARS, type Custom, FILLS, fromPreset, ICON_SETS, INKS, isHex, type Item, type LineConfig, LOOKS, MAX_ROWS, MOTIONS, NARROWS, PRESETS, readLine, SPEEDS, ZONES } from "./line-config.ts";
import { can } from "./look.ts";
import type { Slot, TermTheme } from "./themes.ts";

type By = 1 | -1;
export interface Entry {
	/** Stays the same while the entry moves, so that the selection follows it. */
	id: string;
	name: string;
	/** A title over the entries after it; it cannot be selected. */
	head?: boolean;
	value?: string;
	ink?: string;
	about?: string;
	/** What the owner has to know before changing it. */
	note?: string;
	/** Left and right. */
	step?(by: By): void;
	/** Enter, or a click on the selected entry. */
	act?(): void;
	/** What Enter does, for the line of keys. */
	does?: string;
	/** Space. */
	toggle?(): void;
	/** Shift with up and down. */
	move?(by: By): void;
	/** Backspace: back to the default. */
	clear?(): void;
	/** The statusline item it is about, marked in the preview. */
	item?: string;
	theme?: TermTheme;
}
export interface Page {
	title: string;
	entries(): Entry[];
}
export const TABS = ["Layout", "Items", "Buttons", "Style", "Themes", "Terminal"] as const;
export type Tab = (typeof TABS)[number];

/** What the pages need from the screen. */
export interface Desk {
	config(): LineConfig;
	facts(): LineFacts;
	/** Changes the statusline, shows it and saves it. */
	edit(change: (config: LineConfig) => void): void;
	say(words: string, tone?: "ok" | "warn" | "bad"): void;
	/** Asks for one line of text. `check` answers what is wrong with it. */
	ask(label: string, value: string, done: (text: string) => void, check?: (text: string) => string | undefined): void;
	open(page: Page): void;
	back(): void;
	select(id: string): void;
	bratty(): BrattyNow;
	/** False when there is no Bratty on this computer. */
	hasBratty: boolean;
	setBratty(key: string, value: string | undefined): void;
	reload(): void;
	restore(): void;
	fonts(): readonly string[];
	pi(): Record<string, any>;
	setPi(key: string, value: unknown): void;
	themes(): readonly TermTheme[];
	themeIn(slot: Slot): TermTheme | undefined;
	now: Slot;
	apply(theme: TermTheme, slots: readonly Slot[]): void;
	canPutBack(): boolean;
	putBack(): void;
	/** Page state that outlives one frame. */
	state: { query: string; themeQuery: string; slots: "both" | Slot; row: number };
}

const WORDS: Record<string, string> = {
	left: "Left", center: "Center", right: "Right", shorten: "Gets shorter", drop: "Drops out", wrap: "Moves to a new line", keep: "Stays",
	none: "None", pulse: "Pulse", shimmer: "Shimmer", rainbow: "Rainbow", blink: "Blink", spin: "Spinner", auto: "Automatic", text: "Words", chip: "Chip", button: "Button",
	line: "Line", lower: "Half height", emoji: "Emoji", block: "Block", slant: "Slanted", dots: "Dots", squares: "Squares", thin: "Thin", nerd: "Nerd Font", unicode: "Plain signs", ascii: "ASCII only", slow: "Slow", normal: "Normal", fast: "Fast",
	sub: "Soft", faint: "Faint", accent: "Accent", ok: "Green", warn: "Yellow", bad: "Red", info: "Blue", s1: "Surface 1", s2: "Surface 2", s3: "Surface 3",
};
const say = (value: string) => WORDS[value] ?? value;
const onOff = (value: boolean | undefined) => (value ? "On" : "Off");
const round = <T>(list: readonly T[], value: T, by: By): T => list[(Math.max(0, list.indexOf(value)) + by + list.length) % list.length]!;
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));
const hexError = (text: string) => (!text || isHex(text) ? undefined : "Type a color such as #7aa2f7.");
const head = (name: string): Entry => ({ id: `head:${name}`, name, head: true });

// ---------- where items are ----------
export const placeOf = (config: LineConfig, id: string) => {
	const row = config.rows.findIndex((r) => r.items.some((i) => i.id === id));
	return row < 0 ? undefined : { row, item: config.rows[row]!.items.find((i) => i.id === id)! };
};
/** One place on in its part of the row, then into the next row. Answers the row it is in now. */
export function moveItem(config: LineConfig, row: number, id: string, by: By): number {
	const { items } = config.rows[row]!;
	const at = items.findIndex((i) => i.id === id);
	const it = items[at]!;
	let to = at + by;
	while (items[to] && items[to]!.zone !== it.zone) to += by;
	if (items[to]) {
		items.splice(at, 1);
		items.splice(to, 0, it);
		return row;
	}
	return toRow(config, row, id, by);
}
export function toRow(config: LineConfig, row: number, id: string, by: By): number {
	let to = row + by;
	while (config.rows[to]?.items.some((i) => i.id === id)) to += by; // it is there already
	if (!config.rows[to]) return row;
	const { items } = config.rows[row]!;
	const [it] = items.splice(items.findIndex((i) => i.id === id), 1);
	config.rows[to]!.items[by > 0 ? "unshift" : "push"](it!);
	return to;
}
const add = (config: LineConfig, id: string, row: number) => void config.rows[Math.min(row, config.rows.length - 1)]!.items.push({ id, zone: "right", narrow: "drop", leave: 5 });

// ---------- one item ----------
const PICKS = ["none", "●", "○", "◆", "◇", "■", "▲", "★", "✦", "✓", "λ", "∞", "§", "#", "@", "$"];
const RICH = ["\uf015", "\uf121", "\uf126", "\uf0e7", "\uf0f4", "\uf135", "\uf005", "\uf06d", "\uf186", "\uf0c2", "\uf188", "\uf11b"];

function itemPage(desk: Desk, row: number, id: string): Page {
	const place = { row };
	const now = () => desk.config().rows[place.row]?.items.find((i) => i.id === id);
	const change = (fn: (item: Item) => void) =>
		desk.edit((c) => {
			const it = c.rows[place.row]?.items.find((i) => i.id === id);
			if (it) fn(it);
		});
	const set = <K extends keyof Item>(key: K, value: Item[K]) => change((i) => { if (value === undefined || value === false) delete i[key]; else i[key] = value; });
	const flag = (key: "spare" | "bold" | "terse" | "always", name: string, about: string): Entry => {
		const flip = () => set(key, !now()?.[key]);
		return { id: key, name, about, value: onOff(now()?.[key]), step: flip, act: flip, toggle: flip };
	};
	const pick = <T extends string>(key: "zone" | "narrow" | "look" | "motion" | "text", name: string, about: string, list: readonly T[], fallback: T): Entry => {
		const step = (by: By) => set(key, round(list, (now()?.[key] ?? fallback) as T, by) as any);
		return { id: key, name, about, value: say(now()?.[key] ?? fallback), step, act: () => step(1), clear: () => set(key, fallback as any) };
	};
	const color = (key: "ink" | "fill", name: string, about: string, list: readonly string[]): Entry => {
		const value = now()?.[key];
		return {
			id: key, name, about: `${about} Enter types an exact color.`, value: value ? say(value) : "Automatic", ink: value,
			step: (by) => { const next = round(["auto", ...list], value && list.includes(value) ? value : "auto", by); set(key, next === "auto" ? undefined : next); },
			act: () => desk.ask(`${name} as #rrggbb, empty for automatic`, isHex(value) ? value : "", (text) => set(key, text || undefined), hexError),
			does: "type", clear: () => set(key, undefined),
		};
	};
	return {
		title: defOf(id, desk.config().custom)?.name ?? id,
		entries() {
			// an undo may have put it back into another row
			if (!now()) place.row = placeOf(desk.config(), id)?.row ?? place.row;
			const it = now();
			const def = defOf(id, desk.config().custom);
			if (!it || !def) return [];
			const list = desk.config().rows[place.row]!.items.filter((i) => i.zone === it.zone);
			const move = (by: By) => desk.edit((c) => void (place.row = moveItem(c, place.row, id, by)));
			const hide = () => set("hide", !it.hide);
			const icons = ["auto", ...PICKS, ...(can().glyphs ? RICH : [])];
			const silent = def.say && !def.say(desk.facts());
			const entries: Entry[] = [
				{ id: "show", name: "Shown", value: it.hide ? "Hidden" : "Shown", about: def.about, ...(silent ? { note: "It has nothing to say right now, so it is not in the preview." } : {}), step: hide, act: hide, toggle: hide },
				head("Place"),
				{ id: "row", name: "Row", value: `${place.row + 1} of ${desk.config().rows.length}`, about: "Which row it is in.", step: (by) => desk.edit((c) => void (place.row = toRow(c, place.row, id, by))) },
				pick("zone", "Position", "Which part of the row it stands in.", ZONES, "left"),
				{ id: "order", name: "Order", value: `${list.indexOf(it) + 1} of ${list.length}`, about: "Its turn in that part. Past the end it goes to the next row.", step: move, move },
				{ id: "width", name: "Fixed width", value: it.width ? `${it.width} cells` : "As wide as its words", about: "Gives items under each other one width, so they line up as a grid.", step: (by) => set("width", within((it.width ?? 0) + by, 0, 80) || undefined), clear: () => set("width", undefined) },
				...(it.width ? [pick("text", "Words in that width", "Where the words stand in the fixed width.", ZONES, "left")] : []),
				head("When there is no room"),
				pick("narrow", "What it does", "Gets shorter, drops out, moves to a new line, or stays to the last.", NARROWS, "drop"),
				{ id: "leave", name: "Gives way", value: it.leave === 9 ? "First" : it.leave === 0 ? "Last" : `Step ${9 - it.leave + 1} of 10`, about: "Its turn among the items of the row.", step: (by) => set("leave", within(it.leave - by, 0, 9)) },
				flag("spare", "Only when needed", "Steps aside while another part of the screen shows the same."),
				head("Look"),
				{ id: "icon", name: "Icon", value: !it.icon ? "Its own" : it.icon === "none" ? "None" : it.icon, about: "Enter types your own sign.", step: (by) => { const next = round(icons, it.icon ?? "auto", by); set("icon", next === "auto" ? undefined : next); }, act: () => desk.ask("One sign, empty for its own", it.icon === "none" ? "" : (it.icon ?? ""), (text) => set("icon", text || undefined)), does: "type", clear: () => set("icon", undefined) },
				color("ink", "Color", "Named colors follow the theme.", INKS),
				color("fill", "Background", "A color behind it.", FILLS),
				...(def.block ? [] : [pick("look", "Shape", "Plain words, a tinted chip, or a button.", LOOKS, "auto")]),
				flag("bold", "Bold", "Heavier letters."),
				flag("terse", "Short words", def.block ? "Short labels, for a narrower table." : "The figure without its words."),
				...(id === "context" || id.startsWith("limit") ? [{ id: "bar", name: "Bar", value: it.bar === undefined ? "Automatic" : onOff(it.bar), about: "A bar next to the figure. Its shape is under Style.", step: (by: By) => set("bar", undefined === it.bar ? by > 0 : undefined) , act: () => change((i) => void (i.bar = !i.bar)), clear: () => change((i) => void delete i.bar) }] : []),
				head("Animation"),
				pick("motion", "Moves", "Plays while Atlas works.", MOTIONS, "none"),
				...(it.motion ? [flag("always", "Also at rest", "Plays all the time.")] : []),
				head("Remove"),
				{ id: "remove", name: "Take it out", about: "It stays in the list under Items.", act: () => { desk.edit((c) => void (c.rows[place.row]!.items = c.rows[place.row]!.items.filter((i) => i.id !== id))); desk.back(); }, does: "remove" },
			];
			return entries.map((e) => ({ ...e, item: id }));
		},
	};
}
export function openItem(desk: Desk, id: string, row = placeOf(desk.config(), id)?.row) {
	if (row !== undefined) desk.open(itemPage(desk, row, id));
}

// ---------- layout ----------
const same = (config: LineConfig) => {
	const fresh = fromPreset(config.preset, config);
	// both read the same way: a file keeps its keys in another order
	return JSON.stringify(readLine(fresh).rows) === JSON.stringify(readLine(config).rows);
};
function layoutTab(desk: Desk): Entry[] {
	const config = desk.config();
	const preset = PRESETS.find((p) => p.id === config.preset) ?? PRESETS[0]!;
	const start = (id: string) => desk.edit((c) => void Object.assign(c, fromPreset(id, c)));
	return [
		{ id: "preset", name: "Start from", value: `${preset.name}${same(config) ? "" : ", changed"}`, about: `${preset.about}.`, note: "Another one replaces the rows below. Z brings yours back.", step: (by) => start(round(PRESETS.map((p) => p.id), preset.id, by)), act: () => start(preset.id), does: "start over" },
		...config.rows.flatMap((r, row): Entry[] => [
			head(`Row ${row + 1}`),
			...r.items.map((it): Entry => {
				const def = defOf(it.id, config.custom);
				const id = `${row}:${it.id}`;
				const change = (fn: (item: Item) => void) => desk.edit((c) => fn(c.rows[row]!.items.find((i) => i.id === it.id)!));
				return {
					id, item: it.id, name: def?.name ?? it.id, value: it.hide ? "Hidden" : say(it.zone), ink: it.hide ? "faint" : undefined,
					about: def ? `${def.about}. ${say(it.narrow)} when there is no room.` : "This version of Atlas does not know it.",
					step: (by) => change((i) => void (i.zone = ZONES[within(ZONES.indexOf(i.zone) + by, 0, 2)]!)),
					toggle: () => change((i) => { if (i.hide) delete i.hide; else i.hide = true; }),
					move(by) {
						let to = row;
						desk.edit((c) => void (to = moveItem(c, row, it.id, by)));
						desk.select(`${to}:${it.id}`);
					},
					act: () => openItem(desk, it.id, row), does: "open",
				};
			}),
			{ id: `${row}+`, name: "Add an item", about: "Pick one from all items.", act: () => { desk.state.row = row; desk.open({ title: `Add to row ${row + 1}`, entries: () => itemsTab(desk) }); }, does: "pick" },
			{ id: `${row}gap`, name: "Space between", value: `${r.gap}`, about: "Cells between two items.", step: (by) => desk.edit((c) => void (c.rows[row]!.gap = within(r.gap + by, 0, 8))) },
			{ id: `${row}sep`, name: "Separator", value: r.sep || "None", about: "Drawn between two items. Enter types your own.", step: (by) => desk.edit((c) => void (c.rows[row]!.sep = round(["", "|", "·", "›", "/", "•"], r.sep, by))), act: () => desk.ask("Up to 3 signs, empty for none", r.sep, (text) => desk.edit((c) => void (c.rows[row]!.sep = text))), does: "type" },
			...(config.rows.length > 1 ? [{ id: `${row}-`, name: "Remove this row", about: "Its items stay in the list under Items.", act: () => desk.edit((c) => void c.rows.splice(row, 1)), does: "remove" }] : []),
		]),
		head("Rows"),
		...(config.rows.length < MAX_ROWS ? [{ id: "newrow", name: "Add a row", about: `Up to ${MAX_ROWS}. Rows after the first show only in a window that is large enough, set under Style.`, act: () => desk.edit((c) => void c.rows.push({ gap: 2, sep: "", items: [] })), does: "add" }] : []),
	];
}

// ---------- items ----------
function itemsTab(desk: Desk): Entry[] {
	const config = desk.config();
	const { query, row } = desk.state;
	const all = [...Object.entries(ITEMS).map(([id, d]) => ({ id, ...d })), ...config.custom.map((c) => ({ ...defOf(c.id, config.custom)!, id: c.id }))];
	const found = all.filter((d) => `${d.name} ${d.about} ${d.group}`.toLowerCase().includes(query.toLowerCase()));
	const target = Math.min(row, config.rows.length - 1);
	return [
		{ id: "search", name: "Search", value: query || "All items", about: "Enter types, Backspace shows all again.", act: () => desk.ask("Search items", query, (text) => void (desk.state.query = text)), does: "type", clear: () => void (desk.state.query = "") },
		...[...new Set(found.map((d) => d.group))].flatMap((group) => [
			head(group),
			...found.filter((d) => d.group === group).map((d): Entry => {
				const at = placeOf(config, d.id);
				const put = () => { desk.edit((c) => add(c, d.id, target)); desk.say(`${d.name} is in row ${target + 1}. Enter opens it.`, "ok"); };
				return {
					id: d.id, item: d.id, name: d.name, about: `${d.about}.`, ink: at && !at.item.hide ? "ok" : "faint",
					value: !at ? "Off" : at.item.hide ? "Hidden" : `Row ${at.row + 1}, ${say(at.item.zone).toLowerCase()}`,
					act: at ? () => openItem(desk, d.id) : put, does: at ? "open" : "add",
					toggle: at ? () => desk.edit((c) => { const { item } = placeOf(c, d.id)!; if (item.hide) delete item.hide; else item.hide = true; }) : put,
				};
			}),
		]),
	];
}

// ---------- the owner's own ----------
const KIND: Record<Custom["kind"], { name: string; about: string; run: string }> = {
	command: { name: "Runs a Pi command", about: "A button for a slash command, such as /compact.", run: "The command, such as /compact" },
	prompt: { name: "Sends a prompt", about: "A button that sends your words to the model.", run: "The words it sends" },
	shell: { name: "Runs a shell command", about: "A button. Atlas shows the command and asks before its first run.", run: "The shell command" },
	text: { name: "Shows words", about: `Your own words, with ${FIELDS.slice(0, 5).map((f) => `{${f}}`).join(" ")} and more filled in.`, run: "" },
	output: { name: "Shows a command's output", about: "The first line of a shell command, run again and again.", run: "The shell command" },
};
const needed = (text: string) => (text.trim() ? undefined : "Type something.");
function ownPage(desk: Desk, id: string): Page {
	return {
		title: desk.config().custom.find((c) => c.id === id)?.label ?? id,
		entries() {
			const own = desk.config().custom.find((c) => c.id === id);
			if (!own) return [];
			const change = (fn: (c: Custom) => void) => desk.edit((c) => fn(c.custom.find((x) => x.id === id)!));
			const at = placeOf(desk.config(), id);
			const shell = own.kind === "shell" || own.kind === "output";
			const allowed = desk.config().trusted.includes(own.run);
			const allow = () => desk.edit((c) => void (c.trusted = allowed ? c.trusted.filter((t) => t !== own.run) : [...c.trusted, own.run]));
			return [
				{ id: "label", name: own.kind === "text" ? "Words" : "Name", value: own.label, about: own.kind === "text" ? `Filled in: ${FIELDS.map((f) => `{${f}}`).join(" ")}` : "The words on it.", act: () => desk.ask("Words", own.label, (text) => change((c) => void (c.label = text)), needed), does: "type" },
				...(own.kind === "text" ? [] : [{ id: "run", name: own.kind === "prompt" ? "Prompt" : "Command", value: own.run, about: KIND[own.kind].about, act: () => desk.ask(KIND[own.kind].run, own.run, (text) => change((c) => void (c.run = text)), needed), does: "type" }]),
				...(shell ? [{ id: "trusted", name: "Allowed to run", value: allowed ? "Yes" : "Not yet", ink: allowed ? "ok" : "warn", about: "It runs with your rights, in the project folder. A changed command has to be allowed again.", step: allow, act: allow, toggle: allow }] : []),
				...(own.kind === "output" ? [{ id: "every", name: "Runs again after", value: `${own.every ?? 30} seconds`, about: "From 5 seconds to an hour.", step: (by: By) => change((c) => void (c.every = within((c.every ?? 30) + by * 5, 5, 3600))) }] : []),
				at
					? { id: "place", name: "Place and look", value: `Row ${at.row + 1}, ${say(at.item.zone).toLowerCase()}`, about: "Position, icon, colors, animation and what it does when there is no room.", act: () => openItem(desk, id), does: "open" }
					: { id: "place", name: "Put it in the statusline", value: "Off", about: `Adds it to row ${Math.min(desk.state.row, desk.config().rows.length - 1) + 1}.`, act: () => desk.edit((c) => add(c, id, desk.state.row)), does: "add" },
				{ id: "delete", name: "Delete it", about: "Z brings it back.", act: () => { desk.edit((c) => { c.custom = c.custom.filter((x) => x.id !== id); for (const r of c.rows) r.items = r.items.filter((i) => i.id !== id); }); desk.back(); }, does: "delete" },
			].map((e) => ({ ...e, item: id }));
		},
	};
}
function buttonsTab(desk: Desk): Entry[] {
	const { custom } = desk.config();
	const make = (kind: Custom["kind"]) => {
		const finish = (label: string, run: string) => {
			const taken = new Set(custom.map((c) => c.id));
			const slug = `my-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 24) || kind}`;
			let id = slug;
			for (let n = 2; taken.has(id); n++) id = `${slug}-${n}`;
			desk.edit((c) => { c.custom.push({ id, kind, label, run }); add(c, id, desk.state.row); });
			desk.open(ownPage(desk, id));
		};
		desk.ask(kind === "text" ? "The words, such as {branch} on {host}" : "The words on it", "", (label) => (kind === "text" ? finish(label, "") : desk.ask(KIND[kind].run, "", (run) => finish(label, run), needed)), needed);
	};
	return [
		head("Yours"),
		...(custom.length ? custom.map((c): Entry => ({ id: c.id, item: c.id, name: c.label, value: KIND[c.kind].name, about: c.run || c.label, act: () => desk.open(ownPage(desk, c.id)), does: "open" })) : [{ id: "nobody", name: "None yet", about: "Make one below. The buttons Atlas brings are under Items." }]),
		head("Make a new one"),
		...(Object.keys(KIND) as Custom["kind"][]).map((kind): Entry => ({ id: `new:${kind}`, name: KIND[kind].name, about: KIND[kind].about, act: () => make(kind), does: "make" })),
	];
}

// ---------- style ----------
function styleTab(desk: Desk): Entry[] {
	const c = desk.config();
	const base = fromPreset(c.preset);
	type Key = "icons" | "bar" | "speed" | "cells" | "margin" | "minWidth" | "minHeight" | "heat" | "motion";
	const set = (key: Key, value: unknown) => desk.edit((x) => void ((x as any)[key] = value));
	const pick = (key: "icons" | "bar" | "speed", name: string, about: string, list: readonly string[], note?: string): Entry => ({ id: key, name, about, note, value: say(c[key]), step: (by) => set(key, round(list, c[key], by)), act: () => set(key, round(list, c[key], 1)), clear: () => set(key, base[key]) });
	const count = (key: "cells" | "margin" | "minWidth" | "minHeight", name: string, about: string, low: number, high: number, by1 = 1): Entry => ({ id: key, name, about, value: `${c[key]}`, step: (by) => set(key, within(c[key] + by * by1, low, high)), clear: () => set(key, base[key]) });
	const flag = (key: "heat" | "motion", name: string, about: string): Entry => ({ id: key, name, about, value: onOff(c[key]), step: () => set(key, !c[key]), act: () => set(key, !c[key]), toggle: () => set(key, !c[key]), clear: () => set(key, base[key]) });
	return [
		head("Icons"),
		pick("icons", "Icon set", "Automatic takes Nerd Font icons where the terminal draws them, and plain signs elsewhere.", ICON_SETS, "Emoji changes the statusline only. If you see boxes or question marks, take Plain signs or ASCII only."),
		head("Bars"),
		pick("bar", "Shape", "How a bar is drawn.", BARS),
		count("cells", "Length", "Cells of a full bar.", 4, 40),
		flag("heat", "Heat colors", "The bar goes from green to red along its length."),
		head("Animation"),
		flag("motion", "Animations", "Off stops all of them, whatever an item says."),
		pick("speed", "Speed", "How fast they play.", SPEEDS),
		head("Room"),
		count("margin", "Margin", "Cells left free at both ends.", 0, 8),
		count("minWidth", "Width for more rows", "In a narrower window only the first row shows.", 20, 240, 5),
		count("minHeight", "Height for more rows", "In a lower window only the first row shows.", 10, 100),
	];
}

// ---------- themes ----------
const SLOTS = { both: "Light and dark", light: "Light only", dark: "Dark only" } as const;
export const slotsOf = (which: "both" | Slot): readonly Slot[] => (which === "both" ? ["light", "dark"] : [which]);
function themesTab(desk: Desk): Entry[] {
	const { slots, themeQuery } = desk.state;
	const inUse = { light: desk.themeIn("light"), dark: desk.themeIn("dark") };
	const found = desk.themes().filter((t) => t.name.toLowerCase().includes(themeQuery.toLowerCase()));
	const list = (name: string, themes: readonly TermTheme[]): Entry[] =>
		themes.length
			? [head(name), ...themes.map((theme): Entry => {
					const uses = (["light", "dark"] as const).filter((s) => inUse[s]?.file === theme.file);
					return { id: theme.file, name: theme.name, theme, value: uses.length === 2 ? "In use" : uses.length ? `In use, ${uses[0]}` : "", ink: "ok", about: desk.hasBratty ? "Enter gives Bratty and Pi these colors." : "Enter gives Pi these colors. There is no Bratty here.", act: () => desk.apply(theme, slotsOf(slots)), does: "apply" };
				})]
			: [];
	const by = desk.bratty().get("theme")?.by;
	const mode = `macOS is in ${desk.now} mode now.`;
	return [
		{ id: "slots", name: "Use it for", value: SLOTS[slots], about: `${mode} Bratty follows macOS at once, Pi from its next start.`, note: by ? `${by} sets Bratty's theme and wins, so change it there.` : desk.hasBratty ? desk.bratty().warnings[0] : undefined, step: (by) => void (desk.state.slots = round(["both", "light", "dark"] as const, slots, by)) },
		{ id: "find", name: "Search", value: themeQuery || `${found.length} themes`, about: "Enter types, Backspace shows all again.", act: () => desk.ask("Search themes", themeQuery, (text) => void (desk.state.themeQuery = text)), does: "type", clear: () => void (desk.state.themeQuery = "") },
		...(desk.canPutBack() ? [{ id: "before", name: "Put back what I had", about: "The Bratty and Pi themes from before the first one picked here.", act: () => desk.putBack(), does: "put back" }] : []),
		...list("Your own", found.filter((t) => t.own)),
		...list("Dark", found.filter((t) => !t.own && t.dark)),
		...list("Light", found.filter((t) => !t.own && !t.dark)),
	];
}

// ---------- terminal ----------
function settingEntry(desk: Desk, s: Setting): Entry {
	const now = desk.bratty().get(s.key);
	const set = (value: string | undefined) => {
		if (now?.by) return desk.say(`${now.by} sets it and loads after Bratty's config, so change it there.`, "warn");
		if (value !== undefined) desk.setBratty(s.key, value);
	};
	const step = (by: By) => {
		if (!s.font) return set(stepped(s, now?.value, by));
		const fonts = desk.fonts();
		if (fonts.length) set(round(fonts, now?.value ?? s.fallback, by));
		else desk.say("The fonts of this Mac are still being read.");
	};
	const type = !s.options;
	return {
		id: s.key, name: s.name, value: s.range || s.font ? now?.value || s.fallback || "Not set" : said(s, now?.value), ink: now?.own ? "text" : "faint",
		about: `${s.about}${now ? (now.own ? "" : now.by ? ` Set in ${now.by}.` : " Set in your Ghostty config.") : " Not set, so this is Bratty's own way."}`,
		note: now?.by ? `${now.by} loads after Bratty's config and wins.` : s.limit,
		step, act: type ? () => desk.ask(`${s.name}${s.range ? `, ${s.range.min} to ${s.range.max}` : ""}`, now?.value ?? s.fallback, (text) => set(text.trim()), (text) => wrong(s, text)) : () => step(1), does: type ? "type" : undefined,
		clear: now?.own ? () => desk.setBratty(s.key, undefined) : undefined,
	};
}
const PI_SETTINGS = [
	{ key: "tuiMode", name: "Screen", about: "Fullscreen has mouse clicks and its own scrolling. Regular leaves both to the terminal.", values: ["fullscreen", "regular"], words: ["Fullscreen", "Regular"] },
	{ key: "fullscreenCopyOnSelect", name: "Copy on select in Pi", about: "Text selected in fullscreen Pi goes to the clipboard at once.", values: [true, false], words: ["On", "Off"] },
	{ key: "fullscreenScrollbar", name: "Scrollbar in Pi", about: "Beside the conversation, in fullscreen.", values: ["auto", "always", "hidden"], words: ["Automatic", "Always", "Hidden"] },
	{ key: "fullscreenWheelScrollLines", name: "Wheel in Pi", about: "Lines for one turn of the wheel, in fullscreen.", values: ["auto", 1, 2, 3, 5, 8], words: ["Automatic", "1", "2", "3", "5", "8"] },
] as const;
function terminalTab(desk: Desk): Entry[] {
	const pi = desk.pi();
	const own = PI_SETTINGS.map((s): Entry => {
		const values = s.values as readonly unknown[];
		const at = values.indexOf(pi[s.key] ?? values[0]);
		const step = (by: By) => desk.setPi(s.key, values[(Math.max(0, at) + by + values.length) % values.length]);
		return { id: s.key, name: s.name, value: s.words[at] ?? String(pi[s.key]), ink: pi[s.key] === undefined ? "faint" : "text", about: s.about, note: "Pi reads it when it starts.", step, act: () => step(1), clear: () => desk.setPi(s.key, undefined) };
	});
	if (!desk.hasBratty) return [head("Bratty"), { id: "nobratty", name: "Not found", about: "There is no Bratty config on this computer, so only Pi's own settings are here." }, head("Pi"), ...own];
	const now = desk.bratty();
	return [
		...[...new Set(SETTINGS.map((s) => s.group))].flatMap((group) => [head(group), ...SETTINGS.filter((s) => s.group === group).map((s) => settingEntry(desk, s))]),
		head("Pi"),
		...own,
		head("Bratty's config file"),
		{ id: "file", name: "Reload Bratty", value: basename(now.file), about: `${now.file}. ${IGNORED}`, act: () => desk.reload(), does: "reload" },
		{ id: "backup", name: "Put the file back", value: now.backup ? "Backup kept" : "No backup yet", about: now.backup ? `From ${backupOf(now.file)}, as it was before Atlas first changed it.` : "Made before the first change here.", note: now.backup ? "Edits you made by hand since then go too." : undefined, ...(now.backup ? { act: () => desk.restore(), does: "put back" } : {}) },
	];
}

export const entriesOf: Record<Tab, (desk: Desk) => Entry[]> = { Layout: layoutTab, Items: itemsTab, Buttons: buttonsTab, Style: styleTab, Themes: themesTab, Terminal: terminalTab };
