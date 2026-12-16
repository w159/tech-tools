// chart-encoding.test.ts: R038: the ACTIVITY chart names its prev marker whenever one is drawn, however few earlier minutes there are.
import { describe, expect, test } from 'claude-code/testing';
import { frameKit, statusActivityRows } from './status-frame';
import { uiFromEnv, type Run, type Ui } from '../../design/atlas-ui';
import type { Health } from '../../data/idle-health';
const ui: Ui = { ...uiFromEnv({}), color: 'truecolor' };
const text = (rows: readonly (readonly Run[])[]): string[] => rows.map((r) => r.map((x) => x.t).join('').trimEnd());
const at = 1_800_000_000_000;
// upSecs 130: a 3 minute window, so it starts at minute floor(at / 60000) - 3; `n` earlier minutes fill the columns left of it (3 is the least a chart draws)
const health = (n: number): Health => {
  const first = Math.floor(at / 60_000) - 3;
  return {
    gates: { total: 0, green: 0, checks: [] }, version: '1', branch: 'main', team: 'off', upSecs: 130, ctxPct: 1, tokens: 1, window: 1,
    hooks: { total: 3, byLabel: [], lastEventSecs: 2, recent: [] },
    pulse: { events: [0, 1, 2, 0, 3, 1, 0, 2, 4, 1, 0, 1], ctx: [], runs: [], at },
    hist: { runs: [], minutes: Array.from({ length: n }, (_, j) => ({ m: first - n + j, n: 2 })) },
  } as unknown as Health;
};
describe('R038: the prev marker is always named', () => {
  for (const n of [3, 4, 5, 8]) {
    test(`${n} earlier minutes: the chart says which side is prev`, () => {
      const rows = text(statusActivityRows(frameKit(ui, 46), health(n), 3));
      const all = rows.join('\n');
      expect(all, all).toMatch(/│/);
      expect(all, all).toMatch(/prev/);
    });
  }
});
