// tab-reflow.test.ts: R036 and R037: a tab holds the same sections, in the same order, with no history as with plenty (idle, working, done), and a fresh session never leaves a tab with a header and one line.
import { describe, expect, test } from 'claude-code/testing';
import { tabFrame, tabText, type TabId, type TabIn } from './tabs-frame';
import { uiFromEnv, type Ui } from '../../design/atlas-ui';
import type { Health, HealthCheck } from '../../data/idle-health';
import type { CoreModel } from '../../data/core';
const ui: Ui = { ...uiFromEnv({}), color: 'truecolor' };
const checks: HealthCheck[] = [{ id: 'completion', ok: true, lines: 1, pass: 1 }, { id: 'routing', ok: true, lines: 8, pass: 8 }];
const GROUPS = checks.map((c) => ({ id: c.id, title: c.id, lines: [{ id: 'a', label: 'line a', ok: true, detail: 'ok' }] }));
const base = (o: Partial<Health> = {}): Health => ({
  gates: { total: 2, green: 2, checks }, version: '17.23.0', branch: 'master', team: 'off', upSecs: 185, ctxPct: 6, tokens: 64_000, window: 1_000_000,
  last: { secs: 5, done: 6, total: 6, agents: 0, failed: 0, endedAgo: 3 },
  hooks: { total: 12, byLabel: [{ label: 'tool.call', n: 6 }], lastEventSecs: 4, latency: { n: 12, p50: 3, p95: 5 }, recent: [] },
  pulse: { events: [], ctx: [], runs: [] },
  ...o,
});
const rich = base({
  hooks: { total: 12, byLabel: [{ label: 'tool.call', n: 6 }], lastEventSecs: 4, latency: { n: 12, p50: 3, p95: 5 }, recent: [{ label: 'tool.call Bash', ageSecs: 4, ms: 3 }, { label: 'turn.complete', ageSecs: 9, ms: 4 }] },
  pulse: { events: [0, 1, 0, 2, 2, 5, 2], ctx: [{ tokens: 52_000, pct: 5, at: 1 }, { tokens: 64_000, pct: 6, at: 2 }], runs: [{ secs: 33, ok: true, at: 1 }, { secs: 58, ok: false, at: 2 }] },
});
const core = (routes: unknown[]): CoreModel => ({ verdicts: [], offload: { kept: 0, returned: 0 }, routes } as unknown as CoreModel);
const route = { name: 'implement', cls: 'implement', effort: 'medium', transport: 'tmux', seats: [{ count: 1 }] };
const tab = (t: TabId, cols: number, o: Partial<TabIn> = {}): TabIn => ({ tab: t, cols, room: 60, ui, kind: 'idle', health: base(), gates: GROUPS, workers: [], todos: [], notes: [], channel: 'c', people: 1, recipient: null, flips: [], lead: false, ...o });
const sections = (a: TabIn): string[] => tabText(tabFrame(a)).flatMap((l) => (/^ ── ([A-Z]+) /.exec(l) ?? []).slice(1));
const full = (kind: TabIn['kind']): Partial<TabIn> => ({
  kind, health: rich, core: core([route]),
  workers: [{ name: 'alpha', state: kind === 'done' ? 'done' : 'running', detail: 'x', secs: 5 }],
  todos: [{ id: 't1', label: 'one', state: kind === 'done' ? 'done' : 'running' }],
  notes: [{ at: '10:00', from: 'lead', text: 'hello' }],
});
describe('R036 R037: sections do not reflow with the session state', () => {
  for (const cols of [48, 110]) for (const t of ['team', 'channel', 'gates', 'core', 'board'] as TabId[]) {
    test(`${t} at ${cols}: a fresh session lists the sections a busy one does`, () => {
      const busy = sections(tab(t, cols, full('working')));
      expect(busy.length).toBeGreaterThanOrEqual(2);
      expect(sections(tab(t, cols, { kind: 'idle', core: core([]) }))).toEqual(busy);
      expect(sections(tab(t, cols, { kind: 'idle', core: null }))).toEqual(busy);
    });
    test(`${t} at ${cols}: idle, working and done list the same sections`, () => {
      const idle = sections(tab(t, cols, full('idle')));
      expect(sections(tab(t, cols, full('working')))).toEqual(idle);
      expect(sections(tab(t, cols, full('done')))).toEqual(idle);
    });
  }
  test('a fresh core tab says what each empty section waits for', () => {
    const txt = tabText(tabFrame(tab('core', 48, { core: core([]) }))).join('\n');
    expect(txt).toContain('ROUTING');
    expect(txt).toMatch(/no routes yet/);
  });
  test('a fresh channel tab says what the empty RECENT log waits for', () => {
    const txt = tabText(tabFrame(tab('channel', 48))).join('\n');
    expect(txt).toMatch(/no hook events yet/);
  });
});
