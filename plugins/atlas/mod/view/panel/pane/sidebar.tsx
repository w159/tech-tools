// Native-element sidebar: the header (`◆ ATLAS`, project · branch, version), a tab strip (health, status, gates, channel) with the lit tab filled and ruled, and
// exactly one view under it. The rows come from the shared layout (mod/view/panel/panel-layout.ts); this file adds the tab Buttons (the four of STRIP_TABS
// in mod/view/panel/panel-layout.ts that the omp painter prints too). Each tab is a click chip (no key letters are drawn or bound); the strip folds into `more ›` only where the chips do not fit and never overflows into the neighbouring pane.
// Pure: every handler arrives as a closure, nothing here holds state or touches `$`.
import type { ClientElements, RenderElement } from 'claude-code';
import { markOf, runHex, spinClock, type Ui, type UiState } from '../../../design/atlas-ui'; import { lookUi } from '../../../design/look';
import { activeChipStyle, chipStyle, hoverStyle } from '../../../input/clickable';
import { bodyLines, boardEmptyRows, centred, chipText, frameTabOf, MORE_KEY, recentRows, ribbonRow, stripSegs, tabRule, type PanelModel, stripRows, type StripSeg } from '../panel-layout';
import { liveWorkers, withOwnerStates, workerStates } from '../../../data/live';
import { ownTodos } from '../../../data/todos';
import { boardFolded, boardFootLine, boardLines, boardOpenFolded, boardRowsOf, boardTimeline, ownerDown, titleOwner, type BoardLine } from '../../board/board-model';
import { gateTally } from '../../../data/runstate';
import { noteStopVerdict } from '../../transcript/superseded';
import { noteRunSecs } from '../../transcript/placed';
import { panelModelOf } from './sidebar-model';
import { lineEl, panelBg, runEl, viewRows } from './sidebar-paint';
import type { SidebarHandlers, SidebarModel, SidebarView } from './sidebar-types';

export type { GateGroup, GateLine, SidebarHandlers, SidebarModel, SidebarView } from './sidebar-types';

export { stripRows };

/** The tab strip as one row of Buttons, built from the same pieces the omp rows use (stripSegs): chips with their badges, the gaps, `more ›` / `‹ back`. */
function stripEls(els: ClientElements, m: SidebarModel, on: SidebarHandlers, ui: Ui, pm: PanelModel): RenderElement[] {
  const bg = panelBg(ui);
  const { segs } = stripSegs(pm);
  const open = m.ui.expanded === MORE_KEY;
  const accent = ui.color === 'none' ? undefined : runHex({ tone: 'accent' }, ui.theme, ui.color);
  const pressOf = (id: string) => () => {
    if (open) on.toggle(MORE_KEY); // a pick from the folded row closes it
    on.setView(id as SidebarView);
  };
  const piece = (s: StripSeg, i: number): RenderElement => {
    if (s.kind === 'lead' || s.kind === 'gap') return els.Text({ backgroundColor: bg, children: s.text });
    if (s.kind === 'more' || s.kind === 'back') {
      const key = s.kind === 'more' ? 'tab:more' : 'tab:back';
      const word = s.kind === 'more' ? (ui.ascii ? 'more >' : 'more ›') : (ui.ascii ? '< back' : '‹ back');
      const tile = chipStyle(ui); // G3 (round 8): `more ›` and `‹ back` are THE chip too (accent on the raised tile), never grey text on the panel
      const text = els.Text(s.lit ? { ...activeChipStyle(ui), hover: hoverStyle(ui, key), children: chipText(word) } : { color: accent, bold: true, backgroundColor: tile.backgroundColor ?? bg, ...(tile.underline ? { underline: true } : {}), hover: hoverStyle(ui, key), children: chipText(word) });
      return els.Button({ key, plain: true, children: [text], label: word, onPress: () => on.toggle(MORE_KEY) });
    }
    const tab = s.tab!;
    const key = `tab:${tab.id}`;
    // R5 (round 5): one control idiom: an idle tab is the band's raised chip (the accent on the raised tile, bold), the lit one the filled accent chip; it read as bare grey text
    const tile = chipStyle(ui);
    // J3 (round 10): the lit tab is the most salient (activeChipStyle: the brighter tile, white, bold, underlined); an idle tab is the accent words on the plain tile, not bold
    const text = els.Text(s.lit ? { ...activeChipStyle(ui), hover: hoverStyle(ui, key), children: s.text } : { color: accent, backgroundColor: tile.backgroundColor ?? bg, ...(tile.underline ? { underline: true } : {}), hover: hoverStyle(ui, key), children: s.text });
    // G2, G3 (round 8): the count is inside the chip (stripSegs puts it in the chip's text), in the chip's own ink: one chip, one press, no red badge beside it
    return els.Button({ key, plain: true, children: [text], label: tab.label, onPress: pressOf(tab.id) });
  };
  return [els.Box({ key: 'tabs', flexDirection: 'row', flexShrink: 0, backgroundColor: bg, children: segs.map(piece) })];
}

