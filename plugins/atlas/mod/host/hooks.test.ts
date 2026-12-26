// The mod as Claude Code runs it, on the in-memory host of mod/test-host.ts: events in, the card and the board out.
import { describe, expect, test } from 'claude-code/testing';
import { find, lab, LEAD, ROOT, rowsText, RUN, SID } from '../test-host';

const TODOS = (...done: string[]) => JSON.stringify({ items: ['[research] read the cart code', '[implement] round once'].map((content, i) => ({ id: `t${i}`, content, status: done[i] ?? 'pending', session: SID, origin: 'session' })) });
const HEADER = '**ATLAS** | 🔍 research | one place rounds';
const EXPLORER = { subagentType: 'atlas:explorer', name: 'find-rounding', prompt: 'GOAL: find every place that rounds.\nSCOPE: audit/low', description: 'find it' };

describe('the card', () => {
  test('is there before the first prompt, asks for a redraw first, and nothing runs at rest', async () => {
    const l = await lab();
    const text = await l.text();
    expect(text).toContain('ATLAS');
    expect(text).toContain('Ready');
    expect(text).toContain('on main');
    expect(l.running()).toBe(0);
    expect(l.twice).toEqual([]);
    expect(l.seen.commands).toEqual(['atlas', 'atlas-loop', 'atlas-core', 'atlas-todo', 'atlas-msg']);
  });

  test('follows a turn: working, checking, over; the timers stop with it', async () => {
    const l = await lab({ files: { [`${RUN}/todos.json`]: TODOS('in_progress') } });
    await l.prompt('fix the rounding in cart.py');
    expect(l.running()).toBe(2);
    let during = '';
    await l.fire('tool.call', { tool: 'Read', tool_use_id: '1', file_path: `${ROOT}/cart.py` }, async () => {
      during = await l.text();
      return { text: 'x' };
    });
    expect(during).toContain('Fix the rounding in cart.py');
    expect(during).toContain('working');
    expect(during).toContain('Reading cart.py');
    expect(during).toContain('Read the cart code');
    let checking = '';
    await l.fire('classic.Stop', {}, async () => void (checking = await l.text()));
    expect(checking).toContain('checking');
    await l.fire('turn.complete', { reason: 'answer', answer: `${HEADER}\n\ntext`, usage: {} });
    const over = await l.text();
    expect(over).toContain('stopped');
    expect(over).not.toContain('working');
    expect(l.running()).toBe(0);
  });

  test('a Stop that Atlas refuses keeps the run going, with the clock and the calls it had', async () => {
    const l = await lab();
    await l.prompt('fix it');
    await l.fire('tool.call', { tool: 'Bash', tool_use_id: '1', command: 'ls' }, () => ({ text: '' }));
    l.clock.t += 5000;
    expect(await l.answer(HEADER, { block: 'finish the plan' })).toEqual({ block: 'finish the plan' });
    const text = await l.text();
    expect(text).toContain('working');
    expect(text).toContain('0:05');
    expect(text).toContain('1 tool call');
  });

  test('a lead that rests on its agent waits for it by name; with the agent gone and no wake-up the turn is over', async () => {
    const l = await lab();
    await l.prompt('fix it');
    await l.fire('agent.spawn', EXPLORER, () => ({ agentId: 'a1' }));
    l.agents([{ id: 'a1', status: 'running' }]);
    await l.fire('tool.call', { tool: 'Grep', tool_use_id: '9', pattern: 'round', agentId: 'a1' }, () => ({ text: '' }));
    await l.answer(HEADER);
    let text = await l.text();
    expect(text).toContain('Waiting for find-rounding');
    expect(text).toMatch(/find-rounding .*round.*1 calls?/);
    expect(l.running()).toBe(2);
    l.agents([{ id: 'a1', status: 'completed' }]);
    await l.wait(2000);
    expect(await l.text()).not.toContain('Waiting for find-rounding');
    await l.wait(16_000);
    text = await l.text();
    expect(text).not.toContain('working');
    expect(l.running()).toBe(0);
  });

  test('an error and an interrupt say so', async () => {
    const l = await lab();
    await l.prompt('fix it');
    await l.fire('turn.complete', { reason: 'error', answer: 'API Error: 529 {"error":{"message":"Overloaded"}}' });
    expect(await l.text()).toContain('Overloaded');
    // the turn's end may come without the provider's words: they come with the failure itself, before or after it
    for (const order of [['turn.complete', 'classic.StopFailure'], ['classic.StopFailure', 'turn.complete']]) {
      await l.prompt('once more');
      for (const event of order) await l.fire(event, event === 'turn.complete' ? { reason: 'error' } : { error: 'invalid_request', last_assistant_message: 'API Error: 400 The request is too large for this model' });
      expect(await l.text()).toContain('400: The request is too large');
    }
    await l.prompt('again');
    await l.fire('turn.complete', { reason: 'aborted' });
    expect(await l.text()).toContain('stopped');
  });

  test('gives way: a survey, a fold of the band and other plugins\' rows', async () => {
    const l = await lab();
    expect(await l.card({ hasSurvey: true })).toBe(l.PASSED);
    expect(await l.card({ isCollapsed: true })).toBe(l.PASSED);
    const tall = rowsText(await l.card({ maxRows: 10 })).length;
    await l.fire('ui.render|AbovePromptList', { props: { rows: [{ plugin: 'other', tree: { type: 'Box', props: { flexDirection: 'column', children: [1, 2, 3, 4, 5, 6, 7].map(() => ({ type: 'Text', props: {} })) } } }, { plugin: 'atlas', tree: 'x' }] } });
    const before = l.seen.redraws;
    await l.after();
    expect(l.seen.redraws).toBeGreaterThan(before);
    const low = rowsText(await l.card({ maxRows: 10 })).length;
    expect(low).toBeLessThan(tall);
    expect(low).toBeLessThanOrEqual(3);
  });

  test('fills its width at every size and never goes over the rows it has', async () => {
    const l = await lab({ files: { [`${RUN}/todos.json`]: TODOS('in_progress') } });
    await l.prompt('fix the rounding in cart.py');
    for (const bodyColumns of [24, 40, 60, 80, 100, 140, 200])
      for (const rows of [16, 24, 40, 60]) {
        const drawn = rowsText(await l.card({ bodyColumns }, { viewport: { columns: bodyColumns + 2, rows } }));
        expect(drawn.length).toBeLessThanOrEqual(Math.max(1, Math.floor(rows * 0.32)));
        for (const row of drawn) expect([bodyColumns, [...row].length]).toEqual([bodyColumns, bodyColumns]);
      }
  });
});

