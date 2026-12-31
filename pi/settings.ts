// /atlas-settings: the statusline, the colors and the terminal in one dialog, with a live preview.
// Every change is shown and saved at once; Z takes it back. The pages are in settings-pages.ts.
import { existsSync } from "node:fs";
import { dirname } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TuiMouseEvent } from "@earendil-works/pi-tui";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { brattyFile, type BrattyNow, fileStep, inBratty, listFonts, readBratty, reloadBratty, type Reloaded, reloadWords, restoreBratty, saveBratty } from "./bratty.ts";
import { lineFactsNow } from "./footer.ts";
import { framed, FRAME_ROWS } from "./frame.ts";
import { button, lit, type Row, row, type Segment, space } from "./kit.ts";
import { cut, layout, type LineFacts, sampleFacts } from "./line.ts";
import { type LineConfig, lineFile, lineNow, loadLine, readLine, saveLine, useLine } from "./line-config.ts";
import { icon, lead, onSurface, tokens } from "./look.ts";
import type { At } from "./pointer.ts";
import { type Desk, entriesOf, type Entry, openItem, type Page, type Tab, TABS } from "./settings-pages.ts";
import { applyTheme, hadBefore, listThemes, paintPane, putBack, readPair, readPiSettings, savePiSettings, type Slot, slotNow, type TermTheme, themeNamed, themeStep, UNPAINT } from "./themes.ts";

type Tui = Pick<typeof import("@earendil-works/pi-tui"), "visibleWidth" | "wrapTextWithAnsi" | "matchesKey" | "Input">;
export interface Deps {
	tui: Tui;
	rows(): number;
	redraw(): void;
	done(): void;
	ui: { getTheme(name: string): any; setTheme(theme: any): any };
	/** Straight to the terminal: the colors of this pane. */
	write(text: string): void;
	facts?: () => LineFacts | undefined;
	env?: Record<string, string | undefined>;
	reload?: () => Promise<Reloaded>;
	fonts?: () => Promise<string[]>;
	slot?: Slot;
	lineFile?: string;
	tab?: Tab;
}
/** This pane shows colors we painted, because its Bratty could not reload. */
let painting = false;

const WIDTHS = [Infinity, 100, 60, 40];
const HEIGHT = 34;
const message = (error: unknown) => (error instanceof Error ? error.message : String(error));
const nothing = () => {};

/** The session's own figures, with the example's where it has none yet: an item must be seen to be arranged. A plan never gets a price. */
function completed(real: LineFacts, example: LineFacts): LineFacts {
	const out: LineFacts = { ...example, ...Object.fromEntries(Object.entries(real).filter(([, v]) => v !== undefined && v !== "" && v !== 0 && !(Array.isArray(v) && !v.length))) };
	const { usage } = real;
	const meters = example.usage.meters.map((m) => usage.meters.find((x) => x.label === m.label) ?? m);
	if (usage.spend.tokens) return { ...out, usage: { ...usage, meters } };
	const plan = usage.spend.active === "plan";
	const { spend } = example.usage;
	const rows = spend.rows.map((r, i) => ({ ...r, provider: (!i && real.provider) || r.provider, ...(plan ? { cost: 0, label: i ? "" : "plan" } : {}) }));
	return { ...out, usage: { ...example.usage, meters, ...(plan ? { spent: "plan" } : {}), spend: { ...spend, rows, ...(plan ? { active: "plan" as const, cost: 0, label: "plan" } : {}) } } };
}

