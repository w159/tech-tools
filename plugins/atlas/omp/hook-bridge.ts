/**
 * Claude Code hook bridge for omp.
 *
 * hooks/hooks.json is the single wiring source for the Python hooks. This
 * module reads it and runs the hooks that contracts/hook-bridge.json marks as
 * bridgeable, translating omp events into Claude Code hook payloads:
 *
 *   SessionStart     — first main-session before_agent_start; its
 *                      additionalContext is appended to every main prompt
 *   UserPromptSubmit — each main-session before_agent_start (prompt text)
 *   PreToolUse       — tool_call (main and subagents, as in Claude Code);
 *                      permissionDecision "deny" blocks the call
 *   PostToolUse      — tool_result; additionalContext / block reason is
 *                      returned as additionalContext; the payload carries
 *                      tool_response (stringified result), is_error and
 *                      transcript_path (subagents only). The main session's
 *                      PreToolUse payload names omp's own session file as
 *                      session_file, where git_guard reads the owner's words
 *   PostToolUseFailure — tool_result with isError; only phase_gate.py is bound
 *                      to it, and phase_gate.py alone gets Claude Code's exact
 *                      shape for every event (omp/phase-bridge.ts)
 *
 * The session-end family (Stop, SessionEnd, SubagentStop, PreCompact) is driven by
 * omp/stop-bridge.ts from the same hooks.json through loadBridgedHooksFor; this
 * module owns the shared loader, payload builders and output parsers.
 *
 * Tool names translate through contracts/tool-names.json (omp → every Claude
 * name that maps to it), so hooks.json matchers apply unchanged. Hooks run via
 * /bin/sh with CLAUDE_PLUGIN_ROOT set, ATLAS_HARNESS=omp and
 * ATLAS_MANDATES=off (omp/mandates.ts owns mandates). Every failure, timeout
 * or unparseable output allows. Each hook is killed at min(its hooks.json
 * timeout, ATLAS_BRIDGE_HOOK_TIMEOUT_S, default 25 s) and all hooks of one
 * before_agent_start share omp's 30 s handler budget. Kill switch:
 * ATLAS_HOOK_BRIDGE=off.
 */
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import * as fs from "node:fs";
import * as nodePath from "node:path";
import { resolveTarget } from "./contracts";
import { ATLAS_AGENT_TARGETABLE } from "./atlas-agents";
import { pluginRoot, staleSessionNotice } from "./plugin-path";
import { openLeadChannel } from "./channels";
import { recordFault, taskItems } from "./fault-log";
import type { WidgetUi } from "./channel-view";
import { type CallOutcome, OWNER_PROMPT_COMMAND, PHASE_SCRIPT, backgroundRuns, callFields, callerFields, contentText, failureFields, ownerPrompt } from "./phase-bridge";
import { runCapture } from "./proc";

// Still reachable from here for run-state, stop-bridge, worker-report and tests; defined in fault-log (breaks the channels cycle).
export { recordFault, taskItems };

const PLUGIN_ROOT = nodePath.resolve(import.meta.dir, "..");
export const HOOKS_JSON = nodePath.join(PLUGIN_ROOT, "hooks", "hooks.json");
export const BRIDGE_CONTRACT = nodePath.join(PLUGIN_ROOT, "contracts", "hook-bridge.json");
export const MCP_SERVERS = nodePath.join(PLUGIN_ROOT, "contracts", "mcp-servers.json");
const DEFAULT_TIMEOUT_S = 60;
/** Default per-hook hard cap (s); ATLAS_BRIDGE_HOOK_TIMEOUT_S overrides. omp cuts a handler at 30 s. */
const DEFAULT_HOOK_CAP_S = 25;
/**
 * Budget shared by every hook of one before_agent_start or session_stop handler. omp cuts those handlers at 30 s
 * (extensions/runner.ts EXTENSION_HANDLER_TIMEOUT_MS) and then delivers NOTHING, so the bridge stays 5 s under it.
 */
export const HANDLER_BUDGET_MS = 25_000;
/**
 * Budget for ALL hooks of one tool_call / tool_result, across every task batch item. omp's tool_call timeout is also
 * 30 s but a timeout there BLOCKS the call (`block: true, "Extension ... timed out"`), so this sits 10 s under it.
 */
export const TOOL_CALL_BUDGET_MS = 20_000;
/** A runner that ignores its timeoutMs is abandoned this long after the slot ends. */
const HOOK_KILL_GRACE_MS = 250;
/** phase_gate.py on the owner's message (about 60 ms); a tool call waits at most this long for it. */
const OWNER_PROMPT_TIMEOUT_MS = 5_000;
export const SESSION_MARKER = "<!-- atlas-session-start -->";

export type ClaudeEvent =
	| "SessionStart"
	| "UserPromptSubmit"
	| "PreToolUse"
	| "PostToolUse"
	| "PostToolUseFailure"
	| "Stop"
	| "SessionEnd"
	| "SubagentStop"
	| "PreCompact";
/** Events driven per turn / tool call by registerHookBridge. */
const TURN_EVENTS: readonly ClaudeEvent[] = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure"];
/** Events driven at session end by omp/stop-bridge.ts. */
export const SESSION_END_EVENTS: readonly ClaudeEvent[] = ["Stop", "SessionEnd", "SubagentStop", "PreCompact"];
export interface BridgedHook {
	event: ClaudeEvent;
	matcher: RegExp | undefined;
	/** Tested against the payload's JSON: the hook is not started when it does not match (contract `prefilter`). */
	prefilter?: RegExp;
	command: string;
	timeoutMs: number;
}

export interface HookOutput {
	deny?: string;
	context?: string;
	/** Claude Code's top-level `systemMessage`: text for the user, not the model (SessionStart shows it via ctx.ui.notify). */
	systemMessage?: string;
}

/** A parsed JSON document: an object, array, or scalar. Callers narrow it before use. */
type JsonDocument = Record<string, unknown> | unknown[] | string | number | boolean | null;

/**
 * Reads and parses a JSON file. Rethrows with the file path on a read or parse failure so a caller's
 * try/catch can fail open and still say which contract file was bad.
 */
function readJson(path: string): JsonDocument {
	try {
		return JSON.parse(fs.readFileSync(path, "utf8")) as JsonDocument;
	} catch (error) {
		throw new Error(`unreadable JSON at ${path}: ${error instanceof Error ? error.message : String(error)}`);
	}
}

/** Bridgeable turn-event hook commands from hooks.json, filtered by the contract's `bridged` list. Paths resolve per call: a module kept loaded across `omp plugin upgrade atlas` must read the live install, not the deleted cache dir it was imported from. */
export function loadBridgedHooks(hooksPath: string = nodePath.join(pluginRoot(), "hooks", "hooks.json"), contractPath: string = nodePath.join(pluginRoot(), "contracts", "hook-bridge.json")): BridgedHook[] {
	return loadBridgedHooksFor(TURN_EVENTS, "bridged", hooksPath, contractPath);
}

/**
 * Lazy hook list for a bridge. An injected list is used as is. A loaded list is cached for `ttlMs` (a plugin upgrade
 * swaps hooks.json under a long session); an EMPTY load is never cached (a failed first load must not disable every
 * hook for the session) and falls back to the last good list. `clear()` forces a reload (session switch).
 */
