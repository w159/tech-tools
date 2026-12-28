// Every mark the panels draw, each one cell wide, and its plain-ASCII twin for terminals without them (ATLAS_ASCII=1,
// TERM=linux, a locale that is not UTF-8). No other file of the panels spells a mark.

export const M = { brand: '◆', done: '✓', now: '●', next: '○', held: '◐', bad: '✗', warn: '▲', ask: '◇', stop: '■', past: '·', line: '─', bar: '━', ell: '…', lead: '▌' } as const;
export const SPIN = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'] as const;
export const COLUMNS = '▁▂▃▄▅▆▇█';

const ASCII: Record<string, string> = {
  [M.brand]: '*', [M.done]: '+', [M.now]: '*', [M.next]: 'o', [M.held]: '~', [M.bad]: 'x', [M.warn]: '!', [M.ask]: '?', [M.stop]: '#', [M.past]: '.', [M.line]: '-', [M.bar]: '=', [M.ell]: '~', [M.lead]: '|',
  ...Object.fromEntries(SPIN.map((s, i) => [s, '|/-\\'[i % 4]!])),
  ...Object.fromEntries([...COLUMNS].map((s, i) => [s, '_.-:=+*#'[i]!])),
};
export const toAscii = (text: string): string => text.replace(/[^\x00-\x7f]/g, (ch) => ASCII[ch] ?? ch);

type Env = Record<string, string | undefined>;
const on = (v: string | undefined): boolean => /^(1|true|yes|on)$/i.test(v ?? '');
/** What the person's environment allows a panel: colour, movement, marks. */
export function allowed(env: Env): { color: boolean; motion: boolean; ascii: boolean } {
  const color = !env.NO_COLOR && env.TERM !== 'dumb';
  const locale = env.LC_ALL || env.LC_CTYPE || env.LANG || 'utf-8';
  return { color, motion: color && !on(env.ATLAS_REDUCED_MOTION), ascii: env.ATLAS_ASCII ? on(env.ATLAS_ASCII) : env.TERM === 'linux' || (!/utf-?8/i.test(locale) && !/^(C|POSIX)$/.test(locale)) };
}
