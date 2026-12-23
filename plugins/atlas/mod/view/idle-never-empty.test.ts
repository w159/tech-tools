// mods-g: an idle mod (no prompt, no plan, no agents, no runs) never reads as broken: no placeholder wording, and every frame
// that has the health in hand says the gates figure. The HUD's empty boxes (drawn without a health line) say `idle`.
import { describe, expect, test } from 'claude-code/testing';
import { panelWorld } from '../../contracts/panel-world';
import { uiFromEnv, type Run, type Ui } from '../design/atlas-ui';
import { healthLine, type Health } from '../data/idle-health';
import { hudLines } from './hud/hud';
import { healthCardRows } from './hud/hud-surface';
import { statusFrame } from './hud/status-frame';
import { healthStripRows } from './hud/strip-frame';
import { lineText, panelLines } from './panel/panel-layout';

const ui: Ui = { ...uiFromEnv({}), color: 'truecolor' };
const txt = (r: readonly Run[]): string => r.map((x) => x.t).join('').trimEnd();
const checks = ['completion', 'tripwire', 'routing', 'header'].map((id) => ({ id, ok: true, lines: 0, pass: 0 }));
const h: Health = { gates: { total: 4, green: 4, checks }, ctxPct: 18, tokens: 42_000, upSecs: 724, branch: 'main', version: '17.21.1' };
const BANNED = ['appear here', 'no tasks yet', 'none running yet', 'no runs yet'];
const GATES = /4 gates armed|gates +4 armed|GATES +.*4 gates · \d+ checks? · armed/; // R4 (round 5): the status tab's GATES head carries the count flush right; J1 (round 10): THE gates fact, `4 gates · 12 checks · armed`
const empty = { todos: [], agents: [], root: '/tmp/proj' } as never;
const empties = { workers: [], notes: [], gates: [], todos: [], core: null, lead: undefined };

const frames: { name: string; text: string; gates: boolean }[] = [];
for (const cols of [150, 110]) for (const rich of [true, false]) for (const line of [healthLine(h, ui), '']) {
  frames.push({ name: `HUD ${cols} rich=${rich} line=${line ? 'yes' : 'no'}`, text: hudLines(empty, { cols, maxRows: 14, ui, rich, reserve: true, idle: true, ...(line ? { healthLine: line } : {}) } as never).map(txt).join('\n'), gates: false });
}
for (const cols of [110, 80]) frames.push({ name: `STRIP ${cols}`, text: healthStripRows(h, { cols, ui }).map(txt).join('\n'), gates: true });
for (const cols of [57, 40]) frames.push({ name: `STATUS ${cols}`, text: statusFrame({ cols, room: 40, ui, kind: 'idle', phases: ['research', 'plan'], phase: '', spin: '*', todos: { done: 0, total: 0 }, gates: [], health: h, lead: false } as never).map(txt).join('\n'), gates: true });
for (const cols of [150, 110]) frames.push({ name: `CARD ${cols}`, text: healthCardRows(h, { cols, ui }).map(txt).join('\n'), gates: true });
for (const tab of ['route', 'team', 'channel', 'gates', 'core'] as const) for (const cols of [57, 37]) {
  const text = panelLines(panelWorld(tab, cols, ui, { rows: 40, phases: ['research', 'plan'], phase: '', run: { kind: 'idle', secs: 0, startMs: 0, frame: 0 }, health: h, ...empties } as never)).map((l) => lineText(l).trimEnd()).join('\n');
  frames.push({ name: `PANEL ${tab} ${cols}`, text, gates: tab === 'route' || tab === 'team' || tab === 'core' });
}

describe('an idle mod never looks empty or broken', () => {
  for (const f of frames) {
    test(`${f.name}: no placeholder wording${f.gates ? ' and the gates figure' : ''}`, () => {
      for (const b of BANNED) expect(f.text).not.toContain(b);
      if (f.gates) expect(f.text).toMatch(GATES);
    });
  }
});
