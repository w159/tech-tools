// The atlas side panel (mod/view/panel) as a floating Pi overlay: /atlas-panel or ctrl+alt+a.
import { join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { gateTally } from "../plugins/atlas/mod/data/runstate.ts";
import { uiFromEnv } from "../plugins/atlas/mod/design/atlas-ui.ts";
import { headerRows, PANEL_TABS, panelLines, type PanelTab } from "../plugins/atlas/mod/view/panel/panel-layout.ts";
import { panelModelOf } from "../plugins/atlas/mod/view/panel/pane/sidebar-model.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { createGatesCache, spawnText } from "../plugins/atlas/omp/mission-panel.ts";
import { paintRow } from "../plugins/atlas/omp/panel-view.ts";
import { pluginRoot } from "../plugins/atlas/omp/plugin-path.ts";
import { stripEscapes } from "../plugins/atlas/omp/strip-escapes.ts";
import { current, startLive, subscribe, type Live } from "./live.ts";

const SHORTCUT = "ctrl+alt+a"; // no Pi default binds it (docs/keybindings.md)
const TABS = PANEL_TABS.map((t) => t.id);

// The health view draws nothing without this. It holds only what the shared poller and gate read have: hook, event and
// run history are recorded by the Claude host alone, so those rows stay blank.
function healthOf(s: Live, groups: NonNullable<ReturnType<ReturnType<typeof createGatesCache>["read"]>>): NonNullable<ReturnType<typeof panelModelOf>["health"]> {
	const tally = gateTally(groups);
	return {
		gates: { total: tally.total, green: tally.green, checks: tally.checks },
		...(s.contextPct > 0 ? { ctxPct: s.contextPct } : {}),
	};
}

type PanelRows = ReturnType<typeof panelLines>;

// The panel's message box sends nothing here, so it and its hint are left out.
function withoutMessageBox(rows: PanelRows): PanelRows {
	const box = rows.findIndex((l) => l.press?.kind === "compose");
	if (box < 0) return rows;
	return rows.slice(0, box).filter((l) => !l.runs.some((x) => x.t.startsWith("write to the lead below")));
}

function withoutTrailingBlanks(rows: PanelRows): PanelRows {
	let kept = rows;
	while (kept.at(-1)?.runs.every((x) => !x.t.trim())) kept = kept.slice(0, -1);
	return kept;
}

interface Frame {
	tab: PanelTab;
	ui: ReturnType<typeof uiFromEnv>;
	gates: ReturnType<typeof createGatesCache>;
	width: number;
	room: number;
}

/** The panel split into the rows that stay on top and the rows that scroll. */
function panelSections(snapshot: Live, { tab, ui, gates, width, room }: Frame) {
	const model = panelModelOf(
		{ snapshot, look: ui, gates: gates.read() ?? [], core: null, ui: { recipient: null, expanded: null, draft: "", view: tab }, columns: width + 1, rows: room, tick: Math.floor(Date.now() / 100) },
		ui,
		width,
	);
	// Only the health view: with health set, the gates tab would word its header differently.
	// Until the gates are read the view stays blank rather than saying healthy.
	const groups = gates.read();
	if (tab === "core" && groups) model.health = healthOf(snapshot, groups);
	const rows = withoutTrailingBlanks(withoutMessageBox(panelLines(model)));
	const lines = rows.map((l) => paintRow(l.runs.map((x) => ({ ...x, t: stripEscapes(x.t) })), width, ui));
	const fixed = headerRows(model).length;
	return { head: lines.slice(0, fixed), body: lines.slice(fixed) };
}

function viewSections(snapshot: Live | undefined, frame: Frame): { head: string[]; body: string[] } {
	if (snapshot?.root) return panelSections(snapshot, frame);
	return { head: [], body: [snapshot ? "No .atlas state in this project." : "Reading atlas state..."] };
}

const scrollPosition = (scroll: number, visible: number, total: number) => (total > visible ? `  ${scroll + 1}-${Math.min(total, scroll + visible)}/${total}` : "");

type Matches = typeof import("@earendil-works/pi-tui").matchesKey;
type Key = Parameters<Matches>[1];

const CLOSE_KEYS: Key[] = ["escape", "q", "ctrl+c"];
const KEY_MOVES: { keys: Key[]; tabStep: number; scrollStep: number }[] = [
	{ keys: ["left", "shift+tab"], tabStep: -1, scrollStep: 0 },
	{ keys: ["right", "tab"], tabStep: 1, scrollStep: 0 },
	{ keys: ["up"], tabStep: 0, scrollStep: -1 },
	{ keys: ["down"], tabStep: 0, scrollStep: 1 },
];

const pressed = (matches: Matches, data: string, keys: Key[]) => keys.some((key) => matches(data, key));

type View = { on(event: string, handler: (event: any, ctx: any) => unknown): void };

export function registerOverlay(view: View, pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_OVERLAY")) return;
	// Set while the overlay is up: it closes it, and keeps a second one from opening.
	let close: (() => void) | undefined;

	async function open(ctx: ExtensionContext) {
		if (ctx.mode !== "tui" || close) return;
		close = () => {}; // claimed before the first await
		let unsubscribe: () => unknown = () => {};
		try {
			// Loaded here so the rest of the adapter loads where pi-tui cannot be resolved (bun tests).
			const { matchesKey, truncateToWidth } = await import("@earendil-works/pi-tui");
			const ui = uiFromEnv();
			const gates = createGatesCache(spawnText, Date.now, join(pluginRoot(), "scripts", "atlas_gates.py"));
			const session = ctx.sessionManager.getSessionId();
			const refreshGates = (s: Live | undefined) => {
				if (s?.root) gates.refresh(session, s.root);
			};
			startLive(ctx);
			refreshGates(current());
			await ctx.ui.custom<void>(
				(tui, _theme, _keys, done) => {
					let tab: PanelTab = "route";
					let scroll = 0;
					close = () => done();
					unsubscribe = subscribe((s) => {
						refreshGates(s);
						tui.requestRender();
					});
					const draw = (width: number): string[] => {
						const rows = tui.terminal.rows;
						const height = Math.max(3, Math.min(Math.floor(rows * 0.85), rows - 2));
						const room = height - 1; // the key hint
						const { head, body } = viewSections(current(), { tab, ui, gates, width, room });
						const visible = Math.max(1, room - head.length);
						scroll = Math.max(0, Math.min(scroll, body.length - visible));
						return [...head, ...body.slice(scroll, scroll + visible), `tab/←→ view  ↑↓ scroll  esc/q close${scrollPosition(scroll, visible, body.length)}`]
							.slice(-height)
							.map((line) => truncateToWidth(line, width));
					};
					return {
						render(width: number) {
							try {
								return draw(width);
							} catch {
								return [truncateToWidth("atlas panel unavailable (esc closes)", width)];
							}
						},
						handleInput(data: string) {
							if (pressed(matchesKey, data, CLOSE_KEYS)) return done();
							const move = KEY_MOVES.find(({ keys }) => pressed(matchesKey, data, keys));
							if (!move) return;
							if (move.tabStep) {
								tab = TABS[(TABS.indexOf(tab) + move.tabStep + TABS.length) % TABS.length]!;
								scroll = 0;
							} else scroll += move.scrollStep;
							tui.requestRender();
						},
						invalidate() {},
					};
				},
				{ overlay: true, overlayOptions: { anchor: "center", width: "80%", minWidth: 40, maxHeight: "85%", margin: 1 } },
			);
		} catch {
			// cosmetic only
		} finally {
			unsubscribe();
			close = undefined;
		}
	}

	pi.registerCommand("atlas-panel", { description: "Open the Atlas panel overlay", handler: async (_args, ctx) => open(ctx) });
	pi.registerShortcut(SHORTCUT, { description: "Open the Atlas panel overlay", handler: async (ctx) => open(ctx) });
	view.on("session_shutdown", () => close?.());
}
