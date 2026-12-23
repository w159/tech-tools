// columns-frame.ts: D2 (round 6), the expanded health under the band row. It replaces the narrow idle strip and the health card's packed sections with one
// calm layout every surface shares (the desktop draws the same columns as an Svg, view/band/desk-band.ts):
//    ───────────────────────────────────────────────────────────────────────────────────────────────
//    phase              │  gates              │  events                 │  hooks p50          │  context
//    done               │  ✗ 1 denied         │  6/min  ▁▂▅█▃▁▁▁        │  10 ms              │  6%
//    research · 0:04    │  Header contract    │  peak 6/min · last 2m   │  p95 33 ms          │  62k of 1M
// A thin rule, then columns of label (dim), value (bold, coloured only for a state: ok, warn, fail, working) and detail (dim). Four columns under
// COLS_FIVE cells, five from it; a `│` divider with two spaces each side. F1 (round 7): each column is as wide as its content, and where one row would cut a
// value the columns go two rows of two (columnsLayout); nothing is cut. Nothing in it is pressable: the band row above holds the controls. Pure.
import { ARMED_ASCII, ARMED_GLYPH, elapsedClock, ELL, stateGlyph, type Run, type Ui } from '../../design/atlas-ui';
import { gatesFact, tokenText, type Health } from '../../data/idle-health';
import { eventSeries, HOOK_WINDOW, hookCallsText, hookStatText, metricsOf, peakText, quietText, seriesSpark, SPARK_CELLS, SPARK_WINDOW } from '../../data/metrics';
import { WIRED_HOOKS } from '../../host/hook-log';
import { fitText, textWidth } from '../../design/theme';
import { BAND_VIEW_KEY, bandLook, CHECKING_GLYPH, ctxLevel, latencyLevel, runMark, runOutcome } from '../band/band-frame';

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

/** One column: its label, its value runs and its detail. H8 (round 9): the card says what the band row does not (the window, the peak, the p95, the steps); `short` is the detail's narrower
 * form, taken where the whole one does not fit the column (never a word cut). `view`: the pane view a press on the column's label opens (H4: the label is a chip). */
export type Column = { key: string; label: string; value: { t: string; tone: 'text' | 'ok' | 'warn' | 'bad' | 'work' | 'dim' }[]; detail: string; short?: string; view?: 'route' | 'gates' | 'core'; /** J1 (round 10): a detail whose last phrase is the point (the gates' outcome): a narrow column drops its leading phrases. */ keepEnd?: true; /** J5 (round 10): the value's narrower form, taken where the columns would otherwise drop a cell (`✗ 1 denied` for `✗ Header contract`). */ shortValue?: string };

export { gatesClean } from '../band/band-frame';

/** The columns' content, surface-free: the terminal paints them as runs (healthColumns), the desktop as an Svg. `cols`: the cells the row has (four columns under COLS_FIVE). */
const o_ascii = (ui: { ascii: boolean }): boolean => ui.ascii;

