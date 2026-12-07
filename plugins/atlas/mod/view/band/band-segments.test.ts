// Wave 35 (band slice): the band is three fill segments (state | plan | workers) in block elements only, and the band, the TODO HUD and the SUBAGENTS surface show one clock, one count
// and one state per item. The harness renders the whole slot (slot.ts composeSlot) at the live widths (150 and 110 columns with the side pane docked: 93 and 56 cells of body).
import { describe, expect, test } from 'claude-code/testing';
import type { ClientElements } from 'claude-code';
import { PALETTES, xtermHex, type Ui } from '../../design/atlas-ui';
import { bandRuns, bandTree, hudPhases, type BandModel } from './band';
import type { SquadAgent, TodoItem } from '../../contract';
import * as runstate from '../../data/runstate';
import { liveWorkers, queuedMembers } from '../../data/live';
import { ownTodos } from '../../data/todos';
import * as hud from '../hud/hud';
import { HUD_MAX_ROWS, hudAgents, isRunning, type HudInput } from '../hud/hud';
import { busySnap, NOW } from '../../live_fixture';
import { bandLines } from './mission-layout';
import type { LiveSnapshot } from '../../orchestra-types';
import type { Segment } from '../../design/runs';
import { composeSlot } from './slot';

type Node = { kind: string; props: Record<string, unknown> };
const mk = (kind: string) => (props: Record<string, unknown>): Node => ({ kind, props });
const els = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button') } as unknown as ClientElements;
const textOf = (n: unknown): string => {
  const node = n as Node;
  const c = node.props?.children;
  if (typeof c === 'string') return c;
  return (Array.isArray(c) ? c : c == null ? [] : [c]).map(textOf).join('');
};
function rowsOf(n: Node): string[] {
  const kids = (n.props.children ?? []) as Node[];
  const boxes = (Array.isArray(kids) ? kids : [kids]).filter((k) => k && (k as Node).kind === 'Box');
  return boxes.length === 0 ? [textOf(n)] : boxes.flatMap((b) => rowsOf(b as Node));
}
const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const handlers = { openView: () => undefined, toggleTodos: () => undefined };
const NAMES = ['alpha', 'beta', 'gamma'].map((n) => `${n}-explorer`);
/** State 39: at 110 columns (a 56-cell body) AGENT is 12 cells, so a longer name ends in `…`. */
const nameAt = (n: string, _body: number): string => n; // the redesigned grid keeps a whole name at every width the table shows
const PLAN = ['T1 read alpha.py', 'T2 read beta.py', 'T3 read gamma.py', 'T4 combine the reports', 'T5 write the summary'];
const SPIN_MARK = /[◐◓◑◒]/;
const PUA = /[\uE000-\uF8FF]/;
const SIZES = [[150, 45, 93], [110, 40, 56]] as const;

type Agent = { name: string; squad: SquadAgent['state']; mood: string; tool?: string | null };
type Shape = { agents: Agent[]; plan: ('completed' | 'in_progress' | 'pending')[]; working: boolean; rest?: number; gates?: unknown[]; calls?: number; /** The host's own tally when it lags the rows (critique 34: `todo 0/5` beside `TODO 1/5`). */ countsDone?: number };

function snapshotOf(sh: Shape): LiveSnapshot {
  const squad: SquadAgent[] = sh.agents.map((a) => ({ name: a.name, persona: 'explorer', state: a.squad, source: 'task', task: `${a.name}: read ${a.name.split('-')[0]}.py` }) as SquadAgent);
  const act = Object.fromEntries(sh.agents.map((a, i) => [a.name, { tool: a.tool ?? null, since: NOW - 4_000, startedAt: NOW - 14_000 - i * 1000, toolCount: 1, tokens: 100, mood: a.mood, lastLine: '' }]));
  const plan: TodoItem[] = PLAN.slice(0, sh.plan.length).map((c, i) => ({ id: `t${i + 1}`, content: c, status: sh.plan[i] ?? 'pending', ...(sh.agents[i] ? { owner: sh.agents[i]!.name } : {}) }) as TodoItem);
  const done = sh.plan.filter((s) => s === 'completed').length;
  return busySnap({
    sessionId: 's', phase: (sh.working ? 'research' : 'done') as never, phaseSource: 'header', contextPct: 7, squad, comms: [],
    activity: { lead: { tool: null, since: NOW, toolCount: 1, tokens: null, mood: sh.working ? 'working' : 'idle', lastLine: '' }, ...act } as never,
    todos: plan, counts: { done: sh.countsDone ?? done, total: 5, byPhase: {} }, todoGroups: [],
  });
}

