// band-frame.ts: the status ribbon of the redesigned band (SPEC "Band", band.png), as runs. Pure: the model hands it the pill, the state and the health figures.
//
// Row grammar: the `◆ ATLAS` pill, one space, the state slot (head: braille spinner, the phase word, `n/m` and the segmented phase bar; idle `◌ idle up 0:41`, done `✓ done 1/6 ▰▱▱▱▱▱` (the steps it entered); from W >= 121 a detail
// slot after it: the newest tool while working, `ended 12s` once done), then slots joined by a thin ` │ `: the gates pill (16 cells, fixed: `■ 2 denied ›`), the events (`events ▁▂▃▅▇▆▃▂  6/min`, 22 cells: data/metrics eventRate, the one series), the hook
// median (`hook p50 7ms`), the context (`ctx ━━━━━━━ 27%`: a thin bar, `━` filled and faint), then (pane closed) the 10-cell `▸ health` chip, right-anchored. Every figure is fixed width so the dividers never
// move when digits change. Narrowing order: state slot, gates pill, events, health chip, detail slot, hook, context.
// Colour: text on the panel (no band fill), faint rules, green only on the done head and a healthy figure, amber for ctx >= 70 % and hook p50 >= 100 ms, red for the denial mark. Motion (a MotionCtx-free
// render is the resting one): the spinner turns, the events window moves one 15 s bucket at a time, a new denial pulses its pill once.
import { contrast, elapsedClock, PALETTES, STATE_ASCII, STATE_GLYPHS, WARN_ASCII, WARN_HOLLOW, xtermHex, type Run, type Ui } from '../../design/atlas-ui';
import { idleRamp } from './band-motion';
import { agoText, gatesSummary, promptedOf, type Health } from '../../data/idle-health';
import { eventRate, metricsOf, msText, perMinText, rateSpark, RATE_CELLS } from '../../data/metrics';
import { fitText, textWidth } from '../../design/theme';

/** Cells of the state head (`⠋ implement 5/6 ▰▰▰▰▰▱`); the detail slot adds a gap and DETAIL_W after it. */
const HEAD_W = 22;
const DETAIL_W = 10;
/** The head's width below NARROW_BELOW cells of band (the pane open at 110 columns). */
const HEAD_NARROW = 11;
const NARROW_BELOW = 75;
/** The detail rides the state slot from this band width, while the pane is closed (the pane's NOW row says it otherwise). */
export const DETAIL_FROM = 129;
/** The figure slots' widths: the tool rate (label, spark, figure), `hook p50 7ms`, `ctx ━━━━━━━ 27%`. */
export const SPARK_W = RATE_CELLS;
/** F2 (round 7): the events slot, `events ▁▂▁█▁▁▂▁  6/min`; its narrow form drops the label, never the figure. */
const RATE_W = 7;
const TOOLS_W = 7 + SPARK_W + 1 + RATE_W;
/** F5 (round 7): a slot is one width whether it has data or not; before its first datum it says so in words (`hook  none yet`, `ctx  none yet`), never a bare `—`. */
const NONE_YET = 'none yet';
export const HOOK_W = 'hook p50 '.length + '999 ms'.length;
const CTX_BAR_W = 7;
export const CTX_W = 4 + CTX_BAR_W + 1 + 4;
/** The context's narrow form: `ctx  27%`, `ctx  none yet`. */
const CTX_NARROW_W = 'ctx  '.length + NONE_YET.length;
/** Kept for the panel's own layout (peak text); the ribbon no longer draws a peak slot. */
export const PEAK_W = 12;
/** The gates pill and the health chip, in cells, padding included. */
export const GATES_CHIP_W = 17;
export const HEALTH_CHIP_W = 10;
/** Press keys: the gates pill opens the pane on its gates tab, the health chip toggles the card. A `#n` suffix keeps the pieces of one chip apart; hover scopes read what is before it. */
export const BAND_GATES_KEY = 'band:gates';
export const BAND_HEALTH_KEY = 'band:health';
/** Keys a press may carry: `band:view:<view>` opens the pane on a view, `band:close` closes it (F7, round 7: the band draws no navigation chips; the keys stay routed for other callers). */
export const BAND_VIEW_KEY = 'band:view:';
export const BAND_CLOSE_KEY = 'band:close';
/** A denial reads red for this long after it was raised (and for as long as the run works). */
export const DENY_RED_SECS = 300;
/** The braille phase spinner of the ribbon, ten frames of SPIN_MS. */
const BRAILLE = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏';
const SPIN_MS = 100;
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
  /** The working spinner glyph for the ASCII form (`|/-\`). */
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
/** F4 (round 7): THE verdict of a finished run, one glyph and one tone on the band head, the columns, the side panel's PHASE head and the desktop: the done mark green when no gate
 * failed and no call was denied, else the gate warning `△` amber (round 6 left it amber in the band and the card, green in the pane). */
