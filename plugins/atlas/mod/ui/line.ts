// Colour and line primitives of the Atlas panels. A line is a list of runs; a run names a tone, not a colour, so one
// layout paints on any theme. Hosts give a Palette (Pi from its live theme) or take MOCHA / LATTE. Pure.
import { textWidth } from '../design/theme';
import { COLUMNS, M, SPIN } from './marks';

export type Hex = string;
export interface Palette {
  dark: boolean;
  text: Hex; sub: Hex; faint: Hex;
  /** Hairlines: the empty part of a bar, the join between two phases. */
  line: Hex;
  accent: Hex; accent2: Hex;
  ok: Hex; warn: Hex; bad: Hex; info: Hex;
  /** Fill of a clickable chip, at rest and under the pointer, and the ink on the ATLAS mark. */
  chip: Hex; hover: Hex; ink: Hex;
}
export const MOCHA: Palette = { dark: true, text: '#d7d9e4', sub: '#9399b2', faint: '#747995', line: '#45495e', accent: '#af87ff', accent2: '#5fafff', ok: '#87d787', warn: '#e5b567', bad: '#ff6b6b', info: '#5fafd7', chip: '#2d2942', hover: '#46406a', ink: '#17131f' };
export const LATTE: Palette = { dark: false, text: '#33364a', sub: '#5f6379', faint: '#7f849c', line: '#c3c7d6', accent: '#7c3aed', accent2: '#0b7fc0', ok: '#2f8f2f', warn: '#a86400', bad: '#c9184a', info: '#0a7ea4', chip: '#e9e1fb', hover: '#d5c6f7', ink: '#ffffff' };

export type Tone = 'text' | 'sub' | 'faint' | 'line' | 'accent' | 'accent2' | 'ok' | 'warn' | 'bad' | 'info' | 'ink';
export type Fill = 'chip' | 'hover' | 'accent' | 'ok' | 'warn' | 'bad';
export interface Run { t: string; fg?: Tone; hex?: Hex; bg?: Fill; b?: true; u?: true; /** Action a click on these cells asks for. */ act?: string }
export type Line = Run[];

/** What a panel may do on this screen. */
export interface Ui {
  p: Palette;
  /** Colours allowed (off: NO_COLOR, attributes only). */
  color: boolean;
  /** Animation allowed (off: ATLAS_REDUCED_MOTION, NO_COLOR). */
  motion: boolean;
  /** Plain-ASCII marks (ATLAS_ASCII). */
  ascii?: boolean;
  /** The pointer works: clickable words are drawn as chips. Without it nothing pretends to be a button. */
  mouse: boolean;
  /** The action under the pointer. */
  hover?: string | null;
  /** Clock of the animations, ms. */
  tick: number;
}

export const run = (t: string, fg: Tone = 'text', o: Partial<Run> = {}): Run => ({ t, fg, ...o });
export const bold = (t: string, fg: Tone = 'text', o: Partial<Run> = {}): Run => ({ t, fg, b: true, ...o });
export const gap = (n: number): Run => ({ t: ' '.repeat(Math.max(0, n)) });
export const cells = (line: readonly Run[]): number => line.reduce((n, r) => n + textWidth(r.t), 0);

/** `s` cut to `max` cells at a word where one is near, with an ellipsis. */
export function clip(s: string, max: number): string {
  if (max <= 0) return '';
  if (textWidth(s) <= max) return s;
  if (max === 1) return M.ell;
  let out = '';
  let w = 0;
  for (const ch of s) {
    const cw = textWidth(ch);
    if (w + cw > max - 1) break;
    out += ch;
    w += cw;
  }
  const word = out.lastIndexOf(' ');
  return `${(word > out.length * 0.6 ? out.slice(0, word) : out).trimEnd()}${M.ell}`;
}

/** The line at exactly `cols` cells: padded, or cut run by run. */
export function fit(line: readonly Run[], cols: number): Line {
  const out: Line = [];
  let left = Math.max(0, cols);
  for (const r of line) {
    const w = textWidth(r.t);
    if (w <= left) {
      if (r.t) out.push(r);
      left -= w;
      continue;
    }
    if (left > 0) {
      const t = r.t.trim() === '' ? ' '.repeat(left) : clip(r.t, left);
      out.push({ ...r, t });
      left -= textWidth(t);
    }
    break;
  }
  return left > 0 ? [...out, gap(left)] : out;
}

/** `left` and `right` at the two ends of `cols` cells. The right side is whole; the left gives way. */
export function ends(left: readonly Run[], right: readonly Run[], cols: number): Line {
  const w = cells(right);
  if (w === 0) return fit(left, cols);
  if (w + 1 >= cols) return fit(right, cols);
  return [...fit(left, cols - w - 1), gap(1), ...right];
}

/** Two blocks side by side: `a` at `width` cells, `space` cells, then `b` to `cols`. */
export function beside(a: readonly Line[], b: readonly Line[], width: number, space: number, cols: number): Line[] {
  const n = Math.max(a.length, b.length);
  return Array.from({ length: n }, (_, i) => [...fit(a[i] ?? [], width), gap(space), ...fit(b[i] ?? [], cols - width - space)]);
}

