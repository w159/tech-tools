// clickable.ts: the one look of a clickable control (wave 42). Accent text, a leading chevron (`▸` closed, `▾` open) and a hover style: plain text never wears the
// accent + chevron pair, so a person can tell what answers a click. The band's and the panel's painters read a run's `press` key and draw it as a Button with `hoverStyle`.
import { PALETTES, type Run, type Ui, hexIn, inkFor, xtermHex } from '../design/atlas-ui';

/** The chevron of a control: `▸` closed, `▾` open (ASCII `>` and `v`). */
export const chevron = (open: boolean, ui: Pick<Ui, 'ascii'>): string => (ui.ascii ? (open ? 'v' : '>') : open ? '▾' : '▸');

/** A control's label as one run: the chevron, a space, the label, in the accent and bold, keyed `key` for the painter. */
export const clickRun = (label: string, open: boolean, ui: Pick<Ui, 'ascii'>, key: string, extra: Partial<Run> = {}): Run =>
  ({ t: `${chevron(open, ui)} ${label}`, tone: 'accent', bold: true, press: key, hover: true, ...extra });

/** The host `hover` style of a control's Text: an accent-tinted fill (a violet one step off the raised tile and off the accent fill) and an underline under the pointer
 * (the hover scope is the control's own key, so the whole label lights together). */
export function hoverStyle(ui: Pick<Ui, 'color'> & { theme?: Ui['theme'] }, key: string): { backgroundColor?: string; underline: true; scope: string } {
  return { ...(ui.color === 'none' ? {} : { backgroundColor: xtermHex(ui.theme === 'latte' ? 189 : 60) }), underline: true, scope: key.slice(0, 64) };
}

/** The lit chip (the active tab): the accent fill with the dark ink, bold; the one look every surface gives the selected chip. With no colour it is inverse. */
export function activeChipStyle(ui: Pick<Ui, 'color' | 'theme'>): { backgroundColor?: string; color?: string; inverse?: true; underline?: true; bold: true } {
  if (ui.color === 'none') return { inverse: true, bold: true };
  // H4 (round 9): the violet fill is the ATLAS pill's alone. J3 (round 10): the active chip is the most salient of the row: a tile one step brighter than every other chip's, its words
  // the brightest text (white on the dark theme), bold and underlined, where the idle chips are the accent words, not bold, on the plain tile
  return { backgroundColor: xtermHex(ui.theme === 'latte' ? 250 : 240), color: ui.theme === 'latte' ? hexIn(PALETTES.latte.text, ui) : xtermHex(231), underline: true, bold: true };
}

/** The fill under an idle tab chip (Y2c: 239 on the 234 panel, five 256-colour steps up, the same tile as the band's and the frames' chips): a raised tile off the panel, so a chip reads as a button and not as coloured text (the lit chip is filled with the accent, inverse). With no colour the chip is underlined instead. */
export function chipStyle(ui: Pick<Ui, 'color' | 'theme'>): { backgroundColor?: string; underline?: true } {
  if (ui.color === 'none') return { underline: true };
  return { backgroundColor: xtermHex(ui.theme === 'latte' ? 253 : 239) };
}

/** The raised tile a chip sits on (chipStyle's fill). No colour: none (the chip's padding and its glyph still read as a button). */
export const tileOf = (ui: Pick<Ui, 'color' | 'theme'>): string | undefined => chipStyle(ui).backgroundColor;

/** A clickable as one run (round 2, D8): one cell of padding each side, the glyph inside, the accent on a raised tile, a hover key. */
export const chipRun = (glyphed: string, ui: Pick<Ui, 'color' | 'theme'>, key: string, extra: Partial<Run> = {}): Run => {
  const tile = tileOf(ui);
  return { t: ` ${glyphed} `, tone: 'accent', bold: true, press: key, hover: true, ...(tile ? { bgHex: tile } : {}), ...extra };
};
