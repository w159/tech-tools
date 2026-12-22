// mod/design/rail.ts: the one phase rail every surface asks.
import { describe, expect, test } from 'claude-code/testing';
import { RAIL_DEFAULT, railFits, railIds, railLabels, railNo, railOf } from './rail';

describe('the phase rail', () => {
  test('validate, blocked and done are not steps; an empty list is the default rail', () => {
    expect(railIds(['research', 'theory', 'test', 'validate', 'implement', 'verify', 'done', 'blocked'])).toEqual(['research', 'theory', 'test', 'implement', 'verify']);
    expect(railIds([])).toEqual([...RAIL_DEFAULT]);
    expect(railIds(undefined)).toEqual([...RAIL_DEFAULT]);
  });
  test('the lit step, its index and its number', () => {
    const ids = railIds();
    expect(railNo(railOf(ids, 'implement'))).toBe('4/5');
    expect(railOf(ids, 'done').index).toBe(5);
    expect(railOf(ids, 'blocked', 'test').phase).toBe('test');
    expect(railOf(ids, 'blocked').phase).toBe('research');
  });
});

// R2 (round 5): a finished run lights only the steps it entered. The old rail lit every step once the phase read `done`, so a run that only
// entered research read `done 6/6` (critics main-150/done.txt:40 beside `● research ○ theory ...`).
describe('a finished run is honest about the steps it entered', () => {
  const six = ['research', 'theory', 'test', 'validate', 'implement', 'verify'];
  test('done after research only: research done, the rest skipped, the count 1/6', () => {
    const r = railOf(six, 'done', null, ['research']);
    expect(r.states).toEqual(['done', 'skipped', 'skipped', 'skipped', 'skipped', 'skipped']);
    expect(railNo(r)).toBe('1/6');
  });
  test('done with no record of any step: nothing reads done, the count 0/n', () => {
    expect(railNo(railOf(railIds(), 'done'))).toBe('0/5');
    expect(railOf(railIds(), 'done').states.every((s) => s === 'skipped')).toBe(true);
  });
  test('done after every step: every step done, n/n', () => {
    const r = railOf(six, 'done', null, six);
    expect(r.states.every((s) => s === 'done')).toBe(true);
    expect(railNo(r)).toBe('6/6');
  });
  test('a working run: entered steps done, a passed step it never entered skipped, the lit one current, the rest pending', () => {
    const r = railOf(six, 'test', null, ['research', 'test']);
    expect(r.states).toEqual(['done', 'skipped', 'current', 'pending', 'pending', 'pending']);
    expect(railNo(r)).toBe('3/6');
  });
});

describe('the rail fits one row', () => {
  const six = ['research', 'theory', 'test', 'validate', 'implement', 'verify'];
  test('full labels where they fit, else the three-letter ones; never a lone verify on a second row', () => {
    expect(railLabels(six, 80)).toEqual(six);
    expect(railLabels(six, 53)).toEqual(['res', 'theo', 'test', 'val', 'impl', 'ver']);
    expect(railLabels(six, 44)).toEqual(['res', 'theo', 'test', 'val', 'impl', 'ver']);
    // H3 (round 9): the lit (or stopped) step keeps its whole word where the row allows
    expect(railLabels(six, 52, 0)).toEqual(['research', 'theo', 'test', 'val', 'impl', 'ver']);
    expect(railLabels(six, 38, 0)).toEqual(['res', 'theo', 'test', 'val', 'impl', 'ver']); // the short set fits one cell apart
    expect(railLabels(six, 30, 0)).toEqual(['research', '', '', '', '', '']); // H7 (round 9): narrower, the lit step keeps its word and the others are their marks, never a cut label
    expect(railFits(railLabels(six, 53), 53)).toBe(true);
    expect(railFits(railLabels(six, 44), 44)).toBe(true);
  });
});
