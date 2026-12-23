// Idle health (wave 42): with no run yet the band, the HUD and the side panel show a small live health summary instead of empty placeholders
// (`todo -`, `no agents`, `no tasks yet`, `no agents yet`), and a clickable `▸ health` control expands it.
import { describe, expect, test } from 'claude-code/testing';
import type { ClientElements } from 'claude-code';
import { bandTree, type BandHandlers, type BandModel } from '../view/band/band';
import { liveWorkers } from './live';
import { busySnap, NOW } from '../live_fixture';
import { uiFromEnv } from '../design/atlas-ui';
import { healthCardRows, todoRows, agentRows } from '../view/hud/hud-surface';
import { bodyLines, lineText, type PanelModel } from '../view/panel/panel-layout';
import { panelWorld } from '../../contracts/panel-world';
import { textWidth } from '../design/theme';
import { composeSlot } from '../view/band/slot';

type Node = { kind: string; props: Record<string, any> };
const mk = (kind: string) => (props: Record<string, any>): Node => ({ kind, props });
const els = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button'), Input: mk('Input') } as unknown as ClientElements;
const kids = (n: Node): Node[] => {
  const c = n.props.children;
  return (Array.isArray(c) ? c : c == null ? [] : [c]).filter((x: unknown): x is Node => typeof x === 'object' && x !== null);
};
const all = (n: Node): Node[] => [n, ...kids(n).flatMap(all)];
const textOf = (n: Node): string => (n.kind === 'Text' || typeof n.props.children === 'string' ? String(n.props.children ?? '') : kids(n).map(textOf).join(''));
const buttons = (n: Node): Node[] => all(n).filter((x) => x.kind === 'Button');

const ui = { ...uiFromEnv({}), color: 'truecolor' as const };
const calls: string[] = [];
const handlers: BandHandlers = { openView: (v) => calls.push(`open:${v}`), toggleTodos: () => calls.push('board'), toggleHealth: () => calls.push('health') };
const green = (id: 'completion' | 'tripwire' | 'routing' | 'header') => ({ id, title: id, lines: [{ id, label: id, ok: true }] }) as any;
const GATES = [green('completion'), green('tripwire'), green('routing'), green('header')];
const HEALTH = { upSecs: 724, version: '17.21.1', branch: 'main', tokens: 42_000, open: false };
const idleSnap = (over: Record<string, unknown> = {}) => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, contextPct: 18, ...over } as never);
const model = (columns: number, over: Partial<BandModel> = {}): BandModel => ({ snapshot: idleSnap(), live: [], gates: GATES, columns, tick: 0, maxRows: 12, ui, health: HEALTH, ...over });
const firstRow = (b: BandModel, on: BandHandlers | null = handlers): string => textOf(kids(bandTree(els, b, on ?? undefined) as unknown as Node)[0]!);

describe('idle band shows live health', () => {
  for (const cols of [150, 110]) {
    test(`at ${cols}: idle, gates, ctx and the health button replace \`todo -\` and \`no agents\``, () => {
      const row = firstRow(model(cols));
      expect(row).toContain(' ◆ ATLAS  ◌ idle up 12:04');
      expect(row).toContain('◇ 4 gates armed ›'); // H6 (round 9): the count; J1 (round 10): the neutral armed mark, never a ✓ before a check ran
      if (cols >= 150) expect(row).toMatch(/ctx [━─]+ +18%/); // the ctx thin bar and its figure; a narrower band drops it first, before the hook figure
      else expect(row).toMatch(/hook +6 armed/); // F5 (round 7): words before the first call, never a bare dash; J1 (round 10): the card's own words
      expect(row).toContain('▾ health');
      expect(row).not.toContain('todo -');
      expect(row).not.toContain('no agents');
      expect(textWidth(row)).toBeLessThanOrEqual(cols);
    });
  }
  test('at 150 the context (no tokens, round 2) shows; the uptime is the card\'s, never the band\'s (round 2 D9: fixed slots, no `up`)', () => {
    const row = firstRow(model(150));
    expect(row).toMatch(/ctx [━─]+ +18%/);
    expect(row).not.toContain('tok');
    expect(row).toContain('up 12:04'); // v1 frame spec: the idle head carries the uptime
  });
  test('a denied gate reads ✗ and the count', () => {
    const bad = [...GATES.slice(0, 3), { id: 'header', title: 'header', lines: [{ id: 'header', label: 'header', ok: false }] }] as any;
    expect(firstRow(model(150, { gates: bad }))).toContain('✗ 1 denied');
  });
  test('an unknown context is never made up: G4 (round 8): no ctx cell at all before a reading (AA2, F5 round 7)', () => {
    const row = firstRow(model(150, { snapshot: idleSnap({ contextPct: 0 }), health: { ...HEALTH, tokens: null } }));
    expect(row).not.toMatch(/ctx/); // G4 (round 8): no ctx cell before the context has a reading
    expect(row).not.toMatch(/ctx [━─]* +\d/);
    expect(row).not.toContain('tok');
  });
  test('a run that ended this session adds no `last run` line (slice S2: the run seconds are the state word\'s alone, `done 2:14`)', () => {
    const rest = kids(bandTree(els, model(150, { ranSecs: 134, restSecs: 40 }), handlers) as unknown as Node).map(textOf).join('\n');
    expect(rest).not.toContain('last run');
    expect(rest).not.toContain('2:14');
    expect(firstRow(model(150, { snapshot: idleSnap({ phase: 'done' }), ranSecs: 134, restSecs: 4, entered: ['research', 'theory', 'test', 'validate', 'implement', 'verify'] }))).toContain('✓ done · 6/6'); // G1 (round 8): the outcome and the coverage
  });
  test('AA2: the band no longer carries a `last Ns` clock: the idle head is the uptime, the hook slot the latency', () => {
    const at = (secs: number) => firstRow(model(150, { health: { ...HEALTH, hooks: { total: 1, byLabel: [], recent: [], lastEventSecs: secs } } }));
    expect(at(7)).not.toContain('last');
    expect(at(7)).toContain('up 12:04');
  });
});

