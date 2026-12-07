// A-087: forgetEnded, forgetRefusals, resetWorkerFacts and resetFirstDone had no production caller, so a worker end, a Stop refusal or a TIME/CALLS cell from one session leaked into the next.
// session.start (hooks.ts) is the one place a session's run state is reset; the engine hook cannot run under bun, so the call site is pinned in the source.
import { readFileSync } from 'node:fs';
import { describe, expect, test } from 'claude-code/testing';

describe('session.start forgets the previous session\'s run state', () => {
  test('hooks.ts calls forgetEnded, forgetRefusals, resetWorkerFacts and resetFirstDone', () => {
    const src = readFileSync(new URL('./hooks.ts', import.meta.url), 'utf8');
    for (const fn of ['forgetEnded', 'forgetRefusals', 'resetWorkerFacts', 'resetFirstDone']) expect(src, fn).toMatch(new RegExp(`^\\s*[^/\\n]*\\b${fn}\\(\\)`, 'm'));
  });
});
