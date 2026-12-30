// What Atlas learned in this project, and the owner's hand on it: /atlas-learn, ctrl+alt+l or the footer pill.
// Every figure and every decision comes from scripts/atlas_learn.py; this file draws them and passes clicks on. The one
// thing it adds is the owner's own model: asked by a click (or by itself once the owner turned that on), it writes a rule
// for a failure the built-in wordings did not fix. The script checks that rule and puts it on trial like any other.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { execFile } from "node:child_process";
import { statSync } from "node:fs";
import { join } from "node:path";
import { boardRoot } from "../plugins/atlas/omp/board-root.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { pluginRoot } from "../plugins/atlas/omp/plugin-path.ts";
import { framed, FRAME_ROWS } from "./frame.ts";
import { button, type Ink, lit, pill, row, type Row, type Segment, setBoard, space } from "./kit.ts";
import type { At } from "./pointer.ts";
import { stripEscapes } from "./strip-escapes.ts";
import { ownerEnv } from "./owner-proof.ts";

const COMMAND = "atlas-learn";
const SHORTCUT = "ctrl+alt+l"; // no Pi default binds it (docs/keybindings.md)
const ASK_MS = 90_000;

type Arm = [failed: number, sessions: number];
export interface Rule {
	id: string;
	text: string;
	/** proposed: a model wrote it and no session sees it before the owner says yes. */
	state: "proposed" | "trial" | "kept" | "paused" | "dropped";
	/** "do": Atlas starts the command the way that works, instead of saying it. */
	method: string;
	about: string;
	/** everywhere: it holds in all projects, and its id starts with "e:". `projects` had the failure; `spread` says why it is there. */
	scope?: "project" | "everywhere";
	projects?: number;
	spread?: string;
	/** false: it is off in this one project, where it did not help. */
	here?: boolean;
	on: Arm;
	off: Arm;
	/** Since a rule was kept: the sessions that still check it. */
	since: { on: Arm; off: Arm } | null;
	p: number;
	by: string;
	at: number;
	why: string;
	history: { at: number; from: string; to: string; why: string; by: string }[];
}
export interface Failure {
	key: string;
	title: string;
	fix: string;
	failed: number;
	sessions: number;
	recent: number[];
	rule: string;
	stuck: boolean;
	/** The owner dropped its rule: no other wording is tried. */
	closed: boolean;
}
export interface Picture {
	file: string;
	on: boolean;
	trusted: boolean;
	suggest: boolean;
	rules: Rule[];
	failures: Failure[];
	methods: { id: string; what: string; next: number; kept: number; dropped: number }[];
	solved: { at: number; rules: number; sessions: number }[];
	/** What Atlas does differently in this project. `on <id>` and `off <id>` switch one. */
	habits?: { id: string; title: string; why: string; on: boolean }[];
	/** Quick buttons made of requests the owner keeps typing. `drop <id>` and `undo <id>`. */
	buttons?: { id: string; label: string; text: string; moments: Record<string, number>; times: number; everywhere: boolean; on: boolean }[];
}
type Run = (root: string, ...args: string[]) => Promise<string>;

/** The script's output; its refusals (exit 1) are output too. */
const runScript: Run = (root, ...args) =>
	new Promise((resolve, reject) => {
		execFile("python3", [join(pluginRoot(), "scripts/atlas_learn.py"), "--root", root, ...args], { timeout: 15_000, maxBuffer: 8 << 20, env: ownerEnv(root, args) }, (error, out) => {
			const text = String(out).trim();
			if (error && !text) reject(error);
			else resolve(text);
		});
	});

