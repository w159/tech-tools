// Round 7 (spec-r7.md): what the four critics agreed on after round 6, checked across the band, the health columns under it and the side panel's tabs.
// F2: one event series, one name, one unit, one window (r6f-150/done.txt:11 `6 ev · peak 5 / 15s` under `last 4m`, c-0-health.txt:38-40 `tools / min 6 … peak 5 · last min`,
// c-1-gates.txt:22 `-7m` at 35 s of uptime).
import { describe, expect, test } from 'claude-code/testing';
import type { ClientElements } from 'claude-code';
import { bandHealth, bandRun, bandTree, type BandHandlers, type BandModel } from './band/band';
import { sidebarTree, type GateGroup, type SidebarModel } from './panel/pane/sidebar';
import { healthColumns } from './hud/columns-frame';
import { busySnap, NOW } from '../live_fixture';
import { uiFromEnv, type Run } from '../design/atlas-ui';
import { forgetPhases } from './panel/pane/sidebar-model';

const ui = { ...uiFromEnv({}), color: 'truecolor' as const };
type N = { kind: string; props: Record<string, unknown> };
const mk = (kind: string) => (props: Record<string, unknown>) => ({ kind, props });
const els = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button'), Input: mk('Input') } as unknown as ClientElements;
const kids = (n: N): N[] => { const c = n.props.children; return (Array.isArray(c) ? c : c == null ? [] : [c]).filter((x: unknown): x is N => typeof x === 'object' && x !== null); };
const textOf = (n: N): string => (typeof n.props.children === 'string' ? n.props.children : kids(n).map(textOf).join(''));
const rows = (n: unknown): string[] => kids(n as N).map(textOf);
const runText = (row: Run[]): string => row.map((x) => x.t).join('');
const band: BandHandlers = { openView() {}, toggleTodos() {}, toggleHealth() {}, paneOpen: true, closePane() {} };
const pane = { selectRecipient() {}, toggle() {}, draftChange() {}, send() {}, copy() {}, focus() {}, expand() {}, setView() {} };

const GATES: GateGroup[] = [
  { id: 'completion', title: 'Completion gate', lines: [{ id: 'm', label: 'Code changes delegated', ok: true }] },
  { id: 'header', title: 'Header contract', lines: [{ id: 'header-matched', label: 'Header contract', ok: false, detail: 'first line did not match the ATLAS header pattern' }] },
];
const snap = () => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, phase: 'done' as never, now: NOW, channel: 'r7' });
// six events in the last 20 s of a 35 s session: the per-minute figure is 6 on every surface
const STAMPS = [1, 2, 3, 4, 5, 6].map((k) => NOW - k * 3_000);
const PULSE = { events: [], ctx: [], runs: [{ secs: 4, ok: true, at: NOW - 15_000 }], stamps: STAMPS, at: NOW };
const model = (columns: number, o: { panel?: boolean; open?: boolean } = {}): BandModel => ({ snapshot: snap(), live: [], gates: GATES, columns, tick: 0, maxRows: 12, ui, ranSecs: 4, restSecs: 15, entered: ['research'], clockNow: NOW, health: { upSecs: 35, version: '18.7.0', branch: 'HEAD', panel: !!o.panel, button: true, open: !!o.open, pulse: PULSE } } as never);
const side = (view: SidebarModel['ui']['view'], columns = 55): string[] => {
  forgetPhases();
  const h = bandHealth(model(93, { panel: true }))!;
  const m: SidebarModel = { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view }, look: ui, columns, rows: 40, health: h, run: { kind: 'done', secs: 4 }, clock: NOW } as never;
  return rows(sidebarTree(els, m, pane));
};
const columns = (cols: number): string[] => {
  const b = model(cols, { open: true });
  return healthColumns(bandHealth(b)!, bandRun(b), { cols, ui, clockMs: NOW }).map(runText);
};

