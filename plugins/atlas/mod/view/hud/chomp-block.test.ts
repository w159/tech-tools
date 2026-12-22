// The lane block: todos as food, the lead lane, the swallow, the clock and the 3 s exit; pure in (rows, todos, ends, now).
import { describe, expect, test } from 'claude-code/testing';
import { cells, runsString, type Ui } from '../../design/atlas-ui';
import { FRAME_MS } from '../band/band-motion';
import { blockLanes, blockLeaveEnd, blockRows, LEAVE_MS, type BlockIn } from './chomp-block';
import type { AgentRow, TodoRow } from './hud-model';
import { hudLines, hudWantRows, type HudAgent } from './hud';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const agent = (name: string, over: Partial<AgentRow> = {}): AgentRow => ({ name, state: 'running', model: 'sonnet', tasks: [], tool: '', ctx: null, focus: false, elapsed: '0:07', ...over });
const todo = (label: string, over: Partial<TodoRow> = {}): TodoRow => ({ label, id: label, state: 'running', detail: '', focus: false, ...over });
const block = (over: Partial<BlockIn> = {}): BlockIn => ({ agents: [], todos: [], ends: new Map(), now: 100_000, working: false, ...over });
const draw = (i: BlockIn, cols = 100, maxRows = 9): string[] => blockRows(i, { cols, maxRows, ui }).map((r) => runsString(r));
const laneOf = (rows: string[], name: string): string => rows.find((r) => r.startsWith(name))!;

describe('todos as food', () => {
  test('an open todo is a label in its owner lane, not in another', () => {
    const lanes = blockLanes(block({ agents: [agent('alpha'), agent('beta')], todos: [todo('wire the gate', { owner: 'alpha' })] }));
    expect(lanes.find((l) => l.row.name === 'alpha')!.foods).toContain('wire the gate');
    expect(lanes.find((l) => l.row.name === 'beta')!.foods).not.toContain('wire the gate');
  });
  test('the owner lane draws the label as a beetle on its track', () => {
    const lane = Array.from({ length: 60 }, (_, f) => laneOf(draw(block({ now: f * FRAME_MS, agents: [agent('alpha')], todos: [todo('wire the gate', { owner: 'alpha' })] })), 'alpha'));
    expect(lane.some((r) => r.includes('wire the gate'))).toBe(true);
  });
  test('an unowned todo, and one owned by lead, go to a lead lane that comes first', () => {
    const lanes = blockLanes(block({ agents: [agent('alpha')], todos: [todo('update docs'), todo('merge', { owner: 'lead' })] }));
    expect(lanes.map((l) => l.row.name)).toEqual(['lead', 'alpha']);
    expect(lanes[0]!.foods).toEqual(['update docs', 'merge']);
  });
  test('an owner no lane has falls to the lead lane', () => {
    expect(blockLanes(block({ todos: [todo('orphan', { owner: 'gone' })] }))[0]!.row.name).toBe('lead');
  });
  test('no lead lane when nothing is open; H5 (round 9): a turn that only works is the band head\'s, so no lane row comes and goes under the band', () => {
    expect(blockLanes(block())).toHaveLength(0);
    expect(draw(block())).toEqual([]);
    expect(blockLanes(block({ working: true }))).toHaveLength(0);
    expect(blockLanes(block({ working: true, leadNote: 'waiting: Bash' }))).toHaveLength(1); // something of its own to show: the lane stays
  });
});

describe('the swallow', () => {
  const NOW = 100_000;
  const done = (ageMs: number): BlockIn => block({ now: NOW, agents: [agent('alpha')], todos: [todo('wire the gate', { owner: 'alpha', state: 'done', doneAt: NOW - ageMs })] });
  test('a todo that just completed is visible at the mouth', () => {
    expect(laneOf(draw(done(0)), 'alpha')).toContain('wire the gate');
  });
  test('it is eaten letter by letter and then gone', () => {
    const seen = [0, 5, 10, 14, 20, 24, 28].map((k) => laneOf(draw(done(k * FRAME_MS)), 'alpha'));
    expect(seen[0]).toContain('wire the gate');
    expect(seen.some((r) => r.includes('the gate') && !r.includes('wire'))).toBe(true);
    expect(laneOf(draw(done(40 * FRAME_MS)), 'alpha')).not.toContain('gate');
  });
  test('it never stays on the track as open food', () => {
    expect(blockLanes(done(0))[0]!.foods).not.toContain('wire the gate');
  });
  test('a todo that is not passed in (cancelled or dropped) is never drawn', () => {
    expect(laneOf(draw(block({ agents: [agent('alpha')] })), 'alpha')).not.toContain('wire the gate');
  });
  test('an old completion is not eaten', () => {
    expect(blockLanes(done(30_000))[0]!.eaten).toHaveLength(1); // the lane keeps the stamp
    expect(laneOf(draw(done(30_000)), 'alpha')).not.toContain('gate');
  });
});

