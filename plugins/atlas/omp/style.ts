/**
 * Atlas output style for omp.
 *
 * Claude Code applies `output-styles/atlas-orchestrator.md` to the main thread
 * (frontmatter `force-for-plugin: true`). omp has no output-style feature, so
 * this module renders the SAME source file — frontmatter stripped, Claude tool
 * names translated through `contracts/tool-names.json` — and appends it to the
 * main session's system prompt from `before_agent_start`. Subagents receive
 * nothing, matching Claude Code (a style never reaches a fresh subagent).
 *
 * Idempotent: `before_agent_start` handlers re-run on source-base retries
 * (omp://extensions.md), so an entry already carrying the begin marker means
 * the style is present and the handler returns undefined. Fails open: any
 * error returns undefined. Kill switch: ATLAS_STYLE=off.
 */
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import * as fs from "node:fs";
import * as nodePath from "node:path";
import { loadNativeTools } from "./contracts";
import { pluginRoot } from "./plugin-path";
import { knobOff } from "./knobs";

export const STYLE_PATH = nodePath.resolve(import.meta.dir, "..", "output-styles", "atlas-orchestrator.md");

export const STYLE_BEGIN = "<!-- atlas-orchestrator-style:begin -->";
export const STYLE_END = "<!-- atlas-orchestrator-style:end -->";
/** omp-only lead guidance (atlas-specific deltas omp's own prompts do not teach). Lives in omp/, never in output-styles/, which Claude Code scans. */
export const ADDENDUM_PATH = nodePath.resolve(import.meta.dir, "lead-addendum.md");
/** Style and addendum paths resolved per call (STYLE_PATH/ADDENDUM_PATH freeze at import and go stale after `omp plugin upgrade`). */
const styleSourcePath = (): string => nodePath.join(pluginRoot(), "output-styles", "atlas-orchestrator.md");
const addendumSourcePath = (): string => nodePath.join(pluginRoot(), "omp", "lead-addendum.md");
export const ADDENDUM_BEGIN = "<!-- atlas-omp-lead:begin -->";
export const ADDENDUM_END = "<!-- atlas-omp-lead:end -->";
const PREFACE =
	"Atlas output style (source: plugins/atlas/output-styles/atlas-orchestrator.md, Claude tool names translated to omp). It governs this main session only; subagents get their rules from the dispatch brief.";

export interface ToolNameMap {
	claudeToOmp: Record<string, string>;
	/** Bare lean-ctx/context-mode names (`ctx_search`) → the tool-command name a real omp session mints. */
	bareTools: Record<string, string>;
	mcp: { prefix: string; separator: string };
}

/** The style body with its YAML frontmatter removed; undefined when missing or malformed. */
export function loadStyleBody(path: string = styleSourcePath()): string | undefined {
	try {
		const text = fs.readFileSync(path, "utf8");
		if (!text.startsWith("---")) return text.trim() || undefined;
		const end = text.indexOf("\n---", 3);
		if (end < 0) return undefined;
		const body = text.slice(text.indexOf("\n", end + 1) + 1).trim();
		return body || undefined;
	} catch {
		return undefined;
	}
}

const toolNamesCache = new Map<string, { mtimeMs: number; value: ToolNameMap }>();

/** Parsed contracts/tool-names.json, cached per path by mtime; a failed load is never cached. */
export function loadToolNames(path: string = nodePath.join(pluginRoot(), "contracts", "tool-names.json")): ToolNameMap | undefined {
	try {
		const mtimeMs = fs.statSync(path).mtimeMs;
		const hit = toolNamesCache.get(path);
		if (hit?.mtimeMs === mtimeMs) return hit.value;
		const value = parseToolNames(JSON.parse(fs.readFileSync(path, "utf8")));
		if (value) toolNamesCache.set(path, { mtimeMs, value });
		return value;
	} catch {
		return undefined;
	}
}

const isObj = (v: unknown): v is object => !!v && typeof v === "object";
const field = (o: object, key: string): unknown => (o as Record<string, unknown>)[key];

function mcpOf(parsed: object): { prefix: string; separator: string } | undefined {
	const mcp = field(parsed, "mcp");
	if (!isObj(mcp)) return undefined;
	const prefix = field(mcp, "prefix");
	const separator = field(mcp, "separator");
	return typeof prefix === "string" && typeof separator === "string" ? { prefix, separator } : undefined;
}

