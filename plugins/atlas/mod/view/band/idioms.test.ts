// R035 first slice: a band row carries at most one control idiom, a chip or a `›` suffix. The `▸` in the rich phase ribbon marks the active phase
// (golden-pinned, band_120_rich), so it is not counted here; a `▸` toggle beside the brand chip is the remaining part of the item.
import { describe, expect, test } from 'claude-code/testing';
import { worldModel } from '../../../contracts/band-world';
import { chipCount, runsString, type Ui } from '../../design/atlas-ui';
import { bandLines } from './mission-layout';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const idiomCount = (runs: Parameters<typeof runsString>[0]): number => chipCount(runs) + (runsString(runs).includes('›') ? 1 : 0);

describe('band control idioms', () => {
  for (const [cols, rich] of [[150, true], [120, true], [120, false], [110, false], [80, false], [60, false], [40, false]] as const) {
    test(`${cols}${rich ? ' rich' : ''}: every row has at most one control idiom`, () => {
      for (const l of bandLines(worldModel(cols, ui, { rich, maxRows: rich ? 3 : 1 }))) expect([runsString(l.runs), idiomCount(l.runs) <= 1]).toEqual([runsString(l.runs), true]);
    });
  }
  test('the counter flags a row that stacks a chip and a suffix', () => {
    expect(idiomCount([{ t: 'x ›', tone: 'text' }, { t: 'ATLAS', tone: 'text', chip: true }] as never)).toBe(2);
  });
});
