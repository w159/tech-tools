// health-tab.ts: the health tab of the redesigned side panel (approved mockup `health`): SESSION state, context / hook / events / denials rows with thin bars and sparklines, the RUNS summary and bar chart, the last runs.
// Every figure is one the mod already computes (data/metrics, data/pulse, data/idle-health); a figure it does not have reads `—`, never an invented one.
import { elapsedClock, stateRun, type Run, type Tone } from '../../design/atlas-ui';
import { blockSpark } from '../../design/chart';
import { agoText, gatesFailed, tokenText, upText, type Health } from '../../data/idle-health';
import { eventSeries, msText, P95_MIN_SAMPLES, perMinText, quietText, runFigures, runsOf, SERIES_BUCKET_S, seriesSpark, SPARK_CELLS, SPARK_WINDOW } from '../../data/metrics';
import { ctxLevel, latencyLevel, runMark } from '../band/band-frame';
import { BLANK, dot, r, type PanelLine, type PanelModel } from './panel-shared';
import { bar, g, head, kv, padL, row, usable } from './tab-kit';

const DASH = '—';
/** R7: the fewest runs the RUNS chart draws; fewer are one line. */
export const RUNS_CHART_MIN = 3;
const KEY_W = 11;
const dash = (m: PanelModel): string => (m.ui.ascii ? '-' : DASH);

/** The one state word of the session: the worst of what the mod measures. */
function sessionState(m: PanelModel, h: Health): { text: string; tone: Tone; mark: Run } {
  const ui = m.ui;
  const denied = h.gates.denied ?? h.gates.checks.filter((c) => !c.ok).length;
  if (gatesFailed(h) && denied > 0) return { text: `${denied} denied`, tone: 'warn', mark: stateRun('failed', ui) }; // R1: the band pill's own figure, never a made-up 1; G2 (round 8): amber here, red is the band chip's and the gate row's
  if ((h.ctxPct ?? 0) >= 90) return { text: 'context full', tone: 'bad', mark: stateRun('failed', ui) };
  if ((h.ctxPct ?? 0) >= 70 || latencyLevel(h.hooks?.latency?.p50 ?? 0) !== 'ok') return { text: 'degraded', tone: 'warn', mark: stateRun('blocked', ui) };
  return { text: 'healthy', tone: 'ok', mark: stateRun('done', ui) };
}
/** The one ramp of the band's slots (band-frame ctxLevel / latencyLevel), as a tone. */
const level = (l: 'ok' | 'warn' | 'bad'): Tone => l;
const ctxTone = (pct: number): Tone => level(ctxLevel(pct));

/** The runs chart: one bar per run (the newest that fit), ok green and failed red, the y axis labelled with its maximum and 0. */
function runsChart(m: PanelModel, h: Health, height: number): PanelLine[] {
  const ui = m.ui;
  const all = runsOf(h);
  if (!all.length) return [];
  const U = usable(m);
  const axisW = Math.max(5, ...all.map((x) => elapsedClock(x.secs).length)) + 1;
  const n = Math.min(all.length, Math.max(4, Math.floor((U - axisW - 4) / 2)));
  const runs = all.slice(-n);
  const max = Math.max(1, ...runs.map((x) => x.secs));
  const lv = runs.map((x) => Math.max(1, Math.ceil((x.secs / max) * height)));
  const out: PanelLine[] = [];
  for (let k = height; k >= 1; k--) {
    const lab = k === height ? elapsedClock(max) : k === 1 ? '0' : '';
    const cellsRuns: Run[] = runs.map((x, i) => r(`${lv[i]! >= k ? g(ui, '▇', '#') : ' '} `, x.ok ? 'ok' : 'bad'));
    out.push({ runs: [r(' '), r(`${padL(lab, axisW)} ${k === 1 ? g(ui, '┤', '+') : g(ui, '│', '|')} `, 'dim'), ...cellsRuns] });
  }
  out.push({ runs: [r(' '), r(`${' '.repeat(axisW)} ${g(ui, '└', '+')}${g(ui, '─', '-').repeat(n * 2)}`, 'dim')] });
  out.push(row(m, [r(' '.repeat(axisW + 2) + 'oldest', 'muted')], [r('newest', 'muted')]));
  return out;
}