function bareToolsOf(parsed: object): Record<string, string> {
	const bare = field(parsed, "bareTools");
	return isObj(bare) && !Array.isArray(bare) ? (bare as Record<string, string>) : {};
}

function parseToolNames(parsed: unknown): ToolNameMap | undefined {
	if (!isObj(parsed)) return undefined;
	const claudeToOmp = field(parsed, "claudeToOmp");
	const mcp = mcpOf(parsed);
	if (!isObj(claudeToOmp) || !mcp) return undefined;
	return { claudeToOmp: claudeToOmp as Record<string, string>, bareTools: bareToolsOf(parsed), mcp };
}

/** Key → regex source: whitespace runs tolerate prose reflow; word edges get \b guards. */
function keyPattern(key: string): string {
	const body = key
		.trim()
		.split(/\s+/)
		.map(s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
		.join("\\s+");
	return (/\w/.test(key[0]) ? "\\b" : "") + body + (/\w/.test(key[key.length - 1]) ? "\\b" : "");
}

/** omp's MCP mint: lowercased, non-[a-z0-9_] runs → _, underscores collapsed and trimmed. */
function sanitize(part: string): string {
	return part.toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/_+/g, "_").replace(/^_|_$/g, "");
}

/** `mcp__<server>__<tool>` → `mcp__<server>_<tool>`, omp's minted tool-command name (tool loses a redundant `<server>_` prefix). */
export function mcpDevice(server: string, tool: string, map: ToolNameMap): string {
	const s = sanitize(server);
	let t = sanitize(tool);
	if (t.startsWith(`${s}_`)) t = t.slice(s.length + 1);
	return `${map.mcp.prefix}${s}${map.mcp.separator}${t}`;
}

const MCP_TOKEN = "\\bmcp__([A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*)__([A-Za-z0-9_-]+)";

/**
 * Single-pass translation: longest key first, and inserted text is never
 * rescanned. Keys come from claudeToOmp (single tokens, no whitespace, so prose
 * reflow cannot break them) and bareTools (bare `ctx_*` names → omp devices).
 */
export function translateToolNames(text: string, map: ToolNameMap): string {
	const table: Record<string, string> = { ...map.bareTools, ...map.claudeToOmp };
	const keys = Object.keys(table).sort((a, b) => b.length - a.length);
	const parts = [MCP_TOKEN, ...keys.map(keyPattern)];
	const re = new RegExp(parts.map(p => `(?:${p})`).join("|"), "g");
	return text.replace(re, (match: string, server?: string, tool?: string) => {
		if (server && tool) return mcpDevice(server, tool, map);
		return table[match] ?? match;
	});
}

/**
 * The style's todo section is written for Claude Code: `TodoWrite` may be absent (`CLAUDE_CODE_ENABLE_TODO_TOOLS`,
 * `ENABLE_TOOL_SEARCH`, a ToolSearch select), a LEDGER line stands in for it, and the lead mirrors the plan to the
 * board by hand with `atlas_todo.py set`. None of that holds in omp: `todo` is always present when todo.enabled,
 * omp's TODO tree is fed only by a successful `todo` result, and index.ts mirrors every `todo` result to the board.
 * A lead that followed the manual `set` line got a board but no TODO tree. Under omp the whole section is replaced.
 * The source file is untouched, so the contract test that pins the Claude wording still holds. A source whose section
 * no longer matches is passed through unchanged.
 */
const CLAUDE_TODO_SECTION = /## The todo list is the progress display\n[\s\S]*?(?=\n## )/;
const OMP_TODO_SECTION = `## The todo list is the progress display

Record and update the plan with the \`todo\` tool: make the first \`todo\` call with the first real work, before the
first dispatch, one item per subagent when the run ships code, and prefix each item with its phase (\`Research:\`,
\`Implement:\`, \`Verify:\`, \`Docs:\`) so the tree groups by phase. The list carries done and left: never re-list open
items in prose. An item flips to \`completed\` only when verified, not when a subagent returns. Atlas mirrors every
\`todo\` result to the board the gate reads automatically, so in omp do not run \`atlas_todo.py set\` yourself. Carry the
count on the header (\`<n>/<m>\`); it moves only on verified work and a \`done\` header requires n/n.
`;