export function hookCache(load: () => BridgedHook[], injected?: BridgedHook[], ttlMs = 60_000, now: () => number = Date.now): { get(): BridgedHook[]; clear(): void } {
	let cached: BridgedHook[] | undefined;
	let at = 0;
	return {
		get() {
			if (injected) return injected;
			if (!cached || now() - at >= ttlMs) {
				const loaded = load();
				if (loaded.length > 0) {
					cached = loaded;
					at = now();
				}
			}
			return cached ?? [];
		},
		clear() {
			cached = undefined;
		},
	};
}

/** hooks.json runs this one script per Claude Code tool event; the bridge expands it into the per-script hooks of the contract's `dispatch` table. */
const DISPATCHER_SCRIPT = "event_dispatch.py";

/**
 * Hook commands for `events` from hooks.json (group order, then hook order, as
 * written), filtered by the contract list named `listKey`. hooks.json stays the
 * only source of order, matchers and timeouts; the contract only allowlists.
 */
export function loadBridgedHooksFor(
	events: readonly ClaudeEvent[],
	listKey: "bridged" | "bridgedSessionEnd",
	hooksPath: string = nodePath.join(pluginRoot(), "hooks", "hooks.json"),
	contractPath: string = nodePath.join(pluginRoot(), "contracts", "hook-bridge.json"),
): BridgedHook[] {
	try {
		const contract = readJson(contractPath) as Record<string, unknown> | null;
		const list = contract && typeof contract === "object" ? contract[listKey] : undefined;
		if (!Array.isArray(list)) return [];
		const allowed = new Set(list.filter((s: unknown): s is string => typeof s === "string"));
		const dispatchTable = ((contract as Record<string, unknown>).dispatch ?? {}) as Record<string, Array<{ script: string; matcher: string; timeout: number }>>;
		const prefilters = ((contract as Record<string, unknown>).prefilter ?? {}) as Record<string, string>;
		const root = readJson(hooksPath);
		if (!root || typeof root !== "object" || !("hooks" in root) || !root.hooks || typeof root.hooks !== "object") return [];
		const out: BridgedHook[] = [];
		for (const [event, groups] of Object.entries(root.hooks as Record<string, unknown>)) {
			if (!events.includes(event as ClaudeEvent) || !Array.isArray(groups)) continue;
			for (const group of groups) {
				if (!group || typeof group !== "object" || !("hooks" in group) || !Array.isArray(group.hooks)) continue;
				const rawMatcher = "matcher" in group && typeof group.matcher === "string" ? group.matcher : "";
				let matcher: RegExp | undefined;
				try {
					matcher = rawMatcher && rawMatcher !== "*" ? new RegExp(`^(?:${rawMatcher})$`) : undefined;
				} catch (error) {
					// one bad matcher skips only its group; the rest of the bridged hooks stay
					recordFault("hook-bridge", `invalid matcher ${JSON.stringify(rawMatcher)} in ${hooksPath} (${String(error).slice(0, 120)}): hook group skipped`, "BadMatcher", undefined);
					continue;
				}
				for (const hook of group.hooks) {
					if (!hook || typeof hook !== "object" || !("command" in hook) || typeof hook.command !== "string") continue;
					const script = /([\w.-]+\.py)/.exec(hook.command)?.[1];
					if (script === DISPATCHER_SCRIPT) {
						// Claude Code runs one event_dispatch.py per event; omp keeps one run per script, from the
						// contract's `dispatch` table (the bindings event_dispatch.BINDINGS holds, pinned by a test).
						for (const inner of dispatchTable[event] ?? []) {
							if (!allowed.has(inner.script)) continue;
							const m = inner.matcher && inner.matcher !== "*" ? new RegExp(`^(?:${inner.matcher})$`) : undefined;
							const prefilter = prefilters[inner.script] ? new RegExp(prefilters[inner.script]) : undefined;
							out.push({ event: event as ClaudeEvent, matcher: m, ...(prefilter ? { prefilter } : {}), command: `python3 -S "\${CLAUDE_PLUGIN_ROOT}/hooks/${inner.script}"`, timeoutMs: inner.timeout * 1000 });
						}
						continue;
					}
					if (!script || !allowed.has(script)) continue;
					const timeout = "timeout" in hook && typeof hook.timeout === "number" ? hook.timeout : DEFAULT_TIMEOUT_S;
					out.push({ event: event as ClaudeEvent, matcher, command: hook.command, timeoutMs: timeout * 1000 });
				}
			}
		}
		return out;
	} catch (error) {
		// A deleted or partial install must not fail open SILENTLY: this is exactly how a
		// session started before `omp plugin upgrade atlas` lost every hook (SessionStart
		// included, so the dashboard daemon was never replaced) with no trace anywhere.
		if (!staleFaults.has(hooksPath)) {
			staleFaults.add(hooksPath);
			// Actionable text first: recordFault truncates at 500 chars and cache paths are long.
			recordFault("hook-bridge", `atlas omp install is stale: ${hooksPath} unreadable (${String(error).slice(0, 120)}) — run: omp plugin upgrade atlas, then restart omp sessions started before the upgrade`, "StaleInstall", undefined);
		}
		return [];
	}
}

/** hooks.json paths already reported unreadable: one fault row per dead path, not one per turn. */
const staleFaults = new Set<string>();

/** omp tool name → every Claude tool name mapping to it (contracts/tool-names.json `claudeToOmp`, then `ompAliases`); itself when unmapped. */
export function claudeNamesFor(ompTool: string, namesPath: string = nodePath.join(pluginRoot(), "contracts", "tool-names.json")): string[] {
	try {
		const parsed = readJson(namesPath);
		if (!parsed || typeof parsed !== "object" || !("claudeToOmp" in parsed) || !parsed.claudeToOmp || typeof parsed.claudeToOmp !== "object") return [ompTool];
		const names = Object.entries(parsed.claudeToOmp as Record<string, unknown>)
			.filter(([claude, omp]) => omp === ompTool && /^[A-Z]\w*$/.test(claude))
			.map(([claude]) => claude);
		const alias = "ompAliases" in parsed && parsed.ompAliases && typeof parsed.ompAliases === "object" ? (parsed.ompAliases as Record<string, unknown>)[ompTool] : undefined;
		if (typeof alias === "string" && /^[A-Z]\w*$/.test(alias)) names.push(alias);
		return names.length ? names : [ompTool];
	} catch {
		return [ompTool];
	}
}