/** The context row: a bar and percentage, plus the token detail when the width allows. */
function contextRow(m: PanelModel, h: Health, U: number): PanelLine {
  const ui = m.ui;
  const pct = h.ctxPct ?? h.pulse?.ctx.at(-1)?.pct;
  const detail = h.tokens !== undefined && h.window !== undefined ? `${tokenText(h.tokens)} / ${tokenText(h.window)}` : '';
  const pctText = pct === undefined ? dash(m) : `${Math.round(pct)}%`;
  const fixed = 2 + padL(pctText, 4).length + (detail ? 2 + detail.length : 0);
  const barW = Math.max(6, Math.min(24, U - KEY_W - fixed));
  return kv(m, 'context', [
    ...(pct === undefined ? [r(g(ui, '━', '-').repeat(barW), 'dim')] : bar(ui, pct, barW, ctxTone(pct))),
    r(`  ${pctText}`, pct === undefined ? 'muted' : 'text', pct === undefined ? {} : { bold: true }),
    ...(detail && U - KEY_W - barW - fixed >= 0 ? [r(`  ${detail}`, 'muted')] : []),
  ], KEY_W);
}

/** The p95 figure: a dash until the handler has enough samples. */
function p95Run(m: PanelModel, lat: { p95: number; n: number }): Run {
  if (lat.n < P95_MIN_SAMPLES) return r(dash(m), 'muted');
  const lv = level(latencyLevel(lat.p95));
  return r(msText(lat.p95), lv === 'ok' ? 'text' : lv);
}

/** R7 (round 5): a metric row's sparkline sits in one column flush right at every row (they started at columns 30, 26 and 30: main-150/c-0-health.txt:10-12): the value runs are padded to
 * the room the spark leaves. A series with no sample above zero is a dim baseline, never a row of the lowest block in the data colour. */
function sparkRow(m: PanelModel, key: string, values: readonly Run[], series: readonly number[] | undefined, sparkW: number, tone: Tone, min?: number): PanelLine {
  const U = usable(m);
  if (!series || sparkW < 6) return kv(m, key, values, KEY_W);
  const room = Math.max(0, U - KEY_W - sparkW - 2);
  const used = values.reduce((n, x) => n + [...x.t].length, 0);
  const vals = used > room ? values : [...values, r(' '.repeat(room - used))];
  const live = series.some((v) => v > 0);
  const spark = live ? r(blockSpark(series, sparkW, { ascii: m.ui.ascii, ...(min !== undefined ? { min } : {}) }), tone) : r(g(m.ui, '─', '-').repeat(sparkW), 'dim');
  return kv(m, key, [...vals, r('  '), spark], KEY_W);
}

/** The hook latency row: p50, p95 and a sparkline of the recent handler times. */
function hookRow(m: PanelModel, h: Health, sparkW: number): PanelLine {
  const lat = h.hooks?.latency;
  const ring = (h.hooks?.recent ?? []).filter((x) => x.ms !== undefined).map((x) => x.ms!).reverse();
  return lat
    ? sparkRow(m, 'hook p50', [r(msText(lat.p50), level(latencyLevel(lat.p50)), { bold: true }), r('   p95 ', 'muted'), p95Run(m, lat)], ring.length ? ring : undefined, sparkW, 'info', 20)
    : kv(m, 'hook p50', [r(dash(m), 'muted'), r('  no handler samples yet', 'dim')], KEY_W);
}

/** H1 (round 9): the events row, the one series every surface draws (data/metrics eventSeries): the per-minute figure and the window in the one wording, then the band's own 60 s of bars in
 * the sparks' one column (R7); a quiet minute says so in words. */
function eventsRow(m: PanelModel, h: Health, sparkW: number): PanelLine {
  if (!h.pulse) return kv(m, 'events', [r('none yet', 'muted')], KEY_W); // F5 (round 7): words, never a bare dash
  const s = eventSeries(h, Math.max(m.now ?? 0, h.pulse.at ?? 0));
  const values: Run[] = [r(perMinText(s.perMin), 'text', { bold: true }), r(`   ${s.quiet ? quietText(s, true) : SPARK_WINDOW}`, 'muted')];
  if (s.quiet || sparkW < 6) return kv(m, 'events', values, KEY_W);
  const U = usable(m);
  const room = Math.max(0, U - KEY_W - sparkW - 2);
  const used = values.reduce((n, x) => n + [...x.t].length, 0);
  const sp = seriesSpark(s, Math.min(SPARK_CELLS, sparkW), { ascii: m.ui.ascii, trim: true });
  return kv(m, 'events', [...values, ...(used < room ? [r(' '.repeat(room - used))] : []), r('  '), r(sp.text, 'accent')], KEY_W);
}

