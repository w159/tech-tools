// The lead's status header (`**ATLAS** | 🔧 implement 2/5 | building the parser`) as the transcripts of Pi and Claude Code
// draw it: `▌ ATLAS 🔧 implement 2/5 | building the parser`, painted in the phase's own tone. Display only: the stored
// message, the model and the Stop gate keep the contract's line. Pure.
import { firstHeaderLine, HEADER_FIRST_LINE_PATTERN, PHASE_TABLE } from '../contract-pattern';
import type { Hex, Line } from './line';
import { M, toAscii } from './marks';

export interface Header { phase: (typeof PHASE_TABLE)[number]; count: string; state: string; /** The reply under the header line. */ rest: string }

/** A hue for every phase, on dark and on light: eight phases must stay apart, which the panels' few tones can not do. */
const HUES: Record<'dark' | 'light', Record<string, Hex>> = {
  dark: { cyan: '#5fafd7', accent: '#af87ff', warn: '#d7af5f', sub: '#8a8a8a', blue: '#5f87d7', text: '#d0d0d0', ok: '#87d787', bad: '#ff5f5f' },
  light: { cyan: '#0a7ea4', accent: '#8534ee', warn: '#a86400', sub: '#5c5f77', blue: '#4a5fd6', text: '#4c4f69', ok: '#2f8f2f', bad: '#d20f39' },
};
const PATTERN = new RegExp(HEADER_FIRST_LINE_PATTERN);
const IDS = PHASE_TABLE.map((p) => p.id).join('|');
/** What `shownHeader` writes for a reply that still streams in; the finished message can come back in this form. */
const SHOWN = new RegExp(`^ATLAS (?:[^\\s|]+ )?(${IDS})(?: (\\d+/\\d+))?(?: \\| (.*))?$`);

export function headerOf(text: string): Header | undefined {
  const { line, rest } = firstHeaderLine(text);
  const phaseOf = (id: string | undefined) => PHASE_TABLE.find((p) => p.id === id);
  const shown = SHOWN.exec(line);
  if (shown) return { phase: phaseOf(shown[1])!, count: shown[2] ?? '', state: (shown[3] ?? '').trim(), rest };
  if (!PATTERN.test(line)) return undefined;
  const [, middle = '', ...state] = line.split('|');
  const phase = phaseOf(new RegExp(`\\b(${IDS})\\b`).exec(middle)?.[1]);
  return phase && { phase, count: /(\d+)\s*\/\s*(\d+)/.exec(middle)?.slice(1, 3).join('/') ?? '', state: state.join('|').trim(), rest };
}

const words = (h: Header, ascii: boolean): [string, string] => [`ATLAS ${ascii ? '' : `${h.phase.glyph} `}${h.phase.label}${h.count ? ` ${h.count}` : ''}`, h.state ? ` | ${h.state}` : ''];
export function headerLine(h: Header, dark: boolean, ascii = false): Line {
  const hex = HUES[dark ? 'dark' : 'light'][h.phase.tone]!;
  const [head, state] = words(h, ascii);
  return [{ t: `${ascii ? toAscii(M.lead) : M.lead} ${head}`, hex, b: true }, ...(state ? [{ t: state, hex }] : [])];
}
/** A piece of a reply with its header line in plain words, for a host that prints the piece itself; undefined when it holds no header. */
export function shownHeader(piece: string, ascii = false): string | undefined {
  const h = headerOf(piece);
  if (!h || !PATTERN.test(firstHeaderLine(piece).line)) return undefined;
  const lead = /^(?:[ \t\v\f\r]*\n)*/.exec(piece)![0];
  return `${lead}${words(h, ascii).join('')}${piece.slice(lead.length).includes('\n') ? `\n${h.rest}` : ''}`;
}