const STATE_INK: Record<Rule["state"], Ink> = { proposed: "cyan", kept: "green", trial: "yellow", paused: "soft", dropped: "red" };
/** One main button where something waits for the owner; red only for what throws a rule away. */
const VERBS: Record<Rule["state"], [verb: string, label: string, ink: Ink][]> = {
	proposed: [["resume", "Try it", "cyan"], ["drop", "Drop", "red"]],
	trial: [["keep", "Keep", "soft"], ["pause", "Pause", "soft"], ["drop", "Drop", "red"]],
	kept: [["resume", "Try again", "soft"], ["pause", "Pause", "soft"], ["drop", "Drop", "red"]],
	paused: [["resume", "Resume", "cyan"], ["keep", "Keep", "soft"], ["drop", "Drop", "red"]],
	dropped: [["resume", "Try again", "soft"], ["keep", "Keep", "soft"]],
};
const TABS = ["This project", "Rules", "Failures", "How it learns"] as const;
const [HERE, RULES, FAILURES, HOW] = [0, 1, 2, 3];
/** A row of the first tab: something Atlas does differently in this project, or a button made of what the owner keeps typing. */
interface Local {
	id: string;
	kind: "habit" | "button";
	title: string;
	why: string;
	on: boolean;
}
const localOf = (pic: Picture): Local[] => [
	...(pic.habits ?? []).map((h) => ({ ...h, kind: "habit" as const })),
	...(pic.buttons ?? []).map((b) => ({ id: b.id, kind: "button" as const, title: `Button "${b.label}"`, why: `You typed it ${b.times} times${b.everywhere ? ", in several projects, so it is in all of them" : " here"}. It sends: ${b.text}`, on: b.on })),
];
const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
const of = ([failed, sessions]: Arm) => (sessions ? `failed in ${failed} of ${sessions}` : "no session yet");
/** One square per session: a red one failed. */
const marks = (failed: readonly unknown[]): Segment[] => failed.map((f) => ({ text: "■ ", ink: f ? "red" : "green" }));
const armMarks = ([failed, sessions]: Arm) => marks(Array.from({ length: Math.min(20, sessions) }, (_, i) => i < Math.round((failed / sessions) * Math.min(20, sessions))));
const day = (at: number) => new Date(at * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" });
/** Code quotes are for the model; a title reads better without. */
const bare = (text: string) => text.replace(/`([^`]+)`/g, "$1");
const sentence = (text: string) => text.replace(/^[a-z]+(?= )/, (word) => (/^(no|nothing|by)$/.test(word) ? word[0]!.toUpperCase() + word.slice(1) : word));

/** What the footer says about it, or undefined when there is nothing to say. */
export function pillOf(pic: Picture | undefined, since: number): { text: string; ink: Ink; news: boolean } | undefined {
	if (!pic?.on) return undefined;
	if (!pic.trusted) return { text: "rules not trusted", ink: "yellow", news: true };
	const moved = pic.rules.find((r) => r.at >= since && r.history.at(-1)?.by === "atlas" && (r.state === "kept" || r.state === "dropped"));
	if (moved) return { text: `rule ${moved.state}`, ink: STATE_INK[moved.state], news: true };
	const count = (state: Rule["state"]) => pic.rules.filter((r) => r.state === state).length;
	if (count("proposed")) return { text: `${plural(count("proposed"), "rule")} to approve`, ink: "cyan", news: true };
	const said = [count("kept") && `${plural(count("kept"), "rule")} learned`, count("trial") && `${plural(count("trial"), "rule")} on trial`].filter(Boolean).join(", ");
	return said ? { text: said, ink: "soft", news: false } : undefined;
}

export function registerLearn(view: Pick<ExtensionAPI, "on">, pi: ExtensionAPI, deps: { run?: Run } = {}) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_LEARN") || knobOff("ATLAS_LEARN")) return;
	const run = deps.run ?? runScript;
	let picture: Picture | undefined;
	let stamp = -1;
	let since = 0;
	let asked = false;
	let opened = false;
	let redraw = () => {};

	const rootOf = (ctx: ExtensionContext) => boardRoot(ctx.cwd, process.env);
	const publish = () => {
		setBoard({ learned: pillOf(picture, since) });
		redraw();
	};
	async function refresh(root: string, always = false) {
		const written = () => {
			try {
				return statSync(picture!.file).mtimeMs;
			} catch {
				return 0; // nothing learned yet
			}
		};
		if (!always && picture && written() === stamp) return;
		picture = JSON.parse(await run(root, "status", "--json"));
		stamp = written();
		publish();
	}

	/** Has the owner's model write a rule for a failure. Returns what came of it, or "" when there was nothing to ask. */
	async function askModel(ctx: ExtensionContext, key = ""): Promise<string> {
		const root = rootOf(ctx);
		const { key: about, prompt } = JSON.parse(await run(root, "ask", ...(key ? ["--key", key] : [])));
		if (!prompt) return "";
		if (!ctx.model) return "No model is selected.";
		const reply = await ctx.modelRegistry
			.streamSimple(ctx.model, { messages: [{ role: "user", content: [{ type: "text", text: prompt }], timestamp: Date.now() }] }, { cacheRetention: "none", reasoning: "low", signal: AbortSignal.timeout(ASK_MS) })
			.result();
		try {
			pi.appendUsage({ kind: "atlas-learn", provider: reply.provider, model: reply.model, usage: reply.usage });
		} catch {
			// the footer's totals only
		}
		if (reply.stopReason === "error" || reply.stopReason === "aborted") return `The model did not answer: ${reply.errorMessage ?? reply.stopReason}`;
		const text = reply.content.map((c) => (c.type === "text" ? c.text : "")).join("").trim();
		const said = await run(root, "propose", "--key", about, "--text", text);
		await refresh(root, true);
		return said === "ok" ? `Your model wrote: ${text}` : `Not used, ${said}`;
	}

	view.on("session_start", async (_event, ctx) => {
		// the SessionStart hook decides on trials just before or after this
		since = Math.floor(Date.now() / 1000) - 60;
		picture = undefined;
		asked = opened = false;
		await refresh(rootOf(ctx));
	});
	view.on("before_agent_start", (_event, ctx) => void refresh(rootOf(ctx)).catch(() => {}));
	view.on("agent_settled", async (_event, ctx) => {
		await refresh(rootOf(ctx));
		if (asked || !picture?.suggest || !picture.trusted || !picture.failures.some((f) => f.stuck)) return;
		asked = true; // once a session: a failure that stays stuck must not cost a call per reply
		void askModel(ctx)
			.then((said) => void (said && ctx.ui.notify(`Atlas learning: ${said}${picture?.rules.some((r) => r.state === "proposed") ? " It waits for your yes in /atlas-learn." : ""}`, "info")))
			.catch(() => {});
	});
	view.on("session_shutdown", () => {
		picture = undefined;
		setBoard({ learned: undefined });
	});

	async function open(ctx: ExtensionContext) {
		if (ctx.mode !== "tui" || opened) return;
		opened = true;
		try {
			const root = rootOf(ctx);
			await refresh(root, true);
			if (pillOf(picture, since)?.news) tab = RULES; // a rule that waits or just moved is what the click was about
			since = Number.POSITIVE_INFINITY; // seen
			publish();
			const { matchesKey, truncateToWidth, visibleWidth, wrapTextWithAnsi } = await import("@earendil-works/pi-tui");
			for (let write = await show(); write; write = await show()) {
				const text = await ctx.ui.input(`A rule for: ${write.title}`, write.fix ? `Use ${write.fix}` : "Say what to do, in one line");
				if (!text?.trim()) continue;
				note = (await run(root, "propose", "--key", write.key, "--text", text, "--by", "owner")).replace(/^ok$/, "Your rule is on trial.");
				await refresh(root, true);
			}

			function show() {
				return ctx.ui.custom<Failure | undefined>(
					(tui, theme, _keys, done) => {
						let top = 0;
						let drawn: Row[] = [];
						let list = { from: 0, count: 0, each: 1 };
						redraw = () => tui.requestRender();

						const items = () => (tab === HERE ? localOf(picture!) : tab === RULES ? picture!.rules : tab === FAILURES ? picture!.failures : []) as (Rule & Failure & Local)[];
						const move = (step: number) => void (selected = Math.max(0, Math.min(items().length - 1, selected + step)));
						const turn = (to: number) => {
							tab = (to + TABS.length) % TABS.length;
							selected = top = 0;
							note = "";
						};
						/** Runs one step at a time and says what came of it. */
						const act = (said: string, step: () => Promise<string>) => {
							if (busy) return;
							busy = true;
							note = said;
							void step()
								.catch((error) => `That did not work: ${error instanceof Error ? error.message : String(error)}`)
								.then(async (result) => {
									note = result;
									await refresh(root, true).catch(() => {});
									busy = false;
									redraw();
								});
						};
						const script = (done: string, ...args: string[]) => act("", async () => (await run(root, ...args)).replace(/^ok$/, done));

						const switchOf = (item: Local): Segment =>
							item.kind === "habit"
								? pill(item.on ? "On" : "Off", item.on ? "green" : "soft", () => script(item.on ? "Off in this project." : "On again.", item.on ? "off" : "on", item.id))
								: pill(item.on ? "Remove" : "Bring it back", item.on ? "red" : "soft", () => script(item.on ? "Removed. It does not come back by itself." : "It is back.", item.on ? "drop" : "undo", item.id));

						const draw = (width: number, at?: At): string[] => {
							const pic = picture!;
							const line = (...segments: Segment[]) => row(segments, width, visibleWidth);
							const fit = (text: string, used = 0) => stripEscapes(truncateToWidth(text, Math.max(0, width - used), "…"));
							const ends = (left: Segment[], right: Segment[]) => line(...left, space(Math.max(1, width - [...left, ...right].reduce((sum, seg) => sum + visibleWidth(seg.text), 0))), ...right);
							const wrapped = (text: string, ink: Ink, most: number) => {
								const all = wrapTextWithAnsi(text, Math.max(1, width - 2));
								return all.slice(0, most).map((t, i) => line({ text: fit(`  ${t.trimEnd()}${i === most - 1 && all.length > most ? "…" : ""}`), ink }));
							};
							const height = Math.max(8, Math.floor(tui.terminal.rows * 0.85) - FRAME_ROWS);
							const counts = [0, pic.rules.length, pic.failures.length, 0];
							const out: Row[] = [
								line(...TABS.flatMap((name, i): Segment[] => [button(`${name}${counts[i] ? ` ${counts[i]}` : ""}`, i === tab ? "main" : "ghost", () => turn(i)), space()])),
								line(),
							];
							const end: Segment[] = [];

							if (!pic.trusted) {
								out.push(...wrapped("The learning file is not as Atlas left it: something else changed it. Its rules are not used until you say so.", "yellow", 4), line());
								for (const r of pic.rules.slice(0, Math.max(0, height - out.length - 3))) out.push(line({ text: fit(`  ${r.state.padEnd(8)}${r.text}`), ink: "soft" }));
								out.push(line(), line(...end, pill("Trust these rules", "cyan", () => script("These rules are in use from the next session.", "trust")), space(), pill("Start over", "red", () => script("Started over.", "reset"))));
							} else if (tab === HOW) {
								out.push(line({ text: "Ways to write a rule", ink: "text", bold: true }, { text: fit("  a way that worked before is drawn more often", 22), ink: "soft" }));
								for (const m of pic.methods) {
									const cells = Math.round(m.next * 20);
									out.push(line({ text: `  ${m.id.padEnd(8)}`, ink: "text", bold: true }, { text: "━".repeat(cells), ink: "green" }, { text: "─".repeat(20 - cells), ink: "line" }, { text: ` ${String(Math.round(m.next * 100)).padStart(3)}% next`, ink: "text" }, { text: `   kept ${m.kept}, dropped ${m.dropped}`, ink: "soft", drop: 1 }, { text: `   ${m.what}`, ink: "soft", drop: 2 }));
								}
								out.push(line(), line({ text: "Solved failures", ink: "text", bold: true }, { text: fit(pic.solved.length ? "  sessions each one took, oldest first" : "  none yet", 17), ink: "soft" }));
								for (const s of pic.solved.slice(-Math.max(1, height - out.length - 10))) out.push(line({ text: `  ${day(s.at)}  ${String(s.sessions).padStart(3)} `, ink: "text" }, { text: "■".repeat(Math.min(30, s.sessions)), ink: "purple" }, { text: s.rules > 1 ? `  ${s.rules} wordings tried` : "", ink: "soft", drop: 1 }));
								out.push(line(), ...wrapped("A rule is kept when it is at least 99.5% likely that the failure is rarer with it, and dropped when 8 sessions on each side show no difference. A kept rule sits out one session in ten so that it stays checked. A rule your model writes is tried only after you say yes to it.", "soft", 4));
								out.push(...tail(line, wrapped), line(...end, pill(`Ask my model by itself: ${pic.suggest ? "on" : "off"}`, pic.suggest ? "green" : "soft", () => script(pic.suggest ? "Your model is asked only when you click." : "At most one short model call a session, only for a failure the built-in wordings did not fix.", "suggest", pic.suggest ? "off" : "on"))));
							} else {
								const all = items();
								move(0);
								const chosen = all[selected];
								const each = tab === HERE ? 3 : 1; // this project: a title with its switch, what it rests on, an empty row
								const about = !chosen ? [] : tab === HERE ? (visibleWidth(chosen.why) > width - 4 ? wrapped(sentence(chosen.why), "soft", 6) : []) : tab === RULES ? ruleDetail(chosen, wrapped, line) : failureDetail(chosen, pic, visibleWidth(chosen.title) + 20 > width, wrapped, line);
								const buttons = !chosen || tab === HERE
									? []
									: tab === RULES
										? [...VERBS[chosen.state], ...(chosen.state === "dropped" && chosen.history.at(-1)!.by === "atlas" ? [["drop", "Stop trying", "red"] as const] : []), ...(chosen.history.at(-1)!.from ? [["undo", "Undo", "soft"] as const] : [])].flatMap(([verb, label, ink]) => [pill(label, ink, () => script("Done.", verb, chosen.id)), space()])
										: chosen.rule
											? [pill("Show its rule", "soft", () => { turn(RULES); selected = pic.rules.findIndex((r) => r.id === chosen.rule); })]
											: [pill("Ask my model for a rule", "cyan", () => act("Asking your model...", () => askModel(ctx, chosen.key))), space(), pill("Write a rule", "soft", () => done(chosen))];
								const said = tail(line, wrapped);
								const room = Math.max(1, Math.floor((height - out.length - about.length - said.length - 2) / each));
								if (!all.length) out.push(...wrapped(tab === HERE ? "Nothing yet: Atlas needs a few sessions here first." : tab === RULES ? "No rules yet. When the same failure comes back in a second session, Atlas writes a rule for it and tries it out." : "No failures seen yet: commands that cannot run, edits and reads that miss, and Stop gate refusals show here.", "soft", 3));
								top = Math.max(0, Math.min(selected, Math.max(top, selected - room + 1), all.length - room));
								const visible = all.slice(top, top + room);
								list = { from: out.length, count: visible.length, each };
								visible.forEach((item, i) => {
									const here = top + i === selected;
									const mark = here ? "▌ " : "  ";
									const ink: Ink = here ? "text" : "soft";
									if (tab === HERE) {
										const flip = switchOf(item);
										out.push(ends([{ text: mark, ink: "accent" }, { text: fit(item.title, 5 + visibleWidth(flip.text)), ink: item.on ? "text" : "soft", bold: here }], [flip]), line({ text: `  ${fit(sentence(item.why), 2)}`, ink: "soft" }), line());
									} else if (tab === RULES) {
										const tag = item.scope === "everywhere" ? "all projects" : "";
										out.push(ends([{ text: mark, ink: "accent" }, { text: item.state.padEnd(10), ink: STATE_INK[(item as Rule).state], bold: here }, { text: fit(bare(item.about), 14 + tag.length), ink, bold: here }], [{ text: tag, ink: "soft", drop: 1 }]));
									}
									else out.push(line({ text: mark, ink: "accent" }, { text: `${item.failed} of ${plural(item.sessions, "session")}`.padEnd(18), ink: "red", bold: here }, { text: fit(bare(item.title), 20), ink, bold: here }));
								});
								if (tab === HERE) {
									out.push(...about, ...(note ? wrapped(note, "yellow", 2) : []));
									if (!about.length && !note && all.length) out.pop(); // the empty row under the last one
								} else out.push(...about, ...said, line(...end, ...buttons));
							}
							drawn = out;
							return lit(out, at);
						};

						const screen = framed(
							{
								render(width: number, at?: At) {
									try {
										return draw(width, at);
									} catch {
										return [truncateToWidth("What was learned cannot be drawn.", width)];
									}
								},
								handleInput(data: string) {
									if (matchesKey(data, "escape") || matchesKey(data, "q") || matchesKey(data, "ctrl+c")) return done(undefined);
									if (matchesKey(data, "up")) move(-1);
									else if (matchesKey(data, "down")) move(1);
									else if (matchesKey(data, "tab") || matchesKey(data, "right")) turn(tab + 1);
									else if (matchesKey(data, "shift+tab") || matchesKey(data, "left")) turn(tab - 1);
									tui.requestRender();
								},
								handleMouse(event: { type: string; button: string; x: number; y: number; wheelDelta?: number }): any {
									if (event.type === "move") return { handled: true, hot: !!drawn[event.y]?.hot(event.x) };
									if (event.type === "wheel") move(Math.sign(event.wheelDelta ?? 0));
									else if (event.type !== "click" || event.button !== "left") return;
									else if (drawn[event.y]?.click(event.x)) {
										// a button in the row
									} else if (event.y >= list.from && event.y < list.from + list.count * list.each) selected = top + Math.floor((event.y - list.from) / list.each);
									else return;
									tui.requestRender();
									return { handled: true };
								},
								invalidate() {},
							},
							theme,
							visibleWidth,
							{ title: "What Atlas learned here", close: () => done(undefined) },
						);
						return screen;
					},
					{ overlay: true, overlayOptions: { anchor: "center", width: "85%", minWidth: 50, maxHeight: "85%", margin: 1 } },
				);
			}
		} catch {
			// cosmetic only
		} finally {
			opened = false;
			redraw = () => {};
		}
	}
	// kept while the screen is closed for the input dialog, and for the next time it opens
	let tab: number = HERE;
	let selected = 0;
	let note = "";
	let busy = false;
	type Line = (...segments: Segment[]) => Row;
	type Wrap = (text: string, ink: Ink, most: number) => Row[];
	/** The row between a screen and its buttons, with what the last click did. */
	const tail = (line: Line, wrapped: Wrap): Row[] => [line(), ...(note ? [...wrapped(note, "yellow", 2), line()] : [])];

	function ruleDetail(r: Rule, wrapped: Wrap, line: Line): Row[] {
		const arm = (name: string, a: Arm): Row => line({ text: `  ${name.padEnd(13)}`, ink: "soft" }, ...armMarks(a), { text: `${a[1] ? " " : ""}${of(a)}`, ink: a[1] ? "text" : "soft" });
		return [
			line(),
			...wrapped(r.text, "text", 3),
			...(r.scope === "everywhere" ? wrapped(`It holds in all your projects: ${r.spread || "it came up in several"}.${r.here === false ? " Off in this one, where it did not help." : ""}${r.method === "do" ? " Atlas starts the command that way by itself." : ""}`, "soft", 2) : r.method === "do" ? wrapped("Atlas starts the command that way by itself.", "soft", 1) : []),
			line(),
			arm("With it", r.on),
			arm("Without it", r.off),
			...(r.since ? [line({ text: `  ${"Since then".padEnd(13)}with it ${of(r.since.on)}, without it ${of(r.since.off)}`, ink: "soft" })] : []),
			line(),
			...r.history.slice(-3).map((h) => line({ text: `  ${day(h.at).padEnd(13)}`, ink: "soft" }, { text: h.to.padEnd(10), ink: STATE_INK[h.to as Rule["state"]] ?? "soft" }, { text: h.why, ink: "soft", drop: 1 })),
		];
	}
	function failureDetail(f: Failure, pic: Picture, cut: boolean, wrapped: Wrap, line: Line): Row[] {
		const rule = pic.rules.find((r) => r.id === f.rule);
		const next = rule ? `Its rule is ${rule.state === "kept" ? "kept" : rule.state === "proposed" ? "waiting for your yes" : "on trial"}: ${rule.text}` : f.closed ? "You dropped its rule, so no other wording is tried." : f.stuck ? "The built-in wordings did not fix this one. Your model can write the next rule from the evidence." : f.failed < 2 ? "A rule is written when it comes back in a second session." : "It has no rule now.";
		return [line(), ...(cut ? wrapped(bare(f.title), "text", 2) : []), line({ text: `  ${"Lately".padEnd(13)}`, ink: "soft" }, ...marks(f.recent)), line(), ...(f.fix ? wrapped(`What worked in its place: ${f.fix}`, "text", 2) : []), ...wrapped(next, "soft", 3)];
	}

	pi.registerCommand(COMMAND, { description: "What Atlas learned here: rules, their evidence, and your say", handler: async (_args, ctx) => open(ctx) });
	pi.registerShortcut(SHORTCUT, { description: "Open the learning screen", handler: async (ctx) => open(ctx) });
}