describe('the health button', () => {
  const btn = (b: BandModel): Node => {
    const x = buttons(bandTree(els, b, handlers) as unknown as Node).find((n) => n.props.key === 'band:health');
    if (!x) throw new Error('no health button');
    return x;
  };
  test('collapsed it reads ▾ health, expanded ▴ health (the selected chip): the toggle flips the chevron (D3, round 6)', () => {
    expect(textOf(btn(model(150)))).toBe(' ▾ health '); // round 3 (E8): a chip, one cell of padding each side
    expect(textOf(btn(model(150, { health: { ...HEALTH, open: true } })))).toBe(' ▴ health ');
  });
  test('it is distinguishable: accent text, a chevron, a hover style', () => {
    const b = btn(model(150));
    const text = all(b).find((n) => n.kind === 'Text')!;
    expect(text.props.color).toBeTruthy();
    expect(text.props.bold).toBe(true);
    expect(text.props.hover?.backgroundColor).toBeTruthy();
    expect(text.props.hover?.scope).toBeTruthy();
  });
  test('pressing it calls toggleHealth', () => {
    calls.length = 0;
    btn(model(150)).props.onPress();
    expect(calls).toEqual(['health']);
  });
  test('with no handlers wired (omp, fixtures) no button is drawn', () => {
    expect(firstRow(model(150), null)).not.toContain('health');
  });
});

describe('the working band keeps its facts and adds the health segments', () => {
  const working = (columns: number, health: boolean): string => {
    const snapshot = busySnap();
    return firstRow({ snapshot, live: liveWorkers(snapshot, NOW), gates: GATES, columns, tick: 0, maxRows: 12, ui, ...(health ? { health: HEALTH } : {}) });
  };
  for (const cols of [150, 110]) {
    test(`at ${cols} a running band shows the phase head with n/6, the gates chip and ctx, and the health chip (v1 frame spec)`, () => {
      const row = working(cols, true);
      expect(row).toMatch(/^ ◆ ATLAS {2}[◐◓◑◒] implement 5\/6 /); // G7 (round 8): the one spinner, the circle quarters
      expect(row).toContain('✓ 4 gates ok ›');
      if (cols >= 150) expect(row).toMatch(/ctx [━─]+ +12%/);
      expect(row).toContain('▾ health');
      expect(textWidth(row)).toBeLessThanOrEqual(cols);
      expect(working(cols, false)).not.toContain('health');
    });
  }
  test('golden: the 150 working band row', () => {
    expect(working(150, true).trimEnd()).toBe(WORKING_150);
  });
});
const WORKING_150 = ' ◆ ATLAS  ◐ implement 5/6 ▰▰▰▰▰▱            │  ✓ 4 gates ok ›     │ events none yet  │ hook  6 armed   │ ctx ━──────  12%                    ▾ health'; // AA2, F5: every slot is there before its first datum, in words; G7 (round 8): the one spinner

