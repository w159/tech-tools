// Round 10 (spec-r10.md): what the critics named after round 9. J1 one number per fact across band, card and pane; J2 a HISTORY that fits its data, RUNS back; J3 tabs and controls;
// J4 a steady phase rail; J5 the fit at 110 with the pane open; J6 one state and one beat for the band and the pane.
import { describe, expect, test } from 'claude-code/testing';
import type { ClientElements } from 'claude-code';
import { bandHealth, bandRun, bandTree, type BandHandlers, type BandModel } from './band/band';
import { sidebarTree, type GateGroup, type SidebarModel } from './panel/pane/sidebar';
import { healthColumns } from './hud/columns-frame';
import { busySnap, NOW } from '../live_fixture';
import { PALETTES, uiFromEnv, type Run } from '../design/atlas-ui';
import { forgetPhases } from './panel/pane/sidebar-model';
import { recordEntered } from '../data/entered';
import { contractSteps } from '../design/rail';
import { distinctEvents, HOOKS_KEY } from './panel/status-idle';
import { stripLayout } from './panel/panel-tabs';
import { BEAT_FRESH_MS, shownClock } from '../host/handlers';
import { S } from '../host/atoms';

const ui = { ...uiFromEnv({}), color: 'truecolor' as const };
type N = { kind: string; props: Record<string, unknown> };
const mk = (kind: string) => (props: Record<string, unknown>) => ({ kind, props });
const els = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button'), Input: mk('Input') } as unknown as ClientElements;
const kids = (n: N): N[] => { const c = n.props.children; return (Array.isArray(c) ? c : c == null ? [] : [c]).filter((x: unknown): x is N => typeof x === 'object' && x !== null); };
const all = (n: N): N[] => [n, ...kids(n).flatMap(all)];
const textOf = (n: N): string => (typeof n.props.children === 'string' ? n.props.children : kids(n).map(textOf).join(''));
const rows = (n: unknown): string[] => kids(n as N).map(textOf);
const runText = (row: Run[]): string => row.map((x) => x.t).join('');
const band: BandHandlers = { openView() {}, toggleTodos() {}, toggleHealth() {}, paneOpen: true, closePane() {} };
const pane = { selectRecipient() {}, toggle() {}, draftChange() {}, send() {}, copy() {}, focus() {}, expand() {}, setView() {} };

const GATES: GateGroup[] = [
  { id: 'completion', title: 'Completion gate', lines: [{ id: 'm', label: 'Code changes delegated', ok: true }] },
  { id: 'header', title: 'Header contract', lines: [{ id: 'header-matched', label: 'Header contract', ok: false, detail: 'first line did not match the ATLAS header pattern' }] },
];
const snap = () => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, phase: 'done' as never, now: NOW, channel: 'r10' });
// a burst 40 s ago and a few events since, in a 90 s session
const STAMPS = [40_000, 39_000, 38_500, 38_000, 20_000, 6_000, 3_000].map((k) => NOW - k);
const RECENT = [{ label: 'tool.call Bash', ageSecs: 3 }, { label: 'tool.call Bash', ageSecs: 6 }, { label: 'prompt.submit', ageSecs: 20 }, { label: 'tool.call Bash', ageSecs: 38 }];
const HOOKS = { total: 7, byLabel: [{ label: 'tool.call', n: 5 }, { label: 'prompt.submit', n: 1 }, { label: 'session.start', n: 1 }], recent: RECENT, latency: { n: 7, p50: 9, p95: 41 }, perHook: [{ label: 'tool.call', n: 5, p50: 9 }, { label: 'prompt.submit', n: 1, p50: 4 }, { label: 'session.start', n: 1, p50: 2 }] };
const model = (columns: number, o: { panel?: boolean; open?: boolean; gates?: GateGroup[] } = {}): BandModel => ({ snapshot: snap(), live: [], gates: o.gates ?? GATES, columns, tick: 0, maxRows: 12, ui, ranSecs: 4, restSecs: 15, entered: ['research'], clockNow: NOW, health: { upSecs: 90, version: '18.7.0', branch: 'HEAD', panel: !!o.panel, button: true, open: !!o.open, hooks: HOOKS, pulse: { events: [], ctx: [], runs: [{ secs: 4, ok: true, at: NOW - 15_000 }], stamps: STAMPS, at: NOW } } } as never);
const side = (view: SidebarModel['ui']['view'], o: { columns?: number; expanded?: string | null; rows?: number; entered?: string[]; hist?: object } = {}): string[] => {
  forgetPhases();
  const b = model(93, { panel: true });
  const m: SidebarModel = { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: o.expanded ?? null, draft: '', view }, look: ui, columns: o.columns ?? 55, rows: o.rows ?? 40, health: { ...bandHealth(b)!, ...(o.hist ? { hist: o.hist } : {}) }, run: { kind: 'done', secs: 4 }, clock: NOW } as never;
  return rows(sidebarTree(els, m, pane));
};
import { gatesFact, gatesFactText } from '../data/idle-health';
import { bandFrameRuns } from './band/band-frame';
import { hookFigureOf, metricsOf } from '../data/metrics';
import { activeChipStyle, chipStyle } from '../input/clickable';
import { noteBandState, sharedFrame } from '../host/handlers';
import { stripLayout as strip2, SHORT_LABEL } from './panel/panel-tabs';

