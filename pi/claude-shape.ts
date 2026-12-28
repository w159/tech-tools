// Pi's tool calls, results and session entries in the shape Claude Code gives its hooks. The hook scripts, their
// matchers and the gates that re-read the transcript were written for that shape; everything Pi-specific stays here.
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { dirname, join, resolve, sep } from "node:path";
import { resumedBrief } from "./runs.ts";

export const PLUGINS = join(import.meta.dirname, "..", "plugins");
export const NAMES = ["atlas", "armada", "programmer"];

export function readJson(path: string): any {
	try {
		return JSON.parse(readFileSync(path, "utf8"));
	} catch {
		return {};
	}
}

const CONTEXT_MODE = "mcp__plugin_context-mode_context-mode__";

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
	todo_write: "TodoWrite",
	// The ways to reach a deferred MCP tool. What a codemode script calls gets its own tool_call event (docs/extensions.md,
	// "Calling Other Tools"), so the gates judge those calls and the wrapper counts as Claude's ToolSearch.
	tool_search: "ToolSearch",
	codemode: "ToolSearch",
	// context-mode registers its tools without the MCP prefix Claude shows; the gates know them by the full name
	ctx_execute: `${CONTEXT_MODE}ctx_execute`,
	ctx_batch: `${CONTEXT_MODE}ctx_batch_execute`,
};

/** Tools of other Pi packages that run a shell command, and the field that holds it. */
const SHELL_FIELDS: Record<string, string> = { bg_run: "command", bg_run_pi_attested: "command", exec_command: "cmd" };

/** Reads a workflow's file once, as pi-extensible-workflows does (validation.ts: trimmed path, resolved on cwd), and puts
 * the text into the call, so the runner runs what the gates read. Returns why the call cannot be checked. */
export function pinWorkflow(input: Record<string, unknown>, cwd: string): string | undefined {
	if (input.scriptPath === undefined) return;
	const path = typeof input.scriptPath === "string" ? input.scriptPath.trim() : "";
	if (!path || input.script !== undefined) return "Atlas cannot check this workflow: give exactly one of script or a non-empty scriptPath.";
	try {
		input.script = readFileSync(resolve(cwd, path), "utf8");
		delete input.scriptPath;
	} catch (error) {
		return `Atlas cannot check this workflow, its script cannot be read: ${error instanceof Error ? error.message : String(error)}. Fix scriptPath or pass script.`;
	}
}

/** The call as the gates that run before it must judge it. Only for those: a background start or a workflow launch
 * returns no exit status, so the hooks that credit test runs must never see one as a finished shell command. */
export function gatedCall(toolName: string, input: Record<string, unknown>, cwd: string, plugins = PLUGINS) {
	const field = SHELL_FIELDS[toolName];
	if (field) return { tool_name: "Bash", tool_input: { ...input, command: String(input[field] ?? "") } };
	if (toolName !== "workflow") return claudeCall(toolName, input, cwd, plugins);
	const code = String(input.script ?? "");
	// Its shell("...") must be called directly (the package refuses aliases). The git guard reads execSync("...") in
	// JavaScript, so it is shown that. shortcut: a command the script assembles is not seen; an OS sandbox would be needed.
	return { tool_name: `${CONTEXT_MODE}ctx_execute`, tool_input: { language: "javascript", code: "// child_process\n" + code.replace(/(?<![\w$.])shell(?=\s*\()/g, "execSync") } };
}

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
		const { agent: named, task } = resumedBrief(cwd, input.resume) ?? input;
		const agent = String(named ?? "");
		const bare = agent.slice(agent.indexOf(":") + 1);
		const plugin = NAMES.find((p) => existsSync(join(plugins, p, "agents", `${bare}.md`))) ?? "atlas";
		Object.assign(tool_input, { subagent_type: agent.includes(":") ? agent : `${plugin}:${bare}`, prompt: task, description: input.name || bare });
	}
	// Pi names MCP tools mcp__<server>__<tool> (docs/mcp.md); skills and matchers use Claude's plugin form.
	const mcp = /^mcp__(.+?)__(.+)$/.exec(toolName);
	if (mcp && mcp[1]! in (readJson(join(plugins, "armada", ".mcp.json")).mcpServers ?? {})) tool_name = `mcp__plugin_armada_${mcp[1]}__${mcp[2]}`;
	if (mcp?.[1] === "lean_ctx") tool_name = `mcp__lean-ctx__${mcp[2]}`; // Pi turns the dash into an underscore
	return { tool_name, tool_input };
}

/** Claude's failed Bash result opens with `Exit code N`; Pi's ends with `Command exited with code N` (dist/core/tools/bash.js).
 * The phase gate takes a failing test only from the first form. Another package may add notes below that line (pi-lens). */
