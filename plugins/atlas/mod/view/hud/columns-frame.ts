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
import { bandLook, CHECKING_GLYPH, ctxLevel, deniedOf, latencyLevel, runMark, runOutcome } from '../band/band-frame';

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
  /** G6 (round 8): the band row's grid (band-frame bandGrid): the cells of its `│` separators and of the vitals chip; the columns divide on the same cells. */
  grid?: { seps: readonly number[]; chipX?: number; /** The band row's width the grid was measured at: the columns use it only at that width. */ width?: number };
};

/** One column: its label, its value runs and its detail. */
export type Column = { key: string; label: string; value: { t: string; tone: 'text' | 'ok' | 'warn' | 'bad' | 'work' }[]; detail: string };

export { gatesClean } from '../band/band-frame';

/** The columns' content, surface-free: the terminal paints them as runs (healthColumns), the desktop as an Svg. `cols`: the cells the row has (four columns under COLS_FIVE). */
const o_ascii = (ui: { ascii: boolean }): boolean => ui.ascii;

export function columnsOf(h: Health, run: ColumnsRun, o: { cols: number; clockMs: number; ascii?: boolean; /** G7 (round 8): the events spark's cells (the column's room); default RATE_CELLS. */ sparkN?: number }): Column[] {
  const m = metricsOf(h);
  const ui = { ascii: !!o.ascii }; // the state marks come from the one glyph map, so the ASCII form swaps them
  // ---- phase ----
  const clock = run.secs !== undefined ? elapsedClock(run.secs) : undefined;
  // G1 (round 8): the band's own outcome words (`△ stopped` over `at research · 0:04`, `✓ done` over `6/6 · 0:04`, `◌ checking`), never `done` over an unreached plan
  const phase: Column = run.kind === 'done'
    ? ((o) => ({ key: 'phase', label: 'phase', value: [{ t: `${o.glyph} ${o.word}`, tone: o.tone }], detail: [o.coverage, clock].filter(Boolean).join(' · ') }))(runOutcome(h, { ...(run.entered !== undefined ? { entered: run.entered } : {}), ...(run.of !== undefined ? { of: run.of } : {}), ...(run.ended ? { ended: run.ended } : {}) }, ui)) as Column
    : run.kind === 'working'
      ? { key: 'phase', label: 'phase', value: [{ t: run.word || 'working', tone: 'work' }], detail: [run.n && run.of ? `step ${run.n} of ${run.of}` : undefined, clock].filter(Boolean).join(' · ') }
      : run.kind === 'blocked'
        ? { key: 'phase', label: 'phase', value: [{ t: 'blocked', tone: 'bad' }], detail: [run.word, clock].filter(Boolean).join(' · ') }
        : { key: 'phase', label: 'phase', value: [{ t: 'idle', tone: 'text' }], detail: m.run ? `${m.run.prev ? 'prev' : 'last'} run ${runMark(h, m.run, true, ui).glyph} ${m.run.text}` : h.upSecs !== undefined ? `up ${upText(h.upSecs)}` : 'ready' };
  // ---- gates (G2, round 8: `gates` counts the gate groups, `checks` their lines; a denial is `denied`, in the neutral text here: red is the band chip's and the gate row's) ----
  const denied = deniedOf(h);
  const sum = gatesSummary(h);
  const failing = h.gates.checks.find((c) => !c.ok && !c.pending && !c.unread);
  const armed = sum.fired === 0 || !promptedOf(run.kind === 'blocked' ? 'working' : run.kind, h);
  const nGates = h.gates.checks.length || h.gates.total;
  const nChecks = h.gates.checks.reduce((n, c) => n + (c.lines ?? 0), 0);
  const gatesWord = `${nGates} ${nGates === 1 ? 'gate' : 'gates'}`;
  const checksWord = nChecks > 0 ? `${nChecks} ${nChecks === 1 ? 'check' : 'checks'}` : gatesWord;
  const gates: Column = run.kind === 'done' && h.checking
    ? { key: 'gates', label: 'gates', value: [{ t: `${o_ascii(ui) ? '.' : CHECKING_GLYPH} checking`, tone: 'text' }], detail: gatesWord }
    : denied > 0
    ? { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('failed', ui)} ${denied} denied`, tone: 'text' }], detail: failing?.note ?? failing?.title ?? checksWord }
    : failing
      ? { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('failed', ui)} ${failing.title ?? failing.id}`, tone: 'warn' }], detail: failing.note ?? 'denied' }
      : h.gates.checks.some((c) => c.unread)
        ? { key: 'gates', label: 'gates', value: [{ t: `${h.gates.checks.filter((c) => c.unread).length} not read`, tone: 'warn' }], detail: h.gates.checks.find((c) => c.unread)?.title ?? 'gate list' } // F4 (round 7): the worst row
      : armed
        ? { key: 'gates', label: 'gates', value: [{ t: `${gatesWord} armed`, tone: 'text' }], detail: 'no prompt yet' }
        : { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('done', ui)} ${gatesWord} ok`, tone: 'ok' }], detail: `${checksWord} passed` };
  // ---- events (F2, round 7: the one series, data/metrics eventRate; G4, round 8: a peak only where it is not the figure beside it) ----
  const rate = eventRate(h, o.clockMs, o.sparkN);
  const tools: Column = { key: 'events', label: 'events', value: [{ t: perMinText(rate.perMin), tone: 'text' }, { t: `  ${rateSpark(rate, { ascii: !!o.ascii })}`, tone: 'work' }], detail: rate.peak > rate.perMin ? `peak ${perMinText(rate.peak)} · ${windowText(rate.windowSecs)}` : windowText(rate.windowSecs) };
  // ---- hooks p50 ----
  const lat = m.hook;
  const latTone = (ms: number): Column['value'][number]['tone'] => { const lv = latencyLevel(ms); return lv === 'ok' ? 'text' : lv; };
  const hooks: Column = lat
    ? { key: 'hooks', label: 'hook p50', value: [{ t: msText(lat.p50), tone: latTone(lat.p50) }], detail: lat.n >= P95_MIN_SAMPLES ? `p95 ${msText(lat.p95)}` : `${WIRED_HOOKS.length} hooks armed` }
    : { key: 'hooks', label: 'hook p50', value: [{ t: 'none yet', tone: 'text' }], detail: `${WIRED_HOOKS.length} hooks armed` }; // F5 (round 7): words before the first datum, never a bare dash
  // ---- context (G4, round 8: a column only once the context has a reading) ----
  const window = h.pulse?.window ?? h.window;
  const ctxTone = (pct: number): Column['value'][number]['tone'] => { const lv = ctxLevel(pct); return lv === 'ok' ? 'text' : lv; };
  const ctx: Column | undefined = m.ctx && m.ctx.pct > 0
    ? { key: 'context', label: 'context', value: [{ t: `${m.ctx.pct}%`, tone: m.ctx.prev ? 'text' : ctxTone(m.ctx.pct) }], detail: [h.tokens !== undefined ? `${tokenText(h.tokens)}${window !== undefined ? ` of ${tokenText(window)}` : ''}` : undefined, m.ctx.prev ? 'prev session' : undefined].filter(Boolean).join(' · ') || 'measured' }
    : undefined;
  return o.cols >= COLS_FIVE && ctx ? [phase, gates, tools, hooks, ctx] : [phase, gates, tools, hooks];
}

/** G6 (round 8): the columns on the band row's own grid: column i starts where band cell i starts (two cells after its `│`) and its divider sits on that `│`; columns past the band's cells
 * share the last cell's room, each at its own width. null when a column's content does not fit its cell (the caller then takes columnsLayout). */
export function gridLayout(list: readonly Column[], cols: number, grid: { seps: readonly number[] }): { starts: number[]; widths: number[]; divs: number[] } | null {
  const natural = list.map((c) => Math.max(textWidth(c.label), c.value.reduce((w, v) => w + textWidth(v.t), 0), textWidth(c.detail)));
  const seps = grid.seps.filter((x) => x > 2 && x < cols - 2);
  if (!seps.length || list.length < 2) return null;
  const regions = [1, ...seps.map((x) => x + 2)].map((st, i) => ({ start: st, end: i < seps.length ? seps[i]! : cols })); // a column runs up to its `│` (the cell before it is its trailing space)
  const starts: number[] = [];
  const widths: number[] = [];
  const divs: number[] = [];
  const own = Math.min(list.length, regions.length);
  for (let i = 0; i < own; i++) {
    const reg = regions[i]!;
    const last = i === own - 1;
    const end = last ? cols : reg.end; // the last column also takes the band cells no column fills
    starts.push(reg.start);
    widths.push(end - reg.start);
    if (i > 0) divs.push(reg.start - 2);
  }
  // the columns the band has no cell for: inside the last column's room, each at its own width with a ` │ ` between
  for (let i = own; i < list.length; i++) {
    const prev = starts.length - 1;
    const keep = natural[prev]!;
    if (widths[prev]! - keep - 3 < natural[i]!) return null;
    const at = starts[prev]! + keep + 3;
    divs.push(at - 2);
    starts.push(at);
    widths.push(starts[prev]! + widths[prev]! - at);
    widths[prev] = keep + 1;
  }
  if (natural.some((n, i) => n > widths[i]! - (i < list.length - 1 ? 1 : 0))) return null;
  return { starts, widths, divs };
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
    if (o.rows !== undefined && per < n && 1 + 3 * gridRows + (gridRows - 1) > o.rows) continue; // G6 (round 8): a blank gutter row between two rows of columns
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

/** The terminal's expanded health: the rule, then the label, value and detail rows of the columns, each row exactly `cols` cells on the band's fill. G6 (round 8): on the band's own grid
 * where its cells hold the columns (gridLayout), else as columnsLayout places them, two rows of columns parted by one blank gutter row. `rows`: the rows the slot has for them. */
export function healthColumns(h: Health, run: ColumnsRun, o: { cols: number; ui: Ui; clockMs: number; rows?: number }): Run[][] {
  const cols = Math.max(8, o.cols);
  const k = bandLook(o.ui);
  const ascii = o.ui.ascii;
  const on = (t: string, fg: string, x: Partial<Run> = {}): Run => ({ t, tone: 'text', fg, bgHex: k.fill, ...x });
  const dim = (t: string): Run => on(t, k.dim, { tone: 'sub' });
  const ink = { text: { fg: k.text, tone: 'text' as const }, ok: { fg: k.ok, tone: 'ok' as const }, warn: { fg: k.warn, tone: 'warn' as const }, bad: { fg: k.bad, tone: 'bad' as const }, work: { fg: k.work, tone: 'accent' as const } };
  let list = columnsOf(h, run, { cols, clockMs: o.clockMs, ascii });
  const bar = ascii ? '|' : '│';
  const div = ascii ? DIVIDER.replace('│', '|') : DIVIDER;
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
  const value = (c: Column): Run[] => c.value.map((v) => on(v.t, ink[v.tone].fg, { tone: ink[v.tone].tone, bold: v.tone !== 'work' || c.key === 'phase' }));
  // the rule runs to the band's right edge (the vitals chip's last cell)
  const rule: Run[] = [on(' ', k.text), on((ascii ? '-' : '─').repeat(Math.max(0, cols - 1)), k.rule, { tone: 'dim' })];
  const g = run.grid && (run.grid.width === undefined || run.grid.width === cols) ? gridLayout(list, cols, run.grid) : null;
  if (g) {
    // G7 (round 8): the events spark fills its column, the series reaching back as far as the column has cells
    const ei = list.findIndex((c) => c.key === 'events');
    const sparkN = ei >= 0 ? g.widths[ei]! - (ei < list.length - 1 ? 1 : 0) - textWidth(list[ei]!.value[0]!.t) - 2 : 0;
    if (sparkN > 8) list = columnsOf(h, run, { cols, clockMs: o.clockMs, ascii, sparkN });
    const line = (pick: (c: Column) => Run[]): Run[] => {
      const out: Run[] = [on(' ', k.text)];
      list.forEach((c, i) => {
        if (i > 0) out.push(on(bar, k.rule, { tone: 'dim' }), on(' ', k.text));
        out.push(...cell(pick(c), g.widths[i]! - (i < list.length - 1 ? 1 : 0)), ...(i < list.length - 1 ? [on(' ', k.text)] : []));
      });
      return out;
    };
    return [rule, line((c) => [dim(c.label)]), line(value), line((c) => [dim(c.detail)])];
  }
  const lay = columnsLayout(list, cols, { divW: textWidth(div), ...(o.rows !== undefined ? { rows: o.rows } : {}) });
  const line = (group: Column[], pick: (c: Column) => Run[]): Run[] => {
    const body = group.flatMap((c, i) => [...(i ? [on(div, k.rule, { tone: 'dim' })] : []), ...cell(pick(c), lay.widths[i]!)]);
    const used = 1 + body.reduce((s, x) => s + textWidth(x.t), 0);
    return [on(' ', k.text), ...body, on(' '.repeat(Math.max(0, cols - used)), k.text)];
  };
  const out: Run[][] = [rule];
  for (let i = 0; i < list.length; i += lay.perRow) {
    const group = list.slice(i, i + lay.perRow);
    if (i > 0) out.push([on(' '.repeat(cols), k.text)]); // G6 (round 8): a gutter row, so a detail line never reads as the next column's label
    out.push(line(group, (c) => [dim(c.label)]), line(group, value), line(group, (c) => [dim(c.detail)]));
  }
  return out;
}
