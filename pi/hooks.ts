// Runs every hook the plugins ship (their hooks.json) on Pi's events, with Claude Code shaped payloads.
// Event names, payloads and return shapes: pi-coding-agent 1.11.0 dist/core/extensions/types.d.ts and
// docs/extensions.md (https://unpkg.com/@earendil-works/pi-coding-agent@1.11.0/).
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { join } from "node:path";
import { LOOP } from "../plugins/atlas/omp/loop.ts";
import { unfinishedRuns } from "./agents.ts";
import { claudeCall, claudeError, claudePrompt, filledIn, NAMES, PLUGINS, readJson, skillRead } from "./claude-shape.ts";
import { pruneTranscripts, Transcript, TYPED, type Typed } from "./transcript.ts";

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

/** The hooks print the team command as Claude runs it; a Pi lead's workers must be Pi. */
const forPi = (text?: string) => text?.replace(/(atlas_mux\.py["']? spawn-team)(?! --harness)/g, "$1 --harness pi");

/** Runs one hook. A crash, timeout or unreadable output allows; only an explicit decision stops anything. */
function run({ root, command, timeout = 60 }: Hook, payload: Record<string, unknown> & { cwd: string }) {
	return new Promise<Output>((done) => {
		let stdout = "";
		let stderr = "";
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
			done({});
		}, timeout * 1000);
		child.stdout.on("data", (chunk) => (stdout += chunk));
		child.stderr.on("data", (chunk) => (stderr += chunk));
		child.stdin.on("error", () => {});
		child.on("error", () => done({}));
		child.on("close", (code) => {
			clearTimeout(timer);
			// Exit 2 is Claude's block signal. Python also exits 2 when it cannot open the script: a crash.
			if (code === 2 && stderr.trim() && !stderr.includes("can't open file")) return done({ deny: stderr.trim(), block: stderr.trim() });
			if (code !== 0) return done({});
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
				done({});
			}
		});
		child.stdin.end(JSON.stringify(payload));
	});
}

export function registerHooks(pi: ExtensionAPI, plugins = PLUGINS) {
	const hooks = loadHooks(plugins);
	// A worker is a child `pi -p` (agents.ts): Claude's subagent, so it gets the subagent lifecycle events.
	const worker = Boolean(process.env.ATLAS_PI_WORKER);
	// Pi cannot add context when a call starts, so hold it until that call's result.
	const pending = new Map<string, string[]>();
	let asked: string[] = []; // UserPromptSubmit context waiting to reach the model
	let boot: string[] = [];
	let sentBack = 0; // Stop hooks that sent this prompt's reply back; above 0 is Claude's stop_hook_active
	const transcript = new Transcript(plugins);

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
			? { agent_id: own, agent_type: process.env.ATLAS_PI_AGENT, agent_name: process.env.ATLAS_PI_NAME || undefined }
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
		if (ctx.hasUI) for (const o of outputs) if (o.message) ctx.ui.notify(o.message, "info");
		return outputs;
	}
	const contexts = (outputs: Output[]) => outputs.flatMap((o) => o.context ?? []);

	pi.on("session_start", async (event, ctx) => {
		// Claude's SessionStart sources: startup, clear, resume.
		const source = event.reason === "startup" ? "startup" : event.reason === "new" ? "clear" : "resume";
		boot = contexts(await fire(worker ? "SubagentStart" : "SessionStart", ctx, { source, model: ctx.model?.id }));
		if (worker) return;
		try {
			pruneTranscripts();
			const cut = unfinishedRuns(ctx.cwd);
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
		const call = claudeCall(event.toolName, input, ctx.cwd, plugins);
		const outputs = await fire("PreToolUse", ctx, { ...call, tool_use_id: event.toolCallId }, call.tool_name);
		const deny = outputs.find((o) => o.deny)?.deny;
		if (deny) return { block: true, reason: deny };
		// Claude shows its permission prompt here. Without a person to ask (print mode, a worker) the answer is no.
		const ask = outputs.find((o) => o.ask)?.ask;
		if (ask && !(ctx.hasUI && (await ctx.ui.confirm("Atlas needs your yes", ask)))) return { block: true, reason: ask };
		// The dispatch hook rewrites the brief (name, report line, channel). Pi takes that by mutating input.
		const brief = outputs.find((o) => o.updated)?.updated?.prompt;
		if (event.toolName === "atlas_agent" && typeof brief === "string") input.task = brief;
		const context = contexts(outputs);
		if (context.length) pending.set(event.toolCallId, context);
	});

	pi.on("tool_result", async (event, ctx) => {
		const call = claudeCall(event.toolName, event.input as Record<string, unknown>, ctx.cwd, plugins);
		const response = event.content.map((c) => (c.type === "text" ? c.text : "")).join("\n");
		const extra = event.isError ? { error: claudeError(event.toolName, response) } : { tool_response: response };
		const name = event.isError ? "PostToolUseFailure" : "PostToolUse";
		const outputs = await fire(name, ctx, { ...call, ...extra, tool_use_id: event.toolCallId }, call.tool_name);
		const skill = !event.isError && skillRead(event.toolName, event.input as Record<string, unknown>, ctx.cwd, plugins);
		if (skill) outputs.push(...(await fire("PostToolUse", ctx, { tool_name: "Skill", tool_input: { skill }, tool_response: "", tool_use_id: `${event.toolCallId}-skill` }, "Skill")));
		const context = [...(pending.get(event.toolCallId) ?? []), ...asked.splice(0), ...contexts(outputs), ...outputs.flatMap((o) => o.block ?? [])];
		pending.delete(event.toolCallId);
		let content = event.content;
		const real = event.toolName === "read" && !event.isError && filledIn(response, String((event.input as { path?: unknown }).path ?? ""), ctx.cwd, plugins);
		if (real) content = [{ type: "text", text: real }];
		if (context.length) content = [...content, { type: "text" as const, text: context.join("\n\n") }];
		if (content !== event.content) return { content };
	});

	// A tool result may never come (the message arrived during the last reply): the turn boundary is the next way in.
	pi.on("turn_end", async (event) => {
		const late = steered();
		if (late.length) return { entries: [...event.entries, ...late] };
	});

	pi.on("agent_before_settle", async (event, ctx) => {
		const last = event.context.contextMessages.findLast((m) => m.role === "assistant");
		const blocks = last && Array.isArray(last.content) ? last.content : [];
		const outputs = await fire(worker ? "SubagentStop" : "Stop", ctx, {
			stop_hook_active: sentBack > 0,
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

	pi.on("session_shutdown", async (_event, ctx) => {
		if (!worker) await fire("SessionEnd", ctx);
		if (!ctx.sessionManager.getSessionFile()) transcript.discard();
	});
}
