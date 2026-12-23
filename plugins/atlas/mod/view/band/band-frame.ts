// band-frame.ts: the status ribbon of the redesigned band (SPEC "Band", band.png), as runs. Pure: the model hands it the pill, the state and the health figures.
//
// Row grammar: the `◆ ATLAS` pill, one space, the state slot (head: braille spinner, the phase word, `n/m` and the segmented phase bar; idle `◌ idle up 0:41`, done `✓ done 1/6 ▰▱▱▱▱▱` (the steps it entered); from W >= 121 a detail
// slot after it: the newest tool while working, `ended 12s` once done), then slots joined by a thin ` │ `: the gates pill (16 cells, fixed: `■ 2 denied ›`), the events (`events ▁▂▃▅▇▆▃▂  6/min`, 22 cells: data/metrics eventRate, the one series), the hook
// median (`hook p50 7ms`), the context (`ctx ━━━━━━━ 27%`: a thin bar, `━` filled and faint), then (pane closed) the 10-cell `▸ health` chip, right-anchored. Every figure is fixed width so the dividers never
// move when digits change. Narrowing order: state slot, gates pill, events, health chip, detail slot, hook, context.
// Colour: text on the panel (no band fill), faint rules, green only on the done head and a healthy figure, amber for ctx >= 70 % and hook p50 >= 100 ms, red for the denial mark. Motion (a MotionCtx-free
// render is the resting one): the spinner turns, the events window moves one 15 s bucket at a time, a new denial pulses its pill once.
import { ARMED_ASCII, ARMED_GLYPH, contrast, elapsedClock, PALETTES, STATE_ASCII, STATE_GLYPHS, WARN_ASCII, WARN_HOLLOW, xtermHex, type Run, type Ui } from '../../design/atlas-ui';
import { idleRamp } from './band-motion';
import { agoText, gatesSummary, promptedOf, type Health } from '../../data/idle-health';
import { eventSeries, hookCallsText, metricsOf, msText, perMinText, quietText, seriesSpark, SPARK_CELLS } from '../../data/metrics';
import { WIRED_HOOKS } from '../../host/hook-log';
import { fitText, textWidth } from '../../design/theme';

/** Cells of the state head (`⠋ implement 5/6 ▰▰▰▰▰▱`); the detail slot adds a gap and DETAIL_W after it. */
const HEAD_W = 22;
const DETAIL_W = 10;
/** The head's width below NARROW_BELOW cells of band (the pane open at 110 columns). */
const HEAD_NARROW = 12;
const NARROW_BELOW = 75;
/** The detail rides the state slot from this band width, while the pane is closed (the pane's NOW row says it otherwise). */
export const DETAIL_FROM = 129;
/** The figure slots' widths: the tool rate (label, spark, figure), `hook p50 7ms`, `ctx ━━━━━━━ 27%`. */
export const SPARK_W = SPARK_CELLS;
/** F2 (round 7), G5/G6 (round 8): the events slot, `events  6/min ▁▂▁█▁▁▂▁`: the figure (RATE_W, right-aligned), then the spark, which takes every cell the row has left; its narrower forms
 * drop the label, then the spark, never the figure. */
const RATE_W = 7;
const LABEL_W = 'events '.length;
const SPARK_MIN = 2;
/** The spark's usual form when the row is tight: the newest 4 cells (20 s); it grows to SPARK_W (the 60 s every surface draws) as the row allows. */
const SPARK_STD = 4;
/** F5 (round 7): a slot is one width whether it has data or not; before its first datum it says so in words (`hook  none yet`), never a bare `—`. */
const NONE_YET = 'none yet';
/** J1 (round 10): the hook cell, `hook p95  56 ms`: THE figure (data/metrics hookFigureOf), the statistic named as the card and the pane name it; before this session's first timed call
 * it says the calls (`hook  1 call`), never `none yet` once a hook has run. */