export function claudeError(toolName: string, text: string): string {
	const exit = toolName === "bash" ? [...text.matchAll(/\n*^Command exited with code (\d+)[ \t]*$/gm)].at(-1) : undefined;
	return exit ? `Exit code ${exit[1]}\n${text.slice(0, exit.index)}${text.slice(exit.index + exit[0].length).trimEnd()}` : text;
}

/** `/skill:name args` as Claude's `/plugin:name args`, when one of these plugins ships the skill. */
export function claudePrompt(text: string, plugins = PLUGINS): string {
	const [, name = "", rest = ""] = /^\s*\/skill:([\w-]+)([\s\S]*)$/.exec(text) ?? [];
	const plugin = name && NAMES.find((p) => existsSync(join(plugins, p, "skills", name, "SKILL.md")));
	return plugin ? `/${plugin}:${name}${rest}` : text;
}

/** The file a `read` opened, or the SKILL.md that pi-better-skills-tool's `skills({ command: "read <name>" })` did. */
export function readPath(toolName: string, input: Record<string, unknown>, plugins = PLUGINS): string | undefined {
	if (toolName === "read" && typeof input.path === "string") return input.path;
	const name = toolName === "skills" && /^\s*read\s+["']?(?:[\w./-]*\/)?([\w-]+)/.exec(String(input.command ?? ""))?.[1];
	return name ? NAMES.map((plugin) => join(plugins, plugin, "skills", name, "SKILL.md")).find((file) => existsSync(file)) : undefined;
}

export interface SkillFile {
	name: string;
	path: string;
	kind: string;
}

/** What pi-better-skills-tool says one result holds (details.skillReads); undefined when it says nothing. */
export function skillReceipts(toolName: string, details: unknown): SkillFile[] | undefined {
	const reads = toolName === "skills" ? (details as { skillReads?: { reads?: unknown } } | undefined)?.skillReads?.reads : undefined;
	if (!Array.isArray(reads)) return;
	return reads.filter((r): r is SkillFile => typeof r?.name === "string" && typeof r.path === "string");
}

/** A receipt path as it sits under `plugins`: a skill found through a symlink still counts as a shipped one. */
const real = (path: string, plugins: string) => {
	if (path.startsWith(plugins + sep)) return path;
	try {
		return realpathSync(path);
	} catch {
		return path;
	}
};

/** filledIn for a result holding several files, each under its own `--- name ---` line: each part gets its own file's
 * folders. A part without a matching header belongs to the file before it (or, at the start, the first). */
export function filledReceipts(text: string, reads: SkillFile[], cwd: string, plugins = PLUGINS): string | undefined {
	let at = -1;
	const parts = text.split(/^(?=--- .+ ---$)/m).map((part) => {
		const label = /^--- (.+) ---/.exec(part)?.[1];
		const next = label ? reads.findIndex((r, i) => i > at && (label === r.name || label.startsWith(`${r.name}/`) || [label, `${label}.md`].some((end) => r.path.endsWith(`/${end}`)))) : -1;
		at = next >= 0 ? next : Math.max(at, 0);
		const read = reads[at];
		return (read && filledIn(part, real(read.path, plugins), cwd, plugins)) ?? part;
	});
	const out = parts.join("");
	return out === text ? undefined : out;
}

/** The skills one result loaded, as `plugin:name`. */
export function skillsRead(toolName: string, input: Record<string, unknown>, cwd: string, details: unknown, plugins = PLUGINS): string[] {
	const receipts = skillReceipts(toolName, details);
	const loaded = receipts
		? receipts.filter((r) => r.kind === "skill").map((r) => skillRead("read", { path: real(r.path, plugins) }, cwd, plugins))
		: [skillRead(toolName, input, cwd, plugins)]; // `read`, or a skills tool too old to say what it returned
	return [...new Set(loaded.filter((name): name is string => Boolean(name)))];
}

/** The skill a call loaded: Pi has no Skill tool, a model opens the SKILL.md itself (docs/skills.md). */
export function skillRead(toolName: string, input: Record<string, unknown>, cwd: string, plugins = PLUGINS): string | undefined {
	const opened = readPath(toolName, input, plugins);
	if (!opened) return;
	const path = resolve(cwd, opened);
	for (const plugin of NAMES) {
		const [, name] = path.startsWith(join(plugins, plugin, "skills")) ? (/([^\\/]+)[\\/]SKILL\.md$/.exec(path) ?? []) : [];
		if (name) return `${plugin}:${name}`;
	}
}

/** A plugin file's text with the variables Claude Code fills in replaced by paths, or undefined when there are none.
 * Someone working on the plugins themselves (cwd inside this checkout) sees the file as it is, or edits would miss. */
export function filledIn(text: string, path: string, cwd: string, plugins = PLUGINS): string | undefined {
	const file = resolve(cwd, path);
	const plugin = NAMES.find((name) => file.startsWith(join(plugins, name) + sep));
	if (!plugin || !text.includes("${CLAUDE_") || (resolve(cwd) + sep).startsWith(dirname(plugins) + sep)) return;
	const skill = /^.*[\\/]skills[\\/][^\\/]+/.exec(file)?.[0];
	const out = text.replaceAll("${CLAUDE_PLUGIN_ROOT}", join(plugins, plugin));
	return skill ? out.replaceAll("${CLAUDE_SKILL_DIR}", skill) : out;
}

export const flat = (content: unknown): string =>
	typeof content === "string" ? content : Array.isArray(content) ? content.map((c) => (c?.type === "text" ? c.text : "")).filter(Boolean).join("\n") : "";

export interface TranscriptInfo {
	session: string;
	cwd: string;
	/** Set for a worker: its own session id. Claude keeps those files under `<session>/subagents/`. */
	agent?: string;
}

const nestedCallsOf = (entry: any): any[] => entry.message?.nestedCalls?.calls ?? [];

/** The calls a codemode script made, which Pi records only as `nestedCalls` on the script's result, as Claude tool_use
 * and tool_result records, so the gates that re-read the transcript see those edits and commands. Results are not kept. */
export function claudeNested(entry: any, info: TranscriptInfo, plugins = PLUGINS, args?: Map<string, Record<string, unknown>>): Record<string, unknown>[] {
	const calls = nestedCallsOf(entry);
	if (!calls.length) return [];
	const base = { sessionId: info.session, timestamp: entry.timestamp, isSidechain: Boolean(info.agent), cwd: info.cwd, ...(info.agent && { agentId: info.agent }) };
	const uses = calls.map((c) => {
		// shortcut: Pi drops arguments over 8 KB (nested-tool-calls.js); they are known only while this process lives,
		// so a resumed session shows such a call without its input. Persist them if a gate comes to need that.
		const call = claudeCall(c.name, c.arguments ?? args?.get(c.id) ?? {}, info.cwd, plugins);
		return { type: "tool_use", id: c.id, name: call.tool_name, input: call.tool_input };
	});
	const results = calls.map((c) => ({ type: "tool_result", tool_use_id: c.id, content: claudeError(c.name, c.error ?? ""), is_error: c.status !== "ok" }));
	const id = `${entry.id}-nested`;
	return [
		{ type: "assistant", uuid: id, parentUuid: entry.parentId ?? null, ...base, message: { id, role: "assistant", content: uses } },
		{ type: "user", uuid: `${id}-results`, parentUuid: id, ...base, message: { role: "user", content: results } },
	];
}

/** One Pi session entry (docs/session-format.md) as Claude Code transcript records. */
export function claudeRecord(entry: any, info: TranscriptInfo, plugins = PLUGINS): object | undefined {
	const base = {
		uuid: entry.id,
		parentUuid: entry.parentId ?? null,
		sessionId: info.session,
		timestamp: entry.timestamp,
		isSidechain: Boolean(info.agent),
		cwd: info.cwd,
		...(info.agent && { agentId: info.agent }),
	};
	const user = (content: unknown[], extra = {}) => ({ type: "user", ...base, ...extra, message: { role: "user", content } });
	if (entry.type === "custom_message") return user([{ type: "text", text: `<system-reminder>\n${flat(entry.content)}\n</system-reminder>` }], { isMeta: true });
	if (entry.type !== "message") return;
	const message = entry.message;
	if (message.role === "user") {
		const text = flat(message.content);
		return text.trim() ? user([{ type: "text", text }]) : undefined;
	}
	if (message.role === "toolResult") {
		const text = flat(message.content);
		const content = message.isError ? claudeError(message.toolName, text) : text;
		return user([{ type: "tool_result", tool_use_id: message.toolCallId, content, is_error: Boolean(message.isError) }]);
	}
	if (message.role !== "assistant") return;
	const content = (message.content ?? []).flatMap((part: any): object[] => {
		if (part.type === "text") return [{ type: "text", text: part.text }];
		if (part.type === "thinking") return [{ type: "thinking", thinking: part.thinking ?? "" }];
		if (part.type !== "toolCall") return [];
		const call = claudeCall(part.name, part.arguments ?? {}, info.cwd, plugins);
		return [{ type: "tool_use", id: part.id, name: call.tool_name, input: call.tool_input }];
	});
	if (!content.length) return;
	const { input = 0, output = 0, cacheRead = 0, cacheWrite = 0 } = message.usage ?? {};
	const usage = { input_tokens: input, output_tokens: output, cache_read_input_tokens: cacheRead, cache_creation_input_tokens: cacheWrite };
	return { type: "assistant", ...base, message: { id: entry.id, role: "assistant", model: message.model, content, usage } };
}
