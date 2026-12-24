// The atlas mods on Pi: the omp modules, handed Pi's API. Everything draws in the TUI only;
// print, JSON and RPC modes (and worker processes) stay silent.
import { fileURLToPath } from "node:url";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { registerChannelView } from "../plugins/atlas/omp/channel-view.ts";
import { registerAtlasCoreCommand } from "../plugins/atlas/omp/core-command.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { pluginRoot } from "../plugins/atlas/omp/plugin-path.ts";
import { registerTeamTool, type TypeBuilder } from "../plugins/atlas/omp/team-tool.ts";
import { registerTodoFallback } from "../plugins/atlas/omp/todo-fallback.ts";
import { registerAtlasTuiCommand } from "../plugins/atlas/omp/tui-command.ts";
import { registerHeader } from "./header.ts";
import { startLive, stopLive } from "./live.ts";
import { registerStatusline } from "./statusline.ts";

/** Pi pads a widget line by one cell each side and keeps at most 10 lines. */
const widgetWidth = () => Math.max(1, Math.min(120, (process.stdout.columns || 120) - 2));
/** The team panel stops fitting its own lines below this, so it hides. */
const PANEL_MIN = 20;
const WIDGET_ROWS = 10;
/** Rows of a short terminal that the editor, footer, band and working row need. */
const OTHER_ROWS = 12;
/** The todo widget and the team panel share what is left, so a 24-row terminal does not repaint whole on every change. */
const widgetRows = () => Math.max(3, Math.min(WIDGET_ROWS, Math.floor(((process.stdout.rows || 40) - OTHER_ROWS) / 2)));

// team-tool.ts builds its schema with typebox's `Type`. Plain JSON Schema is the same thing and needs no import.
const OPTIONAL = Symbol("optional");
const Type: TypeBuilder = {
	Object: (props) => ({ type: "object", properties: props, required: Object.keys(props).filter((k) => !(props[k] as any)[OPTIONAL]) }),
	Union: (items) => ({ anyOf: items }),
	Literal: (value) => ({ type: "string", const: value }),
	Optional: (item) => ({ ...(item as object), [OPTIONAL]: true }),
	String: (opts) => ({ type: "string", ...opts }),
	Number: () => ({ type: "number" }),
	Array: (items) => ({ type: "array", items }),
};

const inTui = (ctx: ExtensionContext) => ctx.mode === "tui";

type Cut = (line: string) => string;

/** The omp modules measure by their own width table; Pi wraps what its table calls wider, so cut with Pi's. */
const piWidgets = (ui: ExtensionContext["ui"], cut: Cut) => ({
	setWidget: (key: string, lines: string[] | undefined) => ui.setWidget(key, lines?.map(cut)),
});

/** omp modules tell the lead from a subagent by ctx.agent.kind; on Pi a TUI session is always the lead. */
const lead = (cut: Cut) => (ctx: ExtensionContext) => ({ cwd: ctx.cwd, hasUI: true, agent: { kind: "main" }, sessionManager: ctx.sessionManager, ui: piWidgets(ctx.ui, cut) });

async function mod(name: string, register: () => unknown) {
	try {
		await register();
	} catch (error) {
		console.error(`atlas: ${name} is off: ${error instanceof Error ? error.message : String(error)}`);
	}
}

/** Imported one at a time: a missing or broken file switches off only itself. */
async function loadViews(tuiOnly: unknown, pi: ExtensionAPI) {
	for (const [name, file, register] of [
		["band", "./band.ts", "registerBand"],
		["footer", "./footer.ts", "registerFooter"],
		["overlay", "./overlay.ts", "registerOverlay"],
		["cards", "./cards.ts", "registerCards"],
		["working", "./working.ts", "registerWorking"],
		["agents_screen", "./agents-screen.ts", "registerAgentsScreen"],
		["prompt", "./prompt.ts", "registerPrompt"],
		["deck", "./deck.ts", "registerDeck"],
		["home", "./home.ts", "registerHome"],
		["proof", "./proof.ts", "registerProof"],
		["moves", "./moves.ts", "registerMoves"], // last: its widget sits directly above the prompt
	] as const) {
		if (knobOff(`ATLAS_PI_${name.toUpperCase()}`)) continue;
		await mod(name, async () => (await import(file))[register](tuiOnly, pi));
	}
	await mod("autocomplete", async () => (await import("./autocomplete.ts")).registerAutocomplete(pi));
}

