// The TODO and SUBAGENTS surfaces against the rev 4 design goldens (round2/design/evidence/golden), built from the one fixture world.
import { describe, expect, test } from 'claude-code/testing';
import { world } from '../../../contracts/band-world';
import { agent_table_120, agent_table_150, subagents_120, subagents_120_rich, subagents_80, todo_120, todo_120_rich, todo_40, todo_80 } from '../../../contracts/hud-golden';
import { chipCount, elapsedClock, leadSpinnerGlyph, runsCells, runsString, type Run, type Ui } from '../../design/atlas-ui';
import { COUNT_ORDER, type UiState } from '../../design/atlas-ui';
import { textWidth } from '../../design/theme';
import type { ClientElements } from 'claude-code';
import { bandTree, hudPhases, type BandModel } from '../band/band';
import type { SquadAgent, TodoItem } from '../../contract';
import { blockedText, STOP_REFUSED } from '../../data/runstate';
import { liveWorkers, queuedMembers } from '../../data/live';
import { ownTodos } from '../../data/todos';
import { agentModel, hudAgents, isRunning, type HudInput } from './hud';
import { busySnap, NOW } from '../../live_fixture';
import type { LiveSnapshot } from '../../orchestra-types';
import { composeSlot } from '../band/slot';
import { agentRows, agentTable, fitStack, padRows, rowSpinnerGlyph, sortAgents, stack, stateCounts, taskCell, todoRows, windowRows, type AgentRow, type SurfaceOpts, type TodoRow } from './hud-surface';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
export const worldTodos = (): TodoRow[] => world.todos.map((t) => ({ label: t.label, state: t.state, detail: t.detail, focus: t.state === 'running' }));
export const worldAgents = (): AgentRow[] => // the adapter's order (hud.ts agentModel): by task, not by state
  sortAgents(world.workers.map((w) => ({ name: w.name, state: w.state, model: w.model, tasks: world.todos.filter((t) => t.owner === w.name).map((t) => Number(t.id.slice(1))), tool: w.last_tool, ctx: w.ctx, focus: w.state === 'running', elapsed: elapsedClock(w.age_s) })));
const opts = (cols: number, rich = false): SurfaceOpts => ({ cols, ui, rich, merge: false, phases: { ids: world.phases.map((p) => p.id), active: world.phases.findIndex((p) => p.state === 'active') } });
const text = (rows: Run[][]): string[] => rows.map((r) => runsString(r).trimEnd());
/** A golden title carries `@SPIN@` for the band's spinner glyph at frame 0 (the title turns the band frame; the rows keep the circle quarters). */
const spun = (rows: readonly string[]): string[] => rows.map((r) => (r.includes('SUBAGENTS') ? r.replace(leadSpinnerGlyph(0), '@SPIN@') : r));
const full = { spacers: true, extras: true, close: true };

/** State 38: the rows a plan block leaves out behind its one summary row (`● 3 done  ◇ 2 queued`). */
const summaryCount = (rows: readonly string[]): number => rows.reduce((n, r) => { const m = /^│ {2}(?:✓ (\d+) done)?(?: {2})?(?:○ (\d+) queued)?\s*│$/.exec(r); return n + (m ? Number(m[1] ?? 0) + Number(m[2] ?? 0) : 0); }, 0);

describe('agentTable goldens (the table hudLines draws: AGENT STATE TIME CALLS FN LAST)', () => {
  for (const [cols, golden] of [[120, agent_table_120], [150, agent_table_150]] as const) {
    test(`${cols} columns equals the golden generated from agentTable`, () => {
      expect(text(agentTable({ todos: [], agents: worldAgents() }, opts(cols, true))!)).toEqual([...golden]);
    });
  }
});