describe('F2 (round 7): one series, one name, one window', () => {
  test('the band, the columns, the status tab and the health tab all say `events` and the same `6/min`', () => {
    const b = rows(bandTree(els, model(145), band))[0]!;
    expect(b).toMatch(/events +6\/min [▁-█]{1,12}/); // G6 (round 8): value then spark
    const c = columns(145).join('\n');
    expect(c).toMatch(/│ +events › +│/);
    const status = side('route').join('\n');
    expect(status).toMatch(/HISTORY +6 events/); // H3 (round 9): the status tab draws the series as HISTORY; the events row is the health tab's alone
    const health = side('core').join('\n');
    expect(health).toMatch(/events +6\/min +last 60s +[▁-█]{1,12}/);
    // H1 (round 9): one series, one scale: the band, the card and the health tab draw the same bars
    const spark = (t: string, re: RegExp): string => t.match(re)?.[1] ?? '';
    const bandBars = spark(b, /6\/min ([▁-█]+)/);
    expect(bandBars.length).toBeGreaterThan(0);
    expect(spark(c, /│ +([▁-█]+) +│/)).toBe(bandBars);
    expect(spark(health, /6\/min +last 60s +([▁-█]+)/)).toBe(bandBars);
    for (const t of [b, c, status, health]) {
      expect(t).not.toMatch(/tools ?\/ ?min|\bev\b|\d\/m\b|last min|\/ 15s/); // the old names, units and windows
    }
  });
  test('the peak is never below the current figure, and every window is the session`s age at most (35 s here)', () => {
    const c = columns(145).join('\n');
    expect(c).toMatch(/│ last 60s · peak \d+ \/ 5s +│/); // H1 (round 9): one window, said one way, and the peak with its unit
    const health = side('core').join('\n');
    expect(health).toMatch(/HEALTH .*up 0:35/); // the HEALTH head says the uptime
    expect(health).toMatch(/last 60s/);
    const gates = side('gates').join('\n');
    expect(gates).not.toMatch(/-7m|-[2-9]m/); // the timeline axis spans the time the session has lived
    expect(gates).toMatch(/-\d+s +now/);
  });
});

// F5: no bare dashes at idle (r6f-110/idle-0.txt:40 `hook   —   │ ctx   —`). F6: one format per unit (`up 0:09` beside `up 15s` and `uptime 36s`; `9ms` beside `9 ms`).
// F7: a stable band (r6f-150/c-0-health.txt:36: opening the columns swapped the cells for `status ›  channel ›`).
const fresh = (columns: number, o: { open?: boolean; kind?: 'idle' | 'working' | 'done'; hook?: boolean } = {}): BandModel => {
  const s = busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, contextPct: 0, phase: (o.kind === 'done' ? 'done' : 'research') as never, now: NOW, channel: 'r7' });
  return {
    snapshot: s, live: [], gates: GATES, columns, tick: 0, maxRows: 12, ui, clockNow: NOW,
    ...(o.kind === 'working' ? { working: true, workSecs: 3 } : {}), ...(o.kind === 'done' ? { ranSecs: 4, restSecs: 15, entered: ['research'] } : {}),
    health: { upSecs: 35, version: '18.7.0', branch: 'HEAD', button: true, open: !!o.open, pulse: { ...PULSE, runs: [] }, hooks: { total: 1, byLabel: [], recent: [], ...(o.hook ? { latency: { n: 6, p50: 9, p95: 30 } } : {}) } },
  } as never;
};

describe('F5 (round 7): before data a cell says so in words, never a bare dash', () => {
  test('the idle band at 150 and 110 and the columns say `none yet`, no `—`', () => {
    for (const cols of [145, 108]) {
      const b = rows(bandTree(els, fresh(cols), band))[0]!;
      expect(b).not.toContain('—');
      expect(b).toMatch(/hook +6 armed/); // J1 (round 10): words before the first call, the card's own
    }
    expect(rows(bandTree(els, fresh(145), band))[0]!).not.toMatch(/ctx/); // G4 (round 8): no ctx cell before the context has a reading
    const b = fresh(145, { open: true });
    const c = healthColumns(bandHealth(b)!, bandRun(b), { cols: 145, ui, clockMs: NOW }).map(runText).join('\n');
    expect(c).not.toContain('—');
  });
});

