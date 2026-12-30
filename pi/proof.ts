// What has no proof: files changed since the last passing check, and what the owner asked for and has not
// marked done. Everything is a custom entry on the session branch, so /resume, /fork and /tree are right.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { relative, resolve } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { framed, FRAME_ROWS } from "./frame.ts";
import { type Ask, lit, type Proof, row, type Row, type Segment, setBoard, space } from "./kit.ts";
import type { Tone } from "./look.ts";
import type { At } from "./pointer.ts";
import { commandsOf, programOf, shellCalls } from "./window-guard.ts";

const SHORTCUT = "ctrl+alt+p"; // no Pi default binds it (docs/keybindings.md)
const ENTRY = "atlas-proof";
const WARNING = "atlas-proof-warning";

// ---------- what counts as a check ----------
const NAMED = /^(t|test|tests|check|checks|lint|typecheck|type-check|tsc|build|compile|gate|verify|validate)([:_-].*)?$/i;
const SCRIPT = /^(test[-_].*|.*[-_.](test|tests|spec)|(run[-_])?(gate|check|checks|verify|lint|tests?|typecheck|build|ci)([-_.].*)?)\.(sh|py|ts|js|mjs|ps1)$/i;
const DIRECT = new Set(["tsc", "tsgo", "eslint", "biome", "vitest", "jest", "mocha", "ava", "pytest", "mypy", "pyright", "shellcheck", "actionlint", "golangci-lint", "xcodebuild", "tox", "nox", "Invoke-Pester"]);
const SUB: Record<string, RegExp> = { cargo: /^(test|build|check|clippy|nextest)$/, go: /^(test|build|vet)$/, swift: /^(test|build)$/, dotnet: /^(test|build)$/, deno: /^(test|check|lint)$/, ruff: /^(check|format)$/, playwright: /^test$/ };
const INTERPRETERS = /^(python[\d.]*|node|bun|sh|bash|zsh|pwsh)$/;

export function isCheck(argv: string[]): boolean {
	const program = argv[0]?.split("/").at(-1) ?? "";
	const args = argv.slice(1);
	if (args.some((a) => /^(--help|--version|--collect-only|--watch)$/.test(a))) return false;
	const words = args.filter((a) => !a.startsWith("-"));
	if (DIRECT.has(program)) return true;
	if (SUB[program]) return SUB[program].test(words[0] ?? "") && (program !== "ruff" || words[0] === "check" || args.includes("--check"));
	if (/^(npm|pnpm|yarn|bun)$/.test(program)) {
		const sub = words[0] === "run" ? words[1] : words[0];
		if (sub && (NAMED.test(sub) || DIRECT.has(sub) || SCRIPT.test(sub.split("/").at(-1)!))) return true;
	}
	if (/^(make|just)$/.test(program)) return !words.length || words.some((w) => NAMED.test(w));
	if (/^(mvn|gradle|gradlew)$/.test(program)) return words.some((w) => NAMED.test(w));
	if (SCRIPT.test(program)) return true;
	if (!INTERPRETERS.test(program)) return false;
	if (args.includes("-n") || args.includes("--check")) return false; // syntax only is not evidence
	if (args[0] === "--test") return true;
	const module = args.indexOf("-m");
	if (module >= 0) return /^(pytest|unittest|mypy|ruff|pyright)$/.test(args[module + 1] ?? "");
	return !args.includes("-c") && !args.includes("-e") && SCRIPT.test(words[0]?.split("/").at(-1) ?? "");
}

/** The check commands in a shell line. `counts` when one's failure would fail the whole line. */
export function checksIn(line: string): { check: string; counts: boolean }[] {
	const commands = commandsOf(line);
	let errexit = false;
	let pipefail = false;
	const flags = commands.map((c) => {
		if (programOf(c) === "set") {
			errexit ||= c.argv.some((a) => /^-[a-z]*e/.test(a));
			pipefail ||= c.argv.includes("pipefail");
		}
		return { errexit, pipefail };
	});
	const passes = (after: string, i: number) => after === "" || after === "&&" || (flags[i]!.errexit && (after === ";" || after === "\n")) || (flags[i]!.pipefail && after === "|");
	return commands.flatMap((c, i) => (isCheck(c.argv) ? [{ check: c.argv.join(" "), counts: commands.slice(i).every((later, j) => passes(later.after, i + j)) }] : []));
}

