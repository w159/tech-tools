// host/band-share.ts: C1 (round 6), the band above the prompt is shared. The host stacks every plugin's AbovePrompt row (AbovePromptList); this module
// remembers how many rows the other plugins took, so the band's next render yields its optional rows to them (view/band/share.ts).
// Module scope, never `$.state`: the host denies a state write while ui.render dispatches. When the figure moves it asks one repaint on a timer.
import { atom, type EngineInterface, update } from 'claude-code';
import { othersRows } from '../view/band/share';

// Declared here, not imported: Claude Code's mod loader only accepts atoms declared in the file that uses them.
// fallow-ignore-next-line code-duplication -- the loader rejects imported atoms, so each host file must declare its own copy
const easeTickState = atom({ plugin: 'atlas', key: 'easeTick' } as const, 0); // the band's render reads it: a bump redraws the band

let took = 0;
let redraw: { cancel(): void } | null = null;

/** Rows the other plugins' band rows took at the last AbovePromptList (0 alone). */
export const othersTook = (): number => took;

/** Test seam: forget what the others took. */
export const resetShared = (): void => { redraw?.cancel(); redraw = null; took = 0; };

/** Hears the band's settled rows; when the other plugins' rows changed, one repaint lays the band out again beside them. */
export function noteShared($: EngineInterface, rows: readonly { plugin: string; tree: unknown }[]): void {
	const n = othersRows(rows);
	if (n === took) return;
	took = n;
	redraw?.cancel();
	const timer = $.clock.every(1, () => {
		timer.cancel();
		if (redraw === timer) redraw = null;
		void update($, easeTickState, (x) => x + 1).catch(() => undefined);
	});
	redraw = timer;
}
