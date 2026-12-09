import { describe, expect, test } from 'claude-code/testing';
import { BUG_COLORS, BUG_W, HEAD_W, beetleCells, headCells, type BotMood, type Jaw } from './chomp-art';

const MOODS: BotMood[] = ['run', 'think', 'done', 'failed', 'queued'];
const JAWS: Jaw[] = [0, 1, 2];
const ALL_HEADS = JAWS.flatMap((jaw) => MOODS.flatMap((mood) => [false, true].map((blink) => headCells(jaw, blink, mood))));

describe('chomp-art head', () => {
  test('is five cells for every jaw, blink and mood, one character each', () => {
    for (const h of ALL_HEADS) {
      expect(h).toHaveLength(HEAD_W);
      expect(h.map((c) => [...c.ch].length)).toEqual(h.map(() => 1));
    }
  });
  test('the jaw cell differs shut, ajar and open; open sits on the dark mouth', () => {
    const jaw = JAWS.map((j) => headCells(j, false, 'run')[3]!);
    expect(jaw.map((c) => c.ch)).toEqual(['▬', '╤', ' ']);
    expect(jaw[2]!.bg).not.toBe(jaw[0]!.bg);
  });
  test('the eye shows the mood: lit, blinking, smiling done, failed on red', () => {
    expect(headCells(0, false, 'run')[1]!.ch).toBe('◉');
    expect(headCells(0, true, 'run')[1]!.ch).toBe('–');
    expect(headCells(0, false, 'done')[1]!.ch).toBe('◡');
    expect(headCells(0, false, 'failed')[1]!.ch).toBe('✕');
    expect(headCells(0, false, 'failed')[2]!.bg).not.toBe(headCells(0, false, 'run')[2]!.bg);
  });
  test('a queued head is dimmer than a running one', () => {
    expect(headCells(0, false, 'queued')[2]!.bg).not.toBe(headCells(0, false, 'run')[2]!.bg);
  });
});

describe('chomp-art beetle', () => {
  test('is two braille cells and the legs alternate every step', () => {
    const a = beetleCells(0, '#fff');
    expect(a).toHaveLength(BUG_W);
    for (const c of a) expect(/[⠀-⣿]/.test(c.ch)).toBe(true);
    expect(beetleCells(1, '#fff').map((c) => c.ch)).not.toEqual(a.map((c) => c.ch));
    expect(beetleCells(2, '#fff')).toEqual(a);
  });
  test('carries its own colour, and the palette has several', () => {
    expect(beetleCells(0, BUG_COLORS[1]!)[0]!.fg).toBe(BUG_COLORS[1]);
    expect(new Set(BUG_COLORS).size).toBeGreaterThan(2);
  });
});