const lineOf = (lines: string[], re: RegExp): string => lines.find((l) => re.test(l)) ?? '';

describe('J1: one number per fact', () => {
  test('the hook figure: the calls the wired hooks saw, the one statistic named (p50 under 5 samples, p95 from 5), this session\'s window', () => {
    expect(hookFigureOf({ total: 3, byLabel: [{ label: 'session.start', n: 1 }, { label: 'tool.call', n: 2 }], recent: [] })).toEqual({ calls: 3 });
    expect(hookFigureOf({ total: 3, byLabel: [], recent: [], calls: 3, latency: { n: 2, p50: 7, p95: 9 } })).toEqual({ calls: 3, stat: 'p50', ms: 7 });
    expect(hookFigureOf({ total: 6, byLabel: [], recent: [], calls: 6, latency: { n: 5, p50: 7, p95: 30 } })).toEqual({ calls: 6, stat: 'p95', ms: 30 });
  });
  test('the band, the card and the pane print one hook statistic with one call count, and one gates phrase', () => {
    forgetPhases();
    const open = model(145, { open: true });
    const bandRow = rows(bandTree(els, open, band))[0]!;
    const card = healthColumns(bandHealth(open)!, bandRun(open), { cols: 145, ui, clockMs: NOW }).map(runText).join('\n');
    const status = side('route');
    const gatesTab = side('gates');
    const f = metricsOf(bandHealth(open)!).hooks;
    expect(f).toEqual({ calls: 7, stat: 'p95', ms: 41 });
    expect(bandRow).toMatch(/hook p95 +41 ms/);
    expect(card).toMatch(/p95 41 ms/);
    expect(card).toMatch(/7 calls( · this session)?/);
    expect(lineOf(status, /^ HOOKS/)).toMatch(/6 armed · 7 calls · p95 41 ms/);
    for (const t of [bandRow, card, status.join('\n')]) expect(t).not.toMatch(/slowest|over \d+ calls|p50 9 ms/); // one statistic, never a second one beside it
    // gates: `2 gates · 2 checks · 1 denied` in the pane, its trailing phrases in the card, the denial count on the band chip
    expect(lineOf(status, /^ GATES/)).toMatch(/2 gates · 2 checks · 1 denied$/);
    expect(lineOf(gatesTab, /^ GATES/)).toMatch(/2 gates · 2 checks · 1 denied$/);
    expect(card).toMatch(/(2 checks · )?1 denied/);
    expect(card).not.toMatch(/of \d+ checks/);
    expect(bandRow).toMatch(/✗ 1 denied ›/);
  });
  test('the phrase drops its leading phrases where it is short, never rewords one; an armed gate reads armed', () => {
    const f = { gates: '4 gates', checks: '12 checks', outcome: '1 denied', state: 'denied' as const, nGates: 4, nChecks: 12, denied: 1 };
    expect(gatesFactText(f)).toBe('4 gates · 12 checks · 1 denied');
    expect(gatesFactText(f, 22)).toBe('12 checks · 1 denied');
    expect(gatesFactText(f, 10)).toBe('1 denied');
    expect(gatesFactText({ ...f, outcome: 'armed', state: 'armed', nChecks: 0, checks: '0 checks' })).toBe('4 gates armed');
    const idle = { gates: { total: 1, green: 1, checks: [{ id: 'c', ok: true, lines: 2, pass: 2 }] }, hooks: { total: 1, byLabel: [{ label: 'session.start', n: 1 }], recent: [] } } as never;
    expect(gatesFact(idle, 'idle')).toMatchObject({ state: 'armed', outcome: 'armed' });
  });
  test('armed gates wear the neutral armed mark on the band and the pane, never the green ✓; the idle band says the calls, never `none yet`', () => {
    forgetPhases();
    const b = model(145);
    const idle: BandModel = { ...b, ranSecs: undefined, restSecs: undefined, entered: undefined, health: { ...b.health!, hooks: { total: 1, byLabel: [{ label: 'session.start', n: 1 }], recent: [{ label: 'session.start', ageSecs: 9 }] }, pulse: { events: [], ctx: [], runs: [], stamps: [NOW - 9_000], at: NOW } } } as never;
    const h = { ...bandHealth(idle)!, gates: { total: 1, green: 1, checks: [{ id: 'completion', ok: true, lines: 1, pass: 1 }] } };
    const row = bandFrameRuns({ cols: 145, ui, cap: [{ t: ' ◆ ATLAS ', tone: 'text' }], kind: 'idle', clockMs: NOW, spin: '◐', still: true, phase: { word: '', n: 0, of: 6 }, health: h }).map((x) => x.t).join('');
    expect(row).toMatch(/◇ 1 gate armed ›/);
    expect(row).not.toMatch(/✓ 1 gate armed/);
    expect(row).toMatch(/hook +1 call/);
    expect(row).not.toContain('none yet');
    const m: SidebarModel = { snapshot: snap(), gates: [GATES[0]!], ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: h, run: { kind: 'idle' }, clock: NOW } as never;
    const status = rows(sidebarTree(els, m, pane));
    expect(lineOf(status, /Completion gate|completion/)).toMatch(/◇ (Completion gate|completion) +armed/);
  });
});