export const HOOK_W = 'hook p95 '.length + '999 ms'.length;
const CTX_BAR_W = 7;
export const CTX_W = 4 + CTX_BAR_W + 1 + 4;
/** The context's narrow form: `ctx  27%`. G4 (round 8): no ctx slot before the context has a reading. */
const CTX_NARROW_W = 'ctx '.length + 5;
/** Kept for the panel's own layout (peak text); the ribbon no longer draws a peak slot. */
export const PEAK_W = 12;
/** The gates pill and the health chip, in cells, padding included. */
export const GATES_CHIP_W = 19;
/** H3 (round 9): one word for the health view: the band's chip (`▾ health` opens the health columns under the band), the pane's `health` tab and its HEALTH section say the same word. */
export const VITALS = 'health';
export const VITALS_CHIP_W = 4 + VITALS.length;
export const HEALTH_CHIP_W = VITALS_CHIP_W;
/** Press keys: the gates pill opens the pane on its gates tab, the health chip toggles the card. A `#n` suffix keeps the pieces of one chip apart; hover scopes read what is before it. */
export const BAND_GATES_KEY = 'band:gates';
export const BAND_HEALTH_KEY = 'band:health';
/** Keys a press may carry: `band:view:<view>` opens the pane on a view, `band:close` closes it (F7, round 7: the band draws no navigation chips; the keys stay routed for other callers). */
export const BAND_VIEW_KEY = 'band:view:';
export const BAND_CLOSE_KEY = 'band:close';
/** A denial reads red for this long after it was raised (and for as long as the run works). */
export const DENY_RED_SECS = 300;
/** A new denial pulses its pill this long. */
export const PULSE_MS = 400;

export type BandFrameIn = {
  cols: number;
  ui: Ui;
  /** The wordmark pill runs (`◆ ATLAS`). */
  cap: Run[];
  kind: 'idle' | 'working' | 'done';
  /** The shared spinner clock in ms: the spinner frame and the rate window read it. */
  clockMs: number;
  /** G7 (round 8): the working spinner glyph of this frame (the shared circle quarters, `|/-\` in ASCII): the band turns the glyph every surface turns. */
  spin: string;
  /** Reduced motion: the spinner holds one glyph and one colour. */
  still: boolean;
  /** The phase word (`test`) and its place `n` of `of`; an empty word reads `working`. `entered`: how many steps the run entered (R2: a done head reads `done entered/of`; absent, `done` alone). */
  phase: { word: string; n: number; of: number; entered?: number; /** D4 (round 6): the last step the run entered: a done head says where it ended (`✓ done 1/6 · research`). */ ended?: string };
  /** Seconds since the last run ended (the done detail `ended 12s`). */
  restSecs?: number;
  /** Ms since the denied count last rose, while a MotionCtx watches it: the pill pulses for PULSE_MS. */
  denyPulseMs?: number;
  health: Health;
};

/** F4 (round 7): the one fail glyph of the gates on every surface (the band chip said `■` beside the columns' and the pane's `✗`). */
const FAIL = STATE_GLYPHS.failed;
/** The mark of a verdict that is not known yet (G1, round 8): the turn ended and the gates have not been read since. */
export const CHECKING_GLYPH = '◌';
/** F4 (round 7), G1 (round 8): THE verdict of a finished run, one glyph and one tone on the band head, the columns, the side panel's PHASE head and the desktop: the done mark green when no gate
 * failed and no call was denied, the gate warning `△` amber when one did, and while the turn's gates are not read yet (`h.checking`) a neutral `◌`, never a ✓ that flips a frame later. */
export function runVerdict(h: Health, ui: Pick<Ui, 'ascii'>): { glyph: string; tone: 'ok' | 'warn' | 'text' } {
  if (h.checking) return { glyph: ui.ascii ? '.' : CHECKING_GLYPH, tone: 'text' };
  return gatesClean(h) ? { glyph: ui.ascii ? STATE_ASCII.done : STATE_GLYPHS.done, tone: 'ok' } : { glyph: ui.ascii ? WARN_ASCII : WARN_HOLLOW, tone: 'warn' };
}

/** G1 (round 8): a finished run's outcome and its coverage as two facts, the one wording every surface prints: `checking` (verdict not read yet), `done · 6/6` (every step ran),
 * `done · research only` / `done · 3 of 6 steps` (a clean run that needed fewer), `stopped at research` (a gate denied before the plan's end). `denied`: the denied calls, said beside it where there is room. */
