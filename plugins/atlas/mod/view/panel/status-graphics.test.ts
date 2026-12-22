// The status tab's graphics: the TEAM sprite, the plan's per-task bar, the ACTIVITY braille chart, the TIMELINE gantt, the category colours, motion and ascii.
import { describe, expect, test } from 'claude-code/testing';
import { panelWorld } from '../../../contracts/panel-world';
import { cells, STATE_TOKEN, type Ui } from '../../design/atlas-ui';
import { CATEGORY_TOKEN } from '../../design/category';
import type { MotionCtx } from '../../motion/motion';
import { AGENT_ROWS } from './panel-rows-route';
import type { PanelLine, PanelModel, PanelWorker } from './panel-shared';
import { activityRows, callSeries, planSegments, timelineRows } from './status-graphics';
import { statusRows } from './status-tab';

const mocha: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const ascii: Ui = { theme: 'mocha', ascii: true, color: 'none' };
const NOW = 1_000_000;
const text = (l: PanelLine): string => l.runs.map((x) => x.t).join('');
const worker = (name: string, state: PanelWorker['state'], over: Partial<PanelWorker> = {}): PanelWorker => ({ name, role: 'implementer', state, detail: 'step', secs: 30, startMs: NOW - 40_000, ...over });
const still = (over: Partial<PanelModel> = {}, cols = 100, ui: Ui = mocha): PanelModel =>
  panelWorld('route', cols, ui, { rows: 60, now: NOW, run: { kind: 'working', secs: 60, startMs: NOW - 60_000, frame: 0 }, ...over });
/** A motion view whose every row changed state 50 ms ago (mid-transition); `settled` is one whose rows changed long ago. */
const motionAt = (now: number, settled = false): MotionCtx => ({ now, entry: () => ({ state: 'running', changed: settled ? now - 60_000 : now - 50, born: now - 60_000 }) });
// frames 100 ms apart: an odd frame is the beat
const ON = 1_100;
const OFF = 1_000;
const rowsOf = (m: PanelModel): PanelLine[] => statusRows(m, 0);
const BRAILLE = /[⠀-⣿]/;
const NON_ASCII = /[^\x20-\x7e]/;

describe('TEAM sprite', () => {
  const ws = [worker('alpha', 'running'), worker('beta', 'done', { endMs: NOW - 10_000 })];
  test('a wide pane draws the sprite chip after the name, on every agent row', () => {
    const rows = rowsOf(still({ workers: ws })).filter((l) => l.press?.kind === 'worker');
    expect(rows).toHaveLength(2);
    for (const l of rows) expect(l.runs.some((x) => x.bgHex !== undefined)).toBe(true);
  });
  test('a narrow pane drops the sprite and keeps the whole name', () => {
    const long = [worker('implementer-band-layout-xx', 'running')];
    const rows = rowsOf(still({ workers: long, todos: [] }, 40)).filter((l) => text(l).includes('implementer-band-layout-xx'));
    expect(rows).toHaveLength(1);
    expect(rows[0]!.runs.some((x) => x.bgHex !== undefined)).toBe(false);
  });
  test('the mood follows the state: a running and a failed agent wear different chips', () => {
    const rows = rowsOf(still({ workers: [worker('alpha', 'running'), worker('beta', 'failed')] })).filter((l) => /(alpha|beta)/.test(text(l)) && l.runs.some((x) => x.bgHex));
    const dotOf = (l: PanelLine): string | undefined => l.runs.find((x) => x.t.includes('●'))?.tone;
    expect(dotOf(rows[0]!)).not.toBe(dotOf(rows[1]!));
  });
  test('ascii: the chip has no non-ascii glyph', () => {
    const rows = rowsOf(still({ workers: ws }, 100, ascii)).filter((l) => /(alpha|beta)/.test(text(l)));
    for (const l of rows) expect(l.runs.filter((x) => x.bgHex).map((x) => x.t).join('')).not.toMatch(NON_ASCII);
  });
});