describe('TODO surface goldens (rev 4)', () => {
  for (const [cols, rich, golden] of [[120, false, todo_120], [120, true, todo_120_rich], [80, false, todo_80], [40, false, todo_40]] as const) {
    test(`${cols} columns rich=${rich} equals the design golden`, () => {
      expect(text(todoRows(worldTodos(), opts(cols, rich), full))).toEqual([...golden]);
    });
  }
  test('60 columns uses the 40 column form under a 60 column ribbon', () => {
    const rows = text(todoRows(worldTodos(), opts(60), full));
    expect(rows).toHaveLength(todo_40.length); // the same rows as the 40 column form, a box 60 cells wide
    for (const r of todoRows(worldTodos(), opts(60), full)) expect(runsCells(r)).toBe(60);
    expect(rows[0]!.length).toBe(60); // the title rule runs to the last cell, where the host draws its `[-]`
    expect(rows[0]!).toMatch(/TODO ─+ 3\/7 · ✗1 ▰{6}▱ ─╮$/); // wave 36: the failed row is counted apart (`· ✗1`) and has its own bar cell; the count and the bar sit INSIDE the rule, which runs on to the corner at the edge
    expect(rows.at(-1)).toBe(`╰${'─'.repeat(58)}╯`); // the box closes at the width of the surface
  });
  test('completed rows are drawn as done: a green disc, the word, and quiet 247 text that is never struck through (critique 21)', () => {
    const rows = todoRows(worldTodos(), opts(120), full);
    const done = rows.filter((r) => r.some((x) => x.t.trim() === 'done'));
    expect(done).toHaveLength(3);
    for (const r of done) {
      const disc = r.find((x) => x.t === '✓')!;
      expect(disc.tone).toBe('ok');
      const label = r.find((x) => x.t.startsWith('Wire') || x.t.startsWith('Layout') || x.t.startsWith('Gate golden'))!;
      expect(label.tone).toBe('muted');
      expect(r.some((x) => x.strike)).toBe(false);
    }
  });
  test('a block is a box: a bottom rule of only ╰─╯ closes TODO and SUBAGENTS, every row is walled by │ (or the ▌ bar), and `close` off draws neither', () => {
    for (const cols of [120, 80, 40]) {
      const t = text(todoRows(worldTodos(), opts(cols), full));
      const a = text(agentRows(worldAgents(), opts(cols), full));
      for (const rows of [t, a]) {
        expect(rows.at(-1)).toBe(`╰${'─'.repeat(cols - 2)}╯`);
        expect(rows.slice(1, -1).every((r) => /^[│▌].*│$/.test(r))).toBe(true);
      }
    }
    expect(text(todoRows(worldTodos(), opts(120), { spacers: true, extras: true })).some((r) => r.startsWith('╰'))).toBe(false);
    expect(text(agentRows(worldAgents(), opts(120), { spacers: true, extras: true })).some((r) => r.startsWith('╰'))).toBe(false);
    expect(todoRows(worldTodos(), opts(120), { spacers: true, extras: true, close: true, cap: 0 })).toHaveLength(1); // a ribbon alone has nothing to close
    expect(agentRows(worldAgents(), opts(120), { spacers: true, extras: true, close: true, cap: 0 })).toHaveLength(1);
  });
  test('the title rule carries the count, the meter and the spinner inside it and ends on a rule cell, in every width', () => {
    for (const cols of [40, 60, 80, 120, 150]) {
      const t = todoRows(worldTodos(), opts(cols), full)[0]!;
      const line = runsString(t);
      expect(line.startsWith('╭─ TODO ')).toBe(true); // no breadcrumb: the title is the bold word
      expect(runsCells(t)).toBe(cols);
      expect(line.endsWith('╮')).toBe(true); // no right corner: the host's [-] ends the rule
      expect(line.indexOf('▰')).toBeLessThan(line.lastIndexOf('─'));
      expect(line.indexOf('3/7')).toBeLessThan(line.indexOf('▰'));
    }
  });
  test('header counts equal the row sums', () => {
    const rows = worldTodos();
    const out = text(todoRows(rows, opts(120), full));
    const done = rows.filter((r) => r.state === 'done').length;
    expect(out[0]).toContain(`${done}/${rows.length}`);
    expect(out.some((l) => /^progress |· \d+%/.test(l))).toBe(false); // one count, in the ribbon
    expect(out.filter((l) => /^[│▌] [✓◐○✗▲◉] /.test(l))).toHaveLength(rows.length);
  });
  test('columns: label at 4, state at 30, meta at 44; at most one chip per row; no row wider than the surface', () => {
    for (const rich of [false, true]) {
      const rows = padRows(todoRows(worldTodos(), opts(120, rich), full), 120);
      const body = rows.filter((r) => runsString(r).includes('Subagents block'));
      const line = runsString(body[0]!);
      expect(line.indexOf('Subagents block')).toBe(4);
      expect(line.indexOf(rich ? ' RUNNING' : 'running')).toBe(rich ? 30 : runsString(rows[1]!).indexOf('STATE')); // the plain grid: the state word sits under its column name
      if (rich) expect(line.indexOf('elapsed')).toBe(44);
      for (const r of rows) {
        expect(chipCount(r)).toBeLessThanOrEqual(1);
        expect([...runsString(r)].length).toBe(120);
      }
    }
  });
});

describe('SUBAGENTS surface goldens (rev 4)', () => {
  for (const [cols, rich, golden] of [[120, false, subagents_120], [120, true, subagents_120_rich], [80, false, subagents_80]] as const) {
    test(`${cols} columns rich=${rich} equals the design golden`, () => {
      expect(spun(text(agentRows(worldAgents(), opts(cols, rich), full)))).toEqual([...golden]);
    });
  }
  test('A4: 80 to 99 columns (a wide terminal with the pane docked) show the live call and the clock, as 104 does', () => {
    for (const cols of [80, 88, 99]) {
      const rows = text(agentRows(worldAgents(), opts(cols), full));
      expect(rows[1]).toMatch(/AGENT +ROLE +STATE +NOW/); // no MODEL column; TIME closes the row
      expect(rows[1]).not.toMatch(/MODEL/);
      expect(rows[4]).toMatch(/implementer-band +implementer +running +read runs\.ts:17 +\d+:\d\d +│$/); // NOW / RESULT carries the live call
      expect(rows[5]).toMatch(/runner-land +runner +queued +- +0:00 +│$/);
      for (const r of agentRows(worldAgents(), opts(cols), full)) expect(runsString(r).length).toBeLessThanOrEqual(cols);
    }
    // nothing a narrow terminal shows is missing from a wide one: the 104 column row carries the same cells
    const cells = (cols: number) => (text(agentRows(worldAgents(), opts(cols), full))[4] ?? '').split(/\s+/).filter(Boolean);
    expect(cells(88)).toEqual(cells(104));
  });
  test('60 and 40 columns still draw the Subagents block, every row within the width', () => {
    for (const cols of [60, 40]) {
      const rows = agentRows(worldAgents(), opts(cols), full);
      expect(text(rows)[0]).toContain('SUBAGENTS');
      expect(rows.length).toBeGreaterThan(worldAgents().length);
      for (const r of rows) expect(runsCells(r)).toBeLessThanOrEqual(cols);
    }
  });
  test('header counts equal the row sums', () => {
    const agents = worldAgents();
    expect(stateCounts(agents.map((a) => a.state))).toBe('1 running · 1 failed · 1 queued · 2 done');
    expect(text(agentRows(agents, opts(120), full))[0]).toContain('● 1 running  ✗ 1 failed  ○ 1 queued  ✓ 2 done'); // only the non-zero parts, the states that need a look first
  });
  test('A3: one count order everywhere, attention first (the shared COUNT_ORDER)', () => {
    const all: UiState[] = ['done', 'queued', 'waiting', 'failed', 'blocked', 'running'];
    expect(stateCounts(all)).toBe('1 running · 1 blocked · 1 failed · 1 waiting · 1 queued · 1 done');
    expect(stateCounts(all)).toBe(COUNT_ORDER.map((s) => `1 ${s}`).join(' · '));
  });
  test('a long name widens the name column instead of being cut, up to 28 cells', () => {
    const rows = text(agentRows([{ ...worldAgents().find((a) => a.state === 'running')!, name: 'implementer-capture-harness' }], opts(120), full));
    expect(rows[2]).toContain('implementer-capture-harness');
    expect(rows[2]!.indexOf('running')).toBe(4 + 27 + 2 + 13); // the AGENT column keeps a 2-cell gutter before ROLE (critique 21), ROLE is 13 cells
  });
});