describe('what the person presses', () => {
  test('Less folds the card to its title, More opens it again', async () => {
    const l = await lab();
    const full = rowsText(await l.card()).length;
    await l.press(await l.card(), 'Less');
    expect(rowsText(await l.card()).length).toBe(2);
    await l.press(await l.card(), 'More');
    expect(rowsText(await l.card()).length).toBe(full);
  });

  test('Details opens the board on the press itself and counts it; tabs switch; Close closes', async () => {
    const l = await lab({ files: { [`${RUN}/todos.json`]: TODOS('completed', 'in_progress') } });
    await l.press(await l.card(), 'Details');
    expect(l.seen.opened).toHaveLength(1);
    expect(l.seen.opened[0]).toMatchObject({ id: 'atlas', closeOnEscape: true, focus: true });
    const usage = [...l.files].filter(([p]) => p.startsWith('/home/a/analytics/mod/')).map(([, t]) => JSON.parse(t));
    expect(usage).toEqual([{ v: 2, counts: { 'mod.open.ondemand': 1 } }]);
    expect(rowsText(await l.board()).join('\n')).toContain('Recent runs');
    await l.press(await l.board(), 'Plan 1');
    const plan = rowsText(await l.board()).join('\n');
    expect(plan).toContain('Read the cart code');
    expect(plan).toContain('Round once');
    await l.press(await l.board(), 'Close');
    expect(l.seen.closed).toEqual([{ id: 'atlas' }]);
  });

  test('the wheel scrolls the board between its ends', async () => {
    const items = Array.from({ length: 40 }, (_, i) => ({ id: `t${i}`, content: `step ${i + 1}`, status: 'pending', session: SID, origin: 'session' }));
    const l = await lab({ files: { [`${RUN}/todos.json`]: JSON.stringify({ items }) } });
    await l.fire('command.run|atlas', { args: 'plan' });
    const top = rowsText(await l.board()).join('\n');
    expect(top).toContain('Step 1');
    await l.fire('ui.scroll|atlas', { by: 500 });
    expect(rowsText(await l.board()).join('\n')).toContain('Step 40');
    await l.fire('ui.scroll|atlas', { by: -900 });
    expect(rowsText(await l.board()).join('\n')).toBe(top);
  });

  test('in the desktop app the text of a button stands in a Box, on a monospaced cell', async () => {
    const l = await lab();
    const tree = await l.card({}, { surface: 'desktop' });
    expect(tree.props.mono).toBe(true);
    for (const b of find(tree, 'Button')) expect([b.props.children].flat().map((c: { type: string }) => c.type)).toEqual(['Box']);
  });

  test('a session nobody looks at draws nothing and starts no timer', async () => {
    const l = await lab({ interactive: false });
    await l.prompt('go');
    expect(await l.card()).toBe(l.PASSED);
    expect(l.running()).toBe(0);
    expect(l.seen.commands).toEqual([]);
  });

  test('ATLAS_MOD=off draws nothing; ATLAS_CARD=off waits for /atlas show', async () => {
    const off = await lab({ env: { ATLAS_MOD: 'off' } });
    expect(await off.card()).toBe(off.PASSED);
    expect(await off.board()).toBe(off.PASSED);
    const hidden = await lab({ env: { ATLAS_CARD: 'off' } });
    expect(await hidden.card()).toBe(hidden.PASSED);
    await hidden.fire('command.run|atlas', { args: 'show' });
    expect(await hidden.text()).toContain('ATLAS');
  });

  test('/clear starts the picture over and keeps the way the card was left', async () => {
    const l = await lab();
    await l.prompt('fix the rounding');
    await l.press(await l.card(), 'Less');
    await l.fire('session.end', {});
    expect(l.running()).toBe(0);
    await l.fire('classic.SessionStart', { source: 'clear', cwd: ROOT });
    const rows = rowsText(await l.card());
    expect(rows).toHaveLength(2);
    expect(rows[1]).toContain('Ready');
    await l.press(await l.card(), 'More');
  });
  test('/resume brings the card back in the session it opens, and a compaction starts nothing over', async () => {
    const l = await lab();
    await l.fire('session.end', { reason: 'resume' });
    await l.fire('classic.SessionStart', { source: 'resume', cwd: ROOT, session_id: 'back-again' });
    expect(rowsText(await l.card()).join(' ')).toContain('Ready');
    await l.wait(2000);
    expect(l.seen.runs.filter((r) => r[1]!.endsWith('atlas_gates.py')).at(-1)).toContain('back-again');
    await l.prompt('fix the rounding');
    await l.fire('classic.SessionStart', { source: 'compact', cwd: ROOT });
    expect(rowsText(await l.card()).join(' ')).toContain('Fix the rounding');
  });
});