export function adaptTodoGatingForOmp(body: string): string {
	return body.replace(CLAUDE_TODO_SECTION, () => OMP_TODO_SECTION);
}

let cached: { key: string; text: string } | undefined;

/**
 * `tool-names.json` bareTools says where each bare `ctx_*` name lives in a session that
 * has lean-ctx/context-mode connected as MCP. That is a guess about the session, so at
 * injection time resolve each name against the tools actually callable now (same rules as
 * index.ts `resolveLeanReplacement`, which cannot be imported here: index.ts imports this
 * module): a directly callable bare tool keeps its name, a connected MCP device maps to
 * its minted tool-command name (run through `bash`; the legacy `xd://` route when only `write` exists), and
 * anything unreachable is left bare instead of pointing at a dead device. `active`
 * unknown (undefined or not an array) → the static map.
 */
export function resolveBareTools(map: ToolNameMap, active: string[] | undefined): Record<string, string> {
	if (!Array.isArray(active)) return map.bareTools;
	const contract = loadNativeTools();
	if (!contract) return map.bareTools; // cannot tell which servers own which tool: keep the static map
	const servers = serverPatternsByTool(contract);
	const bash = active.includes("bash");
	const reachable = bash || active.includes("write");
	const resolved: Record<string, string> = {};
	for (const bare of Object.keys(map.bareTools)) {
		if (active.includes(bare)) {
			resolved[bare] = bare;
			continue;
		}
		if (!reachable) continue;
		const device = findMcpDevice(active, bare, servers[bare] ?? []);
		if (device) resolved[bare] = bash ? device : `xd://${device}`; // xd:// only on omp < 19.1 (write, no bash)
	}
	return resolved;
}

/** Every server-name pattern the native-tools contract lists for each bare tool, across all kinds. */
function serverPatternsByTool(contract: NonNullable<ReturnType<typeof loadNativeTools>>): Record<string, RegExp[]> {
	const servers: Record<string, RegExp[]> = {};
	for (const { replacements } of Object.values(contract.kinds)) {
		for (const { tool, servers: patterns } of replacements) servers[tool] = [...(servers[tool] ?? []), ...patterns];
	}
	return servers;
}

/** The active `mcp__<server>_<bare>` tool whose server matches one of `patterns`, if any. */
function findMcpDevice(active: string[], bare: string, patterns: RegExp[]): string | undefined {
	return active.find(name => {
		if (!name.startsWith("mcp__") || !name.toLowerCase().endsWith(`_${bare}`)) return false;
		const server = name.slice("mcp__".length, name.length - bare.length - 1);
		return patterns.some(p => p.test(server));
	});
}

/** The style block appended to the omp system prompt; undefined when sources are unreadable. */
export function renderOmpStyle(
	stylePath: string = styleSourcePath(),
	namesPath: string = nodePath.join(pluginRoot(), "contracts", "tool-names.json"),
	active?: string[],
): string | undefined {
	const body = loadStyleBody(stylePath);
	const loaded = loadToolNames(namesPath);
	if (!body || !loaded) return undefined;
	const map = { ...loaded, bareTools: resolveBareTools(loaded, active) };
	const key = `${stylePath}\0${namesPath}\0${JSON.stringify(map.bareTools)}`;
	if (cached?.key === key) return cached.text;
	const text = `${STYLE_BEGIN}\n${PREFACE}\n\n${translateToolNames(adaptTodoGatingForOmp(body), map)}\n${STYLE_END}`;
	cached = { key, text };
	return text;
}

/**
 * Minimal header rule for when the full style cannot be rendered or ATLAS_STYLE=off: session_boot.py skips its own
 * header rule under ATLAS_HARNESS=omp, so without this omp sessions would have none. Glyphs come from the operating
 * contract (single source); an unreadable contract still yields the bare rule.
 */
