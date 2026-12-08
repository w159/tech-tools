// panel-rows-route.ts: panel-layout split (audit 4.3, stage S14): the shared row helpers the team, gates and status tabs draw with (the old route/status body renderers were uncalled and are gone, audit A-030).
import { elapsedClock, cells, GRID_LEAD, motionState } from '../../design/atlas-ui';
import type { Health } from '../../data/idle-health';
import type { MotionItem } from '../../motion/motion';
import { clipE } from '../board/board-model';
import { clipWords, lastText } from '../../data/lasttext';
import { sectionRibbon, sortAgents } from '../hud/hud-surface';
import { type PanelModel, type PanelLine, r, line, groupOk, fitRuns, type PanelWorker } from './panel-shared';
import { headerRows } from './panel-tabs';

export const AGENT_ROWS = 5; // agents named under the plan on the route tab; the rest fold into `+N more`
export const SPILL_BELOW = 50; // panes narrower than this (the 110-column pane is 37) draw a title that cannot sit beside its state whole, state under it
/** What the Motion observes of the panel: each plan task, worker, gate group and gate line (key and state word), the rows `bodyLines` can move. */
export function panelMotionItems(m: Pick<PanelModel, 'todos' | 'workers' | 'lead' | 'mates' | 'gates'>): MotionItem[] {
  return [
    ...m.todos.map((t): MotionItem => ({ key: `task:${t.id}`, state: motionState(t.state, t.word) })),
    ...[...m.workers, ...(m.mates ?? [])].map((w): MotionItem => ({ key: `worker:${w.name}`, state: w.state })),
    ...m.gates.flatMap((g): MotionItem[] => [{ key: `group:${g.id}`, state: groupOk(g) ? 'done' : 'failed' }, ...g.lines.map((l): MotionItem => ({ key: `gate:${l.id}`, state: l.ok ? 'done' : 'failed' }))]),
  ];
}
/** Rows a tab may use below its header; a plan longer than that folds into `+N more`. */
const bodyRows = (m: PanelModel, used: number): number => Math.max(3, m.rows - headerRows(m).length - used - 2);
/** Panes of this many rows or more have room beyond the tabs' own rows: each tab fills it with detail the snapshot already holds. */
const TALL = 30;
export const tall = (m: PanelModel): boolean => m.rows >= TALL;
/** Rows left in a pane after the header and `used` body rows (one row stays free at the foot). */
export const spareRows = (m: PanelModel, used: number): number => m.rows - headerRows(m).length - used - 1;
/** A worker's last step as every `last` text shows it: no list marker, backtick or absolute path (`lastText`), ended on a whole word within `room` cells; empty when no word fits. */
export const lastFit = (w: PanelWorker, room: number): string => clipWords(lastText(w.detail), Math.max(0, room));
/** A stage's short name for a narrow pane: `research` -> `rsch`, `theory` -> `thy`, `implement` -> `impl`, `verify` -> `ver`; a name of four letters or fewer stays. */
const SHORT_STAGE: Record<string, string> = { research: 'rsch', theory: 'thy', implement: 'impl', verify: 'ver', review: 'rev', design: 'dsgn', document: 'docs', deliver: 'ship' };
export const stageShort = (p: string): string => SHORT_STAGE[p] ?? (cells(p) <= 4 ? p : p.slice(0, 4));
const HEAD_AT = 2;
export const dimLine = (m: PanelModel, text: string): PanelLine => line(fitRuns([r(' '.repeat(GRID_LEAD)), r(text, 'dim')], m.cols));
/** A section header: the flat ribbon (`── ACTIVITY ───── 6 in 5m ──`) inside the pane's one-cell gutter. */
export const secHead = (title: string, figure: string, m: Pick<PanelModel, 'cols' | 'ui'>): PanelLine => line([r(' '), ...sectionRibbon(title, figure, Math.max(4, m.cols - 2), m.ui)]);
/** The footer of the status view and of the other Claude pane tabs, pinned to the pane's last row: `atlas 17.24.0 · master`, the session cost flush right when the host measured one. Real figures only; empty when the mod has none of them. */
function healthFooter(h: Health): string {
  return [h.version ? `atlas ${h.version}` : '', h.branch ?? ''].filter(Boolean).join(' · ');
}
export const footerLine = (m: PanelModel, h?: Health): PanelLine | null => {
  const t = h ? healthFooter(h) : '';
  if (!t) return null;
  const cost = h?.pulse?.cost ? `cost $${h.pulse.cost.usd.toFixed(2)}` : '';
  const gap = m.cols - 1 - HEAD_AT - cells(t) - cells(cost);
  return line(fitRuns([r(' '.repeat(HEAD_AT)), r(t, 'dim'), ...(cost && gap >= 2 ? [r(' '.repeat(gap)), r(cost, 'dim')] : [])], m.cols));
};
export const shortAge = (secs: number): string => elapsedClock(secs);
// A queued agent has not started: it has no elapsed time to show.
export const ageOf = (w: PanelWorker): string => (w.secs !== undefined && w.state !== 'queued' ? shortAge(w.secs) : '');
/** The run from its first start to its last end (or now, while it works): the one axis every team sparkline shares. */
export function runWindow(m: PanelModel, ws: readonly PanelWorker[]): { win?: { from: number; to: number } } {
  const starts = ws.map((w) => w.startMs).filter((x): x is number => typeof x === 'number');
  const ends = ws.map((w) => w.endMs).filter((x): x is number => typeof x === 'number');
  if (!starts.length) return {};
  const from = m.run?.startMs !== undefined ? Math.min(m.run.startMs, ...starts) : Math.min(...starts);
  // Wave 36 (critique 35: the axis ended at 0:34 under a band at 0:31): where the band says its run clock, the window is exactly that long.
  const band = m.run?.secs !== undefined && m.run.kind !== 'idle' ? from + m.run.secs * 1000 : 0;
  return { win: { from, to: Math.max(from + 1000, band, ...(band ? [] : [m.now !== undefined && m.run?.kind === 'working' ? m.now : 0, ...ends])) } };
}
/** The workers in the HUD's order (hud-surface sortAgents): by the earliest plan row (T1 before T2) each owns, whatever its state, those that own none after, then as
 * given (start order). The plan row number is its place in `m.todos` (the board's order); a worker whose row names no owner falls back to its own `T3` tag. */