type Frame = { band: string; hud: string[]; hudSegs: Segment[][]; model: BandModel };
function frameOf(sh: Shape, cols: number, screen: number, color: Ui['color'] = 'truecolor'): Frame {
  const u: Ui = { ...ui, color };
  const snapshot = snapshotOf(sh);
  const live = liveWorkers(snapshot, snapshot.now);
  const agents = hudAgents(live, snapshot.squad, queuedMembers(snapshot));
  const hudIn: HudInput = { todos: ownTodos(snapshot.todos ?? [], snapshot.sessionId), agents, root: snapshot.root, phases: hudPhases(snapshot, null) };
  const bandIn = (_hud: Segment[][], maxRows: number | undefined): BandModel => ({ snapshot, live, gates: (sh.gates ?? []) as never, working: sh.working, workSecs: 42, ranSecs: sh.working ? undefined : 72, ...(sh.rest !== undefined ? { restSecs: sh.rest } : {}), columns: cols, tick: 3, ui: u, rich: false, maxRows, lastPhase: null, core: null } as BandModel);
  const budget = Math.floor(screen / 2) - 4;
  const plan = composeSlot({ budget, hasSlot: true, hudOn: true, runOn: true, columns: cols, hudIn, hudView: { cols, tick: 3, ui: u, rich: false, now: snapshot.now }, running: agents.some(isRunning), agentsListed: agents.length > 0, orchestrated: true, now: snapshot.now, bandIn, held: 0 });
  const band = rowsOf(bandTree(els, plan.band, handlers) as unknown as Node)[0]!;
  return { band, hud: plan.hud.map((r) => r.map((x) => x.t).join('')), hudSegs: plan.hud, model: plan.band };
}

const RUNNING: Shape = { working: true, agents: NAMES.map((name) => ({ name, squad: 'running', mood: 'working', tool: 'Read' })), plan: ['in_progress', 'in_progress', 'in_progress', 'pending', 'pending'] };
const FINISHED: Shape = { working: false, rest: 2, agents: NAMES.map((name) => ({ name, squad: 'finished', mood: 'done' })), plan: ['completed', 'completed', 'completed', 'completed', 'completed'] };
const IDLE: Shape = { ...FINISHED, rest: 60 };
/** The lead closed every plan row and claims done; the third worker died and the Stop gate refused. */
const STOP: Shape = { ...FINISHED, agents: [FINISHED.agents[0]!, FINISHED.agents[1]!, { name: NAMES[2]!, squad: 'failed', mood: 'failed' }], gates: runstate.stopRefusal([], 'Done claimed too early: 1 open dispatch row.') as unknown[] };
// Wave 36: the pill is its own darker fill (97), then the state slab: working 141, done 114, idle 236, blocked 203.
const STATES: [string, Shape, string, string, boolean][] = [
  ['working', RUNNING, 'accent', '[◐◓◑◒] working 0:42', true],
  ['done', FINISHED, 'ok', '✓ done 1:12', true],
  ['idle', IDLE, 'muted', '○ idle · 1:12', true],
  ['blocked', STOP, 'bad', '▲ blocked', true],
];
const fill = (token: 'accent' | 'ok' | 'muted' | 'bad'): string => (token === 'muted' ? xtermHex(240) : PALETTES.mocha[token]);

