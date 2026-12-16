// R046: a blocked band keeps its reason (`stop refused`, `N failed`) beside the run clock at 110 columns and below, never a bare `blocked 0:48`.
import { describe, expect, test } from 'claude-code/testing';
import type { Ui } from '../../design/atlas-ui';
import { bandLines, runsText, type MissionModel } from '../band/mission-layout';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const mission = (over: Partial<MissionModel>): MissionModel => ({ cols: 110, maxRows: 12, tick: 0, project: 'p', phases: ['plan', 'build', 'verify'], phase: 'verify', done: 5, total: 5, workers: [], checks: null, ui, ranSecs: 48, ...over });
const band = (over: Partial<MissionModel>): string => runsText(bandLines(mission(over))[0]!.runs);
const tally = (failed: number) => ({ running: 0, blocked: 0, failed, waiting: 0, queued: 0, done: 2 });

describe('R046: the blocked reason survives at 110 columns', () => {
  for (const bar of [false, true]) for (const cols of [110, 100]) {
    test(`bar=${bar} ${cols} cols: stop refused beside 0:48`, () => {
      expect(band({ cols, bar, stopGates: ['1 todo open'], tally: tally(0) })).toContain('blocked · stop refused 0:48');
    });
    test(`bar=${bar} ${cols} cols: 1 failed beside 0:48`, () => {
      expect(band({ cols, bar, tally: tally(1) })).toContain('blocked · 1 failed 0:48');
    });
  }
});
