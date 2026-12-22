// H1 (round 9): one event series, one bucket, one clock, one scale. The band, the card, the pane's health row, HISTORY and the gates TIMELINE all draw `eventSeries`: fixed 5 s buckets
// anchored to the clock, a trailing 60 s rate that falls to 0 when nothing happens, and one y scale, so two surfaces draw the same bars at the same width.
import { describe, expect, test } from 'claude-code/testing';
import type { Health } from './idle-health';
import { eventSeries, perMinText, quietText, SERIES_BUCKET_S, SERIES_FLOOR, SERIES_LEN, seriesSpark, SPARK_CELLS, SPARK_WINDOW, windowText } from './metrics';

const T0 = 4_000_000_000_000 - (4_000_000_000_000 % 15_000); // a bucket edge
const at = (stamps: number[], nowMs: number, upSecs?: number): Pick<Health, 'pulse' | 'upSecs'> => ({ pulse: { events: [], ctx: [], runs: [], stamps, at: nowMs }, ...(upSecs !== undefined ? { upSecs } : {}) });

describe('H1: one series, one window', () => {
  test('past buckets never re-bin as the clock moves inside a bucket', () => {
    const stamps = [T0 - 40_000, T0 - 31_000, T0 - 29_000, T0 - 2_000, T0 + 1_000];
    const seen = new Set<string>();
    for (let dt = 1_000; dt < SERIES_BUCKET_S * 1000; dt += 397) seen.add(eventSeries(at(stamps, T0 + dt, 600)).cells.join(','));
    expect(seen.size).toBe(1);
  });

  test('the rate is the trailing 60 s and falls to 0 a minute after the last event', () => {
    const stamps = [1, 2, 3, 4, 5, 6].map((k) => T0 - k * 3_000);
    const busy = eventSeries(at(stamps, T0 + 500, 600));
    expect(busy.perMin).toBe(6);
    expect(perMinText(busy.perMin)).toBe('6/min');
    expect(busy.quiet).toBe(false);
    expect(eventSeries(at(stamps, T0 + 50_000, 600)).perMin).toBe(3);
    const later = eventSeries(at(stamps, T0 + 61_000, 600));
    expect(later.perMin).toBe(0);
    expect(later.quiet).toBe(true);
    expect(quietText(later, true)).toBe('quiet · last 1m ago'); // 64 s since the newest
  });

  test('every surface draws the newest cells of one array on one scale: at equal width the same bars', () => {
    const stamps = [T0 - 50_000, T0 - 49_000, T0 - 20_000, T0 - 4_000, T0 - 3_000, T0 - 2_000];
    const s = eventSeries(at(stamps, T0 + 500, 600));
    expect(s.cells).toHaveLength(SERIES_LEN);
    const wide = seriesSpark(s, 48).text;
    const band = seriesSpark(s, SPARK_CELLS).text;
    expect(wide.slice(-SPARK_CELLS)).toBe(band);
    expect(seriesSpark(s, 8).text).toBe(band.slice(-8));
    // one Health, one clock: a render clock passed beside the pulse's reading changes nothing
    expect(eventSeries(at(stamps, T0 + 500, 600), T0 + 9_999).cells).toEqual(s.cells);
  });

  test('the scale has a floor: one event is a short bar, never a full-height spike', () => {
    const s = eventSeries(at([T0 - 1_000], T0 + 500, 600));
    expect(s.peak).toBe(1);
    expect(s.scale).toBe(SERIES_FLOOR);
    const last = [...seriesSpark(s, SPARK_CELLS).text].at(-1)!;
    expect('▁▂▃'.includes(last)).toBe(true);
  });

  test('cells before the session began are blank, never a dot row or a measured zero', () => {
    const s = eventSeries(at([T0 - 2_000], T0 + 500, 9));
    expect(s.live).toBeLessThan(SPARK_CELLS);
    const sp = seriesSpark(s, SPARK_CELLS);
    expect(sp.text.startsWith(' '.repeat(SPARK_CELLS - s.live))).toBe(true);
    expect(sp.text).not.toContain('·');
    expect(sp.vals.filter((v) => v < 0)).toHaveLength(SPARK_CELLS - s.live);
  });

  test('a pulse with only its 15 s buckets gives the same rate as the raw stamps', () => {
    const stamps = [T0 - 31_000, T0 - 29_000, T0 - 2_000];
    const fromStamps = eventSeries(at(stamps, T0 + 500, 600));
    const cur = Math.floor((T0 + 500) / 15_000);
    const ev = new Array<number>(28).fill(0);
    for (const s of stamps) ev[27 - (cur - Math.floor(s / 15_000))]!++;
    const fromBuckets = eventSeries({ pulse: { events: ev, ctx: [], runs: [], at: T0 + 500 }, upSecs: 600 });
    expect(fromBuckets.total).toBe(fromStamps.total);
    expect(fromBuckets.perMin).toBe(fromStamps.perMin);
  });

  test('one wording of a window', () => {
    expect(SPARK_WINDOW).toBe('last 60s');
    expect(windowText(240)).toBe('last 4m');
    expect(windowText(260)).toBe('last 4m 20s');
    expect(windowText(35)).toBe('last 35s');
  });
});