/** Parse a Claude Code hook's stdout into a deny reason and/or context text. */
export function parseHookOutput(stdout: string): HookOutput {
	const text = stdout.trim();
	if (!text) return {};
	let parsed: unknown;
	try {
		parsed = JSON.parse(text);
	} catch {
		return {};
	}
	if (!parsed || typeof parsed !== "object") return {};
	const out: HookOutput = {};
	const spec = "hookSpecificOutput" in parsed ? parsed.hookSpecificOutput : undefined;
	if (spec && typeof spec === "object") {
		// omp has no interactive permission prompt for a hook, so `ask` fails closed as a deny (a hook that wanted a
		// human in the loop must not silently become an allow). Exit code 2 never reaches here: the runner returns stdout only.
		if ("permissionDecision" in spec && (spec.permissionDecision === "deny" || spec.permissionDecision === "ask")) {
			out.deny = "permissionDecisionReason" in spec && typeof spec.permissionDecisionReason === "string" ? spec.permissionDecisionReason : "denied by atlas hook";
		}
		if ("additionalContext" in spec && typeof spec.additionalContext === "string" && spec.additionalContext.trim()) out.context = spec.additionalContext;
	}
	if ("decision" in parsed && parsed.decision === "block" && "reason" in parsed && typeof parsed.reason === "string") {
		out.context = [out.context, parsed.reason].filter(Boolean).join("\n");
	}
	if ("systemMessage" in parsed && typeof parsed.systemMessage === "string" && parsed.systemMessage.trim()) out.systemMessage = parsed.systemMessage;
	return out;
}

export interface StopHookOutput {
	/** True when the hook printed `{decision: "block"}`. */
	block?: true;
	reason?: string;
	/** `hookSpecificOutput.additionalContext` (non-blank), which a non-blocking Stop hook uses to speak to the model. */
	context?: string;
}

/**
 * Parse a Stop-family hook's stdout. Unlike parseHookOutput (turn hooks, where a
 * block reason is advisory context), a Stop hook's `{decision: "block", reason}` is
 * a real refusal and maps to the omp session_stop result `{decision, reason}`; a
 * non-blank `hookSpecificOutput.additionalContext` is returned as `context`.
 * Anything else (silence, garbage, other decisions) is ignored.
 */
export function parseStopHookOutput(stdout: string): StopHookOutput {
	const text = stdout.trim();
	if (!text) return {};
	let parsed: unknown;
	try {
		parsed = JSON.parse(text);
	} catch {
		return {};
	}
	if (!parsed || typeof parsed !== "object") return {};
	const out: StopHookOutput = {};
	const spec = "hookSpecificOutput" in parsed ? parsed.hookSpecificOutput : undefined;
	if (spec && typeof spec === "object" && "additionalContext" in spec && typeof spec.additionalContext === "string" && spec.additionalContext.trim()) out.context = spec.additionalContext;
	if ("decision" in parsed && parsed.decision === "block") {
		out.block = true;
		out.reason = "reason" in parsed && typeof parsed.reason === "string" && parsed.reason.trim() ? parsed.reason : "blocked by an atlas Stop hook";
	}
	return out;
}

/** Claude lifecycle payload for the session-end family (Stop, SessionEnd, SubagentStop, PreCompact). */
export function claudeLifecyclePayload(
	event: ClaudeEvent,
	fields: { sessionId: string; cwd: string; transcriptPath?: string; stopHookActive?: boolean },
): Record<string, unknown> {
	const payload: Record<string, unknown> = {
		hook_event_name: event,
		session_id: fields.sessionId,
		cwd: fields.cwd,
		transcript_path: fields.transcriptPath ?? "",
	};
	if (event === "Stop") payload.stop_hook_active = fields.stopHookActive === true;
	return payload;
}

/** Built-in connectorWatch list: the fail-open fallback when contracts/mcp-servers.json is unreadable. */
const CONNECTOR_SERVERS_FALLBACK: readonly string[] = ["plugin_armada", "falcon-mcp", "connectwise", "gcloud", "plaid", "cipp"];

/** `connectorWatch` from the MCP server contract; the built-in list when the file is unreadable or malformed. */
export function loadConnectorServers(path: string = nodePath.join(pluginRoot(), "contracts", "mcp-servers.json"), fallback: readonly string[] = CONNECTOR_SERVERS_FALLBACK): readonly string[] {
	try {
		const doc = readJson(path);
		const list = doc && typeof doc === "object" && !Array.isArray(doc) ? doc.connectorWatch : undefined;
		if (Array.isArray(list) && list.length > 0 && list.every((s): s is string => typeof s === "string" && s.length > 0)) return list;
	} catch {
		// fail open: keep the built-in list
	}
	return fallback;
}

/**
 * Connector servers whose omp-minted names need splitting. hooks.json binds connector_credential_watch to
 * `mcp__.*` (every MCP tool reaches it; the hook itself skips content servers and non-auth-failure payloads),
 * so this table is NOT a filter: it only recovers the server/tool boundary. omp mints
 * `mcp__<server>_<tool>` with ONE underscore, so the boundary is lost; this table (longest prefix first)
 * restores it for known connectors. Read from contracts/mcp-servers.json `connectorWatch`.
 */
export const CONNECTOR_SERVERS: readonly string[] = loadConnectorServers();

/**
 * The Claude-style `mcp__<server>__<tool>` name for an omp-minted MCP tool name of
 * a known connector server (also accepts the `xd://mcp__<server>_<tool>` device
 * path form); any other name is returned unchanged.
 */
export function claudeMcpName(name: string): string {
	const bare = name.startsWith("xd://") ? name.slice("xd://".length) : name;
	if (!bare.startsWith("mcp__")) return name;
	const rest = bare.slice("mcp__".length);
	for (const server of CONNECTOR_SERVERS) {
		if (rest.startsWith(`${server}_`) && rest.length > server.length + 1) return `mcp__${server}__${rest.slice(server.length + 1)}`;
	}
	return name;
}

/** Built-in underscoredServers list: the fail-open fallback when contracts/mcp-servers.json is unreadable (twin of omp_transcript._KNOWN_MCP_SERVERS_FALLBACK). */
const UNDERSCORED_SERVERS_FALLBACK: readonly string[] = [
	"lean_ctx", "context_mode_context_mode", "context_mode", "claude_mem", "browser_use", "azure", "context7", "microsoft_docs", "plaid", "mobbin", "clippy",
	"armada_connectwise", "atlas_connectwise", "mcp_search", "cmux_browser",
];

/** `underscoredServers` from the MCP server contract, longest first; the built-in list when the file is unreadable or malformed. */
function loadUnderscoredServers(path: string = nodePath.join(pluginRoot(), "contracts", "mcp-servers.json"), fallback: readonly string[] = UNDERSCORED_SERVERS_FALLBACK): readonly string[] {
	let list: readonly string[] = fallback;
	try {
		const doc = readJson(path);
		const found = doc && typeof doc === "object" && !Array.isArray(doc) ? doc.underscoredServers : undefined;
		if (Array.isArray(found) && found.length > 0 && found.every((s): s is string => typeof s === "string" && s.length > 0)) list = found;
	} catch {
		// fail open: keep the built-in list
	}
	return [...list].sort((a, b) => b.length - a.length);
}

const UNDERSCORED_SERVERS: readonly string[] = loadUnderscoredServers();

/**
 * `xd://mcp__<server>_<tool>` → `mcp__<server>__<tool>`, the same split scripts/omp_transcript.py `_split_mcp_xd` makes,
 * so the live hooks and the converted transcript name one device the same way: a listed server prefix (longest wins),
 * else the doubled token omp mints for a tool that repeats its server (`atlas_falcon` + `falcon_status`).
 * Undefined when the shape is not recognisable.
 */