describe('PLAN bar', () => {
  const todos = [{ id: 'T1', state: 'done' }, { id: 'T2', state: 'running' }, { id: 'T3', state: 'failed' }, { id: 'T4', state: 'queued' }, { id: 'T5', state: 'blocked' }] as const;
  test('one segment per task, coloured by its state token', () => {
    const segs = planSegments({ ui: mocha }, todos);
    expect(segs.map((s) => s.tone)).toEqual(todos.map((t) => STATE_TOKEN[t.state]));
  });
  test('past the cap a segment stands for several tasks and shows the busiest', () => {
    const many = [...Array.from({ length: 20 }, (_, i) => ({ id: `D${i}`, state: 'done' as const })), { id: 'R', state: 'running' as const }];
    const segs = planSegments({ ui: mocha }, many, 7);
    expect(segs).toHaveLength(7);
    expect(segs.at(-1)!.tone).toBe(STATE_TOKEN.running);
  });
  test('the running segment turns on the beat, and stands still without a motion view (ATLAS_REDUCED_MOTION)', () => {
    const at = (motion?: MotionCtx): string => planSegments({ ui: mocha, motion }, todos).map((s) => s.t).join('');
    expect(at(motionAt(OFF))).not.toBe(at(motionAt(ON)));
    expect(at(motionAt(ON, true))).toBe(at()); // a settled row rests, whatever the frame
    expect(at(motionAt(OFF))).toBe(at()); // the off beat is the resting render
  });
  test('ascii draws plain characters', () => {
    expect(planSegments({ ui: ascii }, todos).map((s) => s.t).join('')).not.toMatch(NON_ASCII);
  });
});

describe('ACTIVITY chart', () => {
  const calls = Array.from({ length: 24 }, (_, i) => NOW - i * 2_000);
  test('callSeries bins the last minute, oldest first, and ignores older calls', () => {
    const s = callSeries([NOW, NOW - 59_000, NOW - 61_000], 60, NOW);
    expect(s).toHaveLength(60);
    expect(s.reduce((a, b) => a + b, 0)).toBe(2);
    expect(s.at(-1)).toBe(1);
    expect(s[0]).toBe(1);
  });
  test('braille rows sized to the data under the head, with the count and the window labelled (R7, round 5: 24 calls one a 2 s slot reach one braille row)', () => {
    const rows = activityRows(still({ workers: [worker('alpha', 'running', { calls })] }));
    expect(rows).toHaveLength(3); // head, one braille row (a peak of 1 per slot), the `-60s ... now` axis
    expect(text(rows.at(-1)!)).toMatch(/-60s +now/);
    expect(rows[0]!.runs.find((x) => x.t === 'ACTIVITY')!.tone).toBe('muted'); // R6 (round 5): the one header tone
    expect(text(rows[0]!)).toContain('24 calls');
    expect(BRAILLE.test(text(rows.at(-2)!))).toBe(true); // the baseline row
  });
  test('no samples: the section reads the dash and draws no chart or figure', () => {
    const rows = activityRows(still({ workers: [worker('alpha', 'running')] }));
    expect(rows.map(text).join('|')).toMatch(/^ ACTIVITY\|\s+—$/);
    expect(rows.some((l) => BRAILLE.test(text(l)))).toBe(false);
  });
  test('the newest column beats under a motion view and rests without one', () => {
    const w = [worker('alpha', 'running', { calls })];
    const lit = (m: PanelModel): boolean => activityRows(m).slice(1).some((l) => l.runs.some((x) => x.bold === true));
    expect(lit(still({ workers: w, motion: motionAt(ON), now: NOW }))).toBe(true);
    expect(lit(still({ workers: w, motion: motionAt(OFF), now: NOW }))).toBe(false);
    expect(lit(still({ workers: w, motion: motionAt(ON, true), now: NOW }))).toBe(false);
    expect(lit(still({ workers: w, now: NOW }))).toBe(false);
  });
  test('ascii: the chart is ascii only', () => {
    const rows = activityRows(still({ workers: [worker('alpha', 'running', { calls })] }, 80, ascii));
    expect(rows.map(text).join('')).not.toMatch(NON_ASCII);
  });
});

