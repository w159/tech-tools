// What every Atlas screen on Pi needs before it draws: the colors of the theme in use, and the few places where Pi's own
// screen is asked to do a little more (the pointer over a button, a dimmed screen behind a dialog).
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import { dimBehindDialogs } from "./backdrop.ts";
import { harmonize, lookAt } from "./look.ts";
import { errorOf } from "../plugins/atlas/mod/ui/sources.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { letGo, watch } from "./pointer.ts";
import { measureWith } from "./tools.ts";

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };

const FOLLOWS = Symbol.for("atlas.pi.theme");
/** Pi makes its theme again when the terminal's colors arrive or change, and then clears what it has drawn: that is the moment. */
function followTheme(screen: any, theme: object) {
	const apply = () => {
		try {
			return harmonize(theme);
		} catch {
			return false; // cosmetic only
		}
	};
	if (typeof screen?.invalidate === "function" && !screen[FOLLOWS]) {
		const pi = screen.invalidate;
		screen[FOLLOWS] = true;
		screen.invalidate = function (...args: unknown[]) {
			apply();
			return pi.apply(this, args);
		};
	}
	if (apply()) screen.invalidate?.();
}

const WORDS = Symbol.for("atlas.pi.errors");
/** Pi prints a provider's error as the JSON it came in; its message is what says something. The stored text stays whole. */
export function plainErrors(pi: { AssistantMessageComponent?: { prototype: any } }) {
	const shape = pi.AssistantMessageComponent?.prototype;
	if (typeof shape?.updateContent !== "function" || shape[WORDS]) return;
	const own = shape.updateContent;
	shape[WORDS] = true;
	shape.updateContent = function (message: any, ...rest: unknown[]) {
		const raw = message?.stopReason === "error" && typeof message.errorMessage === "string" ? message.errorMessage : "";
		return own.call(this, raw.includes("{") ? { ...message, errorMessage: errorOf(raw) } : message, ...rest);
	};
}

export function registerScreen(view: View) {
	view.on("session_start", async (_event, ctx) => {
		const { theme } = ctx.ui;
		const [pi, tui] = await Promise.all([import("@earendil-works/pi-coding-agent"), import("@earendil-works/pi-tui")]);
		measureWith(tui);
		if (!knobOff("ATLAS_PI_TOOLS")) plainErrors(pi as any);
		let read: { colors: unknown; hex?: string } | undefined;
		lookAt({
			theme,
			hex: (color) => tui.colorToHex(color as Parameters<typeof tui.colorToHex>[0]),
			// A theme whose tokens are all "the terminal's own" answers with the colors the terminal reported.
			background() {
				if (read?.colors === theme.colors) return read.hex;
				const own = Object.fromEntries(Object.keys(theme.colors).map((token) => [token, ""])) as any;
				const plain = new pi.Theme(own, {} as any, theme.getColorMode(), { appearance: theme.appearance });
				read = { colors: theme.colors, hex: tui.colorToHex(plain.colors.selectedBg) };
				return read.hex;
			},
		});
		// A widget factory is handed the live TUI at once; nothing is left on screen.
		ctx.ui.setWidget("atlas-screen", (screen) => {
			watch(screen);
			dimBehindDialogs(screen);
			if (!knobOff("ATLAS_PI_THEME")) followTheme(screen, theme);
			return { render: () => [], invalidate() {} };
		});
		ctx.ui.setWidget("atlas-screen", undefined);
	});
	view.on("session_shutdown", () => {
		letGo();
		lookAt(undefined);
	});
}
