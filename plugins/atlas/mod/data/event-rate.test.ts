// F2 (round 7): one event series, one window. The band, the health columns, the side panel and the health tab all draw `eventRate`: 15 s buckets anchored to the clock,
// one per-minute figure, a peak that is never below it, and a window that never claims more than the session has lived.
import { describe, expect, test } from 'claude-code/testing';
import type { Health } from './idle-health';
import { eventRate, perMinText, rateSpark, RATE_BUCKET_S, RATE_CELLS, windowText } from './metrics';

const T0 = 4_000_000_000_000 - (4_000_000_000_000 % 15_000); // a bucket edge
const at = (stamps: number[], nowMs: number, upSecs?: number): Pick<Health, 'pulse' | 'upSecs'> => ({ pulse: { events: [], ctx: [], runs: [], stamps, at: nowMs }, ...(upSecs !== undefined ? { upSecs } : {}) });

describe('F2: one series, one window', () => {
  test('past buckets never re-bin as the clock moves inside a bucket', () => {
    const stamps = [T0 - 40_000, T0 - 31_000, T0 - 29_000, T0 - 2_000, T0 + 1_000];
    const seen = new Set<string>();
    for (let dt = 1_000; dt < 15_000; dt += 997) seen.add(eventRate(at(stamps, T0 + dt, 600), T0 + dt).cells.join(','));
    expect(seen.size).toBe(1);
  });

  test('the peak is a per-minute figure and never below the current one', () => {
    // six events in the last 20 s: the current minute holds six; old buckets two
    const stamps = [T0 - 100_000, T0 - 99_000, ...[1, 2, 3, 4, 5, 6].map((k) => T0 - k * 3_000)];
    const r = eventRate(at(stamps, T0 + 500, 600), T0 + 500);
    expect(r.perMin).toBe(6);
    expect(r.peak).toBeGreaterThanOrEqual(r.perMin);
    expect(r.peak).toBe(6);
    expect(r.cells).toHaveLength(RATE_CELLS);
    expect(perMinText(r.perMin)).toBe('6/min');
  });

  test('a busy minute that slid out of the newest minute stays the peak while it is in the window', () => {
    const stamps = [1, 2, 3, 4, 5, 6, 7].map((k) => T0 - 70_000 - k * 1_000);
    const r = eventRate(at(stamps, T0 + 500, 600), T0 + 500);
    expect(r.perMin).toBe(0);
    expect(r.peak).toBe(7);
  });

  test('the window never claims more than the session has lived, and the cells before it are dots, never a measured zero', () => {
    // G7 (round 8): a 30 s session fills the cells with 2 s buckets (fillBucket): no dots, a window inside the session's age
    const filled = eventRate(at([T0 - 5_000], T0 + 500, 30), T0 + 500);
    expect(filled.bucketS).toBe(2);
    expect(filled.windowSecs).toBe(RATE_CELLS * 2);
    expect(filled.windowSecs).toBeLessThanOrEqual(30);
    expect(rateSpark(filled)).not.toContain('·');
    // a session younger than the cells (5 s at 1 s a cell): the time before it started stays dots
    const r = eventRate(at([T0 - 2_000], T0 + 500, 5), T0 + 500);
    expect(r.windowSecs).toBe(5);
    expect(windowText(r.windowSecs)).toBe('last 5s');
    expect(r.live).toBeLessThan(RATE_CELLS);
    const spark = rateSpark(r);
    expect([...spark]).toHaveLength(RATE_CELLS);
    expect(spark.startsWith('·'.repeat(RATE_CELLS - r.live))).toBe(true);
    expect(spark.replace(/·/g, '').length).toBe(r.live);
    // a long session: the whole window, in minutes
    expect(windowText(eventRate(at([], T0, 3_600), T0).windowSecs)).toBe(`last ${(RATE_CELLS * RATE_BUCKET_S) / 60}m`);
  });

  test('a pulse with only its own 15 s buckets gives the same cells as the raw stamps', () => {
    const stamps = [T0 - 31_000, T0 - 29_000, T0 - 2_000];
    const fromStamps = eventRate(at(stamps, T0 + 500, 600), T0 + 500);
    const cur = Math.floor((T0 + 500) / 15_000);
    const ev = new Array<number>(28).fill(0);
    for (const s of stamps) ev[27 - (cur - Math.floor(s / 15_000))]!++;
    const fromBuckets = eventRate({ pulse: { events: ev, ctx: [], runs: [], at: T0 + 500 }, upSecs: 600 }, T0 + 500);
    expect(fromBuckets.cells).toEqual(fromStamps.cells);
    expect(fromBuckets.perMin).toBe(fromStamps.perMin);
  });
});
