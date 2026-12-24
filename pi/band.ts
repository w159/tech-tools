// The atlas band above the editor: state and counts, the phase rail, failing gates. The todo widget lists
// the tasks and the team panel lists the workers, so the band only sums them up.
import { fileURLToPath } from "node:url";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { truncateToWidth } from "@earendil-works/pi-tui";
import { contractRail, railOf } from "../plugins/atlas/mod/design/rail.ts";
import { gateTally } from "../plugins/atlas/mod/data/runstate.ts";
import { ownTodos } from "../plugins/atlas/mod/data/todos.ts";
import { bandText, createGatesCache, spawnText, type GatesCache, type PanelWorker } from "../plugins/atlas/omp/mission-panel.ts";
import { stripEscapes } from "../plugins/atlas/omp/strip-escapes.ts";
import { current, startLive, stopLive, subscribe, type Live } from "./live.ts";

const KEY = "atlas-band";
const GATES = fileURLToPath(new URL("../plugins/atlas/scripts/atlas_gates.py", import.meta.url));

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Color = (color: any, text: string) => string;

const WORKER_STATE: Record<string, PanelWorker["state"]> = { spawning: "queued", running: "running", input: "waiting", stuck: "waiting", failed: "failed" };

type Gates = ReturnType<GatesCache["read"]>;
type Failing = ReturnType<typeof gateTally>["checks"];

const panelWorkers = (squad: Live["squad"]) =>
	squad.flatMap((a): PanelWorker[] => (WORKER_STATE[a.state] ? [{ name: a.name, secs: 0, state: WORKER_STATE[a.state] }] : []));

function worthShowing(s: Live, busy: boolean, workers: PanelWorker[], failing: Failing, tally: ReturnType<typeof gateTally>): boolean {
	const open = s.todos.some((t) => t.status !== "completed");
	const live = workers.some((w) => w.state !== "failed");
	return [busy, open, live, failing.length, tally.stop?.blocked].some(Boolean);
}

function headerText(s: Live, workers: PanelWorker[], gates: Gates, busy: boolean, width: number): string {
	const head = bandText(
		{ width, maxLines: 1, tick: 0, spin: "", laneSpin: "", rich: false, phase: s.phase, phases: contractRail(s.contract), done: s.counts.done, total: s.counts.total, workers, notes: [], gates, leadBusy: busy, blocked: s.phase === "blocked" },
		width,
	)[0];
	// With no plan and no header the reader's phase is a placeholder, so its figure is not shown.
	return s.phaseSource === "default" ? (head ?? "").replace(/\s+(· )?phase \d+\/\d+/, "") : (head ?? "");
}

function railStep(id: string, state: string, fg: Color): string {
	if (state === "current") return fg("accent", `▸ ${id}`);
	return state === "done" ? fg("success", `✓ ${id}`) : fg("dim", `○ ${id}`);
}

function railRows(s: Live, width: number, fg: Color): string[] {
	// Only once the run has a phase of its own: the default "research" of an empty board is not state.
	if (s.phaseSource === "default") return [];
	const rail = railOf(contractRail(s.contract), s.phase);
	const whole = ` ${rail.ids.map((id, i) => railStep(id, rail.states[i], fg)).join(fg("dim", " ─ "))}`;
	const plain = 1 + rail.ids.join("").length + rail.ids.length * 5 - 3;
	return [plain <= width ? whole : fg("accent", ` ${rail.phase} ${Math.min(rail.index + 1, rail.ids.length)}/${rail.ids.length}`)];
}

function failingRows(failing: Failing, fg: Color): string[] {
	if (!failing.length) return [];
	return [fg("warning", ` ✗ ${stripEscapes(failing.map((c) => c.name ?? c.id).join(", ")).replace(/\s+/g, " ")}`)];
}

function taskRows(s: Live, fg: Color): string[] {
	// The todo widget is up whenever this session has rows (same filter as its own), and it shows the current task.
	const task = ownTodos(s.todos, s.sessionId).length ? undefined : s.todos.find((t) => t.status === "in_progress");
	return task ? [fg("muted", ` ▸ ${stripEscapes(task.content).replace(/\s+/g, " ")}`)] : [];
}

/** The band's rows, or none when there is nothing to report. */
export function bandRows(s: Live, gates: Gates, busy: boolean, width: number, fg: Color = (_c, t) => t): string[] {
	const workers = panelWorkers(s.squad);
	const tally = gateTally(gates ?? []);
	const failing = tally.checks.filter((c) => !c.ok && !c.pending);
	if (!worthShowing(s, busy, workers, failing, tally)) return [];

	const header = fg(failing.length ? "warning" : "accent", stripEscapes(headerText(s, workers, gates, busy, width)));
	const rows = [header, ...railRows(s, width, fg), ...failingRows(failing, fg), ...taskRows(s, fg)];
	return rows.slice(0, 3).map((line) => truncateToWidth(line, width));
}

export function registerBand(view: View, _pi: ExtensionAPI, deps: { gates?: GatesCache } = {}) {
	if (process.env.ATLAS_PI_WORKER) return;
	const gates = deps.gates ?? createGatesCache(spawnText, Date.now, GATES);
	let ctx: ExtensionContext | undefined;
	let off: (() => void) | undefined;
	let busy = false;
	let shown = "";

	const readGates = (s: Live) => {
		if (s.root) gates.refresh(s.sessionId, s.root);
		return gates.read();
	};

	const widget = (s: Live, read: Gates) => (_tui: unknown, theme: { fg(color: any, text: string): string }) => ({
		invalidate() {},
		render: (width: number) => bandRows(s, read, busy, width, (c, t) => theme.fg(c, t)),
	});

	const draw = (ui: ExtensionContext, s: Live) => {
		const read = readGates(s);
		// Set the widget only when what it says changes: the poller calls every 1.5 s.
		const wide = bandRows(s, read, busy, 200);
		const next = wide.join("\n");
		if (next === shown) return;
		shown = next;
		ui.ui.setWidget(KEY, wide.length ? widget(s, read) : undefined);
	};

	const paint = (s = current()) => {
		if (!ctx || !s) return;
		try {
			draw(ctx, s);
		} catch {
			// cosmetic only
		}
	};

	view.on("session_start", (_event, next) => {
		ctx = next;
		shown = "";
		busy = false;
		off?.();
		off = subscribe(paint);
		startLive(next);
		paint();
	});
	view.on("agent_start", () => {
		busy = true;
		paint();
	});
	view.on("agent_end", () => {
		busy = false;
		paint();
	});
	view.on("session_shutdown", (_event, next) => {
		off?.();
		off = undefined;
		ctx = undefined;
		shown = "";
		stopLive();
		next.ui.setWidget(KEY, undefined);
	});
}