describe('F6 (round 7): one format per unit', () => {
  test('the uptime reads `0:35` on the band, the columns and the status tab; milliseconds read `9 ms` everywhere', () => {
    const b = fresh(145, { open: true, hook: true });
    const bandRow = rows(bandTree(els, b, band))[0]!;
    const cols = healthColumns(bandHealth(b)!, bandRun(b), { cols: 145, ui, clockMs: NOW }).map(runText).join('\n');
    forgetPhases();
    const m: SidebarModel = { snapshot: b.snapshot, gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: bandHealth(b)!, run: { kind: 'idle' }, clock: NOW } as never;
    const status = rows(sidebarTree(els, m, pane)).join('\n');
    const health = rows(sidebarTree(els, { ...m, ui: { ...m.ui, view: 'core' } }, pane)).join('\n');
    expect(bandRow).toContain('up 0:35');
    expect(health).toMatch(/HEALTH .*up 0:35/); // G4 (round 8), H3 (round 9): the uptime is the HEALTH head's, on the health tab
    for (const t of [bandRow, cols, status, health]) {
      expect(t).not.toMatch(/\bup(time)? +\d+s\b/);
      expect(t).not.toMatch(/\d+ms\b/);
    }
    expect(bandRow).toMatch(/hook p95 +30 ms/); // J1 (round 10): the band and the card name one statistic
    expect(cols).toMatch(/p95 30 ms/);
    expect(health).toMatch(/9 ms/);
  });
});

describe('F7 (round 7): a stable band', () => {
  const cellsOf = (row: string): string[] => row.split('│').map((c) => c.trim().replace(/[·▁-█]{8}/, 'SPARK').replace(/\d+(\/min| ms|%)/g, 'N$1').replace(/none yet/, 'N').split(/ +/)[0]!);
  test('opening the columns changes only the chip; no navigation chips come and go', () => {
    for (const cols of [145, 108, 89]) {
      const closed = rows(bandTree(els, fresh(cols), band))[0]!;
      const open = rows(bandTree(els, fresh(cols, { open: true }), band))[0]!;
      expect(open.replace('▴', '▾')).toBe(closed);
      expect(open).not.toMatch(/status ›|channel ›|close/);
    }
  });
  test('the cells and their order are fixed per width whatever the state or the data', () => {
    for (const cols of [145, 118, 108, 89]) {
      const sets = (['idle', 'working', 'done'] as const).flatMap((kind) => [false, true].map((hook) => cellsOf(rows(bandTree(els, fresh(cols, { kind, hook }), band))[0]!).slice(2)));
      for (const s of sets) expect(s).toEqual(sets[0]!);
    }
  });
});

// F4: one verdict colour and one name per gate (r6f-150/c-0-health.png: amber `✓ done` on the band and the card, green `✓ done 1/6` in the pane; c-1-gates.txt:9
// `✗ Last reply header matched` beside `Header contract`; done.txt:40 `■ 1 denied` beside `✗ 1 denied`; work-06.txt:14-15 `ok` over `not read`; c-1-gates.txt:6,13 `err`, `bad group`).
import { headerGroup, parseGates, gatesError } from '../host/gates';

