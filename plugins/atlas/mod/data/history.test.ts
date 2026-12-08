import { expect, test } from 'claude-code/testing';
import type { EngineInterface } from 'claude-code';
import { flushHistory, loadHistory, mergeHistory, noteHistoryRun, resetHistory, emptyHistory } from './history';

const MIN = 60_000;
let writes = 0;
const $ = { fs: { exists: async () => true, read: async () => JSON.stringify({ v: 1, runs: [], lat: {}, min: [{ m: 0, n: 3 }, { m: 50, n: 2 }], ctx: null, gates: [] }), write: async () => { writes += 1; } } } as unknown as EngineInterface;

async function fresh(): Promise<void> {
  writes = 0;
  resetHistory(0);
  await loadHistory($, '/r', 0);
}

test('at rest: 0 history writes over 10 simulated minutes, even while old minutes age out', async () => {
  await fresh();
  await flushHistory($, '/r', 55 * MIN, true); // a real change (forced at turn end)
  expect(writes).toBe(1);
  for (let t = 55 * MIN; t <= 65 * MIN; t += 10_000) await flushHistory($, '/r', t);
  expect(writes).toBe(1);
});

test('a real change still writes', async () => {
  await fresh();
  await flushHistory($, '/r', 55 * MIN, true);
  noteHistoryRun({ secs: 5, ok: true, tools: 1, at: 56 * MIN });
  await flushHistory($, '/r', 57 * MIN);
  expect(writes).toBe(2);
});

test('mergeHistory keeps another session\'s runs and the larger minute count; ours wins the rings', () => {
  const ours = { ...emptyHistory(), runs: [{ secs: 1, ok: true, tools: 1, at: 10 }], min: [{ m: 5, n: 2 }], lat: { a: [1] } };
  const disk = { ...emptyHistory(), runs: [{ secs: 2, ok: false, tools: 2, at: 5 }, { secs: 1, ok: true, tools: 1, at: 10 }], min: [{ m: 5, n: 7 }, { m: 4, n: 1 }], lat: { a: [9], b: [3] } };
  const m = mergeHistory(ours, disk);
  expect(m.runs.map((r) => r.at)).toEqual([5, 10]);
  expect(m.min).toEqual([{ m: 4, n: 1 }, { m: 5, n: 7 }]);
  expect(m.lat).toEqual({ a: [1], b: [3] });
});

test('a flush writes the merge with what is on disk', async () => {
  let written = '';
  const disk = JSON.stringify({ v: 1, runs: [{ secs: 3, ok: true, tools: 0, at: 1 }], lat: {}, min: [], ctx: null, gates: [] });
  const $2 = { fs: { exists: async () => true, read: async () => disk, write: async (_p: string, t: string) => { written = t; } } } as unknown as EngineInterface;
  resetHistory(0);
  noteHistoryRun({ secs: 5, ok: true, tools: 1, at: 2 });
  await flushHistory($2, '/r', 55 * MIN, true);
  expect(JSON.parse(written).runs.map((r: { at: number }) => r.at)).toEqual([1, 2]);
});
