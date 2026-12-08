// gantt.ts: every row is exactly `width` cells, the bar is eighth-precise, and ASCII mode draws plain characters.
import { describe, expect, test } from 'claude-code/testing';
import { STATE_TOKEN, cells } from './atlas-ui';
import { ganttRow } from './gantt';

const o = { width: 10, t0: 0, nowMs: 1000 };
const text = (runs: { t: string }[]): string => runs.map((r) => r.t).join('');
const w = (runs: { t: string }[]): number => cells(text(runs));

describe('ganttRow', () => {
  test('a span that has not started is all blank, exactly width cells', () => {
    const r = ganttRow({ startMs: 2000, endMs: null, state: 'queued' }, o);
    expect(text(r)).toBe(' '.repeat(10));
    expect(w(r)).toBe(10);
  });
  test('a running span draws from its start to now', () => {
    const r = ganttRow({ startMs: 500, endMs: null, state: 'running' }, o);
    expect(text(r)).toBe('     █████');
    expect(w(r)).toBe(10);
    expect(r.find((x) => x.t.includes('█'))?.tone).toBe(STATE_TOKEN.running);
  });
  test('an ended span stops at its end and blanks the rest', () => {
    const r = ganttRow({ startMs: 200, endMs: 700, state: 'done' }, o);
    expect(text(r)).toBe('  █████   ');
    expect(w(r)).toBe(10);
    expect(r.find((x) => x.t.includes('█'))?.tone).toBe(STATE_TOKEN.done);
  });
  test('the end is eighth-precise', () => {
    // 0..0.35 of 10 cells = 3.5 cells: three full blocks and a half block.
    expect(text(ganttRow({ startMs: 0, endMs: 350, state: 'done' }, o))).toBe('███▌      ');
  });
  test('a start inside a cell uses a right-aligned block', () => {
    // starts at 3.5 cells: the right half of cell 3.
    expect(text(ganttRow({ startMs: 350, endMs: 600, state: 'done' }, o))).toBe('   ▐██    ');
  });
  test('a started span that has not lasted a tick is still visible', () => {
    const r = ganttRow({ startMs: 1000, endMs: null, state: 'running' }, o);
    expect(text(r).trim()).not.toBe('');
    expect(w(r)).toBe(10);
  });
  test('ASCII mode uses = and - only, same width', () => {
    const r = ganttRow({ startMs: 200, endMs: 730, state: 'done' }, { ...o, ascii: true });
    expect(text(r)).toBe('  =====-  ');
    expect(w(r)).toBe(10);
  });
  test('width holds for odd widths and a zero-length axis', () => {
    for (const width of [1, 7, 33]) {
      expect(w(ganttRow({ startMs: 0, endMs: null, state: 'running' }, { width, t0: 5, nowMs: 5 }))).toBe(width);
    }
    expect(ganttRow({ startMs: 0, endMs: null, state: 'running' }, { width: 0, t0: 0, nowMs: 1 })).toEqual([]);
  });
});
