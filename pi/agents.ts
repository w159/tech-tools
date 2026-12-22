// atlas_agent: Pi has no built-in subagents, so run an atlas, armada, programmer or department agent file in a child
// `pi`. Follows examples/extensions/subagent/index.ts of @earendil-works/pi-coding-agent@1.11.0.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { type Agent, loadAgents, reportStatus } from "./agents-defs";

const DEFAULT_TIMEOUT_S = 15 * 60;
const MAX_OUTPUT_CHARS = 50_000;
const KILL_GRACE_MS = 5_000;
const EFFORTS = ["low", "medium", "high"];

// Copied from the subagent example's getPiInvocation: a Bun-compiled `pi` reports a virtual "/$bunfs/" argv[1].
// ATLAS_PI_BIN names the binary outright (tests, or a `pi` that is not the running one).
function piInvocation(args: string[]): { command: string; args: string[] } {
	if (process.env.ATLAS_PI_BIN) return { command: process.env.ATLAS_PI_BIN, args };
	const script = process.argv[1];
	const isBunVirtual = script !== undefined && (script.startsWith("/$bunfs/root/") || /^[A-Za-z]:[\\/]~BUN[\\/]root[\\/]/.test(script));
	if (script && !isBunVirtual && existsSync(script)) return { command: process.execPath, args: [script, ...args] };
	const isRuntime = /^(node|bun)(\.exe)?$/.test(basename(process.execPath).toLowerCase());
	return { command: isRuntime ? "pi" : process.execPath, args };
}

function childArgs(agent: Agent, promptFile: string, task: string, leadModel: { provider: string; id: string } | undefined): string[] {
	const args = ["--mode", "json", "-p", "--no-session", "--append-system-prompt", promptFile];
	// Pi matches --model fuzzily (docs/cli.md), so "sonnet" resolves; no `model:` means the lead's own.
	const model = agent.model ?? (leadModel && `${leadModel.provider}/${leadModel.id}`);
	if (model) args.push("--model", model);
	if (agent.effort && EFFORTS.includes(agent.effort)) args.push("--thinking", agent.effort);
	// grep and find are off by default in Pi, so an agent without `tools:` adds them to the default set.
	if (!agent.tools) args.push("--tools", "+grep,+find");
	else if (agent.tools.length) args.push("--tools", agent.tools.join(","));
	else args.push("--no-tools");
	args.push("--exclude-tools", agent.excluded.join(","), `Task: ${task}`);
	return args;
}

interface Outcome {
	text: string;
	error?: string;
}

/** Run the child and keep the last assistant message of its JSONL stream (docs/cli.md, `--mode json`). */
function runChild(args: string[], cwd: string, env: NodeJS.ProcessEnv, signal: AbortSignal | undefined): Promise<Outcome> {
	const invocation = piInvocation(args);
	const timeoutS = Number(process.env.ATLAS_PI_AGENT_TIMEOUT_S) || DEFAULT_TIMEOUT_S;
	return new Promise((resolve) => {
		const child = spawn(invocation.command, invocation.args, { cwd, env, stdio: ["ignore", "pipe", "pipe"] });
		let pending = "";
		let stderr = "";
		let text = "";
		let error: string | undefined;
		let killed: string | undefined;
		let killTimer: ReturnType<typeof setTimeout> | undefined;

		const readEvent = (line: string) => {
			let event;
			try {
				event = JSON.parse(line);
			} catch {
				return; // not an event line
			}
			if (event.type !== "message_end" || event.message?.role !== "assistant") return;
			const { content = [], stopReason, errorMessage } = event.message;
			text = content.map((part: { type: string; text?: string }) => (part.type === "text" ? part.text : "")).join("") || text;
			error = stopReason === "error" || stopReason === "aborted" ? errorMessage || `stopped: ${stopReason}` : undefined;
		};
		const kill = (reason: string) => {
			if (killed) return;
			killed = reason;
			child.kill("SIGTERM");
			killTimer = setTimeout(() => child.kill("SIGKILL"), KILL_GRACE_MS);
		};
		const timer = setTimeout(() => kill(`timed out after ${timeoutS}s`), timeoutS * 1000);
		const onAbort = () => kill("aborted");
		if (signal?.aborted) onAbort();
		else signal?.addEventListener("abort", onAbort, { once: true });

		child.stdout.setEncoding("utf8").on("data", (chunk: string) => {
			const lines = (pending + chunk).split("\n");
			pending = lines.pop()!;
			lines.forEach(readEvent);
		});
		child.stderr.setEncoding("utf8").on("data", (chunk: string) => (stderr = (stderr + chunk).slice(-4000)));
		child.on("error", (cause) => (error = cause.message));
		// A grandchild can hold the pipes open after a kill; drop them so "close" still fires.
		child.on("exit", () => {
			if (!killed) return;
			child.stdout.destroy();
			child.stderr.destroy();
		});
		child.on("close", (code) => {
			clearTimeout(timer);
			clearTimeout(killTimer);
			signal?.removeEventListener("abort", onAbort);
			readEvent(pending);
			const failed = killed ?? error ?? (code === 0 ? undefined : stderr.trim() || `worker exited ${code}`);
			resolve({ text, error: failed });
		});
	});
}

