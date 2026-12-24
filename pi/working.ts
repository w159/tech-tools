// The working row and the terminal title: the Atlas phase, the tool running now and the seats at work.
// Pi's own row and title come back when the run settles or the session shuts down.
import { basename } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { clipEll, SPIN_FRAMES, SPINNER_MS } from "../plugins/atlas/mod/design/atlas-ui.ts";
import { reducedMotion } from "../plugins/atlas/mod/motion/motion.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { current, subscribe } from "./live.ts";

type View = { on(event: any, handler: (event: any, ctx: ExtensionContext) => unknown): void };

type Snapshot = ReturnType<typeof current>;

// A default phase is a placeholder, not state.
const phaseOf = (snap: Snapshot) => (snap && snap.phaseSource !== "default" ? snap.phase : "");

const atWork = (seat: { state: string }) => seat.state === "running" || seat.state === "spawning";

const seatNames = (snap: Snapshot) => (snap?.squad ?? []).filter(atWork).map((seat) => seat.name);

function seatText(seats: string[]): string {
	if (!seats.length) return "";
	return `${seats.length} ${seats.length === 1 ? "seat" : "seats"}: ${seats.join(", ")}`;
}

function rowText(asking: boolean, snap: Snapshot, tool: string): string {
	const phase = phaseOf(snap);
	const parts = asking ? [phase, "waiting for you"] : [phase, tool, seatText(seatNames(snap))];
	return parts.filter(Boolean).join(" | ");
}

const headingText = (asking: boolean, snap: Snapshot) => (asking ? "waiting for you" : phaseOf(snap) || "working");

// Pi's loader adds its spinner and padding around the text.
const workingText = (message: string) => (message ? clipEll(message, Math.max(1, (process.stdout.columns || 80) - 6)) : undefined);

const accentFrame = (ctx: ExtensionContext, frame: string) => ctx.ui.theme?.fg("accent", frame) ?? frame;

function setIndicator(ctx: ExtensionContext, asking: boolean) {
	const still = asking || reducedMotion(process.env);
	const frames = (still ? SPIN_FRAMES.slice(0, 1) : SPIN_FRAMES).map((f) => accentFrame(ctx, f));
	ctx.ui.setWorkingIndicator({ frames, intervalMs: SPINNER_MS });
}

export function registerWorking(view: View, pi: ExtensionAPI, live = { current, subscribe }) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_WORKING")) return;

	let ctx: ExtensionContext | undefined;
	let unsubscribe: (() => void) | undefined;
	let busy = false;
	let asking = false;
	let painted = "";
	const tools = new Map<string, string>(); // call id -> name; the newest still open is shown

	// Pi has no "restore the title" call, so this rebuilds its own (interactive-mode updateTerminalTitle).
	const title = (extra?: string) => {
		const project = basename(ctx!.cwd);
		if (extra !== undefined) return ["π", project, extra].filter(Boolean).join(" - ");
		return ["π", pi.getSessionName?.(), project].filter(Boolean).join(" - ");
	};

	const showing = () => busy || asking;
	const newestTool = () => [...tools.values()].at(-1) ?? "";

	const draw = (ui: ExtensionContext) => {
		const snap = live.current();
		const message = rowText(asking, snap, newestTool());
		const heading = title(headingText(asking, snap));
		// A repeat would restart the spinner on every poll.
		const next = `${asking}\n${message}\n${heading}`;
		if (next === painted) return;
		const moved = painted.split("\n")[0] !== String(asking);
		painted = next;
		ui.ui.setWorkingMessage(workingText(message));
		if (moved) setIndicator(ui, asking);
		ui.ui.setTitle(heading);
	};

	const paint = () => {
		if (!ctx || !showing()) return;
		try {
			draw(ctx);
		} catch {
			// the UI is gone: cosmetic only
		}
	};

	const restore = () => {
		busy = false;
		asking = false;
		tools.clear();
		unsubscribe?.();
		unsubscribe = undefined;
		if (!painted) return;
		painted = "";
		try {
			ctx?.ui.setWorkingMessage();
			ctx?.ui.setWorkingIndicator();
			ctx?.ui.setTitle(title());
		} catch {
			// the UI is gone: cosmetic only
		}
	};

	const start = (next: ExtensionContext) => {
		ctx = next;
		busy = true;
		unsubscribe ??= live.subscribe(paint);
		paint();
	};

	view.on("agent_start", (_event, next) => start(next));
	view.on("turn_start", (_event, next) => start(next));
	view.on("tool_execution_start", (event, next) => {
		ctx = next;
		tools.set(event.toolCallId, event.toolName);
		paint();
	});
	view.on("tool_execution_end", (event, next) => {
		ctx = next;
		tools.delete(event.toolCallId);
		paint();
	});
	view.on("ui_prompt_start", (_event, next) => {
		ctx = next;
		asking = true;
		paint();
	});
	view.on("ui_prompt_end", (_event, next) => {
		ctx = next;
		asking = false;
		// A command can prompt while nothing runs: then there is no working state to go back to.
		if (busy) paint();
		else restore();
	});
	view.on("agent_settled", (_event, next) => {
		ctx = next;
		restore();
	});
	view.on("session_shutdown", (_event, next) => {
		ctx = next;
		restore();
	});
}