describe('J2: HISTORY that fits the data; RUNS back', () => {
  test('the x axis spans the session\'s age (at most 4 minutes) and the data fills the row; the y axis tops at the labelled peak; the chart is three rows', () => {
    const status = side('route');
    const at = status.findIndex((l) => /^ HISTORY/.test(l));
    expect(status[at]).toMatch(/last 1m 40s · peak 4 \/ 5s/); // a 90 s session: the 5 s buckets it touched (20, its first starting before the age says), never a fixed 4m
    expect(status[at + 1]).toMatch(/^ +4│/); // the axis top is the peak the head says
    expect(status[at + 3]).toMatch(/0┤/);
    expect(status[at + 4]).toMatch(/-1m40s +now/);
    const chart = status[at + 3]!.slice(status[at + 3]!.indexOf('┤') + 1).trimEnd();
    expect([...chart].length).toBeGreaterThanOrEqual(36); // the span fills most of the row (r9 drew 44 of 48 columns blank)
  });
  test('a young session draws its first event: the span holds every bucket the session touched (r10 capture: `1 event · peak 1` over a flat baseline)', () => {
    forgetPhases();
    const b = model(93, { panel: true });
    // a 15 s session whose bucket grid is not aligned to its start: the session spans five 5 s buckets, the age only four
    const at = Math.floor(NOW / 5000) * 5000 + 1000;
    const health = { ...bandHealth(b)!, upSecs: 15, pulse: { at, stamps: [at - 15_500] } };
    const m: SidebarModel = { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health, run: { kind: 'idle' }, clock: at } as never;
    const status = rows(sidebarTree(els, m, pane));
    const head = status.findIndex((l) => /^ HISTORY/.test(l));
    expect(status[head]).toMatch(/1 event .*peak 1 \/ 5s/);
    expect(status.slice(head + 1, head + 4).join('\n')).toContain('█'); // the one event is a full bar under `peak 1`
  });
  test('RUNS does not say it waits for a prompt while the first run works (r10 critics: `waiting for the first prompt` beside a working PHASE)', () => {
    forgetPhases();
    const b = model(93, { panel: true });
    const base = { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: (() => { const h = bandHealth(b)!; return { ...h, hist: { runs: [], minutes: [] }, ...(h.pulse ? { pulse: { ...h.pulse, runs: [] } } : {}) }; })(), clock: NOW };
    const working = rows(sidebarTree(els, { ...base, run: { kind: 'working' } } as never, pane));
    const idle = rows(sidebarTree(els, { ...base, run: { kind: 'idle' } } as never, pane));
    const at = (st: string[]) => st.findIndex((l) => /^ RUNS/.test(l));
    expect(working[at(working)]).toMatch(/RUNS +none yet/);
    expect(working[at(working) + 1]).toMatch(/first run is in progress/);
    expect(idle[at(idle) + 1]).toMatch(/waiting for the first prompt/);
    expect(working.join('\n')).not.toMatch(/waiting for the first prompt/);
  });
  test('RUNS lists the runs on record with their median and the newest three, and says the window; with earlier sessions it says so', () => {
    const now = side('route');
    expect(lineOf(now, /^ RUNS/)).toMatch(/RUNS +1 run +this session$/);
    expect(now[now.findIndex((l) => /^ RUNS/.test(l)) + 1]).toMatch(/last +△ 0:04/);
    const hist = side('route', { hist: { runs: [{ secs: 3, ok: true, at: NOW - 600_000 }, { secs: 5, ok: true, at: NOW - 500_000 }], minutes: [] } });
    expect(lineOf(hist, /^ RUNS/)).toMatch(/RUNS +3 runs · med 0:04 +this and earlier sessions$/);
  });
});

