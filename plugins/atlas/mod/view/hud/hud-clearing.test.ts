// A finished row leaves the HUD by state, not by lack of space: past LINGER_MS it is counted on the summary row, the HUD never passes HUD_MAX_ROWS, and a block with nothing open draws no box.
import { describe, expect, test } from 'claude-code/testing';
import { runsString, type Run, type Ui, LINGER_MS } from '../../design/atlas-ui';
import type { TodoItem } from '../../contract';
import { HUD_MAX_ROWS, hudLines, resetFirstDone, type HudAgent, type HudInput } from './hud';

const NOW = 1_794_458_960_000;
const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const text = (rows: Run[][]): string[] => rows.map((r) => runsString(r).trimEnd());
const todo = (i: number, status: string, completedAt?: number): TodoItem => ({ id: `t${i}`, content: `T${i} step ${i}`, status, ...(completedAt ? { completed_at: completedAt / 1000 } : {}) }) as unknown as TodoItem;
// 12 rows finished at DONE_AT, then two open ones.
const DONE_AT = NOW - 1_000;
const wave = (): InputOf => ({ todos: [...Array.from({ length: 12 }, (_, i) => todo(i + 1, 'completed', DONE_AT)), todo(13, 'in_progress'), todo(14, 'pending')], agents: [] });
type InputOf = HudInput;
const draw = (input: HudInput, now: number): string[] => text(hudLines(input, { cols: 120, maxRows: 40, ui, now, merge: false }));

