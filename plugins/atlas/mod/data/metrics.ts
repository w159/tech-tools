// metrics.ts: AA1, the one place every figure of the health surfaces is computed. The band, the side panel's tabs, the health card and the narrow strip only FORMAT what `metricsOf(health)` returns:
//   activity   the event series at ONE bucket size (the smallest round bucket that spans the window in PANEL_CHART_COLS columns), its total, its peak, the y-axis maximum
//   run        the newest finished run (this session's, else an earlier session's) and the one m:ss text of its duration
//   ctx        the context percent (the host's measure, else the pulse's, else the last session's) and whether it is an earlier session's
//   hook       the handler latency median and p95 over this session's samples, THE statistic every surface names (p95 from P95_MIN_SAMPLES samples, else p50) and THE call count (J1, round 10)
// The result is memoised per Health object, so one snapshot cannot render two different figures; a Health built twice from the same inputs computes the same figures (pure functions of them).
import { elapsedClock } from '../design/atlas-ui';
import type { Health } from './idle-health';
import { RATE_BUCKETS } from './pulse';
import { WIRED_HOOKS } from '../host/hook-log';

/** Buckets of the pulse's own 15 s series: 20 x 15 s = 5 minutes. */
export const STATUS_BUCKETS = RATE_BUCKETS;
/** The panel's chart width in cells at its narrowest dock (110 columns): the bucket is chosen for it, so a wider pane draws the same bars with blank room, never a different bucket. */
export const PANEL_CHART_COLS = 40;
/** AA3: the y axis never tops out below this many events per bucket (one event is half the chart at most). */
export const CHART_AXIS_MIN = 2;
/** Z2: a percentile needs this many samples behind it. */
export const P95_MIN_SAMPLES = 5;

const sum = (xs: readonly number[]): number => xs.reduce((n, x) => n + x, 0);
const trimNum = (x: number): string => String(Math.round(x * 10) / 10);
/** Y2f: the bucket sizes the chart may use, in seconds (1s 2s 5s 10s 15s 30s 1m 2m): a round figure, never `1.7s`. */
export const ROUND_BUCKETS = [1, 2, 5, 10, 15, 30, 60, 120] as const;
/** The smallest round bucket that spans `windowSecs` in at most `cols` columns (the largest when none does). */
export const roundBucket = (windowSecs: number, cols: number): number => ROUND_BUCKETS.find((b) => windowSecs / b <= cols) ?? ROUND_BUCKETS[ROUND_BUCKETS.length - 1]!;
/** `10s`, `45s`, `1m`, `1.5m`: a bucket's size in the rule. */
export const bucketLabel = (secs: number): string => (secs >= 60 ? `${trimNum(secs / 60)}m` : `${trimNum(secs)}s`);
/** The window the chart covers: the session's age rounded up to the next minute, clamped to 2..30 minutes (5 when the age is unknown). */
export const chartMinutes = (h: Pick<Health, 'upSecs'>): number => (h.upSecs === undefined ? 5 : Math.max(2, Math.min(30, Math.ceil(h.upSecs / 60))));

export type ChartData = {
  /** This session's events per bucket across the window, oldest first (`n` buckets); the last holds `now`. */
  vals: number[];
  /** Y1a: the earlier sessions' events as the same unit (events per bucket, from their per-minute counts), one column per minute, oldest first; empty when none fit. */
  prev: number[];
  total: number;
  /** The tallest bar drawn, this session's or `prev`, in events per bucket. */
  peak: number;
  minutes: number;
  bucketSecs: number;
  /** Blank columns at the far left of the `cols` the series was built for. */
  pad: number;
};

