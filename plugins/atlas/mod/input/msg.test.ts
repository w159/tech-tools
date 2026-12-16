// /atlas-msg <member> <text>: DM any colony member from the command line.
import { describe, expect, test } from 'claude-code/testing';
import { parseMsgArgs } from './msg';

describe('parseMsgArgs', () => {
  test('splits the member from the message text', () => {
    expect(parseMsgArgs('  impl-a   run the tests  ')).toEqual({ to: 'impl-a', text: 'run the tests' });
  });
  test('a member with no text is a usage error', () => {
    expect(parseMsgArgs('impl-a')).toEqual({ error: 'usage: /atlas-msg <member> <text>' });
  });
  test('empty args is a usage error', () => {
    expect(parseMsgArgs('')).toEqual({ error: 'usage: /atlas-msg <member> <text>' });
  });
});
