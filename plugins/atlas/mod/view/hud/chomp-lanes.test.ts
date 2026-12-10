// Chomp-bot lanes: exactly one text row per agent, pure in (rows, cols, maxRows, ui, now).
import { describe, expect, test } from 'claude-code/testing';
import { cells, runsString, type Ui } from '../../design/atlas-ui';
import { FRAME_MS } from '../band/band-motion';
import type { AgentRow } from './hud-model';
import { chompLanes, foodsOf, laneName } from './chomp-lanes';
import { hudLines, type HudAgent } from './hud';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const agent = (name: string, over: Partial<AgentRow> = {}): AgentRow => ({ name, state: 'running', model: 'sonnet', tasks: [], tool: 'read', ctx: null, focus: false, action: 'read alpha.py', ...over });
const three = [agent('atlas:implementer'), agent('beta-scout', { action: 'grep beta_sum' }), agent('gamma-check', { action: 'run tests' })];
const text = (rows: ReturnType<typeof chompLanes>): string[] => rows.map((r) => runsString(r));
const at = (f: number) => f * FRAME_MS;
const BRAILLE = /[⠀-⣿]/;
const LEAD = 23; // name (12), space, mark, space, clock (7), space
const HEAD = 5;
const FIELD = LEAD + HEAD + 1; // the first cell of the food track, right at the mouth
const MENU = 'Read hud.ts';
/** One running agent eating a single known label: the lane row at frame `f`. */
const eat = (f: number, cols = 100): string => text(chompLanes([agent('implementer')], { cols, maxRows: 1, ui, now: at(f), foods: () => [MENU] }))[0]!;

describe('agent names are never cut at the tail', () => {
  const five = [1, 2, 3, 4, 5].map((n) => agent(`explorer-audit-read-p0${n}`, { persona: 'explorer' }));
  test('five long sibling names show pairwise different names with their p0N tail, within cols, at 80, 100 and 140', () => {
    for (const cols of [80, 100, 140]) {
      const out = text(chompLanes(five, { cols, maxRows: 5, ui, now: at(9) }));
      expect(out).toHaveLength(5);
      for (const [i, row] of out.entries()) {
        const tails = [1, 2, 3, 4, 5].filter((n) => row.includes(`p0${n}`));
        expect([cols, i, tails]).toEqual([cols, i, [i + 1]]); // its own tail and no sibling's
        expect([cols, i, cells(row) <= cols]).toEqual([cols, i, true]);
      }
    }
  });
});

describe('chompLanes layout', () => {
  test('exactly one row per agent in every state, each name once', () => {
    const states = [agent('a-run'), agent('b-think', { tool: '', action: '', task: '' }), agent('c-done', { state: 'done', tool: 'mapped 4 paths' }), agent('d-fail', { state: 'failed', tool: 'exit 1' }), agent('e-queue', { state: 'queued', tool: '', action: '' })];
    const out = text(chompLanes(states, { cols: 100, maxRows: 9, ui, now: at(3) }));
    expect(out).toHaveLength(5);
    for (const [i, n] of ['a-run', 'b-think', 'c-done', 'd-fail', 'e-queue'].entries()) expect(out[i]).toContain(n);
  });
  test('maxRows caps the lanes', () => {
    expect(chompLanes(three, { cols: 100, maxRows: 2, ui, now: at(3) })).toHaveLength(2);
  });
  test('an `atlas:` prefix is stripped and a long name is cut to 12 cells', () => {
    expect(laneName({ name: 'atlas:explorer' })).toBe('explorer');
    expect(cells(laneName({ name: 'a-very-long-agent-name-indeed' }))).toBeLessThanOrEqual(12);
  });
  test('no row is wider than cols at 60, 100 and 160', () => {
    for (const cols of [60, 100, 160]) for (const f of [0, 7, 40, 133, 400]) {
      for (const row of chompLanes(three, { cols, maxRows: 3, ui, now: at(f) })) expect([cols, f, cells(runsString(row)) <= cols]).toEqual([cols, f, true]);
    }
  });
  test('deterministic: the same inputs give the same rows', () => {
    const o = { cols: 100, maxRows: 3, ui, now: at(57) };
    expect(chompLanes(three, o)).toEqual(chompLanes(three, o));
  });
  test('the track moves: a later frame differs', () => {
    expect(eat(10)).not.toEqual(eat(11));
  });
});