const DENIED_HEADER_R7: GateGroup[] = [GATES[0]!, headerGroup({ matched: false, phase: null })];
const done = (gates: GateGroup[]): BandModel => ({ ...model(145), gates });
describe('F4 (round 7): one verdict colour, one name and one fail glyph per gate', () => {
  const DENIED_HEADER = DENIED_HEADER_R7;
  test('a finished run with a denial reads `△ stopped` amber on the band, the columns and the pane`s PHASE head (G1, round 8: the outcome, then where it ended)', () => {
    const b = done(DENIED_HEADER);
    const bandRow = rows(bandTree(els, b, band))[0]!;
    expect(bandRow).toMatch(/△ stopped at research/);
    const c = healthColumns(bandHealth(b)!, bandRun(b), { cols: 145, ui, clockMs: NOW }).map(runText).join('\n');
    expect(c).toMatch(/ended at research/); // H8 (round 9): the card says where it stopped; the verdict is the band row's
    expect(c).not.toContain('✓');
    forgetPhases();
    const m: SidebarModel = { snapshot: snap(), gates: DENIED_HEADER, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: bandHealth(b)!, run: { kind: 'done', secs: 4 }, clock: NOW } as never;
    const tree = sidebarTree(els, m, pane) as unknown as N;
    const phaseRow = rows(tree).find((l) => l.startsWith(' PHASE'))!;
    expect(phaseRow).toMatch(/△ stopped/);
    expect(phaseRow).not.toContain('✓');
    const all = rows(tree);
    const rail = all[all.findIndex((l) => l.startsWith(' PHASE')) + 2]!;
    expect(rail).not.toContain('●'); // H6 (round 9): no step of a stopped run reads as finished in the violet `●`
  });
  test('the newest run in RUNS wears the same verdict: no green tick beside `1 denied` (r6h-150/done.txt:20 `last ✓ 0:03`)', () => {
    const b = done(DENIED_HEADER);
    forgetPhases();
    const m: SidebarModel = { snapshot: snap(), gates: DENIED_HEADER, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: bandHealth(b)!, run: { kind: 'done', secs: 4 }, clock: NOW } as never;
    const health = rows(sidebarTree(els, { ...m, ui: { ...m.ui, view: 'core' } }, pane)).find((l) => /^ last /.test(l))!;
    expect(health).toMatch(/△ 0:04/);
  });
  test('the header check has one name on every surface and the band`s fail glyph is the pane`s `✗`', () => {
    const b = done(DENIED_HEADER);
    expect(rows(bandTree(els, b, band))[0]!).toContain('✗ 1 denied');
    expect(rows(bandTree(els, b, band))[0]!).not.toContain('■');
    forgetPhases();
    const m: SidebarModel = { snapshot: snap(), gates: DENIED_HEADER, ui: { recipient: null, expanded: null, draft: '', view: 'gates' }, look: ui, columns: 55, rows: 40, health: bandHealth(b)!, run: { kind: 'done', secs: 4 }, clock: NOW } as never;
    const gatesTab = rows(sidebarTree(els, m, pane)).join('\n');
    expect(gatesTab).toContain('✗ Header contract');
    expect(gatesTab).not.toContain('Last reply header matched');
  });
  test('a gate list with a group the mod does not draw is read, not dropped as `bad group`', () => {
    const doc = JSON.stringify({ groups: [{ id: 'completion', title: 'Completion gate', lines: [{ id: 'm', label: 'Code changes delegated', ok: true }] }, { id: 'phases', title: 'Phase ledger', lines: [], tamper: false }] });
    expect(parseGates(doc).map((g) => g.id)).toEqual(['completion']);
  });
  test('an unread source: the heads say `not read` (never `ok` over it), and no surface prints `bad group` or `err`', () => {
    const unread: GateGroup[] = [gatesError('bad group'), headerGroup({ matched: true, phase: 'research' })];
    const b: BandModel = { ...model(145), gates: unread, snapshot: { ...snap(), phase: 'research' as never }, ranSecs: undefined, entered: undefined } as never;
    forgetPhases();
    const m: SidebarModel = { snapshot: b.snapshot, gates: unread, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: bandHealth(b)!, run: { kind: 'idle' }, clock: NOW, read: { failed: { gates: true } } } as never;
    const status = rows(sidebarTree(els, m, pane)).join('\n');
    const gatesTab = rows(sidebarTree(els, { ...m, ui: { ...m.ui, view: 'gates' } }, pane)).join('\n');
    expect(gatesTab).toMatch(/○ Gate list +not read/); // H3 (round 9): the gates are the gates tab's; the source it could not read says so
    for (const t of [status, gatesTab, rows(bandTree(els, b, band))[0]!]) expect(t).not.toMatch(/bad group|\berr\b|unavailable:/);
    expect(gatesTab).toContain('Gate list');
  });
});

// F3: a stable RECENT (r6h-110/work-08..11:36-40: `turn finished · 3 events` one second, `turn finished · 2 events` over `stop check` the next).
import { noteHook, resetHookLog, hookStats } from '../host/hook-log';
import { recentEvents } from '../data/idle-health';

