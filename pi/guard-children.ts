// pi-subagents runs a foreground child inside this process without the owner's extensions, so without the gates. It lets
// a host name extensions every local child must load, and refuses to start one that cannot load them
// (pi-subagents docs/agents.md, "Keep a guard in every child").
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { homedir } from "node:os";
import { join } from "node:path";

const LAUNCHES = new Set(["subagent", "subagent_workflow", "subagent_resume"]);

type Register = (host: { sessionId: string; extensions: { id: string; path: string }[] }) => { dispose(): void };

async function fromPackage(agentDir: string): Promise<Register | undefined> {
	const manifest = join(agentDir, "npm", "node_modules", "pi-subagents", "package.json");
	if (!existsSync(manifest)) return;
	return (await import(createRequire(manifest).resolve("pi-subagents/required-child-extensions"))).registerRequiredChildExtensions;
}

export function registerChildGuard(pi: ExtensionAPI, load = fromPackage, agentDir = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent")) {
	if (process.env.ATLAS_PI_WORKER) return; // a worker has no agent-starting tools (agents.ts)
	let registration: { dispose(): void } | undefined;
	let failure = "";
	pi.on("session_start", async (_event, ctx) => {
		registration?.dispose(); // Pi can send session_start twice for one session, and a second registration throws
		registration = undefined;
		failure = "";
		try {
			// The owner's own confirmation gate (Pi's example extension) belongs in the children too.
			const own = join(agentDir, "extensions", "permission-gate.ts");
			const extensions = [{ id: "atlas-gates", path: join(import.meta.dirname, "index.ts") }];
			if (existsSync(own)) extensions.push({ id: "permission-gate", path: own });
			registration = (await load(agentDir))?.({ sessionId: ctx.sessionManager.getSessionId(), extensions });
		} catch (error) {
			failure = `Atlas could not put its gates into pi-subagents' children, so it starts none: ${error instanceof Error ? error.message : String(error)}. Restart Pi, or update pi-subagents.`;
		}
	});
	pi.on("tool_call", (event) => (failure && LAUNCHES.has(event.toolName) ? { block: true, reason: failure } : undefined));
	pi.on("session_shutdown", () => registration?.dispose());
}