/** The `o` tab: the board (mod/view/board/todo-panel.tsx) drawn inside the Atlas pane, which is the pane the host shows (a second pane opens behind it). */
function boardItems(m: SidebarModel) {
  const s = m.snapshot;
  const workers = liveWorkers(s, s.now);
  const states = workerStates(s, workers);
  // Wave 36 (critique 35: T2 `● done` at 150 and `▲ blocked` at 110 over a failed worker): a plan row that names its worker only in its title (`T2 read ghost.py (ghost-explorer)`) while no dispatch row carries
  // that name (ownTodos matches dispatch owners only) gets the listed worker as its owner, so its state is the one itemState gives at every width.
  const rows = ownTodos(s.todos ?? [], s.sessionId).map((it) => {
    const r = it as { origin?: string; owner?: string | null; content?: unknown };
    const m2 = r.origin !== 'dispatch' && !r.owner && typeof r.content === 'string' ? titleOwner(r.content, states) : undefined;
    return m2 ? { ...it, owner: m2.name } : it;
  });
  return dispatchWorkerStates(withOwnerStates(rows, states), workers, states);
}

const DISPATCH_PAIR_MS = 5000; // a dispatch row is written within a moment of its worker's start

/** Wave 39 (critique 38: a dispatch row read queued beside a failed ghost): the host names a dispatch row's owner by its member id (`explorer-9e60`) and lists the worker by its agent name (`ghost-explorer`),
 * so the row's own owner never reads as that worker and the row stayed queued. A dispatch row whose owner is no listed worker takes the state of the worker whose start is nearest its creation time (one row to one worker,
 * within a few seconds), so its word follows its worker's: failed, done, or running. A row with no such worker is still queued. */
function dispatchWorkerStates<T extends { owner?: string; ownerState?: UiState }>(items: readonly T[], workers: readonly { name: string; startedAt: number }[], states: ReadonlyMap<string, UiState>): T[] {
  const born = (it: T): number => { const c = Number((it as { created_at?: unknown }).created_at); return Number.isFinite(c) && c > 0 ? c * 1000 : 0; };
  const isDispatch = (it: T): boolean => (it as { origin?: string }).origin === 'dispatch';
  const named = new Set(items.filter(isDispatch).map((it) => it.owner).filter((n): n is string => !!n && workers.some((w) => w.name === n)));
  const free = items.map((it, i) => ({ it, i })).filter((x) => isDispatch(x.it) && born(x.it) > 0 && (x.it.ownerState === undefined || x.it.ownerState === 'queued') && !(x.it.owner && named.has(x.it.owner)));
  const pairs = free.flatMap((x) => workers.filter((w) => !named.has(w.name)).map((w) => ({ i: x.i, w: w.name, d: Math.abs(born(x.it) - w.startedAt) }))).filter((p) => p.d <= DISPATCH_PAIR_MS).sort((a, b) => a.d - b.d);
  const out = items.slice();
  const usedRow = new Set<number>();
  const usedWorker = new Set<string>();
  for (const p of pairs) {
    const state = states.get(p.w);
    if (usedRow.has(p.i) || usedWorker.has(p.w) || !state || state === 'queued') continue;
    usedRow.add(p.i);
    usedWorker.add(p.w);
    out[p.i] = { ...out[p.i]!, ownerState: state };
  }
  return out;
}

/** State 40 (critique 39: the lead lane was green `●` while the band read blocked): the lead's lane follows the run state, 141 while the run works, 203 while it is blocked (`▲`) or its own row failed (`■`), 114 when it is done. */
export function leadBarState(run: string | undefined, lead: UiState): UiState {
  if (lead === 'failed') return 'failed';
  if (run === 'blocked') return 'blocked';
  return run === 'working' || (run === undefined && lead === 'running') ? 'running' : 'done';
}

/** The board view's ribbon words (kept for the board's own tests): `SIDEPANEL · board`; the redesigned header no longer prints them. */
export function boardViewRibbon(model: SidebarModel, cols: number, ui: Ui): { title: string; right: string } {
  return { title: `SIDEPANEL ${ui.ascii ? '|' : '·'} board`, right: '' };
}