/** The exit code a shell tool reported; undefined when it only said it failed or nothing. */
function exitCodeOf(event: any, text: string): number | undefined {
	for (const code of [event.structuredContent?.exit_code, event.details?.exitCode, event.details?.exit_code]) if (typeof code === "number") return code;
	const said = /^Exit code: (\d+)/.exec(text)?.[1] ?? /\[exit(?: code)?[: ]+(\d+)\]\s*$/.exec(text)?.[1];
	return said === undefined ? (event.isError ? 1 : undefined) : Number(said);
}

/** The files an edit tool call writes. */
function editedPaths(toolName: string, input: any): string[] {
	const tool = toolName.split("__").at(-1);
	if (tool !== "edit" && tool !== "write" && tool !== "ctx_patch") return [];
	const ops = Array.isArray(input?.ops) ? input.ops : [];
	return [...new Set<string>([input?.path, input?.file_path, ...ops.map((o: any) => o?.path)].filter((p): p is string => typeof p === "string" && p !== ""))];
}

const realOf = (path: string) => {
	try {
		return realpathSync(path);
	} catch {
		return path;
	}
};

// ---------- state, folded from the branch ----------
type Entry =
	| { k: "edit"; path: string }
	| { k: "check"; check: string; result: "pass" | "fail" | "masked"; at: number }
	| { k: "bg"; id: string; check: string; counts: boolean }
	| { k: "bgdone"; id: string; ok: boolean; at: number }
	| { k: "ask"; id: number; text: string; at: number }
	| { k: "done"; id: number; done: boolean };

interface Check {
	check: string;
	result: "pass" | "fail" | "masked";
	at: number;
}
const fresh = () => ({
	/** Every code file changed, and those changed since the last passing check. */
	changed: new Set<string>(),
	pending: new Set<string>(),
	covered: new Set<string>(),
	checks: [] as Check[],
	/** The result of the last check since the last edit. */
	last: undefined as Check | undefined,
	asks: [] as Ask[],
	edits: 0,
	background: new Map<string, { check: string; counts: boolean; edits: number }>(),
});
let state = fresh();

function record(check: Check, stale = false) {
	state.checks = [...state.checks, check].slice(-5);
	// a background pass that started before the latest edit proves nothing about it
	if (check.result === "masked" || (stale && check.result === "pass")) return;
	state.last = check;
	if (check.result !== "pass") return;
	if (state.pending.size) state.covered = state.pending;
	state.pending = new Set();
}

function apply(e: Entry) {
	if (e.k === "edit") {
		state.changed.add(e.path);
		state.pending.add(e.path);
		state.last = undefined;
		state.edits++;
	} else if (e.k === "check") record({ check: e.check, result: e.result, at: e.at });
	else if (e.k === "bg") state.background.set(e.id, { check: e.check, counts: e.counts, edits: state.edits });
	else if (e.k === "bgdone") {
		const started = state.background.get(e.id);
		if (!started) return;
		state.background.delete(e.id);
		record({ check: started.check, result: !e.ok ? "fail" : started.counts ? "pass" : "masked", at: e.at }, started.edits !== state.edits);
	} else if (e.k === "ask") state.asks.push({ id: e.id, text: e.text, at: e.at, done: false });
	else {
		const ask = state.asks.find((a) => a.id === e.id);
		if (ask) ask.done = e.done;
	}
}

function proofNow(): Proof {
	const kind: Proof["state"] = state.last?.result === "fail" && state.changed.size ? "failed" : state.pending.size ? "unproven" : state.changed.size ? "proven" : "clean";
	return { state: kind, files: [...(state.pending.size ? state.pending : state.covered)], check: state.last?.check ?? "" };
}
const publish = () => setBoard({ proof: proofNow(), asks: state.asks.map((a) => ({ ...a })) });