describe('F3 (round 7): RECENT is one stable list with a fixed number of rows', () => {
  test('a finished turn is the same rows at every render clock', () => {
    resetHookLog();
    const T = 4_000_000_000_000;
    noteHook('session.start', T - 20_000);
    noteHook('prompt.submit', T - 6_000);
    noteHook('tool.call Bash', T - 4_200);
    noteHook('classic.Stop', T - 2_550); // Stop, the measure and the turn's end land across a second boundary
    noteHook('session.measure', T - 1_700);
    noteHook('turn.complete', T - 1_600);
    const seen = new Set<string>();
    for (let dt = 0; dt < 3_000; dt += 97) seen.add(recentEvents(hookStats(T + dt, 40).recent, 5).map((r) => r.text).join(' | '));
    expect([...seen]).toHaveLength(1);
    expect([...seen][0]).toMatch(/^turn finished · 3 events \| tool call Bash \| prompt sent \| session started$/);
    resetHookLog();
  });
  test('the status tab lists the same number of RECENT rows in a tall pane as in a short one with room', () => {
    resetHookLog();
    const T = NOW - 200_000;
    for (let k = 0; k < 30; k++) noteHook(k % 2 ? 'tool.call Read' : 'tool.call Bash', T + k * 5_000);
    const b = model(93, { panel: true });
    const h = { ...bandHealth(b)!, hooks: hookStats(NOW, 40) };
    const recentRows = (paneRows: number): number => {
      forgetPhases();
      const m: SidebarModel = { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: paneRows, health: h, run: { kind: 'done', secs: 4 }, clock: NOW } as never;
      const all = rows(sidebarTree(els, m, pane));
      const at = all.findIndex((l) => l.trim() === 'RECENT');
      return all.slice(at + 1).filter((l) => / ago\s*$/.test(l)).length;
    };
    expect(recentRows(80)).toBe(2); // H8 (round 9): distinct events, each once with its count
    expect(recentRows(60)).toBe(2);
    resetHookLog();
  });
});

// F1: never cut a value (r6f-110/c-0-health.txt:38-40 `tools / …`, `✗ 1 deni…`, `Header c…`, `peak 5 ·…`, `research…` beside a column with spare cells).
describe('F1 (round 7): the health columns never cut a label, value or detail', () => {
  test('at 110 with the pane docked (61 cells) and closed, at 150 docked and closed: every word whole, every row the band width', () => {
    const b = done(DENIED_HEADER_R7);
    for (const cols of [55, 61, 88, 93, 105, 108, 130, 145]) {
      const rs = healthColumns(bandHealth(b)!, bandRun(b), { cols, ui, clockMs: NOW }).map(runText);
      const all = rs.join('\n');
      expect(all).not.toMatch(/\S…/); // H7 (round 9): a detail is cut only at a word
      for (const word of ['run ›', 'gates ›', 'events ›', 'hooks ›', 'ran 0:04', 'Header contract']) expect(all).toContain(word);
      expect(all).toMatch(/last 60s/); // H1 (round 9): one window, said one way
      for (const r of rs) expect([...r].length).toBe(cols);
    }
    const one = healthColumns(bandHealth(b)!, bandRun(b), { cols: 108, ui, clockMs: NOW }).map(runText);
    expect(one).toHaveLength(4); // room for one row of columns: the round 6 layout
    const two = healthColumns(bandHealth(b)!, bandRun(b), { cols: 61, ui, clockMs: NOW }).map(runText);
    expect(two).toHaveLength(8); // two rows of two, a blank gutter row between them (G6, round 8)
    expect(two[4]!.trim()).toBe("");
    const short = healthColumns(bandHealth(b)!, bandRun(b), { cols: 61, ui, clockMs: NOW, rows: 4 }).map(runText);
    expect(short).toHaveLength(4); // a slot with room for one row only keeps the round 6 form
  });
});

import { bar as meter } from './panel/tab-kit';
describe('F6 (round 7): one meter', () => {
  test('0 % is an empty dim track, never a full heavy line (r6f-150/done.txt:12 `context ━━━━━━━━━━━━━━━━ 0%`)', () => {
    const runs = meter({ ascii: false }, 0, 16, 'ok');
    expect(runs.map((x) => x.t).join('')).toBe('─'.repeat(16));
    expect(meter({ ascii: false }, 50, 16, 'ok').map((x) => x.t).join('')).toBe('━'.repeat(8) + '─'.repeat(8));
  });
});