export function columnsOf(h: Health, run: ColumnsRun, o: { cols: number; clockMs: number; ascii?: boolean; /** H1 (round 9): the events spark's cells, at most SPARK_CELLS (the newest cells of the one series). */ sparkN?: number }): Column[] {
  const m = metricsOf(h);
  const ui = { ascii: !!o.ascii }; // the state marks come from the one glyph map, so the ASCII form swaps them
  // ---- phase (H8, round 9: the band row says the outcome word; the card says the run's clock and how far it got) ----
  const clock = run.secs !== undefined ? elapsedClock(run.secs) : undefined;
  const steps = run.of ? (run.entered !== undefined ? `${run.entered} of ${run.of} steps` : run.n ? `step ${run.n} of ${run.of}` : '') : '';
  const phase: Column = run.kind === 'done'
    ? ((x) => (h.checking ? { key: 'phase', label: 'run', value: [{ t: clock ? `ran ${clock}` : 'ended', tone: 'text' }], detail: 'verdict not read yet', short: 'checking', view: 'route' } : { key: 'phase', label: 'run', value: [{ t: clock ? `ran ${clock}` : 'ended', tone: 'text' }], detail: [x.coverage && x.word === 'stopped' ? `ended ${x.coverage}` : '', steps].filter(Boolean).join(' · ') || x.word, short: steps || x.word, view: 'route' }))(runOutcome(h, { ...(run.entered !== undefined ? { entered: run.entered } : {}), ...(run.of !== undefined ? { of: run.of } : {}), ...(run.ended ? { ended: run.ended } : {}) }, ui)) as Column
    : run.kind === 'working'
      ? { key: 'phase', label: 'run', value: [{ t: clock ? `${clock} so far` : 'started', tone: 'work' }], detail: steps || 'no plan yet', view: 'route' }
      : run.kind === 'blocked'
        ? { key: 'phase', label: 'run', value: [{ t: clock ? `held at ${clock}` : 'held', tone: 'bad' }], detail: run.word ?? 'stop refused', view: 'route' }
        : { key: 'phase', label: 'run', value: [{ t: m.run ? `${runMark(h, m.run, true, ui).glyph} ${m.run.text}` : 'no run yet', tone: 'text' }], detail: m.run ? (m.run.prev ? 'last run, earlier session' : 'last run') : 'waiting for a prompt', short: m.run ? 'last run' : 'waiting', view: 'route' };
  // ---- gates (J1, round 10: THE gates fact, data/idle-health gatesFact: the value says the gates (or the failing one), the detail the checks and the outcome, so the two lines read
  // `4 gates · 12 checks · armed` as the pane's GATES head does; an armed gate wears the neutral armed mark, never the green ✓ of a check that passed) ----
  const fact = gatesFact(h, run.kind);
  const failing = h.gates.checks.find((c) => !c.ok && !c.pending && !c.unread);
  const factDetail = [fact.nChecks > 0 ? fact.checks : '', fact.outcome].filter(Boolean).join(' · ');
  const gates: Column = fact.state === 'checking'
    ? { key: 'gates', label: 'gates', value: [{ t: `${o_ascii(ui) ? '.' : CHECKING_GLYPH} checking`, tone: 'text' }], detail: fact.gates, view: 'gates' }
    : fact.state === 'denied'
    ? { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('failed', ui)} ${failing?.title ?? failing?.id ?? fact.outcome}`, tone: 'text' }], detail: factDetail, short: fact.outcome, view: 'gates', keepEnd: true, shortValue: `${stateGlyph('failed', ui)} ${fact.outcome}` }
    : failing
      ? { key: 'gates', label: 'gates', value: [{ t: failing.title ?? failing.id, tone: 'warn' }], detail: failing.note ?? 'denied', short: 'denied', view: 'gates' }
      : fact.state === 'unread'
        ? { key: 'gates', label: 'gates', value: [{ t: h.gates.checks.find((c) => c.unread)?.title ?? 'gate list', tone: 'warn' }], detail: 'source not read', view: 'gates' } // F4 (round 7): the worst row
      : fact.state === 'armed'
        ? { key: 'gates', label: 'gates', value: [{ t: `${o_ascii(ui) ? ARMED_ASCII : ARMED_GLYPH} ${fact.gates}`, tone: 'dim' }], detail: factDetail, short: fact.outcome, view: 'gates', keepEnd: true }
        : { key: 'gates', label: 'gates', value: [{ t: `${stateGlyph('done', ui)} ${fact.gates}`, tone: 'ok' }], detail: factDetail, short: fact.outcome, view: 'gates', keepEnd: true };
  // ---- events (H1, round 9: the one series; the band says the rate, the card the window and the peak) ----
  const s = eventSeries(h, o.clockMs);
  const n = Math.max(1, Math.min(SPARK_CELLS, o.sparkN ?? SPARK_CELLS));
  const tools: Column = !h.pulse
    ? { key: 'events', label: 'events', value: [{ t: 'none yet', tone: 'text' }], detail: 'no event record', view: 'route' }
    : s.quiet
      ? { key: 'events', label: 'events', value: [{ t: quietText(s), tone: 'dim' }], detail: s.lastAgeSecs !== undefined ? quietText(s, true).replace(/^quiet · /, '') : SPARK_WINDOW, view: 'route' }
      : { key: 'events', label: 'events', value: [{ t: seriesSpark(s, n, { ascii: !!o.ascii, trim: true }).text, tone: 'work' }], detail: `${SPARK_WINDOW} · ${peakText(s)}`, short: SPARK_WINDOW, view: 'route' };
  // ---- hooks (J1, round 10: THE hook figure, data/metrics hookFigureOf: the statistic the band and the pane name, the calls they count, the one window) ----
  const hf = m.hooks;
  const latTone = (ms: number): Column['value'][number]['tone'] => { const lv = latencyLevel(ms); return lv === 'ok' ? 'text' : lv; };
  const hooks: Column = hf.stat && hf.ms !== undefined
    ? { key: 'hooks', label: 'hooks', value: [{ t: hookStatText(hf), tone: latTone(hf.ms) }], detail: `${hookCallsText(hf)} · ${HOOK_WINDOW}`, short: hookCallsText(hf), view: 'route' }
    : hf.calls > 0
      ? { key: 'hooks', label: 'hooks', value: [{ t: hookCallsText(hf), tone: 'text' }], detail: `${WIRED_HOOKS.length} armed · ${HOOK_WINDOW}`, short: `${WIRED_HOOKS.length} armed`, view: 'route' }
      : { key: 'hooks', label: 'hooks', value: [{ t: `${WIRED_HOOKS.length} armed`, tone: 'text' }], detail: 'no call yet', view: 'route' }; // F5 (round 7): words before the first datum, never a bare dash
  // ---- context (G4, round 8: a column only once the context has a reading) ----
  const window = h.pulse?.window ?? h.window;
  const ctxTone = (pct: number): Column['value'][number]['tone'] => { const lv = ctxLevel(pct); return lv === 'ok' ? 'text' : lv; };
  const ctx: Column | undefined = m.ctx && m.ctx.pct > 0
    ? { key: 'context', label: 'context', value: [{ t: `${m.ctx.pct}%`, tone: m.ctx.prev ? 'text' : ctxTone(m.ctx.pct) }], detail: [h.tokens !== undefined ? `${tokenText(h.tokens)}${window !== undefined ? ` of ${tokenText(window)}` : ''}` : undefined, m.ctx.prev ? 'prev session' : undefined].filter(Boolean).join(' · ') || 'measured', view: 'core' }
    : undefined;
  return o.cols >= COLS_FIVE && ctx ? [phase, gates, tools, hooks, ctx] : [phase, gates, tools, hooks];
}

/** H4 (round 9): a column's label as drawn: THE chip's words with its navigate mark (`gates ›`): the label opens the pane on the column's view. */
export const labelText = (c: Pick<Column, 'label' | 'view'>, ascii = false): string => (c.view ? `${c.label} ${ascii ? '>' : '›'}` : c.label);
/** The narrowest a column can be: its label chip, its value, its short detail. */
const naturalOf = (c: Column, ascii = false): number => Math.max(textWidth(labelText(c, ascii)) + 2, c.value.reduce((w, v) => w + textWidth(v.t), 0), textWidth(c.short ?? c.detail));

/** G6 (round 8): the columns on the band row's own grid: column i starts where band cell i starts (two cells after its `│`) and its divider sits on that `│`; columns past the band's cells
 * share the last cell's room, each at its own width. null when a column's content does not fit its cell (the caller then takes columnsLayout). */
export function gridLayout(list: readonly Column[], cols: number, grid: { seps: readonly number[] }): { starts: number[]; widths: number[]; divs: number[] } | null {
  const natural = list.map((c) => naturalOf(c));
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
  const natural = list.map((c) => naturalOf(c));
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

/** The terminal's expanded health: the rule, then the label, value and detail rows of the columns, each row exactly `cols` cells on the band's fill. G6 (round 8), H7 (round 9): on the band's own
 * grid at every width: where the columns do not all fit the band's cells, the events spark takes the newest cells its cell holds, then columns are dropped from the end (context, hooks), and
 * only where two still do not fit do they go two rows of two (columnsLayout). H4 (round 9): each label is THE chip (`gates ›`) and opens the pane on its view. `rows`: the rows the slot has. */
export function healthColumns(h: Health, run: ColumnsRun, o: { cols: number; ui: Ui; clockMs: number; rows?: number }): Run[][] {
  const cols = Math.max(8, o.cols);
  const k = bandLook(o.ui);
  const ascii = o.ui.ascii;
  const on = (t: string, fg: string, x: Partial<Run> = {}): Run => ({ t, tone: 'text', fg, bgHex: k.fill, ...x });
  const dim = (t: string): Run => on(t, k.dim, { tone: 'sub' });
  const ink = { text: { fg: k.text, tone: 'text' as const }, ok: { fg: k.ok, tone: 'ok' as const }, warn: { fg: k.warn, tone: 'warn' as const }, bad: { fg: k.bad, tone: 'bad' as const }, work: { fg: k.work, tone: 'accent' as const }, dim: { fg: k.dim, tone: 'sub' as const } };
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
  const value = (c: Column): Run[] => c.value.map((v) => on(v.t, ink[v.tone].fg, { tone: ink[v.tone].tone, bold: v.tone !== 'work' && v.tone !== 'dim' }));
  // H4 (round 9): the label is the chip recipe (the raised tile, the accent words, `›` navigates), so a cell that opens a view looks like the band's own chips
  // J3 (round 10): the label is quieter than the value under it: the raised tile still says it is pressable, its words the label grey, not bold; the value is the bold bright text
  const label = (c: Column): Run[] => (c.view ? [on(` ${labelText(c, ascii)} `, k.labelFg, { tone: 'sub', bgHex: k.chipBg, press: `${BAND_VIEW_KEY}${c.view}`, hover: true })] : [dim(c.label)]);
  // H7 (round 9): a detail that does not fit its column is cut at a word with `…` (never mid-word), or its short form where no word fits
  const phraseFit = (t: string, cw: number): string | undefined => {
    const parts = t.split(' · '); // whole phrases go first (`ended at research · 1 of 6 steps` keeps `ended at research`)
    for (let k = parts.length - 1; k >= 1; k--) { const x = parts.slice(0, k).join(' · '); if (textWidth(x) <= cw) return x; }
    return undefined;
  };
  const wordFit = (t: string, cw: number): string | undefined => {
    if (textWidth(t) <= cw) return t;
    const words = t.split(' ');
    for (let k = words.length - 1; k >= 2; k--) { const x = `${words.slice(0, k).join(' ')}${ascii ? '...' : ELL}`; if (textWidth(x) <= cw) return x; }
    return undefined;
  };
  const endFit = (t: string, cw: number): string | undefined => { const parts = t.split(' · '); for (let k = 1; k < parts.length; k++) { const x = parts.slice(k).join(' · '); if (textWidth(x) <= cw) return x; } return undefined; };
  const detail = (c: Column, cw: number): Run[] => [dim(textWidth(c.detail) <= cw ? c.detail : (c.keepEnd ? endFit(c.detail, cw) : phraseFit(c.detail, cw)) ?? (c.short && textWidth(c.short) <= cw ? c.short : wordFit(c.detail, cw) ?? c.short ?? c.detail))];
  // the rule runs to the band's right edge (the chip's last cell)
  const rule: Run[] = [on(' ', k.text), on((ascii ? '-' : '─').repeat(Math.max(0, cols - 1)), k.rule, { tone: 'dim' })];
  const grid = run.grid && (run.grid.width === undefined || run.grid.width === cols) ? run.grid : undefined;
  let g = grid ? gridLayout(list, cols, grid) : null;
  if (grid && !g) {
    // H7 (round 9): keep the band's grid: the spark gives up its oldest cells, then the columns past the band's cells go, last first; never below the first two
    const seps = grid.seps.filter((x) => x > 2 && x < cols - 2);
    const ei = list.findIndex((c) => c.key === 'events');
    const evEnd = ei >= 0 && ei < seps.length ? seps[ei]! : cols;
    const evStart = ei > 0 && ei - 1 < seps.length ? seps[ei - 1]! + 2 : 1;
    const sparkN = Math.max(4, Math.min(SPARK_CELLS, evEnd - evStart - 1));
    let trial = columnsOf(h, run, { cols, clockMs: o.clockMs, ascii, sparkN });
    g = gridLayout(trial, cols, grid);
    // J5 (round 10): every cell stays: where the band's grid cannot hold them all, the columns go two rows of two (columnsLayout) before any is dropped; only a slot too short for that drops
    const two = !g ? columnsLayout(trial, cols, { divW: textWidth(div), ...(o.rows !== undefined ? { rows: o.rows } : {}) }) : null;
    // J5: else one row of every cell, each value in its narrower form where it has one
    // the value then carries the outcome (`✗ 1 denied`), so the detail keeps the fact's leading phrase (`12 checks`), never the outcome twice
    const narrowed = trial.map((c): Column => { if (!c.shortValue) return c; const { keepEnd: _k, ...rest } = c; return { ...rest, value: [{ t: c.shortValue, tone: c.value[0]?.tone ?? 'text' }], detail: c.detail.split(' · ')[0] ?? c.detail }; });
    const one = !g && !(two && !two.cut && two.perRow < trial.length) ? columnsLayout(narrowed, cols, { divW: textWidth(div), rows: COLUMNS_ROWS }) : null;
    if (two && !two.cut && two.perRow < trial.length) list = trial;
    else if (one && !one.cut && one.perRow === narrowed.length) list = narrowed;
    else {
      while (!g && trial.length > 2) { trial = trial.slice(0, -1); g = gridLayout(trial, cols, grid); }
      if (g) list = trial;
    }
  }
  if (g) {
    const line = (pick: (c: Column, cw: number) => Run[]): Run[] => {
      const out: Run[] = [on(' ', k.text)];
      list.forEach((c, i) => {
        const cw = g.widths[i]! - (i < list.length - 1 ? 1 : 0);
        if (i > 0) out.push(on(bar, k.rule, { tone: 'dim' }), on(' ', k.text));
        out.push(...cell(pick(c, cw), cw), ...(i < list.length - 1 ? [on(' ', k.text)] : []));
      });
      return out;
    };
    // the label chip sits one cell left of its column (its own padding), on the cell after the `│`
    const labels: Run[] = [];
    let x = 0;
    list.forEach((c, i) => {
      const at = Math.max(0, g.starts[i]! - 1);
      if (at > x) labels.push(on(i > 0 && at - x >= 1 ? `${' '.repeat(at - x - 1)}${bar}` : ' '.repeat(at - x), k.rule, { tone: 'dim' })); // the `│` on the band's own separator, the chip right after it
      const lr = label(c);
      labels.push(...lr);
      x = Math.max(x, at) + lr.reduce((n, r) => n + textWidth(r.t), 0);
    });
    if (x < cols) labels.push(on(' '.repeat(cols - x), k.text));
    return [rule, labels, line((c) => value(c)), line((c, cw) => detail(c, cw))];
  }
  const lay = columnsLayout(list, cols, { divW: textWidth(div), ...(o.rows !== undefined ? { rows: o.rows } : {}) });
  const line = (group: Column[], pick: (c: Column, cw: number) => Run[]): Run[] => {
    const body = group.flatMap((c, i) => [...(i ? [on(div, k.rule, { tone: 'dim' })] : []), ...cell(pick(c, lay.widths[i]!), lay.widths[i]!)]);
    const used = 1 + body.reduce((s, x) => s + textWidth(x.t), 0);
    return [on(' ', k.text), ...body, on(' '.repeat(Math.max(0, cols - used)), k.text)];
  };
  const out: Run[][] = [rule];
  for (let i = 0; i < list.length; i += lay.perRow) {
    const group = list.slice(i, i + lay.perRow);
    if (i > 0) out.push([on(' '.repeat(cols), k.text)]); // G6 (round 8): a gutter row, so a detail line never reads as the next column's label
    out.push(line(group, (c) => label(c)), line(group, value), line(group, (c, cw) => detail(c, cw)));
  }
  return out;
}
