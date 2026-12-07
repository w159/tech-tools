// The slot falls as finished rows leave: a wave of agents that ended more than LINGER_MS ago no longer holds the block open, and a fall waits SLOT_FALL_HOLD_MS after a rise.
import { describe, expect, test } from 'claude-code/testing';
import { LINGER_MS, type Ui } from '../../design/atlas-ui';
import type { SquadAgent } from '../../contract';
import { liveWorkers, queuedMembers } from '../../data/live';
import { HUD_MAX_ROWS, hudAgents, isRunning, type HudInput } from '../hud/hud';
import { ownTodos } from '../../data/todos';
import type { TodoItem } from '../../contract';
import { hudPhases } from './band';
import type { BandModel } from './band';
import { composeSlot, SLOT_FALL_HOLD_MS, type SlotPlan } from './slot';
import { busySnap, NOW } from '../../live_fixture';
import type { LiveSnapshot } from '../../orchestra-types';
import type { Segment } from '../../design/runs';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const NAMES = Array.from({ length: 8 }, (_, i) => `agent${i + 1}-explorer`);
const ENDED = NOW - (LINGER_MS + 1_000); // the wave ended 16 s before the draw

/** Eight agents: all running, or all finished at ENDED. */
function wave(finished: boolean): LiveSnapshot {
  const squad = NAMES.map((name) => ({ name, persona: 'explorer', state: finished ? 'finished' : 'running', source: 'task', task: `${name}: read` }) as SquadAgent);
  const act = (i: number): never => ({ tool: finished ? null : 'Read', since: finished ? ENDED : NOW - 4_000, startedAt: NOW - 60_000 - i, toolCount: 1, tokens: 100, mood: finished ? 'done' : 'working', lastLine: '' }) as never;
  return busySnap({
    sessionId: 's', phase: 'research', phaseSource: 'header', contextPct: 7, squad, comms: [],
    activity: { lead: { tool: 'Bash', since: NOW, toolCount: 1, tokens: null, mood: 'working', lastLine: '' }, ...Object.fromEntries(NAMES.map((n, i) => [n, act(i)])) } as never,
    todos: [], counts: { done: 0, total: 0, byPhase: {} }, todoGroups: [],
  });
}

function plan(snapshot: LiveSnapshot, held: number, riseAt: number, now: number): SlotPlan {
  const live = liveWorkers(snapshot, now);
  const agents = hudAgents(live, snapshot.squad, queuedMembers(snapshot));
  const hudIn: HudInput = { todos: [], agents, root: snapshot.root, phases: hudPhases(snapshot, null) };
  const bandIn = (_h: Segment[][], maxRows: number | undefined): BandModel => ({ snapshot, live, gates: [], working: true, workSecs: 30, columns: 120, tick: 3, ui, rich: false, maxRows, lastPhase: null, core: null }) as BandModel;
  return composeSlot({ budget: 30, hasSlot: true, hudOn: true, runOn: true, columns: 120, hudIn, hudView: { cols: 120, tick: 3, ui, rich: false, now }, running: agents.some(isRunning), agentsListed: agents.length > 0, orchestrated: true, now, bandIn, held, riseAt });
}

describe('the slot height follows the rows that are still open', () => {
  const during = plan(wave(false), 0, 0, NOW);
  const heightOf = (p: SlotPlan): number => p.held;

  test('a wave of 8 agents finished 16 s ago holds fewer rows than the wave did while it ran', () => {
    const after = plan(wave(true), during.held, NOW - 10_000, NOW);
    expect(heightOf(after)).toBeLessThan(heightOf(during));
  });
  test('a fall within SLOT_FALL_HOLD_MS of a rise keeps the height; after it the slot falls', () => {
    const early = plan(wave(true), during.held, NOW - (SLOT_FALL_HOLD_MS - 200), NOW);
    expect(early.held).toBe(during.held);
    const late = plan(wave(true), during.held, NOW - (SLOT_FALL_HOLD_MS + 200), NOW);
    expect(late.held).toBeLessThan(during.held);
  });
});

