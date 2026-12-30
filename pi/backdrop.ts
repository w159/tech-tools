// The screen behind an open Atlas dialog, pulled toward the background so that the dialog is what the eye finds.
// Pi keeps drawing the screen underneath; only the colors of the finished lines change, once per distinct line.
import { dialogs } from "./frame.ts";
import { can, mix, RESET, tokens } from "./look.ts";

const INK = 0.62; // how far text goes toward the background
const FILL = 0.55;
const KEEP = 600;
let from: unknown;
const done = new Map<string, string>();

const hex = (r: number, g: number, b: number) => `#${[r, g, b].map((v) => Math.max(0, Math.min(255, v || 0)).toString(16).padStart(2, "0")).join("")}`;
const color = (layer: number, value: string) => `\x1b[${layer};2;${[1, 3, 5].map((i) => Number.parseInt(value.slice(i, i + 2), 16)).join(";")}m`;

export function dimmed(line: string): string {
	const t = tokens();
	if (from !== t) {
		done.clear();
		from = t;
	}
	const known = done.get(line);
	if (known !== undefined) return known;
	const plain = color(38, mix(t.text, t.bg, INK));
	const out = `${plain}${line.replace(/\x1b\[([0-9;]*)m/g, (all, list: string) => {
		const codes = (list || "0").split(";").map(Number);
		const rest: number[] = [];
		let colors = "";
		for (let i = 0; i < codes.length; i++) {
			const code = codes[i]!;
			if ((code === 38 || code === 48) && codes[i + 1] === 2) {
				colors += color(code, mix(hex(codes[i + 2]!, codes[i + 3]!, codes[i + 4]!), t.bg, code === 38 ? INK : FILL));
				i += 4;
			} else if ((code === 38 || code === 48) && codes[i + 1] === 5) i += 2; // an indexed color: the plain one stands in
			else if (code === 0) {
				rest.push(0);
				colors = plain;
			} else if (code === 39 || (code >= 30 && code <= 37) || (code >= 90 && code <= 97)) colors += plain;
			else if (code !== 7) rest.push(code); // reversed text would stay bright
		}
		return `${rest.length ? `\x1b[${rest.join(";")}m` : ""}${colors}` || all;
	})}${RESET}`;
	if (done.size > KEEP) done.clear();
	done.set(line, out);
	return out;
}

let screen: any;
/** Whether a screen of Atlas lies over everything else. */
export const dialogShown = (): boolean => {
	const top = screen?.getTopmostVisibleOverlay?.()?.component;
	return !!top && dialogs.has(top);
};

const PATCHED = Symbol.for("atlas.backdrop");
export function dimBehindDialogs(tui: any): boolean {
	screen = tui;
	// Pi loads this file again for /reload and for another session, on the same screen: the newest load does the drawing
	const draw = (lines: string[]) => {
		const top = tui.getTopmostVisibleOverlay()?.component;
		return top && dialogs.has(top) && can().color ? lines.map((line) => (line.includes("\x1b_G") ? line : dimmed(line))) : lines;
	};
	if (tui?.[PATCHED]) {
		tui[PATCHED] = draw;
		return true;
	}
	// shortcut: Pi internals, checked on 1.12.0; when they are renamed the screen behind a dialog just stays bright.
	if (typeof tui?.compositeOverlays !== "function" || typeof tui.getTopmostVisibleOverlay !== "function") return false;
	const composite = tui.compositeOverlays.bind(tui);
	tui[PATCHED] = draw;
	tui.compositeOverlays = (lines: string[], ...rest: unknown[]) => composite(tui[PATCHED](lines), ...rest);
	return true;
}