describe('row budget never hides rows silently', () => {
  const many = (n: number): TodoRow[] => Array.from({ length: n }, (_, i) => ({ label: `Item ${i + 1}`, state: i < 3 ? 'done' : i === 3 ? 'running' : 'queued', detail: '', focus: i === 3 }));
  test('45 rows tall: a 30 item plan with 4 agents shows every row', () => {
    const rows = text(fitStack({ todos: many(30), agents: worldAgents().slice(0, 4) }, opts(120), 45));
    expect(rows.length).toBeLessThanOrEqual(45);
    for (let i = 1; i <= 30; i++) expect(rows.some((l) => l.includes(` Item ${i} `) || l.endsWith(` Item ${i}`))).toBe(true);
    expect(rows.join('\n')).not.toContain('more todo');
  });
  test('shown rows plus the counted hidden rows always equal the plan, at every height', () => {
    const todos = many(30);
    for (let h = 2; h <= 45; h++) {
      const rows = text(fitStack({ todos, agents: worldAgents() }, opts(120), h));
      expect(rows.length).toBeLessThanOrEqual(h);
      const shown = rows.filter((l) => / Item \d+/.test(l)).length;
      const title = rows.find((l) => /^(╭─|──) TODO /.test(l)) ?? '';
      const subAt = rows.findIndex((l) => /^(╭─|──) SUBAGENTS /.test(l));
      const hidden = summaryCount(subAt < 0 ? rows : rows.slice(0, subAt)); // the plan's own summary row, not the agents'
      const shownDone = rows.filter((l) => /^[│▌] ✓ Item \d+/.test(l)).length;
      const folded = hidden > 0 ? 0 : Math.max(0, Number(/ (\d+)\/30 /.exec(title)?.[1] ?? 0) - shownDone); // wave 37: finished rows fold into the figure's numerator (critique 17 B4)
      if (rows.some((l) => l.includes('TODO') && !l.includes('SUBAGENTS')) && (shown > 0 || hidden > 0)) expect([h, shown + hidden + folded]).toEqual([h, 30]);
    }
  });
  test('windowRows keeps open work first, then the queue, in plan order', () => {
    const { shown, hidden } = windowRows(many(10), 5);
    expect(hidden).toBe(6);
    expect(shown.map((r) => r.label)).toEqual(['Item 4', 'Item 5', 'Item 6', 'Item 7']);
  });
  test('a row that completed within LINGER_MS stays visible when queued rows compete; older done rows fold first, newest first', () => {
    const NOW = 1_000_000;
    const row = (label: string, state: TodoRow['state'], doneAt?: number): TodoRow => ({ label, state, detail: '', focus: false, ...(doneAt !== undefined ? { doneAt } : {}) });
    const rows = [row('old done', 'done', NOW - 90_000), row('q1', 'queued'), row('fresh done', 'done', NOW - 5_000), row('q2', 'queued')];
    const three = windowRows(rows, 3, NOW);
    expect(three.shown.map((r) => r.label)).toContain('fresh done');
    expect(three.shown.map((r) => r.label)).not.toContain('old done'); // finished past LINGER_MS: counted, never drawn, even when the budget has room
    expect(three.hidden).toBe(1);
    expect(windowRows(rows, 2, NOW).shown.map((r) => r.label)).toEqual(['fresh done']); // one slot for the row, one for the summary: the fresh done row beats both queued rows
    const dones = [row('d1', 'done', NOW - 14_000), row('d2', 'done', NOW - 6_000), row('d3', 'done', NOW - 10_000)]; // all inside LINGER_MS
    expect(windowRows(dones, 2, NOW).shown.map((r) => r.label)).toEqual(['d2']); // newest completion first, not plan order
  });
  test('a running agent keeps its row before the plan keeps its last row', () => {
    const rows = text(fitStack({ todos: many(10), agents: worldAgents() }, opts(120), 8));
    expect(rows.length).toBeLessThanOrEqual(8);
    expect(rows.some((l) => l.includes('implementer-band'))).toBe(true);
    expect(rows.some((l) => /Item 4 /.test(l))).toBe(true); // with room for both, the plan keeps its running row too
    const tight = text(fitStack({ todos: many(10), agents: worldAgents() }, opts(120), 6));
    expect(tight.length).toBeLessThanOrEqual(6);
    expect(tight.some((l) => l.includes('implementer-band'))).toBe(true); // under that the plan goes first
  });
  test('one row: the Subagents ribbon when an agent runs, else the TODO ribbon', () => {
    expect(text(fitStack({ todos: many(5), agents: worldAgents() }, opts(120), 1))[0]).toContain('SUBAGENTS');
    expect(text(fitStack({ todos: many(5), agents: [] }, opts(120), 1))[0]).toContain('TODO');
    expect(fitStack({ todos: many(5), agents: [] }, opts(120), 0)).toEqual([]);
  });
});

