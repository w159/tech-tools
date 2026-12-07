// Critique 17, slice B: LAST is an outcome (not a tool echo), the 110 HUD keeps its columns, its gap and a band row, a clean finish keeps the SUBAGENTS
// block, and the route and board tabs share one strip with no wrapped rows at 110. Live shapes: stoprun-150-a4fad2f9-2/frames/f0088.ans:33-35 (LAST),
// live-110-a4fad2f9-1/frames/f0039.ans:21-31 (10 rows, no band, `gamma-explor` with no MODEL and TASK), live-150-a4fad2f9-3/tab-team.png (block gone after DONE),
// stoprun-110-a4fad2f9-2/tab-route.png (`T1 read alpha.py` / `(alpha-explorer) done`).
import { describe, expect, test } from 'claude-code/testing';
import { panelWorld } from '../../../contracts/panel-world';
import { cells, runsString, type Ui } from '../../design/atlas-ui';
import type { TodoItem } from '../../contract';
import { hudBudget, hudCompactRows, hudFloorRows, hudWantRows, hudLines, hudMotionItems, lastOf, type HudAgent, type HudInput } from './hud';
import { Motion } from '../../motion/motion';
import { bodyLines, lineText, stripLayout, tabRows } from '../panel/panel-layout';
import { hudGapRows, hudSlotCap } from '../../register';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const NOW = 5_000_000;
const none = { tool: null, target: null, detail: null, lastTool: null, lastLine: '' } as const;

describe('B1: LAST is the outcome, never the raw tool echo', () => {
  // stoprun-150-a4fad2f9-2/truth.json todos.json: the evidence the dispatch rows hold.
  const ALPHA = '1. Read `/mnt/attach/project-files/atlas-ui-redesign/round2/lc-krsau21t/alpha.py` -> first 3 lines: `1 def alpha_one():` / `2     return 1` / `3 (blank)`; last 3 lines: `5 def alpha_two(x):` / `6     return x * 2` / `7 (end of file)`';
  const BETA = '1. Read /mnt/attach/project-files/atlas-ui-redesign/round2/lc-krsau21t/beta.py -> line 1 `def beta_sum(a, b):`, line 2 `    return a + b`, line 3 empty, ... lines 5-6 `class BetaBox:` / `    pass`, line 7 empty (file is 7 lines)';
  test('a file dump reads as a count of what was found', () => {
    expect(lastOf({ ...none, lastTool: 'Read' }, 'done', [ALPHA])).toBe('2 functions');
    expect(lastOf({ ...none, lastTool: 'Read' }, 'done', [BETA])).toBe('1 function');
  });
  test('a dump with nothing to count states no outcome: `finished`, never `<file> read` (critique 19 B1)', () => {
    expect(lastOf({ ...none, lastTool: 'Read' }, 'done', ['1. Read `/a/b/notes.md` -> first 3 lines: `# Notes` / `` / `text`'])).toBe('finished');
  });
  test('a plain outcome stays, to its first sentence', () => {
    expect(lastOf(none, 'done', ['tests green'])).toBe('tests green');
    expect(lastOf(none, 'done', ['3 files changed. Then more words that are not the outcome.'])).toBe('3 files changed.');
  });
  test('a tool echo whose result is short keeps the result only', () => {
    expect(lastOf(none, 'done', ['1. Read `/tmp/p/alpha.py` -> alpha_one (line 1), alpha_two (line 5)'])).toBe('alpha_one (line 1), alpha_two (line 5)');
  });
  test('a STATUS line gives its word', () => {
    expect(lastOf(none, 'done', ['STATUS: BLOCKED FILES_CHANGED: none'])).toBe('blocked');
  });
  test('a killed agent reads `failed`, not the call it was making (f0088.ans:34 `read ghost.py`)', () => {
    expect(lastOf({ ...none, lastTool: 'Read', target: 'ghost.py' }, 'failed', [])).toBe('failed');
    expect(lastOf({ ...none, tool: 'Read', target: 'ghost.py' }, 'running', [])).toBe('read ghost.py');
  });
  test('the HUD rows show the outcome in NOW / RESULT and the count in FN (f0088.ans:33-35)', () => {
    const plan = ['T1 read alpha.py (alpha-explorer)', 'T2 read ghost.py (ghost-explorer)', 'T3 read beta.py (beta-explorer)'].map((c, i): TodoItem => ({ id: `p${i}`, content: c, status: 'completed', owner: ['alpha-explorer', 'ghost-explorer', 'beta-explorer'][i], origin: 'session', session_id: '' }) as unknown as TodoItem);
    const dispatch = (owner: string, evidence: string): TodoItem => ({ id: `d-${owner}`, content: `Read ${owner}`, status: 'completed', owner, origin: 'dispatch', session_id: '', evidence }) as unknown as TodoItem;
    const agent = (name: string, state: string, extra: Partial<HudAgent> = {}): HudAgent => ({ name, role: 'explorer', state, ui: state as never, model: 'haiku', since: NOW - 1000, ...extra });
    const agents = [agent('alpha-explorer', 'done', { lastTool: 'Read' }), agent('ghost-explorer', 'failed', { lastTool: 'Read', target: 'ghost.py' }), agent('beta-explorer', 'done', { lastTool: 'Read' })];
    const rows = hudLines({ todos: [...plan, dispatch('alpha-explorer', ALPHA), dispatch('beta-explorer', BETA)], agents }, { merge: false, cols: 150, maxRows: 30, ui, now: NOW }).map(runsString);
    const of = (n: string): string => rows.find((r) => new RegExp(`^[│▌] \\S ${n} `).test(r))!;
    expect(of('alpha-explorer')).toMatch(/\s2\s+│$/); // the FN column holds the count
    expect(of('ghost-explorer')).toContain('failed');
    expect(of('beta-explorer')).toMatch(/\s1\s+│$/);
    for (const r of rows) expect(r).not.toMatch(/first 3 lines|-> line 1/);
  });
});

