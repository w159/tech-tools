// clickable.ts (S1): the one chip idiom. Active chip = accent fill + the readable ink, bold; inactive chip = raised tile; hover = accent-tinted fill + underline; chevrons unchanged.
import { describe, expect, test } from 'claude-code/testing';
import { PALETTES, type Ui } from '../design/atlas-ui';
import { activeChipStyle, chevron, chipStyle, hoverStyle } from './clickable';

const mocha: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const latte: Ui = { theme: 'latte', ascii: false, color: 'truecolor' };
const mono: Ui = { theme: 'mocha', ascii: false, color: 'none' };

describe('chip idiom', () => {
  for (const ui of [mocha, latte]) {
    test(`${ui.theme}: J3 (round 10): the active chip is the most salient of the row: a tile a step brighter than the idle chips', the brightest text, bold and underlined; the violet fill is the ATLAS pill's alone`, () => {
      const on = activeChipStyle(ui);
      const off = chipStyle(ui);
      expect(on.backgroundColor).not.toBe(PALETTES[ui.theme].accent);
      expect(on.backgroundColor).not.toBe(off.backgroundColor);
      expect(on.bold).toBe(true);
      expect(on.underline).toBe(true);
      expect(on.color).toBe(ui.theme === 'latte' ? PALETTES.latte.text : '#ffffff');
    });
    test(`${ui.theme}: the hover fill differs from the active fill and the inactive tile, and underlines`, () => {
      const h = hoverStyle(ui, 'band:health');
      expect(h.backgroundColor).toBeDefined();
      expect(h.backgroundColor).not.toBe(activeChipStyle(ui).backgroundColor);
      expect(h.backgroundColor).not.toBe(chipStyle(ui).backgroundColor);
      expect(h.underline).toBe(true);
      expect(h.scope).toBe('band:health');
    });
  }
  test('with no colour the active chip is inverse and the inactive chip underlined', () => {
    expect(activeChipStyle(mono)).toEqual({ inverse: true, bold: true });
    expect(chipStyle(mono)).toEqual({ underline: true });
    expect(hoverStyle(mono, 'k').backgroundColor).toBeUndefined();
  });
  test('the chevron helper is unchanged', () => {
    expect(chevron(false, { ascii: false })).toBe('▸');
    expect(chevron(true, { ascii: false })).toBe('▾');
    expect(chevron(false, { ascii: true })).toBe('>');
    expect(chevron(true, { ascii: true })).toBe('v');
  });
});
