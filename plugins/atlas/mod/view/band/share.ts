// share.ts: the band above the prompt is shared. The host asks AbovePrompt once per plugin and stacks the rows (AbovePromptList); `maxRows` counts
// all of them together, and a stack taller than the band's window is cut at its end (`n more`), which cuts the plugin drawn under Atlas. These pure
// helpers measure the other plugins' settled rows and shrink Atlas's own row budget, so its optional rows (the idle strip, the health columns, the HUD
// rows) yield first and the other plugin's row shows whole; Atlas always keeps its one band row. Pure: no `$`, no state.

/** The plugin these rows are drawn for (`e.plugin` on its own AbovePrompt). */
export const SELF_PLUGIN = 'atlas';

/** Rows of the band's window a tree is not given: the host's `n more` row when the stack is cut. */
const MORE_ROW = 1;

type Node = { type?: unknown; kind?: unknown; props?: Record<string, unknown>; children?: unknown };

/** A settled tree (the host's) keeps `children` beside `props`; a tree as a hook builds it keeps them in `props`. */
const kids = (n: Node): unknown[] => {
  const c = n.children ?? n.props?.children;
  const flat = (x: unknown): unknown[] => (Array.isArray(x) ? x.flatMap(flat) : x === null || x === undefined || x === false ? [] : [x]);
  return flat(c);
};
const num = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) && v > 0 ? v : 0);
const textOf = (x: unknown): string => (typeof x === 'string' || typeof x === 'number' ? String(x) : typeof x === 'object' && x !== null ? kids(x as Node).map(textOf).join('') : '');

/** Rows a settled tree takes on the terminal, read from its own props: a Text is its lines, a Button one row, a column Box the sum of its children
 * (gaps, padding and border included), a row Box its tallest child, an explicit `height` wins. An `Svg` draws nothing on the terminal. Unknown
 * elements with children are read as a Box; without, as one row. */
export function treeRows(el: unknown): number {
  if (el === null || el === undefined || typeof el !== 'object') return 0;
  const n = el as Node;
  const kind = String(n.type ?? n.kind ?? '');
  const p = n.props ?? {};
  if (p.display === 'none') return 0;
  if (kind === 'Svg' || kind === 'Image') return 0;
  if (kind === 'Text') return Math.max(1, textOf(n).split('\n').length);
  if (kind === 'Button') return 1;
  const children = kids(n).filter((x) => typeof x === 'object');
  if (kind !== 'Box' && children.length === 0) return 1;
  const fixed = num(p.height);
  if (fixed > 0) return Math.round(fixed);
  const pad = num(p.paddingY) * 2 + num(p.padding) * 2 + num(p.paddingTop) + num(p.paddingBottom) + num(p.marginY) * 2 + num(p.margin) * 2 + num(p.marginTop) + num(p.marginBottom);
  const border = typeof p.borderStyle === 'string' && p.borderStyle !== '' ? 2 - (p.borderTop === false ? 1 : 0) - (p.borderBottom === false ? 1 : 0) : 0;
  const heights = children.map(treeRows);
  const column = p.flexDirection === 'column' || p.flexDirection === 'column-reverse';
  const body = column
    ? heights.reduce((s, h) => s + h, 0) + num(p.rowGap ?? p.gap) * Math.max(0, heights.filter((h) => h > 0).length - 1)
    : Math.max(0, ...heights);
  return body + pad + border;
}

/** Rows the other plugins' settled band rows take together (AbovePromptList `rows`, Atlas's own row left out). */
export function othersRows(rows: readonly { plugin: string; tree: unknown }[], self: string = SELF_PLUGIN): number {
  return rows.filter((r) => r.plugin !== self).reduce((s, r) => s + treeRows(r.tree), 0);
}

/** The rows the band's window shows inline: the host caps the slot at half the terminal's rows, the prompt's included (AbovePrompt `maxRows`), and
 * the rows under the band (the prompt box, the mode line and the hint row) come out of that half. Fullscreen hands the slot's own rows in `maxRows`. */
export const INLINE_UNDER_BAND = 5;
export function bandWindow(maxRows: number, viewport: { rows?: number; isFullscreen?: boolean } | undefined): number {
  if (viewport === undefined || viewport.isFullscreen === true || typeof viewport.rows !== 'number' || !Number.isFinite(viewport.rows)) return maxRows;
  return Math.max(1, Math.min(maxRows, Math.floor(viewport.rows / 2) - INLINE_UNDER_BAND));
}

/** Atlas's row budget beside `others` rows of other plugins in a window of `window` rows: what the window leaves once theirs show whole (less the
 * host's `n more` row only when even that does not fit), never less than `keep` (the one band row) and never more than `budget`. No other rows: `budget`. */
export function shareBudget(budget: number, others: number, window: number, keep = 1): number {
  if (others <= 0) return budget;
  const left = window - others;
  return Math.max(Math.min(keep, budget), Math.min(budget, left >= keep ? left : left - MORE_ROW));
}