export function runOutcome(h: Health, run: { entered?: number; of?: number; ended?: string }, ui: Pick<Ui, 'ascii'>): { glyph: string; tone: 'ok' | 'warn' | 'text'; word: string; coverage: string; text: string; denied: number } {
  const v = runVerdict(h, ui);
  const all = run.entered !== undefined && !!run.of && run.entered >= run.of;
  const denied = h.checking ? 0 : deniedOf(h);
  if (h.checking) return { ...v, word: 'checking', coverage: '', text: 'checking', denied };
  const clean = v.tone === 'ok';
  const word = clean || all ? 'done' : 'stopped';
  const coverage = all ? `${run.of}/${run.of}` : !clean ? (run.ended ? `at ${run.ended}` : '') : run.entered === 1 && run.ended ? `${run.ended} only` : run.entered !== undefined && run.of ? `${run.entered} of ${run.of} steps` : '';
  return { ...v, word, coverage, text: coverage ? `${word}${word === 'stopped' ? ' ' : ' · '}${coverage}` : word, denied };
}

/** F4 (round 7): the mark of one run on a list (RUNS, the columns' `last run`): a failed run `✗`; this session's newest run, while the gates say it ended with a denial,
 * the verdict's `△` amber (it read a green tick in RUNS beside `1 denied`); any other run the done mark. */
export function runMark(h: Health, x: { ok: boolean; prev: boolean }, newest: boolean, ui: Pick<Ui, 'ascii'>): { glyph: string; tone: 'ok' | 'warn' | 'bad' | 'text' } {
  if (!x.ok) return { glyph: ui.ascii ? STATE_ASCII.failed : FAIL, tone: 'bad' };
  return newest && !x.prev ? runVerdict(h, ui) : { glyph: ui.ascii ? STATE_ASCII.done : STATE_GLYPHS.done, tone: 'ok' };
}

/** True when no gate failed and no call was denied: the only time a finished run reads green (D4, round 6). An unread gate source is no failure. */
export const gatesClean = (h: Health): boolean => deniedOf(h) === 0 && !h.gates.checks.some((c) => !c.ok && !c.pending && !c.unread);

/** The context figure's colour (Y2d): green below 70 %, amber from 70 %, red from 90 %. */
export const ctxLevel = (pct: number): 'ok' | 'warn' | 'bad' => (pct >= 90 ? 'bad' : pct >= 70 ? 'warn' : 'ok');

/** The latency colour on every surface (Z3): green up to 100 ms, amber above 100, red above 500. */
export const latencyLevel = (ms: number): 'ok' | 'warn' | 'bad' => (ms > 500 ? 'bad' : ms > 100 ? 'warn' : 'ok');

/** The denied-call count the gates pill shows: 0 when none, else 1..99. The one reading the pill and the motion feed share. */
export function deniedOf(h: Health): number {
  // R1 (round 5): the denied calls (vocab.deniedCalls) whenever the band counted them, the figure every tab reads; a failing check that denied nothing (a gate source that could not be read) is no `1 denied`
  const d = h.gates.denied ?? gatesSummary(h).deny;
  return d > 0 ? Math.min(99, d) : 0;
}

export const bandLook = (ui: Ui) => ui.theme === 'latte'
  ? { fill: PALETTES.latte.base, text: PALETTES.latte.text, dim: xtermHex(241), rule: xtermHex(250), chipBg: xtermHex(253), chipFg: PALETTES.latte.accent, litBg: PALETTES.latte.accent, litFg: PALETTES.latte.ink, alertBg: xtermHex(224), alertFg: xtermHex(124), labelFg: xtermHex(239), ok: PALETTES.latte.ok, warn: PALETTES.latte.warn, bad: PALETTES.latte.bad, work: xtermHex(54), ramp: [xtermHex(97), xtermHex(98), xtermHex(54)] as const }
  : { fill: xtermHex(235), text: xtermHex(252), dim: xtermHex(244), rule: xtermHex(238), chipBg: xtermHex(239), chipFg: PALETTES.mocha.accent, litBg: PALETTES.mocha.accent, litFg: PALETTES.mocha.ink, alertBg: xtermHex(52), alertFg: xtermHex(210), labelFg: xtermHex(249), ok: ui.color === '256' ? PALETTES.mocha.ok : xtermHex(78), warn: xtermHex(214), bad: xtermHex(203), work: xtermHex(183), ramp: [xtermHex(97), xtermHex(141), xtermHex(183)] as const };

