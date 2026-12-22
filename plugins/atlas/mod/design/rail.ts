// rail.ts: the one phase rail. The Claude Code band, the HUD's rich rail, the side panel and the omp mission panel all list
// the same phase ids and light the same one, because they all ask this module. A rail is the operating contract's phases
// without the three that are not steps: `validate` (an optional pass, not every plan has it), `blocked` (a state) and
// `done` (the end: every step reads complete, the lit index is the rail's length).
import type { Contract } from '../contract';

/** Phases that are not rail steps. */
export const RAIL_SKIP: ReadonlySet<string> = new Set(['validate', 'blocked', 'done']);

/** The steps every surface counts: the contract's todo phases (six) where it lists them, else its rail (the band head's `test 3/6`, the panel's rail and the band's `done 1/6` read these). */
export const contractSteps = (c: Pick<Contract, 'phases'> & { todoPhases?: readonly string[] }): string[] => (c.todoPhases?.length ? [...c.todoPhases] : contractRail(c));

/** The contract's rail when a host has not read one (omp before it loads the file): contracts/operating-contract.json `phases` minus RAIL_SKIP (omp/rail.test.ts keeps the two equal). */
export const RAIL_DEFAULT: readonly string[] = ['research', 'theory', 'test', 'implement', 'verify'];

/** The rail ids of a list of contract phase ids, in contract order. An empty or absent list is the default rail. */
export const railIds = (phases?: readonly string[]): string[] => {
  const ids = (phases ?? []).filter((id) => !RAIL_SKIP.has(id));
  return ids.length ? ids : [...RAIL_DEFAULT];
};

/** The rail of a snapshot contract. */
export const contractRail = (c: Pick<Contract, 'phases'>): string[] => railIds(c.phases.map((p) => p.id as string));

/** Where one rail step stands: `done` (the run entered it and moved on, or the run ended after it), `current` (the lit step), `skipped` (the run passed it or ended without entering it:
 * a dim `–`), `pending` (still ahead of a live run). */
export type StepState = 'done' | 'current' | 'skipped' | 'pending';

export type Rail = {
  /** Rail step ids in order. */
  ids: string[];
  /** The lit step; `done` once the run is done. */
  phase: string;
  /** 0-based lit index; `ids.length` when the phase is `done` (the run is past the rail's end). */
  index: number;
  /** Each step's state, in `ids` order. A finished run lights only the steps it entered (R2: never every step). */
  states: StepState[];
};

/** The lit step of `phase` on `ids`: the phase itself when it is a step, `done` for the finished run, else the last step the
 * caller saw (a `blocked` or `validate` reply never leaves the rail with nothing lit), else the first. `entered`: the steps the run
 * was actually in (the one record the band and the panel share, enteredOf); a finished run reads those done and the rest skipped. */
export function railOf(ids: readonly string[], phase: string, last?: string | null, entered?: readonly string[]): Rail {
  const steps = [...ids];
  const seen = new Set(entered ?? []);
  if (phase === 'done') return { ids: steps, phase: 'done', index: steps.length, states: steps.map((p) => (seen.has(p) ? 'done' : 'skipped')) };
  const lit = steps.includes(phase) ? phase : last && steps.includes(last) ? last : steps[0] ?? phase;
  const index = Math.max(0, steps.indexOf(lit));
  // With no record, the position decides (every step before the lit one is done); with one, a step behind the lit one that the run never entered is skipped.
  const states = steps.map((p, i): StepState => (i === index ? 'current' : i > index ? 'pending' : !entered || seen.has(p) ? 'done' : 'skipped'));
  return { ids: steps, phase: lit, index, states };
}

/** `2/4`: the lit step's number over the rail length; once the run is done, the steps it entered over the rail length (`done 1/6`, never `6/6` after research alone). */
export const railNo = (r: Rail): string =>
  r.phase === 'done' ? `${r.states.filter((s) => s === 'done').length}/${r.ids.length}` : `${Math.min(r.index + 1, r.ids.length)}/${r.ids.length}`;

/** H3 (round 9): the one short form of each contract step, for a rail that does not fit with whole words: a word's own head, never a code to decode (`thy`, `tst`). */
export const RAIL_SHORT: Readonly<Record<string, string>> = { research: 'res', theory: 'theo', test: 'test', validate: 'val', implement: 'impl', verify: 'ver' };
const shortOf = (id: string): string => RAIL_SHORT[id] ?? id.slice(0, 3);
/** Cells a rail of `labels` takes on one row: each item is its glyph, a space and the label, items two cells apart. */
export const railWidth = (labels: readonly string[], gap = 2): number => labels.reduce((n, l, i) => n + (i ? gap : 0) + 2 + [...l].length, 0);
export const railFits = (labels: readonly string[], width: number, gap = 2): boolean => railWidth(labels, gap) <= width;
/** The gap between rail items: two cells where the row holds them, else one. */
export const railGap = (labels: readonly string[], width: number): number => (railFits(labels, width) ? 2 : 1);
/** The rail's labels for one row of `width` cells: the whole words where they fit, else the step at `keep` (the lit or the stopped one) whole and the rest in the short forms, else every
 * step short. The rail never wraps (a lone `verify` on a second row). */
export const railLabels = (ids: readonly string[], width: number, keep = -1): string[] => {
  if (railFits(ids, width)) return [...ids];
  const kept = ids.map((id, i) => (i === keep ? id : shortOf(id)));
  if (keep >= 0 && railFits(kept, width, 1)) return kept;
  const short = ids.map(shortOf);
  if (railFits(short, width, 1)) return short;
  // H7 (round 9): too narrow for every label: the lit (or stopped) step keeps its word, the others are their marks alone (`△ research ○ ○ ○ ○ ○`), never a label cut at the edge
  return ids.map((id, i) => (i === keep ? (railFits(ids.map((x, j) => (j === i ? x : '')), width, 1) ? id : shortOf(id)) : ''));
};
