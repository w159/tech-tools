// One entry in Pi's own footer. The footer already shows the folder, branch, tokens, cost, context and model,
// so this adds only what it lacks: the running time and tool count, the Atlas run state and fallow impact.
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import { fetchAtlasSegment, fetchFallowSegment } from "../plugins/atlas/omp/status-segments.ts";

const KEY = "atlas";

const clock = (ms: number) => `${Math.floor(ms / 60_000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

export function registerStatusline(pi: { on(event: any, handler: (event: any, ctx: ExtensionContext) => void): void }) {
	let ctx: ExtensionContext | undefined;
	let timer: ReturnType<typeof setInterval> | undefined;
	let started = 0;
	let tools = 0;
	let atlas = "";
	let fallow = "";

	const paint = () => {
		try {
			const run = started ? `run ${clock(Date.now() - started)}, ${tools} tools` : "";
			ctx?.ui.setStatus(KEY, [run, atlas, fallow].filter(Boolean).join(" | ") || undefined);
		} catch {
			// the UI is gone: cosmetic only
		}
	};
	const refresh = (next: ExtensionContext) => {
		ctx = next;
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
	pi.on("tool_result", () => {
		tools++;
		paint();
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
