// The loop of a session (scripts/atlas_rounds.py runs it and writes the file) as the panels show it: what proves the task
// done, which round, what the last check said, when the next one comes, and the way to pause or stop it. Pure.
import { bold, cells, chip, clip, ends, gap, type Line, run, type Run, spinner, type Tone, type Ui, wrap } from './line';
import type { Round } from './loop-driver';
import { M } from './marks';
import { ago, clock, sentence } from './words';

export type LoopStatus = 'running' | 'waiting' | 'paused' | 'met' | 'capped' | 'stuck' | 'stopped';
export interface LoopRound { n: number; start: number; end?: number; said?: string; exit?: number | null; same?: boolean; cut?: boolean }
export interface Loop {
  task: string;
  status: LoopStatus;
  /** Why it is not running: the script's own words. */
  why?: string;
  until?: string;
  round: number;
  max: number;
  /** The check runs now. */
  checking: boolean;
  /** When the next round comes, of a timed loop. */
  next?: number;
  last?: { exit: number | null; said: string };
  rounds: LoopRound[];
  started?: number;
  ended?: number;
}

const ms = (secs: unknown): number | undefined => (typeof secs === 'number' ? secs * 1000 : undefined);
const STATES: readonly string[] = ['running', 'waiting', 'paused', 'met', 'capped', 'stuck', 'stopped'];
/** The state file; undefined where there is none or it is not one. */
export function loopOf(text: string): Loop | undefined {
  let d: any;
  try {
    d = JSON.parse(text);
  } catch {
    return undefined;
  }
  if (!d || typeof d.task !== 'string' || !STATES.includes(d.status)) return undefined;
  const rounds: LoopRound[] = (Array.isArray(d.rounds) ? d.rounds : []).map((r: any) => ({ n: Number(r.n) || 0, start: ms(r.start) ?? 0, ...(ms(r.end) ? { end: ms(r.end)! } : {}), ...(r.said ? { said: String(r.said) } : {}), exit: r.exit ?? null, same: r.same === true, cut: r.cut === true }));
  return {
    task: d.task, status: d.status, round: Number(d.round) || 0, max: Number(d.max) || 0, checking: !!d.checking, rounds,
    ...(d.why ? { why: String(d.why) } : {}), ...(d.until ? { until: String(d.until) } : {}), ...(ms(d.next_at) ? { next: ms(d.next_at)! } : {}),
    ...(d.last ? { last: { exit: d.last.exit ?? null, said: String(d.last.said ?? '') } } : {}), ...(ms(d.started) ? { started: ms(d.started)! } : {}), ...(ms(d.ended) ? { ended: ms(d.ended)! } : {}),
  };
}

/** A round's brief as one row of the transcript. */
export function roundLine(r: Round, cols: number): Line {
  const head = r.n ? `Loop round ${r.n} of ${r.max}` : 'Loop';
  return [bold(`${M.next} `, 'accent'), bold(head, 'accent'), run(`  ${clip(r.n ? r.task : `working out what proves it done: ${r.task}`, Math.max(8, cols - head.length - 4))}`, 'sub')];
}

/** It goes on by itself. */
export const loopLive = (l?: Loop): boolean => l?.status === 'running' || l?.status === 'waiting';
/** It ended before anything proved the task done. */
export const loopShort = (l?: Loop): boolean => l?.status === 'stuck' || (l?.status === 'capped' && l.until !== undefined);
export const loopOpen = (l?: Loop): boolean => loopLive(l) || l?.status === 'paused';
/** Seconds until the next round of a timed loop. */
export const untilNext = (l: Loop | undefined, now: number): number | undefined => (l?.status === 'waiting' && l.next !== undefined && l.next > now ? Math.ceil((l.next - now) / 1000) : undefined);

