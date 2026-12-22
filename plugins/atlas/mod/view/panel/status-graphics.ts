// status-graphics.ts: the graphics of the status tab, each built from an existing primitive and coloured through design/category.ts:
// the TEAM sprite chip (sprites/api), the plan's segmented bar (one cell per task, STATE_TOKEN), the ACTIVITY braille chart (design/chart) and the TIMELINE gantt (design/gantt). Pure: a run is drawn from the model alone.
import { areaChartRuns } from '../../design/chart';
import { categoryRun, type Category } from '../../design/category';
import { ganttRow } from '../../design/gantt';
import { cells, elapsedClock, roleHex, STATE_TOKEN, type Run, type UiState } from '../../design/atlas-ui';
import { MOTION_FRAME_MS, windowOf, type MotionCtx } from '../../motion/motion';
import type { Mood } from '../../orchestra-types';
import { roleOf } from '../../design/theme';
import { badge, spriteWidth } from '../../sprites/api';
import { dot, nameOf, r, type PanelLine, type PanelModel, type PanelTodo, type PanelWorker } from './panel-shared';
import { AGENT_ROWS, workersByTask } from './panel-rows-route';
import { clipUi, g, padR, roleRun, row, usable } from './tab-kit';

/** A section heading (a figure follows the title, `right` is flush right). R6 (round 5): every section header wears the one header tone, the health and gates tabs' own (tab-kit head):
 * the rainbow of category colours (PHASE violet, PLAN blue, TEAM cyan, ACTIVITY yellow, SESSION green) spent the state colours on labels. `_cat` is kept for the callers. */
export const catHead = (m: Pick<PanelModel, 'cols' | 'ui'>, title: string, _cat: Category, figure: readonly Run[] = [], right: readonly Run[] = []): PanelLine =>
  row(m, [r(title, 'muted', { bold: true }), ...figure], right);

/** The beat of a graphic whose row is mid-transition in the motion view (one of `keys` has an entry inside its window). Without a motion view (frame.ts leaves it out under ATLAS_REDUCED_MOTION) or once the transition ends the graphic rests, so the last frame is the resting render. */
const beat = (motion: MotionCtx | undefined, keys: readonly string[]): boolean =>
  motion !== undefined && keys.some((k) => { const e = motion.entry(k); return e !== undefined && motion.now - e.changed < windowOf(e); }) && Math.floor(motion.now / MOTION_FRAME_MS) % 2 === 1;

// ---- TEAM sprite --------------------------------------------------------------------------------------------------
const MOOD: Record<UiState, Mood> = { queued: 'idle', running: 'working', waiting: 'blocked', blocked: 'blocked', done: 'done', failed: 'failed' };
/** The smallest sprite size's width in cells (a persona-coloured chip with its mood dot). */
export const SPRITE_W = spriteWidth('s');
/** The worker's own role, else the role its name implies. */
const roleOfWorker = (wk: PanelWorker) => (wk.role && wk.role !== 'unknown' ? wk.role : roleOf(undefined, wk.name));
/** The agent's half-block sprite at the smallest size, mood from its state; the chip carries no name (the row prints it). */
export function teamSprite(m: PanelModel, wk: PanelWorker): Run[] {
  const role = roleOfWorker(wk);
  const [chip, mood] = badge(role, MOOD[wk.state], 0, '');
  // the library's own persona hexes are off the Atlas palette: the chip wears the role colour and the dot the state colour, so one agent reads the same on every surface
  const hex = roleHex(role, m.ui.color, m.ui.theme);
  return [
    { t: chip!.text, tone: 'text', ...(hex ? { bgHex: hex } : { bg: 'accent' as const }) },
    { t: m.ui.ascii ? mood!.text.replace('\u25CF', '*') : mood!.text, tone: STATE_TOKEN[wk.state], bold: true },
  ];
}

