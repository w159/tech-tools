// status-idle.ts: R4 (round 5), the status tab with no plan and no team. The old tab drew `PLAN idle`, `TEAM idle`, `ACTIVITY —` under `PHASE idle` (the word four times) over a
// half-empty pane, and hid the history on the health tab (main-150/idle-0.txt:6-21, mainh-150/idle-0.txt). Here the state word is said once, in the PHASE head, and the tab leads with
// small live health: the facts the 110 strip shows (gates, hooks, context, the events spark with its peak), the runs on record (this session's and earlier ones'), the session, then the
// newest hook events, as many as the pane holds. Every figure is the mod's own (data/metrics, data/idle-health, data/pulse); the spark slides with the render clock and the ages and
// the uptime tick (R3), so a frame a second later is never the same frame. Pure.
import { elapsedClock, stateRun, type Run } from '../../design/atlas-ui';
import { agoText, gatesSummary, promptedOf, recentEvents, upText, type Health } from '../../data/idle-health';
import { eventRate, metricsOf, msText, perMinText, rateSpark, runFigures, runsOf, windowText } from '../../data/metrics';
import { WIRED_HOOKS } from '../../host/hook-log';
import { latencyLevel, ctxLevel, runMark } from '../band/band-frame';
import { BLANK, dot, r, type PanelLine, type PanelModel } from './panel-shared';
import { bar, clipUi, g, kv, padL, padR, row, usable, w } from './tab-kit';
import { catHead } from './status-graphics';
import { areaChartRuns, blockSpark } from '../../design/chart';

/** The label column of every row here (the health tab's own width). */
const KEY_W = 10;
export { upText };

/** True when the tab has nothing of a run to list: no plan rows and no team. */
export const compactStatus = (m: PanelModel): boolean => !!m.health && m.todos.length === 0 && m.workers.length === 0;

/** HEALTH: the events (the figure, then the spark across the rest of the row, sliding with the clock), the context once it has a reading and the hook median, one row each, values in
 * the semantic colours. G4 (round 8): no meter before it has data, a peak only where it differs from the figure; G6: value then spark, as on the band and the columns. */
function healthSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const mt = metricsOf(h);
  const U = usable(m);
  const ctx = mt.ctx && mt.ctx.pct > 0 ? mt.ctx : undefined;
  const ctxRow: PanelLine[] = ctx ? [kv(m, 'context', [...bar(ui, ctx.pct, Math.max(6, Math.min(16, U - KEY_W - 12)), ctx.prev ? 'muted' : ctxLevel(ctx.pct)), r(`  ${padL(ctx.text, 4)}`, ctx.prev ? 'muted' : 'text'), ...(ctx.prev ? [r(' prev', 'muted')] : [])], KEY_W)] : [];
  // F2 (round 7): the one event series (data/metrics eventRate); G7 (round 8): as many cells as the row has, the newest at the right edge
  const clock = Math.max(m.now ?? 0, h.pulse?.at ?? 0);
  const first = eventRate(h, clock);
  const figure: Run[] = [r(perMinText(first.perMin), 'text', { bold: true })];
  const peak: Run[] = first.peak > first.perMin ? [r(`  peak ${perMinText(first.peak)}`, 'muted')] : [];
  const sparkN = Math.max(4, U - 1 - KEY_W - w(figure) - 2 - w(peak));
  const ev = eventRate(h, clock, sparkN);
  const live = ev.cells.some((x) => x > 0);
  // a window with no event is a dim baseline, never a flat line of the lowest block in the data colour (R7)
  const spark: Run = live ? r(rateSpark(ev, { ascii: ui.ascii }), 'info') : r(g(ui, '─', '-').repeat(ev.cells.length), 'dim');
  const lat = mt.hook;
  const hookRow: PanelLine[] = lat ? [kv(m, 'hook p50', [r(msText(lat.p50), latencyLevel(lat.p50), { bold: true }), ...(lat.n >= 5 ? [r(`   p95 ${msText(lat.p95)}`, 'muted')] : [])], KEY_W)] : [];
  const span: Run[] = [r(h.upSecs !== undefined ? `up ${upText(h.upSecs)}` : windowText(ev.windowSecs), 'muted')];
  return [catHead(m, 'HEALTH', 'time', [], span), kv(m, 'events', [...figure, r('  '), spark, ...peak], KEY_W), ...ctxRow, ...hookRow];
}