/** The frame's text pieces: `fg` the colour, `dim`/`text` shorthand; every piece sits on the panel unless it is a chip. */
export function bandFrameRuns(a: BandFrameIn): Run[] {
  const { ui, cols, health: h } = a;
  const k = bandLook(ui);
  const ascii = ui.ascii;
  const capW = a.cap.reduce((n, x) => n + textWidth(x.t), 0);
  // The wordmark pill: at rest its fill breathes (2.4 s, 13 tones in truecolor, 8 in 256 colours, none without colour or with reduced motion).
  const breath = a.kind === 'idle' && !ascii ? idleRamp(a.clockMs, ui, undefined, a.still).hex : undefined;
  const cap: Run[] = ui.color === 'none' || ascii ? a.cap : a.cap.map((x): Run => {
    if (!breath || !x.chip) return x;
    const ink = contrast(xtermHex(234), breath) >= contrast(xtermHex(255), breath) ? xtermHex(234) : xtermHex(255);
    const { bg: _bg, ...rest } = x;
    return { ...rest, bgHex: breath, fg: ink };
  });
  const on = (t: string, fg: string, o: Partial<Run> = {}): Run => ({ t, tone: 'text', fg, bgHex: k.fill, ...o });
  const dim = (t: string): Run => on(t, k.dim, { tone: 'sub' });
  const txt = (t: string, o: Partial<Run> = {}): Run => on(t, k.text, o);
  const pad = (n: number): Run[] => (n > 0 ? [on(' '.repeat(n), k.text)] : []);
  const join = (): Run[] => [on(' ', k.text), on(ascii ? '|' : '│', k.rule, { tone: 'dim' }), on(' ', k.text)];
  const glyph = (full: string, plain: string): string => (ascii ? plain : full);

  // Fixed geometry: every slot has one width per band width, whatever the state or the data, so a separator sits at the same column in idle, working and done; a slot is shed whole, from the end, when it does not fit:
  // state slot (head, and the detail packed after it from DETAIL_FROM when the pane is closed), gates pill, events, hook p50, ctx (once it has data), then the vitals chip right-anchored.
  const detailOn = cols >= DETAIL_FROM && h.panel !== true;
  const stateW = detailOn ? HEAD_W + 1 + DETAIL_W : cols >= NARROW_BELOW ? HEAD_W : HEAD_NARROW;
  // ---- the gates pill ----
  const denied = deniedOf(h);
  const g = gatesSummary(h);
  const chip = (pieces: { t: string; fg: string; bold?: boolean }[], key: string, bg?: string): Run[] => pieces.map((p, i): Run => ({ t: p.t, tone: 'accent', fg: p.fg, bgHex: bg ?? k.fill, bold: p.bold ?? true, press: pieces.length > 1 ? `${key}#${i}` : key, hover: true }));
  const tail = glyph('›', '>');
  // R5 (round 5): below NARROW_BELOW (the pane open at 110) the pill is its own width, not the fixed 15 cells, so the tab chips keep room beside it
  const pillW = cols >= NARROW_BELOW ? GATES_CHIP_W : 0;
  // D3 (round 6), G3 (round 8): the gates pill is THE chip recipe (one cell of padding each side, the raised tile, the accent label, `›` navigates to the gates view); only a state glyph, and a denial, carry their own colour
  // H4 (round 9): the chip is as wide as its words; the slot's spare cells sit outside it, plain, before the next `│`
  const body = (text: string, fg: string, dot: { t: string; fg: string }, o: { bg?: string; tailFg?: string } = {}): Run[] => {
    const runs = chip([{ t: ` ${dot.t} `, fg: dot.fg }, { t: text, fg }, { t: ` ${tail} `, fg: o.tailFg ?? k.chipFg, bold: false }], BAND_GATES_KEY, o.bg ?? k.chipBg);
    const spare = pillW - (3 + cellsOf(text) + 3);
    return spare > 0 ? [...runs, on(' '.repeat(spare), k.text)] : runs;
  };
  let gates: Run[];
  if (a.kind === 'done' && h.checking) gates = body('checking', k.chipFg, { t: glyph(CHECKING_GLYPH, '.'), fg: k.chipFg }); // G1 (round 8): no `gates ok` before the turn's gates are read
  else if (denied > 0) {
    const fresh = a.kind === 'working' || h.denyAgeSecs === undefined || h.denyAgeSecs < DENY_RED_SECS;
    const pulsing = a.denyPulseMs !== undefined && a.denyPulseMs >= 0 && a.denyPulseMs < PULSE_MS && ui.color !== 'none';
    gates = pulsing
      ? body(`${denied} denied`, k.alertFg, { t: glyph(FAIL, 'x'), fg: k.alertFg }, { bg: k.alertBg, tailFg: k.alertFg })
      : fresh
        ? body(`${denied} denied`, k.bad, { t: glyph(FAIL, 'x'), fg: k.bad })
        : body(`${denied} denied`, k.warn, { t: glyph(FAIL, 'x'), fg: k.warn });
  } else if (h.gates.checks.some((c) => c.unread)) {
    // F4 (round 7): a gate source that could not be read is said, amber, as the pane's GATES head says it; never `gates ok` above it
    gates = body(`${h.gates.checks.filter((c) => c.unread).length} not read`, k.warn, { t: glyph('○', 'o'), fg: k.warn });
  } else {
    // H6 (round 9): armed or passing, the chip says the count with the pane's own mark (`✓ 4 gates armed`, `✓ 4 gates ok`), never a hollow `○` that reads as pending
    const nG = h.gates.checks.length || h.gates.total;
    const armed = g.fired === 0 || !promptedOf(a.kind, h);
    // J1 (round 10): armed gates have run no check: the neutral armed mark, dim; the green ✓ only once the checks that ran passed
    // J5 (round 10): below NARROW_BELOW the chip drops the state word its mark already says (`◇ 4 gates`, `✓ 4 gates`) so the events keep their label beside it
    const narrow = cols < NARROW_BELOW;
    const words = `${nG > 0 ? `${nG} ` : ''}${nG === 1 ? 'gate' : 'gates'}${narrow ? '' : armed ? ' armed' : ' ok'}`; // narrow: the mark says armed or ok, the label stays
    gates = body(words, k.chipFg, armed ? { t: glyph(ARMED_GLYPH, ARMED_ASCII), fg: k.dim } : { t: glyph('\u2713', '*'), fg: k.ok });
  }
  const joinW = 3;

  // ---- the state slot: head, then the detail closed up after it (`✓ done · 6/6 · ended 18s`), padded to the slot's one width ----
  const head: Run[] = [];
  const bar = (n: number, of: number, fg: string): Run[] => {
    const cellsN = Math.min(8, Math.max(0, of));
    if (cellsN === 0) return [];
    const lit = Math.min(cellsN, Math.round((Math.min(of, Math.max(0, n)) / of) * cellsN));
    return [txt(' '), on(glyph('▰', '#').repeat(lit), fg), on(glyph('▱', '-').repeat(cellsN - lit), k.rule, { tone: 'dim' })];
  };
  if (a.kind === 'idle') {
    head.push(on(ascii ? '.' : '◌', k.dim, { tone: 'sub' }), dim(' idle'), ...(h.upSecs !== undefined ? [dim(` up ${elapsedClock(h.upSecs)}`)] : []));
  } else if (a.kind === 'done') {
    // G1 (round 8): the outcome and the coverage as two facts (`✓ done · 6/6`, `△ stopped at research`, `◌ checking`), never `done 1/6`; the tail goes whole when the slot is short
    const o = runOutcome(h, { ...(a.phase.entered !== undefined ? { entered: a.phase.entered } : {}), of: a.phase.of, ...(a.phase.ended ? { ended: a.phase.ended } : {}) }, ui);
    const mark = on(o.glyph, o.tone === 'ok' ? k.ok : o.tone === 'warn' ? k.warn : k.text, { tone: o.tone });
    // J5 (round 10): a narrow slot keeps the phase, not the word: `△ research` (the amber △ is the stop, the pane's PHASE head says `stopped at research`)
    if (stateW < HEAD_W && o.word === 'stopped' && a.phase.ended) head.push(mark, txt(` ${a.phase.ended}`));
    else head.push(mark, txt(` ${o.word}`), ...(o.coverage ? [dim(`${o.word === 'stopped' ? ' ' : ' · '}${o.coverage}`)] : []));
  } else {
    // G7 (round 8): the one spinner (the circle quarters every surface turns, on the shared frame), never a second braille set
    const spin = a.spin;
    head.push(on(spin, k.work, { tone: 'accent' }), txt(` ${a.phase.word || 'working'}`, { bold: true }), ...(a.phase.word ? [dim(` ${a.phase.n}/${a.phase.of}`), ...bar(a.phase.n, a.phase.of, k.work)] : []));
  }
  const widthOf = (runs: readonly Run[]): number => runs.reduce((n, x) => n + textWidth(x.t), 0);
  /** The runs that fit `w` cells: a run that does not fit whole is dropped from the end (the bar, then the `3/6`, before the word), the last one left is cut with `…`; padded to `w`. */
  const fitHead = (runs: Run[], w: number): Run[] => {
    const kept = [...runs];
    while (kept.length > 2 && widthOf(kept) > w) kept.pop();
    let left = w;
    const out: Run[] = [];
    for (const x of kept) {
      if (left <= 0) break;
      const t = fitText(x.t, left);
      out.push(t === x.t ? x : { ...x, t });
      left -= textWidth(t);
    }
    return [...out, ...pad(left)];
  };
  const detailText = a.kind === 'working' ? (h.hooks?.runTool ?? '').replace(/^mcp__.*__/, '') : a.kind === 'done' && a.restSecs !== undefined && !h.checking ? `ended ${agoText(a.restSecs)}` : '';
  const detailRoom = stateW - widthOf(head);
  // a tool name may be cut (`· ctx_compos`); `ended 12s` is whole or not at all (G1, round 8: never `ended 1…`)
  const detailRun: Run[] = !detailOn || !detailText ? [] : a.kind === 'working' ? (detailRoom >= 5 ? [dim(fitText(` · ${detailText}`, detailRoom))] : []) : textWidth(` · ${detailText}`) <= detailRoom ? [dim(` · ${detailText}`)] : [];
  const state: Run[] = fitHead([...head, ...detailRun], stateW);
  const lead: Run[] = [...cap, ...pad(1), ...state];
  const used0 = capW + 1 + stateW;
  if (cols < capW + 1 + Math.min(stateW, widthOf(head))) return [...a.cap, ...(cols > capW + 1 ? [...pad(1), ...fitHead(head, cols - capW - 1)] : [])];
  if (cols < used0) return [...a.cap, ...pad(1), ...fitHead(head, cols - capW - 1)];

  const out: Run[] = [...lead];
  let w = used0;
  const gatesW = widthOf(gates);
  // F7 (round 7): the row is the same open or closed: its cells and their order are fixed per width, only the toggle chip is lit while the columns are open.
  if (w + joinW + gatesW <= cols) { out.push(...join(), ...gates); w += joinW + gatesW; }

  // ---- the figures: events, hook p50, ctx (all from data/metrics) ----
  const m = metricsOf(h);
  const healthChip = h.button === true; // D1 (round 6): one expand chip at every width, pane on screen or not
  const limit = cols - (healthChip ? VITALS_CHIP_W + 1 : 0); // H7 (round 9): the chip keeps its own cells at the right edge and one blank before it
  // G5 (round 8): one field order (events, hook p50, ctx) and one drop order, right to left. Each cell has a narrowest form; the cells that fit in those forms (a prefix of the order) are kept,
  // then grown in the same order (the events label, the ctx bar), and every cell left over goes to the events spark (G7: the series fills its slot), so no width leaves a hole between the cells.
  const inkOf = (lv: 'ok' | 'warn' | 'bad'): Partial<Run> => (lv === 'bad' ? { fg: k.bad, tone: 'bad' } : lv === 'warn' ? { fg: k.warn, tone: 'warn' } : { fg: k.ok, tone: 'ok' });
  const ctxOn = !!m.ctx && m.ctx.pct > 0; // G4 (round 8): a meter appears once it has data
  // H1 (round 9): the one series (data/metrics eventSeries): one bucket, one clock, one scale; the band draws its newest SPARK_CELLS cells (the last 60 s), never more, so the card, the pane and
  // HISTORY draw the same bars at the same width. A quiet minute says so in words.
  const rate = eventSeries(h, a.clockMs);
  const rateNat = textWidth(perMinText(rate.perMin));
  /** The figure: right-aligned in RATE_W cells with the cell before the spark (`  6/min `, `99+/min`); `tight`: its own width only, the narrowest form. */
  const rateText = (tight: boolean): string => (tight ? perMinText(rate.perMin) : fitText(perMinText(rate.perMin).padStart(RATE_W - 1).padEnd(RATE_W), RATE_W));
  const hookRuns = (): Run[] => {
    const f = m.hooks;
    if (f.stat && f.ms !== undefined) return [dim(`hook ${f.stat} `), txt(fitText(msText(f.ms).padStart(6), 6), inkOf(latencyLevel(f.ms)))];
    const said = f.calls > 0 ? hookCallsText(f) : `${WIRED_HOOKS.length} armed`;
    return [dim('hook  '), f.calls > 0 ? txt(said) : dim(said), ...pad(HOOK_W - 6 - textWidth(said))];
  };
  const ctxRuns = (full: boolean): Run[] => {
    const c = m.ctx!;
    if (!full) return [dim('ctx '), c.prev ? dim(`${String(c.pct).padStart(4)}%`) : txt(`${String(c.pct).padStart(4)}%`, inkOf(ctxLevel(c.pct)))];
    const lit = Math.min(CTX_BAR_W, Math.round((CTX_BAR_W * c.pct) / 100));
    const ink = c.prev ? { fg: k.dim, tone: 'sub' as const } : inkOf(ctxLevel(c.pct));
    return [dim('ctx '), on((ascii ? '=' : '━').repeat(lit), ink.fg!, { tone: ink.tone }), on((ascii ? '-' : '─').repeat(CTX_BAR_W - lit), k.rule, { tone: 'dim' }), c.prev ? dim(` ${String(c.pct).padStart(3)}%`) : txt(` ${String(c.pct).padStart(3)}%`, inkOf(ctxLevel(c.pct)))];
  };
  const order: ('events' | 'hook' | 'ctx')[] = ['events', 'hook', ...(ctxOn ? (['ctx'] as const) : [])];
  const noRecordW = LABEL_W + 1 + NONE_YET.length;
  // a cell is kept in its usual form (the events figure with a short spark, `hook p50  12 ms`, `ctx  27%`) while every cell before it keeps its own; only a lone events cell narrows further
  const stdW = { events: h.pulse ? RATE_W + SPARK_STD : noRecordW, hook: HOOK_W, ctx: CTX_NARROW_W } as const;
  let room = limit - w;
  const kept: ('events' | 'hook' | 'ctx')[] = [];
  for (const id of order) { if (room < joinW + stdW[id]) break; kept.push(id); room -= joinW + stdW[id]; }
  let sparkN = 0;
  let label = false;
  let ctxFull = false;
  let tight = false;
  if (kept.includes('events') && h.pulse) sparkN = SPARK_STD;
  else if (!kept.length && h.pulse && room >= joinW + rateNat) {
    // the events cell alone, narrowed: the figure and the newest cells that fit, else the bare figure
    kept.push('events');
    room -= joinW;
    if (cols < NARROW_BELOW && room >= LABEL_W + rateNat) { label = true; room -= LABEL_W; } // J5 (round 10): in the narrow band (the pane open at 110) the label goes before the spark: a value shortens, a label stays
    if (room >= RATE_W + SPARK_MIN) { sparkN = Math.min(SPARK_STD, room - RATE_W); room -= RATE_W + sparkN; } else { tight = true; room -= rateNat; }
  }
  // grow, in field order: the events label, the spark up to its one 60 s window (SPARK_W cells), then the ctx bar; the cells left after that are plain spacing before the chip
  if (sparkN && !label && room >= LABEL_W) { label = true; room -= LABEL_W; }
  else if (sparkN && !label && cols < NARROW_BELOW && sparkN + room - LABEL_W >= SPARK_MIN) { sparkN = sparkN + room - LABEL_W; room = 0; label = true; } // J5: in the narrow band the spark gives cells to the label
  else if (sparkN && !label && cols < NARROW_BELOW && sparkN + room + RATE_W - rateNat >= LABEL_W) { room += sparkN + RATE_W - rateNat - LABEL_W; sparkN = 0; tight = true; label = true; } // J5: no room for both: the label and the bare figure
  if (sparkN && room > 0) { const more = Math.min(SPARK_W - sparkN, room); sparkN += more; room -= more; }
  if (kept.includes('ctx') && room >= CTX_W - CTX_NARROW_W) { ctxFull = true; room -= CTX_W - CTX_NARROW_W; }
  const sparkRuns = (): Run[] => {
    if (rate.quiet) return [dim(fitText(quietText(rate).padEnd(sparkN), sparkN))]; // H1: no event in the last minute: words, never a flat spark
    const sp = seriesSpark(rate, sparkN, { ascii, trim: true }); // a young session's spark is its live cells, closed up after the figure
    const runs: Run[] = [];
    [...sp.text].forEach((ch, i) => {
      const v = sp.vals[i]!;
      const fg = v < 0 ? k.text : v === 0 ? k.rule : k.work;
      const prev = runs.at(-1);
      if (prev && prev.fg === fg) prev.t += ch;
      else runs.push(on(ch, fg, { tone: v <= 0 ? 'dim' : 'accent' }));
    });
    return [...runs, ...pad(sparkN - sp.vals.length)];
  };
  for (const id of kept) {
    out.push(...join());
    w += joinW;
    let runs: Run[];
    if (id === 'events') {
      // F5: with no event record at all (no pulse) the slot says so in words, never an invented `0/min` or a bare dash. G6 (round 8): value, then spark, on every surface.
      runs = h.pulse ? [...(label ? [dim('events ')] : []), txt(rateText(tight || (label && !sparkN))), ...(sparkN ? sparkRuns() : [])] : [dim('events '), dim(NONE_YET), txt(' ')];
    } else runs = id === 'hook' ? hookRuns() : ctxRuns(ctxFull);
    out.push(...runs);
    w += widthOf(runs);
  }

  // ---- the vitals chip, right-anchored ----
  if (healthChip && w + VITALS_CHIP_W <= cols) {
    const open = h.open === true;
    // H4 (round 9): open or closed it is THE chip on its raised tile; open, its words are the bright text (the violet fill is the ATLAS pill's alone)
    out.push(...pad(cols - w - VITALS_CHIP_W), ...chip([{ t: ` ${open ? (ascii ? '^' : '▴') : ascii ? 'v' : '▾'} ${VITALS} `, fg: open ? k.text : k.chipFg }], BAND_HEALTH_KEY, k.chipBg));
    return out;
  }
  out.push(...pad(cols - w));
  return out;
}

/** G6 (round 8): the band row's grid: the cell of every slot separator `│` and the vitals chip's first cell, so the columns under the band divide where it does. */
export function bandGrid(runs: readonly Run[]): { seps: number[]; chipX?: number; width: number } {
  const seps: number[] = [];
  let x = 0;
  let chipX: number | undefined;
  for (const r of runs) {
    if ((r.t === '│' || r.t === '|') && r.tone === 'dim') seps.push(x);
    if (r.press === BAND_HEALTH_KEY && chipX === undefined) chipX = x;
    x += textWidth(r.t);
  }
  return { seps, ...(chipX !== undefined ? { chipX } : {}), width: x };
}

const cellsOf = (s: string): number => textWidth(s);