/** The chart's series at `cols` columns (Y1b, Y2f, AA1): the window follows the session age (`chartMinutes`), buckets are the smallest round size that fits the window in the columns, only that many columns are drawn, right-aligned, aligned to the wall clock (`pulse.stamps`); a pulse with only the 20 x 15 s series spreads each bucket's count to the column at its centre. The persisted minutes before the window (`h.hist`) fill the spare columns left of it. */
export function chartSeries(h: Health, cols: number = PANEL_CHART_COLS): ChartData {
  const p = h.pulse;
  const age = h.upSecs;
  const windowMinutes = chartMinutes(h);
  const windowSecs = windowMinutes * 60;
  const mins = h.hist?.minutes ?? [];
  const firstMin = p?.at !== undefined ? Math.floor((p.at - windowSecs * 1000) / 60_000) : 0; // the first minute of the window
  const byMin = new Map(mins.map((x) => [x.m, x.n] as const));
  const prevCols = age !== undefined && p?.at !== undefined && mins.length > 0 && cols >= 24 ? Math.min(Math.floor(cols / 4), firstMin - mins[0]!.m) : 0;
  const prevRaw = prevCols >= 3 ? Array.from({ length: prevCols }, (_, j) => byMin.get(firstMin - prevCols + j) ?? 0) : [];
  const showPrev = prevRaw.some((x) => x > 0);
  const avail = showPrev ? cols - prevCols - 1 : cols;
  const bucketSecs = roundBucket(windowSecs, avail);
  const n = Math.min(avail, Math.ceil(windowSecs / bucketSecs)); // only the columns the window needs; the chart is right-aligned
  const vals = new Array<number>(n).fill(0);
  if (p?.stamps && p.at !== undefined) {
    const bms = bucketSecs * 1000;
    const cur = Math.floor(p.at / bms);
    for (const at of p.stamps) {
      const slot = n - 1 - Math.max(0, cur - Math.floor(at / bms));
      if (slot >= 0) vals[slot]!++;
    }
  } else {
    const ev = [...new Array<number>(Math.max(0, STATUS_BUCKETS - (p?.events.length ?? 0))).fill(0), ...(p?.events ?? []).slice(-STATUS_BUCKETS)];
    ev.forEach((v, i) => {
      if (v <= 0) return;
      const col = n - 1 - Math.floor(((STATUS_BUCKETS - i - 0.5) * 15) / bucketSecs);
      if (col >= 0) vals[col]! += v;
    });
  }
  // the minutes in the persisted unit of the chart (events per bucket): a minute's count spread over the bucket's share of the minute, at least 1 for a minute that had events
  const prev = showPrev ? prevRaw.map((c) => (c > 0 ? Math.max(1, Math.round((c * bucketSecs) / 60)) : 0)) : [];
  return { vals, prev, total: sum(vals), peak: Math.max(0, ...vals, ...prev), minutes: (n * bucketSecs) / 60, bucketSecs, pad: avail - n };
}

/** The runs a figure may draw, oldest first: the earlier sessions' (Y1a, persisted: `prev`) then this session's. */
export function runsOf(h: Pick<Health, 'pulse' | 'hist'>): { secs: number; ok: boolean; prev: boolean }[] {
  return [...(h.hist?.runs ?? []).map((x) => ({ secs: x.secs, ok: x.ok, prev: true })), ...(h.pulse?.runs ?? []).map((x) => ({ secs: x.secs, ok: x.ok, prev: false }))];
}
/** The median and the 90th percentile of run seconds (the sorted list's nearest ranks). */
export function runFigures(secs: readonly number[]): { med: number; p90: number } {
  const sorted = [...secs].sort((p, q) => p - q);
  const med = sorted.length % 2 ? sorted[(sorted.length - 1) / 2]! : Math.round((sorted[sorted.length / 2 - 1]! + sorted[sorted.length / 2]!) / 2);
  return { med, p90: sorted[Math.min(sorted.length - 1, Math.max(0, Math.ceil(sorted.length * 0.9) - 1))]! };
}

/** H1 (round 9): THE event series. The band, the expanded card, the side panel's health row, HISTORY, the gates TIMELINE and the desktop all read this one bucket array: one bucket size
 * (SERIES_BUCKET_S, fixed: the bars never rescale or slide at another speed as the session ages), one clock (the pulse's own reading, `pulse.at`: every surface that reads the same Health draws
 * the same instant), one scale (max(SERIES_FLOOR, the busiest bucket of the whole array): a bucket draws the same block on every surface). A surface takes the newest `n` cells, so at equal
 * width two surfaces draw the same shape. The rate is the events of the trailing RATE_WINDOW_S seconds: it falls to 0 a minute after the last event. */
