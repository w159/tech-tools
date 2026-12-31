// Pi adapter for the tech-tools plugins. Pi loads this through the root package.json "pi" key;
// Claude Code, Codex and omp never read it.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { registerAgents } from "./agents.ts";
import { isPackageChild } from "./child.ts";
import { registerConnect } from "./connect.ts";
import { registerConnectors } from "./connectors.ts";
import { registerContext } from "./context.ts";
import { registerGates, registerHooks } from "./hooks.ts";
import { registerChildGuard } from "./guard-children.ts";
import { registerModels } from "./models.ts";
import { registerRouting } from "./routing.ts";
import { registerStyle } from "./style.ts";

// The skills are written for Claude Code: this is what their variables and tool names mean here.
const CLAUDE_NOTE = [
	"atlas, armada and programmer skills are written with Claude Code names. In a skill file:",
	"- `read` shows real paths. In a skill opened with /skill:name you may still see:",
	"- ${CLAUDE_PLUGIN_ROOT} (not set in your shell) is the plugin folder, two levels above the skill's directory (<plugin>/skills/<name>/SKILL.md). Substitute the path.",
	"- ${CLAUDE_SKILL_DIR} is the folder holding that SKILL.md. Substitute the path.",
	"- A slash command such as /atlas:atlas-setup or /armada:armada-connect is /skill:atlas-setup or /skill:armada-connect.",
	"- $ARGUMENTS is the text the user gave after the skill name.",
	"- Fenced blocks marked ```! are not run automatically: run or read what they name yourself.",
	"Claude tool name -> Pi: Read -> read; Bash -> bash; Edit -> edit; Write -> write; Grep -> grep (or rg in bash); Glob -> find;",
	"Agent or Task -> atlas_agent; AskUserQuestion -> atlas_ask (where it is missing, ask in your reply and end the turn); TodoWrite -> todo_write;",
	"ToolSearch -> tool_search when it is active, or a codemode script's api(), else call the tool directly; mcp__plugin_armada_<server>__<tool> -> mcp__<server>__<tool>.",
	"`/plugin config` on armada -> `/armada-config <connector>`, which the user runs; /mcp signs in to remote servers here too; `claude mcp add --transport http <name> <url>` -> `pi mcp add <name> --url <url>`.",
].join("\n");

// Imported late: a file that fails to load or register switches off only itself.
async function optional(name: string, load: () => Promise<unknown>) {
	try {
		await load();
	} catch (error) {
		console.error(`atlas: ${name} is off: ${error instanceof Error ? error.message : String(error)}`);
	}
}

export default async function (pi: ExtensionAPI) {
	if (isPackageChild()) {
		registerConnectors(pi);
		registerGates(pi);
		await optional("window guard", async () => (await import("./window-guard.ts")).registerWindowGuard(pi));
		return;
	}
	pi.on("before_agent_start", (event) => {
		event.systemPromptOptions.sections.tech_tools = CLAUDE_NOTE;
	});
	registerConnectors(pi);
	registerConnect(pi);
	registerModels(pi);
	registerStyle(pi);
	await optional("output truncation", async () => (await import("./truncate.ts")).registerTruncation(pi)); // before the hooks
	registerHooks(pi);
	await optional("window guard", async () => (await import("./window-guard.ts")).registerWindowGuard(pi));
	await optional("push doctor", async () => (await import("./push-doctor.ts")).registerPushDoctor(pi));
	await optional("operating contract", async () => (await import("./contract.ts")).registerContract(pi));
	await optional("todo list", async () => (await import("./todos.ts")).registerPlan(pi)); // before the habits: they ask it
	await optional("habits", async () => (await import("./habits.ts")).registerHabits(pi));
	await optional("questions", async () => (await import("./ask.ts")).registerAsk(pi));
	registerAgents(pi);
	registerChildGuard(pi);
	registerContext(pi);
	registerRouting(pi); // after the hooks: they judge the command as the model wrote it
	// Last: a mod that fails to load must not take the hooks, agents or connectors with it.
	await optional("UI mods", async () => (await import("./ui.ts")).registerUi(pi));
}