/** G2 (round 8): the one count of the gates every surface says: `4 gates` (the gate groups), `12 checks` (their lines). */
export function gateWords(h: Pick<Health, 'gates'>): { gates: string; checks: string; nGates: number; nChecks: number } {
  const nGates = h.gates.checks.length || h.gates.total;
  const nChecks = h.gates.checks.reduce((n, c) => n + (c.lines ?? 0), 0);
  return { gates: `${nGates} ${nGates === 1 ? 'gate' : 'gates'}`, checks: `${nChecks} ${nChecks === 1 ? 'check' : 'checks'}`, nGates, nChecks };
}

/** GATES: one row per gate (its mark, its name, what it says), the head carrying the band pill's own figure in words that say what they count (`4 gates ok`, `4 gates armed`, `1 denied`).
 * A source that could not be read is an amber `○ not read`. G2 (round 8): a denial reads `denied` everywhere, red only on the gate's own row (and the band chip). */
function gatesSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const sum = gatesSummary(h);
  const denied = Math.max(0, h.gates.denied ?? sum.deny);
  const armed = sum.fired === 0 || !promptedOf(m.run?.kind ?? 'idle', h);
  const checks = h.gates.checks;
  const unread = checks.filter((c) => c.unread).length;
  const words = gateWords(h);
  const checking = h.checking && m.run?.kind === 'done';
  // F4 (round 7): the head is the worst of its rows: never `ok` above a row that reads `not read`
  const fig: Run[] = checking ? [r('checking', 'text')] : denied > 0 ? [r(`${denied} denied`, 'text', { bold: true }), r(` ${dot(ui)} ${words.gates}`, 'muted')] : unread > 0 ? [r(`${unread} not read`, 'warn', { bold: true })] : armed ? [r(`${words.gates} armed`, 'text')] : [r(`${words.gates} ok`, 'ok', { bold: true })];
  const U = usable(m);
  const rows = checks.map((c): PanelLine => {
    const st = c.unread ? 'queued' : c.pending ? 'queued' : c.ok ? 'done' : 'failed';
    const mark = stateRun(st, ui);
    const name = c.title ?? c.id;
    const failing = c.lines !== undefined && c.pass !== undefined ? c.lines - c.pass : 0;
    const said = c.unread ? 'not read' : c.pending ? 'Stop decides' : !c.ok && failing > 0 ? `${failing} denied` : c.ok ? 'ok' : 'denied'; // the vocabulary's words, never a pass ratio
    const tone = c.unread ? 'warn' : c.ok || c.pending ? 'sub' : 'bad';
    return row(m, [{ ...mark, t: `${mark.t} `, ...(c.unread ? { tone: 'warn' as const } : {}) }, r(clipUi(ui, name, Math.max(6, U - 18)), tone)], [r(said, c.unread ? 'warn' : 'muted')], undefined, 1);
  });
  return [catHead(m, 'GATES', 'time', [], fig), ...rows];
}

/** HOOKS: the wired hooks that ran, one row each (the events it saw this session and how long ago the last one was; the age ticks); G4 (round 8): the hooks with no call yet fold into one line. */
function hooksSection(m: PanelModel, h: Health): PanelLine[] {
  const by = new Map((h.hooks?.byLabel ?? []).map((x) => [x.label, x.n] as const));
  const lastAge = (label: string): number | undefined => h.hooks?.recent.find((e) => e.label.split(' ')[0] === label)?.ageSecs;
  const fired = WIRED_HOOKS.filter((label) => (by.get(label) ?? 0) > 0);
  const idle = WIRED_HOOKS.filter((label) => (by.get(label) ?? 0) === 0);
  const rows = fired.map((label): PanelLine => {
    const n = by.get(label) ?? 0;
    const age = lastAge(label);
    return row(m, [r(padR(label, 18), 'sub'), r(padL(String(n), 4), 'text')], [r(age !== undefined ? `${agoText(age)} ago` : '', 'muted')], undefined, 1);
  });
  const fold: PanelLine[] = idle.length ? [row(m, [r(`${idle.length} ${idle.length === 1 ? 'hook' : 'hooks'} waiting`, 'dim')], [r('no call yet', 'dim')], undefined, 1)] : [];
  return [catHead(m, 'HOOKS', 'time', [], [r(`${WIRED_HOOKS.length} armed`, 'text')]), ...rows, ...fold];
}

