// What the mod adds around the panels: the transcript rows, the context it gives the model, the effort of a worker, and
// what the person may miss (mod/host/transcript.ts, discipline.ts, notify.ts).
import { describe, expect, test } from 'claude-code/testing';
import { HEAVY_CHARS, isVague } from './discipline';
import { find, lab, LEAD, ROOT, rowsText, RUN, SID } from '../test-host';

const HEADER = '**ATLAS** | 🔍 research | one place rounds';
const AGENTS = '/plugins/atlas/agents';

describe('the transcript', () => {
  const message = (l: Awaited<ReturnType<typeof lab>>, props: Record<string, unknown>) => l.fire('ui.render|AssistantMessage', { surface: 'terminal', props }, () => l.PASSED);
  test('the header is one coloured line in plain words, the reply stays markdown under it', async () => {
    const l = await lab();
    const tree = await message(l, { text: `${HEADER}\n\n**Two** places round.` });
    const [line, body] = tree.props.children;
    expect(rowsText({ type: 'Box', props: { children: [line] } }).join('')).toContain('ATLAS 🔍 research | one place rounds');
    expect(find(line, 'Text').every((t) => /^#/.test(t.props.color))).toBe(true);
    expect(body).toMatchObject({ type: 'Markdown', props: { text: expect.stringContaining('**Two** places round.') } });
    expect(await message(l, { text: 'No header here.' })).toBe(l.PASSED);
    expect(await message(l, { text: HEADER, isSummary: true })).toBe(l.PASSED);
  });
  test('while the reply streams the raw header never shows', async () => {
    const l = await lab();
    const first = await l.fire('classic.MessageDisplay', { index: 0, delta: `${HEADER}\n` }, () => ({}));
    expect(first.displayContent).toContain('ATLAS 🔍 research | one place rounds');
    expect(first.displayContent).not.toContain('**');
    expect(await l.fire('classic.MessageDisplay', { index: 1, delta: HEADER }, () => 'same')).toBe('same');
  });
  test('an Atlas worker is one row with its name and goal; any other tool and an opened row stay the host\'s', async () => {
    const l = await lab();
    const props = { tool: 'Agent', isRunning: true, input: { subagent_type: 'atlas:explorer', name: 'find-rounding', prompt: 'GOAL: find every place that rounds.' } };
    const row = await l.fire('ui.render|ToolUse', { surface: 'terminal', viewport: { columns: 100 }, props }, () => l.PASSED);
    expect(rowsText(row)).toHaveLength(1);
    expect(rowsText(row)[0]).toMatch(/find-rounding .*find every place that rounds/i);
    for (const other of [{ ...props, tool: 'Bash' }, { ...props, isExpanded: true }, { ...props, input: { subagent_type: 'Explore' } }])
      expect(await l.fire('ui.render|ToolUse', { surface: 'terminal', props: other }, () => l.PASSED)).toBe(l.PASSED);
  });
});

describe('what the model is given', () => {
  test('every prompt carries the header reminder; a vague one the facts too; the words stay as typed', async () => {
    const l = await lab({ files: { [`${RUN}/todos.json`]: JSON.stringify({ items: [{ id: 'a', content: 'round once', status: 'pending', session: SID, origin: 'session' }] }) } });
    await l.settle();
    const clear = await l.fire('prompt.submit', { text: 'fix add() in app.py so tests/test_app.py passes', origin: { kind: 'composer' } });
    expect(clear.text).toBe('fix add() in app.py so tests/test_app.py passes');
    expect(clear.context).toHaveLength(1);
    expect(clear.context[0]).toContain('**ATLAS**');
    const vague = await l.fire('prompt.submit', { text: 'keep going', origin: { kind: 'composer' } });
    expect(vague.context[1]).toBe(`atlas facts: repo ${ROOT}; branch main; phase research; open todos: round once`);
    expect((await l.fire('prompt.submit', { text: 'keep going', origin: { kind: 'sdk' } })).context).toHaveLength(1);
  });
  test('what counts as vague', () => {
    for (const t of ['keep going', 'fix it please', 'make it better']) expect([t, isVague(t)]).toEqual([t, true]);
    for (const t of ['', '/clear', 'fix cart.py', 'run the tests', 'use "round"', 'bump to 3', 'x '.repeat(40)]) expect([t, isVague(t)]).toEqual([t, false]);
  });
  test('a worker runs at the effort of its role file; the lead and other agents keep theirs', async () => {
    const l = await lab({ files: { [`${AGENTS}/explorer.md`]: '---\nname: explorer\neffort: low\n---\nbody', [`${AGENTS}/planner.md`]: '---\nname: planner\neffort: ultra\n---\n' } });
    const step = async (agentId?: string) => {
      let sent: any;
      const gen = await l.fire('turn.step', { effort: 'high', ...(agentId ? { agentId } : {}) }, async function* (e: any) { sent = e; yield 1; } as never);
      for await (const _ of gen) void _;
      return sent.effort;
    };
    await l.prompt('go');
    for (const [id, role] of [['a1', 'atlas:explorer'], ['a2', 'atlas:planner'], ['a3', 'Explore']]) await l.fire('agent.spawn', { subagentType: role, prompt: 'x' }, () => ({ agentId: id }));
    expect([await step(), await step('a1'), await step('a2'), await step('a3')]).toEqual(['high', 'low', 'high', 'high']);
  });
  test('the fourth bulky result of a turn gets one word, and a worker used resets the count', async () => {
    const l = await lab();
    const big = (id: string, tool = 'Read') => l.fire('tool.call', { tool, tool_use_id: id }, () => ({ text: 'x'.repeat(HEAVY_CHARS) }));
    await l.prompt('go');
    for (const id of ['1', '2', '3']) await big(id);
    expect(l.seen.toasts).toEqual([]);
    await big('w', 'Agent');
    for (const id of ['4', '5', '6']) await big(id);
    expect(l.seen.toasts).toEqual([]);
    await big('7');
    await big('8');
    expect(l.seen.toasts).toEqual(['atlas: 4 large results in this context; a worker can take the next bulky one']);
  });
});

describe('what the person may miss', () => {
  const note = (text: string, ts: number, to = 'human') => `${JSON.stringify({ channel: `shop@main/${LEAD}`, owner: 'w-1', to, text, ts, seq: ts })}\n`;
  const board = `${RUN}/board/shop.jsonl`;
  test('a new note to the person is a toast that fits its 40 cells; old notes and notes to others are not', async () => {
    const l = await lab({ files: { [`${RUN}/channels.json`]: JSON.stringify({ channels: { [`shop@main/${LEAD}`]: { members: [{ name: 'w-1' }] } } }), [board]: note('old news', 5) } });
    await l.prompt('go');
    await l.answer(HEADER);
    expect(l.seen.toasts).toEqual([]);
    l.files.set(board, note('old news', 5) + note('for the lead', 6, LEAD) + note('should refunds round per line or per order total', 7));
    await l.prompt('go on');
    await l.answer(HEADER);
    expect(l.seen.toasts).toHaveLength(1);
    expect(l.seen.toasts[0]).toContain('w-1: should refunds');
    expect([...l.seen.toasts[0]!].length).toBeLessThanOrEqual(40);
  });
  test('the step in progress is the suggestion at rest, never over a question', async () => {
    const l = await lab({ files: { [`${RUN}/todos.json`]: JSON.stringify({ items: [{ id: 'a', content: '[research] read the cart code', status: 'in_progress', session: SID, origin: 'session' }] }) } });
    await l.prompt('go');
    await l.answer(HEADER);
    expect(l.seen.suggested.at(-1)).toContain('read the cart code');
    l.seen.suggested.length = 0;
    await l.prompt('go');
    await l.fire('turn.complete', { reason: 'answer', answer: '**ATLAS** | ⛔ blocked | your call\n\nShould refunds round per line?', usage: {} });
    await l.fire('classic.Stop', {}, () => undefined);
    expect(l.seen.suggested).toEqual([]);
  });
  test('the sound of a new phase plays only where the option is on', async () => {
    for (const on of [true, false]) {
      const l = await lab({ options: { atlas_mod_sound: on } as never });
      await l.prompt('go');
      await l.answer(HEADER);
      await l.answer(HEADER.replace('research', 'test').replace('🔍', '🧪'));
      expect(l.seen.played).toEqual(on ? ['mod/advance.wav'] : []);
    }
  });
});
