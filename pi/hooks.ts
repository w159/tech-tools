// Runs every hook the plugins ship (their hooks.json) on Pi's events, with Claude Code shaped payloads.
// Event names, payloads and return shapes: pi-coding-agent 1.11.0 dist/core/extensions/types.d.ts and
// docs/extensions.md (https://unpkg.com/@earendil-works/pi-coding-agent@1.11.0/).
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";

const PLUGINS = join(import.meta.dirname, "..", "plugins");
const NAMES = ["atlas", "armada", "programmer"];

interface Hook {
	root: string;
	matcher?: string;
	command: string;
	timeout?: number;
	async?: boolean;
}

function readJson(path: string): any {
	try {
		return JSON.parse(readFileSync(path, "utf8"));
	} catch {
		return {};
	}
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

const CLAUDE_NAMES: Record<string, string> = {
	bash: "Bash",
	powershell: "PowerShell",
	read: "Read",
	edit: "Edit",
	write: "Write",
	grep: "Grep",
	find: "Glob",
	ls: "LS",
	atlas_agent: "Agent",
};

/** A Pi tool call as the Claude Code call that hook matchers and scripts were written for. */
export function claudeCall(toolName: string, input: Record<string, unknown>, cwd: string, plugins = PLUGINS) {
	let tool_name = CLAUDE_NAMES[toolName] ?? toolName;
	const tool_input: Record<string, unknown> = { ...input };
	if (typeof input.path === "string") tool_input.file_path = resolve(cwd, input.path);

	if (toolName === "edit" && Array.isArray(input.edits)) {
		const edits = (input.edits as { oldText?: string; newText?: string }[]).map((e) => ({ old_string: e.oldText, new_string: e.newText }));
		if (edits.length > 1) tool_name = "MultiEdit";
		if (edits.length > 1) tool_input.edits = edits;
		else Object.assign(tool_input, edits[0]);
	}
	if (toolName === "atlas_agent") {
		const agent = String(input.agent ?? "");
		const bare = agent.slice(agent.indexOf(":") + 1);
		const plugin = NAMES.find((p) => existsSync(join(plugins, p, "agents", `${bare}.md`))) ?? "atlas";
		Object.assign(tool_input, { subagent_type: agent.includes(":") ? agent : `${plugin}:${bare}`, prompt: input.task, description: bare });
	}
	// Pi names MCP tools mcp__<server>__<tool> (docs/mcp.md); skills and matchers use Claude's plugin form.
	const mcp = /^mcp__(.+?)__(.+)$/.exec(toolName);
	if (mcp && mcp[1]! in (readJson(join(plugins, "armada", ".mcp.json")).mcpServers ?? {})) tool_name = `mcp__plugin_armada_${mcp[1]}__${mcp[2]}`;
	return { tool_name, tool_input };
}

interface Output {
	deny?: string;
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
				done({
					// Pi has no per-hook permission prompt, so "ask" fails closed.
					deny: decided === "deny" || decided === "ask" ? String(specific.permissionDecisionReason || "Blocked by a hook") : block,
					block,
					context: specific.additionalContext,
					message: out.systemMessage,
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
	let stopped = false; // Claude's stop_hook_active: this prompt was already continued once

	const hookEntry = (customType: string, content: string, display: boolean) => ({ type: "custom_message" as const, customType, content, display });
	/** Context from a message sent mid-run that no tool result has carried yet; emptied by whoever takes it. */
	const steered = () => (asked.length ? [hookEntry("atlas-hooks", asked.splice(0).join("\n"), false)] : []);

	/** One session id for every event. Workers report under the lead's, as Claude subagents do. */
	function session(ctx: ExtensionContext) {
		const own = ctx.sessionManager.getSessionId();
		const transcript_path = ctx.sessionManager.getSessionFile();
		if (worker) return { session_id: process.env.ATLAS_LEAD_SESSION || own, agent_id: own, transcript_path };
		process.env.ATLAS_LEAD_SESSION = own; // inherited by the workers this process spawns
		return { session_id: own, transcript_path };
	}

	async function fire(event: string, ctx: ExtensionContext, extra: Record<string, unknown> = {}, subject = "") {
		const payload = { hook_event_name: event, ...session(ctx), cwd: ctx.cwd, ...extra };
		const runs = (hooks[event] ?? []).filter((h) => matches(h.matcher, subject));
		// async hooks (format after edit) never hold the event up
		for (const hook of runs.filter((h) => h.async)) void run(hook, payload);
		const outputs = (await Promise.all(runs.filter((h) => !h.async).map((h) => run(h, payload)))).map((o) => ({
			...o,
			deny: forPi(o.deny),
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
		boot = contexts(await fire(worker ? "SubagentStart" : "SessionStart", ctx, { source }));
	});

	// `input` carries what was typed (before skill and template expansion) and says who sent it. An extension's
	// sendUserMessage and a worker's brief are not the owner speaking.
	pi.on("input", async (event, ctx) => {
		if (worker || event.source === "extension") return;
		if (!event.streamingBehavior) asked = [];
		asked.push(...contexts(await fire("UserPromptSubmit", ctx, { prompt: event.text })));
	});

	pi.on("before_agent_start", async (event, ctx) => {
		if (event.messageType === "user") stopped = false;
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
		// The dispatch hook rewrites the brief (name, report line, channel). Pi takes that by mutating input.
		const brief = outputs.find((o) => o.updated)?.updated?.prompt;
		if (event.toolName === "atlas_agent" && typeof brief === "string") input.task = brief;
		const context = contexts(outputs);
		if (context.length) pending.set(event.toolCallId, context);
	});

	pi.on("tool_result", async (event, ctx) => {
		const call = claudeCall(event.toolName, event.input as Record<string, unknown>, ctx.cwd, plugins);
		const response = event.content.map((c) => (c.type === "text" ? c.text : "")).join("\n");
		const extra = event.isError ? { error: response } : { tool_response: response };
		const name = event.isError ? "PostToolUseFailure" : "PostToolUse";
		const outputs = await fire(name, ctx, { ...call, ...extra, tool_use_id: event.toolCallId }, call.tool_name);
		const context = [...(pending.get(event.toolCallId) ?? []), ...asked.splice(0), ...contexts(outputs), ...outputs.flatMap((o) => o.block ?? [])];
		pending.delete(event.toolCallId);
		if (context.length) return { content: [...event.content, { type: "text" as const, text: context.join("\n\n") }] };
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
			stop_hook_active: stopped,
			last_assistant_message: blocks.map((c) => (c.type === "text" ? c.text : "")).join("\n").trim(),
		});
		const reason = outputs.find((o) => o.block)?.block;
		const late = steered(); // typed while the Stop hooks ran, after the last turn_end
		if (!reason || stopped) return late.length ? { entries: [...event.entries, ...late] } : undefined;
		stopped = true;
		return { entries: [...event.entries, ...late, hookEntry("atlas-stop", reason, true)], continue: true };
	});

	pi.on("session_before_compact", async (_event, ctx) => {
		await fire("PreCompact", ctx);
	});

	pi.on("session_shutdown", async (_event, ctx) => {
		if (!worker) await fire("SessionEnd", ctx);
	});
}
