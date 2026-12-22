// Chomp-bot art for the SUBAGENTS lanes, one text row tall. The head is five cells of solid-colour blocks and font glyphs (a boxy robot: amber antenna stub, an eye on teal,
// one teal cell, a jaw cell whose teeth part into a dark mouth, a teal right edge); the prey is a two-cell braille beetle whose legs alternate each frame.
// Glyphs render at font resolution, braille only has 4 dot rows per row, which is why the face is glyphs and only the beetle is dots. Pure: no clock, no random.
import type { Run } from '../../design/atlas-ui';

export type Cell = { ch: string; fg?: string; bg?: string; bold?: boolean; tone?: Run['tone'] };
export type BotMood = 'run' | 'think' | 'done' | 'failed' | 'queued';
/** 0 shut, 1 ajar (teeth parting), 2 open (blank on the dark mouth). */
export type Jaw = 0 | 1 | 2;

/** `value` when `on` is truthy, else nothing: the spread form of an optional field. */
export const when = <T extends object>(on: unknown, value: T): T | Record<string, never> => (on ? value : {});

export const HEAD_W = 5;
export const BUG_W = 2;
export const BUG_COLORS: readonly string[] = ['#f472b6', '#fbbf24', '#a3e635', '#60a5fa', '#c084fc'];

const TEAL = '#af87ff'; // H5 (round 9): the band's own violet ramp (xterm 141), never a teal no other surface uses
const EYE_LIT = '#ecfeff';
const AMBER = '#875faf'; // the antenna in the ramp's dark step (xterm 97), not a second amber
const TOOTH = '#f1f5f9';
const MOUTH = '#0b0f17';
const RED = '#f87171';
const RED_DARK = '#7f1d1d';
const DIM = '#6b7280';

/** The five head cells for a jaw state, a blink and a mood. */
export function headCells(jaw: Jaw, blink: boolean, mood: BotMood): Cell[] {
  const body = BODY[mood] ?? TEAL;
  return [{ ch: '▕', fg: AMBER }, eyeCell(blink, mood, body), { ch: ' ', fg: body, bg: body }, ...jawCells(jaw, body)];
}

const BODY: Partial<Record<BotMood, string>> = { failed: RED, queued: DIM };
const EYE: Partial<Record<BotMood, string>> = { failed: '✕', done: '◡' };

const eyeCell = (blink: boolean, mood: BotMood, body: string): Cell => ({ ch: EYE[mood] ?? (blink ? '–' : '◉'), fg: mood === 'failed' ? RED_DARK : EYE_LIT, bg: body });

/** The jaw cell and the right edge: open puts a blank on the dark mouth. */
const jawCells = (jaw: Jaw, body: string): Cell[] => {
  const open = jaw === 2;
  return [{ ch: ['▬', '╤', ' '][jaw]!, fg: TOOTH, bg: open ? MOUTH : body }, { ch: open ? '▘' : '▌', fg: body }];
};

// Braille dot bits by [row][column] inside one cell.
const DOT = [[0x01, 0x08], [0x02, 0x10], [0x04, 0x20], [0x40, 0x80]] as const;
// A beetle is 4x4 dots (2 cells); the legs row differs between the two steps.
const BEETLE = [['.##.', '####', '####', '#..#'], ['.##.', '####', '####', '.##.']] as const;
const rowBits = (line: string | undefined, x: number, row: readonly number[]): number => row.reduce((bits, bit, d) => (line?.[x + d] === '#' ? bits | bit : bits), 0);
const braille = (g: readonly string[], x: number): string => String.fromCharCode(0x2800 + DOT.reduce((bits, row, y) => bits | rowBits(g[y], x, row), 0));

/** The two beetle cells at animation `step` (legs alternate with its parity). */
export const beetleCells = (step: number, color: string): Cell[] => {
  const g = BEETLE[Math.abs(step) % 2]!;
  return [{ ch: braille(g, 0), fg: color }, { ch: braille(g, 2), fg: color }];
};
