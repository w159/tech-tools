// pi-subagents runs a foreground child inside this process without the owner's extensions, so without the gates. It lets
// a host name extensions every local child must load, and refuses to start one that cannot load them
// (pi-subagents docs/agents.md, "Keep a guard in every child").
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

const LAUNCHES = new Set(["subagent", "subagent_workflow", "subagent_resume"]);

type Register = (host: { sessionId: string; extensions: { id: string; path: string }[]; requireForAllRunners: boolean }) => { dispose(): void };

/** requireForAllRunners arrived in 0.75.0 (CHANGELOG); an older one would silently ignore it. */
function assertVersion(entry: string) {
	for (let dir = dirname(entry); dir !== dirname(dir); dir = dirname(dir)) {
		const manifest = join(dir, "package.json");
		if (!existsSync(manifest)) continue;
		const { name, version } = JSON.parse(readFileSync(manifest, "utf8"));
		if (name !== "pi-subagents") continue;
		const [major = 0, minor = 0] = String(version).split(".").map(Number);
		if (major === 0 && minor < 75) throw new Error(`pi-subagents ${version} cannot require the gates for every runner (needs 0.75.0)`);
		return;
	}
}

/** The API of the package whose launcher is loaded (it may come from any package source), else of the user's npm one. */
async function fromPackage(agentDir: string, launcher?: string): Promise<Register | undefined> {
	for (const from of [launcher, join(agentDir, "npm", "node_modules", "pi-subagents", "package.json")]) {
		if (!from || !existsSync(from)) continue;
		let entry: string;
		try {
			entry = createRequire(from).resolve("pi-subagents/required-child-extensions");
		} catch {
			continue; // some other package's `subagent` tool
		}
		assertVersion(entry);
		return (await import(entry)).registerRequiredChildExtensions;
	}
}

export function registerChildGuard(pi: ExtensionAPI, load = fromPackage, agentDir = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent")) {
	if (process.env.ATLAS_PI_WORKER) return; // a worker has no agent-starting tools (agents.ts)
	const fix = "Install or update it with `pi install npm:pi-subagents`, then restart Pi.";
	let registration: { dispose(): void } | undefined;
	let failure = `Atlas has not put its gates into pi-subagents' children, so it starts none. ${fix}`;
	const unregister = () => {
		registration?.dispose();
		registration = undefined;
	};
	pi.on("session_start", async (_event, ctx) => {
		unregister(); // Pi can send session_start twice for one session, and a second registration throws
		failure = `Atlas found no pi-subagents it can put its gates into, so it starts no child. ${fix}`;
		try {
			// The owner's own confirmation gate (Pi's example extension) belongs in the children too.
			const own = join(agentDir, "extensions", "permission-gate.ts");
			const extensions = [{ id: "atlas-gates", path: join(import.meta.dirname, "index.ts") }];
			if (existsSync(own)) extensions.push({ id: "permission-gate", path: own });
			const launcher = pi.getAllTools?.().find((tool) => LAUNCHES.has(tool.name))?.sourceInfo?.path;
			const register = await load(agentDir, launcher);
			registration = register?.({ sessionId: ctx.sessionManager.getSessionId(), extensions, requireForAllRunners: true });
		} catch (error) {
			failure = `Atlas could not put its gates into pi-subagents' children, so it starts none: ${error instanceof Error ? error.message : String(error)}. ${fix}`;
		}
	});
	pi.on("tool_call", (event) => (!registration && LAUNCHES.has(event.toolName) ? { block: true, reason: failure } : undefined));
	pi.on("session_shutdown", unregister);
}
