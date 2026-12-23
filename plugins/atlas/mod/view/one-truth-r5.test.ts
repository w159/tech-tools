// R1 (round 5): one truth per number. The band, the tab badge, the gates tab, the health tab and the status tab read one figure for the denied
// count, the run count, the done count and the phase progress (live frames main-150/done.txt:4,40, c-1-gates.txt:6, c-0-health.txt:6,14,26).
import { describe, expect, test } from 'claude-code/testing';
import type { ClientElements } from 'claude-code';
import { bandHealth, bandTree, type BandHandlers, type BandModel } from './band/band';
import { sidebarTree, type GateGroup, type SidebarModel } from './panel/pane/sidebar';
import { busySnap, NOW } from '../live_fixture';
import { uiFromEnv } from '../design/atlas-ui';
import { forgetPhases } from './panel/pane/sidebar-model';
import { forgetEntered, recordEntered } from '../data/entered';
import { resetReads } from '../data/readinfo';

const ui = { ...uiFromEnv({}), color: 'truecolor' as const };
type N = { kind: string; props: Record<string, unknown> };
const mk = (kind: string) => (props: Record<string, unknown>) => ({ kind, props });
const els = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button'), Input: mk('Input') } as unknown as ClientElements;
const kids = (n: N): N[] => { const c = n.props.children; return (Array.isArray(c) ? c : c == null ? [] : [c]).filter((x: unknown): x is N => typeof x === 'object' && x !== null); };
const textOf = (n: N): string => (typeof n.props.children === 'string' ? n.props.children : kids(n).map(textOf).join(''));
const rows = (n: unknown): string[] => kids(n as N).map(textOf);
const band: BandHandlers = { openView() {}, toggleTodos() {}, toggleHealth() {}, paneOpen: true, closePane() {} };
const pane = { selectRecipient() {}, toggle() {}, draftChange() {}, send() {}, copy() {}, focus() {}, expand() {}, setView() {} };

// The live session's groups (main-150, a dump of the pane's gate groups): the completion source could not be read, the header check failed.
const GATES: GateGroup[] = [
  { id: 'completion', title: 'Gates', lines: [], error: 'bad group' },
  { id: 'header', title: 'Header contract', lines: [{ id: 'header-matched', label: 'Last reply header matched', ok: false, detail: 'first line did not match the ATLAS header pattern' }] },
];
const SIX = ['research', 'theory', 'test', 'validate', 'implement', 'verify'];
const snap = () => busySnap({ squad: [], activity: {}, comms: [], todos: [], todoGroups: [], counts: { done: 0, total: 0, byPhase: {} }, phase: 'done' as never, now: NOW, channel: 'r5' });
const HIST = { runs: [{ secs: 3, ok: true, at: 1 }, { secs: 3, ok: true, at: 2 }, { secs: 3, ok: true, at: 3 }] };
const PULSE = { events: Array(20).fill(0).map((_, i) => (i === 18 ? 6 : 0)), ctx: [], runs: [{ secs: 3, ok: true, at: 4 }] };
const bandModel = (): BandModel => ({ snapshot: snap(), live: [], gates: GATES, columns: 93, tick: 0, maxRows: 12, ui, ranSecs: 3, restSecs: 5, entered: ['research'], health: { upSecs: 40, version: '18.5.1', branch: 'HEAD', panel: true, hist: HIST, pulse: PULSE } } as never);
const side = (view: SidebarModel['ui']['view']): string[] => {
  forgetPhases();
  resetReads(); // a poll test earlier in the same bun process can leave a failed gates read behind (`GATES read failed`)
  const h = bandHealth(bandModel())!;
  const m: SidebarModel = { snapshot: snap(), gates: GATES, ui: { recipient: null, expanded: null, draft: '', view }, look: ui, columns: 55, rows: 40, health: h, run: { kind: 'done', secs: 3 } };
  return rows(sidebarTree(els, m, pane));
};

describe('R1: one truth per number', () => {
  test('denied: the band pill, the gates tab badge, the gates header, its DENIED cards and the health header all say 1', () => {
    const b = rows(bandTree(els, bandModel(), band))[0]!;
    expect(b).toContain('✗ 1 denied');
    const gates = side('gates');
    expect(gates[2]).toMatch(/gates 1\b/); // G2 (round 8): the count inside its tab chip
    expect(gates.join('\n')).toMatch(/GATES +\d+ gates? · \d+ checks? · 1 denied/); // what the numbers count, in words
    const denied = gates.slice(gates.findIndex((l) => l.includes('DENIED')));
    expect(denied.filter((l) => /▌ \S/.test(l) && !/first line/.test(l)).length).toBe(1); // one card: the header check, never the unread source
    expect(gates.join('\n')).toContain('NOT READ');
    const health = side('core');
    expect(health.join('\n')).toMatch(/✗ 1 denied/);
    expect(health.join('\n')).toMatch(/denials +1\b/);
  });
  test('phase progress: the band and the status tab both say `stopped at research` after a denied run that entered research alone (G1, round 8: the outcome and where it ended, never `done 1/6`)', () => {
    const b = rows(bandTree(els, bandModel(), band))[0]!;
    expect(b).toContain('stopped at research');
    expect(b).not.toContain('1/6');
    forgetPhases();
    const h = bandHealth(bandModel())!;
    const m: SidebarModel = { snapshot: { ...snap(), contract: { ...snap().contract, todoPhases: SIX as never } }, gates: GATES, ui: { recipient: null, expanded: null, draft: '', view: 'route' }, look: ui, columns: 55, rows: 40, health: h, run: { kind: 'done', secs: 3 } };
    // the panel reads the band's record (data/entered.ts): the band render recorded `research`
    forgetEntered();
    recordEntered('r5', SIX, 'research', 'working', 'band');
    recordEntered('r5', SIX, 'done', 'done', 'band');
    const status = rows(sidebarTree(els, m, pane)).join('\n');
    forgetEntered();
    expect(status).toMatch(/△ stopped at research · 1 denied/); // F4 (round 7): the run ended with a denial: the band's verdict
    expect(status).not.toMatch(/0\/0 done/); // the old `last run ✓ 0:03 0/0 done`
  });
  test('runs: the health header counts four runs and the last list says it shows three of them', () => {
    const health = side('core').join('\n');
    expect(health).toMatch(/4 runs/);
    expect(health).toMatch(/last 3 of 4/);
  });
});
