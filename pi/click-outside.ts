// A click outside a floating panel closes it, whichever package opened it. Pi has no option for this and takes every
// mouse event before extensions see it, so this wraps the one TUI method that decides whether a panel was hit.
// Esc is what gets sent: each panel already knows how to close on it, and a dialog reads it as "no".
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";

type View = { on(event: any, handler: (event: any, ctx: ExtensionContext) => unknown): void };

const DONE = Symbol.for("atlas.click-outside");
/** The first esc may only clear a search or leave a detail page. */
const TRIES = 3;

export function closeOnOutsideClick(tui: any): boolean {
	if (tui?.[DONE]) return true;
	// shortcut: Pi internals, checked on 1.12.0; when they are renamed panels just close with esc again.
	if (typeof tui?.dispatchMouseToOverlay !== "function" || typeof tui.getTopmostVisibleOverlay !== "function" || !Array.isArray(tui.overlayStack)) return false;
	const dispatch = tui.dispatchMouseToOverlay.bind(tui);
	let closing = false; // the click event that follows the press must not reach what was under the panel
	tui.dispatchMouseToOverlay = (event: any) => {
		const found = dispatch(event);
		if (event.type === "click" && closing) {
			closing = false;
			return { hit: true };
		}
		if (event.type !== "press") return found;
		closing = false;
		if (found.hit || event.button !== "left") return found;
		const entry = tui.getTopmostVisibleOverlay();
		if (!entry?.component?.handleInput) return found;
		closing = true;
		try {
			for (let i = 0; i < TRIES && tui.overlayStack.includes(entry); i++) entry.component.handleInput("\x1b");
		} catch {
			// a panel that fails on esc stays open
		}
		tui.requestRender?.();
		return { hit: true };
	};
	tui[DONE] = true;
	return true;
}

export function registerClickOutside(view: View) {
	view.on("session_start", (_event, ctx) => {
		// A widget factory is handed the live TUI at once; nothing is left on screen.
		ctx.ui.setWidget("atlas-click-outside", (tui: any) => {
			closeOnOutsideClick(tui);
			return { render: () => [], invalidate() {} };
		});
		ctx.ui.setWidget("atlas-click-outside", undefined);
	});
}