export async function registerUi(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER) return;
	const on = pi.on.bind(pi) as (event: string, handler: (event: any, ctx: ExtensionContext) => unknown) => void;
	// A mod's handler runs in the TUI only, and its failure never reaches Pi.
	const view = (adapt: (ctx: ExtensionContext) => unknown) => ({
		on(event: string, handler: (event: any, ctx: any) => unknown) {
			on(event, async (e, ctx) => {
				if (!inTui(ctx)) return;
				try {
					await handler(e, adapt(ctx));
				} catch {
					// cosmetic only
				}
			});
		},
	});
	const tuiOnly = view((ctx) => ctx);
	let cut: Cut = (line) => line;
	await mod("widget width", async () => {
		const { truncateToWidth } = await import("@earendil-works/pi-tui");
		// The highlight that runs over a row can put a colour code inside an emoji; Pi then counts it a cell too narrow.
		const whole = (line: string) => line.replace(/((?:\x1b\[[0-9;]*m)+)(\ufe0f+)/g, "$2$1");
		cut = (line) => truncateToWidth(whole(line.replace(/\n/g, " ")), widgetWidth(), "…");
	});
	const asLead = view(lead((line) => cut(line)));

	// Before the modules that read it, so the first snapshot is under way when they ask.
	tuiOnly.on("session_start", (_event, ctx) => startLive(ctx));
	tuiOnly.on("session_shutdown", () => stopLive());

	if (!knobOff("ATLAS_STATUSLINE")) await mod("status line", () => registerStatusline(tuiOnly));
	await mod("header", () => registerHeader(pi, fileURLToPath(new URL("..", import.meta.url))));
	await mod("todo widget", () => {
		// Pi has no native todo tool, so the board widget is the only todo list: show it from the session start.
		const early = {
			on(event: string, handler: (event: any, ctx: any) => unknown) {
				asLead.on(event, handler);
				if (event === "before_agent_start") asLead.on("session_start", handler);
			},
		};
		registerTodoFallback(early as any, { width: widgetWidth, maxRows: widgetRows });
	});
	let channel: ReturnType<typeof registerChannelView> | undefined;
	await mod("team panel", () => {
		channel = registerChannelView(asLead as any, { columns: () => Math.min(122, process.stdout.columns || 122), minWidth: PANEL_MIN, maxRows: widgetRows });
	});
	await mod("atlas_team", () => {
		const host = {
			typebox: { Type },
			registerTool(tool: any) {
				pi.registerTool({
					...tool,
					execute: (id: string, params: unknown, signal: unknown, update: unknown, ctx: ExtensionContext) =>
						tool.execute(id, params, signal, update, { cwd: ctx.cwd, sessionManager: ctx.sessionManager, ui: inTui(ctx) ? ctx.ui : undefined }),
				});
			},
		};
		const open = channel && ((ui: any, info: any) => channel!.open(piWidgets(ui, cut) as any, info));
		registerTeamTool(host, pluginRoot(), undefined, process.env, open, "pi");
	});
	await mod("/atlas-core", () => registerAtlasCoreCommand(pi as any));
	await mod("/atlas-tui", () =>
		registerAtlasTuiCommand({
			registerCommand: (name: string, command: any) =>
				pi.registerCommand(name, {
					...command,
					// RPC has a UI but no terminal to hand over.
					handler: async (args, ctx) => {
						if (inTui(ctx)) await command.handler(args, ctx);
					},
				}),
		} as any),
	);

	await loadViews(tuiOnly, pi);
}
