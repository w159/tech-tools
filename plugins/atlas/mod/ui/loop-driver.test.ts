// The host's side of a loop against a scripted atlas_rounds.py: what it asks, what it sends, when it waits and when it stops.
import { describe, expect, test } from 'claude-code/testing';
import { headOf, LoopDriver, roundOf } from './loop-driver';

const BRIEF = 'Atlas loop, round 2 of 10.\n\nTask: fix the tests\n\nThe loop ends when this command exits 0';
const loop = { status: 'running', task: 'fix the tests', round: 2, max: 10 };

function rig(answers: Record<string, unknown[]>, o: { file?: boolean; refuse?: boolean } = {}) {
  const asked: string[] = [];
  const sent: string[] = [];
  const timers: { ms: number; then: () => void; dead?: boolean }[] = [];
  const seen = { idle: true, aborted: 0, changed: 0, taken: undefined as string | undefined };
  const send = async (text: string) => {
    if (o.refuse) throw new Error('not now');
    sent.push(text);
  };
  const driver = new LoopDriver({
    run: async (verb, args) => {
      asked.push([verb, ...args.filter((a, i) => a !== '--runner' && args[i - 1] !== '--runner')].join(' '));
      const next = answers[verb]?.shift();
      return next === undefined ? 'not json' : JSON.stringify(next);
    },
    any: () => o.file !== false,
    after: (ms, then) => {
      const t = { ms, then, dead: false };
      timers.push(t);
      return { cancel: () => void (t.dead = true) };
    },
    now: () => 1_000_000,
    idle: () => seen.idle,
    send,
    abort: () => void seen.aborted++,
    changed: () => void seen.changed++,
    taken: () => seen.taken,
  });
  const settle = async () => {
    for (let i = 0; i < 40; i++) await Promise.resolve();
  };
  const due = async () => {
    for (const t of timers.filter((x) => !x.dead)) {
      t.dead = true;
      t.then();
    }
    await settle();
  };
  return { driver, asked, sent, timers, seen, settle, due, live: () => timers.filter((t) => !t.dead).map((t) => t.ms) };
}