describe('SUBAGENTS task column (critique-3 change 8)', () => {
  const row = (name: string, tasks: number[]): AgentRow => ({ name, state: 'running', model: 'opus', tasks, tool: 'read a.ts', ctx: null, focus: false });
  test('every owned id is listed; more than fit read as a count', () => {
    expect(taskCell([])).toBe('');
    expect(taskCell([4])).toBe('T4');
    expect(taskCell([1, 2])).toBe('T1,T2');
    expect(taskCell([1, 2, 3])).toBe('3 tasks');
    const out = text(agentRows([row('a', [1, 2]), row('b', [3, 4, 5]), row('c', [])], opts(120), full));
    expect(out.join('\n')).not.toMatch(/T1,T2|3 tasks/); // the redesigned SUBAGENTS grid has no TASK column: the plan's OWNER column names who works each row
  });
  test('the full form names its columns in the spacer row: AGENT ROLE STATE NOW (rich: CTX instead of TASK)', () => {
    expect(text(agentRows([row('a', [1])], opts(120), full))[1]).toMatch(/^│ {3}AGENT +ROLE +STATE +NOW( \/ RESULT)? +│$/); // the same columns at every width
    expect(text(agentRows([row('a', [1])], opts(120, true), full))[1]).toMatch(/^ {4}AGENT +STATE +CTX +MODEL +LAST +RESULT$/);
    expect(text(agentRows([row('a', [1])], opts(80), full))[1]).toMatch(/^│ {3}AGENT +ROLE +STATE +NOW( \/ RESULT)? +│$/); // A4: 80 columns names them too, without MODEL (120 columns and up)
  });
});

describe('mutation kills (round 2): order, slots, focus mark, name column cap, stacking', () => {
  const ag = (name: string, state: AgentRow['state'] = 'running'): AgentRow => ({ name, state, model: 'opus', tasks: [], tool: '', ctx: null, focus: false });
  const td = (label: string, state: TodoRow['state'] = 'queued', focus = false): TodoRow => ({ label, state, detail: '', focus });

  test('sortAgents orders by the first plan row each agent owns, whatever its state, and keeps input order for those without one (critique 11 A3)', () => {
    const t = (name: string, state: AgentRow['state'], ...tasks: number[]): AgentRow => ({ ...ag(name, state), tasks });
    const rows = [t('f1', 'failed', 3), ag('d0', 'done'), t('r1', 'running', 2), t('d1', 'done', 5, 1), ag('q0', 'queued'), t('w1', 'waiting', 4)];
    expect(sortAgents(rows).map((r) => r.name)).toEqual(['d1', 'r1', 'f1', 'w1', 'd0', 'q0']);
    // a worker that finishes does not move: the same rows with other states give the same order
    expect(sortAgents(rows.map((r) => ({ ...r, state: 'done' as const }))).map((r) => r.name)).toEqual(['d1', 'r1', 'f1', 'w1', 'd0', 'q0']);
  });
  test('windowRows with no slot shows nothing and counts every row hidden; one slot is only the overflow row', () => {
    const rows = [td('a', 'running'), td('b', 'queued')];
    expect(windowRows(rows, 0)).toEqual({ shown: [], hidden: 2 });
    expect(windowRows(rows, 1)).toEqual({ shown: [], hidden: 2 });
    expect(windowRows(rows, 2).shown).toHaveLength(2);
  });
  test('windowRows ranks blocked ahead of failed when slots run out', () => {
    const rows = [td('f', 'failed'), td('b', 'blocked'), td('q', 'queued')];
    expect(windowRows(rows, 2).shown.map((r) => r.label)).toEqual(['b']);
  });
  test('todoRows draws nothing for no rows, and a ribbon plus the row for exactly one', () => {
    expect(todoRows([], opts(120), full)).toEqual([]);
    const one = text(todoRows([td('only one')], opts(120), { spacers: false, extras: false }));
    expect(one).toHaveLength(2);
    expect(one[1]).toContain('only one');
  });
  test('the focus marker is a bold accent triangle (a bold > in ASCII); an unfocused row has a plain blank', () => {
    const on = todoRows([td('a', 'running', true)], opts(120), { spacers: false, extras: false })[1]![0]!;
    expect(on).toMatchObject({ t: '▌', tone: 'accent', bold: true });
    const off = todoRows([td('a', 'running', false)], opts(120), { spacers: false, extras: false })[1]![0]!;
    expect(off.t).toBe('│');
    expect(off.bold).toBeUndefined();
    const asciiRow = todoRows([td('a', 'running', true)], { ...opts(120), ui: { ...ui, ascii: true } }, { spacers: false, extras: false })[1]![0]!;
    expect(asciiRow).toMatchObject({ t: '>', bold: true });
  });
  test('a long agent name shows whole while the row has room; only a name that alone overflows is end-clipped', () => {
    const long = 'board-auditor-open-items-and-more'; // 33 cells
    const rows = text(agentRows([ag(long)], opts(120), { spacers: false, extras: false }));
    expect(rows[1]).toContain(long);
    const tight = text(agentRows([ag('x'.repeat(90))], opts(80), { spacers: false, extras: false }));
    expect(tight[1]).toContain('running');
    expect(tight[1]).toMatch(/x… {2}\S+ +running/); // a one-cell `…` and the 2-cell gutter before the next column, never `...`
  });
  test('stack puts no blank row between the blocks (wave 31)', () => {
    const s = { todos: [td('t')], agents: [ag('a')] };
    const blanks = (b: { spacers: boolean; extras: boolean }, x: { todos: TodoRow[]; agents: AgentRow[] }) => stack(x, opts(120), b).filter((r) => r.length === 0).length;
    const on = { spacers: true, extras: false };
    expect(blanks(on, s)).toBe(0); // wave 31: no spacer row between the blocks (the agents' spacer row holds the column words)
    expect(blanks({ spacers: false, extras: false }, s)).toBe(0);
    // One block alone never gets the separator row.
    expect(blanks(on, { todos: s.todos, agents: [] })).toBe(0); // no separator and no blank inside the block
    expect(blanks(on, { todos: [], agents: s.agents })).toBe(0);
  });
  test('fitStack at two rows with two agents ends on the two bare ribbons (no spacer row to push it to one)', () => {
    const rows = fitStack({ todos: [td('t')], agents: [ag('a'), ag('b')] }, opts(120), 2);
    expect(text(rows).map((l) => l.trim().split(/\s+/)[2] ?? '')).toHaveLength(2);
    expect(text(rows)[0]).toContain('TODO');
    expect(text(rows)[1]).toContain('SUBAGENTS');
  });
});

