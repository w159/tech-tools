// gates-tab.ts: the gates tab of the redesigned side panel (approved mockup `gates`): the passed / denied header, a grid of gate names with their mark, DENIED cards (red rule, code, reason, fix) and a TIMELINE of checks.
// Gate rows are the groups' own lines (the one gate evaluation, data/runstate); the timeline is the hook events the pulse counted, with the last denial marked.
import { cells, stateRun, type Run, type Tone } from '../../design/atlas-ui';
import { agoText } from '../../data/idle-health';
import { dataCell, dataStateOf } from '../../data/datastate';
import { eventSeries, SERIES_BUCKET_S, SERIES_LEN, seriesSpark, windowText } from '../../data/metrics';
import { BLANK, countedGates, dot, gatesOf, moving, oneLine, r, type PanelGate, type PanelGateLine, type PanelLine, type PanelModel } from './panel-shared';
import { clipUi, col, g, head, row, usable, wrapWords } from './tab-kit';
import { gatesFigure } from './panel-tabs';
import { deniedKeys } from '../../design/vocab';
import { gateTitle, unreadWords } from '../../data/gate-words';
import { gatesFact } from '../../data/idle-health';

type Entry = { label: string; ok: boolean; pending: boolean; line?: PanelGateLine; group: PanelGate; /** R1: a group whose source could not be read: not a denial, never a red card. */ unread?: true };
const entriesOf = (m: PanelModel): Entry[] =>
  countedGates(gatesOf(m)).flatMap((gr) =>
    gr.error && !gr.lines.length ? [{ label: gateTitle(gr), ok: false, pending: false, group: gr, unread: true } as Entry]
      : gr.lines.map((l): Entry => ({ label: l.label || l.id, ok: l.ok, pending: !!l.pending, line: l, group: gr })));

function cardRows(m: PanelModel, e: Entry, ago: string): PanelLine[] {
  const ui = m.ui;
  const U = usable(m);
  // G2 (round 8): the card explains the denial in the neutral text: red is the band chip's and the gate's own row
  const bar = (tone: Tone = 'muted', bold = false): Run => r(`${g(ui, '▌', '|')} `, tone, bold ? { bold: true } : {});
  const detail = e.line ? oneLine(e.line.detail) : unreadWords(e.group.error ?? ''); // a group whose source could not be read says so, in words (F4, round 7)
  const fix = oneLine(e.line?.fix);
  const out: PanelLine[] = [{ runs: [r(' '), ...lrCard(m, [bar('muted', true), r(clipUi(ui, e.label, Math.max(4, U - 2 - ago.length - 4)), 'text', { bold: true })], ago ? [r(ago, 'dim')] : [])] }];
  if (detail) for (const t of wrapWords(ui, detail, Math.max(8, U - 2), 6)) out.push({ runs: [r(' '), bar(), r(t, 'text')] });
  // the fix line: a press opens it, a second press copies the command (the row's `copy`)
  if (fix) out.push({ runs: [r(' '), bar(), r('fix  ', 'muted'), r(clipUi(ui, fix, Math.max(4, U - 2 - 5)), 'cyan')], press: { kind: 'toggle', key: `fix:${e.group.id}:${e.line?.id ?? ''}`, copy: fix } });
  return out;
}
/** A card's header row without the leading gutter (the caller adds it): left part, the time flush right. */
function lrCard(m: PanelModel, left: Run[], right: Run[]): Run[] {
  const U = usable(m);
  const lw = left.reduce((n, x) => n + [...x.t].length, 0);
  const rw = right.reduce((n, x) => n + [...x.t].length, 0);
  return [...left, ...(rw ? [r(' '.repeat(Math.max(1, U - lw - rw))), ...right] : [])];
}

/** The TIMELINE: H1 (round 9), the one event series (data/metrics eventSeries) drawn the way the band, the card and HISTORY draw it (the same eighth blocks, the same scale), the newest bucket at
 * `now` on the right, the bucket of the last denial a bold red `┃` over it. The head names the bucket and the window the row covers. */
