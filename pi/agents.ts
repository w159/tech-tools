// atlas_agent: Pi has no built-in subagents, so run an atlas, armada, programmer or department agent file in a child
// `pi`. Follows examples/extensions/subagent/index.ts of @earendil-works/pi-coding-agent@1.11.0.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";
import { doingOf } from "../plugins/atlas/mod/ui/model.ts";
import { type Agent, loadAgents, reportStatus } from "./agents-defs.ts";
import { workerEnv } from "./context.ts";
import { agentModel } from "./models.ts";
import { briefOf, createRun, findRuns, nodeBin, type Run, type Running, saveRun, track, WORKER } from "./runs.ts";

const DEFAULT_TIMEOUT_S = 15 * 60;
const MAX_OUTPUT_CHARS = 50_000;
// longer than the worker's own 5 s: SIGKILLing it first would orphan its Pi
const KILL_GRACE_MS = 10_000;
/** Abort reason of stopAgent, to tell the owner's stop from the lead's. */
const OWNER_STOP = Symbol("owner stop");
const EFFORTS = ["low", "medium", "high"];
/** billion-context's tools (context.ts). A plain `--tools` list drops every tool it does not name, so name them. */
const CONTEXT_TOOLS = ["compress", "decompress", "search_context", "acp_status", "acp_cache", "acp_read_original_image"];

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

function childArgs(agent: Agent, promptFile: string, leadModel: { provider: string; id: string } | undefined): string[] {
	const args = ["-p", "--append-system-prompt", promptFile];
	const model = agent.model ? agentModel(agent.model) : leadModel && `${leadModel.provider}/${leadModel.id}`;
	if (model) args.push("--model", model);
	if (agent.effort && EFFORTS.includes(agent.effort)) args.push("--thinking", agent.effort);
	// grep and find are off by default in Pi, so an agent without `tools:` adds them to the default set.
	if (!agent.tools) args.push("--tools", "+grep,+find");
	else if (agent.tools.length) args.push("--tools", [...agent.tools, ...CONTEXT_TOOLS].join(","));
	else args.push("--no-tools");
	args.push("--exclude-tools", agent.excluded.join(","));
	return args;
}

/** The command that starts a run, and the same one that resumes it. Without Node there is no durable record: Pi runs
 * directly with its session saved, and a resume continues that session. */
function runCommand(run: Run, piArgs: string[]): { command: string; args: string[] } {
	const pi = piInvocation(piArgs);
	const node = nodeBin();
	const prompt = join(run.dir, "prompt.md");
	if (node) return { command: node, args: [WORKER, "--dir", run.dir, "--prompt-file", prompt, "--", pi.command, ...pi.args] };
	return { command: pi.command, args: [...pi.args, "--mode", "json", "--session-dir", join(run.dir, "session"), "--session-id", run.id, `@${prompt}`] };
}

interface Outcome {
	text: string;
	error?: string;
	/** The runner itself was killed from outside (out of memory, a stray kill): starting it again resumes the run. */
	died?: boolean;
}

interface Watch {
	signal?: AbortSignal;
	/** The worker's tool calls as they start (with the file or command) and end. */
	tool: (name: string | undefined, subject?: string) => void;
	usage: (message: { provider: string; model: string; usage: unknown }) => void;
}

// On globalThis for the same reason as the worker list in runs.ts: a second copy of this module must see the same calls.
const host = globalThis as { [key: symbol]: unknown };
const stops = (host[Symbol.for("atlas.pi.stops")] ??= new Map()) as Map<AbortController, string>;

/** Stop the running worker with this id (as running() lists it); false when none is running. */
export function stopAgent(id: string): boolean {
	const found = [...stops].filter(([, run]) => run === id);
	for (const [stop] of found) stop.abort(OWNER_STOP);
	return found.length > 0;
}

