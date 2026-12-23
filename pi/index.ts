// Pi adapter for the tech-tools plugins. Pi loads this through the root package.json "pi" key;
// Claude Code, Codex and omp never read it.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { registerAgents } from "./agents.ts";
import { registerConnectors } from "./connectors.ts";
import { registerContext } from "./context.ts";
import { registerHooks } from "./hooks.ts";
import { registerModels } from "./models.ts";
import { registerRouting } from "./routing.ts";
import { registerStyle } from "./style.ts";

// The skills are written for Claude Code: this is what their variables and tool names mean here.
const CLAUDE_NOTE = [
	"atlas, armada and programmer skills are written with Claude Code names. In a skill file:",
	"- ${CLAUDE_PLUGIN_ROOT} (not set in your shell) is the plugin folder, two levels above the skill's directory (<plugin>/skills/<name>/SKILL.md). Substitute the path.",
	"- ${CLAUDE_SKILL_DIR} is the folder holding that SKILL.md. Substitute the path.",
	"- $ARGUMENTS is the text the user gave after the skill name.",
	"- Fenced blocks marked ```! are not run automatically: run or read what they name yourself.",
	"Claude tool name -> Pi: Read -> read; Bash -> bash; Edit -> edit; Write -> write; Grep -> grep (or rg in bash); Glob -> find;",
	"Agent or Task -> atlas_agent; AskUserQuestion -> ask in your reply and end the turn; TodoWrite -> todo_write;",
	"ToolSearch -> tool_search when it is active, else call the tool directly; mcp__plugin_armada_<server>__<tool> -> mcp__<server>__<tool>.",
].join("\n");

export default async function (pi: ExtensionAPI) {
	pi.on("before_agent_start", (event) => {
		event.systemPromptOptions.sections.tech_tools = CLAUDE_NOTE;
	});
	registerConnectors(pi);
	registerModels(pi);
	registerStyle(pi);
	registerHooks(pi);
	registerAgents(pi);
	registerContext(pi);
	registerRouting(pi); // after the hooks: they judge the command as the model wrote it
	// Last and imported late: a mod that fails to load must not take the hooks, agents or connectors with it.
	try {
		(await import("./ui.ts")).registerUi(pi);
	} catch (error) {
		console.error(`atlas: the UI mods are off: ${error instanceof Error ? error.message : String(error)}`);
	}
}