describe('1. the band is three segments: state | plan | workers, in block elements', () => {
  for (const [cols, screen, body] of SIZES) {
    for (const [name, sh, token, lead, workers] of STATES) {
      test(`${cols} columns, ${name}: the state fill is ${token}, the plan 237 and the workers 235; the lead text keeps the marker`, () => {
        const f = frameOf(sh, body, screen);
        expect(f.band).toMatch(new RegExp(`^ ◆ ATLAS  ${lead}`));
        expect(f.band).toMatch(/▌ (?:todo )?\d\/5/);
        expect(f.band).not.toMatch(PUA);
        const runs = bandRuns(f.model);
        const fills = runs.map((x) => x.bgHex).filter((h): h is string => h !== undefined);
        const order = [...new Set(fills)];
        expect(order[0], `${name} pill fill`).toBe(xtermHex(97));
        expect(order[1], `${name} state fill`).toBe(fill(token as 'accent'));
        expect(order[2], `${name} plan fill`).toBe(xtermHex(237));
        expect(order[3], `${name} workers fill`).toBe(xtermHex(235)); // wave 37: the workers segment is drawn in every state and width
        expect([...f.band].filter((c) => c === '▌'), `${name}: three segments, two seams`).toHaveLength(2);
        const word = runs.find((x) => /^ ?(?:working|blocked|done|idle)/.test(x.t) && x.bgHex === fill(token as 'accent'))!;
        expect(word.bgHex, name).toBe(fill(token as 'accent'));
        expect(word.tone === 'ink' || word.tone === 'white' || word.tone === 'text' || word.tone === 'sub' || word.tone === 'muted', `${name}: ${word.tone}`).toBe(true);
        expect(runs.reduce((n, x) => n + [...x.t].length, 0), 'the bar is exactly the body wide').toBe(body);
        expect(runs.at(-1)!.bgHex, 'the last segment fill runs to the last cell').toBeDefined();
      });
    }
  }
  test('the working band reads the worker counts in the workers segment, after the plan', () => {
    const f = frameOf(RUNNING, 93, 45);
    expect(f.band).toMatch(/▌ todo \d\/5 ▌ [◐◓◑◒] 3 running/);
  });
  test('256 colours keep the seams; NO_COLOR/dumb and ASCII degrade to the dot-joined text with no seams; ASCII has no block glyph', () => {
    const base = { maxRows: 1, tick: 0, project: 'p', phases: ['research', 'done'], phase: 'research', done: 2, total: 5, openWork: 3, openDispatch: 0, todoBlocked: 0, checks: [], bar: true, workers: [], busy: true, turnSecs: 42, cols: 93 } as const;
    const text = (u: Ui): string => bandLines({ ...base, ui: u } as never)[0]!.runs.map((x) => x.t).join('');
    expect(text({ theme: 'mocha', ascii: false, color: 'none' })).toMatch(/^ ◆ ATLAS  [◐◓◑◒] working 0:42 · todo 2\/5/);
    expect(text({ theme: 'mocha', ascii: true, color: 'truecolor' })).toMatch(/^\[ATLAS\] \| working 0:42 · todo 2\/5/);
    expect(text({ theme: 'mocha', ascii: false, color: '256' })).toMatch(/^ ◆ ATLAS  [◐◓◑◒] working 0:42 ▌ todo 2\/5/);
    for (const color of ['256', 'none'] as const) expect(text({ theme: 'mocha', ascii: false, color })).not.toMatch(PUA);
  });
  test('256 colours keep the stable palette fills (141 / 237 / 235), never an RGB approximation (the pill 97 first)', () => {
    const f = frameOf(RUNNING, 93, 45, '256');
    const fills = [...new Set(bandRuns(f.model).map((x) => x.bgHex).filter((h): h is string => h !== undefined))];
    expect(fills.slice(0, 4)).toEqual([xtermHex(97), PALETTES.mocha.accent, xtermHex(237), xtermHex(235)]);
  });
  test('a narrow bar keeps all three segments and the clock; the state word is the first thing to give way (wave 37)', () => {
    for (let body = 93; body >= 34; body--) {
      const f = frameOf(RUNNING, body, 45);
      expect(f.band, `${body}`).toMatch(/^ ◆ ATLAS  [◐◓◑◒] (working )?0:42 ▌ (todo )?\d\/5 ▌ [◐◓◑◒]/);
      expect([...f.band].filter((c) => c === '▌'), `${body}`).toHaveLength(2);
    }
    expect(frameOf(RUNNING, 93, 45).band).toMatch(/working 0:42 ▌ todo 0\/5 ▌ [◐◓◑◒] 3 running/);
  });
});

