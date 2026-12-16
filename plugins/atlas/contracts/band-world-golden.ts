// Golden plain-text rows of the band for contracts/band-world.ts. HAND-REVIEWED LITERAL: round2/design/evidence/gen4.py does not cover the
// agents noun, the blocked count beside todo, or the `queued` word for a dispatched worker the host does not list, so these rows were
// rendered from the code and read against the design line by line (round2/after/truth.md, item 4).
// Mocha and Latte render the same text; only colours differ. Asserted on both hosts (mod/view/band/band-golden.test.ts, omp/mission-panel-golden.test.ts).

export const band_120: string[] = [" ◆ ATLAS   ◐ working   todo ▰▰▰▰▱▱▱▱▱▱ 3/7   ◐ 1 running · ✗ 1 failed"];
export const band_120_rich: string[] = [" ◆ ATLAS   ◐ working   ✓ 1 plan  ──  ▸ 2 research  ──  ○ 3 build  ──  ○ 4 verify","","todo ▰▰▰▰▰▰▰▱▱▱▱▱▱▱▱▱ 3/7 · 43% · 1 blocked   ctx ▰▰▰▰▰▰▱▱▱▱ 62%    agents ◐ 1 running   ✗ 1 failed   ○ 1 queued"];
export const band_80: string[] = [" ◆ ATLAS  ◐ working · todo 3/7 · ◐ 1 running · ✗ 1 failed"];
// Wave 31: at most four segments (state+clock, todo n/m, running count, one warning); the failure word is `failed`, and the one warning beats the blocked count.
export const band_60: string[] = [" ◆ ATLAS  ◐ working · todo 3/7 · ◐ 1 running · ✗ 1 failed"];
export const band_40: string[] = [" ◆ ATLAS  ◐ working · todo 3/7"];
// Widths between the tier goldens, from bandLines over the same world: the 60 column text holds from 119 down to 59, and at 50 the running count shortens to `◐1`.
// The lane word is `working` at every width, never `starting`.
const band_wide = " ◆ ATLAS  ◐ working · todo 3/7 · ◐ 1 running · ✗ 1 failed";
export const band_below_120: Record<number, string[]> = {
  119: [band_wide], 110: [band_wide], 100: [band_wide], 99: [band_wide], 90: [band_wide], 79: [band_wide], 70: [band_wide], 59: [band_wide],
  50: [" ◆ ATLAS  ◐ working · todo 3/7 · ◐1 · ✗ 1 failed"],
};
export const brand_120: string[] = ["◖ ◆ ATLAS ◗   ATLAS brand capsule, 120 columns", "", "ASCII fallback  [ATLAS]", "ASCII ribbon    [ATLAS] > TODO  -----"];