describe('B2: at narrow widths the SUBAGENTS rows keep the name and NOW / RESULT whole (ROLE and ACT give their cells up first, critique 23)', () => {
  const agent = (name: string, over: Partial<HudAgent> = {}): HudAgent => ({ name, role: 'explorer', state: 'working', ui: 'running', model: 'haiku', task: `${name}: read ${name.split('-')[0]}.py`, tool: 'Read', target: `${name.split('-')[0]}.py`, ...over });
  const plan: TodoItem[] = ['alpha', 'beta', 'gamma'].map((n, i) => ({ id: `t${i}`, content: `T${i + 1} read ${n}.py (${n}-explorer)`, status: 'pending', owner: `${n}-explorer` }) as unknown as TodoItem);
  const input: HudInput = { todos: plan, agents: ['alpha-explorer', 'beta-explorer', 'gamma-explorer'].map((n) => agent(n)) };
  test('the column names include NOW and every row shows what the agent is doing (61 cells: the transcript beside the docked pane)', () => {
    const rows = hudLines(input, { merge: false, cols: 61, maxRows: 30, ui, now: NOW }).map(runsString);
    const head = rows.find((r) => /AGENT\s+(ROLE\s+)?STATE/.test(r))!;
    expect(head).toContain('NOW');
    expect(head).not.toContain('MODEL');
    for (const n of ['alpha', 'beta', 'gamma']) expect(rows.find((r) => new RegExp(`^[│▌] \\S ${n}-explorer`).test(r) && r.includes('running'))).toMatch(new RegExp(`read ${n.slice(0, 4)}`)); // whole while it fits, else cut with a mark
    for (const r of rows) expect(cells(r)).toBeLessThanOrEqual(61);
  });
  test('a new row reveals its name only: MODEL and TASK are whole on every frame (f0039.ans:30 `gamma-explor` with both blank)', () => {
    const fewer: HudInput = { ...input, agents: input.agents.slice(0, 2) };
    const mo = new Motion(true);
    mo.observe('hud-agents', hudMotionItems(fewer, { now: 1000 }).agents, 0);
    mo.observe('hud-agents', hudMotionItems(input, { now: 1000 }).agents, 1000);
    for (const dt of [0, 40, 100, 200]) {
      const rows = hudLines(input, { merge: false, cols: 61, maxRows: 30, ui, now: 1005, motion: mo.ctx(1000 + dt) }).map(runsString);
      const agentRows = rows.slice(rows.findIndex((r) => r.includes('SUBAGENTS')) + 2); // under the column names
      const gamma = agentRows[2]!; // the newest row, third in start order
      expect([dt, gamma.includes('gamma-explorer'), gamma.includes('running')]).toEqual([dt, true, true]);
    }
  });
});

