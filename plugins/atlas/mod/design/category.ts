// category.ts: one colour per category of thing, on every surface. A state keeps its STATE_TOKEN colour and an agent keeps its
// role colour; a category (the kind of thing a row or heading is about) reads the same wherever it is drawn.
// Each category owns a dedicated `cat_*` palette token (atlas-ui.ts PALETTES), bright on the Mocha panel (7:1) and 4.5:1 on Latte,
// shared with no state, role or other category.
import type { Run, Token } from './atlas-ui';

export type Category = 'phase' | 'plan' | 'agent' | 'gate' | 'context' | 'calls' | 'time';

export const CATEGORY_TOKEN: Readonly<Record<Category, Token>> = {
  phase: 'cat_phase',
  plan: 'cat_plan',
  agent: 'cat_agent',
  gate: 'cat_gate',
  context: 'cat_context',
  calls: 'cat_calls',
  time: 'cat_time',
};

/** A run in the category's colour; `extra` carries bold, strike and the like, and wins over the defaults. */
export const categoryRun = (c: Category, t: string, extra?: Partial<Run>): Run => ({ t, tone: CATEGORY_TOKEN[c], ...extra });