/** Long reports keep their head (the STATUS line is first); the whole text goes to a file in the project. */
function capped(text: string, cwd: string, name: string): { text: string; fullOutput?: string } {
	if (text.length <= MAX_OUTPUT_CHARS) return { text };
	const dir = join(cwd, ".atlas", ".run", "pi-agents");
	mkdirSync(dir, { recursive: true });
	const fullOutput = join(dir, `${name}.md`.replace(/[^\w.-]/g, "_"));
	writeFileSync(fullOutput, text);
	return { text: `${text.slice(0, MAX_OUTPUT_CHARS)}\n\n[cut at ${MAX_OUTPUT_CHARS} characters; full report: ${fullOutput}]`, fullOutput };
}

export function registerAgents(pi: ExtensionAPI) {
	// Workers never dispatch.
	if (process.env.ATLAS_PI_WORKER) return;
	const agents = loadAgents();
	const names = [...agents].map(([name, agent]) => `${basename(agent.root)}:${name}`).join(", ");

	pi.registerTool({
		name: "atlas_agent",
		label: "Atlas agent",
		description:
			"Run one atlas, armada, programmer or armada department subagent in its own context and return its final report. " +
			"Use it wherever a skill says to dispatch a subagent or use the Task/Agent tool; call it several times at once for parallel work. " +
			`Agents: ${names}.`,
		// Plain JSON Schema: Pi validates it the same as TypeBox output (docs/extensions.md, "Tool parameter schemas").
		parameters: {
			type: "object",
			properties: {
				agent: { type: "string", description: "Agent name, with or without the plugin prefix" },
				task: { type: "string", description: "The whole brief: the subagent sees nothing else" },
			},
			required: ["agent", "task"],
		} as any,
		async execute(id, params: any, signal, _onUpdate, ctx) {
			const name = params.agent.replace(/^(atlas|armada|programmer):/, "");
			const agent = agents.get(name);
			if (!agent) throw new Error(`Unknown agent ${params.agent}. Agents: ${names}`);
			const dir = mkdtempSync(join(tmpdir(), "atlas-pi-"));
			try {
				const promptFile = join(dir, "agent.md");
				writeFileSync(promptFile, agent.prompt);
				const env = {
					...process.env,
					ATLAS_PI_WORKER: "1",
					ATLAS_HARNESS: "pi",
					CLAUDE_PLUGIN_ROOT: agent.root,
					ATLAS_LEAD_SESSION: ctx.sessionManager.getSessionId(),
					...(agent.noConnectors && { ATLAS_PI_CONNECTORS: "none" }),
				};
				const outcome = await runChild(childArgs(agent, promptFile, params.task, ctx.model), ctx.cwd, env, signal);
				const report = capped(outcome.text, ctx.cwd, `${name}-${id}`);
				if (outcome.error) throw new Error(`${name} ${outcome.error}${report.text && `\n\n${report.text}`}`);
				const status = reportStatus(outcome.text);
				return {
					content: [{ type: "text" as const, text: report.text }],
					details: { status, fullOutput: report.fullOutput },
				};
			} finally {
				rmSync(dir, { recursive: true, force: true });
			}
		},
	});
}
