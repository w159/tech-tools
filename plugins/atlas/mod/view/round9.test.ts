// Round 9 (spec-r9.md): what every critic named after round 8, checked across the band, the health columns under it and the side panel's tabs.
// H1 one events series, H2 a steady HISTORY, H3 one name per view, H4 one control style (violet for the pill alone), H6 an honest stopped phase, H7 the 110 fit, H8 no dead rows.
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
const snap = () => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, phase: 'done' as never, now: NOW, channel: 'r9' });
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
const bars = (t: string, re: RegExp): string => t.match(re)?.[1] ?? '';

describe('H1: one events series', () => {
  test('the band, the card, the health tab and HISTORY draw the same bars from one bucket array; one window said one way', () => {
    const bandRow = rows(bandTree(els, model(145), band))[0]!;
    const b = model(145, { open: true });
    const card = healthColumns(bandHealth(b)!, bandRun(b), { cols: 145, ui, clockMs: NOW }).map(runText).join('\n');
    const health = side('core').join('\n');
    const status = side('route');
    const fromBand = bars(bandRow, /\/min ([▁-█]+)/);
    expect(fromBand.length).toBe(12); // a 90 s session: the full 60 s window, 12 buckets of 5 s
    expect(bars(card, /│ +([▁-█]{12}) +│/)).toBe(fromBand);
    expect(bars(health, /last 60s +([▁-█]+)/)).toBe(fromBand);
    // HISTORY's bottom row, at the same width, carries the same shape: a bucket is lit there exactly where the band's is above the baseline
    const histBottom = status[status.findIndex((l) => l.includes('HISTORY')) + 1 + status.slice(status.findIndex((l) => l.includes('HISTORY')) + 1).findIndex((l) => /┤/.test(l))]!;
    // J2 (round 10): HISTORY draws each bucket `cw` columns wide (the span fills the row): read one column per bucket (cw: the gcd of the runs of one glyph)
    const after = [...histBottom.slice(histBottom.indexOf('┤') + 1).trimEnd()];
    const runs: number[] = [];
    after.forEach((c, i) => { if (i && c === after[i - 1]) runs[runs.length - 1]!++; else runs.push(1); });
    const gcd = (a: number, b: number): number => (b ? gcd(b, a % b) : a);
    const cw = runs.reduce(gcd);
    const tail = after.filter((_, i) => i % cw === 0).slice(-12);
    expect(tail.map((c) => c !== '▁')).toEqual([...fromBand].map((c) => c !== '▁'));
    for (const t of [card, health]) expect(t).toContain('last 60s');
  });
  test('the rate falls to 0 a minute after the last event, and a quiet minute says so in words', () => {
    const later = { ...model(145), clockNow: NOW + 70_000, health: { ...model(145).health!, upSecs: 160, pulse: { events: [], ctx: [], runs: [], stamps: STAMPS, at: NOW + 70_000 } } } as BandModel;
    const row = rows(bandTree(els, later, band))[0]!;
    expect(row).toMatch(/0\/min +quiet/);
    expect(row).not.toMatch(/\/min [▁-█]/);
  });
});

describe('H2: a steady HISTORY', () => {
  test('a fixed slot: the same rows whether HOOKS is folded or open and however long RECENT is; a scale floor, the peak with its unit, palette tones only', () => {
    const shut = side('route');
    const open = side('route', { expanded: HOOKS_KEY });
    const slot = (r: string[]): number => r.findIndex((l) => /^ GATES/.test(l)) - r.findIndex((l) => /^ HISTORY/.test(l));
    expect(slot(shut)).toBeGreaterThan(4);
    expect(slot(open)).toBe(slot(shut));
    expect(open.findIndex((l) => /^ HISTORY/.test(l))).toBe(shut.findIndex((l) => /^ HISTORY/.test(l)));
    const head = shut.find((l) => /^ HISTORY/.test(l))!;
    expect(head).toMatch(/peak \d+ \/ 5s/);
    expect(head).toMatch(/last \d+m/);
    expect(shut.find((l) => /^ +\d+│/.test(l))).toMatch(/^ +4│/); // the y scale is printed and never below 4 events a bucket
    // with earlier sessions on record the head says the window is this session's, in whole phrases at 55 and at 38
    for (const columns of [55, 38]) {
      const head2 = side('route', { columns, hist: { runs: [{ secs: 3, ok: true, at: NOW - 600_000 }], minutes: [] } }).find((l) => /^ HISTORY/.test(l))!;
      expect(head2).toMatch(/session · last \d+m/);
      expect(head2).not.toContain('…');
    }
    // H7 (round 9): at 38 cells (the pane at 110) no head, rail or summary line is cut
    const narrow = side('route', { columns: 38 });
    for (const l of narrow.filter((x) => /^ (PHASE|HISTORY|GATES|HOOKS)/.test(x))) expect(l).not.toContain('…');
    const railRow = narrow[narrow.findIndex((l) => l.startsWith(' PHASE')) + 2]!;
    for (const w of railRow.split(/\s+/).filter((x) => /^[a-z]+$/.test(x))) expect(['research', 'theory', 'test', 'validate', 'implement', 'verify', 'res', 'theo', 'val', 'impl', 'ver']).toContain(w); // whole words or the one short set, never a cut label
  });
});

