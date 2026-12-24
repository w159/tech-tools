// status-idle.ts: R4 (round 5), the status tab with no plan and no team: the state word said once, in the PHASE head, then small live health. H2/H3 (round 9): HISTORY in a fixed slot (the
// one event series, data/metrics eventSeries, the band's own bars, taller), the GATES, HOOKS folded to one line that opens on a press, then RECENT as distinct events with their counts. The
// HEALTH figures and the RUNS are the health tab's (no section is on two tabs). Every figure is the mod's own (data/metrics, data/idle-health, data/pulse); the ages and the uptime on the PHASE
// head tick (R3), so a frame a second later is never the same frame. Pure.
import { ARMED_ASCII, ARMED_GLYPH, elapsedClock, stateRun, type Run } from '../../design/atlas-ui';
import { agoText, gatesFact, gatesFactText, humanEvent, severityOf, upText, type Health } from '../../data/idle-health';
import { latencyLevel, runMark } from '../band/band-frame';
import { eventSeries, hookCallsText, hookStatText, metricsOf, msText, peakText, perMinText, quietText, runFigures, runsOf, SERIES_LEN, seriesSpark, SPARK_CELLS, SPARK_WINDOW, windowText } from '../../data/metrics';
import { WIRED_HOOKS } from '../../host/hook-log';
import { BLANK, dot, r, type PanelLine, type PanelModel } from './panel-shared';
import { clipUi, g, padL, padR, row, usable } from './tab-kit';
import { catHead } from './status-graphics';
import { chipRun } from '../../input/clickable';

export { upText };

/** True when the tab has nothing of a run to list: no plan rows and no team. */
export const compactStatus = (m: PanelModel): boolean => !!m.health && m.todos.length === 0 && m.workers.length === 0;

/** G2 (round 8): the one count of the gates every surface says: `4 gates` (the gate groups), `12 checks` (their lines). */
export function gateWords(h: Pick<Health, 'gates'>): { gates: string; checks: string; nGates: number; nChecks: number } {
  const nGates = h.gates.checks.length || h.gates.total;
  const nChecks = h.gates.checks.reduce((n, c) => n + (c.lines ?? 0), 0);
  return { gates: `${nGates} ${nGates === 1 ? 'gate' : 'gates'}`, checks: `${nChecks} ${nChecks === 1 ? 'check' : 'checks'}`, nGates, nChecks };
}

/** GATES: one row per gate (its mark, its name, what it says), the head THE gates fact (J1, round 10: data/idle-health gatesFact, `4 gates · 12 checks · 1 denied`, the leading phrases
 * dropped where the head is short), the same words the card and the gates tab say. A source that could not be read is an amber `○ not read`. G2 (round 8): a denial reads `denied`
 * everywhere, red only on the gate's own row (and the band chip). J1: a gate that is only armed (no prompt yet) wears the neutral armed mark, never the green ✓ of a check that passed. */
function gatesSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const fact = gatesFact(h, m.run?.kind ?? 'idle');
  const armed = fact.state === 'armed';
  const checks = h.gates.checks;
  const U = usable(m);
  const markRun: Run[] = fact.state === 'armed' ? [r(`${g(ui, ARMED_GLYPH, ARMED_ASCII)} `, 'dim')] : fact.state === 'ok' ? [r(`${stateRun('done', ui).t} `, 'ok')] : [];
  const room = Math.max(8, U - 1 - 'GATES'.length - 3 - markRun.reduce((n, x) => n + x.t.length, 0));
  const text = gatesFactText(fact, room, ` ${dot(ui)} `);
  const fig: Run[] = [...markRun, r(text, fact.state === 'denied' ? 'text' : fact.state === 'unread' ? 'warn' : fact.state === 'ok' ? 'ok' : 'text', fact.state === 'denied' || fact.state === 'unread' || fact.state === 'ok' ? { bold: true } : {})];
  const rows = checks.map((c): PanelLine => {
    const mark: Run = c.unread || c.pending ? stateRun('queued', ui) : !c.ok ? stateRun('failed', ui) : armed ? r(g(ui, ARMED_GLYPH, ARMED_ASCII), 'dim') : stateRun('done', ui);
    const name = c.title ?? c.id;
    const failing = c.lines !== undefined && c.pass !== undefined ? c.lines - c.pass : 0;
    const said = c.unread ? 'not read' : c.pending ? (c.id === 'completion' ? 'Stop decides' : 'not run') : !c.ok && failing > 0 ? `${failing} denied` : c.ok ? (armed ? 'armed' : 'ok') : 'denied'; // the vocabulary's words, never a pass ratio
    const tone = c.unread ? 'warn' : c.ok || c.pending ? 'sub' : 'bad';
    return row(m, [{ ...mark, t: `${mark.t} `, ...(c.unread ? { tone: 'warn' as const } : {}) }, r(clipUi(ui, name, Math.max(6, U - 18)), tone)], [r(said, c.unread ? 'warn' : 'muted')], undefined, 1);
  });
  return [catHead(m, 'GATES', 'time', [], fig), ...rows];
}

