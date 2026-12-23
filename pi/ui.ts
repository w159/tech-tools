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
import { registerStatusline } from "./statusline.ts";

/** Pi pads a widget line by one cell each side and keeps at most 10 lines. */
const widgetWidth = () => Math.max(1, Math.min(120, (process.stdout.columns || 120) - 2));
/** The team panel stops fitting its own lines below this, so it hides. */
const PANEL_MIN = 20;
const WIDGET_ROWS = 10;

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

/** omp modules tell the lead from a subagent by ctx.agent.kind; on Pi a TUI session is always the lead. */
function lead(ctx: ExtensionContext) {
	return { cwd: ctx.cwd, hasUI: true, agent: { kind: "main" }, sessionManager: ctx.sessionManager, ui: ctx.ui };
}

function mod(name: string, register: () => unknown) {
	try {
		register();
	} catch (error) {
		console.error(`atlas: ${name} is off: ${error instanceof Error ? error.message : String(error)}`);
	}
}

export function registerUi(pi: ExtensionAPI) {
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
	const asLead = view(lead);

	if (!knobOff("ATLAS_STATUSLINE")) mod("status line", () => registerStatusline(tuiOnly));
	mod("header", () => registerHeader(pi, fileURLToPath(new URL("..", import.meta.url))));
	mod("todo widget", () => {
		// Pi has no native todo tool, so the board widget is the only todo list: show it from the session start.
		const early = {
			on(event: string, handler: (event: any, ctx: any) => unknown) {
				asLead.on(event, handler);
				if (event === "before_agent_start") asLead.on("session_start", handler);
			},
		};
		registerTodoFallback(early as any, { width: widgetWidth, maxRows: WIDGET_ROWS });
	});
	let channel: ReturnType<typeof registerChannelView> | undefined;
	mod("team panel", () => {
		channel = registerChannelView(asLead as any, { columns: () => Math.min(122, process.stdout.columns || 122), minWidth: PANEL_MIN });
	});
	mod("atlas_team", () => {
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
		registerTeamTool(host, pluginRoot(), undefined, process.env, channel?.open, "pi");
	});
	mod("/atlas-core", () => registerAtlasCoreCommand(pi as any));
	mod("/atlas-tui", () =>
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
}
