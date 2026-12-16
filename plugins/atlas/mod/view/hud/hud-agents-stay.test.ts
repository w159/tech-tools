// R047: while a worker runs, the SUBAGENTS rows stay at 110 columns; the block never folds to its title alone.
import { describe, expect, test } from 'claude-code/testing';
import { runsString, type Ui } from '../../design/atlas-ui';
import type { TodoItem } from '../../contract';
import { hudLines, type HudAgent } from './hud';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const todo = (i: number, status: string): TodoItem => ({ id: `t${i}`, content: `Task number ${i} with a title`, status }) as unknown as TodoItem;
const worker = (name: string): HudAgent => ({ name, role: 'implementer', state: 'working', ui: 'running', since: 0, model: 'sonnet' });

// One layout case: the label of a layout that shows SUBAGENTS without a worker row, else none.
const lostRow = (merge: boolean, maxRows: number, n: number, t: number): string[] => {
  const agents = Array.from({ length: n }, (_, i) => worker(`w${i}-implementer`));
  const todos = Array.from({ length: t }, (_, i) => todo(i, i === 0 ? 'in_progress' : 'pending'));
  const rows = hudLines({ todos, agents }, { merge, cols: 110, maxRows, ui, now: 0 }).map(runsString);
  const folded = rows.some((r) => r.includes('SUBAGENTS')) && !rows.some((r) => /w\d-implementer/.test(r));
  return folded ? [`merge=${merge} rows=${maxRows} workers=${n} todos=${t}`] : [];
};
const grid = <T,>(xs: T[], f: (x: T) => string[]): string[] => xs.flatMap(f);

describe('R047: a running worker keeps its row at 110 columns', () => {
  for (const merge of [false, true]) {
    test(`every height from 8 to 30 rows, 1 to 3 workers, 0 to 8 todos (merge=${merge})`, () => {
      const cases = grid([8, 10, 12, 16, 20, 30], (r) => grid([1, 2, 3], (n) => grid([0, 2, 5, 8], (t) => lostRow(merge, r, n, t))));
      expect(cases).toEqual([]);
    });
  }
});