/** HOOKS, J1 (round 10): one summary line, THE hook figure (data/metrics hookFigureOf: the hooks armed, the calls they saw this session, the one statistic the band and the card name),
 * then J3: the chip that opens it, a word on the raised tile like every other control (`▾ calls`); a press opens one row per hook that ran (calls, p50, age). */
export const HOOKS_KEY = 'hooks';
function hooksSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const per = (h.hooks?.perHook ?? []).filter((x) => x.n > 0);
  const by = new Map((h.hooks?.byLabel ?? []).map((x) => [x.label, x.n] as const));
  const f = metricsOf(h).hooks;
  const open = m.expanded === HOOKS_KEY;
  const cueText = `${g(ui, open ? '▴' : '▾', open ? '^' : 'v')} calls`;
  const chipW = cueText.length + 2;
  // J1: whole phrases, the statistic first to go after the armed count would leave the calls: `6 armed · 6 calls · p95 56 ms`
  const phrases = [`${WIRED_HOOKS.length} armed`, hookCallsText(f), ...(hookStatText(f) ? [hookStatText(f)] : [])];
  const room = usable(m) - 1 - 'HOOKS'.length - 2 - chipW - 2;
  let k = phrases.length;
  while (k > 1 && phrases.slice(0, k).join(` ${dot(ui)} `).length > room) k--;
  const kept = phrases.slice(0, k);
  const keepStat = k === phrases.length && !!hookStatText(f);
  const summary: Run[] = [r(kept.slice(0, keepStat ? -1 : undefined).join(` ${dot(ui)} `), 'text'), ...(keepStat ? [r(` ${dot(ui)} `, 'muted'), r(hookStatText(f), f.ms !== undefined && latencyLevel(f.ms) !== 'ok' ? latencyLevel(f.ms) : 'text', { bold: true })] : [])];
  const head: PanelLine = { ...catHead(m, 'HOOKS', 'time', [r('  '), ...summary], [chipRun(cueText, ui, HOOKS_KEY)]), press: { kind: 'toggle', key: HOOKS_KEY } };
  if (!open) return [head];
  const lastAge = (label: string): number | undefined => h.hooks?.recent.find((e) => e.label.split(' ')[0] === label)?.ageSecs;
  const rows = WIRED_HOOKS.filter((label) => (by.get(label) ?? 0) > 0).map((label): PanelLine => {
    const p = per.find((x) => x.label === label);
    const age = lastAge(label);
    return row(m, [r(padR(humanEvent(label), 18), 'sub'), r(padL(String(by.get(label) ?? 0), 4), 'text'), r(p?.p50 !== undefined ? padL(`p50 ${msText(p.p50)}`, 12) : '', 'muted')], [r(age !== undefined ? `${agoText(age)} ago` : '', 'muted')], undefined, 1);
  });
  return [head, ...rows];
}

/** H2 (round 9), J2 (round 10): HISTORY, a fixed slot (the head, HISTORY_ROWS chart rows, the axis) that never leaves or changes height: the one event series (data/metrics eventSeries, the
 * band's own 5 s buckets) across the span the session has lived, at most HISTORY_SPAN_S (r9 drew a fixed 4 minutes on a 10 s session, 85-95 % of it blank): each bucket is as many columns as the
 * row gives it, so the data fills the width; the y axis tops at the labelled peak (the head's `peak 3 / 5s` is the axis's `3`). The window is this session's, said in the head. */