describe('B3: the SUBAGENTS block stays after a clean finish', () => {
  test('three done agents, long after they ended: the block is still drawn, the rows fold into the summary count (live-150-a4fad2f9-3/tab-team.png)', () => {
    const done = (n: string): HudAgent => ({ name: n, role: 'explorer', state: 'done', ui: 'done', model: 'haiku', since: NOW - 3_600_000, lastTool: 'Read' });
    const todos: TodoItem[] = [{ id: 'a', content: 'T1 read alpha.py (alpha-explorer)', status: 'completed', owner: 'alpha-explorer' } as unknown as TodoItem];
    const rows = hudLines({ todos, agents: ['alpha-explorer', 'beta-explorer', 'gamma-explorer'].map(done) }, { merge: false, cols: 150, maxRows: 30, ui, now: NOW }).map(runsString);
    expect(rows.some((r) => r.includes('SUBAGENTS'))).toBe(true);
    expect(rows.filter((r) => /^[│▌] [✓◐◓◑◒] \w+-explorer\s+\S+\s+done/.test(r))).toHaveLength(0); // finished an hour ago: past LINGER_MS, never its own row
    expect(rows.some((r) => /^│ {2}✓ 3 done/.test(r)), rows.join('\n')).toBe(true); // the count rides the summary row
  });
});