/** Run the child and keep the last assistant message of its JSONL stream (docs/json.md). */
function runChild(invocation: { command: string; args: string[] }, cwd: string, env: NodeJS.ProcessEnv, watch: Watch): Promise<Outcome> {
	const asked = Number(process.env.ATLAS_PI_AGENT_TIMEOUT_S);
	const timeoutS = asked > 0 && Number.isFinite(asked) ? asked : DEFAULT_TIMEOUT_S;
	const { signal } = watch;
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
			if (event.type === "tool_execution_start") {
				const args = event.args ?? {};
				const subject = String(args.path ?? args.command ?? args.pattern ?? args.query ?? "").split("\n")[0]!.slice(0, 80);
				watch.tool(String(event.toolName), subject);
			}
			if (event.type === "tool_execution_end") watch.tool(undefined);
			// the runner's own last line: the stored report of a run that had already finished comes only here
			if (event.type === "atlas_run_end") {
				text = event.report || text;
				error = event.error ?? undefined;
			}
			if (event.type !== "message_end" || event.message?.role !== "assistant") return;
			const { content = [], stopReason, errorMessage, usage } = event.message;
			text = content.map((part: { type: string; text?: string }) => (part.type === "text" ? part.text : "")).join("") || text;
			error = stopReason === "error" || stopReason === "aborted" ? errorMessage || `stopped: ${stopReason}` : undefined;
			if (usage) watch.usage(event.message);
		};
		const kill = (reason: string) => {
			if (killed) return;
			killed = reason;
			child.kill("SIGTERM");
			killTimer = setTimeout(() => child.kill("SIGKILL"), KILL_GRACE_MS);
		};
		const timer = setTimeout(() => kill(`timed out after ${timeoutS}s`), timeoutS * 1000);
		const onAbort = () => kill(signal?.reason === OWNER_STOP ? "was stopped by the owner" : "aborted");
		if (signal?.aborted) onAbort();
		else signal?.addEventListener("abort", onAbort, { once: true });

		child.stdout.setEncoding("utf8").on("data", (chunk: string) => {
			const lines = (pending + chunk).split("\n");
			pending = lines.pop()!;
			lines.forEach(readEvent);
		});
		child.stderr.setEncoding("utf8").on("data", (chunk: string) => {
			// the start names the cause, the end says how it finished
			stderr += chunk;
			if (stderr.length > 4000) stderr = `${stderr.slice(0, 2000)}\n[...]\n${stderr.slice(-2000)}`;
		});
		child.on("error", (cause) => (error = cause.message));
		// A grandchild can hold the pipes open after a kill; drop them so "close" still fires.
		child.on("exit", () => {
			if (!killed) return;
			child.stdout.destroy();
			child.stderr.destroy();
		});
		child.on("close", (code, by) => {
			clearTimeout(timer);
			clearTimeout(killTimer);
			signal?.removeEventListener("abort", onAbort);
			readEvent(pending);
			const failed = killed ?? error ?? (code === 0 ? undefined : stderr.trim() || `worker ended with ${by ?? `exit ${code}`}`);
			resolve({ text, error: failed, died: Boolean(by) && !killed });
		});
	});
}

/** Long reports keep their head (the STATUS line is first); the whole text goes to a file in the project. */
function capped(text: string, cwd: string, name: string, copy?: string): { text: string; fullOutput?: string; fullOutputPath?: string } {
	if (text.length <= MAX_OUTPUT_CHARS) return { text };
	const dir = join(cwd, ".atlas", ".run", "pi-agents");
	let fullOutput: string | undefined = join(dir, `${name}.md`.replace(/[^\w.-]/g, "_"));
	let where = `full report: ${fullOutput}`;
	let kept = text.slice(0, MAX_OUTPUT_CHARS);
	let fullOutputPath: string | undefined;
	try {
		mkdirSync(dir, { recursive: true });
		writeFileSync(fullOutput, text);
	} catch (cause) {
		fullOutput = undefined; // the work is done either way: a disk problem must not lose the report
		where = `the full report could not be saved: ${(cause as Error).message}`;
		// a named file also keeps truncate.ts from cutting the end off again
		if (copy && existsSync(copy)) where += `; a copy is at ${(fullOutputPath = copy)}`;
		// with no file to read the rest from, the end (verification, next steps) must come through: cut the middle
		const tail = MAX_OUTPUT_CHARS / 5;
		kept = `${text.slice(0, MAX_OUTPUT_CHARS - tail)}\n\n[... middle left out ...]\n\n${text.slice(-tail)}`;
	}
	return { text: `${kept}\n\n[cut at ${MAX_OUTPUT_CHARS} characters; ${where}]`, fullOutput, fullOutputPath };
}

