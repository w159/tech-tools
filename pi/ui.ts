// The atlas mods on Pi: the omp modules, handed Pi's API. Everything draws in the TUI only;
// print, JSON and RPC modes (and worker processes) stay silent.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { registerAtlasCoreCommand } from "../plugins/atlas/omp/core-command.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { pluginRoot } from "../plugins/atlas/omp/plugin-path.ts";
import { registerTeamTool, type TypeBuilder } from "../plugins/atlas/omp/team-tool.ts";
import { registerAtlasTuiCommand } from "../plugins/atlas/omp/tui-command.ts";
import { registerBoard } from "./board.ts";
import { registerHeader } from "./header.ts";
import { registerScreen } from "./screen.ts";
import { startLive, stopLive } from "./live.ts";
import { registerStatusline } from "./statusline.ts";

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
		["footer", "./footer.ts", "registerFooter"],
		["tools", "./tools.ts", "registerTools"],
		["cards", "./cards.ts", "registerCards"],
		["working", "./working.ts", "registerWorking"],
		["agents_screen", "./agents-screen.ts", "registerAgentsScreen"],
		["prompt", "./prompt.ts", "registerPrompt"],
		["deck", "./deck.ts", "registerDeck"],
		["home", "./home.ts", "registerHome"],
		["proof", "./proof.ts", "registerProof"],
		["learn", "./learn.ts", "registerLearn"],
		["moves", "./moves.ts", "registerMoves"],
		["settings", "./settings.ts", "registerSettings"],
		["click_outside", "./click-outside.ts", "registerClickOutside"],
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
	const tuiOnly = {
		on(event: string, handler: (event: any, ctx: any) => unknown) {
			on(event, async (e, ctx) => {
				if (!inTui(ctx)) return;
				try {
					await handler(e, ctx);
				} catch {
					// cosmetic only
				}
			});
		},
	};

	await mod("look", () => registerScreen(tuiOnly));
	// Before the modules that read it, so the first snapshot is under way when they ask.
	tuiOnly.on("session_start", (_event, ctx) => startLive(ctx));
	tuiOnly.on("session_shutdown", () => stopLive());

	if (!knobOff("ATLAS_STATUSLINE")) await mod("status line", () => registerStatusline(tuiOnly));
	let board: ReturnType<typeof registerBoard> | undefined;
	await mod("board", () => {
		board = registerBoard(pi);
	});
	await mod("header", () => registerHeader(pi));
	await mod("atlas_team", () => {
		const host = {
			typebox: { Type },
			registerTool(tool: any) {
				pi.registerTool({
					...tool,
					execute: (id: string, params: unknown, signal: unknown, update: unknown, ctx: ExtensionContext) =>
						tool.execute(id, params, signal, update, { cwd: ctx.cwd, sessionManager: ctx.sessionManager }),
				});
			},
		};
		registerTeamTool(host, pluginRoot(), undefined, process.env, board?.sent, "pi");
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