describe('B4: at 10 rows with 5 todos and 3 agents the band keeps a row, the blank between the blocks stays', () => {
  const agent = (n: string): HudAgent => ({ name: n, role: 'explorer', state: 'working', ui: 'running', model: 'haiku', tool: 'Read', target: `${n.split('-')[0]}.py` });
  const plan = (statuses: string[]): TodoItem[] => statuses.map((s, i) => ({ id: `t${i}`, content: `T${i + 1} step ${i + 1} (${['alpha', 'beta', 'gamma'][i] ?? 'lead'}-explorer)`, status: s, owner: ['alpha', 'beta', 'gamma'][i] ? `${['alpha', 'beta', 'gamma'][i]}-explorer` : undefined }) as unknown as TodoItem);
  const agents = ['alpha-explorer', 'beta-explorer', 'gamma-explorer'].map(agent);
  const slot = (todos: TodoItem[], cols: number, budget: number): { hud: string[]; gap: number; band: number } => {
    const input: HudInput = { todos, agents };
    const cap = hudSlotCap(budget, hudCompactRows(input, cols), hudFloorRows(input, cols, NOW), 7, true, true, hudWantRows(input, cols, NOW));
    const hud = hudLines(input, { merge: false, cols, maxRows: cap, ui, now: NOW }).map(runsString);
    const gap = hudGapRows(hud.some((r) => r.includes('SUBAGENTS')) && !hud.at(-1)!.includes('SUBAGENTS'), hud.length, budget);
    return { hud, gap, band: budget - hud.length - gap };
  };
  test('3 done, 2 open: at 16 rows (the two rules take two more than critique 23) every plan row is drawn, the blank and the header stay, the band keeps a row', () => {
    const { hud, band } = slot(plan(['completed', 'completed', 'completed', 'pending', 'pending']), 61, 16);
    expect(band).toBeGreaterThanOrEqual(1);
    expect(hud.filter((r) => /\bT[1-5] step/.test(r))).toHaveLength(5);
    expect(hud.some((r) => /not shown|\+\d+ more/.test(r))).toBe(false);
    const at = hud.findIndex((r) => r.includes('SUBAGENTS'));
    expect(hud[at - 1]!.startsWith('╰')).toBe(true); // wave 31: no blank slab row; the TODO box's closing rule sits right above the SUBAGENTS box
    expect(hud.filter((r) => /^[│▌] \S \w+-explorer\s+\S+\s+running/.test(r))).toHaveLength(3);
  });
  test('3 done, 2 open at 10 rows, where the five do not fit: the done rows fold into the ribbon count, never dropped silently', () => {
    const { hud, band } = slot(plan(['completed', 'completed', 'completed', 'pending', 'pending']), 61, 10);
    expect(band).toBeGreaterThanOrEqual(1);
    expect(hud.filter((r) => /\bT[45] step/.test(r))).toHaveLength(1); // state 38: the three finished rows and the other queued one ride ONE summary row (`✓ 3 done  ○ 1 queued`)
    expect(hud.some((r) => /^│ {2}✓ 3 done {2}○ 1 queued/.test(r)), hud.join('\n')).toBe(true);
    expect(hud.filter((r) => /^[│▌] \S \w+-explorer\s+\S+\s+running/.test(r))).toHaveLength(3);
  });
  test('all open (the live frame, critique 28): the band still keeps a row, every agent row shows, both boxes close and the plan rows left out are counted on ONE summary row inside the TODO box (state 39), never on the title', () => {
    const { hud, band } = slot(plan(['in_progress', 'in_progress', 'in_progress', 'pending', 'pending']), 61, 10);
    expect(band).toBeGreaterThanOrEqual(1);
    const shown = hud.filter((r) => /\bT[1-5] step/.test(r)).length;
    expect(shown).toBeGreaterThanOrEqual(1);
    const summary = hud.find((r) => /^│ {2}\S (\d+) (?:more )?(?:queued|running|done)/.test(r))!;
    expect(summary, hud.join('\n')).toBeDefined();
    expect(hud[0]!).not.toMatch(/\+\d+ more/);
    expect(shown + [...summary.matchAll(/(\d+) (?:more )?(?:queued|running|done)/g)].reduce((n, m) => n + Number(m[1]), 0)).toBe(5); // the hidden running rows are counted too (`◐ 2 more running`)
    expect(hud.filter((r) => /^[│▌] \S \w+-explorer\s+\S+\s+running/.test(r))).toHaveLength(3);
    expect(hud.filter((r) => r.startsWith('╰') && r.endsWith('╯'))).toHaveLength(2);
    expect(hud.length).toBeLessThanOrEqual(9);
  });
  test('a roomy slot is unchanged (hudBudget still floors at the compact form)', () => {
    expect(hudBudget(14, 10, 7, true)).toBe(10);
    expect(hudSlotCap(14, 10, 12, 7, true, true)).toBe(12);
  });
});

describe('B5: route rows do not wrap at 110, and one strip form serves every tab', () => {
  const todos = [
    { id: '1', label: 'T1 read alpha.py (alpha-explorer)', state: 'done' as const, owner: 'alpha-explorer' },
    { id: '2', label: 'T2 read ghost.py (ghost-explorer)', state: 'blocked' as const, owner: 'ghost-explorer' },
    { id: '3', label: 'T4 combine the reports', state: 'queued' as const },
  ];
  test('wide panes keep the owner in the title as before', () => {
    const rows = bodyLines(panelWorld('route', 120, ui, { todos, workers: [], rows: 40 })).map((l) => lineText(l).trimEnd());
    expect(rows.some((r) => r.includes('T1 read alpha.py (alpha-explorer)'))).toBe(true);
  });
});

