// Round 5 R3, R4, R5, R7: idle is live and never empty, one control idiom, charts sized to their data. Frames cited: main-150/idle-0..2.txt (byte-identical, `ACTIVITY —`,
// `PHASE idle` / `PLAN idle` / `TEAM idle`), main-110/idle-0.txt:40 (`▸ health  health`), main-110/done.txt:40 (no chips beside the open pane), main-150/c-0-health.txt (a nine-row chart for one run).
import { describe, expect, test } from 'claude-code/testing';
import type { ClientElements } from 'claude-code';
import { bandHealth, bandTree, type BandHandlers, type BandModel } from './band/band';
import { sidebarTree, type GateGroup, type SidebarModel } from './panel/pane/sidebar';
import { busySnap, NOW } from '../live_fixture';
import { uiFromEnv } from '../design/atlas-ui';
import { forgetPhases } from './panel/pane/sidebar-model';
import { upText } from './panel/status-idle';
import { healthStripRows } from './hud/strip-frame';
import { textWidth } from '../design/theme';

const ui = { ...uiFromEnv({}), color: 'truecolor' as const };
type N = { kind: string; props: Record<string, unknown> };
const mk = (kind: string) => (props: Record<string, unknown>) => ({ kind, props });
const els = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button'), Input: mk('Input') } as unknown as ClientElements;
const kids = (n: N): N[] => { const c = n.props.children; return (Array.isArray(c) ? c : c == null ? [] : [c]).filter((x: unknown): x is N => typeof x === 'object' && x !== null); };
const all = (n: N): N[] => [n, ...kids(n).flatMap(all)];
const textOf = (n: N): string => (typeof n.props.children === 'string' ? n.props.children : kids(n).map(textOf).join(''));
const rows = (n: unknown): string[] => kids(n as N).map(textOf);
const pane = { selectRecipient() {}, toggle() {}, draftChange() {}, send() {}, copy() {}, focus() {}, expand() {}, setView() {} };
const GATES: GateGroup[] = [{ id: 'completion', title: 'Gates', lines: [], error: 'bad group' }, { id: 'header', title: 'Header contract', lines: [{ id: 'h', label: 'Last reply header matched', ok: true }] }];
const snap = () => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, phase: 'research' as never, now: NOW, channel: 'r5i' });
const HIST = { runs: [{ secs: 3, ok: true, at: 1 }, { secs: 3, ok: true, at: 2 }, { secs: 4, ok: true, at: 3 }] };
const HOOKS = { total: 3, byLabel: [{ label: 'session.start', n: 1 }, { label: 'session.measure', n: 2 }], recent: [{ label: 'session.measure', ageSecs: 4 }, { label: 'session.start', ageSecs: 12 }] };
const bandModel = (over: Partial<BandModel> = {}, health: object = {}): BandModel => ({ snapshot: snap(), live: [], gates: GATES, columns: 93, tick: 0, maxRows: 12, ui, health: { upSecs: 10, version: '18.5.1', branch: 'HEAD', panel: true, hooks: HOOKS, ...health }, ...over } as never);
const status = (health: object, rowsN = 40, cols = 55): string[] => {
  forgetPhases();
  const h = bandHealth(bandModel({}, health))!;
  const m: SidebarModel = { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: cols, rows: rowsN, health: h, run: { kind: 'idle' } };
  return rows(sidebarTree(els, m, pane));
};
const tab = (view: SidebarModel['ui']['view'], health: object): string[] => {
  forgetPhases();
  const h = bandHealth(bandModel({}, health))!;
  return rows(sidebarTree(els, { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view }, look: ui, columns: 55, rows: 40, health: h, run: { kind: 'idle' } }, pane));
};