export function workersByTask(m: Pick<PanelModel, 'todos' | 'workers'>): PanelWorker[] {
  // Wave 38: the SUBAGENTS table lists agents in dispatch order (AgentRow.seq); where every worker carries it, so does every list of the panel (one that has none yet, a queued dispatch, follows the others).
  if (m.workers.some((w) => w.seq !== undefined)) return m.workers.map((w, i) => ({ w, i })).sort((a, b) => (a.w.seq ?? Infinity) - (b.w.seq ?? Infinity) || a.i - b.i).map((x) => x.w);
  const tag = (w: PanelWorker): number[] => { const n = /^T(\d+)$/i.exec(w.task ?? '')?.[1]; return n ? [Number(n)] : []; };
  return sortAgents(m.workers.map((w) => { const owned = m.todos.flatMap((t, i) => (t.owner === w.name ? [i + 1] : [])); return { w, tasks: owned.length ? owned : tag(w) }; })).map((x) => x.w);
}
const WRAP_LINES = 2;
/** Greedy word wrap into at most `max` lines; the last line is clipped with `...` only when text is left over. */
export function wrap(text: string, width: number, max = WRAP_LINES): string[] {
  const out: string[] = [];
  let cur = '';
  for (const word of text.split(' ').filter(Boolean)) {
    const next = cur ? `${cur} ${word}` : word;
    if (cells(next) <= width) { cur = next; continue; }
    if (cur) out.push(cur);
    cur = word;
  }
  if (cur) out.push(cur);
  if (out.length <= max) return out.map((l) => clipE(l, width));
  const kept = out.slice(0, max);
  kept[max - 1] = clipE(`${kept[max - 1]} ${out.slice(max).join(' ')}`, width);
  return kept;
}
export const GATE_WORD_W = 7;