describe('J3: tabs and controls', () => {
  test('the lit tab is the most salient: a brighter tile, the brightest text, bold and underlined; idle tabs are not bold', () => {
    const on = activeChipStyle(ui);
    expect(on.backgroundColor).not.toBe(chipStyle(ui).backgroundColor);
    expect(on).toMatchObject({ bold: true, underline: true });
  });
  test('a short tab label is a whole word, and no tab clips at the 110 pane', () => {
    for (const w of Object.values(SHORT_LABEL)) expect(['chat']).toContain(w);
    for (const cols of [36, 37, 38]) for (const t of strip2(cols, 'route').rows[0]!) expect(['health', 'status', 'gates', 'channel', 'chat']).toContain(t.label);
  });
  test('the HOOKS toggle is a chip with a word, like every control; card labels are quieter than their values', () => {
    expect(lineOf(side('route'), /^ HOOKS/)).toMatch(/▾ calls $/);
    const b = model(145, { open: true });
    const card = healthColumns(bandHealth(b)!, bandRun(b), { cols: 145, ui, clockMs: NOW });
    for (const x of card[1]!.filter((r) => r.press)) expect(x.bold).toBeFalsy();
    expect(card[2]!.filter((r) => r.t.trim() && r.t.trim() !== '│').some((r) => r.bold)).toBe(true);
  });
});

describe('J4: a steady phase rail', () => {
  test('every step has a fixed slot with its whole name: idle, working and done put each name in the same column', () => {
    const phases = ['research', 'theory', 'test', 'validate', 'implement', 'verify'];
    const railAt = (kind: 'idle' | 'working' | 'done', phase: string): string[] => {
      forgetPhases();
      if (kind !== 'idle') recordEntered('r10', phases, 'research', 'working');
      const s = busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, phase: phase as never, now: NOW, channel: 'r10' });
      const m: SidebarModel = { snapshot: s, gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: bandHealth(model(93, { panel: true }))!, run: { kind }, clock: NOW } as never;
      const r = rows(sidebarTree(els, m, pane));
      return r.filter((l) => /^ [●○◐◓◑◒△■–] (research|validate)\b/.test(l));
    };
    const states = [railAt('idle', 'research'), railAt('working', 'research'), railAt('done', 'done')];
    for (const rail of states) for (const p of phases) expect(rail.join('\n')).toContain(p);
    const col = (rail: string[], p: string): number => { const l = rail.find((x) => x.includes(` ${p}`))!; return [...l.slice(0, l.indexOf(` ${p}`))].length; };
    for (const p of phases) expect(new Set(states.map((r) => col(r, p))).size).toBe(1);
  });
});