export const SERIES_BUCKET_S = 5;
/** Buckets the series holds: 72 x 5 s = 6 minutes (HISTORY's widest window). */
export const SERIES_LEN = 72;
/** The sparks' one window: 12 x 5 s = 60 s, the same span the rate counts, on the band, the card and the pane's health row. */
export const SPARK_CELLS = 12;
export const RATE_WINDOW_S = 60;
/** The scale never tops out below this many events per bucket, so one event is a short bar, never a full-height spike. */
export const SERIES_FLOOR = 4;
/** Kept names: the per-minute figure counts this window; RATE_CELLS is the sparks' window. */
export const RATE_BUCKET_S = SERIES_BUCKET_S;
export const RATE_CELLS = SPARK_CELLS;
export type EventSeries = {
  /** Events per bucket, oldest first, SERIES_LEN long; the last holds `now`. */
  cells: number[];
  /** How many of the newest cells lie inside the session (1..SERIES_LEN); the older ones are before it began and are drawn blank, never as a measured zero. */
  live: number;
  /** Events in the trailing 60 s (the raw stamps when the pulse kept them, else the newest four 15 s buckets). */
  perMin: number;
  /** The busiest bucket of the array, and the one y scale every surface draws with: max(SERIES_FLOOR, peak). */
  peak: number;
  scale: number;
  bucketS: number;
  /** Events in the whole array. */
  total: number;
  /** Whole seconds since the newest event; absent when the record has none. */
  lastAgeSecs?: number;
  /** No event in the trailing 60 s: the surfaces say so in words, never a flat spark. */
  quiet: boolean;
  /** The clock the series was read at. */
  atMs: number;
};

const seriesCache = new WeakMap<object, { s: EventSeries; up: number | undefined }>();
/** The series of `h`. The clock is the pulse's own reading (`pulse.at`) so two surfaces reading one Health can never draw two instants; `clockMs` only stands in when the pulse has none. */
export function eventSeries(h: Pick<Health, 'pulse' | 'upSecs'>, clockMs = 0): EventSeries {
  const p = h.pulse;
  const hit = p && p.at !== undefined ? seriesCache.get(p) : undefined;
  if (hit && hit.s.atMs === p!.at && hit.up === h.upSecs) return hit.s;
  const nowMs = p?.at ?? clockMs;
  const bms = SERIES_BUCKET_S * 1000;
  const cur = Math.floor(nowMs / bms);
  const cells = new Array<number>(SERIES_LEN).fill(0);
  let perMin = 0;
  let newest: number | undefined;
  if (p?.stamps) {
    for (const at of p.stamps) {
      const i = SERIES_LEN - 1 - Math.max(0, cur - Math.floor(at / bms)); // a stamp after `now` counts in the newest bucket
      if (i >= 0) cells[i]!++;
      if (nowMs - at < RATE_WINDOW_S * 1000) perMin++;
      newest = newest === undefined ? at : Math.max(newest, at);
    }
  } else if (p?.events?.length) {
    // only the pulse's 15 s buckets: each count sits in the 5 s cell at its bucket's middle; the rate is the newest four
    // the array's last bucket holds the pulse's own `now`: with no reading of it the buckets sit by position, so every surface draws the same cells whatever its own clock
    const shift = p.at !== undefined ? Math.floor(nowMs / 15_000) - Math.floor(p.at / 15_000) : 0;
    const q = 15_000 / bms;
    p.events.forEach((v, j) => {
      if (!(v > 0)) return;
      const back = p.events.length - 1 - j + shift; // 15 s buckets before the one that holds `now`
      const at = Math.min(nowMs, (Math.floor(nowMs / 15_000) - back) * 15_000 + 7_500);
      const i = p.at !== undefined ? SERIES_LEN - 1 - (cur - Math.floor(at / bms)) : SERIES_LEN - 1 - back * q - Math.floor(q / 2);
      if (i >= 0 && i < SERIES_LEN) cells[i]! += v;
      newest = newest === undefined ? at : Math.max(newest, at);
    });
  }
  const startBucket = h.upSecs !== undefined ? Math.floor((nowMs - (h.upSecs + 1) * 1000) / bms) : -Infinity; // the age is whole seconds: the session began up to a second before it says
  const live = h.upSecs === undefined ? SERIES_LEN : p && !p.stamps && p.at === undefined ? Math.max(1, Math.min(SERIES_LEN, Math.ceil((h.upSecs + 1) / SERIES_BUCKET_S))) : Math.max(1, Math.min(SERIES_LEN, cur - startBucket + 1));
  for (let i = 0; i < SERIES_LEN - live; i++) cells[i] = 0; // nothing before the session started
  if (!p?.stamps) perMin = sum(cells.slice(-(RATE_WINDOW_S / SERIES_BUCKET_S))); // 15 s buckets only: the rate is the cells' own last minute, so the figure and the bars agree
  const peak = Math.max(0, ...cells);
  const out: EventSeries = {
    cells, live, perMin, peak, scale: Math.max(SERIES_FLOOR, peak), bucketS: SERIES_BUCKET_S, total: sum(cells),
    ...(newest !== undefined ? { lastAgeSecs: Math.max(0, Math.floor((nowMs - newest) / 1000)) } : {}),
    quiet: perMin === 0, atMs: nowMs,
  };
  if (p && p.at !== undefined) seriesCache.set(p, { s: out, up: h.upSecs });
  return out;
}