describe('hud fixes (round 3): whole names, dropped columns, task text, one TODO layout', () => {
  const row = (o: Partial<AgentRow> & { name: string }): AgentRow => ({ state: 'running', model: 'haiku', tasks: [], tool: 'read alpha.py -> first lines', ctx: null, focus: false, ...o });
  const lines = (rows: AgentRow[], cols: number): string[] => text(agentRows(rows, opts(cols), { spacers: false, extras: false })).slice(1);
  test('a narrow row drops last text, then task, then model; the state word is never cut', () => {
    const a = row({ name: 'board-auditor-open-items', tasks: [1] }); // critique 19 B2: TASK is the plan id
    const widths = [140, 100, 90, 80];
    const seen = widths.map((w) => lines([a], w)[0]!);
    for (const l of seen) { expect(l).toContain('board-auditor-open-items'); expect(l).toContain('running'); expect(l).not.toContain('...items'); }
    for (const l of seen) expect(l).toContain('read alpha.py'); // NOW / RESULT carries the call
    // NOW / RESULT follows STATE: a later column never shows without the earlier ones, and the state word keeps its whole width.
    for (const l of seen) expect(l.indexOf('read alpha')).toBeGreaterThan(l.indexOf('running'));
  });
  test('no state word is cut at any width (runnin, haik)', () => {
    for (let w = 80; w <= 120; w++) {
      const l = lines([row({ name: 'board-auditor-open-items' })], w)[0]!;
      expect(l).toContain(' running');
      expect(/haik(?!u)/.test(l)).toBe(false);
    }
  });
  test('the TASK column carries the dispatch description when the agent owns no plan row', () => {
    const l = lines([row({ name: 'alpha-explorer', task: 'read alpha.py' })], 120)[0]!;
    expect(l).toContain('read alpha.py');
  });
  test('C1: the TODO block has one layout at every width: ribbon with the one count, then a row per item with its state column; no blank row, no progress row', () => {
    for (const cols of [150, 110, 100, 80, 60, 40]) {
      const out = text(todoRows(worldTodos(), opts(cols), full));
      expect([cols, out[0]]).toEqual([cols, expect.stringContaining('TODO')]);
      expect(out.filter((l) => l === '')).toHaveLength(0);
      expect(out[0]).toMatch(/\d+( of |\/)\d+/); // the count is in the ribbon
      expect(out.slice(1).filter((l) => /\d+ of \d+ done|\d+\/\d+\b(?!:)|\d+%/.test(l))).toHaveLength(0); // and only there
      expect(out.some((l) => /^progress /.test(l))).toBe(false);
      expect(out.at(-1)).toBe(`╰${'─'.repeat(cols - 2)}╯`); // the box closes (critique 21)
      const rows = out.slice(2, -1); // the title, the column names, the rows, the closing rule
      expect(rows).toHaveLength(worldTodos().length);
      for (const l of rows) expect([cols, l]).toEqual([cols, expect.stringMatching(/(done|running|queued|failed|blocked|waiting)/)]); // the state column at every width
      for (const l of rows) expect(textWidth(l)).toBeLessThanOrEqual(cols);
    }
  });
  test('C1: the first row of the stack is never blank, at any width or row budget, with the TODO block first or alone', () => {
    for (const cols of [150, 110, 80, 60, 40]) for (const maxRows of [30, 12, 8, 5, 3, 2, 1]) {
      for (const sets of [{ todos: worldTodos(), agents: worldAgents() }, { todos: worldTodos(), agents: [] }, { todos: [], agents: worldAgents() }]) {
        const rows = fitStack(sets, opts(cols), maxRows);
        if (rows.length) expect([cols, maxRows, runsString(rows[0]!).trim() !== '']).toEqual([cols, maxRows, true]);
      }
    }
  });
  test('C1: a pane under 13 cells has no room for a state word and keeps the title alone', () => {
    const out = text(todoRows(worldTodos(), opts(12), full));
    for (const l of out.slice(1)) expect(textWidth(l)).toBeLessThanOrEqual(12);
    expect(out.slice(1).some((l) => /done|running|queued/.test(l))).toBe(false); // the rows keep their glyph and label, the state words wait for room
  });

});

