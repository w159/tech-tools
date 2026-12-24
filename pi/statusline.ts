// The Atlas facts as one status entry, which footer.ts lays out: the phase, the running time and tool count, the Atlas
// run state and fallow impact. A part that says nothing is left out.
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

/** The run-state segment without the parts that say nothing; the phase it repeats becomes the task count. */
export function atlasFacts(segment: string): string {
	return segment
		.replace(/\x1b\[[0-9;]*m/g, "")
		.replace(/^atlas +/, "")
		.split(" · ")
		.map((part) => part.replace(/^[a-z-]+ (\d+\/\d+)$/, "tasks $1"))
		.filter((part) => part && !/^(idle|research|theory|test|validate|implement|verify|done|blocked|0 live|gates \?|verified .*|quality .*)$/.test(part))
		.join(" · ");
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
	let limits = "";
	let atlas = "";
	let fallow = "";
	let phase = "";

	const paint = () => {
		try {
			const run = started ? `run ${clock(Date.now() - started)}${tools ? `, ${tools} tools` : ""}` : "";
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
			atlas = atlasFacts(a);
			fallow = /\b(off|inactive|unknown)\b/i.test(f ?? "") ? "" : (f ?? "");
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
		timer = setInterval(paint, 15_000); // slower than the eye wants, kind to the battery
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
	// not agent_end: a retry or a queued follow-up keeps the run going after it
	pi.on("agent_settled", (_event, next) => {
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
