// mod/data/entered.ts: the one record of the steps a run entered (R2, round 5).
import { describe, expect, test } from 'claude-code/testing';
import { enteredFor, forgetEntered, recordEntered } from './entered';

const SIX = ['research', 'theory', 'test', 'validate', 'implement', 'verify'];

describe('the entered-steps record', () => {
  test('a run that entered research and then ended reads [research]; idle never enters a step', () => {
    forgetEntered();
    recordEntered('c', SIX, 'research', 'idle', 'band');
    expect(enteredFor('c')).toEqual([]);
    recordEntered('c', SIX, 'research', 'working', 'band');
    recordEntered('c', SIX, 'done', 'done', 'band');
    expect(enteredFor('c')).toEqual(['research']);
    forgetEntered();
  });
  test('once the band records a channel the panel reads its record and does not move it', () => {
    forgetEntered();
    recordEntered('c', SIX, 'research', 'working', 'band');
    expect(recordEntered('c', SIX, 'test', 'working', 'panel')).toEqual(['research']);
    expect(enteredFor('c')).toEqual(['research']);
    forgetEntered();
  });
  test('a new run after a finished one starts a fresh record', () => {
    forgetEntered();
    recordEntered('c', SIX, 'research', 'working', 'band');
    recordEntered('c', SIX, 'done', 'done', 'band');
    recordEntered('c', SIX, 'test', 'working', 'band');
    expect(enteredFor('c')).toEqual(['test']);
    forgetEntered();
  });
});