describe('critique 7 B4/B5: LAST and the column header at 110 columns', () => {
  const row = (o: Partial<AgentRow> & { name: string }): AgentRow => ({ state: 'running', model: 'haiku', tasks: [], tool: 'read alpha.py', ctx: null, focus: false, ...o });
  test('B5 (critique 28): a short slot gives up the column names, then plan rows (counted on a summary row), then the plan box; boxes stay closed and every agent keeps its row', () => {
    const rows = [row({ name: 'alpha-explorer', task: 'read alpha.py' }), row({ name: 'beta-explorer', task: 'read beta.py' })];
    const todos: TodoRow[] = [0, 1, 2].map((i) => ({ label: `item${i}`, state: 'queued', detail: '', focus: false }));
    const at = (n: number): string[] => text(fitStack({ todos, agents: rows }, opts(110), n));
    const full = at(11); // title + column names + 3 plan rows + rule + title + column names + 2 agents + rule
    expect(full).toHaveLength(11);
    expect(full[5]).toMatch(/^╰─+╯$/);
    expect(full[6]).toContain('SUBAGENTS'); // no blank between the boxes
    expect(full.at(-1)).toMatch(/^╰─+╯$/);
    const tops = (o: string[]): number => o.filter((l) => l.startsWith('╭─ ') && l.endsWith('╮')).length;
    const bottoms = (o: string[]): number => o.filter((l) => /^╰─+╯$/.test(l)).length;
    const names = (o: string[]): boolean => o.some((l) => /^│ {3}AGENT +ROLE +STATE/.test(l));
    expect(names(full)).toBe(true);
    const bare = at(10); // the column names go first; the boxes stay closed, every plan row and both agents stay
    expect(bare).toHaveLength(9);
    expect([tops(bare), bottoms(bare)]).toEqual([2, 2]);
    expect(bare.filter((l) => l === '')).toHaveLength(0);
    expect(bare.filter((l) => l.startsWith('── '))).toHaveLength(0);
    expect(names(bare)).toBe(false);
    expect(bare.filter((l) => l.includes('queued')).length).toBe(3);
    expect(bare.filter((l) => /(alpha|beta)-explorer/.test(l))).toHaveLength(2);
    const win = at(7); // then plan rows fold into one summary row (every agent keeps its row)
    expect(win.filter((l) => /(alpha|beta)-explorer/.test(l))).toHaveLength(2);
    expect(win.some((l) => /○ 3 queued/.test(l)), win.join('\n')).toBe(true); // state 38: the plan rows left out ride one summary row (nothing is open, so all three)
    expect(win[0]).not.toMatch(/\+\d+ more/);
    expect([tops(win), bottoms(win)]).toEqual([2, 2]);
    const packed = at(5); // then the plan box goes whole before an agent row is windowed
    expect(packed.filter((l) => /(alpha|beta)-explorer/.test(l))).toHaveLength(2);
    expect(packed.some((l) => /^(╭─|──) TODO /.test(l))).toBe(false);
  });
  test('B4: a doubled verb never reaches the row (the adapter words the call once)', () => {
    const [m] = agentModel([{ name: 'alpha-explorer', role: 'explorer', state: 'working', ui: 'running', tool: 'Read', target: '/r/alpha.py' }], [], '/r');
    const out = text(agentRows([m!], opts(110), full));
    expect(out[2]).toContain('read alpha.py');
    expect(out[2]).not.toContain('Read');
    expect(out[2]).not.toContain('read alpha.py read alpha.py');
  });
  test('B4: a 53-cell outcome fits whole in NOW / RESULT at 110 (the column takes the free width)', () => {
    const last = 'one two three four five six seven eight nine tenth ab'; // 53 cells
    const out = text(agentRows([row({ name: 'alpha-explorer', tool: last })], opts(110), full));
    expect(out[2]).toContain(last);
    expect(out[2]).not.toContain('...');
    expect(textWidth(out[2]!)).toBeLessThanOrEqual(110);
  });
  test('B4: a done agent keeps its RESULT count (the row turning done does not blank it)', () => {
    const out = text(agentRows([row({ name: 'alpha-explorer', state: 'done', task: 'read alpha.py', tool: '2 functions', fn: 2 })], opts(110), full));
    expect(out[1]).toMatch(/ FN /); // the figure is its own column, dropped only while no row has one
    expect(out[2]).toContain('done');
    expect(out[2]).toMatch(/\s2\s+│$/);
  });
});

describe('critique 11 C4: the TODO box', () => {
  const live = (): TodoRow[] => [
    { label: 'T1 read alpha.py (alpha-explorer)', state: 'done', detail: 'alpha-explorer', focus: false },
    { label: 'T2 read beta.py (beta-explorer)', state: 'running', detail: 'beta-explorer', focus: true },
    { label: 'T4 combine the three reports', state: 'queued', detail: 'wave one', focus: false },
  ];
  test('the owner is named once: the title says it, no detail column prints it again (live-110-5d6a53ef-1 f0072 row 22)', () => {
    const out = text(todoRows(live(), opts(110), full));
    expect(out[2]).toContain('(alpha-explorer)');
    expect(out[2]!.match(/alpha-explorer/g)!.length).toBe(1);
    expect(out[3]!.match(/beta-explorer/g)!.length).toBe(1);
    expect(out.join('\n')).not.toContain('wave one'); // the redesigned grid is ITEM STATE OWNER TIME: a plan row's evidence lives on the board, not in the HUD
  });
  test('the title rule of every block runs to the last cell, so the host\'s [-] ends it (live PNGs: [-] floated past a gap); the count and meter sit inside it', () => {
    for (const cols of [80, 110, 150]) {
      const first = fitStack({ todos: live(), agents: [] }, opts(cols), 10)[0]!;
      expect(runsString(first)).toMatch(/ ▰+▱* ─+╮$/);
      expect(textWidth(runsString(first))).toBe(cols);
    }
    const second = fitStack({ todos: live(), agents: worldAgents() }, opts(110), 20).find((r) => runsString(r).includes('SUBAGENTS'))!;
    expect(runsString(second)).toMatch(/ ─+╮$/);
    expect(textWidth(runsString(second))).toBe(110);
  });
  test('a 110 column budget of 14 rows keeps all 5 plan rows, both column-name rows, both closing rules and 3 agents; one row fewer gives up the column names (round 5)', () => {
    const todos: TodoRow[] = [1, 2, 3, 4, 5].map((i) => ({ label: `T${i} item`, state: 'queued', detail: '', focus: false }));
    const agents = ['alpha-explorer', 'beta-explorer', 'gamma-explorer'].map((name): AgentRow => ({ name, state: 'done', model: 'haiku', tasks: [], tool: 'read x.py', ctx: null, focus: false }));
    const out = text(fitStack({ todos, agents }, opts(110), 14));
    expect(out.length).toBe(14);
    expect(out[7]).toMatch(/^╰─+╯$/);
    expect(out[8]).toContain('SUBAGENTS'); // no blank between the boxes
    expect(out[9]).toMatch(/^│ {3}AGENT +ROLE +STATE/);
    expect(out.filter((l) => /^╰─+╯$/.test(l))).toHaveLength(2);
    expect(out.filter((l) => l.includes('queued')).length).toBe(5); // all five plan rows still show
    expect(out.filter((l) => /explorer +\S+ +done/.test(l))).toHaveLength(3);
    expect(text(fitStack({ todos, agents }, opts(110), 15))).toHaveLength(14); // one more row: nothing returns, there is no blank to give back
    const bare = text(fitStack({ todos, agents }, opts(110), 13));
    expect(bare).toHaveLength(12); // the column names of both boxes go together
    expect(bare.some((l) => /AGENT +ROLE/.test(l) || /ITEM +STATE/.test(l))).toBe(false);
  });
});