function timeline(m: PanelModel): PanelLine[] {
  const ui = m.ui;
  const h = m.health;
  if (!h?.pulse) return [];
  const room = Math.max(8, Math.min(SERIES_LEN, usable(m) - 3));
  const n = room >= 24 ? Math.floor(room / 12) * 12 : room; // whole minutes where the row allows
  const s = eventSeries(h, Math.max(m.now ?? 0, h.pulse.at ?? 0));
  const sp = seriesSpark(s, n, { ascii: ui.ascii });
  const denied = h.denyAgeSecs !== undefined && Math.floor(h.denyAgeSecs / s.bucketS) < Math.min(n, s.live) ? n - 1 - Math.floor(h.denyAgeSecs / s.bucketS) : -1; // only inside the session's own bars
  const ticks: Run[] = [...sp.text].map((ch, i) => (i === denied ? r(g(ui, '┃', '#'), 'text', { bold: true }) : r(ch, sp.vals[i]! > 0 ? 'accent' : 'dim'))); // G2 (round 8): the denial's bucket a bold `┃` in the neutral text (red is the chip's and the row's)
  const pre = Math.max(0, n - s.live);
  const span = s.live < n && h.upSecs !== undefined ? Math.max(1, Math.round(h.upSecs)) : n * SERIES_BUCKET_S; // a young session's axis starts at its own age
  const age = `-${windowText(span).replace(/^last /, '')}`;
  return [
    BLANK,
    // H7 (round 9): whole phrases, never `den…`; J5 (round 10): the legend (`┃ denied`) stays at 110: the word `events` goes first, then the bucket
    head(m, 'TIMELINE', [], [r(((leg) => [['  events', `${s.bucketS}s a bar`, ...leg], [`  ${s.bucketS}s a bar`, ...leg], [...(leg.length ? [`  ${leg[0]}`] : ['  events'])]].map((ps) => ps.join(` ${dot(ui)} `)).find((t) => cells(t) <= usable(m) - 9) ?? fitPhrases(['  events'], usable(m) - 9, ''))(denied >= 0 && denied < n ? [`${g(ui, '┃', '#')} denied`] : []), 'muted')]),
    { runs: [r(' '.repeat(2 + room - n)), ...ticks] },
    // the age label sits under the first bar the session has, `now` under the newest
    row(m, [r(' '.repeat(Math.max(0, Math.min(room - n + pre, usable(m) - 6 - [...age].length)))), r(age, 'muted')], [r('now', 'muted')], undefined, 1),
  ];
}

/** The leading phrases that fit `room` cells joined by `sep` (the first always). */
const fitPhrases = (ps: readonly string[], room: number, sep: string): string => { let k = ps.length; while (k > 1 && cells(ps.slice(0, k).join(sep)) > room) k--; return ps.slice(0, k).join(sep); };

const markOf = (m: PanelModel, s: 'done' | 'failed'): string => stateRun(s, m.ui).t;

/** The GATES header and its blank. G2 (round 8): the counts say what they count, the same words as the status tab (`4 gates · 12 checks`), and `passed` / `denied` in words (never a bare
 * `✗ 1`), in the neutral text: red is the band chip's and the denied check's own row. */
function gatesHeader(m: PanelModel, es: Entry[], denied: Entry[]): PanelLine[] {
  const ui = m.ui;
  const fig = gatesFigure(m);
  const passed = es.filter((e) => e.ok && !e.pending).length;
  const nGates = countedGates(gatesOf(m)).length;
  const right: Run[] = [r(`${passed} passed`, 'muted'), ...(fig.deny > 0 ? [r(` ${dot(ui)} `, 'muted'), r(`${fig.deny} denied`, 'text', { bold: true })] : [])];
  // M6: how the gates were read: a failed read is `err`, a snapshot older than its refresh interval is `~` with its real age
  const rd = m.read;
  const state = rd ? dataStateOf({ has: true, failed: !!rd.failed?.gates, ...(rd.ageSecs !== undefined ? { ageSecs: rd.ageSecs } : {}), ...(rd.refreshSecs !== undefined ? { refreshSecs: rd.refreshSecs } : {}) }) : undefined;
  const readMark = state ? dataCell(state, ui.ascii) : '';
  // F4 (round 7): a failed read says so in words (`read failed`), never the table cell's `err`
  const readWord = state?.kind === 'error' ? 'read failed' : readMark;
  void denied;
  // J1 (round 10): THE gates fact (data/idle-health gatesFact), the words the status tab's GATES head, the card and the band chip say: `4 gates · 12 checks · 1 denied`; a narrow pane drops
  // the leading phrases whole (H7, round 9), never cuts one
  const gw = `${nGates} ${nGates === 1 ? 'gate' : 'gates'}`;
  const cw = `${es.length} ${es.length === 1 ? 'check' : 'checks'}`;
  const outcome = fig.deny > 0 ? `${fig.deny} denied` : m.health ? gatesFact(m.health, m.run?.kind ?? 'idle').outcome : `${passed} passed`; // the denials the tab's own cards count
  const readRuns: Run[] = readWord ? [r(` ${readWord}`, state!.kind === 'error' ? 'bad' : 'warn')] : [];
  const wOf = (rs: readonly Run[]): number => rs.reduce((n, x) => n + cells(x.t), 0);
  const fits = (rt: readonly Run[]): boolean => 5 + wOf(readRuns) + 1 + wOf(rt) <= usable(m) - 1;
  const sep = ` ${dot(ui)} `;
  const outRun = r(outcome, 'text', fig.deny > 0 ? { bold: true } : {});
  const forms: Run[][] = [[r(`${gw}${sep}${cw}${sep}`, 'muted'), outRun], [r(`${cw}${sep}`, 'muted'), outRun], [outRun]];
  const rt = forms.find((f) => fits(f)) ?? forms[forms.length - 1]!;
  const figure: Run[] = [];
  void right;
  return [head(m, 'GATES', rt, [...figure, ...readRuns]), BLANK];
}