describe('the loop driver', () => {
  test('a finished turn is reported and the next round goes out', async () => {
    const r = rig({ step: [{ do: 'round', prompt: BRIEF, loop }, { do: 'none', loop: { ...loop, status: 'met' } }] });
    await r.driver.settled({ reply: 'Entry 1 is in.' });
    expect(r.asked).toEqual(['step --ended ok']);
    expect(r.sent).toEqual([BRIEF]);
    r.driver.began();
    await r.due(); // it arrived: nothing is lost
    await r.driver.settled({ reply: 'Done.' });
    expect(r.asked).toEqual(['step --ended ok', 'step --ended ok']);
    expect(r.sent.length).toBe(1);
    expect(r.live()).toEqual([]);
  });
  test('how a turn ended reaches the script in its words', async () => {
    const r = rig({});
    await r.driver.settled({ aborted: true });
    await r.driver.settled({ error: '529 Overloaded' });
    await r.driver.settled({ reply: 'Which one do you want, A or B?' });
    expect(r.asked).toEqual(['step --ended aborted', 'step --ended error --note 529 Overloaded', 'step --ended asked']);
    expect(r.sent).toEqual([]);
  });
  test('without a loop no end of a turn runs anything', async () => {
    const r = rig({}, { file: false });
    await r.driver.open();
    await r.driver.settled({ reply: 'x' });
    await r.driver.close();
    expect(r.asked).toEqual([]);
  });
  test('a timed loop waits for its moment, and asks again only when the session is idle', async () => {
    const r = rig({ step: [{ do: 'wait', at: 1300, loop }, { do: 'wait', at: 1300, loop }, { do: 'round', prompt: BRIEF, loop }] });
    await r.driver.settled({ reply: 'x' });
    expect(r.live()).toEqual([300_000]);
    r.seen.idle = false;
    await r.due();
    expect(r.asked.length).toBe(1); // the person's turn runs: its end asks
    r.seen.idle = true;
    await r.driver.settled({ reply: 'x' });
    await r.due();
    expect(r.asked.at(-1)).toBe('step');
    expect(r.sent).toEqual([BRIEF]);
  });
  test('stopping ends the turn of a round, never a turn of the person', async () => {
    const r = rig({ step: [{ do: 'round', prompt: BRIEF, loop }], say: [{ say: 'Loop stopped.', loop }, { say: 'Loop stopped.', loop }] });
    expect(await r.driver.command('stop')).toBe('Loop stopped.');
    expect(r.seen.aborted).toBe(0);
    await r.driver.settled({ reply: 'x' });
    r.driver.began();
    await r.driver.command('stop');
    expect(r.seen.aborted).toBe(1);
    expect(r.live()).toEqual([]);
  });
  test('a round that cannot start pauses the loop with the reason', async () => {
    const refused = rig({ step: [{ do: 'round', prompt: BRIEF, loop }, {}] }, { refuse: true });
    await refused.driver.settled({ reply: 'x' });
    await refused.settle();
    expect(refused.asked.at(-1)).toBe('step --ended error --note not now');
    const lost = rig({ step: [{ do: 'round', prompt: BRIEF, loop }, {}] });
    await lost.driver.settled({ reply: 'x' });
    await lost.due();
    expect(lost.asked.at(-1)).toBe('step --ended error --note its turn did not start');
  });
  test('a start goes on by itself, a resume as the act of the person, a task alone as a question to the model', async () => {
    const r = rig({ say: [{ say: 'Loop started', loop: { ...loop, status: 'waiting' } }, { say: 'The loop goes on.', loop: { ...loop, status: 'waiting' } }, { say: 'Working out', ask: 'Atlas loop, to set up.' }], step: [{ do: 'round', prompt: BRIEF, loop }, { do: 'round', prompt: BRIEF, loop }] });
    const acted: string[] = [];
    await r.driver.command("--until 'x' fix");
    await r.settle();
    expect(r.sent).toEqual([BRIEF]);
    await r.driver.command('resume', (t) => void acted.push(t));
    expect(acted).toEqual([BRIEF]);
    await r.driver.command('fix it', (t) => void acted.push(t));
    expect(acted).toEqual([BRIEF, 'Atlas loop, to set up.']);
  });
  test("the host's own loop and a refusal of the script are answered in words", async () => {
    const r = rig({ say: [{ error: 'The check may only look.' }] });
    r.seen.taken = "omp's own /loop is running.";
    expect(await r.driver.command('every 5m x')).toBe("omp's own /loop is running.");
    expect(r.asked).toEqual([]);
    r.seen.taken = undefined;
    expect(await r.driver.command('--until "git push" x')).toBe('The check may only look.');
  });
  test('a closed session pauses its loop and sends nothing more', async () => {
    const r = rig({ step: [{ do: 'wait', at: 1300, loop }] });
    await r.driver.settled({ reply: 'x' });
    await r.driver.close();
    expect(r.asked.at(-1)).toBe('pause --why The session was closed');
    expect(r.live()).toEqual([]);
    await r.driver.settled({ reply: 'x' });
    expect(r.asked.length).toBe(2);
  });
  test('a brief and its line name the same round', () => {
    expect(headOf(BRIEF)).toBe('Atlas loop, round 2 of 10: fix the tests');
    expect(roundOf(BRIEF)).toEqual({ task: 'fix the tests', n: 2, max: 10 });
    expect(roundOf(headOf(BRIEF))).toEqual({ task: 'fix the tests', n: 2, max: 10 });
    expect(roundOf('Atlas loop, to set up. The person wants this done in a loop: fix it\n\nWork out')).toEqual({ task: 'fix it' });
    expect(roundOf('look at the atlas loop')).toBeUndefined();
  });
});