// ---- critic round (fix 1-4): a blocked row's reason, the wide-emoji width, the SUBAGENTS partial table, one spinner and one ellipsis ----------------------
// The whole slot (slot.ts composeSlot) from one LiveSnapshot, the way state38.test.ts renders it: six plan rows, T1 done, T2-T4 each owned by a running agent, T5 blocked with its reason, T6 queued.
type FxNode = { kind: string; props: Record<string, unknown> };
const fxMk = (kind: string) => (props: Record<string, unknown>): FxNode => ({ kind, props });
const fxEls = { Box: fxMk('Box'), Text: fxMk('Text'), Button: fxMk('Button') } as unknown as ClientElements;
const fxText = (n: unknown): string => { const node = n as FxNode; const c = node.props?.children; if (typeof c === 'string') return c; return (Array.isArray(c) ? c : c == null ? [] : [c]).map(fxText).join(''); };
const fxRows = (n: FxNode): string[] => { const kids = (n.props.children ?? []) as FxNode[]; const boxes = (Array.isArray(kids) ? kids : [kids]).filter((k) => k && (k as FxNode).kind === 'Box'); return boxes.length === 0 ? [fxText(n)] : boxes.flatMap((b) => fxRows(b as FxNode)); };
const PLAIN: Ui = { theme: 'mocha', ascii: false, color: 'none' };
const FX_NAMES = ['alpha', 'beta', 'gamma'].map((n) => `${n}-explorer`);
const BLOCK_WHY = 'needs your approval on the schema change';
function fxSnap(o: { phase?: string; agents?: boolean; titles?: readonly string[]; keep?: readonly number[] } = {}): LiveSnapshot {
  const agents = o.agents !== false;
  const squad: SquadAgent[] = agents ? FX_NAMES.map((name) => ({ name, persona: 'explorer', state: 'running', source: 'task', task: `${name}: read` }) as SquadAgent) : [];
  const act = agents ? Object.fromEntries(FX_NAMES.map((n, i) => [n, { tool: 'Read', since: NOW - 4000, startedAt: NOW - 14_000 - i * 1000, toolCount: 1, tokens: 100, mood: 'working', lastLine: '', calls: [NOW - 9000] }])) : {};
  const titles = o.titles ?? ['T1 map the schema', 'T2 read alpha.py', 'T3 read beta.py', 'T4 read gamma.py', 'T5 migrate the schema', 'T6 write the summary'];
  const status = ['completed', 'in_progress', 'in_progress', 'in_progress', 'blocked', 'pending'];
  const all = titles.map((content, i) => ({ id: `t${i + 1}`, content, status: agents || i < 1 || i > 3 ? status[i] : 'completed', ...(agents && i >= 1 && i <= 3 ? { owner: FX_NAMES[i - 1] } : {}), ...(i === 4 ? { evidence: BLOCK_WHY } : {}) }) as TodoItem);
  // keep: plan rows (0-based) to keep, so a frame can be small enough that the capped slot draws every one of them
  const todos = o.keep ? all.filter((_, i) => o.keep!.includes(i)) : all;
  return busySnap({ sessionId: 's', phase: (o.phase ?? 'research') as never, phaseSource: 'header', contextPct: 7, squad, comms: [], activity: { lead: { tool: null, since: NOW, toolCount: 1, tokens: null, mood: agents ? 'working' : 'idle', lastLine: '' }, ...act } as never, todos, counts: { done: o.keep ? 0 : 1, total: todos.length, byPhase: {} }, todoGroups: [] });
}
function fxFrame(cols: number, o: Parameters<typeof fxSnap>[0] = {}, budget = 18): { band: string; hud: string[] } {
  const snapshot = fxSnap(o);
  const live = liveWorkers(snapshot, snapshot.now);
  const agents = hudAgents(live, snapshot.squad, queuedMembers(snapshot));
  const hudIn: HudInput = { todos: ownTodos(snapshot.todos ?? [], snapshot.sessionId), agents, root: snapshot.root, phases: hudPhases(snapshot, null) };
  const working = o.agents !== false;
  const bandIn = (_h: unknown, maxRows: number | undefined): BandModel => ({ snapshot, live, gates: [], working, workSecs: 72, ...(working ? {} : { ranSecs: 72 }), columns: cols, tick: 3, ui: PLAIN, rich: false, workersInHud: true, maxRows }) as BandModel;
  const plan = composeSlot({ budget, hasSlot: true, hudOn: true, runOn: true, columns: cols, hudIn, hudView: { cols, tick: 3, ui: PLAIN, rich: false, now: snapshot.now }, running: agents.some(isRunning), agentsListed: agents.length > 0, orchestrated: true, now: snapshot.now, bandIn: bandIn as never, held: 0 } as never);
  const band = fxRows(bandTree(fxEls, plan.band, { openView: () => undefined, toggleTodos: () => undefined }) as unknown as FxNode)[0]!;
  return { band, hud: plan.hud.map((r) => r.map((x) => x.t).join('')) };
}
const ELLIPSIS = String.fromCharCode(0x2026);

