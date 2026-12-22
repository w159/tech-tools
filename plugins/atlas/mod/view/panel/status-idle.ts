// status-idle.ts: R4 (round 5), the status tab with no plan and no team: the state word said once, in the PHASE head, then small live health. H2/H3 (round 9): HISTORY in a fixed slot (the
// one event series, data/metrics eventSeries, the band's own bars, taller), the GATES, HOOKS folded to one line that opens on a press, then RECENT as distinct events with their counts. The
// HEALTH figures and the RUNS are the health tab's (no section is on two tabs). Every figure is the mod's own (data/metrics, data/idle-health, data/pulse); the ages and the uptime on the PHASE
// head tick (R3), so a frame a second later is never the same frame. Pure.
import { stateRun, type Run } from '../../design/atlas-ui';
import { agoText, gatesSummary, humanEvent, promptedOf, severityOf, upText, type Health } from '../../data/idle-health';
import { eventSeries, msText, peakText, perMinText, quietText, SERIES_LEN, seriesSpark, SPARK_CELLS, SPARK_WINDOW, windowText } from '../../data/metrics';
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

/** GATES: one row per gate (its mark, its name, what it says), the head carrying the band pill's own figure in words that say what they count (`4 gates ok`, `4 gates armed`, `1 denied`).
 * A source that could not be read is an amber `○ not read`. G2 (round 8): a denial reads `denied` everywhere, red only on the gate's own row (and the band chip). */
function gatesSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const sum = gatesSummary(h);
  const denied = Math.max(0, h.gates.denied ?? sum.deny);
  const armed = sum.fired === 0 || !promptedOf(m.run?.kind ?? 'idle', h);
  const checks = h.gates.checks;
  const unread = checks.filter((c) => c.unread).length;
  const words = gateWords(h);
  const checking = h.checking && m.run?.kind === 'done';
  // F4 (round 7): the head is the worst of its rows: never `ok` above a row that reads `not read`
  // H6 (round 9): armed or passing, the head says the count with the band chip's own mark (`✓ 4 gates armed`, `✓ 4 gates ok`)
  const tick = stateRun('done', ui).t;
  const fig: Run[] = checking ? [r('checking', 'text')] : denied > 0 ? [r(`${denied} denied`, 'text', { bold: true }), r(` ${dot(ui)} ${words.gates}`, 'muted')] : unread > 0 ? [r(`${unread} not read`, 'warn', { bold: true })] : armed ? [r(`${tick} `, 'ok'), r(`${words.gates} armed`, 'text')] : [r(`${tick} `, 'ok'), r(`${words.gates} ok`, 'ok', { bold: true })];
  const U = usable(m);
  const rows = checks.map((c): PanelLine => {
    const st = c.unread ? 'queued' : c.pending ? 'queued' : c.ok ? 'done' : 'failed';
    const mark = stateRun(st, ui);
    const name = c.title ?? c.id;
    const failing = c.lines !== undefined && c.pass !== undefined ? c.lines - c.pass : 0;
    const said = c.unread ? 'not read' : c.pending ? 'Stop decides' : !c.ok && failing > 0 ? `${failing} denied` : c.ok ? (armed ? 'armed' : 'ok') : 'denied'; // the vocabulary's words, never a pass ratio; H6 (round 9): before a prompt a gate is armed, as the head and the band chip say
    const tone = c.unread ? 'warn' : c.ok || c.pending ? 'sub' : 'bad';
    return row(m, [{ ...mark, t: `${mark.t} `, ...(c.unread ? { tone: 'warn' as const } : {}) }, r(clipUi(ui, name, Math.max(6, U - 18)), tone)], [r(said, c.unread ? 'warn' : 'muted')], undefined, 1);
  });
  return [catHead(m, 'GATES', 'time', [], fig), ...rows];
}

