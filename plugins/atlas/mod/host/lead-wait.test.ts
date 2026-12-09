// The lead never looks idle while a background task it started runs or the Stop gate is open: the lead lane keeps its `waiting:` / `gate open:` beetle and the band's tick keeps working.
import { describe, expect, test } from 'claude-code/testing';
import { runsString, type Ui } from '../design/atlas-ui';
import { endBackground, leadWaitNote, noteBackground, BG_DEFAULT_MS, type BgTask } from '../data/background';
import { notifiedEnds } from '../data/live';
import type { LiveSnapshot } from '../orchestra-types';
import { blockLanes, blockRows, type BlockIn } from '../view/hud/chomp-block';
import { gateOpenOf } from './poll';
import { isWorkingNow } from './frame';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const NOW = 1_800_000_000_000;
const idle = { now: NOW, todos: [], squad: [], members: [], activity: { lead: { mood: 'idle' } } } as unknown as LiveSnapshot;
const block = (over: Partial<BlockIn> = {}): BlockIn => ({ agents: [], todos: [], ends: new Map(), now: NOW, working: false, ...over });
const drawn = (i: BlockIn): string[] => blockRows(i, { cols: 100, maxRows: 9, ui }).map((r) => runsString(r));
const started = (): BgTask[] => noteBackground([], 'Bash', { command: 'scripts/gate.sh full', run_in_background: true }, 'Command running in background with ID: bx7k2f9a. Output is being written to: /tmp/x', NOW);
const gate = gateOpenOf(JSON.stringify({ sessions: { s1: { blocked: true, letters: ['i', 't'], at: 1 } } }), 's1', NOW);

describe('background task tracking', () => {
  test('the three host result texts start a task; other results do not', () => {
    expect(started().map((t) => [t.id, t.label])).toEqual([['bx7k2f9a', 'Bash gate.sh full']]);
    expect(noteBackground([], 'Monitor', {}, 'Monitor started (task b12ab, timeout 300000ms)', NOW)[0]?.id).toBe('b12ab');
    expect(noteBackground([], 'Bash', {}, 'Command was moved to the background as task t9', NOW)[0]?.id).toBe('t9');
    expect(noteBackground([], 'Bash', { command: 'ls' }, 'a.txt b.txt', NOW)).toEqual([]);
  });
  test('it ends on its id, and by its own timeout or the default cap', () => {
    expect(endBackground(started(), ['bx7k2f9a'])).toEqual([]);
    expect(endBackground(started(), ['other'])).toHaveLength(1);
    expect(leadWaitNote(started(), null, NOW + BG_DEFAULT_MS + 1)).toBe('');
    expect(noteBackground([], 'Monitor', { timeout_ms: 5_000 }, 'Monitor started (task m1', NOW)[0]?.until).toBe(NOW + 5_000);
  });
  test('a task with no timeout of its own shows at 90 min and is gone after 2 h', () => {
    const t = noteBackground([], 'Bash', { command: 'sleep 9999', run_in_background: true }, 'Command running in background with ID: lng1', NOW);
    expect(leadWaitNote(t, null, NOW + 90 * 60_000)).toBe('waiting: Bash sleep 9999');
    expect(leadWaitNote(t, null, NOW + 2 * 60 * 60_000 + 1)).toBe('');
  });
  test('a Monitor that expires is cleared by its own timeout cap', () => {
    const m = noteBackground([], 'Monitor', { timeout_ms: 1_800_000 }, 'Monitor started (task mon1, timeout 1800000ms)', NOW);
    expect(leadWaitNote(m, null, NOW + 1_800_000 - 1)).toBe('waiting: Monitor');
    expect(leadWaitNote(m, null, NOW + 1_800_000 + 1)).toBe('');
  });
  test('only a blocked verdict of this session with letters opens the gate', () => {
    expect(gate?.letters).toEqual(['i', 't']);
    expect(gateOpenOf(JSON.stringify({ sessions: { s1: { blocked: false, letters: [] } } }), 's1', NOW)).toBeNull();
    expect(gateOpenOf(JSON.stringify({ sessions: {} }), 's1', NOW)).toBeNull();
    expect(gateOpenOf('not json', 's1', NOW)).toBeNull();
  });
});

describe('notifiedEnds', () => {
  const event = '<task-notification><task-id>mon1</task-id><event>line</event></task-notification>';
  const done = (id: string): string => `<task-notification><task-id>${id}</task-id><status>completed</status></task-notification>`;
  test('a Monitor event notification (no status) ends nothing', () => {
    expect(notifiedEnds(event)).toEqual([]);
  });
  test('an event followed by a completion ends only the completed id', () => {
    expect(notifiedEnds(`${event}\n${done('bash2')}`)).toEqual([{ id: 'bash2', outcome: 'done' }]);
  });
  test('two completions end both, with or without the closing tag', () => {
    expect(notifiedEnds(`${done('a1')}\n${done('b2')}`).map((e) => e.id)).toEqual(['a1', 'b2']);
    expect(notifiedEnds('<task-id>c3</task-id><status>failed</status>')).toEqual([{ id: 'c3', outcome: 'failed' }]);
  });
});

describe('the lead lane while the lead waits', () => {
  test('(a) a background task with no tool in flight keeps the lead lane with its waiting label', () => {
    const note = leadWaitNote(started(), null, NOW);
    expect(note).toBe('waiting: Bash gate.sh full');
    const lanes = blockLanes(block({ leadNote: note }));
    expect(lanes.map((l) => l.row.name)).toEqual(['lead']);
    expect(lanes[0]!.foods).toEqual([note]);
    expect(drawn(block({ leadNote: note })).some((r) => r.startsWith('lead'))).toBe(true);
  });
  test('(b) a blocked Stop verdict keeps the lane with `gate open:` and the letters', () => {
    const note = leadWaitNote([], gate, NOW);
    expect(note).toBe('gate open: (i)(t)');
    expect(blockLanes(block({ leadNote: note }))[0]!.foods).toEqual([note]);
  });
  test('(c) both cleared: the block empties as before', () => {
    const note = leadWaitNote(endBackground(started(), ['bx7k2f9a']), null, NOW);
    expect(note).toBe('');
    expect(blockLanes(block())).toEqual([]);
    expect(drawn(block())).toEqual([]);
  });
});

describe('isWorkingNow', () => {
  test('(d) true for a background task and for an open gate, false once both clear, with the host idle and no tool in flight', () => {
    expect(isWorkingNow(idle, false, true, leadWaitNote(started(), null, NOW) !== '')).toBe(true);
    expect(isWorkingNow(idle, false, true, leadWaitNote([], gate, NOW) !== '')).toBe(true);
    expect(isWorkingNow(idle, false, true, leadWaitNote([], null, NOW) !== '')).toBe(false);
  });
});