describe('the expanded health card (HUD)', () => {
  const h = { gates: { total: 4, green: 4, checks: ['completion', 'tripwire', 'routing', 'header'].map((id) => ({ id, ok: true, lines: 1, pass: 1 })) }, ctxPct: 18, tokens: 42_000, upSecs: 724, branch: 'main', version: '17.21.1', open: true };
  const text = (over: Record<string, unknown> = {}): string[] => healthCardRows({ ...h, ...over } as never, { cols: 110, ui }).map((r) => r.map((x) => x.t).join(''));
  test('ribbon, rows and closing rule', () => {
    const t = text();
    expect(t[0]!.trimEnd()).toMatch(/^ +▾ HEALTH +─+$/); // X4: the one title chip and a flat rule; the band under the card carries the pill
    expect(t.some((l) => /○ 4 gates armed · 0 checks yet/.test(l))).toBe(true); // AA4: nothing fired yet: one summary line, not four hollow rows
    expect(t.some((l) => /▰+▱+ 18%/.test(l)) && t.join('\n').includes('42k')).toBe(true);
    expect(t.some((l) => /last run/.test(l))).toBe(false); // the band says the run
  });
  test('a finished run is the runs row: a bar per run, the count and the one value (Z2: never the same figure as median and p90)', () => {
    const t = text({ pulse: { events: [], ctx: [], runs: [{ secs: 134, ok: true, at: 1 }] } });
    expect(t.some((l) => /[▁▂▃▄▅▆▇█]+\s+2:14 ok/.test(l))).toBe(true); // AA3: fewer than 3 runs is a one-line list
    expect(t.join('\n')).not.toMatch(/last run/);
  });
  test('only values the mod has: no ctx, no tokens, no branch', () => {
    const t = text({ ctxPct: undefined, tokens: undefined, branch: undefined }).join('\n');
    expect(t).not.toContain('ctx');
    expect(t).not.toContain('tokens');
    expect(t).not.toContain('branch');
  });
});

describe('empty HUD boxes say idle, never the gates figure again', () => {
  const o = { cols: 110, ui, reserve: true, healthLine: '✓ gates ok · ctx 18%' };
  test('TODO and SUBAGENTS', () => {
    const todo = todoRows([], o as never, { spacers: false, extras: false }).map((r) => r.map((x) => x.t).join('')).join('\n');
    const subs = agentRows([], o as never, { spacers: false, extras: false }).map((r) => r.map((x) => x.t).join('')).join('\n');
    for (const s of [todo, subs]) {
      expect(s).not.toMatch(/no tasks yet|none running yet/);
      expect(s).not.toContain('gates ok'); // round 2: the band says it once
    }
    expect(todo).toContain('idle');
    expect(subs).toContain('idle');
  });
});

describe('the side panel status view, idle', () => {
  const health = { gates: { total: 4, green: 4, checks: ['completion', 'tripwire', 'routing', 'header'].map((id) => ({ id, ok: true, lines: 1, pass: 1 })) }, ctxPct: 18, tokens: 42_000, upSecs: 724, branch: 'main', version: '17.21.1' };
  const world = (over: Partial<PanelModel> = {}): PanelModel => panelWorld('route', 57, ui, { rows: 40, todos: [], workers: [], gates: [], notes: [], run: { kind: 'idle', secs: 0, startMs: NOW }, health, ...over } as never);
  const rows = (m: PanelModel) => bodyLines(m);
  test('with a worker listed the status view is unchanged (no health rows)', () => {
    const t = rows(world({ workers: panelWorld('route', 57, ui).workers })).map(lineText).join('\n');
    expect(t).not.toContain('health:');
    expect(t).not.toMatch(/hooks\s+✓/);
  });
});

describe('the slot draws the open card while idle', () => {
  const hudIn = { todos: [], agents: [], root: '/tmp/proj', phases: { ids: ['plan'], active: 0 } };
  const bandIn = (rows: unknown[], maxRows: number | undefined): BandModel => model(110, { maxRows: maxRows ?? 12 });
  const input = (card?: never[][]) => ({ budget: 14, hasSlot: true, hudOn: true, runOn: false, columns: 110, hudIn, hudView: { cols: 110, tick: 0, ui }, running: false, agentsListed: false, orchestrated: false, now: NOW, bandIn, held: 0, ...(card ? { healthCard: card } : {}) }) as never;
  test('closed: no HUD rows; open: the card rows stand in the HUD', () => {
    expect(composeSlot(input()).hud).toHaveLength(0);
    const card = [[{ t: ' ◆ ATLAS  ▸ HEALTH' }], [{ t: 'hooks' }]] as never[][];
    expect(composeSlot(input(card)).hud).toHaveLength(2);
  });
  test('ATLAS_HUD=off: the band still draws the `▸ health` button, so the card it opens is shown too (wave 43)', () => {
    const off = (card?: never[][]) => ({ ...(input(card) as object), hudOn: false }) as never;
    const card = [[{ t: ' ◆ ATLAS  ▸ HEALTH' }], [{ t: 'hooks' }]] as never[][];
    expect(composeSlot(off()).hud).toHaveLength(0);
    expect(composeSlot(off(card)).hud).toHaveLength(2);
  });
});
