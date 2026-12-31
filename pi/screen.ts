// What every Atlas screen on Pi needs before it draws: the colors of the theme in use, and the few places where Pi's own
// screen is asked to do a little more (the pointer over a button, a dimmed screen behind a dialog).
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import { dimBehindDialogs } from "./backdrop.ts";
import { harmonize, lookAt } from "./look.ts";
import { errorOf } from "../plugins/atlas/mod/ui/sources.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { letGo, watch } from "./pointer.ts";
import { foldedAway, refusalGone } from "./steps.ts";
import { paintedBg } from "./themes.ts";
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

const FOLDED = Symbol.for("atlas.pi.folded");
const NONE: string[] = [];
/**
 * What the agent says between two calls stands as the heading of the calls after it (steps.ts), and what it thinks is not
 * part of the conversation until it is asked for: Pi's own ctrl+t shows it, ATLAS_PI_THINKING=on always does.
 * Display only: the messages stay as they are. Pi loads this file again for /reload and for another session, while its
 * own components stay patched: so the patch asks what the newest load put in FOLDED.
 */
export function foldMessages(pi: { AssistantMessageComponent?: { prototype: any }; CustomMessageComponent?: { prototype: any } }) {
	const host = globalThis as any;
	host[FOLDED] = { foldedAway, refusalGone };
	const said = pi.AssistantMessageComponent?.prototype;
	if (typeof said?.render === "function" && typeof said.updateContent === "function" && !said[FOLDED]) {
		said[FOLDED] = true;
		const { render, updateContent, setHideThinkingBlock } = said;
		let thinking = false;
		said.render = function (width: number) {
			return host[FOLDED].foldedAway(this.lastMessage) ? NONE : render.call(this, width);
		};
		said.updateContent = function (message: any, ...rest: unknown[]) {
			const quiet = !thinking && !/^(?:1|on|true)$/i.test(process.env.ATLAS_PI_THINKING ?? "") && Array.isArray(message?.content) && message.content.some((c: any) => c?.type === "thinking");
			const out = updateContent.call(this, quiet ? { ...message, content: message.content.filter((c: any) => c?.type !== "thinking") } : message, ...rest);
			this.lastMessage = message;
			return out;
		};
		said.setHideThinkingBlock = function (hide: boolean) {
			thinking = !hide;
			return setHideThinkingBlock.call(this, hide);
		};
	}
	const card = pi.CustomMessageComponent?.prototype;
	if (typeof card?.render === "function" && !card[FOLDED]) {
		card[FOLDED] = true;
		const { render } = card;
		card.render = function (width: number) {
			return this.message?.customType === "atlas-stop" && host[FOLDED].refusalGone(this, !!this._expanded) ? NONE : render.call(this, width);
		};
	}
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
		if (!knobOff("ATLAS_PI_TOOLS")) {
			plainErrors(pi as any);
			foldMessages(pi as any);
		}
		let read: { colors: unknown; hex?: string } | undefined;
		lookAt({
			theme,
			hex: (color) => tui.colorToHex(color as Parameters<typeof tui.colorToHex>[0]),
			// A theme whose tokens are all "the terminal's own" answers with the colors the terminal reported.
			background() {
				const now = paintedBg(theme.name);
				if (now) return now;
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
