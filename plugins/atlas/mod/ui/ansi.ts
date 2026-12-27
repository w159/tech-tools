// Paints a Line as one ANSI row for Pi and omp. Truecolor, 256 colours, or attributes only under NO_COLOR. Pure.
import type { Fill, Hex, Line, Palette, Run, Tone, Ui } from './line';
import { toAscii } from './marks';

export type Depth = 'truecolor' | '256';
const CUBE = [0, 95, 135, 175, 215, 255];
const parse = (h: Hex): number[] => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) || 0);
const cache = new Map<Hex, number>();
/** Nearest xterm-256 index: the 6x6x6 cube or the grey ramp, whichever is closer. */
export function to256(hex: Hex): number {
  const hit = cache.get(hex);
  if (hit !== undefined) return hit;
  const c = parse(hex);
  const near = c.map((v) => CUBE.reduce((best, x, i) => (Math.abs(x - v) < Math.abs(CUBE[best]! - v) ? i : best), 0));
  const far = (o: number[]) => o.reduce((n, v, i) => n + (v - c[i]!) ** 2, 0);
  const g = Math.max(0, Math.min(23, Math.round((c.reduce((a, b) => a + b, 0) / 3 - 8) / 10)));
  const index = far(near.map((i) => CUBE[i]!)) <= far([0, 0, 0].map(() => 8 + g * 10)) ? 16 + 36 * near[0]! + 6 * near[1]! + near[2]! : 232 + g;
  if (cache.size > 2000) cache.clear();
  cache.set(hex, index);
  return index;
}
const code = (hex: Hex, depth: Depth, back: boolean): string => (depth === '256' ? `${back ? 48 : 38};5;${to256(hex)}` : `${back ? 48 : 38};2;${parse(hex).join(';')}`);
export const toneHex = (p: Palette, tone: Tone | Fill): Hex => p[tone];

function paintRun(r: Run, ui: Ui, depth: Depth): string {
  const sgr: string[] = [];
  if (r.b) sgr.push('1');
  if (r.u) sgr.push('4');
  if (ui.color) {
    const fg = r.hex ?? (r.fg ? toneHex(ui.p, r.fg) : undefined);
    if (fg && r.t.trim()) sgr.push(code(fg, depth, false));
    if (r.bg) sgr.push(code(toneHex(ui.p, r.bg), depth, true));
  } else {
    if (r.bg) sgr.push('7'); // a chip or the ATLAS mark without colour is reverse video
    if (r.fg === 'faint' || r.fg === 'line') sgr.push('2');
  }
  const t = ui.ascii ? toAscii(r.t) : r.t;
  return sgr.length ? `\x1b[${sgr.join(';')}m${t}\x1b[0m` : t;
}
export const paint = (line: Line, ui: Ui, depth: Depth = 'truecolor'): string => line.map((r) => paintRun(r, ui, depth)).join('');

/** The action drawn at cell `x` of `line`. */
export function actionAt(line: Line | undefined, x: number, width: (s: string) => number): string | null {
  let at = 0;
  for (const r of line ?? []) {
    at += width(r.t);
    if (x < at) return r.act ?? null;
  }
  return null;
}