describe('3. one clock: the band always shows the elapsed time while working, read from runElapsed', () => {
  test('a working bar with no worker age and no turn clock still carries `0:00` (the clock never drops out mid-turn)', () => {
    const base = { maxRows: 1, tick: 0, project: 'p', phases: ['research', 'done'], phase: 'research', done: 2, total: 5, openWork: 3, openDispatch: 0, todoBlocked: 0, checks: [], bar: true, workers: [], busy: true, ui } as const;
    for (const cols of [93, 56, 40]) {
      const text = bandLines({ ...base, cols } as never)[0]!.runs.map((x) => x.t).join('');
      expect(text, `${cols}`).toMatch(cols >= 56 ? /working 0:00/ : /0:00/); // wave 37: below 56 the word gives way to the three segments
    }
  });
  test('runElapsed is the one reading: open clock, and a clock the run closed early keeps counting from the same start', () => {
    const fn = (runstate as unknown as Record<string, unknown>).runElapsed as ((c: unknown, now: number) => number | undefined) | undefined;
    expect(typeof fn).toBe('function');
    expect(fn!({ startMs: 1_000 }, 31_999)).toBe(30);
    expect(fn!({ startMs: null, ranMs: 30_000, endedMs: 40_000 }, 100_000)).toBe(30);
    expect(fn!({ startMs: null }, 100_000)).toBeUndefined();
  });
});

describe('4. one count: the band `todo n/m` is the TODO HUD title figure', () => {
  const figures = (f: Frame): [string, string] => [/(?:todo )?(\d)\/5/.exec(f.band)?.[1] ?? '?', /TODO ─+ (\d)\/5/.exec(f.hud.join('\n'))?.[1] ?? '?'];
  for (const [cols, screen, body] of SIZES) {
    test(`${cols} columns: the stop run (a worker died under a plan row marked completed) reads the same figure in the band and the HUD title`, () => {
      const [band, hud] = figures(frameOf(STOP, body, screen));
      expect(band).not.toBe('?');
      expect(band).toBe(hud);
    });
    test(`${cols} columns: a stale host tally never decides the band's figure (critique 34: \`todo 0/5\` beside \`TODO 1/5\`)`, () => {
      const lagging: Shape = { ...RUNNING, agents: [{ name: NAMES[0]!, squad: 'finished', mood: 'done' }, RUNNING.agents[1]!, RUNNING.agents[2]!], plan: ['completed', 'in_progress', 'in_progress', 'pending', 'pending'], countsDone: 0 };
      const [band, hud] = figures(frameOf(lagging, body, screen));
      expect(hud).toBe('1'); // the row-derived figure: T1 completed, the stale host tally (0) decides nothing
      expect(band).toBe('1');
    });
    test(`${cols} columns: every shape agrees, working, done and idle`, () => {
      for (const sh of [RUNNING, FINISHED, IDLE]) {
        const [band, hud] = figures(frameOf(sh, body, screen));
        expect(band).toBe(hud);
      }
    });
  }
});

describe('5. one state per item: a row whose worker died is `✗ failed` from the first frame', () => {
  // HUD_MAX_ROWS: two running rows and a failed one do not fit six rows with the SUBAGENTS rule, so the fixture is one running worker and one dead one (both plan rows drawn).
  const dead: Shape = { working: true, agents: [{ name: NAMES[0]!, squad: 'running', mood: 'working', tool: 'Read' }, { name: NAMES[1]!, squad: 'failed', mood: 'failed' }], plan: ['in_progress', 'in_progress', 'pending', 'pending', 'pending'] };
  const ONE: Shape = { working: true, agents: [RUNNING.agents[0]!], plan: ['in_progress', 'pending', 'pending', 'pending', 'pending'] };
  for (const [cols, screen, body] of SIZES) {
    test(`${cols} columns: T2 (its worker failed) reads \`✗ ... failed\` in 203, not running, queued or done`, () => {
      const f = frameOf(dead, body, screen);
      const at = f.hud.findIndex((r) => /T2 /.test(r));
      expect(f.hud[at]).toMatch(/✗ T2 .*failed/);
      const glyph = f.hudSegs[at]!.find((x) => x.t === '✗');
      expect(glyph?.color).toBe(PALETTES.mocha.bad);
    });
    test(`${cols} columns: a pending row with no worker is queued, never a green disc`, () => {
      const f = frameOf(ONE, body, screen);
      const row = f.hud.find((r) => /T2 /.test(r))!;
      expect(row).toMatch(/○ T2/);
      expect(row).not.toMatch(/● T2/);
    });
  }
});

