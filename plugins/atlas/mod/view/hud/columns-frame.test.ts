// D2 (round 6): the expanded health columns under the band row, and the run they read (band.tsx bandRun).
import { describe, expect, test } from 'claude-code/testing';
import { uiFromEnv, xtermHex, type Run } from '../../design/atlas-ui';
import { textWidth } from '../../design/theme';
import type { Health } from '../../data/idle-health';
import { bandHealth, bandRun, type BandModel } from '../band/band';
const bandHealthOf = (b: BandModel): Health => bandHealth(b)!;
import { busySnap } from '../../live_fixture';
import { columnsOf, COLS_FIVE, COLUMNS_ROWS, gatesClean, healthColumns, type ColumnsRun } from './columns-frame';

const ui = { ...uiFromEnv({}), color: 'truecolor' as const };
const NOW = 4_000_000_000_000;
const check = (id: string, ok = true, note?: string) => ({ id, ok, title: id, lines: 2, pass: ok ? 2 : 1, ...(note ? { note } : {}) });
const health = (over: Partial<Health> = {}): Health => ({
  gates: { total: 4, green: 4, checks: ['completion', 'tripwire', 'routing', 'header'].map((id) => check(id)) },
  ctxPct: 6, tokens: 62_000, window: 1_000_000, upSecs: 42,
  hooks: { total: 6, byLabel: [{ label: 'prompt.submit', n: 1 }], recent: [], latency: { n: 8, p50: 10, p95: 33 } },
  pulse: { events: [], ctx: [], runs: [], stamps: [NOW - 50_000, NOW - 20_000, NOW - 19_000, NOW - 3_000], at: NOW },
  ...over,
} as Health);
const text = (row: Run[]): string => row.map((x) => x.t).join('');
const IDLE: ColumnsRun = { kind: 'idle' };
const DONE: ColumnsRun = { kind: 'done', of: 6, entered: 1, ended: 'research', secs: 4 };

describe('D2: the columns', () => {
  test('a thin rule, then the label, value and detail rows: four columns under 130 cells, five (context) from it', () => {
    const at = (cols: number) => healthColumns(health(), DONE, { cols, ui, clockMs: NOW }).map(text);
    for (const cols of [88, 105, 129]) {
      const rows = at(cols);
      expect(rows).toHaveLength(COLUMNS_ROWS);
      expect(rows[0]!.trim()).toMatch(/^─+$/);
      expect(rows[1]!).toMatch(/^ phase +│ +gates +│ +events +│ +hook p50 *$/);
    }
    for (const cols of [COLS_FIVE, 145]) expect(at(cols)[1]!).toMatch(/hook p50 +│ +context *$/);
    // F1 (round 7): at 55 cells (110 beside the pane) one row would cut the values: two rows of two, nothing cut
    expect(at(55)).toHaveLength(1 + 2 * 3 + 1); // G6 (round 8): a blank gutter row between the two rows of columns
    expect(at(55)[1]!).toMatch(/^ phase +│ +gates *$/);
    expect(at(55)[4]!.trim()).toBe('');
    expect(at(55)[5]!).toMatch(/^ events +│ +hook p50 *$/);
    for (const r of at(55)) expect(r).not.toContain('…');
  });
  test('every row is exactly the band width; the `│` divider has two spaces each side; the dividers keep one column in each row of columns', () => {
    for (const cols of [55, 88, 105, 130, 145]) {
      const rows = healthColumns(health({ gates: { total: 1, green: 0, checks: [check('routing', false, 'Native Grep calls: 2 calls denied by the routing gate')] }, denied: 2 } as never), DONE, { cols, ui, clockMs: NOW }).map(text);
      for (const r of rows) expect(textWidth(r)).toBe(cols);
      for (const r of rows.slice(1)) expect(r.split('│').slice(1).every((part) => part.startsWith('  '))).toBe(true);
      for (const r of rows.slice(1)) expect(r.split('│').slice(0, -1).every((part) => part.endsWith('  '))).toBe(true);
      for (let g = 1; g < rows.length; g += 4) { // three rows of a group, then the gutter (G6, round 8)
        const starts = rows.slice(g, g + 3).map((r) => [...r].flatMap((c, i) => (c === '│' ? [i] : [])));
        expect(new Set(starts.map((s) => s.join(','))).size).toBe(1); // the dividers sit at one column on every row of a group
      }
    }
  });
  test('done: the phase column says where the run ended and its clock; gates say what was denied', () => {
    const rows = healthColumns(health({ gates: { total: 1, green: 0, checks: [check('header', false, 'header contract')], denied: 1 } }), DONE, { cols: 145, ui, clockMs: NOW }).map(text);
    expect(rows[2]).toMatch(/^ △ stopped +│ +✗ 1 denied +│ +\d+\/min  [·▁-█]{8} +│ +10 ms +│ +6%/); // G1 (round 8): the outcome, then where it ended
    expect(rows[3]).toMatch(/^ at research · 0:04 +│ +header contract +│ +(peak \d+\/min · )?last \d+s +│ +p95 33 ms +│ +62k of 1M/);
  });
  test('idle: the phase column reads idle over the last run, or the uptime', () => {
    expect(text(healthColumns(health(), IDLE, { cols: 105, ui, clockMs: NOW })[3]!)).toMatch(/^ up 0:42 /); // F6 (round 7): the uptime reads like every duration
    const prev = health({ pulse: { events: [], ctx: [], runs: [{ secs: 4, ok: true, at: NOW - 60_000 }], at: NOW } } as never);
    expect(text(healthColumns(prev, IDLE, { cols: 105, ui, clockMs: NOW })[3]!)).toMatch(/^ last run ✓ 0:04 /);
  });
  test('colour only for state: labels and details dim, a plain value in the text tone, the done word green only when no gate failed', () => {
    const rows = healthColumns(health(), DONE, { cols: 145, ui, clockMs: NOW });
    const dim = xtermHex(244);
    for (const r of [rows[1]!, rows[3]!]) for (const x of r) if (x.t.trim() && x.t.trim() !== '│') expect(x.fg).toBe(dim);
    const done = rows[2]!.find((x) => x.t === '✓ done')!; // G1 (round 8): a clean run ends `done` (its coverage, `research only`, is the detail's)
    expect(done.tone).toBe('ok');
    expect(done.bold).toBe(true);
    const denied = healthColumns(health({ gates: { total: 1, green: 0, checks: [check('header', false)], denied: 1 } }), DONE, { cols: 145, ui, clockMs: NOW });
    expect(denied[2]!.find((x) => x.t === '△ stopped')!.tone).toBe('warn'); // D4, F4 (round 7): a finished run with a denial reads `△` in the warning tone, as on the band and the pane
    expect(denied[2]!.find((x) => x.t.includes('denied'))!.tone).toBe('text'); // G2 (round 8): red is the band chip's and the gate row's, not the columns'
    expect(rows[2]!.find((x) => x.t === '10 ms')!.tone).toBe('text'); // a healthy latency is not coloured
  });
  test('nothing in the columns is pressable: the band row holds the controls', () => {
    for (const r of healthColumns(health(), DONE, { cols: 145, ui, clockMs: NOW })) for (const x of r) expect(x.press).toBeUndefined();
  });
  test('G4 (round 8): before any measure there is no context column; with no hook timed the hooks column says how many are armed', () => {
    const c = columnsOf(health({ ctxPct: undefined, tokens: undefined, hooks: { total: 0, byLabel: [], recent: [] } } as never), IDLE, { cols: 145, clockMs: NOW });
    expect(c.find((x) => x.key === 'context')).toBeUndefined();
    expect(c.find((x) => x.key === 'hooks')!.detail).toBe('6 hooks armed');
  });
  test('gatesClean: an unread gate source is no failure', () => {
    expect(gatesClean(health())).toBe(true);
    expect(gatesClean(health({ gates: { total: 1, green: 0, checks: [{ id: 'x', ok: false, unread: true }], denied: 0 } }))).toBe(true); // the band's denied figure counts denied calls (vocab.deniedCalls): an unread source denied none
    expect(gatesClean(health({ gates: { total: 1, green: 0, checks: [check('x', false)] } }))).toBe(false);
  });
});

