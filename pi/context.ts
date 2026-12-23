// Long sessions: billion-context (https://github.com/ranxianglei/billion-context, MIT, by ranxianglei) lets the model
// fold finished stretches of its own conversation into summaries, so a long job stays small on the wire.
//
// It costs tokens before it saves any: its rules and tools add several thousand tokens to every request, and it folds
// nothing before about 50,000 tokens of growth. So a session starts without it and it joins once the conversation is big
// enough to earn that back (numbers: docs/audits/2026-12-23_pi-parity.md).
//
// ATLAS_BILLION_CONTEXT=auto (default) | on (from the first request) | off
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";

/** Context size, in tokens, at which a session gets it: ATLAS_BILLION_CONTEXT_AT overrides. */
const JOIN_AT = 50_000;
/** On a small window it must join before Pi's own compaction does (reserve 16,384 tokens, pi docs/compaction.md). */
const JOIN_SHARE = 0.4;

/** Its defaults that would work against Atlas, or change what runs here behind the owner's back. A value already set wins. */
const ENV = {
	ACP_AUTO_UPDATE: "0", // it would replace itself with a newer version than the one tested here
	BILI_ADVISORY_CHECK: "0", // the same, on a remote file's word
	BILI_GUARDRAIL_BASH_TIMEOUT: "0", // 60 s on every bash call: `atlas_mux.py wait --max-s 120` would be killed
	BILI_GUARDRAIL_MAX_OUTPUT_BYTES: "0", // Pi has its own cap
	BILI_GUARDRAIL_REPETITION: "0", // it ends a turn over repeated identical calls: waiting on a team is just that
};

/** Set once this process runs the package: it patches `fetch` for good, so every later session here must have it too. */
const RUNNING = Symbol.for("atlas.billion-context");
const host = globalThis as { [RUNNING]?: boolean };

const OWN = /^(BILLION_CONTEXT|BILI|ACP)_/;
const given = host[RUNNING] ? new Set<string>() : new Set(Object.keys(process.env).filter((name) => OWN.test(name)));

/** The environment for a worker process: without the marks a running billion-context left in this one, which would tell
 * the worker's that somebody else already does the job. */
export function workerEnv(): NodeJS.ProcessEnv {
	return Object.fromEntries(Object.entries(process.env).filter(([name]) => !OWN.test(name) || given.has(name)));
}

type Handler = (event: any, ctx: ExtensionContext) => unknown;

function installed(): boolean {
	// The owner's own install (`pi install npm:billion-context`) already runs: two of them would fold everything twice.
	if (process.env.BILLION_CONTEXT_PROXY || process.env.BILI_PROVIDER_REWRITES) return true;
	const agent = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent");
	return [join(agent, "settings.json"), join(process.cwd(), ".pi", "settings.json")].some((path) => {
		try {
			return /"[^"]*billion-context[^"]*"/.test(JSON.stringify(JSON.parse(readFileSync(path, "utf8")).packages ?? []));
		} catch {
			return false;
		}
	});
}

/** The package's own Pi entry (its package.json, `pi.extensions`), which its `exports` do not list. */
const loadPackage = (): Promise<{ default: (pi: ExtensionAPI) => unknown }> =>
	import(join(dirname(createRequire(import.meta.url).resolve("billion-context/package.json")), "dist", "agent", "billion-context.js"));

export function registerContext(pi: ExtensionAPI, load = loadPackage) {
	const mode = process.env.ATLAS_BILLION_CONTEXT?.trim().toLowerCase();
	if (!host[RUNNING] && (knobOff("ATLAS_BILLION_CONTEXT") || installed())) return;
	let joined: Promise<void> | undefined;

	/** Its diagnostics go to stderr, which is the owner's screen in the TUI: keep them in a file instead. */
	function quiet() {
		const shown = console.error;
		console.error = (...args: unknown[]) => {
			if (!/^bili-/.test(String(args[0]))) return shown(...args);
			try {
				appendFileSync(join(process.env.ATLAS_HOME || join(homedir(), ".atlas"), "billion-context.log"), `${new Date().toISOString()} ${args.join(" ")}\n`);
			} catch {
				// a diagnostic only
			}
		};
	}

	/** Loads the package and catches it up: it expects to have seen the session start. */
	async function join_(ctx: ExtensionContext) {
		for (const [name, value] of Object.entries(ENV)) process.env[name] ??= value;
		const own = join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "billion-context", "billion-context.json");
		if (!existsSync(own)) process.env.BILI_CONFIG_FILE ??= join(import.meta.dirname, "billion-context.json");
		const missed: Record<string, Handler[]> = {};
		const late = new Proxy(pi, {
			get(target, key) {
				if (key !== "on") return Reflect.get(target, key, target);
				return (event: string, handler: Handler) => {
					(missed[event] ??= []).push(handler);
					return (target.on as any)(event, handler);
				};
			},
		});
		const { default: extension } = await load();
		if (!host[RUNNING]) quiet();
		host[RUNNING] = true;
		await extension(late);
		for (const handler of missed.session_start ?? []) await handler({ type: "session_start", reason: "startup" }, ctx);
		for (const handler of missed.before_agent_start ?? []) await handler({ type: "before_agent_start", systemPromptOptions: { sections: {} } }, ctx);
	}

	const consider = async (ctx: ExtensionContext) => {
		if (joined) return joined;
		if (mode !== "on" && !host[RUNNING]) {
			const usage = ctx.getContextUsage();
			const at = Number(process.env.ATLAS_BILLION_CONTEXT_AT) || Math.min(JOIN_AT, (usage?.contextWindow ?? Number.POSITIVE_INFINITY) * JOIN_SHARE);
			if ((usage?.tokens ?? 0) < at) return;
		}
		joined = join_(ctx).catch((error) => {
			// Not installed (a local checkout without `npm install`) or it broke: Pi's own compaction stays in charge.
			console.error(`atlas: billion-context is off: ${error instanceof Error ? error.message.split("\n")[0] : String(error)}`);
		});
		return joined;
	};
	pi.on("session_start", (_event, ctx) => consider(ctx)); // a resumed session may already be long
	pi.on("turn_end", async (_event, ctx) => void (await consider(ctx)));
}