const END: Record<string, { mark: string; tone: Tone; word: string }> = {
  paused: { mark: M.stop, tone: 'warn', word: 'Loop paused' }, met: { mark: M.done, tone: 'ok', word: 'Loop done' }, capped: { mark: M.warn, tone: 'warn', word: 'Loop ended' },
  stuck: { mark: M.warn, tone: 'warn', word: 'Loop stuck' }, stopped: { mark: M.stop, tone: 'faint', word: 'Loop stopped' },
};
export const loopChips = (l: Loop, ui: Ui): Line => {
  if (!loopOpen(l)) return [];
  if (!ui.mouse) return [run(`/atlas-loop ${l.status === 'paused' ? 'resume' : 'stop'}`, 'faint')];
  return [chip(l.status === 'paused' ? 'Resume' : 'Pause', l.status === 'paused' ? 'loop:resume' : 'loop:pause', ui), gap(1), chip('Stop loop', 'loop:stop', ui)];
};
const state = (l: Loop, now: number, ui: Ui): { mark: Run; head: Line } => {
  const over = END[l.status === 'capped' && !loopShort(l) ? 'met' : l.status]; // a timed loop that ran its course
  if (over) return { mark: bold(over.mark, over.tone), head: [bold(over.word, over.tone === 'faint' ? 'sub' : over.tone)] };
  const wait = untilNext(l, now);
  const n = wait === undefined ? Math.max(1, l.round) : l.round + 1;
  return { mark: bold(wait === undefined ? spinner(ui) : M.next, 'accent'), head: [bold('Loop', 'accent'), run(`  round ${n} of ${l.max}`, 'text'), ...(wait === undefined ? [] : [run(' in ', 'faint'), bold(clock(wait))])] };
};
const lastSaid = (l: Loop): Line => (l.last ? [run('last ', 'faint'), run(l.last.exit === 0 ? 'passes' : l.last.said, l.last.exit === 0 ? 'ok' : 'text')] : []);

/** The loop in one line of the card: its round, then as much of the check and its last answer as fits, then the chips. */
export function loopLine(l: Loop, now: number, cols: number, ui: Ui): Line {
  const s = state(l, now, ui);
  const chips = loopChips(l, ui);
  const lead: Line = [s.mark, gap(1), ...s.head];
  let room = cols - cells(lead) - (chips.length ? cells(chips) + 2 : 0) - 2;
  const tail: Line = [];
  const parts: Line[] = l.why ? [[run(sentence(l.why), 'sub')]] : [lastSaid(l), l.until ? [run('until ', 'faint'), run(l.until, 'sub')] : []];
  for (const part of parts.filter((p) => p.length)) {
    const w = cells(part);
    if (w <= room) tail.push(gap(2), ...part);
    else if (room >= 16) {
      const last = part.at(-1)!;
      tail.push(gap(2), ...part.slice(0, -1), { ...last, t: clip(last.t, room - (w - cells([last]))) });
    } else break;
    room -= w + 2;
  }
  return ends([...lead, ...tail], chips, cols);
}

/** The loop's part of the board's overview. */
export function loopSection(l: Loop, now: number, cols: number, ui: Ui): Line[] {
  const s = state(l, now, ui);
  const label = (name: string): Run => run(name.padEnd(11), 'faint');
  const long = (name: string, text: string, max: number): Line[] => wrap(text, cols - 11, max).map((t, i): Line => [i ? gap(11) : label(name), run(t, 'text')]);
  const out: Line[] = [ends([s.mark, gap(1), ...s.head], loopChips(l, ui), cols)];
  if (l.why) out.push(...long('Why', sentence(l.why), 2));
  out.push(...long('Task', sentence(l.task), 3));
  if (l.until) out.push(...long('Until', `${l.until}  passes`, 2));
  for (const r of l.rounds.slice(-5).reverse()) {
    const open = r.end === undefined;
    const good = r.exit === 0;
    out.push(ends([bold(open ? spinner(ui) : r.cut ? M.stop : good ? M.done : M.past, open ? 'accent' : r.cut ? 'warn' : good ? 'ok' : 'faint'), run(` Round ${r.n}  `, 'sub'), run(open ? 'running' : `${r.said ?? 'done'}${r.same ? ', nothing changed' : ''}`, 'text')], [run(open ? clock((now - r.start) / 1000) : ago(now - r.end!), 'faint')], cols));
  }
  return out;
}