describe('G6 (round 8): the columns divide on the band row\'s own `│`', () => {
  const snap = (over: Record<string, unknown> = {}) => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, contextPct: 6, now: NOW, ...over } as never);
  const green = (id: string) => ({ id, title: id, lines: [{ id, label: id, ok: true }] }) as never;
  for (const columns of [145, 100, 89]) test(`at ${columns}: every band separator runs down through the columns, and the rule ends where the band does`, () => {
    const b = { snapshot: snap({ phase: 'done' }), live: [], gates: ['completion', 'tripwire', 'routing', 'header'].map(green), columns, tick: 0, maxRows: 12, ui, ranSecs: 4, restSecs: 3, entered: ['research'], health: { upSecs: 42, button: true, hooks: { total: 3, byLabel: [], recent: [], latency: { n: 8, p50: 10, p95: 33 } }, pulse: { events: [], ctx: [], runs: [], stamps: [NOW - 20_000, NOW - 3_000], at: NOW } } } as BandModel;
    const run = bandRun(b);
    expect(run.grid?.seps.length).toBeGreaterThanOrEqual(2);
    const rows = healthColumns(bandHealthOf(b), run, { cols: columns, ui, clockMs: NOW }).map(text);
    expect(rows).toHaveLength(COLUMNS_ROWS);
    for (const r of rows) expect(textWidth(r)).toBe(columns);
    for (const r of rows.slice(1)) for (const x of run.grid!.seps) expect([...r][x]).toBe('│'); // each band separator continues down through the columns
    if (columns >= 100) for (const r of rows.slice(1)) for (const [i, c] of [...r].entries()) if (c === '│') expect(run.grid!.seps).toContain(i); // and where the band has a cell for every column, no other divider
    expect(rows[0]!.trimEnd().length).toBe(columns);
  });
});

describe('D2: bandRun, the run the columns read', () => {
  const snap = (over: Record<string, unknown> = {}) => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, contextPct: 6, now: NOW, ...over } as never);
  const model = (over: Partial<BandModel>): BandModel => ({ snapshot: snap(), live: [], gates: [], columns: 145, tick: 0, maxRows: 12, ui, health: { upSecs: 1 }, ...over } as BandModel);
  test('done names the last step the run entered and its clock', () => {
    expect(bandRun(model({ snapshot: snap({ phase: 'done' }), ranSecs: 4, restSecs: 3, entered: ['research', 'theory'] }))).toMatchObject({ kind: 'done', entered: 2, ended: 'theory', secs: 4, of: 6 });
  });
  test('working names the step it is on', () => {
    expect(bandRun(model({ snapshot: snap({ phase: 'implement' }), working: true, workSecs: 7 }))).toMatchObject({ kind: 'working', word: 'implement', n: 5, of: 6, secs: 7 });
  });
});