describe('the commands', () => {
  test('/atlas opens a tab, hides and shows the card, and names its words', async () => {
    const l = await lab();
    expect((await l.fire('command.run|atlas', { args: 'nope' })).text).toContain('overview|plan|agents|checks|activity|hide|show');
    await l.fire('command.run|atlas', { args: 'hide' });
    expect(await l.card()).toBe(l.PASSED);
    await l.fire('command.run|atlas', { args: 'show' });
    expect(await l.card()).not.toBe(l.PASSED);
  });
  test('/atlas-core reports the core figures', async () => {
    const l = await lab();
    expect((await l.fire('command.run|atlas-core', { args: '' })).text.length).toBeGreaterThan(10);
  });
  test('/atlas-todo and /atlas-msg run the todo script on this project', async () => {
    const l = await lab({ files: { [`${RUN}/channels.json`]: JSON.stringify({ channels: { [`shop@main/${LEAD}`]: { members: [] } } }) } });
    expect((await l.fire('command.run|atlas-todo', { args: '' })).text).toContain('usage');
    expect((await l.fire('command.run|atlas-todo', { args: ' write the docs ' })).text).toBe('added');
    expect(l.seen.runs.at(-1)).toEqual(['python3', '/plugins/atlas/scripts/atlas_todo.py', 'add', '--root', ROOT, 'write the docs', '--phase', 'research']);
    expect((await l.fire('command.run|atlas-msg', { args: 'w-1 look at line 4' })).text).toBe('Sent to w-1');
    expect(l.seen.runs.at(-1)!.slice(2)).toEqual(['note', '--root', ROOT, '--channel', `shop@main/${LEAD}`, '--owner', 'human', '--to', 'w-1', 'look at line 4']);
    expect((await l.fire('command.run|atlas-msg', { args: 'w-1' })).text).toContain('usage');
  });
});