/** The newest `n` cells of the series as eighth blocks on its one scale: a measured zero is the `▁` baseline, a cell before the session began is blank (no sample, never a dot row). */
export function seriesSpark(s: EventSeries, n: number, o: { ascii?: boolean; /** Only the cells inside the session (a young session's spark is shorter, never padded with blanks). */ trim?: boolean } = {}): { text: string; vals: number[] } {
  const ramp = [...(o.ascii ? '_.,-:=+#' : '▁▂▃▄▅▆▇█')];
  const w = Math.max(0, Math.min(SERIES_LEN, Math.floor(n), o.trim ? s.live : Infinity));
  const vals = s.cells.slice(SERIES_LEN - w);
  const pre = Math.max(0, w - s.live);
  const level = (v: number): number => (v <= 0 ? 0 : Math.min(7, Math.max(1, Math.round((v / s.scale) * 7))));
  return { text: vals.map((v, i) => (i < pre ? ' ' : ramp[level(v)]!)).join(''), vals: vals.map((v, i) => (i < pre ? -1 : v)) };
}

/** `last 60s`, `last 4m`, `last 4m 20s`: the one wording of the span a figure covers. */
export const windowText = (secs: number): string => {
  const s = Math.max(1, Math.round(secs));
  if (s < 60 || s === 60) return `last ${s}s`;
  return s % 60 ? `last ${Math.floor(s / 60)}m ${s % 60}s` : `last ${s / 60}m`;
};
/** The sparks' window in words: `last 60s`. */
export const SPARK_WINDOW = windowText(SPARK_CELLS * SERIES_BUCKET_S);
/** `peak 3 / 5s`: the busiest bucket and its size, the one wording. */
export const peakText = (s: Pick<EventSeries, 'peak' | 'bucketS'>): string => `peak ${s.peak} / ${s.bucketS}s`;
/** The words a quiet series says in place of a flat spark: `quiet`, with the newest event's age where asked (`quiet · last 2m ago`). */
export const quietText = (s: Pick<EventSeries, 'lastAgeSecs'>, withAge = false): string => (withAge && s.lastAgeSecs !== undefined ? `quiet · last ${s.lastAgeSecs < 60 ? `${s.lastAgeSecs}s` : s.lastAgeSecs < 3600 ? `${Math.floor(s.lastAgeSecs / 60)}m` : `${Math.floor(s.lastAgeSecs / 3600)}h`} ago` : 'quiet');