describe('a finished row clears itself', () => {
  test('a 40-row budget with 12 fresh done rows and 2 open rows draws at most HUD_MAX_ROWS once the slot caps it', () => {
    const rows = text(hudLines(wave(), { cols: 120, maxRows: HUD_MAX_ROWS, ui, now: NOW, merge: false }));
    expect(rows.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
    expect(rows.join('\n')).toMatch(/T13/);
  });
  test('past LINGER_MS no done row is drawn at a 40-row budget: the 2 open rows and one summary row remain', () => {
    const rows = draw(wave(), DONE_AT + LINGER_MS + 1_000);
    expect(rows.filter((r) => /T(?:[1-9]|1[0-2]) step/.test(r))).toHaveLength(0);
    expect(rows.filter((r) => /T1[34] step/.test(r))).toHaveLength(2);
    expect(rows.filter((r) => /12 done/.test(r))).toHaveLength(1);
  });
  test('nothing open and nothing fresh draws no box at all', () => {
    const allDone: HudInput = { todos: Array.from({ length: 4 }, (_, i) => todo(i + 1, 'completed', DONE_AT)), agents: [] };
    expect(draw(allDone, DONE_AT + LINGER_MS + 1_000)).toEqual([]);
    expect(draw(allDone, DONE_AT + 2_000).length).toBeGreaterThan(0); // still fresh
  });
});

const agent = (name: string, state: 'done' | 'failed' | 'running', since?: number): HudAgent => ({ name, role: 'explorer', state, ui: state, ...(since !== undefined ? { since, startedAt: since - 30_000 } : {}) }) as HudAgent;
const rowsOf = (agents: HudAgent[], now: number, maxRows = 40): string[] => text(hudLines({ todos: [], agents }, { cols: 120, maxRows, ui, now, merge: false }));

describe('a failed row stays', () => {
  const mixed = (): HudAgent[] => [...Array.from({ length: 5 }, (_, i) => agent(`done${i + 1}-explorer`, 'done', DONE_AT)), agent('bad-explorer', 'failed', DONE_AT), agent('live-explorer', 'running', DONE_AT)];
  test('a failed agent is drawn at a short budget and 15 s after it failed, while its finished neighbours are only counted', () => {
    for (const [now, maxRows] of [[DONE_AT + 2_000, 5], [DONE_AT + LINGER_MS + 1_000, 5], [DONE_AT + LINGER_MS + 1_000, 40]] as const) {
      const rows = rowsOf(mixed(), now, maxRows);
      expect(rows.filter((r) => /bad-explorer/.test(r)), `now+${now - DONE_AT} rows ${maxRows}`).toHaveLength(1);
      expect(rows.filter((r) => /live-explorer/.test(r))).toHaveLength(1);
    }
    expect(rowsOf(mixed(), DONE_AT + LINGER_MS + 1_000).filter((r) => /done\d-explorer/.test(r))).toHaveLength(0);
  });
});

describe('a finished row with no finish stamp', () => {
  // A todo mirrored in as completed has `completed_at: null` (atlas_todo.py mirror) and a worker first seen already finished has no `since` after its start, so neither has an age: it is never called stale
  // (a pure view has no first-seen clock); HUD_MAX_ROWS and the fold still bound the height.
  test('a done agent with no finish stamp and a done todo with no completed_at stay drawn beside a running row, however late', () => {
    const late = DONE_AT + 10 * LINGER_MS;
    expect(rowsOf([agent('old-explorer', 'done'), agent('live-explorer', 'running', late)], late).filter((r) => /old-explorer/.test(r))).toHaveLength(1);
    const todos = [todo(1, 'completed'), todo(2, 'in_progress')];
    expect(text(hudLines({ todos, agents: [] }, { cols: 120, maxRows: 40, ui, now: late, merge: false })).filter((r) => /T1 step/.test(r))).toHaveLength(1);
  });
});

describe('a blocked row is never folded under the cap', () => {
  test('a running row yields its slot to a blocked one, and 8 blocked rows in 6 rows keep the newest and count the rest', () => {
    const mixedPlan: HudInput = { todos: [todo(1, 'in_progress'), todo(2, 'in_progress'), todo(3, 'blocked')], agents: [] };
    const mixedRows = text(hudLines(mixedPlan, { cols: 120, maxRows: 4, ui, now: NOW, merge: false }));
    expect(mixedRows.join('\n')).toMatch(/T3 step 3.*blocked/);
    const allBlocked: HudInput = { todos: Array.from({ length: 8 }, (_, i) => todo(i + 1, 'blocked')), agents: [] };
    const rows = text(hudLines(allBlocked, { cols: 120, maxRows: HUD_MAX_ROWS, ui, now: NOW, merge: false }));
    expect(rows.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
    expect(rows.join('\n')).toMatch(/T8 step 8/);
    expect(rows.join('\n')).not.toMatch(/T1 step 1/);
    expect(rows.join('\n')).toMatch(/\d+ more blocked/);
  });
});

describe('rows age by the render clock, not the snapshot clock (A-029)', () => {
  test('a done todo drawn with a stale snapshot `now` but a later render `clock` is counted, not drawn', () => {
    const input: HudInput = { todos: [todo(1, 'completed', DONE_AT), todo(2, 'in_progress')], agents: [] };
    const draw2 = (clock: number): string[] => text(hudLines(input, { cols: 120, maxRows: 40, ui, now: DONE_AT + 1_000, clock, merge: false }));
    expect(draw2(DONE_AT + 1_000).filter((r) => /T1 step/.test(r))).toHaveLength(1); // render clock = snapshot clock: still fresh
    expect(draw2(DONE_AT + LINGER_MS + 1_000).filter((r) => /T1 step/.test(r))).toHaveLength(0); // snapshot never moved, the render clock did
  });
  test('a done todo with no completed_at is drawn when first seen and clears LINGER_MS after that first render', () => {
    resetFirstDone();
    const input: HudInput = { todos: [todo(1, 'completed'), todo(2, 'in_progress')], agents: [] };
    const at = (now: number): string[] => text(hudLines(input, { cols: 120, maxRows: 40, ui, now, merge: false }));
    expect(at(NOW).filter((r) => /T1 step/.test(r))).toHaveLength(1);
    expect(at(NOW + LINGER_MS + 1_000).filter((r) => /T1 step/.test(r))).toHaveLength(0);
  });
});