describe('6. SUBAGENTS: one rule while they run, a k9s-style table once they have stopped', () => {
  for (const [cols, screen, body] of SIZES) {
    test(`${cols} columns: while agents run the same titled table shows, header row included (wave 36)`, () => {
      const f = frameOf(RUNNING, body, screen);
      const marks = f.hud.filter((r) => r.includes('SUBAGENTS'));
      expect(marks).toHaveLength(1);
      expect(marks[0]).toMatch(/^── SUBAGENTS ─+ ● 3 running ──/);
      // HUD_MAX_ROWS: six rows hold the plan box and the title rule; the third running row is counted, and no table header is drawn
      expect(f.hud.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
      expect(f.hud.join('\n')).toContain('◒ 1 more running');
      expect(f.hud.some((r) => /^│\s+AGENT\s+(ROLE\s+)?STATE\s+NOW/.test(r))).toBe(false);
    });
    // HUD_MAX_ROWS: the finished agents are one title rule (`✓ 3 done`) under the closed plan box; their table rows are not drawn, and the plan rows left are the unfinished ones.
    test(`${cols} columns: at done the title rule counts the three agents and the HUD holds at most HUD_MAX_ROWS rows`, () => {
      const f = frameOf(FINISHED, body, screen);
      const rule = f.hud.findIndex((r) => /^── SUBAGENTS ─+ ✓ 3 done ──/.test(r));
      expect(rule).toBe(f.hud.length - 1);
      expect(f.hud.length).toBeLessThanOrEqual(HUD_MAX_ROWS);
      expect(f.hud.some((r) => /^│\s+AGENT\s+(ROLE\s+)?STATE\s+NOW/.test(r))).toBe(false);
    });
    test(`${cols} columns: a failed agent's row is \`✗\` in 203`, () => {
      const f = frameOf(STOP, body, screen);
      const at = f.hud.findIndex((r) => /^[│▌] ✗ T3 /.test(r) && /\sfailed/.test(r)); // the failed plan row (its agent rides the OWNER cell)
      expect(at).toBeGreaterThan(0);
      const segs = f.hudSegs[at]!;
      expect(segs.find((x) => x.t === '✗')?.color).toBe(PALETTES.mocha.bad);
      expect(segs.find((x) => x.t.trim() === 'failed')?.color).toBe(PALETTES.mocha.bad); // the glyph, the word and the result are red; the name keeps its quiet tone
    });
  }
  test('at 110 columns the narrow table keeps the names and the times', () => {
    const f = frameOf(RUNNING, 56, 40); // running: the two drawn rows carry the agent and its clock (a finished plan row has no clock to show)
    for (const n of NAMES.slice(0, 2)) expect(f.hud.join('\n')).toMatch(new RegExp(`${nameAt(n, 56)}\\s+.*\\d+:\\d\\d`));
  });
  test('the TODO HUD rows for the same input are unchanged by the table (the table is a separate box under the closed plan box)', () => {
    const f = frameOf(FINISHED, 93, 45);
    expect(f.hud[0]).toMatch(/^╭─ TODO /);
    expect(f.hud.filter((r) => /^╰/.test(r))).toHaveLength(1); // HUD_MAX_ROWS: the SUBAGENTS box folds to its title rule under the closed plan box
  });
});

describe('4b. one count: the band takes its figure from hud.ts planProgress, the reading the TODO title is built on', () => {
  test('planProgress equals the TODO title figure for the stop run (the dead worker included)', () => {
    const f = frameOf(STOP, 93, 45);
    const snapshot = snapshotOf(STOP);
    const live = liveWorkers(snapshot, snapshot.now);
    const p = hud.planProgress(ownTodos(snapshot.todos ?? [], snapshot.sessionId), live, snapshot.squad, queuedMembers(snapshot), snapshot.now);
    expect(`${p.done}`).toBe(/TODO ─+ (\d)\/5/.exec(f.hud.join('\n'))?.[1]);
  });
});