export function runVerdict(h: Health, ui: Pick<Ui, 'ascii'>): { glyph: string; tone: 'ok' | 'warn' } {
  return gatesClean(h) ? { glyph: ui.ascii ? STATE_ASCII.done : STATE_GLYPHS.done, tone: 'ok' } : { glyph: ui.ascii ? WARN_ASCII : WARN_HOLLOW, tone: 'warn' };
}

/** F4 (round 7): the mark of one run on a list (RUNS, the columns' `last run`): a failed run `✗`; this session's newest run, while the gates say it ended with a denial,
 * the verdict's `△` amber (it read a green tick in RUNS beside `1 denied`); any other run the done mark. */
export function runMark(h: Health, x: { ok: boolean; prev: boolean }, newest: boolean, ui: Pick<Ui, 'ascii'>): { glyph: string; tone: 'ok' | 'warn' | 'bad' } {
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
  ? { fill: PALETTES.latte.base, text: PALETTES.latte.text, dim: xtermHex(241), rule: xtermHex(250), chipBg: xtermHex(253), chipFg: xtermHex(54), litBg: xtermHex(147), litFg: xtermHex(54), alertBg: xtermHex(224), alertFg: xtermHex(124), ok: PALETTES.latte.ok, warn: PALETTES.latte.warn, bad: PALETTES.latte.bad, work: xtermHex(54), ramp: [xtermHex(97), xtermHex(98), xtermHex(54)] as const }
  : { fill: xtermHex(235), text: xtermHex(252), dim: xtermHex(244), rule: xtermHex(238), chipBg: xtermHex(239), chipFg: xtermHex(183), litBg: xtermHex(60), litFg: xtermHex(255), alertBg: xtermHex(52), alertFg: xtermHex(210), ok: ui.color === '256' ? PALETTES.mocha.ok : xtermHex(78), warn: xtermHex(214), bad: xtermHex(203), work: xtermHex(183), ramp: [xtermHex(97), xtermHex(141), xtermHex(183)] as const };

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
  // state slot (head, and the detail packed after it from DETAIL_FROM when the pane is closed), gates pill, tool rate, hook p50, ctx, then the health chip right-anchored.
  const detailOn = cols >= DETAIL_FROM && h.panel !== true;
  const stateW = detailOn ? HEAD_W + 1 + DETAIL_W : cols >= NARROW_BELOW ? HEAD_W : HEAD_NARROW;
  // ---- the gates pill ----
  const denied = deniedOf(h);
  const g = gatesSummary(h);
  const chip = (pieces: { t: string; fg: string; bold?: boolean }[], key: string, bg?: string): Run[] => pieces.map((p, i): Run => ({ t: p.t, tone: 'accent', fg: p.fg, bgHex: bg ?? k.fill, bold: p.bold ?? true, press: pieces.length > 1 ? `${key}#${i}` : key, hover: true }));
  const tail = glyph('›', '>');
  // R5 (round 5): below NARROW_BELOW (the pane open at 110) the pill is its own width, not the fixed 15 cells, so the tab chips keep room beside it
  const pillW = cols >= NARROW_BELOW ? GATES_CHIP_W : 0;
  // D3 (round 6): the gates pill is a raised chip like every other control (one cell of padding each side, `›` navigates to the gates view)
  const body = (text: string, fg: string, dot: { t: string; fg: string }, o: { bg?: string; tailFg?: string } = {}): Run[] => chip([{ t: ` ${dot.t} `, fg: dot.fg }, { t: text, fg }, { t: ` ${tail} `.padEnd(Math.max(0, pillW - 3 - cellsOf(text))), fg: o.tailFg ?? k.dim, bold: false }], BAND_GATES_KEY, o.bg ?? k.chipBg);
  let gates: Run[];
  if (denied > 0) {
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
  } else if (g.fired === 0 || !promptedOf(a.kind, h)) gates = body('gates armed', k.dim, { t: glyph('○', 'o'), fg: k.dim });
  else gates = body('gates ok', k.ok, { t: glyph('\u2713', '*'), fg: k.ok });
  const joinW = 3;

  // ---- the state slot: head, then the detail closed up after it (`✓ done 6/6 · ended 18s`), padded to the slot's one width ----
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
    const n = a.phase.entered; // R2: the steps the run entered, never every step (`done 1/6` after research alone)
    // D4 (round 6): green only when no gate failed and no call was denied, else the warning tone; the head names the step the run ended in (`✓ done 1/6 · research`), not a bar
    const v = runVerdict(h, ui);
    const mark = on(v.glyph, v.tone === 'ok' ? k.ok : k.warn, { tone: v.tone });
    head.push(mark, txt(' done'), ...(n !== undefined ? [dim(` ${n}/${a.phase.of}`)] : []), ...(a.phase.ended ? [dim(' · '), txt(a.phase.ended)] : []));
  } else {
    const spin = ascii ? a.spin : BRAILLE[a.still ? 0 : Math.floor(a.clockMs / SPIN_MS) % BRAILLE.length]!;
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
  const detailText = a.kind === 'working' ? (h.hooks?.runTool ?? '').replace(/^mcp__.*__/, '') : a.kind === 'done' && a.restSecs !== undefined ? `ended ${agoText(a.restSecs)}` : '';
  const detailRoom = stateW - widthOf(head);
  const detailRun: Run[] = detailOn && detailText && detailRoom >= 5 ? [dim(fitText(` · ${detailText}`, detailRoom))] : [];
  const state: Run[] = fitHead([...head, ...detailRun], stateW);
  const lead: Run[] = [...cap, ...pad(1), ...state];
  const used0 = capW + 1 + stateW;
  if (cols < capW + 1 + Math.min(stateW, widthOf(head))) return [...a.cap, ...(cols > capW + 1 ? [...pad(1), ...fitHead(head, cols - capW - 1)] : [])];
  if (cols < used0) return [...a.cap, ...pad(1), ...fitHead(head, cols - capW - 1)];

  const out: Run[] = [...lead];
  let w = used0;
  const gatesW = widthOf(gates);
  // F7 (round 7): the row is the same open or closed: its cells and their order are fixed per width, only the toggle chip says `▴` (lit) while the columns are open.
  if (w + joinW + gatesW <= cols) { out.push(...join(), ...gates); w += joinW + gatesW; }

  // ---- the figures: events, hook p50, ctx (all from data/metrics) ----
  const m = metricsOf(h);
  const healthChip = h.button === true; // D1 (round 6): one expand chip at every width, pane on screen or not
  const limit = cols - (healthChip ? HEALTH_CHIP_W : 0); // the pane-closed health chip keeps its own cells at the right edge
  const slots: { w: number; runs: () => Run[]; alts?: { w: number; runs: () => Run[] }[] }[] = [];
  // F2 (round 7): the one event series (data/metrics eventRate): 15 s buckets anchored to the clock, the per-minute figure always beside it.
  const rate = eventRate(h, a.clockMs);
  const sparkRuns = (): Run[] => {
    const cells = [...rateSpark(rate, { ascii })];
    const pre = cells.length - rate.live;
    const runs: Run[] = [];
    cells.forEach((ch, i) => {
      const v = i < pre ? -1 : rate.cells[i]!;
      const fg = v <= 0 ? k.rule : k.ramp[Math.min(2, Math.floor((i * 3) / cells.length))]!;
      const prev = runs.at(-1);
      if (prev && prev.fg === fg) prev.t += ch;
      else runs.push(on(ch, fg, { tone: v <= 0 ? 'dim' : 'sub' }));
    });
    return runs;
  };
  const inkOf = (lv: 'ok' | 'warn' | 'bad'): Partial<Run> => (lv === 'bad' ? { fg: k.bad, tone: 'bad' } : lv === 'warn' ? { fg: k.warn, tone: 'warn' } : { fg: k.ok, tone: 'ok' });
  const rateRun = (): Run => txt(perMinText(rate.perMin).padStart(RATE_W - 1).padEnd(RATE_W)); // `  6/min `, `99+/min`: the digits right-aligned, one spare cell for the `+`
  // The events slot gives way in one step before it goes: the label first (`▄▁▁█▁▁▂▁  6/min`); the figure stays while the slot does.
  // F5: with no event record at all (no pulse) the slot says so in words, never an invented `0/min` or a bare dash
  const noRecord = (w: number): Run[] => [dim('events  '), dim(NONE_YET), ...pad(w - 8 - NONE_YET.length)];
  slots.push({ w: TOOLS_W, runs: () => (h.pulse ? [dim('events '), ...sparkRuns(), txt(' '), rateRun()] : noRecord(TOOLS_W)), alts: [{ w: SPARK_W + 1 + RATE_W, runs: () => (h.pulse ? [...sparkRuns(), txt(' '), rateRun()] : noRecord(SPARK_W + 1 + RATE_W)) }] });
  // F6 (round 7): one millisecond format on every surface (data/metrics msText): `11 ms`.
  slots.push({
    w: HOOK_W,
    runs: () => (m.hook ? [dim('hook p50 '), txt(fitText(msText(m.hook.p50).padStart(6), 6), inkOf(latencyLevel(m.hook.p50)))] : [dim('hook  '), dim(NONE_YET), ...pad(HOOK_W - 6 - NONE_YET.length)]),
  });
  slots.push({
    w: CTX_W,
    runs: () => {
      if (!m.ctx) return [dim('ctx  '), dim(NONE_YET), ...pad(CTX_W - CTX_NARROW_W)];
      const lit = Math.min(CTX_BAR_W, Math.round((CTX_BAR_W * m.ctx.pct) / 100));
      const ink = m.ctx.prev ? { fg: k.dim, tone: 'sub' as const } : inkOf(ctxLevel(m.ctx.pct));
      return [dim('ctx '), on((ascii ? '=' : '━').repeat(lit), ink.fg!, { tone: ink.tone }), on((ascii ? '-' : '─').repeat(CTX_BAR_W - lit), k.rule, { tone: 'dim' }), m.ctx.prev ? dim(` ${String(m.ctx.pct).padStart(3)}%`) : txt(` ${String(m.ctx.pct).padStart(3)}%`, inkOf(ctxLevel(m.ctx.pct)))];
    },
    alts: [{ w: CTX_NARROW_W, runs: () => (m.ctx ? [dim('ctx '), m.ctx.prev ? dim(`${String(m.ctx.pct).padStart(4)}%`) : txt(`${String(m.ctx.pct).padStart(4)}%`, inkOf(ctxLevel(m.ctx.pct))), ...pad(CTX_NARROW_W - 9)] : [dim('ctx  '), dim(NONE_YET)]) }],
  });
  // D1 (round 6), F7 (round 7): every live cell stays while any form of it fits. The first plan whose cells all fit wins: full forms, then the narrower forms (ctx, then the events'),
  // and only then are cells shed whole from the end (ctx goes first, then hook, then the events). The plan depends on the width alone: a slot is one width with or without data.
  const forms = slots.map((sl) => [{ w: sl.w, runs: sl.runs }, ...(sl.alts ?? [])]);
  const PLANS: readonly (readonly number[])[] = [[0, 0, 0], [0, 0, 1], [1, 0, 1], [0, 0], [1, 0], [0], [1], []];
  const plan = PLANS.find((p) => w + p.reduce((n, f, i) => n + joinW + forms[i]![f]!.w, 0) <= limit) ?? [];
  plan.forEach((f, i) => { const form = forms[i]![f]!; out.push(...join(), ...form.runs()); w += joinW + form.w; });

  // ---- the health chip, right-anchored ----
  if (healthChip && w + HEALTH_CHIP_W <= cols) {
    const open = h.open === true;
    out.push(...pad(cols - w - HEALTH_CHIP_W), ...chip([{ t: ` ${open ? (ascii ? '^' : '▴') : ascii ? 'v' : '▾'} health `, fg: open ? k.litFg : k.chipFg }], BAND_HEALTH_KEY, open ? k.litBg : k.chipBg));
    return out;
  }
  out.push(...pad(cols - w));
  return out;
}

const cellsOf = (s: string): number => textWidth(s);