const text = (p: SlotPlan): string[] => p.hud.map((r) => r.map((x) => x.t).join(''));
/** The slot for a plan of `states` (one TodoItem each, owner stamped for the first `owned`), no agents listed: the lead's own rows. */
function planOf(states: ('in_progress' | 'pending' | 'completed')[], budget = 26): SlotPlan {
  const snapshot = wave(false);
  const todos = states.map((status, i) => ({ id: `t${i + 1}`, content: `T${i + 1} step ${i + 1}`, status }) as TodoItem);
  const hudIn: HudInput = { todos: ownTodos(todos), agents: [], root: snapshot.root, phases: hudPhases(snapshot, null) };
  const bandIn = (_h: Segment[][], maxRows: number | undefined): BandModel => ({ snapshot, live: [], gates: [], working: true, workSecs: 30, columns: 120, tick: 3, ui, rich: false, maxRows, lastPhase: null, core: null }) as BandModel;
  return composeSlot({ budget, hasSlot: true, hudOn: true, runOn: true, columns: 120, hudIn, hudView: { cols: 120, tick: 3, ui, rich: false, now: NOW }, running: false, agentsListed: false, orchestrated: true, now: NOW, bandIn, held: 0 });
}

describe('the cap binds composeSlot, the only path that draws above the prompt', () => {
  test('twenty open plan rows and a wave of eight running agents never draw more than HUD_MAX_ROWS HUD rows', () => {
    expect(planOf(Array.from({ length: 20 }, () => 'in_progress'), 40).hud.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
    expect(plan(wave(false), 0, 0, NOW).hud.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
  });
  test('a roomy budget does not lift the cap: the rows reclaimBlanks would give back stay folded', () => {
    expect(planOf(Array.from({ length: 12 }, () => 'pending'), 60).hud.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
  });
});

describe('inside the cap the rows are kept running first, and a summary row never stands in for a running row', () => {
  test('0 agents, five plan rows, the lead working: the running row is drawn, never only `○ 4 queued ◒ 1 more running`', () => {
    const rows = text(planOf(['in_progress', 'pending', 'pending', 'pending', 'pending']));
    expect(rows.some((r) => /^▌ ◒ T1 /.test(r)), rows.join('\n')).toBe(true);
    expect(rows.join('\n')).not.toMatch(/1 more running/);
  });
  test('two running rows and queued ones: the running rows come first, and a queued row is drawn only when no running row is folded', () => {
    const rows = text(planOf(['in_progress', 'in_progress', 'in_progress', 'in_progress', 'pending', 'pending', 'pending', 'pending']));
    const runningDrawn = rows.filter((r) => /^[│▌] [◐◓◑◒] T\d/.test(r)).length;
    const queuedDrawn = rows.filter((r) => /^[│▌] ○ T\d/.test(r)).length;
    const folded = Number(rows.map((r) => /(\d+) more running/.exec(r)).find((m) => m)?.[1] ?? 0);
    expect(runningDrawn + folded, rows.join('\n')).toBe(4); // every running row is a row or counted by state
    if (folded > 0) expect(queuedDrawn, rows.join('\n')).toBe(0);
    expect(rows.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
  });
});

describe('stale todos do not pin the fixed slot (A-028)', () => {
  const card: Segment[][] = [[{ t: 'HEALTH CARD ROW' }]];
  const stale = (runOn: boolean, healthCard?: Segment[][]): SlotPlan => {
    const snapshot = wave(false);
    const todos = [{ id: 't1', content: 'T1 step', status: 'completed', completed_at: (NOW - LINGER_MS - 5_000) / 1000 }] as unknown as TodoItem[];
    const hudIn: HudInput = { todos: ownTodos(todos), agents: [], root: snapshot.root, phases: hudPhases(snapshot, null) };
    const bandIn = (_h: Segment[][], maxRows: number | undefined): BandModel => ({ snapshot, live: [], gates: [], working: false, workSecs: 0, columns: 120, tick: 3, ui, rich: false, maxRows, lastPhase: null, core: null }) as BandModel;
    return composeSlot({ budget: 26, hasSlot: true, hudOn: true, runOn, columns: 120, hudIn, hudView: { cols: 120, tick: 3, ui, rich: false, now: NOW }, running: false, agentsListed: false, orchestrated: true, now: NOW, bandIn, held: 0, ...(healthCard ? { healthCard } : {}) });
  };
  test('with no run and no agent, an open health card is drawn in place of the all-stale HUD', () => {
    expect(text(stale(false, card))).toEqual(['HEALTH CARD ROW']);
  });
  test('during a run the fixed slot also shows the open health card when the HUD is empty', () => {
    expect(text(stale(true, card))).toEqual(['HEALTH CARD ROW']);
  });
});