describe('TIMELINE gantt', () => {
  const ws = [worker('alpha', 'running'), worker('beta', 'done', { startMs: NOW - 55_000, endMs: NOW - 30_000 })];
  test('one bar per agent on one axis, the bar coloured by the state', () => {
    const rows = timelineRows(still({ workers: ws }));
    expect(text(rows[0]!)).toContain('TIMELINE');
    expect(rows[0]!.runs.find((x) => x.t === 'TIMELINE')!.tone).toBe('muted'); // R6 (round 5): the one header tone
    const bars = rows.slice(1, 3);
    expect(bars.map((l) => text(l).trim().split(/\s/)[0])).toEqual(['alpha', 'beta']);
    expect(bars[0]!.runs.some((x) => x.tone === STATE_TOKEN.running)).toBe(true);
    expect(bars[1]!.runs.some((x) => x.tone === STATE_TOKEN.done)).toBe(true);
    expect(text(rows[3]!)).toMatch(/0:00 +1:00$/);
  });
  test('at most AGENT_ROWS agents, then +N more', () => {
    const many = Array.from({ length: AGENT_ROWS + 2 }, (_, i) => worker(`agent-${i}`, 'running'));
    const rows = timelineRows(still({ workers: many }));
    expect(rows.filter((l) => /agent-\d/.test(text(l)))).toHaveLength(AGENT_ROWS);
    expect(text(rows.at(-1)!)).toContain('+2 more');
  });
  test('an agent with no start time has no bar; none at all draws no section', () => {
    expect(timelineRows(still({ workers: [worker('alpha', 'queued', { startMs: undefined })] }))).toEqual([]);
  });
  test('the running bar turns bold on the beat only under a motion view', () => {
    const bold = (m: PanelModel): boolean => timelineRows(m)[1]!.runs.some((x) => x.bold === true);
    expect(bold(still({ workers: ws, motion: motionAt(ON), now: NOW }))).toBe(true);
    expect(bold(still({ workers: ws, now: NOW }))).toBe(false);
  });
});

describe('every new row is exactly the pane width, in both glyph sets', () => {
  const calls = Array.from({ length: 24 }, (_, i) => NOW - i * 2_000);
  const ws = [worker('alpha', 'running', { calls }), worker('beta', 'done', { startMs: NOW - 55_000, endMs: NOW - 30_000, calls })];
  for (const ui of [mocha, ascii]) {
    for (const cols of [24, 40, 62, 100, 140]) {
      test(`${ui.ascii ? 'ascii' : 'unicode'} at ${cols}`, () => {
        const m = still({ workers: ws }, cols, ui);
        const section = [...activityRows(m), ...timelineRows(m)];
        const bars = timelineRows(m).slice(0, -1).filter((x) => /alpha|beta/.test(text(x)));
        expect(section.length).toBeGreaterThan(0);
        expect(section.map((l) => cells(text(l))).filter((w) => w > cols - 1)).toEqual([]);
        expect(bars.map((l) => cells(text(l))).filter((w) => w !== cols - 1)).toEqual([]);
        expect(ui.ascii ? section.map(text).filter((t) => NON_ASCII.test(t)) : []).toEqual([]);
      });
    }
  }
});

describe('category colours', () => {
  test('the section heads wear one header tone (R6, round 5: colour is for state values, never labels); the phase rail keeps the phase colour', () => {
    const m = still({ workers: [worker('alpha', 'running')], phases: ['a', 'b', 'c'], phase: 'b', entered: ['a', 'b'] });
    const head = (title: string): string | undefined => rowsOf(m).find((l) => text(l).startsWith(` ${title}`))?.runs.find((x) => x.t === title)?.tone;
    for (const t of ['PHASE', 'PLAN', 'TEAM', 'ACTIVITY']) expect([t, head(t)]).toEqual([t, 'muted']);
    const rail = rowsOf(m).find((l) => /^ [●◉○◐◓◑◒]/.test(text(l)))!;
    expect(rail.runs.filter((x) => /[●◉◐◓◑◒]/.test(x.t)).map((x) => x.tone)).toEqual([CATEGORY_TOKEN.phase, CATEGORY_TOKEN.phase]); // G7 (round 8): the current step turns the one spinner, in the phase colour
  });
  test('a short pane gives up ACTIVITY and TIMELINE before the lists', () => {
    const m = still({ workers: [worker('alpha', 'running')] });
    const tall = rowsOf(m).map(text).join('\n');
    expect(tall).toContain('ACTIVITY');
    const gfx = activityRows(m).length + 1 + timelineRows(m).length + 1;
    const noTimeline = statusRows(m, rowsOf(m).length - 1).map(text).join('\n');
    expect(noTimeline).toContain('ACTIVITY');
    expect(noTimeline).not.toContain('TIMELINE');
    const short = statusRows(m, rowsOf(m).length - gfx).map(text).join('\n');
    expect(short).not.toContain('ACTIVITY');
    expect(short).toContain('TEAM');
  });
});