/** HOOKS, H8 (round 9): one summary line (the hooks armed, the calls they saw, the slowest kind's p50) with the click cue; a press opens one row per hook that ran (calls, p50, age). */
export const HOOKS_KEY = 'hooks';
function hooksSection(m: PanelModel, h: Health): PanelLine[] {
  const ui = m.ui;
  const per = (h.hooks?.perHook ?? []).filter((x) => x.n > 0);
  const by = new Map((h.hooks?.byLabel ?? []).map((x) => [x.label, x.n] as const));
  const calls = WIRED_HOOKS.reduce((n, label) => n + (by.get(label) ?? 0), 0);
  const slow = per.filter((x) => x.p50 !== undefined).sort((a, b) => b.p50! - a.p50!)[0];
  const open = m.expanded === HOOKS_KEY;
  const cue = g(ui, open ? '▴' : '▾', open ? '^' : 'v');
  const base = `${WIRED_HOOKS.length} armed ${dot(ui)} ${calls} ${calls === 1 ? 'call' : 'calls'}`;
  const slowText = slow ? ` ${dot(ui)} slowest p50 ${msText(slow.p50!)}` : '';
  const summary: Run[] = [r(base, 'text'), ...(slowText && 'HOOKS'.length + 2 + base.length + slowText.length + 4 <= usable(m) - 1 ? [r(slowText, 'muted')] : [])]; // H7 (round 9): a whole phrase or none
  const head: PanelLine = { ...catHead(m, 'HOOKS', 'time', [r('  '), ...summary], [chipRun(cue, ui, HOOKS_KEY)]), press: { kind: 'toggle', key: HOOKS_KEY } };
  if (!open) return [head];
  const lastAge = (label: string): number | undefined => h.hooks?.recent.find((e) => e.label.split(' ')[0] === label)?.ageSecs;
  const rows = WIRED_HOOKS.filter((label) => (by.get(label) ?? 0) > 0).map((label): PanelLine => {
    const p = per.find((x) => x.label === label);
    const age = lastAge(label);
    return row(m, [r(padR(humanEvent(label), 18), 'sub'), r(padL(String(by.get(label) ?? 0), 4), 'text'), r(p?.p50 !== undefined ? padL(msText(p.p50), 9) : '', 'muted')], [r(age !== undefined ? `${agoText(age)} ago` : '', 'muted')], undefined, 1);
  });
  return [head, ...rows];
}

/** H2 (round 9): HISTORY, a fixed slot (the head, HISTORY_ROWS chart rows, the axis) that never leaves or changes height: the one event series (data/metrics eventSeries, the band's own
 * bars) across whole minutes of 5 s buckets, the newest at `now` on the right, HISTORY_ROWS rows of eighth blocks tall on the series' one scale (never below SERIES_FLOOR events a bucket, so one
 * event is a short bar), the scale printed on the y axis and the peak with its unit in the head. With earlier sessions on record the head says the window is this session's. */
export const HISTORY_ROWS = 3;
/** The tallest HISTORY a tall pane gives it. */
export const HISTORY_MAX_ROWS = 7;
function historySection(m: PanelModel, h: Health, chartRows: number = HISTORY_ROWS): PanelLine[] {
  const ui = m.ui;
  const U = usable(m);
  const s = eventSeries(h, Math.max(m.now ?? 0, h.pulse?.at ?? 0));
  const yW = Math.max(2, String(s.scale).length + 1); // `4┤`
  const room = Math.max(12, U - 1 - yW);
  const n = Math.min(SERIES_LEN, room >= 24 ? Math.floor(room / 12) * 12 : room); // whole minutes where the row allows
  const lead = room - n;
  const sp = seriesSpark(s, n, { ascii: ui.ascii });
  const blocks = [...(ui.ascii ? '_.,-:=+#' : '▁▂▃▄▅▆▇█')];
  const eighths = sp.vals.map((v) => (v <= 0 ? 0 : Math.max(1, Math.round((v / s.scale) * chartRows * 8))));
  const chart: PanelLine[] = [];
  for (let k = chartRows - 1; k >= 0; k--) {
    const label = k === chartRows - 1 ? String(s.scale) : k === 0 ? '0' : '';
    const cells: Run[] = [];
    sp.vals.forEach((v, i) => {
      const fill = Math.max(0, Math.min(8, eighths[i]! - k * 8));
      const t = v < 0 ? (k === 0 && (n - i) % 12 === 0 ? g(ui, '·', '.') : ' ') : fill > 0 ? blocks[fill - 1]! : k === 0 ? blocks[0]! : ' '; // before the session: a dim dot on each minute, the axis without a measured zero
      const tone = fill > 0 ? 'accent' : 'dim';
      const prev = cells.at(-1);
      if (prev && prev.tone === tone) prev.t += t;
      else cells.push(r(t, tone));
    });
    chart.push({ runs: [r(' '), r(`${' '.repeat(lead)}${padL(label, yW - 1)}${g(ui, k === 0 ? '┤' : '│', '|')}`, 'dim'), ...cells] });
  }
  const span = n * s.bucketS;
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
  // H2 (round 9): HISTORY's height comes from the pane's height and the sections' most rows (the gates are fixed for the session, RECENT at its cap), never from what they hold now, so it
  // never shrinks as HOOKS or RECENT fill
  const most = phase.length + gatesSection(m, h).length + 1 + (RECENT_ROWS + 1) + 4 + 2;
  const chartRows = room > 0 ? Math.max(HISTORY_ROWS, Math.min(HISTORY_MAX_ROWS, room - most)) : HISTORY_ROWS;
  const parts = [phase, historySection(m, h, chartRows), gatesSection(m, h), hooksSection(m, h)].filter((p) => p.length);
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
