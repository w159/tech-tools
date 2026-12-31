// Runs every hook the plugins ship (their hooks.json) on Pi's events, with Claude Code shaped payloads.
// Event names, payloads and return shapes: pi-coding-agent 1.11.0 dist/core/extensions/types.d.ts and
// docs/extensions.md (https://unpkg.com/@earendil-works/pi-coding-agent@1.11.0/).
import type { ExtensionAPI, ExtensionContext, ToolResultEvent } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { join } from "node:path";
import { recordFault } from "../plugins/atlas/omp/fault-log.ts";
import { LOOP } from "../plugins/atlas/omp/loop.ts";
import { unfinishedRuns } from "./agents.ts";
import { leadEnded, leadStarted } from "./child.ts";
import { claudeCall, claudeError, claudePrompt, filledIn, filledReceipts, gatedCall, NAMES, pinWorkflow, PLUGINS, readJson, readPath, skillReceipts, skillsRead } from "./claude-shape.ts";
import { pruneTranscripts, RAN, Transcript, TYPED, type Typed } from "./transcript.ts";
import { jobsOf } from "./jobs.ts";
import { noticeOf } from "./notices.ts";

interface Hook {
	root: string;
	matcher?: string;
	command: string;
	timeout?: number;
	async?: boolean;
}

/** Event name to hooks, read from each plugin's hooks.json: the one wiring list every harness shares. */
function loadHooks(plugins: string) {
	const events: Record<string, Hook[]> = {};
	for (const name of NAMES) {
		const root = join(plugins, name);
		for (const [event, groups] of Object.entries<any[]>(readJson(join(root, "hooks", "hooks.json")).hooks ?? {}))
			for (const group of groups)
				for (const hook of group.hooks) (events[event] ??= []).push({ ...hook, matcher: group.matcher, root });
	}
	return events;
}

const matches = (matcher: string | undefined, tool: string) => !matcher || matcher === "*" || new RegExp(`^(?:${matcher})$`).test(tool);

/** Claude Code overrides a Stop hook that blocked this many times in a row; Atlas's own gate gives up at 3. */
const STOP_BLOCKS = 8;

interface Output {
	deny?: string;
	/** The hook wants the owner's word (Claude's permission prompt), not a refusal. */
	ask?: string;
	block?: string;
	context?: string;
	message?: string;
	updated?: Record<string, unknown>;
}

/** Claude's Stop payload names the jobs still running. */
const backgroundTasks = (ctx: ExtensionContext) =>
	jobsOf(ctx.cwd, ctx.sessionManager.getSessionId())
		.filter((job) => job.state === "running")
		.map((job) => ({ id: job.id, type: job.isAgent ? "subagent" : "shell", status: "running", description: job.name }));