// ---- PLAN bar -----------------------------------------------------------------------------------------------------
/** The state a bucket of tasks shows: the busiest one wins (running, then failed, blocked, waiting, queued, done). */
const BUSIEST: readonly UiState[] = ['running', 'failed', 'blocked', 'waiting', 'queued', 'done'];
/** One segment per task, coloured by its state; past `max` tasks a segment stands for several and shows the busiest of them. Running turns on the beat. */
export function planSegments(m: Pick<PanelModel, 'ui' | 'motion'>, todos: readonly Pick<PanelTodo, 'id' | 'state'>[], max = 14): Run[] {
  if (!todos.length) return [];
  const n = Math.min(max, todos.length);
  const segs: UiState[] = Array.from({ length: n }, (_, i) => {
    const part = todos.slice(Math.floor((i * todos.length) / n), Math.floor(((i + 1) * todos.length) / n));
    return BUSIEST.find((s) => part.some((t) => t.state === s)) ?? 'queued';
  });
  const on = beat(m.motion, todos.filter((t) => t.state === 'running').map((t) => `task:${t.id}`));
  return segs.map((s) => segmentRun(m.ui, s, on));
}
/** The fill reads `n of m` as before; the colour says the state. */
const isFilled = (s: UiState, on: boolean): boolean => s === 'done' || (s === 'running' && !on);
const segmentRun = (ui: PanelModel['ui'], s: UiState, on: boolean): Run =>
  r(isFilled(s, on) ? g(ui, '▰', '#') : g(ui, '▱', '-'), STATE_TOKEN[s], s === 'running' ? { bold: true } : {});

// ---- ACTIVITY chart -----------------------------------------------------------------------------------------------
/** The ring keeps the last minute of calls (data/orchestration.ts CALL_WINDOW_MS). */
const WINDOW_MS = 60_000;
/** Calls per slot over the last minute ending at `nowMs`, oldest first. */
export function callSeries(calls: readonly number[], slots: number, nowMs: number): number[] {
  const out = new Array<number>(Math.max(0, slots)).fill(0);
  if (!out.length) return out;
  for (const t of calls) {
    const age = Math.max(0, nowMs - t);
    if (age < WINDOW_MS) out[out.length - 1 - Math.floor((age / WINDOW_MS) * out.length)]! += 1;
  }
  return out;
}
const CHART_W = 30;
/** ACTIVITY: a 3-row braille chart of the tool calls of the last minute (every agent's ring); without samples the mod's `—`, never a figure. */
export function activityRows(m: PanelModel): PanelLine[] {
  if (!m.workers.length && !m.lead) return [];
  const calls = [...callsOf(m.lead), ...m.workers.flatMap(callsOf)];
  return calls.length ? activityChart(m, calls) : [catHead(m, 'ACTIVITY', 'calls'), row(m, [r(`  ${g(m.ui, '—', '-')}`, 'muted')])];
}
const callsOf = (w: { calls?: readonly number[] } | undefined): readonly number[] => w?.calls ?? [];
/** The motion keys of every agent whose calls feed the chart. */
const pulseKeys = (m: PanelModel): string[] => [...(m.lead ? [`worker:${m.lead.name}`] : []), ...m.workers.map((x) => `worker:${x.name}`)];
const activityChart = (m: PanelModel, calls: readonly number[]): PanelLine[] => {
  const now = m.now ?? Math.max(...calls);
  const W = Math.min(CHART_W, usable(m));
  const series = callSeries(calls, W * 2, now);
  const total = series.reduce((a, b) => a + b, 0);
  const peak = Math.max(0, ...series);
  // R7 (round 5): the chart as tall as its data (four dot rows a braille row): one row for a peak of 4 or less, never three rows with two blank (main-150/work-06.txt panel rows 16-18); the window is labelled under it
  const chartRows = peak <= 4 ? 1 : peak <= 8 ? 2 : 3;
  const { rows } = areaChartRuns(series, { width: W, rows: chartRows }, m.ui);
  const pulse = beat(m.motion, pulseKeys(m));
  const word = `${total} call${total === 1 ? '' : 's'}`;
  return [
    catHead(m, 'ACTIVITY', 'calls', [r(usable(m) >= 40 ? `  ${word} ${dot(m.ui)} last 60s` : `  ${word}`, 'sub')]),
    ...rows.map((runs) => row(m, pulse ? boldNewest(runs) : runs)),
    row(m, [r('-60s', 'dim'), r(' '.repeat(Math.max(1, W - 7))), r('now', 'dim')]),
  ];
};
/** A cell that is blank or dim has no beat to show. */
const isRestingCell = (cell: Run): boolean => cell.tone === 'dim' || !cell.t.trim();
/** The newest column (the last cell) in bold: the chart's beat. */
function boldNewest(runs: readonly Run[]): Run[] {
  const last = runs.at(-1);
  if (!last || isRestingCell(last)) return [...runs];
  const chars = [...last.t];
  return [...runs.slice(0, -1), ...(chars.length > 1 ? [{ ...last, t: chars.slice(0, -1).join('') }] : []), { ...last, t: chars.at(-1)!, bold: true }];
}

