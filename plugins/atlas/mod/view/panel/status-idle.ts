// status-idle.ts: R4 (round 5), the status tab with no plan and no team. The old tab drew `PLAN idle`, `TEAM idle`, `ACTIVITY —` under `PHASE idle` (the word four times) over a
// half-empty pane, and hid the history on the health tab (main-150/idle-0.txt:6-21, mainh-150/idle-0.txt). Here the state word is said once, in the PHASE head, and the tab leads with
// small live health: the facts the 110 strip shows (gates, hooks, context, the events spark with its peak), the runs on record (this session's and earlier ones'), the session, then the
// newest hook events, as many as the pane holds. Every figure is the mod's own (data/metrics, data/idle-health, data/pulse); the spark slides with the render clock and the ages and
// the uptime tick (R3), so a frame a second later is never the same frame. Pure.
import { elapsedClock, stateRun, type Run } from '../../design/atlas-ui';
import { blockSpark } from '../../design/chart';
import { agoText, gatesSummary, promptedOf, recentEvents, type Health } from '../../data/idle-health';
import { callBuckets } from '../../data/live';
import { metricsOf, runFigures, runsOf } from '../../data/metrics';
import { WIRED_HOOKS } from '../../host/hook-log';
import { latencyLevel, ctxLevel } from '../band/band-frame';
import { BLANK, dot, r, type PanelLine, type PanelModel } from './panel-shared';
import { bar, clipUi, g, kv, padL, padR, row, usable } from './tab-kit';
import { catHead } from './status-graphics';

/** The label column of every row here (the health tab's own width). */
const KEY_W = 10;
/** The events spark: this many cells of SPARK_BUCKET_MS each, ending at the render clock. */
const SPARK_CELLS = 16;
const SPARK_BUCKET_MS = 15_000;

