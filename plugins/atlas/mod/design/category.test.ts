// category.ts: seven categories, seven distinct tokens, none an error colour, every one legible on the panel in every theme.
import { describe, expect, test } from 'claude-code/testing';
import { PALETTES, ROLE_HEX, STATE_TOKEN, contrast, roleHex, surfaceHex, type ThemeName } from './atlas-ui';
import { ROLE_COLOUR } from './theme';
import { CATEGORY_TOKEN, categoryRun, type Category } from './category';

/** CIE76 delta E between two #rrggbb colours (D65, sRGB). */
const lab = (hex: string): [number, number, number] => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)) as [number, number, number];
  const f = (t: number): number => (t > 216 / 24389 ? Math.cbrt(t) : ((24389 / 27) * t + 16) / 116);
  const [x, y, z] = [f((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047), f(0.2126 * r + 0.7152 * g + 0.0722 * b), f((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883)];
  return [116 * y - 16, 500 * (x - y), 200 * (y - z)];
};
const deltaE76 = (a: string, b: string): number => Math.hypot(...lab(a).map((v, i) => v - lab(b)[i]!));

const categories = Object.keys(CATEGORY_TOKEN) as Category[];
const themes = Object.keys(PALETTES) as ThemeName[];

describe('CATEGORY_TOKEN', () => {
  test('maps seven categories to seven distinct tokens', () => {
    expect(categories).toHaveLength(7);
    expect(new Set(Object.values(CATEGORY_TOKEN)).size).toBe(7);
  });
  test('never uses the colours reserved for failed and blocked', () => {
    const reserved = [STATE_TOKEN.failed, STATE_TOKEN.blocked];
    for (const c of categories) expect(reserved).not.toContain(CATEGORY_TOKEN[c]);
  });
  test('never borrows the done colour (a category is not a state)', () => {
    for (const c of categories) expect(CATEGORY_TOKEN[c]).not.toBe(STATE_TOKEN.done);
  });
  const need: Record<ThemeName, number> = { mocha: 7, latte: 4.5 };
  for (const theme of themes) {
    const p = PALETTES[theme];
    const hexes = categories.map((c) => p[CATEGORY_TOKEN[c]].toLowerCase());
    test(`every colour has ${need[theme]}:1 contrast on the ${theme} panel`, () => {
      for (const c of categories) expect(contrast(p[CATEGORY_TOKEN[c]], p.panel)).toBeGreaterThanOrEqual(need[theme]);
    });
    test(`${theme}: the seven hexes are pairwise distinct`, () => {
      expect(new Set(hexes).size).toBe(7);
    });
    test(`${theme}: no category hex equals a state hex or a role hex`, () => {
      const states = Object.values(STATE_TOKEN).map((t) => p[t].toLowerCase());
      const roles = [...Object.values(ROLE_HEX).map((h) => h.truecolor.toLowerCase()), ...Object.keys(ROLE_COLOUR).map((r) => roleHex(r, 'truecolor', theme)?.toLowerCase())];
      for (const h of hexes) {
        expect(states).not.toContain(h);
        expect(roles).not.toContain(h);
      }
    });
  }
  test('Mocha: pairwise CIE76 delta E is at least 20', () => {
    const p = PALETTES.mocha;
    for (let i = 0; i < categories.length; i++)
      for (let j = i + 1; j < categories.length; j++)
        expect(deltaE76(p[CATEGORY_TOKEN[categories[i]!]], p[CATEGORY_TOKEN[categories[j]!]])).toBeGreaterThanOrEqual(20);
  });
  for (const theme of themes) {
    test(`${theme}: the 256-colour fallbacks are seven distinct indices`, () => {
      const idx = categories.map((c) => surfaceHex(CATEGORY_TOKEN[c], { theme, color: '256' }));
      expect(new Set(idx).size).toBe(7);
    });
  }
});

describe('categoryRun', () => {
  test('carries the category tone and the text', () => {
    expect(categoryRun('plan', 'PLAN')).toEqual({ t: 'PLAN', tone: CATEGORY_TOKEN.plan });
  });
  test('extra props are kept', () => {
    expect(categoryRun('time', '3s', { bold: true })).toEqual({ t: '3s', tone: CATEGORY_TOKEN.time, bold: true });
  });
});