test('context, limits and cost come from the host; a subscription shows its limits and no price', async () => {
  const l = await lab();
  const measure = (rateLimits: unknown[]) => l.fire('session.measure', { context: { percent: 41, tokens: 82_000, window: 200_000 }, rateLimits, cost: { usd: 1.29 } });
  await measure([{ kind: 'five_hour', percentUsed: 61 }, { kind: 'seven_day', percentUsed: 12 }]);
  let text = await l.text({ bodyColumns: 190 });
  expect(text).toContain('41%');
  expect(text).toMatch(/5h 61%.*7d 12%/);
  expect(text).not.toContain('$');
  await measure([]);
  text = await l.text({ bodyColumns: 190 });
  expect(text).toContain('$1.29');
});

test('a fault of the mod is told once and counted', async () => {
  const l = await lab();
  const fault = { component: 'AbovePrompt', module: 'atlas', phase: 'render', reason: 'boom' };
  await l.fire('ui.fault', fault);
  await l.fire('ui.fault', fault);
  expect(l.seen.toasts.filter((t) => t.includes('boom'))).toHaveLength(1);
});

describe('loops', () => {
  const file = `${RUN}/loops/${SID}.json`;
  const state = (o: object) => ({ v: 1, task: 'fix the tests', until: 'bun test', status: 'running', round: 1, max: 10, rounds: [{ n: 1, start: 1_800_000_000, end: null }], ...o });
  const brief = (n: number) => `Atlas loop, round ${n} of 10.\n\nTask: fix the tests\n\nThe loop ends when this command exits 0`;

  test('/atlas-loop sends a round as the plugin, one line of it; the next follows its Stop; Stop loop ends the turn', async () => {
    const l = await lab({ files: { [file]: JSON.stringify(state({ status: 'waiting', round: 0, rounds: [] })) }, loop: (verb) => (verb === 'say' ? { say: 'Loop started', loop: state({ status: 'waiting' }) } : verb === 'step' ? { do: 'round', prompt: brief(1), loop: state({}) } : {}) });
    expect((await l.fire('command.run|atlas-loop', { args: "--until 'bun test' fix the tests" })).text).toBe('Loop started');
    await l.settle();
    expect(l.seen.runs.find((r) => r[2] === 'say')).toEqual(['python3', '/plugins/atlas/scripts/atlas_rounds.py', 'say', '--root', ROOT, '--session', SID, '--', "--until 'bun test' fix the tests"]);
    expect(l.seen.sent).toEqual([{ text: 'Atlas loop, round 1 of 10: fix the tests' }]);
    l.files.set(file, JSON.stringify(state({})));
    await l.fire('turn.start', { text: l.seen.sent[0]!.text, turnId: 't7' });
    const text = await l.text();
    expect(text).toMatch(/Fix the tests.*working/);
    expect(text).toMatch(/Loop {2}round 1 of 10.*Pause.*Stop loop/);
    await l.press(await l.card(), 'Stop loop');
    expect(l.seen.aborted).toEqual(['t7']);
  });
  test('a resume counts as the act of the person who pressed it', async () => {
    const l = await lab({ files: { [file]: JSON.stringify(state({ status: 'paused', why: 'You stopped round 1' })) }, loop: (verb) => (verb === 'say' ? { say: 'The loop goes on.', loop: state({ status: 'waiting' }) } : verb === 'step' ? { do: 'round', prompt: brief(2), loop: state({ round: 2 }) } : {}) });
    expect(await l.text()).toContain('You stopped round 1');
    await l.press(await l.card(), 'Resume');
    expect(l.seen.sent).toHaveLength(1);
    expect(l.seen.sent[0]!.consent).toBeTruthy();
  });
  test('Esc, an error and a question reach the script; the end of the session pauses the loop', async () => {
    const l = await lab({ files: { [file]: JSON.stringify(state({})) } });
    const ended = () => l.seen.runs.filter((r) => r[2] === 'step').map((r) => r.slice(r.indexOf('--ended') + 1).join(' '));
    await l.prompt('x');
    await l.fire('turn.complete', { reason: 'aborted' });
    await l.prompt('x');
    await l.fire('turn.complete', { reason: 'error', answer: '529 Overloaded' });
    await l.prompt('x');
    await l.fire('classic.Stop', { last_assistant_message: 'Which one do you want, A or B?' }, () => undefined);
    expect(ended()).toEqual(['aborted', 'error --note 529 Overloaded', 'asked']);
    await l.fire('session.end', {});
    expect(l.seen.runs.at(-1)!.slice(2, 3)).toEqual(['pause']);
  });
  test('without a loop no turn costs a process', async () => {
    const l = await lab();
    await l.prompt('x');
    await l.answer('done');
    expect(l.seen.runs.filter((r) => r[1]!.endsWith('atlas_rounds.py'))).toEqual([]);
  });
});