describe('fix 1: a blocked row says why', () => {
  test('the blocked T5 row draws its reason at 110 and 200 columns, inside the row', () => {
    for (const cols of [110, 200]) {
      const { hud } = fxFrame(cols);
      const row = hud.find((r) => r.includes('T5 migrate the schema'))!;
      expect(row, hud.join('\n')).toContain('needs your approval');
      expect(textWidth(row)).toBeLessThanOrEqual(cols);
    }
  });
  test('at 56 columns the reason is cut with the HUD ellipsis and never overflows', () => {
    for (const cols of [56, 64, 80]) {
      const { hud } = fxFrame(cols);
      const row = hud.find((r) => r.includes('T5'))!;
      expect(row, hud.join('\n')).toMatch(new RegExp(`needs[^\\n]*${ELLIPSIS}|needs your approval on the schema change`));
      for (const r of hud) expect(textWidth(r), r).toBeLessThanOrEqual(cols);
    }
  });
  test('running and queued rows draw no detail text', () => {
    // The slot is capped at 6 rows (4 fixed), so the frame keeps one running (T2), one blocked (T5) and one queued (T6) row: all three are drawn.
    const { hud } = fxFrame(110, { keep: [1, 4, 5] });
    expect(hud.find((r) => r.includes('T5 migrate the schema'))!, hud.join('\n')).toContain('needs your approval');
    expect(hud.find((r) => r.includes('T2 read alpha.py'))!.trimEnd(), hud.join('\n')).toMatch(/0:\d\d\s+│$/);
    expect(hud.find((r) => r.includes('T6 write the summary'))!.trimEnd(), hud.join('\n')).toMatch(/ -\s+│$/);
  });
  test('a lead-declared block names the blocked row reason on the band, not a bare `blocked 1:12`', () => {
    const { band } = fxFrame(150, { phase: 'blocked', agents: false });
    expect(band).toContain('▲ blocked');
    expect(band).toContain('needs your approval');
    expect(textWidth(band.trimEnd())).toBeLessThanOrEqual(150);
  });
  test('blockedText keeps its two reasons first and takes a declared reason only when neither holds', () => {
    expect(blockedText({ refused: true, failed: 1, why: BLOCK_WHY })).toBe(STOP_REFUSED);
    expect(blockedText({ refused: false, failed: 2, why: BLOCK_WHY })).toBe('2 failed');
    expect(blockedText({ refused: false, failed: 0, why: BLOCK_WHY, secs: 72 })).toBe(`${BLOCK_WHY} 1:12`);
    expect(blockedText({ refused: false, failed: 0 })).toBe('');
  });
});

describe('fix 2: a title with emoji fits its row', () => {
  // The terminal's own count (Bun.stringWidth: East Asian Width and Emoji_Presentation) is the oracle the row must fit; textWidth must agree with it, or a row overflows by a cell per emoji.
  const stringWidth = (s: string): number => (globalThis as unknown as { Bun: { stringWidth: (s: string) => number } }).Bun.stringWidth(s);
  const TITLES = ['T1 map ✅ the schema', 'T2 ⚡ read alpha.py ❌', 'T3 ⏳ read beta.py ✨', 'T4 ⛔ read gamma.py ⬆', 'T5 ⭐ migrate the ⬛⬜⭕ schema 👍🏽', 'T6 write the summary ✅✅✅✅✅✅✅✅✅✅✅✅'];
  test('every HUD row measures at most `cols` cells by the terminal count, at 110, 80 and 56 columns', () => {
    for (const cols of [110, 80, 56]) {
      const { hud } = fxFrame(cols, { titles: TITLES });
      for (const r of hud) {
        expect(textWidth(r), r).toBe(stringWidth(r));
        expect(stringWidth(r), r).toBeLessThanOrEqual(cols);
      }
    }
  });
  test('a plan block of emoji titles keeps every row within cols in the plain surface too', () => {
    const rows: TodoRow[] = TITLES.map((label, i) => ({ label, state: i === 0 ? 'done' : i < 4 ? 'running' : i === 4 ? 'blocked' : 'queued', detail: i === 4 ? BLOCK_WHY : '', focus: i === 1 }));
    for (const cols of [120, 80, 40]) for (const r of text(todoRows(rows, opts(cols), full))) expect(stringWidth(r), r).toBeLessThanOrEqual(cols);
  });
});

describe('fix 3: the SUBAGENTS table gives way row by row, never all at once', () => {
  const NAMES5 = ['alpha', 'beta', 'gamma', 'delta', 'omega'].map((n) => `${n}-explorer`);
  const todos = (): TodoRow[] => NAMES5.map((n, i) => ({ label: `T${i + 1} read ${n.split('-')[0]}.py`, owner: n, state: 'running', detail: '', focus: i === 0 }));
  const agents = (): AgentRow[] => NAMES5.map((name, i) => ({ seq: i, name, state: 'running', model: 'sonnet', tasks: [i + 1], tool: 'Read', ctx: null, focus: false, elapsed: `0:1${i}` }));
  const o = (cols: number): SurfaceOpts => ({ cols, ui: PLAIN, now: NOW });
  test('five running agents and five running plan rows in 11 and 12 rows: at least one agent row and a `more running` row, inside the budget', () => {
    for (const budget of [11, 12]) for (const cols of [110, 150]) {
      const rows = text(fitStack({ todos: todos(), agents: agents() }, o(cols), budget));
      const shown = rows.filter((r) => /^[│▌] \S \S+-explorer +\S+ +running/.test(r));
      expect(rows.length, rows.join('\n')).toBeLessThanOrEqual(budget);
      expect(shown.length, rows.join('\n')).toBeGreaterThanOrEqual(1);
      expect(rows.join('\n')).toMatch(new RegExp(`${5 - shown.length} more running`));
      for (const r of rows) expect(textWidth(r)).toBeLessThanOrEqual(cols);
    }
  });
  test('in 10 rows the open plan rows still outrank agent rows (wave 38): SUBAGENTS folds to its title on the plan rule', () => {
    const rows = text(fitStack({ todos: todos(), agents: agents() }, o(110), 10));
    expect(rows.filter((r) => /^[│▌] \S T\d .* running /.test(r))).toHaveLength(5);
    expect(rows.at(-1)).toMatch(/SUBAGENTS .*5 running/);
  });
  test('with room for every agent the table draws them all and no summary row', () => {
    const rows = text(fitStack({ todos: todos(), agents: agents() }, o(110), 20));
    expect(rows.filter((r) => /^[│▌] \S \S+-explorer +\S+ +running/.test(r))).toHaveLength(5);
    expect(rows.join('\n')).not.toMatch(/more running/);
  });
});