/** Identical rows (one label, one verdict) are one cell with a `×N` count: `Native Read calls ×4`. */
function gridCells(es: Entry[]): { e: Entry; n: number }[] {
  const grid: { e: Entry; n: number }[] = [];
  for (const e of es) {
    const p = grid[grid.length - 1];
    if (p && p.e.label === e.label && p.e.ok === e.ok && p.e.pending === e.pending && !p.e.line?.detail && !e.line?.detail) p.n++;
    else grid.push({ e, n: 1 });
  }
  return grid;
}

/** One grid cell: the mark and the gate name; a gate that changes state eases in (mod/motion). */
function gridCellRuns(m: PanelModel, e: Entry, label: string, cw: number): Run[] {
  const ui = m.ui;
  const mark = e.pending || e.unread ? stateRun('queued', ui) : stateRun(e.ok ? 'done' : 'failed', ui);
  if (e.unread) return [{ ...mark, t: `${mark.t} `, tone: 'warn' }, col(ui, label, cw - 2, 'warn')]; // R1: a source that could not be read is not a denial: amber `○`, its reason under NOT READ
  const cell: Run[] = [{ ...mark, t: `${mark.t} `, ...(e.ok ? {} : { bold: true }) }, col(ui, label, cw - 2, e.ok ? 'sub' : 'bad')];
  return e.line ? moving(cell, `gate:${e.line.id}`, e.ok ? 'done' : 'blocked', m) : cell;
}

/** The grid: as many columns as the width holds, each `✓ name`; `at`: the cells it is indented. */
function gateGrid(m: PanelModel, es: Entry[], at = 2): PanelLine[] {
  const ui = m.ui;
  const U = usable(m) - (at - 2);
  const grid = gridCells(es);
  const labelOf = (e: Entry, n: number): string => (n > 1 ? `${e.label} ${g(ui, '×', 'x')}${n}` : e.label);
  const longest = Math.max(...grid.map(({ e, n }) => cells(labelOf(e, n))));
  // as many columns as the width holds without cutting the longest name (a narrow pane lists one gate per row)
  const ncols = Math.max(1, Math.min(4, Math.floor((U - 1) / 14), Math.floor((U - 2) / (longest + 4))));
  const cw = Math.floor((U - 2) / ncols);
  const out: PanelLine[] = [];
  for (let i = 0; i < grid.length; i += ncols) {
    const cellRuns = grid.slice(i, i + ncols).flatMap(({ e, n }) => gridCellRuns(m, e, labelOf(e, n), cw));
    out.push({ runs: [r(' '.repeat(at)), ...cellRuns] });
  }
  return out;
}

/** G2 (round 8): the checks under the gate they belong to, so the gates tab and the status tab count the same gates: a row per gate (its mark, its name, `6 checks` or `1 denied` flush
 * right), its checks under it; a gate with a denied check first. */