/** `41s` under a minute, `4m 12s` under an hour, then `1h 04m`: the uptime ticks every second it is drawn (R3). */
export const upText = (secs: number): string => {
  const s = Math.max(0, Math.floor(secs));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`;
  return `${Math.floor(s / 3600)}h ${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}m`;
};

/** True when the tab has nothing of a run to list: no plan rows and no team. */
export const compactStatus = (m: PanelModel): boolean => !!m.health && m.todos.length === 0 && m.workers.length === 0;

/** The events of the last SPARK_CELLS buckets ending at the render clock (the raw stamps, so the window slides each second), else the pulse's own buckets. */
function eventSeries(m: PanelModel, h: Health): { vals: number[]; total: number; peak: number; window: string } {
  const stamps = h.pulse?.stamps;
  const now = Math.max(m.now ?? 0, h.pulse?.at ?? 0);
  const vals = stamps && now > 0 ? callBuckets(stamps, now, SPARK_CELLS, SPARK_BUCKET_MS) : metricsOf(h).activity.vals.slice(-SPARK_CELLS);
  const total = vals.reduce((n, x) => n + x, 0);
  return { vals, total, peak: Math.max(0, ...vals), window: `${Math.round((SPARK_CELLS * SPARK_BUCKET_MS) / 60_000)}m` };
}

/** HEALTH: the events spark (sliding with the clock), the context and the hook median, one row each, values in the semantic colours (the strip's facts, mod/view/hud/strip-frame.ts). */
function healthSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const mt = metricsOf(h);
  const U = usable(m);
  const ctx = mt.ctx;
  const ctxRow: PanelLine[] = ctx ? [kv(m, 'context', [...bar(ui, ctx.pct, Math.max(6, Math.min(16, U - KEY_W - 12)), ctx.prev ? 'muted' : ctxLevel(ctx.pct)), r(`  ${padL(ctx.text, 4)}`, ctx.prev ? 'muted' : 'text'), ...(ctx.prev ? [r(' prev', 'muted')] : [])], KEY_W)] : [];
  const ev = eventSeries(m, h);
  const sparkW = Math.max(8, Math.min(SPARK_CELLS, U - KEY_W - 22));
  // a window with no event is a dim baseline, never a flat line of the lowest block in the data colour (R7)
  const spark: Run = ev.total > 0 ? r(blockSpark(ev.vals, sparkW, { ascii: ui.ascii, min: 2 }), 'info') : r(g(ui, '─', '-').repeat(sparkW), 'dim');
  const evText: Run[] = ev.total > 0 ? [r(`  ${ev.total} ev`, 'text'), r(` ${dot(ui)} peak ${ev.peak} / ${SPARK_BUCKET_MS / 1000}s`, 'muted')] : [r('  none', 'muted')];
  const lat = mt.hook;
  const hookRow: PanelLine[] = lat ? [kv(m, 'hook p50', [r(`${lat.p50}ms`, latencyLevel(lat.p50), { bold: true }), ...(lat.n >= 5 ? [r(`   p95 ${lat.p95}ms`, 'muted')] : [])], KEY_W)] : [];
  return [catHead(m, 'HEALTH', 'time', [], [r(`last ${ev.window}`, 'muted')]), kv(m, 'events', [spark, ...evText], KEY_W), ...ctxRow, ...hookRow];
}

/** GATES: one row per gate check (its mark, its name, what it says), the head carrying the band pill's own figure (`1 denied`, `2 armed`, `ok`). A source that could not be read is an amber `○ not read`. */
function gatesSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const sum = gatesSummary(h);
  const denied = Math.max(0, h.gates.denied ?? sum.deny);
  const armed = sum.fired === 0 || !promptedOf(m.run?.kind ?? 'idle', h);
  const checks = h.gates.checks;
  const fig: Run[] = denied > 0 ? [r(`${denied} denied`, 'bad', { bold: true })] : armed ? [r(`${checks.length || sum.fired} armed`, 'text')] : [r('ok', 'ok', { bold: true })];
  const U = usable(m);
  const rows = checks.map((c): PanelLine => {
    const st = c.unread ? 'queued' : c.pending ? 'queued' : c.ok ? 'done' : 'failed';
    const mark = stateRun(st, ui);
    const name = c.title ?? c.id;
    const failing = c.lines !== undefined && c.pass !== undefined ? c.lines - c.pass : 0;
    const said = c.unread ? 'not read' : c.pending ? 'Stop decides' : !c.ok && failing > 0 ? `${failing} failed` : c.ok ? 'ok' : 'failed'; // the vocabulary's words, never a pass ratio
    const tone = c.unread ? 'warn' : c.ok || c.pending ? 'sub' : 'bad';
    return row(m, [{ ...mark, t: `${mark.t} `, ...(c.unread ? { tone: 'warn' as const } : {}) }, r(clipUi(ui, name, Math.max(6, U - 18)), tone)], [r(said, c.unread ? 'warn' : 'muted')], undefined, 1);
  });
  return [catHead(m, 'GATES', 'time', [], fig), ...rows];
}

/** HOOKS: every wired hook, one row each: the events it saw this session and how long ago the last one was (the age ticks). */
function hooksSection(m: PanelModel, h: Health): PanelLine[] {
  const by = new Map((h.hooks?.byLabel ?? []).map((x) => [x.label, x.n] as const));
  const lastAge = (label: string): number | undefined => h.hooks?.recent.find((e) => e.label.split(' ')[0] === label)?.ageSecs;
  const rows = WIRED_HOOKS.map((label): PanelLine => {
    const n = by.get(label) ?? 0;
    const age = lastAge(label);
    return row(m, [r(padR(label, 18), n ? 'sub' : 'dim'), r(padL(String(n), 4), n ? 'text' : 'dim')], [r(age !== undefined ? `${agoText(age)} ago` : n ? '' : 'none yet', 'muted')], undefined, 1);
  });
  return [catHead(m, 'HOOKS', 'time', [], [r(`${WIRED_HOOKS.length} armed`, 'text')]), ...rows];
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
  const last: Run[] = newest.flatMap((x, i): Run[] => [r(i ? '   ' : ''), { ...stateRun(x.ok ? 'done' : 'failed', ui), t: `${stateRun(x.ok ? 'done' : 'failed', ui).t} ` }, r(elapsedClock(x.secs), x.ok ? 'text' : 'bad')]);
  return [
    catHead(m, 'RUNS', 'time', fig, prev ? [r('prev', 'muted')] : []),
    kv(m, newest.length < runs.length ? `last ${newest.length}` : 'last', last, KEY_W),
  ];
}

/** SESSION: the uptime (ticking), the branch, the last run of this session (only where RUNS does not already list it: a run's m:ss prints once), the release. */
function sessionSection(m: PanelModel, h: Health, runsShown: boolean): PanelLine[] {
  const ui = m.ui;
  const rows: PanelLine[] = [];
  if (h.upSecs !== undefined) rows.push(kv(m, 'uptime', [r(upText(h.upSecs), 'text')], KEY_W));
  if (h.branch) rows.push(kv(m, 'branch', [r(h.branch, 'text')], KEY_W));
  if (h.last && !runsShown) {
    const ok = h.last.failed === 0;
    const mark = stateRun(ok ? 'done' : 'failed', ui);
    rows.push(kv(m, 'last run', [{ ...mark, t: `${mark.t} ${h.last.secs !== undefined ? elapsedClock(h.last.secs) : ''}`.trimEnd() }, ...(h.last.total > 0 ? [r(`  ${h.last.done}/${h.last.total} todos`, 'muted')] : []), ...(h.last.endedAgo !== undefined ? [r(`  ${dot(ui)} ended ${agoText(h.last.endedAgo)} ago`, 'muted')] : [])], KEY_W));
  }
  if (h.version) rows.push(kv(m, 'release', [r(h.version, 'text')], KEY_W));
  return rows.length ? [catHead(m, 'SESSION', 'time'), ...rows] : [];
}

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
  const recent = recentSection(m, h, Math.min(left, 12));
  if (recent.length) out = join([...parts, recent]);
  // a short pane gives up whole sections from the end (RECENT went first), never PHASE
  let keep = parts.length;
  while (room > 0 && out.length > room && keep > 1) out = join(parts.slice(0, --keep));
  return out;
}