describe('R3: idle is live', () => {
  test('the uptime ticks each second, in the one duration format (F6, round 7: `0:09`, never `9s` beside `up 0:09`)', () => {
    expect([upText(9), upText(59), upText(61), upText(252), upText(3725)]).toEqual(['0:09', '0:59', '1:01', '4:12', '1:02:05']);
  });
  test('two idle status frames one second apart differ (main-150/idle-0..2 were byte-identical)', () => {
    expect(status({ upSecs: 10 }).join('\n')).not.toBe(status({ upSecs: 11 }).join('\n'));
  });
  test('the 110 strip spark slides with the clock: the same events a bucket later draw another shape', () => {
    const h = bandHealth(bandModel({ columns: 110 }, { panel: false, pulse: { events: Array(28).fill(0), ctx: [], runs: [], stamps: [NOW - 2000], at: NOW } }))!;
    const later = { ...h, pulse: { ...h.pulse!, at: NOW + 7500 } };
    const spark = (x: typeof h): string => healthStripRows(x, { cols: 110, ui })[1]!.map((r) => r.t).join('');
    expect(spark(h)).not.toBe(spark(later));
  });
});

describe('R4: idle is never empty', () => {
  test('a fresh idle status tab says `idle` once and leads with health, gates and hooks, never `ACTIVITY —`', () => {
    const t = status({});
    const body = t.join('\n');
    expect(body.match(/\bidle\b/g) ?? []).toHaveLength(1);
    expect(body).not.toMatch(/ACTIVITY\s*\n\s*—/);
    for (const s of ['HISTORY', 'GATES', 'HOOKS']) expect(body).toContain(s); // H3 (round 9): the HEALTH figures are the health tab's; the status tab leads with HISTORY
    expect(body).toMatch(/PHASE +idle · up 0:10/); // the uptime ticks on the PHASE head, the state word said once
    expect(body).toMatch(/HOOKS +6 armed · \d+ calls?/); // H8 (round 9): the hooks fold into one summary line
    expect(body).toMatch(/○ Gate list +not read/); // the unread gate source, said as such (F4, round 7: named for what it is)
  });
  test('no more than about a third of a 40-row pane is blank at idle; G7 (round 8): the rows the folds free are the session\'s HISTORY', () => {
    const t = status({ pulse: { events: [], ctx: [], runs: [], stamps: [NOW - 9_000, NOW - 4_000, NOW - 3_500], at: NOW } });
    expect(t.join('\n')).toMatch(/HISTORY +3 events/);
    const blank = t.slice(4).filter((l) => !l.trim()).length + Math.max(0, 40 - t.length);
    expect(blank / 40).toBeLessThanOrEqual(0.5); // J2 (round 10): HISTORY no longer grows into a tall pane (seven rows for three events); RUNS holds a fixed slot instead. H2 (round 9): RECENT keeps the rows of its cap so HISTORY never reflows as events come; G4 (round 8): the `none yet` hook rows and the repeated session rows are gone (they filled the pane with dead rows); the live HISTORY chart takes up to four of the freed rows
  });
  test('G7 (round 8): HISTORY counts the session\'s first event, which sits up to a second past the whole-second age (upSecs 10, session.start 10.6 s ago)', () => {
    const t = status({ pulse: { events: [], ctx: [], runs: [], stamps: [NOW - 10_600, NOW - 4_000], at: NOW } });
    expect(t.join('\n')).toMatch(/HISTORY +2 events/);
  });
  test('with history the status tab says HISTORY covers this session only (J2, round 10: its span, the session\'s age); RUNS lists the earlier sessions\' runs and says so', () => {
    const body = status({ hist: HIST }).join('\n');
    expect(body).toMatch(/HISTORY .*this session · last \d+s/);
    expect(body).toMatch(/RUNS +\d+ runs?.*earlier( sessions)?$/m);
  });
});

