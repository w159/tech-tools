// The atlas band above the editor: state and counts, the phase rail, failing gates. The todo widget lists
// the tasks and the team panel lists the workers, so the band only sums them up.
import { fileURLToPath } from "node:url";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { truncateToWidth, visibleWidth } from "@earendil-works/pi-tui";
import { contractRail, railOf } from "../plugins/atlas/mod/design/rail.ts";
import { gateTally } from "../plugins/atlas/mod/data/runstate.ts";
import { ownTodos } from "../plugins/atlas/mod/data/todos.ts";
import { bandText, createGatesCache, spawnText, type GatesCache, type PanelWorker } from "../plugins/atlas/omp/mission-panel.ts";
import { stripEscapes } from "../plugins/atlas/omp/strip-escapes.ts";
import { keyLabel } from "./keys.ts";
import { footerOnScreen, headerAlert } from "./footer.ts";
import { current, startLive, stopLive, subscribe, type Live } from "./live.ts";

const KEY = "atlas-band";
const GATES = fileURLToPath(new URL("../plugins/atlas/scripts/atlas_gates.py", import.meta.url));

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Color = (color: any, text: string) => string;

const LIVE = { current, startLive, stopLive, subscribe };

const WORKER_STATE: Record<string, PanelWorker["state"]> = { spawning: "queued", running: "running", input: "waiting", stuck: "waiting", failed: "failed" };

type Gates = ReturnType<GatesCache["read"]>;
type Failing = ReturnType<typeof gateTally>["checks"];

const panelWorkers = (squad: Live["squad"]) =>
	squad.flatMap((a): PanelWorker[] => (WORKER_STATE[a.state] ? [{ name: a.name, secs: 0, state: WORKER_STATE[a.state] }] : []));

function worthShowing(s: Live, busy: boolean, workers: PanelWorker[], failing: Failing, tally: ReturnType<typeof gateTally>, alert: string): boolean {
	const open = s.todos.some((t) => t.status !== "completed");
	const live = workers.some((w) => w.state !== "failed");
	return [busy, open, live, failing.length, tally.stop?.blocked, alert].some(Boolean);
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
	// `blocked` is not on the rail, which would light its first step instead.
	if (s.phase === "blocked") return [fg("warning", " ✗ blocked")];
	const rail = railOf(contractRail(s.contract), s.phase);
	const whole = ` ${rail.ids.map((id, i) => railStep(id, rail.states[i], fg)).join(fg("dim", " ─ "))}`;
	const plain = 1 + rail.ids.join("").length + rail.ids.length * 5 - 3;
	return [plain <= width ? whole : fg("accent", ` ${rail.phase} ${Math.min(rail.index + 1, rail.ids.length)}/${rail.ids.length}`)];
}

const PANEL_HINT = ` (/atlas-panel or ${keyLabel("ctrl+alt+a")})`;

function failingRows(failing: Failing, width: number, fg: Color): string[] {
	if (!failing.length) return [];
	const row = ` ✗ ${stripEscapes(failing.map((c) => c.name ?? c.id).join(", ")).replace(/\s+/g, " ")}`;
	// The names matter more than the hint, so it is dropped whole, never cut.
	const hint = visibleWidth(row + PANEL_HINT) <= width ? fg("dim", PANEL_HINT) : "";
	return [fg("warning", row) + hint];
}

function taskRows(s: Live, fg: Color): string[] {
	// The todo widget is up whenever this session has rows (same filter as its own), and it shows the current task.
	const task = ownTodos(s.todos, s.sessionId).length ? undefined : s.todos.find((t) => t.status === "in_progress");
	return task ? [fg("muted", ` ▸ ${stripEscapes(task.content).replace(/\s+/g, " ")}`)] : [];
}

/** The band's rows, or none when there is nothing to report. */
export function bandRows(s: Live, gates: Gates, busy: boolean, width: number, fg: Color = (_c, t) => t, alert = ""): string[] {
	const workers = panelWorkers(s.squad);
	const tally = gateTally(gates ?? []);
	const failing = tally.checks.filter((c) => !c.ok && !c.pending);
	if (!worthShowing(s, busy, workers, failing, tally, alert)) return [];

	const head = stripEscapes(headerText(s, workers, gates, busy, width));
	const header = fg(failing.length ? "warning" : "accent", head);
	const warning = alert ? [fg("warning", ` ! ${alert}`)] : [];
	// Three rows: the rail gives way so a header warning never pushes the failing gates out.
	const rail = alert && failing.length ? [] : railRows(s, width, fg);
	const rows = [header, ...warning, ...rail, ...failingRows(failing, width, fg), ...taskRows(s, fg)];
	// "ATLAS ○ idle" alone is a dead row.
	if (rows.length === 1 && /○ idle$/.test(head)) return [];
	return rows.slice(0, 3).map((line) => truncateToWidth(line, width));
}

export function registerBand(view: View, _pi: ExtensionAPI, deps: { gates?: GatesCache; live?: typeof LIVE } = {}) {
	if (process.env.ATLAS_PI_WORKER) return;
	const gates = deps.gates ?? createGatesCache(spawnText, Date.now, GATES);
	const live = deps.live ?? LIVE;
	// Loaded apart, as in footer.ts: a contract module that fails to load must not take the band down.
	let contract: typeof import("./contract.ts") | undefined;
	void import("./contract.ts").then((m) => (contract = m), () => {});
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
		render: (width: number) => rowsOf(s, read, width, (c, t) => theme.fg(c, t)),
	});

	// The footer shows the header warning itself; the band takes over only while it is not on screen.
	const rowsOf = (s: Live, read: Gates, width: number, fg?: Color): string[] => {
		try {
			return bandRows(s, read, busy, width, fg, footerOnScreen() ? "" : headerAlert(contract?.contractState()));
		} catch {
			return ["atlas band: render failed".slice(0, Math.max(0, width))]; // a throwing widget would take the TUI down
		}
	};

	const draw = (ui: ExtensionContext, s: Live) => {
		const read = readGates(s);
		// Set the widget only when what it says changes: the poller calls every 1.5 s.
		const wide = rowsOf(s, read, 200);
		const next = wide.join("\n");
		if (next === shown) return;
		shown = next;
		ui.ui.setWidget(KEY, wide.length ? widget(s, read) : undefined);
	};

	const paint = (s = live.current()) => {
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
		off = live.subscribe(paint);
		live.startLive(next);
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
		live.stopLive();
		next.ui.setWidget(KEY, undefined);
	});
}