/** RUNS: the runs on record (earlier sessions' and this one's), as one line: the count, the median, the newest results. Nothing on record: no section. */
function runsSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const runs = runsOf(h);
  if (!runs.length) return [];
  const f = runFigures(runs.map((x) => x.secs));
  const failed = runs.filter((x) => !x.ok).length;
  const newest = runs.slice(-3).reverse();
  const prev = runs.every((x) => x.prev);
  const fig: Run[] = [r(`  ${runs.length} run${runs.length === 1 ? '' : 's'}`, 'text'), ...(runs.length >= 2 ? [r(` ${dot(ui)} med ${elapsedClock(f.med)}`, 'muted')] : []), ...(failed ? [r(` ${dot(ui)} `, 'muted'), r(`${failed} failed`, 'bad')] : [])];
  const working = m.run?.kind === 'working';
  const last: Run[] = newest.flatMap((x, i): Run[] => { const mk = runMark(h, x, i === 0 && !working, ui); /* G1 (round 8): no verdict of a run while the next one works */ return [r(i ? '   ' : ''), { t: `${mk.glyph} `, tone: mk.tone }, r(elapsedClock(x.secs), x.ok ? 'text' : 'bad')]; }); // F4 (round 7): the newest run wears the band's verdict
  return [
    catHead(m, 'RUNS', 'time', fig, prev ? [r('prev', 'muted')] : []),
    kv(m, newest.length < runs.length ? `last ${newest.length}` : 'last', last, KEY_W),
  ];
}

/** SESSION, G4 (round 8): the uptime is the HEALTH head's and the branch and release the pane header's, said once; SESSION keeps the last run of this session, only where RUNS does not list it
 * and never while the next run works (G1: no verdict of a finished run beside a running one). */
function sessionSection(m: PanelModel, h: Health, runsShown: boolean): PanelLine[] {
  const ui = m.ui;
  if (!h.last || runsShown || m.run?.kind === 'working') return [];
  const ok = h.last.failed === 0;
  const mark = stateRun(ok ? 'done' : 'failed', ui);
  return [catHead(m, 'SESSION', 'time'), kv(m, 'last run', [{ ...mark, t: `${mark.t} ${h.last.secs !== undefined ? elapsedClock(h.last.secs) : ''}`.trimEnd() }, ...(h.last.total > 0 ? [r(`  ${h.last.done}/${h.last.total} todos`, 'muted')] : []), ...(h.last.endedAgo !== undefined ? [r(`  ${dot(ui)} ended ${agoText(h.last.endedAgo)} ago`, 'muted')] : [])], KEY_W)];
}

/** G4, G7 (round 8): HISTORY, the rows the folded hooks and the said-once session rows freed: the session's events as an area chart across the whole row (two samples a cell), the newest
 * bucket at `now` on the right, the series reaching back to the session's start (data/metrics fillBucket), `chartRows` rows tall. No event record: no section. */