/** The board's one footer row: the totals line (`● 2 done  ■ 1 failed · total 0:57`). R5 (round 5): no key hint beside it (it read `o closes the board`; the mods print no key hints, the band's board chip closes the board). */
function footerRow(totals: readonly BoardLine[], _cols: number, _ui: Ui): BoardLine | null {
  return totals[0] ?? null;
}

/** The board view's rows (design wave 24): a summary row, every item with its owner in one right column, and the record of how the run closed. Nothing on the board: one dim line. The band's board button opens it; it is no tab of the strip. */
function boardIn(els: ClientElements, m: SidebarModel, on: SidebarHandlers, cols: number, ui: Ui, pm: PanelModel): RenderElement {
  if (frameTabOf(pm) === 'board') return els.Box({ flexDirection: 'column', flexShrink: 0, backgroundColor: panelBg(ui), children: bodyLines(pm).map((l) => lineEl(els, l, m, on, ui)) }); // frame spec D1-D3 (mod/view/panel/tabs-frame.ts)
  const s = m.snapshot;
  const items = boardItems(m);
  const max = Math.max(1, m.rows - 4);
  const stop = gateTally(m.gates as never).stop;
  // Wave 35 (critique 34: `3 dispatches` over an empty list): the dispatch group lists the OPEN dispatch rows, and the summary counts the rows it lists. A finished one is folded away.
  const plan = boardRowsOf(items, Math.floor(s.now / 1000)).filter((x) => !x.dispatch || x.state !== 'done');
  // Wave 33 (critique 31: one kill stood four times in one pane): a failed worker is said by its plan row, once. The agents whose row says it are quiet in the totals, the chart and the recent posts.
  const failedOwners = new Set(plan.filter((x) => x.owner && (x.state === 'failed' || markOf(x.state, x.word) === 'doubt' || ownerDown(x))).map((x) => x.owner as string));
  const lines = items.length
    ? boardLines(plan, { cols, ui, pane: true, ribbon: false, title: false, tick: m.tick ?? 0, ...(s.now === undefined ? {} : { nowMs: spinClock(s.now, m.tick ?? 0) }), motion: m.motion, folded: boardFolded(items), openFolded: boardOpenFolded(items), stopRefused: !!stop?.blocked })
    : pm.run ? boardEmptyRows(pm, max) : centred(pm, 'nothing on the board yet');
  // Wave 30 (critique 28): under the rows the pane is a chart, not a blank half. Sections, richest first, as many as the height holds: the timeline (a solid bar per agent, its activity row, the axis), the totals line, then the
  // last posts of the channel; what is left over is spread as one blank row between sections, and a dim hint closes the pane, so no run of blank rows is longer than three.
  const blankRow = { runs: [{ t: ' ', tone: 'text' as const }] };
  const agents = pm.workers.map((w) => ({ name: w.name, state: w.state, secs: w.secs, startMs: w.startMs, endMs: w.endMs, calls: w.calls }));
  // Wave 36 (critique 35: ~25% of the live board blank above the footer): the lead is a row of the chart too, its bar the whole run (its own start to its end, its calls under it); the totals count the workers alone.
  const leadRow = pm.lead && pm.lead.startMs !== undefined && agents.length > 0 ? [{ name: 'lead', state: leadBarState(pm.run?.kind, pm.lead.state), secs: pm.lead.secs, startMs: pm.lead.startMs, endMs: pm.lead.endMs, calls: pm.lead.calls, total: pm.run?.secs !== undefined }] : [];
  const clock = s.now === undefined ? {} : { nowMs: spinClock(s.now, m.tick ?? 0) };
  const topts = { cols, ui, tick: m.tick ?? 0, motion: m.motion, ...clock };
  const quiet = { quiet: failedOwners, hideFailed: failedOwners.size > 0 };
  const room = max - lines.length;
  const levels = [{ spark: true, spacers: true }, { spark: true, spacers: false }, { spark: false, spacers: true }, { spark: false, spacers: false }];
  let chart: BoardLine[] = [];
  let totals: BoardLine[] = [];
  if (items.length && room >= 5) {
    const foot1 = boardFootLine(agents, { ...topts, ...(pm.run?.secs !== undefined ? { runSecs: pm.run.secs } : {}) }); // failed workers count too (critique 34)
    totals = foot1 ? [foot1] : [];
    // Wave 37 (critique 36: beta-explorer's bar missing at 110 while the footer counted its calls): the richest layout that draws EVERY agent wins; only when even the densest cannot, the chart is cut to the rows it has.
    const runSecs = pm.run?.secs !== undefined ? { runSecs: pm.run.secs } : {};
    for (const lv of levels) {
      const t = boardTimeline([...leadRow, ...agents], { ...topts, ...lv, ...runSecs, quiet: quiet.quiet, all: true }, room - 2 - totals.length);
      if (t.length && 1 + t.length + 1 + totals.length <= room) { chart = t; break; }
    }
    if (!chart.length) {
      const t = boardTimeline([...leadRow, ...agents], { ...topts, ...levels[levels.length - 1]!, ...runSecs, quiet: quiet.quiet }, room - 2 - totals.length);
      if (t.length) chart = t;
    }
  }
  // Wave 32 (critique 30: ~25% of the pane empty under the total, `o closes the board` alone on a row): the total and the close hint are ONE footer row, the pane's last; the sections above it spread over the rows between.
  const foot = totals.length || (items.length && lines.length + 2 <= max) ? footerRow(totals, cols, ui) : null; // no room for a total: the hint alone, and only where two rows are spare
  const bodyMax = Math.max(1, max - 1);
  const sections = [lines, chart].filter((x) => x.length);
  const used = sections.reduce((n, x) => n + x.length, 0) + Math.max(0, sections.length - 1);
  // Wave 38 (critique 37: ~30% of the live board blank under the footer, the channel having posted nothing): the recent list is the run's events too, each worker's start and finish with the posts, so the pane has content from the first dispatch.
  const posted = new Set(pm.notes.filter((n) => n.kind === 'done' || n.kind === 'handoff').map((n) => n.from));
  const events = [...(pm.starts ?? []), ...(pm.finishes ?? []).filter((f) => !posted.has(f.from)), ...pm.notes];
  const recent = items.length && sections.length > 1 ? recentRows({ ...pm, notes: events.filter((n) => !/^(T\d+|row) failed\b/.test(n.text) && !(n.kind === 'failed' && failedOwners.has(n.from))) }, bodyMax - used - 1) : []; // a failure the plan row says is not said again (critique 29: three times in one pane; critique 31: four)
  const withRecent = recent.length ? [...sections, recent.slice(1)] : sections; // recentRows opens with its own blank: the join below puts it back
  const parts = foot ? [...withRecent, [foot]] : withRecent; // the footer is the last section: it takes its share of the spacing
  // Wave 37 (critique 36: ~25% of the live board blank above the footer): one blank row between sections and no spacer rows beyond it; the footer sits directly under the content.
  const joined = parts.flatMap((x, i) => (i ? [blankRow, ...x] : x));
  const keep = Math.max(0, max - (foot ? 2 : 1));
  const cut = joined.length <= max ? joined : [...joined.slice(0, keep), { runs: [{ t: `  +${joined.length - keep - (foot ? 1 : 0)} more`, tone: 'muted' as const }] }, ...(foot ? [foot] : [])];
  // On the Claude pane (`m.run`) the footer is the pane's last row and the surface is filled down to it (critique 29: the 234 stopped where the content ended).
  const shown = cut; // the outer Box fills the pane's height with the panel surface, so no padding rows hold the footer down
  return els.Box({ flexDirection: 'column', flexShrink: 0, backgroundColor: panelBg(ui), children: shown.map((l) => lineEl(els, { runs: l.runs }, m, on, ui)) });
}