describe('H3: one name per view', () => {
  test('the band chip, the pane tab and the section say `health`; the HEALTH section is on the health tab only', () => {
    expect(rows(bandTree(els, model(145), band))[0]!).toMatch(/▾ health/);
    expect(side('core').join('\n')).toMatch(/^ HEALTH/m);
    expect(side('route').join('\n')).not.toMatch(/^ HEALTH\b/m); // J2 (round 10): RUNS, the cross-run trend, is back on the status tab beside HISTORY
    expect(side('route').join('\n')).not.toContain('vitals');
  });
});

describe('H4: violet is the pill\'s alone', () => {
  test('no tab, chip or card label is filled with the accent; the card labels are chips that open a view', () => {
    const accent = PALETTES[ui.theme].accent;
    forgetPhases();
    const b = model(93, { panel: true, open: true });
    const tree = sidebarTree(els, { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: bandHealth(b)!, run: { kind: 'done', secs: 4 }, clock: NOW } as never, pane) as unknown as N;
    const filled = all(tree).filter((n) => n.kind === 'Text' && n.props.backgroundColor === accent).map((n) => String(n.props.children));
    expect(filled.every((t) => t.includes('ATLAS'))).toBe(true);
    const card = healthColumns(bandHealth(b)!, bandRun(b), { cols: 145, ui, clockMs: NOW });
    expect(card.flat().filter((x) => x.press).every((x) => x.bgHex !== accent && /› $/.test(x.t))).toBe(true);
  });
});

describe('H6: an honest stopped phase, one clock', () => {
  test('the step a run stopped in is the amber hollow mark with its whole name, never the violet `●`', () => {
    forgetPhases();
    recordEntered('r9', contractSteps(snap().contract), 'research', 'working'); // J4 (round 10): the rail shows whole names, so the record of the step the run entered is wired here
    const b = model(93, { panel: true });
    const tree = sidebarTree(els, { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: bandHealth(b)!, run: { kind: 'done', secs: 4 }, clock: NOW, entered: ['research'] } as never, pane) as unknown as N;
    const r = rows(tree);
    const rail = r[r.findIndex((l) => l.startsWith(' PHASE')) + 2]!;
    expect(rail).toMatch(/△ research/);
    expect(rail).not.toContain('●');
  });
  test('the band and the pane read their uptime at the last beat\'s clock while it is fresh', () => {
    const before = S.beatClockMs;
    S.beatClockMs = 1_000_000;
    expect(shownClock(1_000_400)).toBe(1_000_000);
    expect(shownClock(1_000_000 + BEAT_FRESH_MS + 1)).toBe(1_000_000 + BEAT_FRESH_MS + 1);
    S.beatClockMs = before;
  });
});

describe('H7: the 110 fit', () => {
  test('the tab strip never touches the pane edge: the chips close up before any tab folds', () => {
    for (const cols of [36, 37, 38, 40]) {
      const f = stripLayout(cols, 'route', { gates: '1' });
      const used = f.lead + f.rows[0]!.reduce((n, t, i) => n + (i ? f.gap : 0) + 2 + [...t.label].length + (t.badge ? t.badge.length + 1 : 0), 0);
      expect(used).toBeLessThanOrEqual(cols - 1);
    }
  });
  test('the gates head drops whole phrases at 38, never `4 gate…`', () => {
    const t = side('gates', { columns: 38 }).join('\n');
    expect(t).toMatch(/GATES +(read failed +)?((2 gates · )?2 checks · )?1 denied/); // J1 (round 10): THE gates fact, its leading phrases dropped whole (a failed read says so first)
    expect(t).not.toMatch(/gate…|gates…|den…/); // the TIMELINE legend too drops whole phrases
  });
  test('one blank cell at least before the band\'s chip', () => {
    for (const cols of [145, 110, 100, 89, 70]) expect(rows(bandTree(els, model(cols), band))[0]!).toMatch(/ +▾ health/);
  });
});

describe('H8: no dead rows', () => {
  test('HOOKS is one summary line that opens on a press; RECENT lists distinct events with counts', () => {
    const shut = side('route');
    const head = shut.find((l) => /^ HOOKS/.test(l))!;
    expect(head).toMatch(/6 armed · 7 calls · p95 \d+ ms/); // J1 (round 10): THE hook figure: the calls and the statistic the band and the card name
    expect(head).toMatch(/▾ calls $/); // J3 (round 10): the toggle is a chip with a word, like every control
    expect(shut.filter((l) => /session\.start|prompt\.submit/.test(l))).toEqual([]);
    expect(side('route', { expanded: HOOKS_KEY }).some((l) => /tool call +5/.test(l))).toBe(true);
    expect(distinctEvents(RECENT, 5).map((e) => `${e.text} ${e.n}`)).toEqual(['tool call Bash 3', 'prompt sent 1']);
  });
  test('the card says what the band row does not: never its rate, its outcome word or its p50', () => {
    const b = model(145, { open: true });
    const bandRow = rows(bandTree(els, b, band))[0]!;
    const card = healthColumns(bandHealth(b)!, bandRun(b), { cols: 145, ui, clockMs: NOW }).map(runText).slice(1).join('\n');
    expect(bandRow).toMatch(/\d+\/min/);
    expect(card).not.toMatch(/\d+\/min|stopped at|p50/);
    expect(card).toMatch(/p95 41 ms/);
    expect(card).toMatch(/peak \d+ \/ 5s/);
  });
});
