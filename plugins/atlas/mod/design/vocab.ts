// vocab.ts: one wording for a gate on every surface (band, panel, card), so the same check is never counted or coloured two ways.
// Round 2 (D4): gates report denials, never a pass ratio. The counts come from the gate groups' own lines (a line that is not ok is a denial: deny = total - pass);
// the hooks hand over no timestamp of a gate's last firing, so no row carries an age.
//
// API
//   gateCounts(check) -> { pass, total }   one check's lines: pass = ok lines, total = all lines; a pending gate (Stop alone decides) and a group with no lines have total 0 (never fired);
//                                           a check with no group data counts as one line; a failing check always holds at least one denial
//   gateLine(name, pass, total, ascii?) -> { glyph, text, count, tone, pass, total, deny, fired }
//       fired:     `● name 8 pass · 0 deny`   tone `ok` (green), `bad` (red) when any deny; ascii swaps `●` for `*`
//       not fired: `○ name not fired`         tone `sub` (grey); ascii `o`
//   gateDot(pass, deny, { off? }, ascii?) -> { glyph, tone }   the one dot rule: green `ok` only when pass > 0 and deny = 0; red `bad` when deny > 0; grey hollow `○` (`sub`) for not fired and for a check that is off
//   checkOff(label, note?)  true for a check whose own words say it is off (`Team mode: off`, `team mode off`)
//   gatesTotal(gates) -> { pass, total, deny, fired, notFired, text, tone }   the sum over the gates that fired; text `ok` or `N denied`; tone `ok`, `bad`, or `sub` when no gate fired
import type { Tone } from './atlas-ui';

export type GateLine = { glyph: string; text: string; /** `8 pass · 0 deny`, or `not fired`. */ count: string; tone: Tone; pass: number; total: number; deny: number; fired: boolean };
export type GateTotal = { pass: number; total: number; deny: number; fired: number; notFired: number; text: string; tone: Tone };

const count = (n: unknown): number => (typeof n === 'number' && Number.isFinite(n) && n > 0 ? Math.floor(n) : 0);

export function gateCounts(c: { ok: boolean; pending?: boolean; lines?: number; pass?: number }): { pass: number; total: number } {
  if (c.pending) return { pass: 0, total: 0 };
  if (c.lines === undefined) return c.ok ? { pass: 1, total: 1 } : { pass: 0, total: 1 };
  const total = count(c.lines);
  if (total === 0) return c.ok ? { pass: 0, total: 0 } : { pass: 0, total: 1 };
  const pass = Math.min(count(c.pass), total);
  return { pass: !c.ok && pass === total ? total - 1 : pass, total };
}

export function gateLine(name: string, pass: number, total: number, ascii = false): GateLine {
  const t = count(total);
  const p = Math.min(count(pass), t);
  const deny = t - p;
  const fired = t > 0;
  const glyph = fired ? (ascii ? '*' : '●') : ascii ? 'o' : '○';
  const words = fired ? `${p} pass ${ascii ? '-' : '·'} ${deny} deny` : 'not fired';
  return { glyph, text: `${glyph} ${name} ${words}`, count: words, tone: !fired ? 'sub' : deny > 0 ? 'bad' : 'ok', pass: p, total: t, deny, fired };
}

export function gateDot(pass: number, deny: number, o: { off?: boolean } = {}, ascii = false): { glyph: string; tone: Tone } {
  const p = count(pass);
  const d = count(deny);
  if (d > 0) return { glyph: ascii ? '*' : '●', tone: 'bad' };
  if (o.off || p === 0) return { glyph: ascii ? 'o' : '○', tone: 'sub' };
  return { glyph: ascii ? '*' : '●', tone: 'ok' };
}

export const checkOff = (label: string, note?: string): boolean => /^\s*team mode\b/i.test(label) ? /\boff\b/i.test(`${label} ${note ?? ''}`) : /\b(off|disabled)\s*$/i.test(label) || /^\s*off\b/i.test(note ?? '');

export function gatesTotal(gates: readonly { pass: number; total: number }[]): GateTotal {
  const lines = gates.map((g) => gateLine('', g.pass, g.total));
  const pass = lines.reduce((n, g) => n + g.pass, 0);
  const total = lines.reduce((n, g) => n + g.total, 0);
  const deny = total - pass;
  const fired = lines.filter((g) => g.fired).length;
  return { pass, total, deny, fired, notFired: lines.length - fired, text: deny > 0 ? `${deny} denied` : 'ok', tone: deny > 0 ? 'bad' : fired > 0 ? 'ok' : 'sub' };
}

type DenyLine = { id: string; ok: boolean; detail?: string; label?: string; pending?: boolean };
/** Denied calls over failing gate lines: a line's own detail says `2 calls denied` (the leading count); a failing line that does not say counts one. Lines whose id is `skip` (the Stop verdict) are not counted.
 * A pending line is not a denial (fix1728): one marked `pending` (runstate.withPending), and, for raw groups (register.ts reads them before withPending), a failing `completion` line while no
 * Stop has been refused: Stop alone decides those, so until it refuses they are conditions not reached yet. The same rule as withPending, kept here so vocab imports no runstate. */
export function deniedCalls(groups: readonly { id?: string; lines: readonly DenyLine[] }[], skip = 'stop-verdict'): number {
  return deniedLines(groups, skip).reduce((n, l) => n + deniedIn(l), 0);
}

/** The gate lines that count as denials (R1, round 5: the one set the band pill, the tab badge, the gates header and its DENIED cards all read). A group whose source could not be
 * read (an `error` with no lines) holds no denial: it is unavailable, not a refused call. */
export function deniedLines<L extends DenyLine>(groups: readonly { id?: string; lines: readonly L[] }[], skip = 'stop-verdict'): L[] {
  const refused = groups.some((g) => g.lines.some((l) => l.id === skip && /blocked$/.test(l.label ?? '')));
  const counted = refused ? groups : groups.filter((g) => g.id !== 'completion');
  return counted.flatMap((g) => g.lines.filter((l) => !l.ok && !l.pending && l.id !== skip));
}
/** The same lines as `group:line` keys, for a view that lists them from its own copy of the groups. */
export const deniedKeys = (groups: readonly { id?: string; lines: readonly DenyLine[] }[], skip = 'stop-verdict'): Set<string> => {
  const set = new Set(deniedLines(groups, skip));
  return new Set(groups.flatMap((g) => g.lines.filter((l) => set.has(l)).map((l) => `${g.id}:${l.id}`)));
};

/** The leading count a line detail states (`2 calls denied`), else one. */
function deniedIn(l: DenyLine): number {
  return Number(/(\d+)\s+(?:calls?\s+)?denied/i.exec(l.detail ?? '')?.[1]) || 1;
}