export function sidebarTree(els: ClientElements, model: SidebarModel, on: SidebarHandlers): RenderElement {
  const ui = model.look ?? lookUi(); // the host's one read (register.ts); the process environment only where a fixture sets none
  const cols = Math.max(10, model.columns - 1);
  const pm = panelModelOf(model, ui, cols);
  noteRunSecs(model.run?.secs); // the run card prints the band's clock (transcript/placed.ts)
  noteStopVerdict(!!gateTally(model.gates as never).stop?.blocked); // the transcript's done chips read it: a refusal supersedes the ones drawn before it
  const blank = (): RenderElement => lineEl(els, { runs: [{ t: ' ', tone: 'text' }] }, model, on, ui);
  return els.Box({
    flexDirection: 'column',
    flexShrink: 0,
    width: cols,
    ...(model.rows > 0 ? { minHeight: model.rows } : {}), // wave 32 (critique 30: the 234 stopped short of the pane bottom): the panel surface is the pane's whole height on every tab, whatever the body holds
    backgroundColor: panelBg(ui),
    children: [lineEl(els, ribbonRow(pm), model, on, ui), blank(), ...stripEls(els, model, on, ui, pm), lineEl(els, tabRule(pm), model, on, ui), ...(model.ui.view === 'board' ? [boardIn(els, model, on, cols, ui, pm)] : viewRows(model.ui.view, els, model, on, cols, pm))],
  });
}