export function settingsView(deps: Deps) {
	const { visibleWidth, wrapTextWithAnsi, matchesKey, Input } = deps.tui;
	const env = deps.env ?? process.env;
	const reload = deps.reload ?? (() => reloadBratty(env));
	const readFacts = deps.facts ?? lineFactsNow;
	let tab: Tab = deps.tab ?? "Layout";
	let pages: { page: Page; from: string }[] = [];
	let selected = "";
	let entries: Entry[] = [];
	let top = 0;
	let follow = true;
	let wide = 0;
	let across = 0; // the width drawn last
	let sample = !readFacts();
	let said: { words: string; tone?: "ok" | "warn" | "bad" } | undefined;
	let typing: { label: string; input: InstanceType<Tui["Input"]>; wrong?: string } | undefined;
	let drawn: Row[] = [];
	let bratty: BrattyNow | undefined;
	let themes: TermTheme[] | undefined;
	let fonts: string[] = [];
	let tick: ReturnType<typeof setTimeout> | undefined;
	let soon: ReturnType<typeof setTimeout> | undefined;
	let closed = false;
	/** Restoring the file takes a second Enter. */
	let sure = false;
	/** How to take each change back, the newest last. */
	const history: (() => void)[] = [];
	const undoable = (step: () => void) => {
		history.push(step);
		if (history.length > 200) history.shift();
	};
	/** After a change to Bratty's config was taken back. */
	const tookBack = (more = "") => {
		bratty = undefined;
		clearTimeout(soon);
		soon = undefined;
		const theme = painting ? desk.themeIn(desk.now) : undefined;
		if (painting && !theme) {
			deps.write(UNPAINT);
			painting = false;
		}
		void tell(theme, `Taken back. ${more}`);
	};
	const places = new Map<Tab, string>();

	const shut = () => {
		closed = true;
		clearTimeout(tick);
		// a reload that waits for a next step must not be lost with the dialog
		if (soon) {
			clearTimeout(soon);
			soon = undefined;
			void tell();
		}
	};
	const redraw = () => void (closed || deps.redraw());
	const say: Desk["say"] = (words, tone) => {
		said = { words, tone };
		redraw();
	};
	const attempt = (what: () => void) => {
		try {
			what();
		} catch (error) {
			say(`Not saved: ${message(error)}`, "bad");
		}
	};
	const keep = (config: LineConfig) => {
		useLine(config);
		saveLine(config, deps.lineFile);
	};
	async function tell(theme?: TermTheme, before = "") {
		const answer = await reload();
		if (answer === "done") {
			if (painting) deps.write(UNPAINT);
			painting = false;
		} else if (theme && inBratty(env)) {
			deps.write(paintPane(theme));
			painting = true;
		}
		bratty = undefined;
		const now = theme && answer !== "done" && inBratty(env) ? "This pane has the new colors now. For all of Bratty: press Shift+Cmd+, there." : reloadWords[answer];
		if (!closed) say(`${before}${now}`, answer === "done" ? "ok" : "warn");
	}

	const desk: Desk = {
		config: lineNow,
		facts() {
			const example = sampleFacts({ busy: true, runMs: 42_000, tools: 7, session: "my session", optimize: { label: "Optimize", state: "idle", act: nothing }, original: { label: "First words", state: "idle", act: nothing }, toggle: { act: nothing, open: false }, outputs: new Map(lineNow().custom.map((c) => [c.id, c.label])) });
			const real = sample ? undefined : readFacts();
			return real ? completed(real, example) : example;
		},
		edit(change) {
			const before = lineNow();
			const file = deps.lineFile ?? lineFile();
			const there = existsSync(file) ? loadLine(file) : undefined;
			if (there && !there.bad && JSON.stringify(there.config) !== JSON.stringify(before)) {
				useLine(there.config);
				return say("The statusline's file was changed elsewhere and is read again now. Do that once more.", "warn");
			}
			const next = structuredClone(before);
			change(next);
			attempt(() => {
				const made = readLine(next);
				if (JSON.stringify(made) === JSON.stringify(before)) return;
				const { undo } = fileStep(file, () => keep(made));
				undoable(() => {
					undo();
					useLine(before);
					say("Taken back.", "ok");
				});
			});
		},
		say,
		ask(label, value, done, check) {
			const input = new Input({ prompt: "" });
			input.focused = true;
			input.setValue(value);
			const field = { label, input, wrong: undefined as string | undefined };
			input.onSubmit = (text: string) => {
				field.wrong = check?.(text);
				if (field.wrong) return;
				typing = undefined;
				done(text.trim());
			};
			typing = field;
		},
		open(page) {
			pages.push({ page, from: selected });
			selected = "";
			top = 0;
		},
		back() {
			const last = pages.pop();
			if (!last) return;
			selected = last.from;
			follow = true;
		},
		select: (id) => void (selected = id),
		bratty: () => (bratty ??= readBratty(env)),
		hasBratty: inBratty(env) || existsSync(dirname(brattyFile(env))),
		setBratty(key, value) {
			attempt(() => {
				const { done, undo } = fileStep(brattyFile(env), () => saveBratty({ [key]: value }, brattyFile(env)));
				if (!done.changed) return;
				const { backup } = done;
				undoable(() => {
					undo();
					tookBack();
				});
				bratty = undefined;
				if (backup) say(`Your config as it was is kept in ${backup}.`, "ok");
				clearTimeout(soon);
				soon = setTimeout(() => {
					soon = undefined;
					void tell(undefined, backup ? `The old config is kept in ${backup}. ` : "");
				}, 300);
			});
		},
		reload: () => void tell(),
		restore() {
			if (!sure) {
				say("Press Enter again to put the old file back.", "warn");
				sure = true;
				return;
			}
			attempt(() => {
				const { undo } = fileStep(brattyFile(env), () => restoreBratty(brattyFile(env)));
				undoable(() => {
					undo();
					tookBack();
				});
				bratty = undefined;
				void tell(undefined, "The old file is back. ");
			});
		},
		fonts: () => fonts,
		pi() {
			try {
				return readPiSettings();
			} catch {
				return {};
			}
		},
		setPi(key, value) {
			attempt(() => {
				const before = readPiSettings()[key];
				if (before === value) return;
				savePiSettings({ [key]: value });
				undoable(() => {
					if (readPiSettings()[key] !== value) throw new Error(`Pi's ${key} was changed since, so it was left alone`);
					savePiSettings({ [key]: before });
					say("Taken back. Pi uses it from its next start.", "ok");
				});
				say("Saved. Pi uses it from its next start.", "ok");
			});
		},
		themes: () => (themes ??= listThemes(env)),
		themeIn(slot) {
			return themeNamed(desk.themes(), readPair(desk.bratty().get("theme")?.value)[slot]);
		},
		now: deps.slot ?? slotNow(tokens().dark ? "dark" : "light"),
		apply(theme, slots) {
			const by = desk.bratty().get("theme")?.by;
			if (by) return say(`${by} sets Bratty's theme and loads after its config, so change it there.`, "warn");
			attempt(() => {
				const { done, undo } = themeStep(deps.ui, desk.now, env, () => applyTheme(theme, slots, deps.ui, desk.now, env, [...desk.themes()]));
				undoable(() => tookBack(undo() ? "" : "Pi shows its own theme after a restart. "));
				bratty = undefined;
				const words = `${theme.name} is saved.${slots.includes(desk.now) ? "" : ` It shows when macOS is in ${slots[0]} mode.`}${done.shown && !done.live ? " Pi shows it after a restart." : ""} `;
				if (done.bratty) void tell(done.shown, words);
				else say(words.trim(), "ok");
			});
		},
		canPutBack: hadBefore,
		putBack() {
			attempt(() => {
				const { done: live, undo } = themeStep(deps.ui, desk.now, env, () => putBack(deps.ui, desk.now, env));
				undoable(() => tookBack(undo() ? "" : "Pi shows it after a restart. "));
				bratty = undefined;
				if (painting) deps.write(UNPAINT);
				painting = false;
				void tell(undefined, `Your old themes are back.${live ? "" : " Pi shows its own after a restart."} `);
			});
		},
		state: { query: "", themeQuery: "", slots: "both", row: Math.max(0, lineNow().rows.length - 1) },
	};
	void (deps.fonts ?? listFonts)().then((list) => {
		fonts = list;
	});

	const here = () => entries.find((e) => e.id === selected);
	/** Moves the marked item, and the list along with it. */
	const shift = (by: 1 | -1) => {
		here()?.move?.(by);
		follow = true;
	};
	/** The next size that is narrower than the dialog, else the whole width again. */
	const resize = () => {
		const next = WIDTHS.findIndex((w, i) => i > wide && w < across);
		wide = next < 0 ? 0 : next;
	};
	const swap = () => void (sample = !sample);
	const undo = () => {
		const last = history.pop();
		if (!last) return say("Nothing to take back.");
		try {
			last();
		} catch (error) {
			say(`Not taken back: ${message(error)}`, "bad");
		}
	};
	const go = (next: Tab) => {
		places.set(tab, pages[0]?.from ?? selected);
		tab = next;
		pages = [];
		selected = places.get(next) ?? "";
		top = 0;
		follow = true;
		said = undefined;
		bratty = undefined; // the file may have been edited meanwhile
	};
	const turn = (by: number) => go(TABS[(TABS.indexOf(tab) + by + TABS.length) % TABS.length]!);
	const walk = (by: number) => {
		const list = entries.filter((e) => !e.head);
		const at = list.findIndex((e) => e.id === selected);
		selected = list[Math.max(0, Math.min(list.length - 1, at + by))]?.id ?? "";
		follow = true;
		said = undefined;
	};
	const back = () => (pages.length ? desk.back() : deps.done());

	// ---------- drawing ----------
	const fit = (text: string, cells: number) => {
		const shown = cut(text.replace(/[\x00-\x1f\x7f]+/g, " "), cells, visibleWidth);
		return shown + " ".repeat(Math.max(0, cells - visibleWidth(shown)));
	};
	const wrap = (text: string, width: number, most: number) => {
		const lines = text ? wrapTextWithAnsi(text, Math.max(8, width)) : [];
		return lines.length > most ? [...lines.slice(0, most - 1), cut(lines.slice(most - 1).join(" "), width, visibleWidth)] : lines;
	};
	/** A row laid on a color of its own, `width` cells. */
	const on = (r: Row, hex: string, width: number): Row => ({ line: r.line, draw: (at) => onSurface(r.draw(at), hex, width, visibleWidth), click: r.click, hot: r.hot });

	function entryRow(e: Entry, width: number): Row {
		if (e.head) return row([{ text: cut(e.name, width, visibleWidth), ink: "accent", bold: true }], width, visibleWidth);
		const mine = e.id === selected;
		const pick = () => {
			if (!mine) {
				selected = e.id;
				said = undefined;
			} else (e.act ?? e.toggle ?? (e.step && (() => e.step!(1))))?.();
		};
		const base = { listed: true, act: pick, ...(mine ? { fill: "s2" } : {}) };
		const step = (by: 1 | -1): Segment => ({ ...base, text: by < 0 ? "‹ " : " ›", ink: mine ? "accent" : "faint", act: () => { selected = e.id; e.step!(by); } });
		const nameCells = Math.max(8, Math.min(28, Math.floor(width * 0.36)));
		const valueCells = Math.max(6, Math.min(26, width - nameCells - 7));
		const left = width - nameCells - valueCells - 7;
		const color = e.ink ? (e.ink.startsWith("#") || e.ink in tokens() ? e.ink : "sub") : "sub";
		const rest: Segment[] = e.theme && left >= 18
			? [{ ...base, text: "  " }, ...e.theme.palette.slice(1, 7).map((hex) => ({ text: "  ", fill: hex, act: pick })), { ...base, text: fit("", left - 14) }]
			: [{ ...base, text: left > 14 ? `  ${fit(e.about ?? "", left - 2)}` : fit("", left), ink: "faint" }];
		return row([{ ...base, text: mine ? "▌ " : "  ", ink: "accent" }, { ...base, text: fit(e.name, nameCells), ink: "text", bold: mine }, { ...base, text: " " }, e.step ? step(-1) : { ...base, text: "  " }, { ...base, text: fit(e.value ?? "", valueCells), ink: color }, e.step ? step(1) : { ...base, text: "  " }, ...rest], width, visibleWidth);
	}
	/** A few lines as they would look in the theme. */
	function themeSample(t: TermTheme, width: number, most: number): Row[] {
		const [, red, green, yellow, blue, violet, cyan] = t.palette as [string, string, string, string, string, string, string];
		const line = (...parts: [string, string, string?][]) => on(row([space(), ...parts.map(([text, ink, fill]) => ({ text, ink, ...(fill ? { fill } : {}) }))], width, visibleWidth), t.bg, width);
		return [
			line(["~/my-project ", blue], ["main ", violet], ["$ ", green], ["git diff", t.fg], [" ", t.bg, t.cursor]),
			line(["const ", violet], ["total ", t.fg], ["= ", cyan], ["sum", blue], ["(", t.fg], ['"billed"', green], [") ", t.fg], ["// a comment", t.palette[8]!]),
			line(["- old line  ", red], ["+ new line  ", green], ["warning  ", yellow], [" selected ", t.selected, t.selection]),
			line(...t.palette.slice(0, 16).map((hex): [string, string, string] => ["  ", hex, hex])),
		].slice(0, most);
	}
	function draw(width: number, pointer?: At): string[] {
		const line = (...segments: Segment[]) => row(segments, width, visibleWidth);
		const total = Math.max(9, Math.min(HEIGHT, Math.floor(deps.rows() * 0.85) - FRAME_ROWS));
		const low = total < 18;
		const page = pages.at(-1)?.page;
		entries = page ? page.entries() : entriesOf[tab](desk);
		const can = entries.filter((e) => !e.head);
		if (!can.some((e) => e.id === selected)) selected = can[0]?.id ?? "";
		const now = here();

		// tabs
		const tabs = TABS.flatMap((t) => [button(t, t === tab ? "main" : "ghost", () => go(t)), space()]);
		const room = tabs.reduce((sum, s) => sum + visibleWidth(s.text), 0) <= width;
		const rows: Row[] = [
			room ? line(...tabs) : line(button(icon("open") ? "‹" : "<", "plain", () => turn(-1)), { text: ` ${tab}, ${TABS.indexOf(tab) + 1} of ${TABS.length} `, ink: "text", bold: true }, button("›", "plain", () => turn(1))),
			...(low ? [] : [line()]),
		];

		// preview
		clearTimeout(tick);
		const most = Math.max(1, Math.min(10, Math.floor(total / 4)));
		const theme = tab === "Themes" ? (now?.theme ?? desk.themeIn(desk.now)) : undefined;
		if (tab === "Themes") {
			if (theme) {
				if (!low) rows.push(line({ text: "Preview", ink: "sub", bold: true }, { text: `  ${theme.name}`, ink: "faint", drop: 1 }));
				rows.push(...themeSample(theme, width, low ? 1 : 4));
			}
		} else if (tab !== "Terminal") {
			across = width;
			const cells = Math.min(width, WIDTHS[wide]!);
			const shown = layout(lineNow(), desk.facts(), cells, visibleWidth, {
				tall: true, mark: now?.item,
				pick(id) {
					const found = lineNow().rows.findIndex((r) => r.items.some((i) => i.id === id && !i.hide));
					if (tab !== "Layout") go("Layout");
					pages = [];
					selected = `${found}:${id}`;
					openItem(desk, id, found);
				},
			});
			const widths = WIDTHS.filter((w) => w < width).length + 1;
			if (!low)
				// W and S do the same where the buttons have no room
				rows.push(line({ text: "Preview", ink: "sub", bold: true }, { text: `  ${cells} cells  `, ink: "faint", drop: 2 }, ...(widths > 1 ? [button("Width", "ghost", resize, 1), { text: " W  ", ink: "faint", drop: 3 }] : []), button(sample ? "Sample figures" : "This session", "ghost", swap, 1), { text: " S", ink: "faint", drop: 3 }, ...(sample ? [] : [{ text: "   examples where empty", ink: "faint", drop: 4 }])));
			const over = shown.rows.length - most;
			rows.push(...(shown.rows.length ? shown.rows.slice(0, most).map((r) => on(r, tokens().bg, cells)) : [on(line({ text: " Nothing is shown", ink: "faint" }), tokens().bg, cells)]));
			if (over > 0 && !low) rows.push(line({ text: `${over} more ${over === 1 ? "row" : "rows"} below, in a taller window`, ink: "faint" }));
			if (shown.moving && !closed) (tick = setTimeout(redraw, 100)).unref?.();
		}
		if (!low && tab !== "Terminal") rows.push(line());
		if (page) rows.push(line(button(`${lead("history")}Back`, "plain", desk.back), space(), { text: cut(page.title, Math.max(4, width - 14), visibleWidth), ink: "text", bold: true }));

		// foot
		const foot: Row[] = [];
		if (typing) {
			const { input, label, wrong } = typing;
			const field = (input.render(Math.max(4, width - 2))[0] ?? "").replace(/\n/g, " ");
			foot.push(line({ text: cut(label, width, visibleWidth), ink: "text", bold: true }));
			foot.push({ line: field, draw: () => onSurface(` ${field}`, tokens().s3, width, visibleWidth), click: () => false, hot: () => false });
			foot.push(line(button("Save", "main", () => input.onSubmit?.(input.getValue()), 1), { text: " Enter  ", ink: "faint", drop: 2 }, button("Cancel", "ghost", () => void (typing = undefined), 1), { text: " Escape  ", ink: "faint", drop: 2 }, { text: wrong ?? "", ink: "bad" }));
		} else {
			const words = said ? wrap(said.words, width, low ? 1 : 3).map((text) => line({ text, ink: said!.tone ?? "text" })) : [
				...wrap(now?.about ?? "", width, low ? 1 : 2).map((text) => line({ text, ink: "sub" })),
				...(now?.note && !low ? wrap(now.note, width, 1).map((text) => line({ text, ink: "warn" })) : []),
			];
			foot.push(...words);
			while (foot.length < (low ? 1 : 3)) foot.push(line());
			// every key has its button; where there is no room the names of the keys go first, then the lesser buttons
			const key = (text: string): Segment => ({ text: ` ${text}  `, ink: "faint", drop: 5 });
			const does = now?.does ?? "change";
			foot.push(line(
				...(now?.act ? [button(does[0]!.toUpperCase() + does.slice(1), "main", now.act), key("Enter")] : []),
				...(now?.toggle ? [button("On/off", "ghost", now.toggle, 2), key("Space")] : []),
				...(now?.move ? [button("Up", "ghost", () => shift(-1), 1), button("Down", "ghost", () => shift(1), 1), key("Shift+arrows")] : []),
				...(now?.clear ? [button("Default", "ghost", now.clear, 2), key("Backspace")] : []),
				...(history.length ? [button("Undo", "ghost", undo), key("Z")] : []),
				{ text: "Left/Right change   Tab next page".slice(now?.step ? 0 : 20), ink: "faint", drop: 6 },
			));
		}

		// list
		const height = Math.max(2, total - rows.length - foot.length - (low ? 0 : 1));
		const at = entries.findIndex((e) => e.id === selected);
		if (follow) {
			// the title over the first entry stays on screen with it
			const from = entries[at - 1]?.head ? at - 1 : at;
			if (from < top) top = from;
			if (at >= top + height) top = at - height + 1;
			follow = false;
		}
		top = Math.max(0, Math.min(top, entries.length - height));
		const list = entries.slice(top, top + height).map((e) => entryRow(e, width));
		while (list.length < height) list.push(line());
		const more = entries.length > height ? `${Math.min(entries.length, top + height)} of ${entries.length}${top + height < entries.length ? ", more below" : ""}` : "";
		drawn = [...rows, ...list, ...(low ? [] : [line({ text: more, ink: "faint" })]), ...foot];
		return lit(drawn, pointer);
	}

	return {
		render: draw,
		handleInput(data: string) {
			const is = (key: Parameters<Tui["matchesKey"]>[1]) => matchesKey(data, key);
			if (typing) {
				if (is("escape") || is("ctrl+c")) typing = undefined;
				else typing.input.handleInput(data);
				return redraw();
			}
			if (!entries.length) draw(80);
			const now = here();
			const armed = sure;
			sure = false;
			if (is("ctrl+c")) return deps.done();
			if (is("escape")) back();
			else if (is("tab")) turn(1);
			else if (is("shift+tab")) turn(-1);
			else if (is("shift+up")) shift(-1);
			else if (is("shift+down")) shift(1);
			else if (is("up")) walk(-1);
			else if (is("down")) walk(1);
			else if (is("pageUp")) walk(-10);
			else if (is("pageDown")) walk(10);
			else if (is("home")) walk(-Infinity);
			else if (is("end")) walk(Infinity);
			else if (is("left")) now?.step?.(-1);
			else if (is("right")) now?.step?.(1);
			else if (is("space")) now?.toggle?.();
			else if (is("backspace") || is("delete")) now?.clear?.();
			else if (is("enter")) {
				sure = armed;
				now?.act?.();
				if (armed) sure = false;
			} else if (is("z") || is("shift+z")) undo();
			else if (is("w") || is("shift+w")) resize();
			else if (is("s") || is("shift+s")) swap();
			redraw();
		},
		handleMouse(event: TuiMouseEvent): any {
			const hot = !!drawn[event.y]?.hot(event.x);
			if (event.type === "move") return { handled: true, hot };
			if (event.type === "wheel") top += event.wheelDelta ?? 0;
			else if (event.button !== "left" || !hot || (typing && event.y < drawn.length - 1)) return; // an open field takes only its own two buttons
			else if (event.type === "press") return { handled: true };
			else if (event.type !== "click" || (event.clickCount ?? 1) > 1) return;
			else {
				const armed = sure;
				drawn[event.y]!.click(event.x);
				if (armed) sure = false; // the second click confirms, or was for something else
			}
			deps.redraw();
			return { handled: true };
		},
		invalidate() {},
		dispose: shut,
	};
}

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
export function registerSettings(view: View, pi: ExtensionAPI) {
	if (knobOff("ATLAS_PI_SETTINGS")) return;
	let write: ((text: string) => void) | undefined;
	pi.registerCommand("atlas-settings", {
		description: "Statusline, themes and terminal settings, with a live preview",
		handler: async (args, ctx) => {
			if (ctx.mode !== "tui") return;
			const tui = await import("@earendil-works/pi-tui");
			const tab = TABS.find((t) => t.toLowerCase() === args.trim().toLowerCase());
			await ctx.ui.custom<void>(
				(screen, theme, _keys, done) => {
					write = (text) => screen.terminal.write(text);
					const inner = settingsView({ tui, tab, rows: () => screen.terminal.rows, redraw: () => screen.requestRender(), done: () => done(undefined), ui: ctx.ui, write });
					return framed(inner, theme, tui.visibleWidth, { title: "Atlas settings", close: () => done(undefined) });
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: "86%", minWidth: 40, maxHeight: "90%", margin: 1 } },
			);
		},
	});
	view.on("session_shutdown", () => {
		if (painting) write?.(UNPAINT);
		painting = false;
	});
}
