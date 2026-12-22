// Agent definitions for atlas_agent: load the plugin and department agent files and translate them for Pi.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

const PLUGINS = join(import.meta.dirname, "..", "plugins");
const DEPARTMENTS = join(PLUGINS, "armada", "skills", "armada", "departments");

export interface Agent {
	prompt: string;
	/** Plugin root the agent file belongs to. */
	root: string;
	/** Present when the file has `tools:`: the complete allowlist, in Pi names. */
	tools?: string[];
	excluded: string[];
	model?: string;
	effort?: string;
	/** No armada connectors allowed, so the child need not start any. */
	noConnectors: boolean;
}

// Pi built-ins (docs/cli.md, "Built-in"): Glob is `find`. Claude tools with no Pi equivalent are dropped.
const BUILTINS: Record<string, string> = { Read: "read", Grep: "grep", Glob: "find", Bash: "bash", Edit: "edit", MultiEdit: "edit", Write: "write" };

// Pi names MCP tools mcp__<server>__<tool> with every other character replaced by "_" (docs/mcp.md). Claude's
// plugin form mcp__plugin_<plugin>_<server>__<tool> loses its plugin prefix: connectors.ts registers bare names.
function mcpName(claude: string): string {
	const [, server = "", tool] = claude.split("__");
	const bare = server.replace(/^plugin_[^_]+_/, "");
	return ["mcp", bare, tool ?? "*"].join("__").replace(/[^A-Za-z0-9_*]/g, "_");
}

function piTools(claude: string[]): string[] {
	const mapped = claude.flatMap((name) => (name.startsWith("mcp__") ? mcpName(name) : (BUILTINS[name] ?? [])));
	return [...new Set(mapped)];
}

/** Frontmatter is flat here: `key: value`, `[a, b]`, `a, b` or a `- item` list under the key. */
function frontmatter(head: string): Record<string, string> {
	const fields: Record<string, string> = {};
	let key = "";
	for (const line of head.split("\n")) {
		const entry = /^([A-Za-z_-]+):\s*(.*)$/.exec(line);
		if (entry) fields[(key = entry[1]!)] = entry[2]!;
		else if (key && /^\s+-\s/.test(line)) fields[key] += `,${line.replace(/^\s+-\s+/, "")}`;
	}
	return fields;
}

const unquote = (value: string) => value.trim().replace(/^["']|["']$/g, "");
const list = (value: string) => value.replace(/[[\]]/g, "").split(",").map(unquote).filter(Boolean);

// ToolSearch intro paragraph with its select list: regex copied from plugins/atlas/omp/gen-agents.ts TOOL_LOAD_BLOCK.
// gen-agents' ompBody is not reused whole: it rewrites to omp's bash tool commands and `yield`.
const TOOL_LOAD_BLOCK =
	/(?:Deferred MCP tools are absent|Load your tools first)[^\n]*\n\n[ \t]+ToolSearch\("select:([^"]*)"\)\n(?:\nIf a tool never appears[^\n]*\n)?/;

function piPrompt(body: string, root: string): string {
	return body
		.replace(TOOL_LOAD_BLOCK, (_match, selected: string) =>
			[
				"Your MCP tools are below. If one is not declared to you and `tool_search` is, load it with `tool_search`; skip any that does not exist.",
				"",
				...selected.split(",").map((name) => `    ${mcpName(name)}`),
				"",
			].join("\n"),
		)
		.replaceAll("${CLAUDE_PLUGIN_ROOT}", root)
		.replace(/\bmcp__[A-Za-z0-9_-]+/g, mcpName)
		.replace(/SendMessage/g, "`atlas_todo.py note`")
		.replace(/ToolSearch/g, "tool_search")
		.replace(/`(Read|Grep|Glob|Bash|Edit|Write)\b/g, (_match, name: string) => `\`${BUILTINS[name]}`)
		.replace(/\bRead\/Grep\b/g, "read/grep")
		.replace(/\bBash\b/g, "bash");
}

/** The report shape every atlas worker returns, from the contract the other harnesses enforce. */
const report: { textFields: string[]; statusValues: string[]; firstLinePattern: string } = JSON.parse(
	readFileSync(join(PLUGINS, "atlas", "contracts", "worker-protocol.json"), "utf8"),
).report;

const REPORT_CONTRACT = [
	"",
	"## Report contract",
	"",
	`Your final message starts with the line \`STATUS: ${report.statusValues.join("|")}\`, then these sections: ${report.textFields.slice(1).join(", ")}.`,
	"You cannot dispatch subagents. Put anything that needs one under NEXT.",
	"",
].join("\n");

export function reportStatus(text: string): string {
	const first = text.trimStart().split("\n")[0]!;
	return new RegExp(report.firstLinePattern).exec(first)?.[1] ?? "UNKNOWN";
}

function markdownIn(dir: string): string[] {
	try {
		return readdirSync(dir)
			.filter((file) => file.endsWith(".md"))
			.sort()
			.map((file) => join(dir, file));
	} catch {
		// A department without an agents directory.
		return [];
	}
}

function parseAgent(path: string, root: string): [string, Agent] {
	const [, head = "", ...rest] = readFileSync(path, "utf8").split(/^---$/m);
	const fields = frontmatter(head);
	const blocked = list(fields.disallowedTools ?? "");
	const excluded = [...piTools(blocked), "atlas_agent"];
	const model = unquote(fields.model ?? "");
	return [
		unquote(fields.name ?? "") || path.slice(path.lastIndexOf("/") + 1, -3),
		{
			prompt: piPrompt(rest.join("---"), root) + REPORT_CONTRACT,
			root,
			tools: fields.tools === undefined ? undefined : piTools(list(fields.tools)).filter((t) => !excluded.includes(t)),
			excluded,
			model: model && model !== "inherit" ? model : undefined,
			effort: unquote(fields.effort ?? "") || undefined,
			noConnectors: blocked.some((name) => name.startsWith("mcp__plugin_armada_")),
		},
	];
}

export function loadAgents(): Map<string, Agent> {
	const plugins = ["atlas", "armada", "programmer"].flatMap((plugin) => {
		const root = join(PLUGINS, plugin);
		return markdownIn(join(root, "agents")).map((path) => parseAgent(path, root));
	});
	const departments = readdirSync(DEPARTMENTS)
		.sort()
		.flatMap((department) => markdownIn(join(DEPARTMENTS, department, "agents")))
		.map((path) => parseAgent(path, join(PLUGINS, "armada")));
	return new Map([...plugins, ...departments]);
}