/** The hooks print the team command as Claude runs it; a Pi lead's workers must be Pi. */
const forPi = (text?: string) => text?.replace(/(atlas_mux\.py["']? spawn-team)(?! --harness)/g, "$1 --harness pi");

/** Runs one hook. A crash, timeout or unreadable output allows and leaves a row in the fault log the doctor reads;
 * only an explicit decision stops anything. */
function run({ root, command, timeout = 60 }: Hook, payload: Record<string, unknown> & { cwd: string }) {
	return new Promise<Output>((done) => {
		let stdout = "";
		let stderr = "";
		let timedOut = false;
		const broken = (type: string, error: string) => {
			if (!timedOut) recordFault(command.replaceAll(/["']|\$\{?CLAUDE_PLUGIN_ROOT\}?\//g, ""), error, type, payload.cwd);
			done({});
		};
		// detached: a timeout must kill the shell's whole process group, or a child keeps the pipe open
		const child = spawn(command, {
			shell: true,
			detached: true,
			cwd: payload.cwd,
			env: { ...process.env, CLAUDE_PLUGIN_ROOT: root, ATLAS_HARNESS: "pi" },
		});
		const timer = setTimeout(() => {
			try {
				process.kill(-child.pid!, "SIGKILL");
			} catch {}
			broken("HookTimeout", `no answer in ${timeout} s`);
			timedOut = true; // the killed child closes too
		}, timeout * 1000);
		child.stdout.on("data", (chunk) => (stdout += chunk));
		child.stderr.on("data", (chunk) => (stderr += chunk));
		child.stdin.on("error", () => {});
		child.on("error", (error) => broken("HookStart", String(error)));
		child.on("close", (code) => {
			clearTimeout(timer);
			// Exit 2 is Claude's block signal. Python also exits 2 when it cannot open the script: a crash.
			if (code === 2 && stderr.trim() && !stderr.includes("can't open file")) return done({ deny: stderr.trim(), block: stderr.trim() });
			if (code !== 0) return broken("HookExit", `exit ${code}: ${stderr.trim().slice(-400)}`);
			if (!stdout.trim()) return done({});
			// Claude takes plain text of these two events as context. The doctor's warning is for the owner too.
			if (/^(SessionStart|UserPromptSubmit)$/.test(String(payload.hook_event_name)) && !stdout.trimStart().startsWith("{"))
				return done({ context: stdout.trim(), message: /^ATLAS-DOCTOR WARNING.*$/m.exec(stdout)?.[0] });
			try {
				const out = JSON.parse(stdout);
				const specific = out.hookSpecificOutput ?? {};
				const decided = specific.permissionDecision;
				const block = out.decision === "block" ? String(out.reason || "Blocked by a hook") : undefined;
				const why = String(specific.permissionDecisionReason || "Blocked by a hook");
				done({
					deny: decided === "deny" ? why : block,
					ask: decided === "ask" ? why : undefined,
					block,
					context: specific.additionalContext,
					message: out.systemMessage?.replaceAll("/atlas:", "/skill:"), // how Pi names a skill
					updated: specific.updatedInput,
				});
			} catch {
				broken("HookOutput", `unreadable output: ${stdout.trim().slice(0, 200)}`);
			}
		});
		child.stdin.end(JSON.stringify(payload));
	});
}

/** A failed call is reported with its error; an Escape is not a failing run: phase_gate.py skips interrupted failures. */
function outcomeOf(event: ToolResultEvent, response: string, ctx: ExtensionContext) {
	const interrupted = Boolean(ctx.signal?.aborted) || /(?:Command|Operation) aborted\s*$/.test(response);
	return event.isError ? { error: claudeError(event.toolName, response), is_interrupt: interrupted } : { tool_response: response };
}

/** The hooks around a tool call and nothing else, for an agent another package runs (child.ts): its reply is that
 * package's data, so no session context, no Stop gate and no lead bookkeeping. */
export function registerGates(pi: ExtensionAPI, plugins = PLUGINS) {
	// session_shutdown: a child's handler only drops its transcript copy (see below)
	const on = (event: string, handler: any) => /^(tool_(call|result)|session_shutdown)$/.test(event) && pi.on(event as "tool_call", handler);
	registerHooks({ on } as unknown as ExtensionAPI, plugins, true);
}

export function registerHooks(pi: ExtensionAPI, plugins = PLUGINS, child = false) {
	const hooks = loadHooks(plugins);
	// A worker is a child `pi -p` (agents.ts): Claude's subagent, so it gets the subagent lifecycle events.
	const worker = child || Boolean(process.env.ATLAS_PI_WORKER);
	// Pi cannot add context when a call starts, so hold it until that call's result.
	const pending = new Map<string, string[]>();
	let asked: string[] = []; // UserPromptSubmit context waiting to reach the model
	let boot: string[] = [];
	let sentBack = 0; // Stop hooks that sent this prompt's reply back; above 0 is Claude's stop_hook_active
	const transcript = new Transcript(plugins);
	/** False when no tool of this session can reach claude-mem, so no gate asks for a search that cannot be made. Its MCP
	 * tools are called by name, from a codemode script or once tool_search has found them; without Pi's MCP support neither is there. */
	const canRecall = () => {
		try {
			return pi.getActiveTools().some((name) => /^(?:codemode|tool_search|mcp)$|claude[-_]mem/.test(name));
		} catch {
			return true; // not known: the gate decides by itself
		}
	};

	const hookEntry = (customType: string, content: string, display: boolean) => ({ type: "custom_message" as const, customType, content, display });
	/** Context from a message sent mid-run that no tool result has carried yet; emptied by whoever takes it. */
	const steered = () => (asked.length ? [hookEntry("atlas-hooks", asked.splice(0).join("\n"), false)] : []);

	/** One session id for every event. Workers report under the lead's, as Claude subagents do. */
	function session(ctx: ExtensionContext) {
		const own = ctx.sessionManager.getSessionId();
		const session_id = (worker && process.env.ATLAS_LEAD_SESSION) || own;
		if (!worker) process.env.ATLAS_LEAD_SESSION = own; // inherited by the workers this process spawns
		// Set by whoever started this worker (agents.ts, atlas_mux.py). The report gate, the verifier's credit in the phase
		// ledger and the channel's member list all go by it, as they do for a Claude subagent.
		const agent: { agent_id?: string; agent_type?: string; agent_name?: string } = worker
			? { agent_id: own, agent_type: child ? "pi-package" : process.env.ATLAS_PI_AGENT, agent_name: (!child && process.env.ATLAS_PI_NAME) || undefined }
			: {};
		const transcript_path = transcript.sync(ctx.sessionManager.getBranch(), { session: session_id, cwd: ctx.cwd, agent: agent.agent_id });
		// The git guard refuses writes to both files: the owner's approvals are read from the first, made from the second.
		return { session_id, ...agent, transcript_path, session_file: ctx.sessionManager.getSessionFile() };
	}

	async function fire(event: string, ctx: ExtensionContext, extra: Record<string, unknown> = {}, subject = "") {
		const payload = { hook_event_name: event, ...session(ctx), cwd: ctx.cwd, ...extra };
		const runs = (hooks[event] ?? []).filter((h) => matches(h.matcher, subject));
		// async hooks (format after edit) never hold the event up
		for (const hook of runs.filter((h) => h.async)) void run(hook, payload);
		const outputs = (await Promise.all(runs.filter((h) => !h.async).map((h) => run(h, payload)))).map((o) => ({
			...o,
			deny: forPi(o.deny),
			ask: forPi(o.ask),
			block: forPi(o.block),
			context: forPi(o.context),
		}));
		if (ctx.hasUI) for (const o of outputs) {
			const said = o.message && noticeOf(o.message);
			if (said) ctx.ui.notify(said, "info");
		}
		return outputs;
	}
	const contexts = (outputs: Output[]) => outputs.flatMap((o) => o.context ?? []);

	pi.on("session_start", async (event, ctx) => {
		// Claude's SessionStart sources: startup, clear, resume.
		const source = event.reason === "startup" ? "startup" : event.reason === "new" ? "clear" : "resume";
		boot = contexts(await fire(worker ? "SubagentStart" : "SessionStart", ctx, { source, model: ctx.model?.id }));
		leadStarted(ctx.sessionManager.getSessionId()); // a worker too: agents its packages run inside it are children
		if (worker) return;
		try {
			pruneTranscripts();
			const cut = unfinishedRuns(ctx.cwd, ctx.sessionManager);
			if (cut) boot.push(cut);
		} catch {
			// housekeeping only
		}
	});

	// `input` carries what was typed (before skill and template expansion) and says who sent it. An extension's
	// sendUserMessage and a worker's brief are not the owner speaking.
	pi.on("input", async (event, ctx) => {
		if (worker || event.source === "extension") return;
		if (!event.streamingBehavior) asked = [];
		pi.appendEntry<Typed>(TYPED, { text: event.text, queued: Boolean(event.streamingBehavior) });
		asked.push(...contexts(await fire("UserPromptSubmit", ctx, { prompt: claudePrompt(event.text, plugins) })));
	});

	pi.on("before_agent_start", async (event, ctx) => {
		if (event.messageType === "user") sentBack = 0;
		// A loop's round is a turn of its own like a typed one, but is never recorded as the owner's words.
		else if (event.message.customType === LOOP) {
			sentBack = 0;
			asked.push(...contexts(await fire("UserPromptSubmit", ctx, { prompt: String(event.message.content) })));
		}
		const text = [...boot, ...asked.splice(0)].join("\n");
		// sections, not a returned systemPrompt: Pi patches only what changed (docs/extensions.md)
		if (text) event.systemPromptOptions.sections.atlas_hooks = text;
	});

	pi.on("tool_call", async (event, ctx) => {
		const input = event.input as Record<string, unknown>;
		const unchecked = event.toolName === "workflow" && pinWorkflow(input, ctx.cwd);
		if (unchecked) return { block: true, reason: unchecked };
		const call = gatedCall(event.toolName, input, ctx.cwd, plugins);
		const parent = event.parentToolCallId;
		const outputs = await fire("PreToolUse", ctx, { ...call, ...scriptOf(event), tool_use_id: event.toolCallId, ...(canRecall() ? {} : { recall_route: false }) }, call.tool_name);
		const context = contexts(outputs);
		// Pi fires no tool_result for a blocked call: the other hooks' context goes with the refusal, or, for a call a
		// script made, up to the script's own result (the script may swallow the reason).
		const refuse = (why: string) => {
			if (parent && context.length) pending.set(parent, [...(pending.get(parent) ?? []), ...context]);
			return { block: true, reason: parent ? why : [why, ...context].join("\n\n") };
		};
		const deny = outputs.find((o) => o.deny)?.deny;
		if (deny) return refuse(deny);
		// Claude shows its permission prompt here. Without a person to ask (print mode, a worker) the answer is no.
		const ask = outputs.find((o) => o.ask)?.ask;
		if (ask && !(ctx.hasUI && (await ctx.ui.confirm("Atlas needs your yes", ask)))) return refuse(ask);
		// The dispatch hook rewrites the brief (name, report line, channel). Pi takes that by mutating input.
		const updated = outputs.find((o) => o.updated)?.updated;
		const brief = updated?.prompt;
		// A command this machine cannot run, started the way that works here (scripts/atlas_habits.py).
		if (event.toolName === "bash" && typeof updated?.command === "string") {
			input.command = updated.command;
			try {
				transcript.correct(event.toolCallId, updated.command);
				pi.appendEntry(RAN, { id: event.toolCallId, command: updated.command });
			} catch {
				// the record then shows what was typed
			}
		}
		// A resumed run keeps the brief it was started with, and atlas_agent refuses a resume that carries one.
		if (event.toolName === "atlas_agent" && typeof brief === "string" && !input.resume) input.task = brief;
		if (context.length) pending.set(event.toolCallId, context);
	});

	/** The tripwire counts every call one script makes as a single inline op; all other gates see each call. */
	const scriptOf = ({ parentToolCallId }: { parentToolCallId?: string }) => (parentToolCallId ? { script_call_id: parentToolCallId } : {});

	// Calls a codemode script (or any tool) makes come through both handlers too, with parentToolCallId set
	// (agent-session.js beforeToolCall; docs/extensions.md "Calling Other Tools"), so every gate holds for them.

	/** The result text the hooks read. */
	async function fullResponse(event: ToolResultEvent) {
		// Imported late so a broken truncate.ts never takes the gates with it. Hooks read the whole text, not the model's cut one.
		const full = await import("./truncate.ts").then((m) => m.takeFullText(event.toolCallId), () => undefined);
		if (full !== undefined) transcript.fullResults.set(event.toolCallId, full);
		return full ?? event.content.map((c) => (c.type === "text" ? c.text : "")).join("\n");
	}

	/** A skill is loaded by reading its file, so that read also fires the Skill hooks, once per skill. */
	async function skillOutputs(event: ToolResultEvent, ctx: ExtensionContext) {
		if (event.isError) return [];
		const outputs: Output[] = [];
		for (const [i, skill] of skillsRead(event.toolName, event.input as Record<string, unknown>, ctx.cwd, event.details, plugins).entries())
			outputs.push(...(await fire("PostToolUse", ctx, { tool_name: "Skill", tool_input: { skill }, tool_response: "", tool_use_id: `${event.toolCallId}-skill${i || ""}` }, "Skill")));
		return outputs;
	}

	async function postOutputs(event: ToolResultEvent, ctx: ExtensionContext, response: string) {
		const call = claudeCall(event.toolName, event.input as Record<string, unknown>, ctx.cwd, plugins);
		const extra = outcomeOf(event, response, ctx);
		if (event.parentToolCallId) transcript.nestedArgs.set(event.toolCallId, event.input as Record<string, unknown>);
		const name = event.isError ? "PostToolUseFailure" : "PostToolUse";
		const outputs: Output[] = await fire(name, ctx, { ...call, ...extra, ...scriptOf(event), tool_use_id: event.toolCallId }, call.tool_name);
		outputs.push(...(await skillOutputs(event, ctx)));
		return outputs;
	}

	/** Everything owed to this result: held context, mid-run messages (top-level calls only) and what the hooks just said. */
	function takeContext(event: ToolResultEvent, outputs: Output[]) {
		const steering = event.parentToolCallId ? [] : asked.splice(0);
		const context = [...(pending.get(event.toolCallId) ?? []), ...steering, ...contexts(outputs), ...outputs.flatMap((o) => o.block ?? [])];
		pending.delete(event.toolCallId);
		return context;
	}

	// A nested result goes to the calling script, never to the model: its context rides up to the caller's result.
	function riseToParent(parent: string | undefined, context: string[]) {
		if (parent && context.length) pending.set(parent, [...(pending.get(parent) ?? []), ...context.splice(0)]);
	}

	function filledRead(event: ToolResultEvent, response: string, cwd: string) {
		if (event.isError) return;
		const receipts = skillReceipts(event.toolName, event.details);
		if (receipts) return filledReceipts(response, receipts, cwd, plugins);
		const path = readPath(event.toolName, event.input as Record<string, unknown>, plugins);
		return path ? filledIn(response, path, cwd, plugins) : undefined;
	}

	function resultContent(event: ToolResultEvent, response: string, cwd: string, context: string[]) {
		let content = event.content;
		const real = filledRead(event, response, cwd);
		if (real) content = [{ type: "text", text: real }];
		if (context.length) content = [...content, { type: "text" as const, text: context.join("\n\n") }];
		return content;
	}

	pi.on("tool_result", async (event, ctx) => {
		const response = await fullResponse(event);
		const outputs = await postOutputs(event, ctx, response);
		// Picking "start on the plan" in the question dialog is the go-ahead the phase gate waits for.
		if (event.toolName === "atlas_ask" && !event.isError && !worker && (event.details as any)?.allows?.some((a: any) => a.action === "plan"))
			outputs.push(...(await fire("UserPromptSubmit", ctx, { prompt: "approve" })));
		const context = takeContext(event, outputs);
		riseToParent(event.parentToolCallId, context);
		const content = resultContent(event, response, ctx.cwd, context);
		if (content !== event.content) return { content };
	});

	// A tool result may never come (the message arrived during the last reply): the turn boundary is the next way in.
	pi.on("turn_end", async (event) => {
		const late = steered();
		if (late.length) return { entries: [...event.entries, ...late] };
	});

	pi.on("agent_before_settle", async (event, ctx) => {
		// Claude fires no Stop hook when the owner interrupts; a block here would restart the run they just stopped.
		if (event.outcome === "aborted") {
			const late = steered();
			return late.length ? { entries: [...event.entries, ...late] } : undefined;
		}
		const last = event.context.contextMessages.findLast((m) => m.role === "assistant");
		const blocks = last && Array.isArray(last.content) ? last.content : [];
		const outputs = await fire(worker ? "SubagentStop" : "Stop", ctx, {
			stop_hook_active: sentBack > 0,
			background_tasks: backgroundTasks(ctx),
			last_assistant_message: blocks.map((c) => (c.type === "text" ? c.text : "")).join("\n").trim(),
		});
		const reason = outputs.find((o) => o.block)?.block;
		const late = steered(); // typed while the Stop hooks ran, after the last turn_end
		if (!reason || sentBack >= STOP_BLOCKS) return late.length ? { entries: [...event.entries, ...late] } : undefined;
		sentBack++;
		return { entries: [...event.entries, ...late, hookEntry("atlas-stop", reason, true)], continue: true };
	});

	pi.on("session_before_compact", async (_event, ctx) => {
		await fire("PreCompact", ctx);
	});

	// Claude fires SessionStart again with source "compact", so the contract survives a compaction. Not for subagents.
	pi.on("session_compact", async (_event, ctx) => {
		if (worker) return;
		const text = contexts(await fire("SessionStart", ctx, { source: "compact", model: ctx.model?.id })).join("\n");
		// triggerTurn false: mid-run it lands at the end of the turn and never starts an extra one
		if (text) pi.sendMessage({ customType: "atlas-hooks", content: text, display: false }, { triggerTurn: false });
	});

	// /tree keeps this extension instance (switch and fork reload it): drop what was waiting on the old branch.
	// boot stays, it is the session's operating contract. Not session_before_tree, which can still be cancelled.
	pi.on("session_tree", () => {
		pending.clear();
		asked = [];
		sentBack = 0;
	});

	pi.on("session_shutdown", async (_event, ctx) => {
		// An agent another package runs: nothing reads its copy after it, and no lead bookkeeping is its to do.
		if (child) return transcript.discard();
		if (!worker) await fire("SessionEnd", ctx);
		leadEnded();
		if (!ctx.sessionManager.getSessionFile()) transcript.discard();
	});
}
