// gantt.ts: one timeline row for one agent. The axis runs t0..nowMs across `width` cells; a bar is drawn to eighth-of-a-cell
// precision (left-aligned eighth blocks for the end, a right half or right eighth for a start inside a cell). Pure, host free.
import { STATE_TOKEN, type Run, type UiState } from './atlas-ui';

export type GanttSpan = { startMs: number; endMs: number | null; state: UiState };

const LEFT_FILL = '▏▎▍▌▋▊▉'; // 1/8 .. 7/8, filled from the left edge
const FULL = '█';
const RIGHT_HALF = '▐';
const RIGHT_EIGHTH = '▕';

const clamp = (n: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, n));

/** One row, exactly `width` cells: blank before the start, a bar to the end (to `nowMs` when endMs is null). */
export const ganttRow = (span: GanttSpan, o: { width: number; t0: number; nowMs: number; ascii?: boolean }): Run[] => {
  const { width, t0, nowMs, ascii } = o;
  if (width <= 0) return [];
  if (span.startMs > nowMs) return [{ t: ' '.repeat(width), tone: 'dim' }];
  const [start, end] = spanEighths(span, width, t0, nowMs);
  return barRuns(barLine(start, end, width, ascii), span.state);
};

/** The span's start and end on the axis, in eighths of a cell. */
const spanEighths = (span: GanttSpan, width: number, t0: number, nowMs: number): [number, number] => {
  const total = Math.max(1, nowMs - t0);
  const max = width * 8;
  const eighths = (ms: number): number => clamp(Math.round(((ms - t0) / total) * max), 0, max);
  let start = eighths(span.startMs);
  const end = eighths(span.endMs ?? nowMs);
  if (start >= max) start = max - 1; // a span that begins at "now" still shows its last eighth
  return [start, Math.max(end, start + 1)]; // a started span is never invisible
};

/** The glyph for one cell: `n` eighths filled between `from` and `to` inside the cell that starts at `lo`. */
const barCell = (n: number, from: number, to: number, lo: number, ascii: boolean | undefined): string => {
  if (n <= 0) return ' ';
  if (ascii) return n >= 4 ? '=' : '-';
  return blockCell(n, from, to, lo);
};
/** A bar that ends at the cell's right edge without starting at its left edge is drawn from the right. */
const rightAnchored = (from: number, to: number, lo: number): boolean => from !== lo && to === lo + 8;
const blockCell = (n: number, from: number, to: number, lo: number): string => {
  if (n === 8) return FULL;
  if (!rightAnchored(from, to, lo)) return LEFT_FILL[n - 1]!; // a bar inside one cell: drawn from the left, the length is what matters
  return n >= 4 ? RIGHT_HALF : RIGHT_EIGHTH;
};

/** The bar start..end (in eighths) laid across `width` cells. */
const barLine = (start: number, end: number, width: number, ascii: boolean | undefined): string => {
  let line = '';
  for (let i = 0; i < width; i++) {
    const lo = i * 8;
    const from = Math.max(start, lo);
    const to = Math.min(end, lo + 8);
    line += barCell(to - from, from, to, lo, ascii);
  }
  return line;
};

/** Split into blank | bar | blank so the bar alone carries the state colour. */
const barRuns = (line: string, state: UiState): Run[] => {
  const first = line.search(/\S/);
  const last = line.length - [...line].reverse().findIndex((ch) => ch !== ' ');
  const runs: Run[] = [];
  if (first > 0) runs.push({ t: line.slice(0, first), tone: 'dim' });
  runs.push({ t: line.slice(first, last), tone: STATE_TOKEN[state] });
  if (last < line.length) runs.push({ t: line.slice(last), tone: 'dim' });
  return runs;
};