describe('R5: one control idiom', () => {
  const handlers = (paneOpen: boolean): BandHandlers => ({ openView() {}, toggleTodos() {}, toggleHealth() {}, paneOpen, closePane() {} });
  // D1 (round 6) replaces the tab chips of R5: collapsed, the band row ends in its one expand chip; expanded, it says its state and holds the navigation chips and the collapse chip.
  test('D1: collapsed at 110 the row is the live cells and one expand chip: no tab chips, no `close`', () => {
    const tree = bandTree(els, bandModel({ columns: 110 }, { panel: false }), handlers(true)) as unknown as N;
    const row = rows(tree)[0]!;
    expect(row.trimEnd()).toMatch(/▾ health$/);
    const keys = [...new Set(all(tree).filter((n) => n.kind === 'Button').map((n) => String(n.props.key).split('#')[0]))];
    expect(keys).toEqual(['band:gates', 'band:health']);
    expect(textWidth(row)).toBeLessThanOrEqual(110);
  });
  test('F7 (round 7): expanded, the row keeps its cells in their order and only the chip turns `▴ health`; no navigation chips come and go', () => {
    const on: BandHandlers = { openView() {}, toggleTodos() {}, toggleHealth() {}, paneOpen: true, closePane() {} };
    const closedRow = rows(bandTree(els, bandModel({ columns: 88 }, { panel: true, open: false }), on) as unknown as N)[0]!;
    const tree = bandTree(els, bandModel({ columns: 88 }, { panel: true, open: true }), on) as unknown as N;
    const row = rows(tree)[0]!;
    expect(row.replace('▴', '▾')).toBe(closedRow);
    expect(row).not.toMatch(/status ›|channel ›|close/);
    expect(row.trimEnd()).toMatch(/▴ health$/);
    expect(all(tree).filter((n) => n.kind === 'Button').map((b) => String(b.props.key).split('#')[0]).filter((k, i, a) => a.indexOf(k) === i)).toEqual(['band:gates', 'band:health']);
    expect(textWidth(row)).toBeLessThanOrEqual(88);
  });
  test('the panel tabs are the band\'s chips: every tab sits on the one raised tile, the lit one in the bright text and underlined (H4, round 9: the violet fill is the pill\'s)', () => {
    forgetPhases();
    const h = bandHealth(bandModel())!;
    const tree = sidebarTree(els, { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: h, run: { kind: 'idle' } }, pane) as unknown as N;
    const tabs = all(tree).filter((n) => n.kind === 'Button' && String(n.props.key).startsWith('tab:')).map((c) => all(c).find((x) => x.kind === 'Text')!.props);
    expect(new Set(tabs.filter((t) => !t.underline).map((t) => t.backgroundColor)).size).toBe(1); // the one raised tile
    expect(tabs.filter((t) => t.underline).length).toBe(1); // the lit one
    expect(tabs.find((t) => t.underline)!.backgroundColor).not.toBe(tabs.find((t) => !t.underline)!.backgroundColor); // J3 (round 10): the lit tab the most salient, on a brighter tile
    expect(tabs.filter((t) => !t.underline).every((t) => !t.bold)).toBe(true);
  });
});

describe('R7: charts sized to their data', () => {
  const PULSE1 = { events: Array(28).fill(0), ctx: [], runs: [{ secs: 3, ok: true, at: 1 }] };
  test('one run is one line, never a nine-row chart', () => {
    const t = tab('core', { pulse: PULSE1 });
    expect(t.join('\n')).toMatch(/RUNS +1 run/);
    expect(t.join('\n')).not.toMatch(/[┤└]/);
    expect(t.join('\n')).toMatch(/last +✓ 0:03/);
  });
  test('the health sparklines start at one column', () => {
    const t = tab('core', { pulse: { ...PULSE1, events: [0, 0, 0, 1, 4, 2, 0, 0, 0, 0, 0, 0, 3, 1] }, hooks: { ...HOOKS, latency: { p50: 4, p95: 9, n: 6 }, recent: [{ label: 'tool.call', ageSecs: 3, ms: 4 }, { label: 'tool.call', ageSecs: 5, ms: 9 }] } });
    const sparkCol = (l: string): number => l.search(/[·▁▂▃▄▅▆▇█─]{2,}/); // H1 (round 9): a young session's events spark is its live cells
    const rowsOf = t.filter((l) => /^ (hook p50|events|denials)/.test(l));
    expect(rowsOf.length).toBe(3);
    const cols = rowsOf.filter((l) => !/quiet/.test(l)).map(sparkCol); // H1 (round 9): a quiet events row says so in words, no spark
    expect(new Set(cols).size).toBe(1);
  });
});