function gateGroups(m: PanelModel, es: Entry[]): PanelLine[] {
  const ui = m.ui;
  const U = usable(m);
  const groups: { group: PanelGate; es: Entry[] }[] = [];
  for (const e of es) {
    const at = groups.find((x) => x.group === e.group);
    if (at) at.es.push(e); else groups.push({ group: e.group, es: [e] });
  }
  const bad = (x: { es: Entry[] }): boolean => x.es.some((e) => !e.ok && !e.pending && !e.unread);
  const ordered = [...groups.filter(bad), ...groups.filter((x) => !bad(x))];
  return ordered.flatMap((x): PanelLine[] => {
    const unread = x.es.every((e) => e.unread);
    const failing = x.es.filter((e) => !e.ok && !e.pending && !e.unread).length;
    const lone = x.es.length === 1 && x.es[0]!.label === gateTitle(x.group); // a gate of one check named as the gate: its row is the check
    // the red is the denied check's own row: the gate's row when it is that check, else the check under it
    const idle = x.es.every((e) => e.pending); // no data, or Stop alone decides: neither passed nor denied
    const mark = unread ? { ...stateRun('queued', ui), tone: 'warn' as const } : idle ? stateRun('queued', ui) : failing ? { ...stateRun('failed', ui), ...(lone ? {} : { tone: 'text' as const }) } : stateRun('done', ui);
    const said = unread ? 'not read' : failing ? `${failing} denied` : idle ? 'not run' : `${x.es.length} ${x.es.length === 1 ? 'check' : 'checks'}`;
    const left: Run[] = [{ ...mark, t: `${mark.t} ` }, r(clipUi(ui, gateTitle(x.group), Math.max(6, U - 16)), unread ? 'warn' : failing && lone ? 'bad' : 'text', { bold: true })];
    const line = lone ? x.es[0]!.line : undefined; // a lone check's row is the gate's: a change of its verdict eases in here (mod/motion)
    const title = row(m, line ? moving(left, `gate:${line.id}`, line.ok ? 'done' : 'blocked', m) : left, [r(said, 'muted')], undefined, 1);
    return unread || lone ? [title] : [title, ...gateGrid(m, x.es, 4)];
  });
}

/** NOT READ (R1, round 5): a gate group whose source could not be read, with the reason, in amber: never a red denial card, never in the denied figure. */
function unreadSection(m: PanelModel, es: Entry[]): PanelLine[] {
  if (!es.length) return [];
  const ui = m.ui;
  const U = usable(m);
  const bar = (): Run => r(`${g(ui, '▌', '|')} `, 'warn');
  return [BLANK, head(m, 'NOT READ'), ...es.flatMap((e) => [
    { runs: [r(' '), bar(), r(clipUi(ui, e.label, Math.max(4, U - 2)), 'warn', { bold: true })] },
    ...wrapWords(ui, unreadWords(e.group.error ?? ''), Math.max(8, U - 2), 3).map((t) => ({ runs: [r(' '), bar(), r(t, 'text')] })),
  ])];
}

/** The DENIED section: a card per denied gate, the newest denial's age on the first. */
function deniedSection(m: PanelModel, denied: Entry[]): PanelLine[] {
  const rows: PanelLine[] = [BLANK, head(m, 'DENIED')];
  if (!denied.length) rows.push(row(m, [r(`${markOf(m, 'done')} nothing denied`, 'ok')], [], undefined, 1));
  const ago = m.health?.denyAgeSecs !== undefined ? `${agoText(m.health.denyAgeSecs)} ago` : '';
  denied.forEach((e, i) => rows.push(BLANK, ...cardRows(m, e, i === 0 ? ago : '')));
  return rows;
}

export function gatesRows(m: PanelModel): PanelLine[] {
  const es = entriesOf(m);
  if (!es.length) return [head(m, 'GATES'), BLANK, row(m, [r('no gates reported yet', 'muted')], [], undefined, 1)];
  const counted = deniedKeys(gatesOf(m) as never);
  const denied = es.filter((e) => !e.ok && !e.unread && (!e.line || counted.has(`${e.group.id}:${e.line.id}`))); // R1: the DENIED cards are the lines the denied figure counts
  return [...gatesHeader(m, es, denied), ...gateGroups(m, es), ...unreadSection(m, es.filter((e) => e.unread)), ...deniedSection(m, denied), ...timeline(m)];
}