describe('the clock', () => {
  test('every lane shows its time right after the mark, in 7 cells, and the head stays put', () => {
    const rows = draw(block({ agents: [agent('alpha', { elapsed: '0:07' }), agent('beta', { elapsed: '12:03' }), agent('gamma', { elapsed: '-' })], todos: [todo('x', { owner: 'alpha' })] }));
    const lead = rows.filter((r) => r.includes('▕'));
    expect(lead).toHaveLength(3);
    expect(new Set(lead.map((r) => r.indexOf('▕'))).size).toBe(1);
    expect(laneOf(rows, 'alpha')).toContain(' 0:07 ');
    expect(laneOf(rows, 'beta')).toContain(' 12:03 ');
  });
  test('a finished lane keeps its final time', () => {
    const rows = draw(block({ agents: [agent('alpha', { state: 'done', elapsed: '0:41', tool: 'mapped it' })], ends: new Map([['alpha', 99_000]]) }));
    expect(rows[0]).toContain('0:41');
  });
});

describe('leaving', () => {
  const END = 100_000;
  for (const state of ['done', 'failed'] as const) {
    const i = (now: number): BlockIn => block({ now, agents: [agent('alpha', { state, tool: state === 'done' ? 'all good' : 'exit 1' }), agent('beta')], ends: new Map([['alpha', END]]) });
    test(`a ${state} lane shows its end at end + 2 s and is gone at end + 4 s`, () => {
      expect(draw(i(END + 2000))).toHaveLength(2);
      expect(laneOf(draw(i(END + 2000)), 'alpha')).toContain(state === 'done' ? '◡' : '✕');
      expect(draw(i(END + 4000))).toHaveLength(1);
      expect(draw(i(END + LEAVE_MS))).toHaveLength(1); // exactly 3 s: gone
    });
  }
  test('the host repaint is armed for the end of the earliest lingering lane', () => {
    const i = block({ now: 101_000, agents: [agent('alpha', { state: 'done' })], ends: new Map([['alpha', 100_000]]) });
    expect(blockLeaveEnd(i)).toBe(100_000 + LEAVE_MS + 1);
    expect(blockLeaveEnd(block({ agents: [agent('alpha')] }))).toBeUndefined();
  });
});

describe('shape', () => {
  const i = block({ working: true, agents: [agent('alpha-implementer'), agent('beta', { state: 'failed', tool: 'exit 1' })], todos: [todo('a long todo label that is cut', { owner: 'alpha-implementer' }), todo('unowned work')], ends: new Map([['beta', 99_000]]) });
  test('no row is wider than cols at 60, 100 and 160, and each lane keeps its clock and head', () => {
    for (const cols of [60, 100, 160]) for (const f of [0, 9, 80, 301]) for (const r of blockRows({ ...i, now: 100_000 + f * FRAME_MS }, { cols, maxRows: 9, ui })) {
      const s = runsString(r);
      expect([cols, f, cells(s) <= cols]).toEqual([cols, f, true]);
      expect(s).toContain('▕');
      expect(s).toMatch(/\d:\d\d|-/);
    }
  });
  test('one row per lane and deterministic', () => {
    expect(draw(i)).toHaveLength(3);
    expect(draw(i)).toEqual(draw(i));
  });
});

describe('the HUD with lanes on', () => {
  const NOW = 5_000_000;
  const worker = (name: string): HudAgent => ({ name, role: 'implementer', state: 'working', ui: 'running', model: 'sonnet', startedAt: NOW - 8000, since: NOW - 8000, lastTool: 'Read' });
  const plan = [{ id: 'T1', content: 'wire the gate', status: 'in_progress', owner: 'alpha' }, { id: 'T2', content: 'update docs', status: 'pending' }, { id: 'T3', content: 'dropped idea', status: 'cancelled' }];
  const input = { todos: plan, agents: [worker('alpha')] } as never;
  const lines = (agentsView?: 'chomp') => hudLines(input, { cols: 100, maxRows: 12, ui, now: NOW, clock: NOW, ...(agentsView ? { agentsView } : {}) }).map((r) => runsString(r));
  test('lanes replace the TODO tree and the SUBAGENTS table: only lanes, no titles', () => {
    const rows = lines('chomp');
    expect(rows).toHaveLength(2); // lead (T2) + alpha
    const all = rows.join('\n');
    for (const word of ['TODO', 'SUBAGENTS', 'more todos', 'dropped idea']) expect(all).not.toContain(word);
    expect(rows.every((r) => r.includes('▕'))).toBe(true);
  });
  test('the wanted rows equal the lanes', () => {
    expect(hudWantRows(input, 100, NOW, 'chomp')).toBe(2);
  });
  test('table mode still draws the TODO tree and the SUBAGENTS table', () => {
    const all = lines().join('\n');
    expect(all).toContain('SUBAGENTS');
    expect(all).not.toContain('▕');
  });
  test('nothing open and nothing working draws nothing', () => {
    expect(hudLines({ todos: [], agents: [] }, { cols: 100, maxRows: 12, ui, now: NOW, clock: NOW, agentsView: 'chomp' })).toEqual([]);
  });
});