export function splitMcpDevice(path: string): string | undefined {
	const m = /^xd:\/\/mcp__([A-Za-z0-9_]+)$/.exec(path);
	if (!m) return undefined;
	const rest = m[1];
	for (const server of UNDERSCORED_SERVERS) {
		if (rest.startsWith(`${server}_`) && rest.length > server.length + 1) return `mcp__${server}__${rest.slice(server.length + 1)}`;
	}
	const tokens = rest.split("_");
	for (let i = 0; i < tokens.length - 1; i++) {
		if (tokens[i] && tokens[i] === tokens[i + 1]) {
			const tool = tokens.slice(i + 2).join("_");
			return tool ? `mcp__${tokens.slice(0, i + 1).join("_")}__${tool}` : undefined;
		}
	}
	return undefined;
}

/**
 * Claude name for one MCP device/tool `mcp__<server>_<tool>`: the split name (contract server list, doubled token),
 * else `mcp__<rest>` unchanged (fail closed: never a file Write).
 */
function mcpClaudeName(bare: string): string {
	return splitMcpDevice(`xd://${bare}`) ?? claudeMcpName(bare); // claudeMcpName only on an UNSPLIT name: re-splitting `mcp__plaid__x` gave `mcp__plaid___x`
}

/**
 * Names a hooks.json matcher is tested against. omp mints armada connectors as `mcp__armada_<srv>_<tool>` (split:
 * `mcp__armada_<srv>__<tool>`); Claude Code names them `mcp__plugin_armada_<srv>__<tool>`, which is what the
 * connector_credential_watch hook's server parser (`mcp__(plugin_)?armada_<srv>`) expects. The matcher itself is `mcp__.*`.
 * The `atlas` prefix is the pre-move name (connectors shipped in atlas), aliased the same way as a fallback.
 */
export function matcherNames(names: string[]): string[] {
	return names.flatMap(n => {
		for (const plugin of ["armada", "atlas"]) {
			if (n.startsWith(`mcp__${plugin}_`)) return [n, n.replace(`mcp__${plugin}_`, `mcp__plugin_${plugin}_`)];
		}
		return [n];
	});
}

/** `mcp__<server>_<tool>` as omp mints it: one `mcp__` prefix, no doubled underscore (the doubled form is the Claude split). */
const isMintedMcpName = (name: string): boolean => /^mcp__[A-Za-z0-9_]+$/.test(name) && !name.slice("mcp__".length).includes("__");

/** A whole plain command: spaces, tabs, single-quoted runs and bare characters only. */
const PLAIN_COMMAND = /^(?:[ \t]|'[^']*'|[A-Za-z0-9_./=:,+@%-])*$/;
/** One word: adjacent single-quoted runs and bare characters. */
const PLAIN_WORD = /(?:'[^']*'|[A-Za-z0-9_./=:,+@%-])+/g;

/**
 * Words of a plain shell command: bare words and single-quoted text, split on spaces and tabs. Any other character
 * (an operator, `$`, a backtick, a double quote, a backslash, a newline) can make the command more than one command,
 * so the result is undefined: such a command is never read as an MCP tool call and keeps its Bash hooks.
 */