/** The denials row: the count, when the last one happened and a one-bucket sparkline. */
function denialsRow(m: PanelModel, h: Health, sparkW: number): PanelLine {
  const denied = h.gates.denied ?? h.gates.checks.filter((c) => !c.ok).length;
  const at = h.denyAgeSecs;
  const dseries = h.pulse ? Array.from({ length: SPARK_CELLS }, (_, i) => (at !== undefined && SPARK_CELLS - 1 - i === Math.floor(at / SERIES_BUCKET_S) ? 1 : 0)) : undefined; // H1 (round 9): the events row's own 5 s cells; no denial: the dim baseline
  return sparkRow(m, 'denials', [
    r(`${denied}`, 'text', { bold: true }), // G2 (round 8): red is the band chip's and the gate row's
    r(at !== undefined ? `    last ${agoText(at)} ago` : denied ? '' : '    none this session', 'muted'),
  ], dseries, sparkW, 'bad', 1);
}

/** The RUNS header: the count, median and p90, and the failed count when there is one. */
function runsHeader(m: PanelModel, runs: { secs: number; ok: boolean }[]): PanelLine {
  const ui = m.ui;
  const f = runFigures(runs.map((x) => x.secs));
  const failed = runs.filter((x) => !x.ok).length;
  return head(m, 'RUNS', [], [r(`   ${runs.length} run${runs.length === 1 ? '' : 's'} ${dot(ui)} med ${elapsedClock(f.med)} ${dot(ui)} p90 ${elapsedClock(f.p90)}`, 'muted'), ...(failed ? [r(` ${dot(ui)} `, 'muted'), r(`${failed} failed`, 'bad')] : [])]);
}

/** The "last" row: the three newest runs, newest first; `last 3 of 4` when the header counts more than it lists (R1: the count never disagrees with the list). */
function lastRunsRow(m: PanelModel, h: Health, runs: { secs: number; ok: boolean; prev: boolean }[]): PanelLine {
  const ui = m.ui;
  const lastRuns = runs.slice(-3).reverse();
  const working = m.run?.kind === 'working'; // G1 (round 8): no verdict of a run while the next one works
  return row(m, [r(runs.length > lastRuns.length ? `last ${lastRuns.length} of ${runs.length}  ` : 'last  ', 'muted'), ...lastRuns.flatMap((x, i): Run[] => { const mk = runMark(h, x, i === 0 && !working, ui); return [r(i ? '   ' : ''), { t: `${mk.glyph} `, tone: mk.tone }, r(elapsedClock(x.secs), x.ok ? 'text' : 'sub')]; })]); // F4 (round 7): the newest run wears the band's verdict
}

/** The RUNS section: the summary, the bar chart and the last runs, or the empty line. */
function runsSection(m: PanelModel, h: Health, room: number, used: number): PanelLine[] {
  const runs = runsOf(h);
  if (!runs.length) return [head(m, 'RUNS', [], [r(`   idle · ${h.gates.checks.length} gates armed`, 'muted')])];
  // R7 (round 5): a chart sized to its data: under RUNS_CHART_MIN runs one line lists them (it drew nine rows for one run, main-150/c-0-health.txt:14-24); from there the chart is as tall as there are runs, 3 to 7 rows
  if (runs.length < RUNS_CHART_MIN) return [runsHeader(m, runs), lastRunsRow(m, h, runs)];
  const fit = room > 0 ? room - (used + 1) - 8 : 7;
  const chartH = Math.max(3, Math.min(7, runs.length, fit));
  return [runsHeader(m, runs), BLANK, ...runsChart(m, h, chartH), BLANK, lastRunsRow(m, h, runs)];
}

export function healthRows(m: PanelModel, room: number): PanelLine[] {
  const h = m.health;
  if (!h) return [];
  const U = usable(m);
  const st = sessionState(m, h);
  const sparkW = Math.min(14, Math.max(0, U - KEY_W - 22));
  const pct = h.ctxPct ?? h.pulse?.ctx.at(-1)?.pct;
  const rows: PanelLine[] = [
    head(m, 'HEALTH', [{ ...st.mark, t: `${st.mark.t} `, tone: st.tone, bold: true }, r(st.text, st.tone, { bold: true })], h.upSecs !== undefined ? [r(`  up ${upText(h.upSecs)}`, 'muted')] : []), BLANK, // H3 (round 9): the one name of this view: the band chip, the tab and this head say `health`
    ...(pct !== undefined && pct > 0 ? [contextRow(m, h, U), BLANK] : []), // G4 (round 8): no context meter before the host reports a reading
    hookRow(m, h, sparkW), eventsRow(m, h, sparkW), denialsRow(m, h, sparkW), BLANK,
  ];
  rows.push(...runsSection(m, h, room, rows.length));
  return rows;
}