const reportFile = (run: Run) => join(run.dir, "report.md");

type LeadSession = { getSessionId(): string; getEntries?: () => any[] };

/** Finished, but the lead's session never got the report: it died in between. */
function stranded(run: Run, session: LeadSession): boolean {
	if (!run.done || run.delivered !== false || !session.getEntries || !existsSync(reportFile(run))) return false;
	return !session.getEntries().some(({ message }) => message?.role === "toolResult" && !message.isError && message.details?.run === run.id);
}

/** The runs of this project that never delivered their report, as one line for the lead's boot context. */
export function unfinishedRuns(cwd: string, session?: LeadSession): string {
	// finished-but-unread runs are only this lead's business: another session's entries say nothing about them
	const open = findRuns(cwd).filter((run) => !run.done || (session && run.lead === session.getSessionId() && stranded(run, session)));
	if (!open.length) return "";
	const lines = open.slice(0, 5).map((run) => `- ${run.id} (${run.agent}, started ${new Date(run.started).toISOString().slice(0, 16)}Z): ${run.goal}`);
	return ["[atlas] Agent runs cut off before they reported. Their finished steps are saved; if one still matters, call atlas_agent with `resume` set to its id:", ...lines].join("\n");
}

export function registerAgents(pi: ExtensionAPI) {
	// Workers never dispatch.
	if (process.env.ATLAS_PI_WORKER) return;
	const agents = loadAgents();
	const names = [...agents].map(([name, agent]) => `${basename(agent.root)}:${name}`).join(", ");

	// By the end of a turn its tool results are in the session, including one read through codemode or a workflow.
	const handedOver = new Set<Run>();
	pi.on?.("turn_end", () => {
		for (const run of handedOver) {
			try {
				saveRun({ ...run, delivered: true });
			} catch {
				// the session entry still proves delivery
			}
		}
		handedOver.clear();
	});

	pi.registerTool({
		name: "atlas_agent",
		label: "Atlas agent",
		description:
			"Run one atlas, armada, programmer or armada department subagent in its own context and return its final report. " +
			"Do the work yourself first: use this where a skill names a subagent or the Task/Agent tool, for a fresh check of finished work, for bulky output you need only the answer of, or several at once for independent slices. " +
			"A run that was cut off keeps its finished steps: pass its id as `resume` to continue it. " +
			`Agents: ${names}.`,
		// Plain JSON Schema: Pi validates it the same as TypeBox output (docs/extensions.md, "Tool parameter schemas").
		parameters: {
			type: "object",
			properties: {
				agent: { type: "string", description: "Agent name, with or without the plugin prefix" },
				name: { type: "string", description: "A short unique name for this worker, e.g. explore-auth" },
				task: { type: "string", description: "The whole brief: the subagent sees nothing else" },
				resume: { type: "string", description: "Id of a cut-off run to continue, instead of agent and task" },
			},
		} as any,
		async execute(id, params: any, signal, onUpdate, ctx) {
			if (params.resume && (params.agent || params.task)) throw new Error("atlas_agent: resume takes no agent or task; it continues the stored run");
			const saved = params.resume && findRuns(ctx.cwd).find((run) => run.id === params.resume);
			if (params.resume && !saved) throw new Error(`No run ${params.resume} in this project. ${unfinishedRuns(ctx.cwd) || "None was cut off."}`);
			if (saved && saved.done) {
				if (!stranded(saved, ctx.sessionManager)) throw new Error(`Run ${saved.id} already delivered its report and cannot be resumed; start a new run with agent and task`);
				// hand over the stored report; running Pi again would repeat the work
				const text = readFileSync(reportFile(saved), "utf8");
				const report = capped(text, ctx.cwd, `${saved.agent}-${id}`, reportFile(saved));
				handedOver.add(saved);
				return {
					content: [{ type: "text" as const, text: report.text }],
					details: { status: reportStatus(text), fullOutput: report.fullOutput, fullOutputPath: report.fullOutputPath, run: saved.id },
				};
			}
			const wanted: string = saved ? saved.agent : String(params.agent ?? "");
			const name = wanted.replace(/^(atlas|armada|programmer):/, "");
			const agent = agents.get(name);
			if (!agent) throw new Error(`Unknown agent ${wanted || "(none given)"}. Agents: ${names}`);
			if (!saved && !params.task) throw new Error("atlas_agent needs a task: the subagent sees nothing else");
			// the call id is unique in a session and long; the name says which worker it is
			const label = String(params.name || name).replace(/[^\w-]/g, "-").slice(0, 40);
			const run: Run = saved || createRun(ctx.cwd, name, `${label}-${id.replace(/\W/g, "").slice(-6)}${Date.now().toString(36).slice(-4)}`, `Task: ${params.task}`, agent.prompt);
			const env = {
				...workerEnv(),
				ATLAS_PI_WORKER: "1",
				ATLAS_HARNESS: "pi",
				ATLAS_PI_AGENT: `${basename(agent.root)}:${name}`,
				// its name on the board and the channel, as the dispatch hook wrote it into the brief: its report closes that row
				ATLAS_PI_NAME: /\(you are ([\w.-]+);/.exec(briefOf(run))?.[1] ?? "",
				CLAUDE_PLUGIN_ROOT: agent.root,
				ATLAS_LEAD_SESSION: ctx.sessionManager.getSessionId(),
				...(agent.noConnectors && { ATLAS_PI_CONNECTORS: "none" }),
			};
			const command = runCommand(run, childArgs(agent, join(run.dir, "agent.md"), ctx.model));
			const worker: Running = { id: run.id, name: label, role: name, startedAt: Date.now() };
			let calls = 0;
			let now = "";
			let doing = "";
			const progress = () => {
				const seconds = Math.round((Date.now() - worker.startedAt) / 1000);
				const elapsed = seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
				const text = [`${label}: ${elapsed}`, `${calls} tool call${calls === 1 ? "" : "s"}`, now && `now ${now}`].filter(Boolean).join(", ");
				try {
					onUpdate?.({ content: [{ type: "text", text }], details: { run: run.id, now: { name: env.ATLAS_PI_NAME || label, calls, doing } } });
				} catch {
					// the tool row only
				}
			};
			const stop = new AbortController();
			const watch: Watch = {
				signal: signal ? AbortSignal.any([signal, stop.signal]) : stop.signal,
				tool: (tool, subject = "") => {
					worker.tool = tool;
					now = tool ? `${tool} ${subject}`.trimEnd() : "";
					if (tool) doing = doingOf({ tool, target: subject });
					if (tool) calls++;
					progress();
				},
				usage: (message) => {
					try {
						pi.appendUsage({ kind: "subagent", provider: message.provider, model: message.model, usage: message.usage as any, note: name });
					} catch {
						// the footer's totals only
					}
				},
			};
			const done = track(worker);
			stops.set(stop, run.id);
			// the elapsed time moves while one long tool runs; only a person watching needs that
			const tick = onUpdate && ctx.mode === "tui" ? setInterval(progress, 1000) : undefined;
			tick?.unref();
			let outcome: Outcome;
			try {
				outcome = await runChild(command, ctx.cwd, env, watch);
				if (outcome.died) outcome = await runChild(command, ctx.cwd, env, watch);
			} finally {
				clearInterval(tick);
				done();
				stops.delete(stop);
			}
			if (!outcome.error) {
				try {
					writeFileSync(reportFile(run), outcome.text, { mode: 0o600 });
				} catch {
					// the report still goes back now; only a replay is lost
				}
			}
			const report = capped(outcome.text, ctx.cwd, `${name}-${id}`, reportFile(run));
			if (outcome.error) {
				const next =
					watch.signal?.reason === OWNER_STOP
						? `Do not restart it unless the owner asks. Its finished steps are saved under resume: "${run.id}".`
						: `Its finished steps are saved: call atlas_agent with resume: "${run.id}" to continue it.`;
				throw new Error([`${name} ${outcome.error}`, next, report.text].filter(Boolean).join("\n\n"));
			}
			const finished: Run = { ...run, done: true, ended: Date.now(), lead: ctx.sessionManager.getSessionId(), delivered: false };
			try {
				saveRun(finished);
				handedOver.add(finished);
			} catch {
				// a full disk must not lose the report
			}
			return {
				content: [{ type: "text" as const, text: report.text }],
				details: { status: reportStatus(outcome.text), fullOutput: report.fullOutput, fullOutputPath: report.fullOutputPath, run: run.id },
			};
		},
	});
}