function plainWords(command: string): string[] | undefined {
	if (!PLAIN_COMMAND.test(command)) return undefined;
	return (command.match(PLAIN_WORD) ?? []).map(word => word.replace(/'/g, ""));
}

/** `input[key]` when it is a string, else "" (a missing or non-string field reads as empty). */
function stringField(input: unknown, key: string): string {
	const value = (input as Record<string, unknown> | null | undefined)?.[key];
	return typeof value === "string" ? value : "";
}

/** The value after `-j` in a plain command's words; undefined when there is no `-j`. */
function jsonFlagValue(words: string[]): string | undefined {
	const j = words.indexOf("-j");
	return j >= 0 ? words[j + 1] : undefined;
}

/** An MCP call's args: the JSON object in `text`, else {} (absent, a file reference such as `@x`, not JSON, or not an object). */
function mcpArgs(text: unknown): Record<string, unknown> {
	if (typeof text !== "string") return {};
	try {
		const parsed: unknown = JSON.parse(text);
		return parsed !== null && typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Record<string, unknown>) : {};
	} catch {
		return {};
	}
}

/**
 * A bash tool command that runs one minted MCP tool, `mcp__<server>_<tool> [-j '<JSON>']` (omp >= 19.1), as its name and
 * parsed args. Undefined for any other command: the first word decides, so `echo mcp__x` is not one.
 */
function mcpToolCommand(input: unknown): { name: string; args: Record<string, unknown> } | undefined {
	const words = plainWords(stringField(input, "command").trim()) ?? [];
	const name = words[0] ?? "";
	if (!isMintedMcpName(name)) return undefined;
	return { name, args: mcpArgs(jsonFlagValue(words)) };
}

/** The `xd://mcp__` device an omp `write` targets: an MCP device call, not a file edit. Undefined for anything else. */
function mcpDeviceOf(tool: string, input: unknown): string | undefined {
	const path = stringField(input, "path");
	return tool === "write" && path.startsWith("xd://mcp__") ? path : undefined;
}

/**
 * The Claude tool names for one omp call. An omp `write` whose `path` is an `xd://mcp__…` URI is an MCP device CALL, not a
 * file edit, and so is a `bash` tool command that runs a minted MCP tool: each is that MCP tool, whatever its name shape
 * (the production-edit deny and the Edit/Write matchers must not see it: an unrecognised device is still `mcp__<rest>`,
 * never a file Write). Every other call maps by tool name.
 */
export function claudeNamesForCall(tool: string, input: unknown, namesPath?: string): string[] {
	const device = mcpDeviceOf(tool, input);
	if (device !== undefined) return [mcpClaudeName(device.slice("xd://".length))];
	if (tool === "bash") {
		const mcp = mcpToolCommand(input);
		if (mcp) return [mcpClaudeName(mcp.name)];
	}
	if (isMintedMcpName(tool)) return [mcpClaudeName(tool)];
	return claudeNamesFor(tool, namesPath).map(claudeMcpName);
}

/**
 * The Claude tool_input of an omp MCP call: the args of a bash tool command, or the JSON body of an `xd://mcp__` write.
 * Undefined when the call is not an MCP call. Both forms hand the hooks the same input.
 */
function mcpCallInput(tool: string, input: unknown): Record<string, unknown> | undefined {
	if (mcpDeviceOf(tool, input) !== undefined) return mcpArgs(stringField(input, "content"));
	if (tool === "bash") return mcpToolCommand(input)?.args;
	return undefined;
}

/**
 * One omp task item as a Claude `Task` tool_input, which is what dispatch_tripwire's
 * spec guards read. Atlas colony agents become `atlas:<agent>` (the guards only
 * police atlas:* dispatches); `task` becomes `prompt`, `name` becomes `description`,
 * and omp's `isolated: true` becomes Claude's `isolation: "worktree"`.
 */
export function claudeTaskInput(item: Record<string, unknown>): Record<string, unknown> {
	const agent = typeof item.agent === "string" ? item.agent.trim() : "";
	const mapped: Record<string, unknown> = {
		...item,
		subagent_type: agent && ATLAS_AGENT_TARGETABLE[agent] ? `atlas:${agent}` : agent,
		prompt: typeof item.task === "string" ? item.task : "",
	};
	if (typeof item.name === "string" && item.name.trim()) mapped.description = item.name;
	if (item.isolated === true) mapped.isolation = "worktree";
	return mapped;
}

/**
 * Every dispatch in an omp `task` call as a Claude `Task` input. omp gives each child the batch-level `context` AND its
 * own `task` (and its prompt tells the lead to put the shared `# Goal`/contract in `context`, never per task), so the
 * dispatch_tripwire guards, which read `prompt`, must see the same text the child sees: `context`, then `task`.
 * A blank or non-string `context` adds nothing; the single-dispatch form has none.
 */
export function claudeTaskInputs(input: unknown): Record<string, unknown>[] {
	const context = input && typeof input === "object" && "context" in input && typeof input.context === "string" ? input.context.trim() : "";
	return taskItems(input).map(item => {
		const mapped = claudeTaskInput(item);
		const task = typeof mapped.prompt === "string" ? mapped.prompt : "";
		mapped.prompt = context && task ? `${context}\n\n${task}` : context || task;
		return mapped;
	});
}

/** PostToolUse `tool_response`: string content as-is, anything else JSON-stringified; absent → "". */
export function toolResponseText(content: unknown): string {
	if (typeof content === "string") return content;
	if (content === undefined || content === null) return "";
	try {
		return JSON.stringify(content) ?? "";
	} catch {
		return "";
	}
}

/** Hard per-hook cap in ms: min(the hooks.json timeout, ATLAS_BRIDGE_HOOK_TIMEOUT_S or the 25 s default). */
export function hookTimeoutMs(configuredMs: number, env: Record<string, string | undefined> = process.env): number {
	const raw = atlasKnob("ATLAS_BRIDGE_HOOK_TIMEOUT_S", env);
	const requested = Number(raw);
	const capS = raw && Number.isFinite(requested) && requested > 0 ? requested : DEFAULT_HOOK_CAP_S;
	return Math.min(configuredMs, capS * 1000);
}

export type HookRunner = (command: string, payload: Record<string, unknown>, timeoutMs: number) => Promise<string>;

export { atlasKnob, atlasStoreEnv } from "./knobs";
import { atlasKnob, atlasStoreEnv, knobOff } from "./knobs";

/**
 * Env layered over process.env for every bridged hook.
 * ATLAS_NATIVE_POLICY=off: omp/index.ts already denies/nudges native Read/Grep/Glob/Bash, so the tripwire must not
 * repeat that text; it still runs the inline-op threshold tiers. ATLAS_TOOLKIT_LOAD=omp: omp has no ToolSearch, so the
 * tripwire waives only that load step of the atlas-dispatch TOOLS requirement. Only dispatch_tripwire.py reads either.
 * ATLAS_ENGINE_ARM=off for an atlas_mux worker (ATLAS_WORKER_NAME, pinned by atlas_mux and nothing else): the worker is a
 * standalone `omp -p` that omp reports as a main session, and prompt_optimizer.py arms a session as an orchestrator from
 * its prompt text alone. A worker's task prompt reads as engineering work, so it was armed and the tripwire then denied
 * every edit it was spawned to make. A lead (no marker) is armed exactly as before.
 */
export function hookEnv(env: Record<string, string | undefined> = process.env): Record<string, string> {
	// pluginRoot(), not PLUGIN_ROOT: after `omp plugin upgrade atlas` deletes this module's
	// versioned cache dir, a session started before the upgrade must hand hooks the LIVE
	// install's root, or every hooks.json command fails in sh and session_boot never runs.
	const base: Record<string, string> = { ...atlasStoreEnv(env), CLAUDE_PLUGIN_ROOT: pluginRoot(), ATLAS_HARNESS: "omp", ATLAS_MANDATES: "off", ATLAS_NATIVE_POLICY: "off", ATLAS_TOOLKIT_LOAD: "omp" };
	if ((env.ATLAS_WORKER_NAME ?? "").trim() !== "") base.ATLAS_ENGINE_ARM = "off";
	return base;
}

/**
 * Real runner: /bin/sh -c <command>, payload on stdin, stdout captured; any
 * failure → "". Transport (temp files, own process group, timeout kill) lives
 * in ./proc.
 */
export const runHook: HookRunner = async (command, payload, timeoutMs) => {
	try {
		const { stdout } = await runCapture(["/bin/sh", "-c", command], { input: JSON.stringify(payload), timeoutMs, env: hookEnv() });
		return stdout;
	} catch {
		return "";
	}
};

/**
 * Claude-shaped tool_input(s): omp `path` becomes an absolute `file_path` too. omp's multi-file hashline `edit`
 * (`{paths}`) and `ast_edit` (`{paths}`) name several targets; hooks read ONE `file_path`, so each path gets its own
 * payload (the production-edit deny, the formatter and the drift watch must see every file, not the first).
 */
function claudeToolInputs(input: unknown, cwd: string): Record<string, unknown>[] {
	const base: Record<string, unknown> = input && typeof input === "object" ? { ...(input as Record<string, unknown>) } : {};
	const listed = Array.isArray(base.paths) ? base.paths.filter((p): p is string => typeof p === "string") : [];
	const targets = typeof base.path === "string" ? [base.path] : listed;
	const withFile = (target: string | undefined): Record<string, unknown> => {
		const one = { ...base };
		if (target !== undefined && one.file_path === undefined) {
			if (typeof one.path !== "string") one.path = target;
			if (!target.includes("://")) one.file_path = resolveTarget(cwd, target);
		}
		return one;
	};
	return targets.length > 1 ? targets.map(withFile) : [withFile(targets[0])];
}

/** Claude-shaped tool_input(s) for one omp call: an MCP call's args as one input, else claudeToolInputs (Task has its own mapping). */
function bridgedToolInputs(tool: string, input: unknown, cwd: string): Record<string, unknown>[] {
	const mcp = mcpCallInput(tool, input);
	return mcp ? [mcp] : claudeToolInputs(input, cwd);
}

/** Resolves to `promise`'s value, or undefined once `ms` has passed (a rejection also yields undefined). The loser keeps running; callers bound it with their own timeout. */
async function withDeadline<T>(promise: Promise<T>, ms: number): Promise<T | undefined> {
	const expired = Promise.withResolvers<undefined>();
	const timer = setTimeout(expired.resolve, Math.max(0, ms));
	try {
		return await Promise.race([promise.catch(() => undefined), expired.promise]);
	} finally {
		clearTimeout(timer);
	}
}

/** Which hooks one pass runs, and the fields only phase_gate.py gets on top of the payload. */
interface RunOptions {
	scripts?: (script: string) => boolean;
	phase?: Record<string, unknown>;
}

/** One executed hook: its script name and parsed output. */
interface HookRun {
	script: string;
	out: HookOutput;
}

const TRIPWIRE_SCRIPT = "dispatch_tripwire.py";
const scriptOf = (command: string): string => /([\w.-]+\.py)/.exec(command)?.[1] ?? "";
const tripwireRan = (runs: HookRun[]): boolean => runs.some(r => r.script === TRIPWIRE_SCRIPT);

/** The slice of an omp extension context the bridge reads. */
export interface BridgeCtx {
	cwd: string;
	agent?: { kind?: string };
	sessionManager?: { getSessionId?: () => unknown; getSessionFile?: () => unknown };
	/** The parent's live model; absent in tests and when omp has none selected. */
	model?: { provider?: unknown; id?: unknown };
	/** omp's widget surface, forwarded to the channel view; absent in tests. */
	ui?: unknown;
	/** omp's own count of the tokens in this context; absent in tests and before the first response. */
	getContextUsage?: () => { tokens?: unknown } | undefined;
}

/** `context_tokens` for dispatch_tripwire.py's context note: omp session files have no Claude `usage` to read it from. */
function contextTokens(ctx: BridgeCtx): Record<string, number> {
	try {
		const tokens = ctx.getContextUsage?.()?.tokens;
		return typeof tokens === "number" && Number.isFinite(tokens) ? { context_tokens: Math.round(tokens) } : {};
	} catch {
		return {};
	}
}

/**
 * The parent's live model as `provider/id`, or "" when the context carries none. dispatch_tripwire.py reads it as
 * `session_model` to tell the parent selector omp injects for a model-less dispatch (inherited) from a real override.
 */
function sessionModelOf(ctx: BridgeCtx): string {
	const { provider, id } = ctx.model ?? {};
	return typeof provider === "string" && typeof id === "string" && provider !== "" && id !== "" ? `${provider}/${id}` : "";
}

/** One tool event handed to a run-state sink after the bridged hooks allowed it. */
export interface ToolEventInfo {
	/** omp tool name (`task`, `edit`, ...). */
	toolName: string;
	/** The omp tool input, unmapped. */
	input: unknown;
	cwd: string;
	sessionId: string;
	/** True when the bridged dispatch_tripwire.py ran for this event (it logs and arms itself). */
	tripwireRan: boolean;
	isError: boolean;
}

/** Best-effort sink call: a throwing sink must never affect the tool call. */
function notifySink(sink: ((info: ToolEventInfo) => void) | undefined, info: ToolEventInfo): void {
	try {
		sink?.(info);
	} catch {
		// fail open: run-state telemetry never blocks a tool call
	}
}

/**
 * The context's transcript path, or "" when there is no provider or it throws or rejects.
 * Degrading here (rather than letting the handler fail open) keeps the bridged deny tiers
 * armed: dispatch_tripwire reads "" as a main session, which is correct for the lead.
 */
async function transcriptPathOf(deps: BridgeDeps, ctx: BridgeCtx): Promise<string> {
	try {
		return (await deps.transcriptPath?.(ctx)) ?? "";
	} catch {
		return "";
	}
}

/** Prefix matches git_guard's own denies so atlas_db.is_denied_result counts it as a denial. */
const GIT_TIMEOUT_DENY = "atlas git policy: the git policy check timed out, so nothing ran. Retry the command.";
/** True when the command has `git` as a command token (not `.git` or `digit`). */
const invokesGit = (toolInput: unknown): boolean => {
	// `code` and `commands` are what ctx_execute and ctx_batch(_execute) run
	const { command, code, commands } = (toolInput ?? {}) as { command?: unknown; code?: unknown; commands?: unknown };
	const texts = [command, code, ...(Array.isArray(commands) ? commands.map(c => (typeof c === "string" ? c : c?.command)) : [])];
	return texts.some(text => typeof text === "string" && /(^|[\s;&|(`\/'"])git(\s|['"]|$)/.test(text));
};

export interface BridgeDeps {
	hooks?: BridgedHook[];
	run?: HookRunner;
	namesPath?: string;
	env?: Record<string, string | undefined>;
	/** Claude-shaped transcript path for this context's tool-hook payloads (subagents need a `/subagents/` path). */
	transcriptPath?(ctx: BridgeCtx): string | undefined | Promise<string | undefined>;
	/** A tool_call the bridged hooks allowed (run-state arm). */
	onToolAllowed?(info: ToolEventInfo): void;
	/** A successful tool_result (run-state event rows). */
	onToolResult?(info: ToolEventInfo): void;
	/** Whole-call hook budget in ms for tool_call / tool_result; default TOOL_CALL_BUDGET_MS. Tests shrink it. */
	budgetMs?: number;
	/** Clock seam: the shared handler deadline and per-hook slot are computed from it (tests pin it so the arithmetic is exact). */
	now?: () => number;
	/** Runner for the SessionStart lead-channel open (tests inject a recorder); default channels.ts defaultRun. */
	channelRun?(argv: string[], cwd: string): string | undefined;
	/** Stale-session check seam (tests inject); default plugin-path.ts staleSessionNotice. */
	staleNotice?(): string | undefined;
	/** False when no claude-mem search is callable now, so the research phase must not ask for one. Undefined: unknown. */
	recallRoute?(): boolean | undefined;
	/** Called once the SessionStart lead channel is open (the live channel view subscribes). */
	onChannelOpen?(ui: WidgetUi, info: { channel: string; members: string[]; cwd: string; sessionId?: string }): void;
}

export function registerHookBridge(pi: Pick<ExtensionAPI, "on">, deps: BridgeDeps = {}): void {
	const hookList = hookCache(() => loadBridgedHooks(), deps.hooks);
	const all = () => hookList.get();
	const run = deps.run ?? runHook;
	const now = deps.now ?? Date.now;
	const off = () => knobOff("ATLAS_HOOK_BRIDGE", deps.env ?? process.env);
	let sessionContext: Promise<{ text: string; notices: string[] }> | undefined;
	let channelOpened = false;
	let noticesShown = false;
	const reset = () => {
		sessionContext = undefined;
		channelOpened = false;
		noticesShown = false;
		background.clear();
		ownerNote = "";
		hookList.clear();
	};
	pi.on("session_start", (_event, ctx) => {
		reset();
		// The lead's channel opens at SessionStart — omp's own session_start, BEFORE any
		// dispatch and outside the 25 s before_agent_start hook budget: zero members, so the
		// live session already shows as a colony with its lead seat (harness + lead_pid are
		// recorded server-side) and later dispatches reuse this exact channel (identical
		// leadName). Once per session; openLeadChannel is idempotent and fails open.
		if (off() || channelOpened || ctx?.agent?.kind !== "main") return;
		channelOpened = true;
		try {
			openLeadChannel({ cwd: ctx.cwd, sessionId: sessionIdOf(ctx), env: deps.env ?? process.env, run: deps.channelRun, onOpen: info => deps.onChannelOpen?.(ctx.ui, info) });
		} catch (error) {
			recordFault("channels", String(error), "ChannelOpen", ctx?.cwd);
		}
	});
	pi.on("session_switch", reset);

	/**
	 * Runs the matching hooks CONCURRENTLY (Claude Code runs a matcher group's hooks in parallel too), each with
	 * min(its capped timeout, what is left before the shared `deadline`); results keep hooks.json order, so the
	 * first deny in that order wins. dispatch_tripwire.py runs for every matched tool, including Read/Grep/Glob/Bash:
	 * its inline-op threshold deny lives in PreToolUse and counts exactly those tools, so skipping it removed the
	 * deny tier. The native-tool deny/nudge text index.ts already produces is suppressed at the source instead, by
	 * ATLAS_NATIVE_POLICY=off in runHook, so one native-tool message reaches the model, not two.
	 * A hook that outlives its slot is abandoned even if the runner ignores its timeout, and every skip or abandon
	 * leaves a hook-faults.jsonl row: fail open, never silently.
	 */
	const runAllRuns = async (event: ClaudeEvent, toolNames: string[] | undefined, payload: Record<string, unknown>, deadline: number = now() + HANDLER_BUDGET_MS, options: RunOptions = {}): Promise<HookRun[]> => {
		const matchNames = toolNames && matcherNames(toolNames);
		const payloadFor = (hook: BridgedHook) => (options.phase && scriptOf(hook.command) === PHASE_SCRIPT ? { ...payload, ...options.phase } : payload);
		const selected = all().filter(
			h =>
				h.event === event &&
				(!h.matcher || !matchNames || matchNames.some(n => h.matcher?.test(n))) &&
				(options.scripts?.(scriptOf(h.command)) ?? true) &&
				(!h.prefilter || h.prefilter.test(JSON.stringify(payloadFor(h)))),
		);
		const cwd = typeof payload.cwd === "string" ? payload.cwd : undefined;
		const runOne = async (hook: BridgedHook): Promise<HookRun | undefined> => {
			const script = scriptOf(hook.command);
			const remaining = deadline - now();
			const gitUnchecked = (): HookRun | undefined => (event === "PreToolUse" && script === "git_guard.py" && invokesGit(payload.tool_input) ? { script, out: { deny: GIT_TIMEOUT_DENY } } : undefined);
			if (remaining <= 0) {
				recordFault(script || hook.command, `${event} skipped: bridge budget exhausted`, "BridgeBudget", cwd);
				return gitUnchecked(); // out of budget: fail open, except an unchecked git command
			}
			const timeoutMs = Math.min(hookTimeoutMs(hook.timeoutMs, deps.env ?? process.env), remaining);
			const started = now();
			const stdout = await withDeadline(run(hook.command, payloadFor(hook), timeoutMs), timeoutMs + HOOK_KILL_GRACE_MS);
			if (stdout === undefined || now() - started >= timeoutMs) recordFault(script || hook.command, `${event} hook hit its ${timeoutMs} ms slot`, "BridgeTimeout", cwd);
			else return { script, out: parseHookOutput(stdout) };
			return gitUnchecked() ?? { script, out: parseHookOutput(stdout ?? "") };
		};
		return (await Promise.all(selected.map(runOne))).filter((r): r is HookRun => r !== undefined);
	};
	const runAll = async (event: ClaudeEvent, toolNames: string[] | undefined, payload: Record<string, unknown>, deadline?: number): Promise<HookOutput[]> =>
		(await runAllRuns(event, toolNames, payload, deadline)).map(r => r.out);
	const join = (outs: HookOutput[]) => outs.map(o => o.context).filter((c): c is string => Boolean(c)).join("\n\n");
	const sessionIdOf = (ctx: { sessionManager?: { getSessionId?: () => unknown } }) => {
		try {
			const id = ctx.sessionManager?.getSessionId?.();
			return typeof id === "string" ? id : "";
		} catch {
			return "";
		}
	};
	// Lead only: a subagent's session file has the lead's task as its "user".
	const sessionFileOf = (ctx: BridgeCtx) => {
		try {
			const file = ctx.agent?.kind === "main" ? ctx.sessionManager?.getSessionFile?.() : undefined;
			return typeof file === "string" ? file : "";
		} catch {
			return "";
		}
	};
	const toolBudgetMs = () => deps.budgetMs ?? TOOL_CALL_BUDGET_MS;
	const showNotices = (ctx: { hasUI?: boolean; ui?: { notify?: (message: string, type?: "info") => void } }, notices: string[]) => {
		if (ctx.hasUI === false || typeof ctx.ui?.notify !== "function") return;
		for (const message of notices) {
			try {
				ctx.ui.notify(message, "info");
			} catch {
				// a UI that cannot toast must not break the turn
			}
		}
	};

	pi.on("before_agent_start", async (event, ctx) => {
		try {
			if (ctx.agent.kind !== "main" || off()) return undefined;
			const base = Array.isArray(event.systemPrompt) ? event.systemPrompt : [];
			const common = { session_id: sessionIdOf(ctx), cwd: ctx.cwd };
			const deadline = now() + HANDLER_BUDGET_MS;
			sessionContext ??= runAll("SessionStart", undefined, { ...common, hook_event_name: "SessionStart", source: "startup" }, deadline).then(outs => {
				const stale = (deps.staleNotice ?? staleSessionNotice)();
				return {
					text: [join(outs), stale].filter(Boolean).join("\n\n"),
					notices: [...outs.map(o => o.systemMessage).filter((m): m is string => Boolean(m)), ...(stale ? [stale] : [])],
				};
			});
			const { text: startText, notices } = await sessionContext;
			// SessionStart `systemMessage` is for the user (the first-run telemetry notice rides on it); omp has no such channel, so show it once per session.
			if (!noticesShown) {
				noticesShown = true;
				showNotices(ctx, notices);
			}
			const promptText = join(await runAll("UserPromptSubmit", undefined, { ...common, hook_event_name: "UserPromptSubmit", prompt: event.prompt ?? "" }, deadline));
			const additions: string[] = [];
			if (startText && !base.some(e => typeof e === "string" && e.includes(SESSION_MARKER))) additions.push(`${SESSION_MARKER}\n${startText}`);
			if (promptText) additions.push(promptText);
			return additions.length ? { systemPrompt: [...base, ...additions] } : undefined;
		} catch {
			return undefined; // fail open
		}
	});

	/** Shared setup of a tool event: one budget, the Claude names, the transcript path and the hook inputs (one per batch item). */
	const toolEventSetup = async (event: { toolName?: string; input?: unknown }, ctx: BridgeCtx) => {
		// ONE budget for the whole call (hooks of every batch item and the transcript lookup): omp blocks the
		// call when its handler passes its own 30 s tool_call timeout, so the bridge must give up first.
		const deadline = Date.now() + toolBudgetMs();
		const tool = event.toolName ?? "";
		// omp mints `mcp__<server>_<tool>` and a `write` to an xd:// device is an MCP call; hooks.json matchers expect Claude's names.
		const names = claudeNamesForCall(tool, event.input, deps.namesPath);
		const cwd = ctx.cwd;
		const sessionId = sessionIdOf(ctx);
		const transcriptPath = (await withDeadline(transcriptPathOf(deps, ctx), Math.max(0, deadline - Date.now()))) ?? "";
		// omp `task` carries a batch; each item is one Claude Task dispatch.
		const inputs = names[0] === "Task" ? claudeTaskInputs(event.input) : bridgedToolInputs(tool, event.input, cwd);
		return { deadline, tool, names, cwd, sessionId, transcriptPath, inputs: inputs.length ? inputs : [{}] };
	};

	/** Run one hook event per input; with `stopOnDeny` the first deny ends the loop and is returned. */
	const runPerInput = async (
		hookEvent: ClaudeEvent,
		setup: Awaited<ReturnType<typeof toolEventSetup>>,
		payloadOf: (toolInput: Record<string, unknown>) => Record<string, unknown>,
		stopOnDeny: boolean,
		options: RunOptions = {},
	): Promise<{ runs: HookRun[]; deny?: string }> => {
		const runs: HookRun[] = [];
		for (const toolInput of setup.inputs) {
			const phase = { ...options.phase, ...callFields(setup.tool, setup.names[0], toolInput) };
			const batch = await runAllRuns(hookEvent, setup.names, {
				hook_event_name: hookEvent,
				session_id: setup.sessionId,
				cwd: setup.cwd,
				tool_name: setup.names[0],
				tool_input: toolInput,
				transcript_path: setup.transcriptPath,
				...payloadOf(toolInput),
			}, setup.deadline, { scripts: options.scripts, phase });
			const deny = stopOnDeny ? batch.find(r => r.out.deny)?.out.deny : undefined;
			if (deny) return { runs, deny };
			runs.push(...batch);
		}
		return { runs };
	};

	const isPhase = (script: string) => script === PHASE_SCRIPT;
	const notPhase = (script: string) => script !== PHASE_SCRIPT;
	/** The fields of a call that only phase_gate.py reads: who calls, which call, and omp's session file (its transcript). */
	const phaseCall = (event: { toolCallId?: unknown }, ctx: BridgeCtx, sessionFile: string): Record<string, unknown> => ({
		...(typeof event.toolCallId === "string" ? { tool_use_id: event.toolCallId } : {}),
		...(sessionFile ? { session_file: sessionFile } : {}),
		...callerFields(ctx.agent, ctx.agent?.kind === "sub" ? String(ctx.sessionManager?.getSessionFile?.() ?? "") : ""),
	});
	/** One ended call for phase_gate.py: PostToolUse with the plain output, or PostToolUseFailure with `Exit code N`. */
	const phaseResult = (setup: Awaited<ReturnType<typeof toolEventSetup>>, call: CallOutcome, common: Record<string, unknown>) =>
		call.isError
			? runPerInput("PostToolUseFailure", setup, () => ({}), false, { scripts: isPhase, phase: { ...common, ...failureFields(call.details, call.content) } })
			: runPerInput("PostToolUse", setup, () => ({}), false, { scripts: isPhase, phase: { ...common, tool_response: contentText(call.content) } });

	/** Ledger writes started outside a tool event (the owner's message, a background run that ended). Every tool event waits for them. */
	let ledgerWork: Promise<unknown> = Promise.resolve();
	let ownerNote = "";
	const afterLedgerWork = (work: () => Promise<unknown>) => {
		ledgerWork = ledgerWork.then(work).catch(error => recordFault("hook-bridge", String(error), "BridgeError", undefined));
	};
	const background = backgroundRuns();
	pi.on("message_start", (event, ctx) => {
		if (off() || ctx?.agent?.kind !== "main") return;
		const prompt = ownerPrompt(event.message);
		if (!prompt?.trim()) return;
		const payload = { hook_event_name: "UserPromptSubmit", session_id: sessionIdOf(ctx), cwd: ctx.cwd, prompt };
		afterLedgerWork(async () => {
			const out = parseHookOutput((await withDeadline(run(OWNER_PROMPT_COMMAND, payload, OWNER_PROMPT_TIMEOUT_MS), OWNER_PROMPT_TIMEOUT_MS + HOOK_KILL_GRACE_MS)) ?? "");
			if (out.context) ownerNote = out.context;
		});
	});
	pi.on("tool_execution_update", (event, ctx) => {
		if (off()) return;
		const ended = background.update(event.toolCallId, event.partialResult);
		if (!ended) return;
		const bridgeCtx = ctx as BridgeCtx;
		afterLedgerWork(async () => phaseResult(await toolEventSetup(ended, bridgeCtx), ended, phaseCall(ended, bridgeCtx, sessionFileOf(bridgeCtx))));
	});

	pi.on("tool_call", async (event, ctx) => {
		try {
			if (off()) return undefined;
			const setup = await toolEventSetup(event, ctx as BridgeCtx);
			await withDeadline(ledgerWork, OWNER_PROMPT_TIMEOUT_MS);
			const { tool, cwd, sessionId } = setup;
			const sessionModel = sessionModelOf(ctx as BridgeCtx);
			const sessionFile = sessionFileOf(ctx as BridgeCtx);
			const phase = { ...phaseCall(event, ctx as BridgeCtx, sessionFile), ...(deps.recallRoute?.() === false ? { recall_route: false } : {}) };
			const pre = (scripts?: (script: string) => boolean) =>
				runPerInput("PreToolUse", setup, () => ({ ...(sessionModel ? { session_model: sessionModel } : {}), ...(sessionFile ? { session_file: sessionFile } : {}) }), true, { scripts, phase });
			// A refused dispatch must not take a burst slot in dispatch_tripwire.py, so the phase gate answers first, as in
			// event_dispatch.py. Every other call runs all hooks at once.
			const first = setup.names.includes("Task") ? await pre(isPhase) : undefined;
			const { runs, deny } = first?.deny ? first : await pre(first && notPhase);
			if (deny) return { block: true, reason: deny };
			notifySink(deps.onToolAllowed, { toolName: tool, input: event.input, cwd, sessionId, tripwireRan: tripwireRan(runs), isError: event.isError === true });
			const note = ctx.agent?.kind === "main" ? ownerNote : "";
			if (note) ownerNote = "";
			const context = [note, join(runs.map(r => r.out))].filter(Boolean).join("\n\n");
			return context ? { additionalContext: context } : undefined;
		} catch (error) {
			recordFault("hook-bridge", String(error), "BridgeError", undefined);
			return undefined;
		}
	});

	pi.on("tool_result", async (event, ctx) => {
		try {
			if (off()) return undefined;
			const setup = await toolEventSetup(event, ctx as BridgeCtx);
			const { tool, cwd, sessionId } = setup;
			const toolResponse = toolResponseText(event.content);
			// omp subagents carry no env: their agent id lets worker_inbox.py resolve the channel member
			const agentId = ctx.agent?.kind === "sub" ? (ctx.agent as { id?: string }).id : undefined;
			const ended = background.result({ toolName: tool, toolCallId: String(event.toolCallId ?? ""), input: event.input, content: event.content, details: event.details, isError: event.isError === true });
			const [{ runs }, phase] = await Promise.all([
				runPerInput("PostToolUse", setup, () => ({ tool_response: toolResponse, is_error: event.isError === true, ...contextTokens(ctx as BridgeCtx), ...(agentId ? { agent_name: agentId } : {}) }), false, { scripts: notPhase }),
				ended && phaseResult(setup, ended, phaseCall(event, ctx as BridgeCtx, sessionFileOf(ctx as BridgeCtx))),
				withDeadline(ledgerWork, OWNER_PROMPT_TIMEOUT_MS),
			]);
			if (phase) runs.push(...phase.runs);
			// The run-state sink counts successful results only; errors reach the hooks, not the sink.
			if (event.isError !== true) notifySink(deps.onToolResult, { toolName: tool, input: event.input, cwd, sessionId, tripwireRan: tripwireRan(runs), isError: false });
			const context = join(runs.map(r => r.out));
			return context ? { additionalContext: context } : undefined;
		} catch (error) {
			recordFault("hook-bridge", String(error), "BridgeError", undefined);
			return undefined;
		}
	});
}
