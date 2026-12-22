// columns-frame.ts: D2 (round 6), the expanded health under the band row. It replaces the narrow idle strip and the health card's packed sections with one
// calm layout every surface shares (the desktop draws the same columns as an Svg, view/band/desk-band.ts):
//    ───────────────────────────────────────────────────────────────────────────────────────────────
//    phase              │  gates              │  events                 │  hooks p50          │  context
//    done               │  ✗ 1 denied         │  6/min  ▁▂▅█▃▁▁▁        │  10 ms              │  6%
//    research · 0:04    │  Header contract    │  peak 6/min · last 2m   │  p95 33 ms          │  62k of 1M
// A thin rule, then columns of label (dim), value (bold, coloured only for a state: ok, warn, fail, working) and detail (dim). Four columns under
// COLS_FIVE cells, five from it; a `│` divider with two spaces each side. F1 (round 7): each column is as wide as its content, and where one row would cut a
// value the columns go two rows of two (columnsLayout); nothing is cut. Nothing in it is pressable: the band row above holds the controls. Pure.
import { elapsedClock, stateGlyph, type Run, type Ui } from '../../design/atlas-ui';
import { gatesSummary, promptedOf, tokenText, upText, type Health } from '../../data/idle-health';
import { eventRate, metricsOf, msText, P95_MIN_SAMPLES, perMinText, rateSpark, windowText } from '../../data/metrics';
import { WIRED_HOOKS } from '../../host/hook-log';
import { fitText, textWidth } from '../../design/theme';
import { bandLook, ctxLevel, deniedOf, latencyLevel, runVerdict } from '../band/band-frame';

/** Rows the columns take under the band row in one row of columns: the rule, the labels, the values, the details (F1, round 7: two rows of two take 7). */
export const COLUMNS_ROWS = 4;
/** Five columns (context joins) from this many cells; four below. */
export const COLS_FIVE = 130;
/** Cells between two columns: two spaces, the divider, two spaces. */
const DIVIDER = '  │  ';

/** The run the band row reads: its state word, the step it is on (or ended in) and its clock. */
export type ColumnsRun = {
  kind: 'idle' | 'working' | 'done' | 'blocked';
  /** The step word while working (`implement`). */
  word?: string;
  n?: number;
  of?: number;
  /** How many steps the run entered, and the last of them (the step a finished run ended in). */
  entered?: number;
  ended?: string;
  /** The run's clock in seconds (working: so far; done: how long it took). */
  secs?: number;
};

/** One column: its label, its value runs and its detail. */
export type Column = { key: string; label: string; value: { t: string; tone: 'text' | 'ok' | 'warn' | 'bad' | 'work' }[]; detail: string };

export { gatesClean } from '../band/band-frame';