describe('the eat', () => {
  const frames = Array.from({ length: 80 }, (_, f) => eat(f));
  const field = (row: string): string => [...row].slice(FIELD).join('');
  test('the whole label is visible before it reaches the mouth', () => {
    expect(frames.some((r) => field(r).includes(MENU) && BRAILLE.test(r))).toBe(true);
  });
  test('the beetle and then the label letters vanish one cell per frame at the mouth', () => {
    const seen = frames.map((r) => field(r));
    for (const n of [10, 6, 3, 1]) expect(seen.some((s) => s.startsWith(MENU.slice(-n)))).toBe(true);
    const last = seen.findIndex((s) => s.startsWith(MENU.slice(-1)));
    expect(seen[last + 1]!.startsWith(' ')).toBe(true); // the final letter is gone the next frame
    const beetle = seen.findIndex((s) => BRAILLE.test(s[0] ?? ''));
    expect(beetle).toBeGreaterThanOrEqual(0);
  });
  test('the jaw cell differs shut, ajar and open', () => {
    const jaws = new Set(frames.map((r) => [...r][LEAD + 3]));
    expect([...jaws].sort()).toEqual([' ', '▬', '╤'].sort());
  });
  test('the head never leaves its five cells and the track starts after one space', () => {
    for (const r of frames) { const c = [...r]; expect(c[LEAD]).toBe('▕'); expect(['◉', '–']).toContain(c[LEAD + 1]);expect(c[LEAD + HEAD]).toBe(' '); }
  });
});

describe('each queued item appears once', () => {
  const field = (foods: string[], f: number): string => [...text(chompLanes([agent('implementer')], { cols: 100, maxRows: 1, ui, now: at(f), foods: () => foods }))[0]!].slice(FIELD).join('');
  const count = (s: string, label: string): number => s.split(label).length - 1;
  const frames = Array.from({ length: 400 }, (_, f) => f);
  test('one open todo shows its label at most once across the width, and does show', () => {
    const seen = frames.map((f) => count(field(['update docs'], f), 'update docs'));
    expect(Math.max(...seen)).toBe(1);
  });
  test('N items show N labels at once at most and the track empties after the last', () => {
    const foods = ['alpha one', 'beta two', 'gamma three'];
    const per = frames.map((f) => foods.map((x) => count(field(foods, f), x)));
    for (const row of per) for (const n of row) expect(n).toBeLessThanOrEqual(1);
    expect(per.some((row) => row.every((n) => n === 1))).toBe(true);
    expect(frames.some((f) => field(foods, f).trim() === '')).toBe(true);
  });
  test('call labels: a tool name capitalised, with its target when known', () => {
    expect(foodsOf(agent('a', { tool: 'bash', action: 'bash bun test mod' }))).toEqual(['Bash bun test mod']);
    expect(foodsOf(agent('a', { tool: 'Read', action: '' }))).toEqual(['Read']);
    expect(foodsOf(agent('a', { tool: 'read', action: 'Read hud.ts' }))).toEqual(['Read hud.ts']);
  });
});