/** F6 (round 7): `11 ms`, the one way a millisecond figure is written on every surface. */
export const msText = (ms: number): string => `${Math.round(ms)} ms`;
/** `6/min`: the one way a per-minute figure is written. */
export const perMinText = (n: number): string => `${n > 99 ? '99+' : n}/min`;
export type Metrics = {
  activity: ChartData;
  /** The y-axis maximum and the top label: max(peak, CHART_AXIS_MIN). */
  scale: number;
  /** `peak 3 / 5s`: the one wording of the busiest bucket and its size. */
  peakText: string;
  /** The newest run and its duration as the one `m:ss` text. */
  run?: { secs: number; ok: boolean; prev: boolean; text: string };
  runCount: number;
  /** Context percent (whole) and its text `6%`; `prev` when it is an earlier session's measure. */
  ctx?: { pct: number; text: string; prev: boolean };
  /** The handler latency median and p95 over this session's samples, and how many samples (absent before the first). */
  hook?: { p50: number; p95: number; n: number };
  /** J1 (round 10): THE hook figure the band, the card, the pane and the desktop print: the calls the wired hooks saw this session, and the one statistic they name (`p95` from
   * P95_MIN_SAMPLES samples, else `p50`) with its value; `stat` absent while no call of this session was timed. */
  hooks: HookFigure;
};
/** J1 (round 10): one hook figure: one count, one window (this session), one named statistic. */
export type HookFigure = { calls: number; stat?: 'p50' | 'p95'; ms?: number };
/** `p95 56 ms`: the figure's statistic as every surface writes it. */
export const hookStatText = (f: HookFigure): string => (f.stat && f.ms !== undefined ? `${f.stat} ${msText(f.ms)}` : '');
/** `6 calls`: the figure's count as every surface writes it. */
export const hookCallsText = (f: Pick<HookFigure, 'calls'>): string => `${f.calls} ${f.calls === 1 ? 'call' : 'calls'}`;
/** The window every hook figure covers, said once where there is room. */
export const HOOK_WINDOW = 'this session';
/** The figure of a hook log reading: THE call count and statistic. */
export function hookFigureOf(hooks: Health['hooks']): HookFigure {
  const lat = hooks?.latency;
  const calls = Math.max(hooks?.calls ?? (hooks?.byLabel ?? []).filter((x) => WIRED_HOOKS.includes(x.label)).reduce((n, x) => n + x.n, 0), lat?.n ?? 0);
  if (!lat) return { calls };
  return lat.n >= P95_MIN_SAMPLES ? { calls, stat: 'p95', ms: lat.p95 } : { calls, stat: 'p50', ms: lat.p50 };
}

const cache = new WeakMap<object, Metrics>();

/** Every figure of `h`, once. */
export function computeMetrics(h: Health): Metrics {
  const activity = chartSeries(h, PANEL_CHART_COLS);
  const runs = runsOf(h);
  const last = runs.at(-1);
  const live = h.ctxPct ?? h.pulse?.ctx.at(-1)?.pct;
  const old = live === undefined ? h.hist?.ctx?.pcts.at(-1) : undefined;
  const pct = live ?? old;
  const lat = h.hooks?.latency;
  return {
    activity,
    scale: Math.max(CHART_AXIS_MIN, activity.peak),
    peakText: `peak ${activity.peak} / ${bucketLabel(activity.bucketSecs)}`,
    ...(last ? { run: { secs: last.secs, ok: last.ok, prev: last.prev, text: elapsedClock(last.secs) } } : {}),
    runCount: runs.length,
    ...(pct !== undefined ? { ctx: { pct: Math.round(pct), text: `${Math.round(pct)}%`, prev: old !== undefined } } : {}),
    ...(lat ? { hook: { p50: lat.p50, p95: lat.p95, n: lat.n } } : {}),
    hooks: hookFigureOf(h.hooks),
  };
}

/** The figures of `h`: computed on the first read and shared by every surface that reads this Health. */
export function metricsOf(h: Health): Metrics {
  const hit = cache.get(h);
  if (hit) return hit;
  const m = computeMetrics(h);
  cache.set(h, m);
  return m;
}