export const HISTORY_ROWS = 3;
/** Kept name: HISTORY no longer grows in a tall pane (J2: the rows it freed are RUNS'). */
export const HISTORY_MAX_ROWS = HISTORY_ROWS;
/** The widest a bucket is drawn: 7 columns of bar and one blank. */
export const HISTORY_CELL_MAX = 8;
/** The longest span HISTORY draws: 4 minutes. */
export const HISTORY_SPAN_S = 240;
function historySection(m: PanelModel, h: Health, chartRows: number = HISTORY_ROWS): PanelLine[] {
  const ui = m.ui;
  const U = usable(m);
  const s = eventSeries(h, Math.max(m.now ?? 0, h.pulse?.at ?? 0));
  const top = Math.max(1, s.peak); // J2: the axis top is the labelled peak
  const yW = Math.max(2, String(top).length + 1); // `3┤`
  const room = Math.max(12, U - 1 - yW);
  // J2: the buckets the span holds (the session's age, at most HISTORY_SPAN_S, never more than the room), each drawn `cw` columns wide
  // s.live already holds every bucket the session touched (its first can start up to a bucket before the age says), so the span never drops the session's first event
  const nB = Math.max(1, Math.min(room, s.live, Math.ceil(HISTORY_SPAN_S / s.bucketS)));
  const cw = Math.max(1, Math.min(HISTORY_CELL_MAX, Math.floor(room / nB))); // a young session's few buckets are bars, never slabs a third of the chart wide
  const n = nB * cw;
  const lead = room - n;
  const sp = seriesSpark(s, nB, { ascii: ui.ascii });
  const blocks = [...(ui.ascii ? '_.,-:=+#' : '▁▂▃▄▅▆▇█')];
  const eighths = sp.vals.map((v) => (v <= 0 ? 0 : Math.max(1, Math.round((v / top) * chartRows * 8))));
  const chart: PanelLine[] = [];
  for (let k = chartRows - 1; k >= 0; k--) {
    const label = k === chartRows - 1 ? String(top) : k === 0 ? '0' : '';
    const cells: Run[] = [];
    sp.vals.forEach((v, i) => {
      const fill = Math.max(0, Math.min(8, eighths[i]! - k * 8));
      const t = v < 0 ? ' ' : fill > 0 ? blocks[fill - 1]! : k === 0 ? blocks[0]! : ' ';
      const bar = cw >= 3 ? `${t.repeat(cw - 1)}${k === 0 && v >= 0 && fill === 0 ? t : ' '}` : t.repeat(cw); // a wide bucket keeps one blank column after its bar
      const tone = fill > 0 ? 'accent' : 'dim';
      const prev = cells.at(-1);
      if (prev && prev.tone === tone) prev.t += bar;
      else cells.push(r(bar, tone));
    });
    chart.push({ runs: [r(' '), r(`${' '.repeat(lead)}${padL(label, yW - 1)}${g(ui, k === 0 ? '┤' : '│', '|')}`, 'dim'), ...cells] });
  }
  const span = nB * s.bucketS;
  const earlier = (h.hist?.runs?.length ?? 0) > 0;
  // H7 (round 9): whole phrases only: the event count goes first where the head is short, then `this session` shortens; the window and the peak with its unit stay
  const rightText = (who: string): string => `${who ? `${who} ${dot(ui)} ` : ''}${windowText(span)}${s.peak > 0 ? ` ${dot(ui)} ${peakText(s)}` : ''}`;
  const figText = h.pulse ? `  ${s.total} event${s.total === 1 ? '' : 's'}` : '  no event record';
  const fitsHead = (fig: string, rt: string): boolean => 'HISTORY'.length + fig.length + 1 + rt.length <= U - 1;
  const who = earlier ? (fitsHead('', rightText('this session')) ? 'this session' : 'session') : '';
  const right: Run[] = [r(fitsHead('', rightText(who)) ? rightText(who) : `${who ? `${who} ${dot(ui)} ` : ''}${windowText(span)}`, 'muted')]; // the peak goes before the window
  const fig: Run[] = fitsHead(figText, rightText(who)) ? [r(figText, h.pulse ? 'sub' : 'muted')] : [];
  const axisL = `-${windowText(span).replace(/^last /, '').replace(/ /g, '')}`;
  return [
    catHead(m, 'HISTORY', 'time', fig, right),
    ...chart,
    { runs: [r(' '), r(' '.repeat(lead + yW)), r(axisL, 'dim'), r(' '.repeat(Math.max(1, n - axisL.length - 3))), r('now', 'dim')] },
  ];
}

/** J2 (round 10): RUNS, restored from round 8: the runs on record as one head and one row: the count and the median, the newest three (newest first, each with the band's own mark), and
 * the window they cover in words (`this session`, `earlier sessions`, `this and earlier sessions`). A fixed slot: nothing on record says so in words. */
function runsSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const runs = runsOf(h);
  // a fixed slot, so the sections under it never move when the first run ends: before the first run it says so (and, while the first run works, says that instead of waiting for a prompt already sent)
  if (!runs.length) return [catHead(m, 'RUNS', 'time', [r('  none yet', 'muted')], []), row(m, [r(m.run?.kind === 'working' ? 'the first run is in progress' : 'waiting for the first prompt', 'muted')])];
  const f = runFigures(runs.map((x) => x.secs));
  const failed = runs.filter((x) => !x.ok).length;
  const prev = runs.filter((x) => x.prev).length;
  const who = prev === runs.length ? 'earlier sessions' : prev > 0 ? 'this and earlier sessions' : 'this session';
  const fig: Run[] = [r(`  ${runs.length} run${runs.length === 1 ? '' : 's'}`, 'text'), ...(runs.length >= 2 ? [r(` ${dot(ui)} med ${elapsedClock(f.med)}`, 'muted')] : []), ...(failed ? [r(` ${dot(ui)} `, 'muted'), r(`${failed} failed`, 'bad')] : [])];
  const figW = fig.reduce((n, x) => n + x.t.length, 0);
  const whoFit = 'RUNS'.length + figW + 1 + who.length <= usable(m) - 1 ? who : prev === runs.length ? 'earlier' : prev > 0 ? 'with earlier' : 'this session';
  const newest = runs.slice(-3).reverse();
  const working = m.run?.kind === 'working';
  const last: Run[] = newest.flatMap((x, i): Run[] => { const mk = runMark(h, x, i === 0 && !working && !x.prev, ui); return [r(i ? '   ' : ''), { t: `${mk.glyph} `, tone: mk.tone }, r(elapsedClock(x.secs), x.ok ? 'text' : 'sub')]; });
  return [catHead(m, 'RUNS', 'time', fig, [r(whoFit, 'muted')]), row(m, [r(newest.length < runs.length ? `last ${newest.length}   ` : 'last   ', 'muted'), ...last])];
}

/** F3 (round 7): RECENT holds this many rows at most, whatever room the pane has: a fixed list, so the pane's foot never moves as events come in. */
export const RECENT_ROWS = 5;
/** H8 (round 9): RECENT lists distinct events, newest first, each once with how many times it came (`tool call Bash ×3`) and the age of its newest. */
export function distinctEvents(recent: readonly { label: string; ageSecs: number }[], max: number): { text: string; n: number; ageSecs: number; sev: 'info' | 'ok' | 'bad' }[] {
  const out: { text: string; n: number; ageSecs: number; sev: 'info' | 'ok' | 'bad' }[] = [];
  for (const e of recent) {
    const text = humanEvent(e.label);
    const hit = out.find((x) => x.text === text);
    if (hit) { hit.n++; continue; }
    out.push({ text, n: 1, ageSecs: e.ageSecs, sev: severityOf(e.label) });
  }
  return out.slice(0, Math.max(0, max));
}
function recentSection(m: PanelModel, h: Health, n: number): PanelLine[] {
  const events = distinctEvents(h.hooks?.recent ?? [], Math.max(0, n - 1));
  if (n < 2 || !events.length) return [];
  return [
    catHead(m, 'RECENT', 'time'),
    ...events.map((e) => row(m, [r(e.text, e.sev === 'bad' ? 'bad' : e.sev === 'ok' ? 'ok' : 'sub'), ...(e.n > 1 ? [r(` ×${e.n}`, 'muted')] : [])], [r(`${agoText(e.ageSecs)} ago`, 'muted')], undefined, 1)),
  ];
}

/** The compact status tab, H2/H3 (round 9): PHASE (the one state word), HISTORY in its fixed slot, the GATES, HOOKS as one line, then RECENT. The HEALTH figures and the RUNS are the health
 * tab's: no section is on two tabs. `phase` is the tab's own PHASE section. */
export function compactStatusRows(m: PanelModel, phase: PanelLine[], room: number): PanelLine[] {
  const h = m.health!;
  // J2 (round 10): HISTORY is a fixed slot of HISTORY_ROWS chart rows at every pane height; the rows it no longer takes are RUNS' (the cross-run trend round 9 dropped)
  const parts = [phase, historySection(m, h, HISTORY_ROWS), runsSection(m, h), gatesSection(m, h), hooksSection(m, h)].filter((p) => p.length);
  const join = (ps: PanelLine[][]): PanelLine[] => ps.flatMap((p, i) => (i ? [BLANK, ...p] : p));
  const fixed = join(parts);
  const left = room > 0 ? room - fixed.length - 1 : RECENT_ROWS + 1;
  const recent = recentSection(m, h, Math.min(left, RECENT_ROWS + 1));
  let out = join([...parts, ...(recent.length ? [recent] : [])]);
  // a short pane gives up whole sections from the end (RECENT went first), never PHASE
  let keep = parts.length;
  while (room > 0 && out.length > room && keep > 1) out = join(parts.slice(0, --keep));
  return out;
}