/** A clickable word: a filled chip where the pointer works, plain text elsewhere. */
export function chip(label: string, act: string, ui: Ui, on = false): Run {
  if (!ui.mouse) return on ? bold(` ${label} `, 'accent') : run(` ${label} `, 'sub');
  if (on) return { t: ` ${label} `, fg: 'ink', bg: 'accent', b: true, act };
  return { t: ` ${label} `, fg: ui.hover === act ? 'text' : 'accent', bg: ui.hover === act ? 'hover' : 'chip', b: true, act };
}
/** Text that is clickable without a fill (a row, a figure): underlined under the pointer. */
export const link = (line: Line, act: string, ui: Ui): Line => (ui.mouse ? line.map((r) => ({ ...r, act: r.act ?? act, ...(ui.hover === act && r.t.trim() ? { u: true as const } : {}) })) : line);

const rgb = (h: Hex): [number, number, number] => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) || 0) as [number, number, number];
/** The colour `t` of the way from `a` to `b`. */
export function mix(a: Hex, b: Hex, t: number): Hex {
  const k = Math.max(0, Math.min(1, t));
  const [x, y] = [rgb(a), rgb(b)];
  return `#${x.map((v, i) => Math.round(v + (y[i]! - v) * k).toString(16).padStart(2, '0')).join('')}`;
}

export const SPIN_MS = 100;
export const spinner = (ui: Ui): string => (ui.motion ? SPIN[Math.floor(ui.tick / SPIN_MS) % SPIN.length]! : M.now);

/** A thin bar: `share` of `width` cells, the rest a hairline. A share above 0 always shows. */
export function bar(share: number, width: number, tone: Tone): Line {
  const s = Math.max(0, Math.min(1, share));
  const on = s === 0 ? 0 : Math.max(1, Math.round(s * width));
  return [run(M.bar.repeat(on), tone), run(M.line.repeat(Math.max(0, width - on)), 'line')];
}
/** The tone of a share that is bad when high (context, limits). */
export const loadTone = (percent: number): Tone => (percent >= 90 ? 'bad' : percent >= 75 ? 'warn' : 'ok');

/** The last `width` values as one row of columns, scaled between `min` and `max`. */
export const spark = (values: readonly number[], width: number, min = 0, max = Math.max(1, ...values)): string =>
  values.slice(-width).map((v) => COLUMNS[Math.max(0, Math.min(7, Math.round(((v - min) / Math.max(1e-9, max - min)) * 7)))]!).join('');

/** The rule on top of the panel: it is the plan's progress bar, violet to blue, with a light that travels along it while work runs. */
export function rule(cols: number, share: number | undefined, ui: Ui, tone: Tone | undefined, moving: boolean): Line {
  if (!ui.color) return share === undefined ? [run(M.line.repeat(cols), 'line')] : bar(share, cols, 'accent');
  const { p } = ui;
  const on = share === undefined ? 0 : share >= 1 ? cols : Math.max(share > 0 ? 1 : 0, Math.round(share * cols));
  const rest = mix(p.faint, p.dark ? '#000000' : '#ffffff', 0.5);
  // One run per four cells: a smooth fade without a colour change on every cell.
  const step = 4;
  const span = cols + 24;
  const light = moving && ui.motion ? ((ui.tick / 1000) * 34) % span : -99;
  const out: Line = [];
  for (let x = 0; x < cols; ) {
    const w = Math.min(step, x < on ? on - x : cols - x, cols - x);
    const filled = x < on;
    const base = filled ? (tone ? p[tone] : mix(p.accent, p.accent2, cols > 1 ? x / (cols - 1) : 0)) : rest;
    const near = Math.max(0, 1 - Math.abs(x + w / 2 - light) / 12);
    out.push({ t: (filled ? M.bar : M.line).repeat(w), hex: near > 0 ? mix(base, filled ? (p.dark ? '#ffffff' : p.text) : p.accent, near * (filled ? 0.55 : 0.7)) : base });
    x += w;
  }
  return out;
}

/** Wraps `s` to `width` cells, at most `max` lines; the last one is cut. */
export function wrap(s: string, width: number, max: number): string[] {
  const out: string[] = [];
  let line = '';
  for (const word of s.split(' ')) {
    const next = line ? `${line} ${word}` : word;
    if (textWidth(next) <= width) {
      line = next;
      continue;
    }
    if (line) out.push(line);
    line = word;
    if (out.length === max) break;
  }
  if (out.length < max && line) out.push(line);
  const cut = out.slice(0, max).map((l) => clip(l, width));
  const last = cut.at(-1);
  if (last !== undefined && !last.endsWith(M.ell) && out.join(' ').length < s.length) cut[cut.length - 1] = `${textWidth(last) < width ? last : clip(last, width - 1).replace(M.ell, '')}${M.ell}`;
  return cut;
}