/** The columns' content, surface-free: the terminal paints them as runs (healthColumns), the desktop as an Svg. `cols`: the cells the row has (four columns under COLS_FIVE). */
export function columnsOf(h: Health, run: ColumnsRun, o: { cols: number; clockMs: number; ascii?: boolean }): Column[] {
  const m = metricsOf(h);
  const ui = { ascii: !!o.ascii }; // the state marks come from the one glyph map, so the ASCII form swaps them
  // ---- phase ----
  const clock = run.secs !== undefined ? elapsedClock(run.secs) : undefined;
  const phase: Column = run.kind === 'done'
    ? ((v) => ({ key: 'phase', label: 'phase', value: [{ t: `${v.glyph} done`, tone: v.tone }], detail: [run.ended, clock].filter(Boolean).join(' · ') }))(runVerdict(h, ui)) as Column
    : run.kind === 'working'
      ? { key: 'phase', label: 'phase', value: [{ t: run.word || 'working', tone: 'work' }], detail: [run.n && run.of ? `step ${run.n} of ${run.of}` : undefined, clock].filter(Boolean).join(' · ') }
      : run.kind === 'blocked'
        ? { key: 'phase', label: 'phase', value: [{ t: 'blocked', tone: 'bad' }], detail: [run.word, clock].filter(Boolean).join(' · ') }
        : { key: 'phase', label: 'phase', value: [{ t: 'idle', tone: 'text' }], detail: m.run ? `${m.run.prev ? 'prev' : 'last'} run ${stateGlyph(m.run.ok ? 'done' : 'failed', ui)} ${m.run.text}` : h.upSecs !== undefined ? `up ${upText(h.upSecs)}` : 'ready' };
  // ---- gates ----
  const denied = deniedOf(h);
  const sum = gatesSummary(h);
  const failing = h.gates.checks.find((c) => !c.ok && !c.pending && !c.unread);
  const armed = sum.fired === 0 || !promptedOf(run.kind === 'blocked' ? 'working' : run.kind, h);
  const checks = h.gates.checks.length || h.gates.total;
  const gates: Column = denied > 0
    ? { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('failed', ui)} ${denied} denied`, tone: 'bad' }], detail: failing?.note ?? failing?.title ?? `${checks} ${checks === 1 ? 'check' : 'checks'}` }
    : failing
      ? { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('failed', ui)} ${failing.title ?? failing.id}`, tone: 'warn' }], detail: failing.note ?? 'failing' }
      : h.gates.checks.some((c) => c.unread)
        ? { key: 'gates', label: 'gates', value: [{ t: `${h.gates.checks.filter((c) => c.unread).length} not read`, tone: 'warn' }], detail: h.gates.checks.find((c) => c.unread)?.title ?? 'gate list' } // F4 (round 7): the worst row
      : armed
        ? { key: 'gates', label: 'gates', value: [{ t: `${checks} armed`, tone: 'text' }], detail: 'no prompt yet' }
        : { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('done', ui)} ${checks} ok`, tone: 'ok' }], detail: '0 denied' };
  // ---- events (F2, round 7: the one series, data/metrics eventRate) ----
  const rate = eventRate(h, o.clockMs);
  const tools: Column = { key: 'events', label: 'events', value: [{ t: perMinText(rate.perMin), tone: 'text' }, { t: `  ${rateSpark(rate, { ascii: !!o.ascii })}`, tone: 'work' }], detail: `peak ${perMinText(rate.peak)} · ${windowText(rate.windowSecs)}` };
  // ---- hooks p50 ----
  const lat = m.hook;
  const latTone = (ms: number): Column['value'][number]['tone'] => { const lv = latencyLevel(ms); return lv === 'ok' ? 'text' : lv; };
  const hooks: Column = lat
    ? { key: 'hooks', label: 'hook p50', value: [{ t: msText(lat.p50), tone: latTone(lat.p50) }], detail: lat.n >= P95_MIN_SAMPLES ? `p95 ${msText(lat.p95)}` : `${WIRED_HOOKS.length} hooks armed` }
    : { key: 'hooks', label: 'hook p50', value: [{ t: 'none yet', tone: 'text' }], detail: `${WIRED_HOOKS.length} hooks armed` }; // F5 (round 7): words before the first datum, never a bare dash
  // ---- context ----
  const window = h.pulse?.window ?? h.window;
  const ctxTone = (pct: number): Column['value'][number]['tone'] => { const lv = ctxLevel(pct); return lv === 'ok' ? 'text' : lv; };
  const ctx: Column = m.ctx
    ? { key: 'context', label: 'context', value: [{ t: `${m.ctx.pct}%`, tone: m.ctx.prev ? 'text' : ctxTone(m.ctx.pct) }], detail: [h.tokens !== undefined ? `${tokenText(h.tokens)}${window !== undefined ? ` of ${tokenText(window)}` : ''}` : undefined, m.ctx.prev ? 'prev session' : undefined].filter(Boolean).join(' · ') || 'measured' }
    : { key: 'context', label: 'context', value: [{ t: 'none yet', tone: 'text' }], detail: 'after the first reply' };
  return o.cols >= COLS_FIVE ? [phase, gates, tools, hooks, ctx] : [phase, gates, tools, hooks];
}

/** F1 (round 7): how the columns sit in `cols` cells: as many per row as fit at their content's width (all of them, else two rows of two, else one per row), each column
 * as wide as its widest label, value or detail. The spare cells are shared out; equal columns when every column fits the equal share (round 6's look). Nothing is cut
 * unless even one per row does not fit the band. `rows`: the rows the slot gives the columns (the rule included); a grid that needs more takes the one-row form. */
export function columnsLayout(list: readonly Column[], cols: number, o: { divW: number; rows?: number }): { perRow: number; widths: number[]; cut: boolean } {
  const n = list.length;
  const natural = list.map((c) => Math.max(textWidth(c.label), c.value.reduce((w, v) => w + textWidth(v.t), 0), textWidth(c.detail)));
  const inner = cols - 2; // one cell of margin each side
  for (let per = n; per >= 1; per = per > 2 ? Math.ceil(per / 2) : per - 1) {
    const gridRows = Math.ceil(n / per);
    if (o.rows !== undefined && per < n && 1 + 3 * gridRows > o.rows) continue;
    const need = Array.from({ length: per }, (_, j) => Math.max(...natural.filter((_, i) => i % per === j)));
    const room = inner - (per - 1) * o.divW;
    const used = need.reduce((a, b) => a + b, 0);
    if (used > room) continue;
    const eq = Math.floor(room / per);
    if (need.every((w) => w <= eq)) return { perRow: per, widths: need.map((_, j) => (j === per - 1 ? room - eq * (per - 1) : eq)), cut: false };
    const share = Math.floor((room - used) / per);
    const widths = need.map((w) => w + share);
    widths[per - 1]! += room - used - share * per;
    return { perRow: per, widths, cut: false };
  }
  const room = inner - (n - 1) * o.divW;
  const w = Math.max(4, Math.floor(room / n));
  return { perRow: n, widths: list.map((_, i) => (i === n - 1 ? Math.max(4, room - w * (n - 1)) : w)), cut: true };
}

/** The terminal's expanded health: the rule, then the label, value and detail rows of the columns (F1, round 7: two rows of two where one row would cut a value), each row
 * exactly `cols` cells on the band's fill. `rows`: the rows the slot has for them. */
export function healthColumns(h: Health, run: ColumnsRun, o: { cols: number; ui: Ui; clockMs: number; rows?: number }): Run[][] {
  const cols = Math.max(8, o.cols);
  const k = bandLook(o.ui);
  const ascii = o.ui.ascii;
  const on = (t: string, fg: string, x: Partial<Run> = {}): Run => ({ t, tone: 'text', fg, bgHex: k.fill, ...x });
  const dim = (t: string): Run => on(t, k.dim, { tone: 'sub' });
  const ink = { text: { fg: k.text, tone: 'text' as const }, ok: { fg: k.ok, tone: 'ok' as const }, warn: { fg: k.warn, tone: 'warn' as const }, bad: { fg: k.bad, tone: 'bad' as const }, work: { fg: k.work, tone: 'accent' as const } };
  const list = columnsOf(h, run, { cols, clockMs: o.clockMs, ascii });
  const div = ascii ? DIVIDER.replace('│', '|') : DIVIDER;
  const lay = columnsLayout(list, cols, { divW: textWidth(div), ...(o.rows !== undefined ? { rows: o.rows } : {}) });
  const cell = (runs: Run[], cw: number): Run[] => {
    // fit inside the column: only the last-resort layout (lay.cut) can need the `…`; the rest is padded
    let left = cw;
    const out: Run[] = [];
    for (const x of runs) {
      if (left <= 0) break;
      const t = fitText(x.t, left);
      out.push({ ...x, t });
      left -= textWidth(t);
    }
    return left > 0 ? [...out, on(' '.repeat(left), k.text)] : out;
  };
  const line = (group: Column[], pick: (c: Column) => Run[]): Run[] => {
    const body = group.flatMap((c, i) => [...(i ? [on(div, k.rule, { tone: 'dim' })] : []), ...cell(pick(c), lay.widths[i]!)]);
    const used = 1 + body.reduce((s, x) => s + textWidth(x.t), 0);
    return [on(' ', k.text), ...body, on(' '.repeat(Math.max(0, cols - used)), k.text)];
  };
  const rule: Run[] = [on(' ', k.text), on((ascii ? '-' : '─').repeat(Math.max(0, cols - 2)), k.rule, { tone: 'dim' }), on(' ', k.text)];
  const out: Run[][] = [rule];
  for (let i = 0; i < list.length; i += lay.perRow) {
    const group = list.slice(i, i + lay.perRow);
    out.push(
      line(group, (c) => [dim(c.label)]),
      line(group, (c) => c.value.map((v) => on(v.t, ink[v.tone].fg, { tone: ink[v.tone].tone, bold: v.tone !== 'work' || c.key === 'phase' }))),
      line(group, (c) => [dim(c.detail)]),
    );
  }
  return out;
}