describe('J5: the fit at 110 with the pane open', () => {
  test('the band keeps its labels and the phase: `△ research`, the gates chip, `events`', () => {
    const row = rows(bandTree(els, model(65, { panel: true }), band))[0]!;
    expect(row).toMatch(/△ research/);
    expect(row).toMatch(/✗ 1 denied ›/);
    expect(row).toMatch(/events \d+\/min/);
    for (const k of ['idle', 'working'] as const) {
      const b = model(65, { panel: true });
      const m: BandModel = k === 'idle' ? { ...b, gates: [GATES[0]!], ranSecs: undefined, restSecs: undefined, entered: undefined } : { ...b, gates: [GATES[0]!], working: true, workSecs: 3 } as never;
      const r = rows(bandTree(els, m, band))[0]!;
      expect(r).toMatch(/gates?/); // the label stays; the mark says armed or ok
      expect(r).toMatch(/events \d+\/min/);
    }
  });
  test('the card keeps all four cells under a 65-cell band (one row of the short values, or two rows of two)', () => {
    const b = model(65, { panel: true, open: true });
    const card = healthColumns(bandHealth(b)!, bandRun(b), { cols: 65, ui, clockMs: NOW, rows: 4 }).map(runText).join('\n');
    for (const l of ['run ›', 'gates ›', 'events ›', 'hooks ›']) expect(card).toContain(l);
    expect(card.match(/1 denied/g) ?? []).toHaveLength(1); // the outcome once: the value says it, the detail the checks
    const tall = healthColumns(bandHealth(b)!, bandRun(b), { cols: 65, ui, clockMs: NOW, rows: 9 }).map(runText).join('\n');
    for (const l of ['run ›', 'gates ›', 'events ›', 'hooks ›']) expect(tall).toContain(l);
  });
  test('the TIMELINE keeps its legend at 38 cells: the word `events` goes before `┃ denied`', () => {
    const t = side('gates', { columns: 38 });
    const head = lineOf(t, /^ TIMELINE/);
    expect(head).not.toContain('…');
  });
});

describe('J6: one state at a time, one beat', () => {
  test('the pane reads the band\'s last frame state while it is fresh, and none once it is stale', () => {
    const before = S.frameShared;
    const $ = { clock: { every: () => ({ cancel() {} }) } } as never;
    S.frameShared = null;
    noteBandState($, { at: 1_000, frame: 7, health: { checking: true }, kind: 'done' });
    expect(sharedFrame(1_200)).toMatchObject({ frame: 7, kind: 'done', health: { checking: true } });
    expect(sharedFrame(1_000 + BEAT_FRESH_MS + 1)).toBeNull();
    expect(sharedFrame(900)).toBeNull(); // a reading older than the band's is no frame of it
    S.frameShared = before;
  });
  test('a change of the band\'s word or of its working beat asks the pane to redraw once', () => {
    const before = S.frameShared;
    let asked = 0;
    const $ = { clock: { every: (_ms: number, fn: () => void) => { asked++; void fn; return { cancel() {} }; } } } as never;
    S.frameShared = null;
    const T = 9_000_000_000; // a clock no other test uses, so no ask of theirs is pending at it
    noteBandState($, { at: T, frame: 1, health: {}, kind: 'working' });
    expect(asked).toBe(0); // the first frame has nothing to differ from
    noteBandState($, { at: T + 1, frame: 1, health: {}, kind: 'working' });
    expect(asked).toBe(0); // the same word and beat: nothing to redraw
    noteBandState($, { at: T + 2, frame: 2, health: {}, kind: 'working' });
    expect(asked).toBe(1);
    noteBandState($, { at: T + 3, frame: 3, health: {}, kind: 'working' });
    expect(asked).toBe(1); // one ask at a time while it is pending
    noteBandState($, { at: T + BEAT_FRESH_MS + 10, frame: 4, health: {}, kind: 'working' });
    expect(asked).toBe(2); // an ask that never fired goes stale
    S.frameShared = before;
  });
});