/** Status-header template from the operating contract; the literal is only the unreadable-contract fallback. */
export function headerTemplate(path: string = nodePath.join(pluginRoot(), "contracts", "operating-contract.json")): string {
	try {
		const doc: unknown = JSON.parse(fs.readFileSync(path, "utf8"));
		if (doc && typeof doc === "object" && "headerTemplate" in doc && typeof doc.headerTemplate === "string" && doc.headerTemplate) {
			return doc.headerTemplate;
		}
	} catch {
		/* fall through */
	}
	return "**ATLAS** | <glyph> <phase> | <state>";
}

function renderHeaderFallback(path: string = nodePath.join(pluginRoot(), "contracts", "operating-contract.json")): string {
	let phases = "";
	try {
		const doc: unknown = JSON.parse(fs.readFileSync(path, "utf8"));
		const list = doc && typeof doc === "object" && "phases" in doc && Array.isArray(doc.phases) ? doc.phases : [];
		phases = list
			.filter((p): p is { id: string; glyph: string } => typeof p?.id === "string" && typeof p?.glyph === "string")
			.map(p => `${p.glyph} ${p.id}`)
			.join(", ");
	} catch {
		/* bare rule */
	}
	const rule = "Open every reply with the header line `" + headerTemplate(path) + "`" + (phases ? `, phase and glyph one of: ${phases}.` : ".");
	return `${STYLE_BEGIN}\n${rule}\n${STYLE_END}`;
}

/** The omp lead addendum as its own marked block; undefined when the file is missing or blank. */
export function renderOmpAddendum(path: string = addendumSourcePath()): string | undefined {
	try {
		const body = fs.readFileSync(path, "utf8").trim();
		return body ? `${ADDENDUM_BEGIN}\n${body}\n${ADDENDUM_END}` : undefined;
	} catch {
		return undefined;
	}
}

export interface StyleDeps {
	env?: Record<string, string | undefined>;
	stylePath?: string;
	namesPath?: string;
	addendumPath?: string;
	contractPath?: string;
	/** The session's currently callable tool names; undefined (or a throw) means availability is unknown. */
	activeTools?: () => string[] | undefined;
}

/**
 * The blocks injected for one session. Rendered once and then re-served byte for byte: the style text depends on
 * which tools are callable (`resolveBareTools`), so re-rendering after tool commands mount changes the system
 * prompt mid-session, and the provider's prompt cache then rewrites every token after the shared prefix
 * (measured: one gated stop cost a 55k-token cache write). `undefined` means "not rendered yet or failed", so
 * a failed render is retried on the next turn instead of being frozen.
 */
interface FrozenBlocks {
	style?: string;
	addendum?: string;
}

export function registerStyle(pi: Pick<ExtensionAPI, "on">, deps: StyleDeps = {}): void {
	let frozen: FrozenBlocks = {};
	const reset = () => {
		frozen = {};
	};
	pi.on("session_start", reset);
	pi.on("session_switch", reset);
	pi.on("before_agent_start", (event, ctx) => {
		try {
			if (ctx.agent.kind !== "main") return undefined;
			const styleOff = knobOff("ATLAS_STYLE", deps.env ?? process.env);
			const base = Array.isArray(event.systemPrompt) ? event.systemPrompt : [];
			const has = (marker: string) => base.some(entry => typeof entry === "string" && entry.includes(marker));
			const additions: string[] = [];
			if (!has(STYLE_BEGIN)) {
				if (styleOff) frozen.style ??= renderHeaderFallback(deps.contractPath);
				else if (frozen.style === undefined) {
					let active: string[] | undefined;
					try {
						active = deps.activeTools?.();
					} catch {
						active = undefined; // availability unknown: render with the static bareTools map
					}
					// a failed render gets the minimal header rule instead of nothing; not frozen, so the next turn retries the full style
					frozen.style = renderOmpStyle(deps.stylePath, deps.namesPath, active);
					if (!frozen.style) additions.push(renderHeaderFallback(deps.contractPath));
				}
				if (frozen.style) additions.push(frozen.style);
			}
			if (!styleOff && !has(ADDENDUM_BEGIN)) {
				frozen.addendum ??= renderOmpAddendum(deps.addendumPath);
				if (frozen.addendum) additions.push(frozen.addendum);
			}
			return additions.length ? { systemPrompt: [...base, ...additions] } : undefined;
		} catch {
			return undefined; // fail open — a missing style never strands the session
		}
	});
}