describe('states', () => {
  const o = { cols: 100, maxRows: 3, ui, now: at(5) };
  test('done: smiling eye, shut jaw, the outcome text, no beetles', () => {
    const [row] = text(chompLanes([agent('explorer', { state: 'done', tool: 'mapped 4 slot paths', calls: 12, elapsed: '0:41' })], o));
    expect(row).toContain('▕◡');
    expect(row).toContain('mapped 4 slot paths');
    expect(BRAILLE.test(row!)).toBe(false);
  });
  test('failed: x eye on a red head and the failure text in red', () => {
    const rows = chompLanes([agent('verifier', { state: 'failed', tool: 'exit 1: 3 tests failed' })], o);
    expect(rows).toHaveLength(1);
    const s = runsString(rows[0]!);
    expect(s).toContain('▕✕');
    expect(s).toContain('exit 1: 3 tests failed');
    expect(rows[0]!.some((r) => r.t.includes('exit 1') && r.tone === 'bad')).toBe(true);
  });
  test('every lane shows its clock right after the mark, in a fixed width', () => {
    const rows = text(chompLanes([agent('a', { elapsed: '0:07' }), agent('b', { elapsed: '12:03' })], { cols: 100, maxRows: 2, ui, now: at(5) }));
    expect(rows[0]!.slice(14, 14 + 8)).toBe(' 0:07    '.slice(0, 8));
    expect(rows[1]!.slice(14, 22)).toBe(' 12:03  ');
    for (const r of rows) expect([...r][LEAD]).toBe('▕');
  });
  test('queued: dim head, no food', () => {
    const rows = chompLanes([agent('later', { state: 'queued', tool: '', action: '' })], o);
    expect(rows).toHaveLength(1);
    expect(BRAILLE.test(runsString(rows[0]!))).toBe(false);
    expect(runsString(rows[0]!)).toContain('queued');
  });
  test('running with no tool call idles: shut jaw, no food, one row', () => {
    for (let f = 0; f < 50; f++) {
      const rows = chompLanes([agent('t', { tool: '', action: '', task: '' })], { ...o, now: at(f) });
      expect(rows).toHaveLength(1);
      const c = [...runsString(rows[0]!)];
      expect(c[LEAD + 3]).toBe('▬');
      expect(BRAILLE.test(c.join(''))).toBe(false);
    }
  });
  test('thinking blinks now and then', () => {
    const eyes = new Set(Array.from({ length: 60 }, (_, f) => [...runsString(chompLanes([agent('t', { tool: '', action: '', task: '' })], { ...o, now: at(f) })[0]!)][LEAD + 1]));
    expect(eyes).toEqual(new Set(['◉', '–']));
  });
});

describe('ascii', () => {
  test('one plain text row per agent, ASCII only, within cols', () => {
    const rows = chompLanes(three, { cols: 80, maxRows: 9, ui: { ...ui, ascii: true }, now: at(5) });
    expect(rows).toHaveLength(3);
    for (const r of rows) { const s = runsString(r); expect(/^[\x20-\x7e]*$/.test(s)).toBe(true); expect(cells(s)).toBeLessThanOrEqual(80); }
  });
});

describe('the SUBAGENTS block', () => {
  const NOW = 5_000_000;
  const hudAgent = (name: string): HudAgent => ({ name, role: 'explorer', state: 'working', ui: 'running', model: 'haiku', since: NOW - 4000, lastTool: 'Read' });
  const input = { todos: [], agents: [hudAgent('alpha-scout'), hudAgent('beta-scout')] };
  const draw = (maxRows: number, agentsView?: 'chomp') => hudLines(input, { cols: 100, maxRows, ui, now: NOW, clock: NOW, ...(agentsView ? { agentsView } : {}) }).map((r) => runsString(r));
  test('chomp is the whole block: one head per agent, no title and no column names', () => {
    const rows = draw(12, 'chomp');
    expect(rows.join('\n')).not.toContain('SUBAGENTS');
    expect(rows.filter((r) => r.includes('▕'))).toHaveLength(2);
  });
  test('each agent takes exactly one row', () => {
    expect(draw(12, 'chomp')).toHaveLength(2);
  });
  test('without the flag the table stays (ATLAS_HUD_AGENTS=table)', () => {
    expect(draw(12).join('\n')).not.toContain('▕');
  });
});