// ---- TIMELINE gantt -----------------------------------------------------------------------------------------------
const lastMs = (x: PanelWorker): number => x.endMs ?? x.startMs!;
/** The shared axis: the earliest start (run or agent) to now (the latest agent edge when the model has no clock). */
const timeSpan = (m: PanelModel, all: readonly PanelWorker[]): { t0: number; now: number } => ({
  t0: Math.min(m.run?.startMs ?? Infinity, ...all.map((x) => x.startMs!)),
  now: m.now ?? Math.max(...all.map(lastMs)),
});
/** A live agent's bar runs to now; a finished one ends at its end time, else start + secs, else now. */
const endOf = (wk: PanelWorker, live: boolean): number | null => (live ? null : wk.endMs ?? (wk.secs !== undefined ? wk.startMs! + wk.secs * 1000 : null));
/** The bar's non-blank runs in bold: the live agent's beat. */
const lightBar = (bar: readonly Run[], lit: boolean): Run[] => bar.map((x) => (lit && x.tone !== 'dim' ? { ...x, bold: true } : x));
const timelineBar = (m: PanelModel, wk: PanelWorker, ax: { nw: number; gw: number; t0: number; now: number }): PanelLine => {
  const live = wk.state === 'running' || wk.state === 'waiting';
  const bar = ganttRow({ startMs: wk.startMs!, endMs: endOf(wk, live), state: wk.state }, { width: ax.gw, t0: ax.t0, nowMs: ax.now, ascii: m.ui.ascii });
  const lit = lightBar(bar, live && beat(m.motion, [`worker:${wk.name}`]));
  const label = clipUi(m.ui, nameOf(wk), ax.nw - 1);
  return row(m, [{ ...roleRun(padR(label, ax.nw), roleOfWorker(wk), m.ui) }, ...lit]);
};
/** TIMELINE: one gantt bar per agent on a shared axis, the run's start to now; at most AGENT_ROWS agents, then `+N more`. Agents with no start time are not drawn. */
export function timelineRows(m: PanelModel): PanelLine[] {
  const all = workersByTask(m).filter((x) => x.startMs !== undefined);
  const U = usable(m);
  if (!all.length || U < 20) return [];
  const { t0, now } = timeSpan(m, all);
  const shown = all.slice(0, AGENT_ROWS);
  const nw = Math.min(14, Math.max(6, ...shown.map((x) => cells(nameOf(x))))) + 1;
  const bars = shown.map((wk) => timelineBar(m, wk, { nw, gw: U - nw, t0, now }));
  const more = all.length - shown.length;
  const axis = row(m, [r(padR('', nw)), r('0:00', 'dim')], [r(elapsedClock(Math.max(0, Math.floor((now - t0) / 1000))), 'sub')]);
  return [catHead(m, 'TIMELINE', 'time'), ...bars, axis, ...(more > 0 ? [row(m, [r(`+${more} more`, 'dim')], [], undefined, 2)] : [])];
}