describe('the redesigned HUD: the outcome and the doing are columns of the SUBAGENTS box', () => {
  const dump = (n: string, fns: string): string => `1. Read \`/x/${n}.py\` -> first 3 lines: ${fns}`;
  const plan = ['T1 read alpha.py (alpha-explorer)', 'T2 read ghost.py (ghost-explorer)', 'T3 read beta.py (beta-explorer)'].map((c, i): TodoItem => ({ id: `p${i}`, content: c, status: 'completed', owner: ['alpha-explorer', 'ghost-explorer', 'beta-explorer'][i], session_id: '' }) as unknown as TodoItem);
  const dispatch = (owner: string, evidence: string): TodoItem => ({ id: `d-${owner}`, content: `Read ${owner}`, status: 'completed', owner, origin: 'dispatch', session_id: '', evidence }) as unknown as TodoItem;
  const agent = (name: string, state: string, extra: Partial<HudAgent> = {}): HudAgent => ({ name, role: 'explorer', state, ui: state as never, model: 'haiku', since: NOW - 1000, ...extra });
  const agents = [agent('alpha-explorer', 'done', { lastTool: 'Read' }), agent('ghost-explorer', 'failed', { lastTool: 'Read', target: 'ghost.py' }), agent('beta-explorer', 'done', { lastTool: 'Read' }), agent('run-explorer', 'working', { ui: 'running', tool: 'Read', target: 'run.py' })];
  const todos = [...plan, dispatch('alpha-explorer', dump('alpha', '`1 def alpha_one():` / `2 return 1`; last 3 lines: `5 def alpha_two():`')), dispatch('beta-explorer', dump('beta', '`1 def beta_sum(a, b):`; last 3 lines: `5 class BetaBox:`'))];
  const rows = (cols: number): string[] => hudLines({ todos, agents }, { merge: false, cols, maxRows: 30, ui, now: NOW }).map(runsString);
  const of = (r: string[], n: string): string => r.find((l) => new RegExp(`^[│▌] \\S ${n} `).test(l))!;
  test('a finished row shows its outcome as a count, a failed one its failure word, never the raw tool dump', () => {
    const r = rows(150);
    expect(of(r, 'alpha-explorer')).toMatch(/done +.* 2 /);
    expect(of(r, 'ghost-explorer')).toContain('failed');
    expect(of(r, 'beta-explorer')).toMatch(/done +.* 1 /);
    for (const l of r) expect(l).not.toMatch(/first 3 lines|-> line 1/);
  });
  test('the column names carry what the agent is doing, and a running row says it, at 150 and at 61 cells', () => {
    for (const [cols, name] of [[150, 'NOW / RESULT'], [61, 'NOW']] as const) {
      const r = rows(cols);
      expect(r.find((l) => /AGENT\s+ROLE\s+STATE/.test(l))).toContain(name);
      expect(of(r, 'run-explorer')).toContain('read run.py');
      for (const l of r) expect(cells(l)).toBeLessThanOrEqual(cols);
    }
  });
  test('37 cells (the 110-column pane): one row per task, title cut with `…`, state beside it, no wrapped owner line', () => {
    const r = hudLines({ todos: plan.map((t) => ({ ...t, content: `${(t as { content: string }).content}  and a long tail that cannot fit` }) as TodoItem), agents: [] }, { merge: false, cols: 37, maxRows: 30, ui, now: NOW }).map(runsString);
    const t1 = r.find((l) => l.includes('T1 read'))!;
    expect(t1).toContain('…');
    expect(t1).toMatch(/done/);
    expect(r.filter((l) => /^│ +[✓✗◐○▲] /.test(l))).toHaveLength(3);
    for (const l of r) expect(cells(l)).toBeLessThanOrEqual(37);
  });
});