/** The text a "prove it" button sends; undefined when nothing is open. */
export function proofReminder(): string | undefined {
	const files = [...state.pending];
	const asks = state.asks.filter((a) => !a.done);
	const parts: string[] = [];
	if (files.length) parts.push(`${state.last?.result === "fail" ? `The last check failed (${state.last.check}) after changes to` : "No passing check ran since these files changed"}: ${files.join(", ")}. Run the project's checks and show the command and its result.`);
	if (asks.length) parts.push(`Open asks:\n${asks.map((a) => `- ${a.text}`).join("\n")}\nFor each, show the evidence that it is done, or say it is not.`);
	return parts.length ? `Prove it.\n${parts.join("\n")}` : undefined;
}

const BARE = /^(continue|ok(ay)?|yes|yep|y|no|n|go( ahead| on)?|keep going|proceed|thanks|thank you|thx|k)[\s.!]*$/i;

/** True when a reply says the work is finished or passing. */
export function claimsDone(reply: string): boolean {
	if (/^STATUS:\s*(PARTIAL|FAILED|BLOCKED)/m.test(reply)) return false;
	const prose = reply.replace(/```[\s\S]*?```|`[^`\n]*`|^>.*$/gm, " ");
	return prose.split(/(?<=[.!?])\s+|\n/).some((s) => /\b(done|fixed|works|working now|verified|complete|completed|(tests?|checks?) pass(es|ed)?)\b/i.test(s) && !/\b(not|no|never|un\w+|isn't|aren't|wasn't|doesn't|don't|haven't|hasn't|can't|cannot|couldn't|will|would|should|once|until|after|when|if|to be|yet|need\w*)\b|\?\s*$/i.test(s));
}

// ---------- registration ----------
const age = (at: number) => {
	const s = Math.max(0, Math.round((Date.now() - at) / 1000));
	return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m` : s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`;
};

export function registerProof(view: Pick<ExtensionAPI, "on">, pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_PROOF")) return;
	let tuiLib: typeof import("@earendil-works/pi-tui") | undefined;
	let claim = "";
	let marked = 0; // edits already proven when the last mark was set
	let refresh = () => {};
	state = fresh();

	const add = (entry: Entry) => {
		apply(entry);
		pi.appendEntry<Entry>(ENTRY, entry);
		publish();
		refresh();
	};

	const rebuild = async (_event: unknown, ctx: ExtensionContext) => {
		tuiLib ??= await import("@earendil-works/pi-tui").catch(() => undefined);
		state = fresh();
		claim = "";
		try {
			for (const e of ctx.sessionManager.getBranch() as any[]) if (e.type === "custom" && e.customType === ENTRY && e.data) apply(e.data);
		} catch {
			// an unreadable branch starts clean
		}
		marked = proofNow().state === "proven" ? state.edits : 0;
		publish();
	};
	view.on("session_start", rebuild);
	view.on("session_tree", rebuild);

	view.on("input", (event) => {
		const text = event.text.trim();
		// a leading / or ! is a command, not an ask
		if (event.source !== "interactive" || !text || /^[/!]/.test(text) || BARE.test(text)) return;
		add({ k: "ask", id: (state.asks.at(-1)?.id ?? 0) + 1, text: text.split("\n")[0]!.trim().slice(0, 160), at: Date.now() });
	});

	view.on("tool_result", (event: any, ctx) => {
		if (!event.isError) {
			for (const path of editedPaths(event.toolName, event.input)) {
				const real = realOf(resolve(realOf(ctx.cwd), path));
				const root = realOf(ctx.cwd);
				const inside = !relative(root, real).startsWith("..");
				// docs need no check, and a scratch file outside the project is not the work
				if (/\.(md|mdx)$/i.test(real) || (!inside && [tmpdir(), "/tmp", "/private/tmp", "/private/var/folders"].some((t) => real.startsWith(t)))) continue;
				add({ k: "edit", path: inside ? relative(root, real) : real });
			}
		}
		const call = shellCalls(event.toolName, event.input)[0];
		if (!call || call.language !== "shell" || event.input?.background === true) return;
		const found = checksIn(call.command);
		if (!found.length) return;
		const counts = found.some((f) => f.counts);
		const check = (found.find((f) => f.counts) ?? found[0]!).check.slice(0, 200);
		if (event.toolName === "bg_run") {
			const id = event.details?.task?.id;
			if (!event.isError && typeof id === "string") add({ k: "bg", id, check, counts });
			return;
		}
		const said = event.content.map((c: any) => (c.type === "text" ? c.text : "")).join("\n");
		const code = exitCodeOf(event, said);
		// a program this machine does not have checked nothing
		if (code === 127 || (event.isError && /\bcode 127\s*$/.test(said))) return;
		add({ k: "check", check, result: event.isError || (code ?? 0) !== 0 ? "fail" : counts ? "pass" : "masked", at: Date.now() });
	});

	// A mark in /tree on the reply that ends proven work, to go back to; a label the owner set stays. The turns before it
	// only call tools, and /tree does not list those.
	view.on("turn_end", (event: any, ctx) => {
		const proven = proofNow().state === "proven" ? state.edits : 0;
		if (!proven || proven === marked || event.toolResultEntryIds?.length) return;
		marked = proven;
		if (event.messageEntryId && !ctx.sessionManager.getLabel(event.messageEntryId)) pi.setLabel(event.messageEntryId, `checks passed: ${state.last!.check.slice(0, 40)}`);
	});

	view.on("message_end", (event: any) => {
		const m = event.message;
		if (m.role === "custom" && m.customType === "background-task-notification") {
			const task = m.details;
			if (task && state.background.has(task.id) && (task.status === "completed" || task.status === "failed"))
				add({ k: "bgdone", id: task.id, ok: task.status === "completed" && !task.exitCode, at: Date.now() });
			return;
		}
		if (m.role !== "assistant" || m.stopReason !== "stop") return;
		const text = (m.content ?? []).map((c: any) => (c.type === "text" ? c.text : "")).join("\n");
		claim = claimsDone(text) ? text : "";
	});

	// after the reply is in the transcript, so the warning sits under it; the model is told nothing
	view.on("agent_settled", () => {
		const claimed = claim;
		claim = "";
		const { state: kind, files, check } = proofNow();
		if (!claimed || (kind !== "unproven" && kind !== "failed")) return;
		const names = `${files.slice(0, 4).join(", ")}${files.length > 4 ? ` +${files.length - 4} more` : ""}`;
		const missing = kind === "failed" ? `the last check failed: ${check}` : "no passing check since the change";
		pi.appendEntry(WARNING, { text: `Claimed done without proof (${missing}): ${names}` });
	});

	pi.registerEntryRenderer?.<{ text: string }>(WARNING, (entry, _options, theme) => ({
		render(width: number) {
			const text = `! ${entry.data?.text ?? ""}`;
			const cut = tuiLib ? tuiLib.truncateToWidth(text, width) : text.slice(0, width);
			return [theme?.fg ? theme.fg("warning", cut) : cut];
		},
		invalidate() {},
	}));

	async function open(ctx: ExtensionContext) {
		if (ctx.mode !== "tui") return;
		try {
			const { matchesKey, truncateToWidth, visibleWidth } = (tuiLib ??= await import("@earendil-works/pi-tui"));
			await ctx.ui.custom<void>(
				(tui, theme, _keys, done) => {
					let selected = Math.max(0, state.asks.findLastIndex((a) => !a.done));
					let top = 0;
					let drawn: Row[] = [];
					refresh = () => tui.requestRender();

					const toggle = (index: number) => {
						const ask = state.asks[index];
						if (ask) add({ k: "done", id: ask.id, done: !ask.done });
					};
					const move = (step: number) => void (selected = Math.max(0, Math.min(state.asks.length - 1, selected + step)));

					const draw = (width: number): Row[] => {
						const line = (...segments: Segment[]) => row(segments, width, visibleWidth);
						const cut = (text: string, cells: number) => (cells > 1 ? truncateToWidth(text, cells, "…").replace(/\x1b\[[0-9;]*m/g, "") : "");
						const ends = (left: Segment[], right: Segment[]) => line(...left, space(Math.max(1, width - [...left, ...right].reduce((sum, s) => sum + visibleWidth(s.text), 0))), ...right);
						const section = (name: string, note: string, tone: Tone = "sub") => ends([{ text: name, ink: "text", bold: true }], [{ text: note, ink: tone }]);
						const height = Math.floor(tui.terminal.rows * 0.8) - FRAME_ROWS;
						const small = height < 20;
						const proof = proofNow();

						const files = [...(state.pending.size ? state.pending : state.changed)];
						const room = small ? 2 : 5;
						const [verdict, tone]: [string, Tone] = proof.state === "proven" ? ["a check passed since the last edit", "ok"] : proof.state === "failed" ? ["the last check failed", "bad"] : proof.state === "unproven" ? ["no check has passed since these changed", "warn"] : ["nothing changed in this session", "faint"];
						const out: Row[] = [section("Changed files", verdict, tone)];
						for (const file of files.slice(0, files.length > room ? room - 1 : room)) out.push(line({ text: `  ${state.pending.has(file) ? "◐" : "✓"} `, ink: state.pending.has(file) ? "warn" : "ok" }, { text: cut(file, width - 4), ink: "sub" }));
						if (files.length > room) out.push(line({ text: `    ${files.length - room + 1} more`, ink: "faint" }));

						const checks = state.checks.slice(small ? -2 : -4).reverse();
						out.push(line(), section("Checks", checks.length ? "" : "none run yet", "faint"));
						for (const c of checks) {
							const [mark, ink]: [string, Tone] = c.result === "pass" ? ["✓", "ok"] : c.result === "fail" ? ["✕", "bad"] : ["◐", "warn"];
							const note = `${c.result === "masked" ? "its failure would not show, so it does not count  " : ""}${age(c.at)} ago`;
							out.push(ends([{ text: `  ${mark} `, ink }, { text: cut(c.check, width - note.length - 6), ink: "sub" }], [{ text: note, ink: "faint" }]));
						}

						const open = state.asks.filter((a) => !a.done).length;
						out.push(line(), section("What you asked for", state.asks.length ? (open ? `${open} open` : "all done") : "nothing yet", open ? "sub" : "faint"));
						const count = Math.max(1, Math.min(8, state.asks.length, height - out.length - 2));
						selected = Math.max(0, Math.min(selected, state.asks.length - 1));
						top = Math.max(0, Math.min(selected, Math.max(top, selected - count + 1), state.asks.length - count));
						state.asks.slice(top, top + count).forEach((ask, i) => {
							const here = top + i === selected;
							const base = { listed: true, ...(here ? { fill: "s2" } : {}), act: () => { selected = top + i; toggle(selected); } };
							const words = cut(ask.text, width - 5);
							out.push(line({ ...base, text: here ? "▌ " : "  ", ink: "accent" }, { ...base, text: `${ask.done ? "✓" : "○"} `, ink: ask.done ? "ok" : "accent" }, { ...base, text: words, ink: ask.done ? "faint" : "text", strike: ask.done }, { ...base, text: " ".repeat(Math.max(0, width - 4 - visibleWidth(words))) }));
						});
						if (state.asks.length) out.push(line({ text: "    Click one to mark it done or open again.", ink: "faint" }));
						return out;
					};

					return framed(
						{
							render(width: number, at?: At) {
								try {
									return lit((drawn = draw(width)), at);
								} catch {
									return [truncateToWidth("The proof cannot be drawn.", width)];
								}
							},
							handleInput(data: string) {
								if (matchesKey(data, "escape") || matchesKey(data, "q") || matchesKey(data, "ctrl+c")) return done();
								if (matchesKey(data, "up")) move(-1);
								else if (matchesKey(data, "down")) move(1);
								else if (matchesKey(data, "space")) toggle(selected);
								tui.requestRender();
							},
							handleMouse(event: { type: string; button: string; x: number; y: number; wheelDelta?: number }): any {
								if (event.type === "move") return { handled: true, hot: !!drawn[event.y]?.hot(event.x) };
								if (event.type === "wheel") move(Math.sign(event.wheelDelta ?? 0));
								else if (event.type !== "click" || event.button !== "left" || !drawn[event.y]?.click(event.x)) return;
								tui.requestRender();
								return { handled: true };
							},
							invalidate() {},
						},
						theme,
						visibleWidth,
						{ title: "Proof", close: () => done() },
					);
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: "80%", minWidth: 40, maxHeight: "85%", margin: 1 } },
			);
		} catch {
			// cosmetic only
		} finally {
			refresh = () => {};
		}
	}

	pi.registerCommand("proof", { description: "Changed files, the last checks and your open asks", handler: async (_args, ctx) => open(ctx) });
	pi.registerShortcut(SHORTCUT, { description: "Open the proof screen", handler: async (ctx) => open(ctx) });
}