function historySection(m: PanelModel, h: Health, chartRows: number): PanelLine[] {
  if (!h.pulse || chartRows < 1) return [];
  const U = usable(m);
  const W = Math.max(8, U - 1);
  const n = W * 2; // two samples a cell (braille)
  const clock = Math.max(m.now ?? 0, h.pulse.at ?? 0);
  // the axis is the session: its start at the left edge, `now` at the right, so a young session fills the row instead of sitting in its last cells
  const span = Math.max(10, h.upSecs ?? n * 15);
  let series: number[];
  if (h.pulse.stamps) {
    const per = (span * 1000) / n;
    series = new Array<number>(n).fill(0);
    for (const at of h.pulse.stamps) {
      const i = n - 1 - Math.floor((clock - at) / per);
      if (i >= 0 && i < n) series[i]!++;
      else if (i >= n) series[n - 1]!++;
      else if (clock - at < (span + 1) * 1000) series[0]!++; // the session's age is whole seconds: its first event (session.start) sits up to a second past the left edge, still since start
    }
  } else series = eventRate(h, clock, n).cells; // the pulse's own 15 s buckets: as far back as they reach
  // the rows the pane gave (at most four), on the series' own scale: the busiest bucket reaches the top, and the head says what that is (`peak 2`)
  const peak = Math.max(0, ...series);
  const { rows } = areaChartRuns(series, { width: W, rows: Math.min(4, chartRows), max: Math.max(1, peak) }, m.ui);
  const total = series.reduce((a, b) => a + b, 0);
  const secs = h.pulse.stamps ? span : n * 15;
  // the handler times, oldest to newest, as a second history line: the latency the HEALTH row sums up as p50 / p95
  const ms = (h.hooks?.recent ?? []).filter((x) => x.ms !== undefined).map((x) => x.ms!).reverse();
  const lat: PanelLine[] = ms.length >= 2 && chartRows > rows.length ? [kv(m, 'hook ms', [r(blockSpark(ms.slice(-(U - KEY_W - 8)), Math.min(ms.length, U - KEY_W - 8), { ascii: m.ui.ascii, min: 20 }), 'info'), r(`  max ${Math.round(Math.max(...ms))}`, 'muted')], KEY_W)] : [];
  return [
    catHead(m, 'HISTORY', 'time', [r(`  ${total} event${total === 1 ? '' : 's'}`, 'sub')], [r(`since start ${dot(m.ui)} peak ${peak}`, 'muted')]),
    ...rows.map((runs) => row(m, runs)),
    row(m, [r(`-${secs >= 60 ? `${Math.round(secs / 60)}m` : `${Math.max(1, Math.floor(secs))}s`}`, 'dim')], [r('now', 'dim')]),
    ...lat,
  ];
}

/** F3 (round 7): RECENT holds this many rows at most, whatever room the pane has: a fixed list, so the pane's foot never moves as events come in. */
export const RECENT_ROWS = 5;
/** RECENT: the newest hook events, newest first, each with its age; `n` rows at most. */
function recentSection(m: PanelModel, h: Health, n: number): PanelLine[] {
  const events = recentEvents(h.hooks?.recent ?? [], Math.max(0, n - 1));
  if (n < 2 || !events.length) return [];
  return [
    catHead(m, 'RECENT', 'time'),
    ...events.map((e) => row(m, [r(e.text, e.sev === 'bad' ? 'bad' : e.sev === 'ok' ? 'ok' : 'sub')], [r(`${agoText(e.ageSecs)} ago`, 'muted')], undefined, 1)),
  ];
}

/** The compact status tab: PHASE (the one state word), HEALTH, RUNS, SESSION, then RECENT down to the pane's room. `phase` is the tab's own PHASE section. */
export function compactStatusRows(m: PanelModel, phase: PanelLine[], room: number): PanelLine[] {
  const h = m.health!;
  const runs = runsSection(m, h);
  const parts = [phase, healthSection(m, h), gatesSection(m, h), runs, hooksSection(m, h), sessionSection(m, h, runs.length > 0)].filter((p) => p.length);
  const join = (ps: PanelLine[][]): PanelLine[] => ps.flatMap((p, i) => (i ? [BLANK, ...p] : p));
  let out = join(parts);
  const left = room > 0 ? room - out.length - 1 : 6;
  const recent = recentSection(m, h, Math.min(left, RECENT_ROWS + 1));
  // G4, G7 (round 8): the rows the pane still has after RECENT go to HISTORY, under HEALTH: up to four chart rows, never at the cost of a section
  const spare = room > 0 ? room - join([...parts, ...(recent.length ? [recent] : [])]).length - 1 : 0;
  const hist = spare >= 4 ? historySection(m, h, Math.min(4, spare - 3)) : [];
  if (hist.length) parts.splice(2, 0, hist);
  out = join([...parts, ...(recent.length ? [recent] : [])]);
  // a short pane gives up whole sections from the end (RECENT went first), never PHASE
  let keep = parts.length;
  while (room > 0 && out.length > room && keep > 1) out = join(parts.slice(0, --keep));
  return out;
}
