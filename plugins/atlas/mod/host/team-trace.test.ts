// team-trace: the ATLAS_TEAM_DEBUG gate, the file it writes, the same-fields dedupe and the 500-line ring.
import { describe, expect, test } from 'claude-code/testing';
import type { EngineInterface } from 'claude-code';
import { memState } from '../test_helpers';
import { resetTeamTrace, teamTrace } from './team-trace';

const FILE = '/proj/.atlas/.run/team-debug.jsonl';

/** A fresh stub per test; the flag and the ring are module state, so each stub resets them first. */
function stub(flag: string | undefined) {
  resetTeamTrace();
  const writes: { path: string; text: string }[] = [];
  let tick = 0;
  const $ = {
    state: memState(),
    env: { get: async () => flag },
    clock: { now: async () => ++tick },
    fs: { write: async (path: string, text: string) => void writes.push({ path, text }) },
  } as unknown as EngineInterface;
  return { $, writes };
}

const linesOf = (text: string) => text.trimEnd().split('\n').map((l) => JSON.parse(l) as Record<string, unknown>);

describe('teamTrace', () => {
  test('writes nothing unless ATLAS_TEAM_DEBUG is 1', async () => {
    const { $, writes } = stub(undefined);
    await teamTrace($, '/proj', 'arm', { gen: 1 });
    expect(writes).toEqual([]);
    const off = stub('0');
    await teamTrace(off.$, '/proj', 'arm', { gen: 1 });
    expect(off.writes).toEqual([]);
  });

  test('writes one JSON line per event under the root, trailing slashes stripped', async () => {
    const { $, writes } = stub('1');
    await teamTrace($, '/proj//', 'arm', { gen: 1 });
    await teamTrace($, '', 'sleep', { gen: 1 }); // empty `at` keeps the remembered root
    expect(writes.at(-1)?.path).toBe(FILE);
    expect(linesOf(writes.at(-1)!.text)).toEqual([
      { t: 1, event: 'arm', gen: 1 },
      { t: 2, event: 'sleep', gen: 1 },
    ]);
  });

  test('the same event with the same fields twice writes one line', async () => {
    const { $, writes } = stub('1');
    await teamTrace($, '/proj', 'mux', { runs: [] });
    await teamTrace($, '/proj', 'mux', { runs: [] });
    expect(writes).toHaveLength(1);
    await teamTrace($, '/proj', 'mux', { runs: ['a'] });
    expect(linesOf(writes.at(-1)!.text)).toHaveLength(2);
  });

  test('more than 500 events keeps the last 500', async () => {
    const { $, writes } = stub('1');
    for (let n = 0; n < 520; n++) await teamTrace($, '/proj', 'arm', { gen: n });
    const lines = linesOf(writes.at(-1)!.text);
    expect(lines).toHaveLength(500);
    expect(lines[0]?.gen).toBe(20);
    expect(lines.at(-1)?.gen).toBe(519);
  });

  test('a failing fs.write never throws', async () => {
    const { $ } = stub('1');
    ($ as unknown as { fs: { write: () => Promise<never> } }).fs.write = async () => { throw new Error('disk'); };
    await expect(teamTrace($, '/proj', 'arm', { gen: 1 })).resolves.toBeUndefined();
  });
});
