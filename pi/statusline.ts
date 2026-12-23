// One entry in Pi's own footer. The footer already shows the folder, branch, tokens, cost, context and model,
// so this adds only what it lacks: the Atlas phase, the running time and tool count, the Atlas run state, fallow impact
// and how much of a subscription's 5-hour and 7-day limits is used.
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fetchAtlasSegment, fetchFallowSegment } from "../plugins/atlas/omp/status-segments.ts";

const KEY = "atlas";

const clock = (ms: number) => `${Math.floor(ms / 60_000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

/** The phase the gates hold this session to (scripts/atlas_phase.py writes it). Empty until a gated task starts. */
export function phaseOf(cwd: string, session: string): string {
	try {
		const { phase } = JSON.parse(readFileSync(join(cwd, ".atlas", ".run", "phase", `${session.replace(/[^\w.-]/g, "_").slice(0, 128)}.json`), "utf8"));
		return typeof phase === "string" ? phase : "";
	} catch {
		return "";
	}
}

/** Anthropic answers a subscription request with the used share of each window; other providers and API keys send nothing. */
export function limitsOf(headers: Record<string, string>): string {
	return ["5h", "7d"]
		.flatMap((window) => {
			const used = Number.parseFloat(headers[`anthropic-ratelimit-unified-${window}-utilization`] ?? "");
			return Number.isFinite(used) ? [`${window} ${Math.round(used * 100)}%`] : [];
		})
		.join(" ");
}

export function registerStatusline(pi: { on(event: any, handler: (event: any, ctx: ExtensionContext) => void): void }) {
	let ctx: ExtensionContext | undefined;
	let timer: ReturnType<typeof setInterval> | undefined;
	let started = 0;
	let tools = 0;
	let atlas = "";
	let fallow = "";
	let limits = "";
	let phase = "";

	const paint = () => {
		try {
			const run = started ? `run ${clock(Date.now() - started)}, ${tools} tools` : "";
			ctx?.ui.setStatus(KEY, [phase, run, limits, atlas, fallow].filter(Boolean).join(" | ") || undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
	};
	const readPhase = (next: ExtensionContext) => (phase = phaseOf(next.cwd, next.sessionManager.getSessionId()));
	const refresh = (next: ExtensionContext) => {
		ctx = next;
		readPhase(next);
		paint();
		void Promise.all([fetchAtlasSegment(next.cwd), fetchFallowSegment("fallow", next.cwd)]).then(([a, f]) => {
			if (ctx !== next) return;
			atlas = a;
			fallow = f ?? "";
			paint();
		});
	};
	const stop = () => {
		clearInterval(timer);
		timer = undefined;
		started = 0;
	};

	pi.on("session_start", (_event, next) => {
		stop();
		refresh(next);
	});
	pi.on("before_agent_start", (_event, next) => {
		ctx = next;
		if (started) return;
		started = Date.now();
		tools = 0;
		timer = setInterval(paint, 1000);
		(timer as { unref?(): void }).unref?.();
		paint();
	});
	pi.on("tool_result", (_event, next) => {
		tools++;
		readPhase(next);
		paint();
	});
	pi.on("after_provider_response", (event) => {
		limits = limitsOf(event.headers) || limits;
	});
	pi.on("model_select", () => {
		limits = ""; // another provider has other limits
	});
	pi.on("agent_end", (_event, next) => {
		stop();
		refresh(next);
	});
	pi.on("session_shutdown", () => {
		stop();
		try {
			ctx?.ui.setStatus(KEY, undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
		ctx = undefined;
	});
}
