// status-tab.ts: the status tab of the redesigned side panel (approved mockup `status`): PHASE timeline, PLAN with its segmented bar, TEAM tally and one row per agent, SESSION key/value rows.
import { workerTally } from '../../data/tally';
import { lastText } from '../../data/lasttext';
import { cells, DONE_DOUBT, elapsedClock, fitName, nameColW, stateRun, type MarkState, type Run, type Tone, type UiState } from '../../design/atlas-ui';
import { roleOf } from '../../design/theme';
import { dot, gatesOf, moving, nameOf, oneLine, r, stateMark, tallyOf, type PanelLine, type PanelModel, type PanelTodo, type PanelWorker, BLANK, phaseStand } from './panel-shared';
import { categoryRun, CATEGORY_TOKEN } from '../../design/category';
import { railGap, railLabels } from '../../design/rail';
import { compactStatus, compactStatusRows, upText } from './status-idle';
import { runOutcome } from '../band/band-frame';
import { clipUi, col, g, kv, padR, roleRun, row, usable, w } from './tab-kit';
import { wordOf } from './pane/activity';
import { workersByTask } from './panel-rows-route';
import { activityRows, catHead, planSegments, SPRITE_W, teamSprite, timelineRows } from './status-graphics';

type Stage = 'done' | 'current' | 'blocked' | 'pending' | 'skipped' | 'stopped';
/** Where each phase stands: the stages the run entered are done, the lit one is current (blocked while the run is), the rest pending. */
function stages(m: PanelModel): Stage[] {
  const stand = phaseStand(m);
  const { seen, litAt, lastEntered } = stand;
  const kind = m.phase === 'done' && m.run?.kind !== 'blocked' ? 'done' : stand.kind; // G4: a done phase is a done run
  const lit = kind === 'done' || kind === 'idle' ? -1 : kind === 'blocked' ? Math.max(litAt, lastEntered, 0) : litAt >= 0 ? litAt : lastEntered; // G4: an unknown phase lights none
  // R2 (round 5): a finished run lights only the steps it entered (the band's own record, data/entered.ts); the rest read skipped, never done. With no record, a finished run claims none.
  const entered = (p: string, i: number): boolean => (seen ? seen.has(p) : kind === 'idle' || kind === 'done' ? false : litAt >= 0 && i < litAt);
  const out = m.phases.map((p, i): Stage => (lit === i ? (kind === 'blocked' ? 'blocked' : 'current') : entered(p, i) ? 'done' : kind === 'done' || (seen !== null && kind !== 'idle' && i < Math.max(lastEntered, lit)) ? 'skipped' : 'pending'));
  // H6 (round 9): a run that stopped (a gate denied before the plan's end) reads amber and hollow at the step it stopped in, never the violet `●` of a step it finished
  if (kind === 'done' && m.health && m.run?.kind !== 'working') {
    const inRun = m.entered ? m.phases.filter((p) => m.entered!.includes(p)) : undefined;
    const o = runOutcome(m.health, { ...(inRun ? { entered: inRun.length, ...(inRun.length ? { ended: inRun.at(-1)! } : {}) } : {}), of: m.phases.length }, m.ui);
    const at = inRun?.length ? m.phases.indexOf(inRun.at(-1)!) : -1;
    if (o.word === 'stopped' && at >= 0) out[at] = 'stopped';
  }
  return out;
}

/** PHASE: dots joined by rules with the full stage name under each dot (never cut); where the names do not fit one row, `● name` chips wrap. */
/** The run's one state word at the head of PHASE: the band's own (blocked, done, working, idle). A refused Stop makes it `blocked` whatever the lead last declared. */
function runWord(m: PanelModel): Run[] {
  const ui = m.ui;
  const blocked = m.run?.kind === 'blocked' || m.phase === 'blocked' || !!tallyOf(gatesOf(m)).stop?.blocked;
  const kind = blocked ? 'blocked' : m.run?.kind ?? (m.phase === 'done' ? 'done' : m.lead?.state === 'running' || m.workers.some((x) => x.state === 'running') ? 'working' : 'idle');
  if (kind === 'blocked') return [{ ...stateRun('blocked', ui), t: `${stateRun('blocked', ui).t} `, bold: true }, r('blocked', 'bad', { bold: true })];
  // F4 (round 7): the band's own verdict (band-frame runVerdict): a run that ended with a denial reads `△ done` amber here as on the band and the columns
  // G1 (round 8): the band's own outcome and coverage, two facts (`△ stopped at research · 1 denied`, `✓ done · 6/6`, `◌ checking`), never `done 1/6`
  if (kind === 'done') {
    if (!m.health) return [{ t: `${stateRun('done', ui).t} `, tone: 'ok' }, r('done', 'ok')];
    const inRun = m.entered ? m.phases.filter((p) => m.entered!.includes(p)) : undefined;
    const o = runOutcome(m.health, { ...(inRun ? { entered: inRun.length, ...(inRun.length ? { ended: inRun.at(-1)! } : {}) } : {}), of: m.phases.length }, ui);
    return [{ t: `${o.glyph} `, tone: o.tone }, r(o.word, o.tone), ...(o.coverage ? [r(`${o.word === 'stopped' ? ' ' : ' · '}${o.coverage}`, 'muted')] : []), ...(o.denied > 0 ? [r(` · ${o.denied} denied`, 'muted')] : [])];
  }
  if (kind === 'working') return [{ ...stateMark('running', m, 'phase'), t: `${stateMark('running', m, 'phase').t} ` }, r('working', 'accent')];
  return [r('idle', 'muted'), ...(m.health?.upSecs !== undefined ? [r(` ${dot(ui)} up ${upText(m.health.upSecs)}`, 'muted')] : [])]; // R3, H6 (round 9): the uptime ticks here, on the beat clock the band reads
}
function phaseRows(m: PanelModel): PanelLine[] {
  const ui = m.ui;
  const title = catHead(m, 'PHASE', 'phase', [], runWord(m));
  if (!m.phases.length) return [title, row(m, [r('no phases yet', 'dim')])];
  const st = stages(m);
  // G1, G7 (round 8): a step the run never reached is hollow and dim (`○`, never a `–` that reads as a minus); the step that works turns the one spinner, on the frame the PHASE head turns
  const glyph = (s: Stage): Run => {
    if (s === 'done') return categoryRun('phase', g(ui, '●', '*'), { bold: true });
    if (s === 'current') return { ...categoryRun('phase', stateMark('running', m, 'phase').t), bold: true };
    if (s === 'blocked') return { ...stateRun('blocked', ui), bold: true };
    if (s === 'stopped') return r(g(ui, '△', '!'), 'warn', { bold: true });
    return r(g(ui, '○', 'o'), 'dim');
  };
  const nameTone = (s: Stage): { tone: Tone; bold?: boolean } => (s === 'current' ? { tone: CATEGORY_TOKEN.phase, bold: true } : s === 'blocked' ? { tone: 'bad', bold: true } : s === 'stopped' ? { tone: 'warn', bold: true } : s === 'done' ? { tone: CATEGORY_TOKEN.phase } : { tone: 'dim' });
  const U = usable(m);
  const n = m.phases.length;
  const lens = m.phases.map((p) => [...p].length);
  const need = Math.max(0, ...lens.slice(0, -1)) + 1;
  const last = lens[n - 1]!;
  const sw = n > 1 ? Math.min(14, Math.floor((U - last) / (n - 1))) : 0; // a segment is at most 14 cells: a wide pane keeps the timeline compact
  if (n > 1 && sw >= need) {
    const dots: Run[] = m.phases.flatMap((_, i): Run[] => [glyph(st[i]!), ...(i < n - 1 ? [r(g(ui, '─', '-').repeat(sw - 1), st[i] === 'done' ? CATEGORY_TOKEN.phase : 'dim')] : [])]);
    const names: Run[] = m.phases.map((p, i) => r(i < n - 1 ? padR(p, sw) : p, nameTone(st[i]!).tone, nameTone(st[i]!).bold ? { bold: true } : {}));
    return [title, BLANK, { runs: [r(' '), ...dots] }, { runs: [r(' '), ...names] }];
  }
  // J4 (round 10): otherwise the rail is fixed slots, one per step, that never change width between idle, working and done (r9 relabelled `res` to `research` when the run started and
  // the row shifted): every step its full name in a slot as wide as the longest name, as many slots a row as fit (three a row at 150 and 110: two rows), and only where even three do
  // not fit, one row of the short forms, each padded to the longest short form. The lit step is told by its mark and its tone, never by a longer label.
  const slotW = 2 + Math.max(...lens);
  const gapW = Math.floor((U - 1 + 2) / (slotW + 2)) >= Math.ceil(n / 2) ? 2 : 1;
  const fit = Math.max(1, Math.min(n, Math.floor((U - 1 + gapW) / (slotW + gapW))));
  const per = Math.ceil(n / Math.ceil(n / fit)); // balanced rows: 3 and 3, never 4 and 2
  const item = (i: number, label: string, w: number): Run[] => [{ ...glyph(st[i]!), t: `${glyph(st[i]!).t} ` }, r(padR(label, w - 2), nameTone(st[i]!).tone, nameTone(st[i]!).bold ? { bold: true } : {})];
  if (per >= Math.ceil(n / 2)) {
    const rows: PanelLine[] = [];
    for (let at = 0; at < n; at += per) {
      const idx = m.phases.slice(at, at + per).map((_, j) => at + j);
      rows.push(row(m, idx.flatMap((i, j): Run[] => [...(j ? [r(' '.repeat(gapW))] : []), ...item(i, m.phases[i]!, j === idx.length - 1 && at + per >= n ? 2 + lens[i]! : slotW)])));
    }
    return [title, BLANK, ...rows];
  }
  const labels = railLabels(m.phases, U - 1);
  const shortW = 2 + Math.max(...labels.map((l) => [...l].length));
  const gap = ' '.repeat(railGap(labels.map((l) => l.padEnd(shortW - 2)), U - 1));
  const items: Run[] = m.phases.flatMap((_, i): Run[] => [...(i ? [r(gap)] : []), ...item(i, labels[i]!, i === n - 1 ? 2 + [...labels[i]!].length : shortW)]);
  return [title, BLANK, row(m, items)];
}

const secsOf = (m: PanelModel, t: PanelTodo): number | undefined => (t.owner ? m.workers.find((x) => x.name === t.owner)?.secs : undefined);
const TIME_W = 6;
/** The mark of a row: the state glyph, the spinner turning with the shared clock. */
const markOf = (m: PanelModel, s: UiState, id: string): Run => ({ ...stateMark(s as MarkState, m, id) });

/** A title cut to `room` cells; where the title names its owner in its own words (`T1 read a.py (alpha-explorer)`) the cut falls in the words before it, so the owner's name is never the part that is cut. */
function ownerKept(ui: PanelModel['ui'], label: string, owner: string | undefined, room: number): string {
  if (cells(label) <= room) return label;
  const paren = /\s\(([^()]+)\)$/.exec(label); // the owner a title names in a trailing `(name)`
  const i = owner && label.includes(owner) ? label.indexOf(owner) : paren ? paren.index + 2 : -1;
  if (i > 0) {
    const open = label[i - 1] === '(' ? i - 1 : i;
    const tail = label.slice(open);
    if (cells(tail) + 3 <= room) return `${clipUi(ui, label.slice(0, open).trimEnd(), room - cells(tail) - 1)} ${tail}`;
  }
  return label;
}
/** One plan row: glyph, label, owner (info), time flush right. */
/** G1: the HUD's doubt rule. A row the lead closed over a failed worker (`done` + `closed`) reads failed (red ✗), never the green done and never the word `closed`. */
const doubted = (t: PanelTodo): PanelTodo => (t.state === 'done' && t.word === DONE_DOUBT ? { ...t, state: 'failed', word: undefined } : t);
function planRow(m: PanelModel, t: PanelTodo, ow: number): PanelLine {
  // (the owner column is blank on a row whose title already names its owner)
  const ui = m.ui;
  const U = usable(m);
  const running = t.state === 'running';
  const tone: Tone = t.state === 'done' ? 'muted' : t.state === 'failed' ? 'bad' : t.state === 'blocked' ? 'warn' : t.state === 'queued' ? 'sub' : 'text';
  const secs = secsOf(m, t);
  const time = t.state !== 'queued' && secs !== undefined ? elapsedClock(secs) : '-';
  const timeTone: Tone = running ? 'text' : time === '-' ? 'dim' : 'muted';
  const labelW = Math.max(6, U - 1 - 2 - (ow ? ow : 0) - TIME_W);
  const key = `task:${t.id}`;
  const runs: Run[] = [
    r(' '), { ...markOf(m, t.state, t.id), t: `${markOf(m, t.state, t.id).t} ` },
    col(ui, ownerKept(ui, oneLine(t.label), t.owner, labelW - 2), labelW, tone, running ? { bold: true } : {}),
    ...(ow ? [col(ui, t.owner && !oneLine(t.label).includes(t.owner) ? t.owner : '', ow, 'info')] : []),
    col(ui, time, TIME_W, timeTone, running ? { bold: true } : {}, true),
  ];
  const out = moving(runs, key, t.state as MarkState, m);
  return { runs: [r(' '), ...out], press: { kind: 'toggle', key } };
}
/** A state word the glyph alone does not say (`returned`, a failed or blocked row's reason), as a dim line under its row when the pane has the room. */
function planDetail(m: PanelModel, t: PanelTodo): PanelLine[] {
  const word = t.word ?? (t.state === 'failed' || t.state === 'blocked' || t.state === 'waiting' ? wordOf(t.state) : '');
  const text = [word, t.state === 'failed' || t.state === 'blocked' ? oneLine(t.detail) : ''].filter(Boolean).join(` ${dot(m.ui)} `);
  if (!text) return [];
  const tone: Tone = t.state === 'failed' ? 'bad' : t.state === 'blocked' ? 'warn' : 'muted';
  return [row(m, [r(clipUi(m.ui, text, usable(m) - 6), tone)], [], undefined, 4)];
}
const expandedRows = (m: PanelModel, t: PanelTodo): PanelLine[] => (m.expanded === `task:${t.id}` ? [row(m, [r(clipUi(m.ui, `${t.id}${t.evidence ? ` · ${oneLine(t.evidence)}` : ''}`, usable(m) - 6), 'muted')], [], undefined, 4)] : []);

function planRows(m: PanelModel, cap = Infinity): PanelLine[] {
  const todos = m.todos.map(doubted);
  const total = todos.length;
  if (!total) return [catHead(m, 'PLAN', 'plan', [r(`  idle${m.health ? ` · ${m.health.gates.checks.length} gates armed` : ''}`, 'muted')])];
  const done = todos.filter((t) => t.state === 'done').length;
  const U = usable(m);
  const shown = todos.slice(0, Math.max(1, cap));
  // a title that names its owner in its own words prints the owner once (in the title): only the other rows need the owner column
  const longest = Math.max(0, ...shown.map((x) => (x.owner && !oneLine(x.label).includes(x.owner) ? cells(x.owner) : 0)));
  const ow = U >= 44 && longest > 0 ? Math.max(12, Math.min(24, longest + 2, U - 9 - 16)) : 0; // the owner column holds the longest owner whole, with its 2-cell gutter
  const more = total - shown.length;
  const fig = [r(`  ${done} of ${total}  `, 'sub'), ...planSegments(m, todos)];
  return [
    catHead(m, 'PLAN', 'plan', fig),
    ...shown.flatMap((t) => [planRow(m, t, ow), ...planDetail(m, t), ...expandedRows(m, t)]),
    ...(more > 0 ? [row(m, [r(`+${more} more`, 'dim')], [], undefined, 2)] : []),
  ];
}

/** The tally words of the team: `● 2 running  ✓ 3 done  ✗ 1 failed`, only the states that hold a worker. */
function tallyRuns(m: PanelModel, ws: readonly PanelWorker[]): Run[] {
  const t = workerTally(ws);
  const order: UiState[] = ['running', 'waiting', 'blocked', 'queued', 'done', 'failed'];
  return order.filter((s) => t[s] > 0).flatMap((s, i): Run[] => {
    const mk = stateRun(s as MarkState, m.ui);
    const tone: Tone = s === 'running' ? 'accent' : s === 'done' ? 'ok' : s === 'failed' ? 'bad' : s === 'blocked' ? 'warn' : 'sub';
    return [r(i ? '  ' : '  '), { ...mk, t: `${mk.t} `, tone }, r(`${t[s]} ${wordOf(s)}`, tone)];
  });
}
/** The sprite chip's cells (0 = dropped): only where every name still fits whole beside it, never at the cost of the NOW column. */
function spriteCells(room: number, longest: number, nowRoom: number, needNow: number): number {
  const nameFits = room - (SPRITE_W + 1) >= longest;
  const nowFits = nowRoom - (SPRITE_W + 1) >= Math.max(8, needNow + 2) || (nowRoom < 8 && nowRoom >= SPRITE_W + 1);
  return nameFits && nowFits ? SPRITE_W + 1 : 0;
}
/** The TEAM row's column widths for this pane: role, sprite chip, name, NOW. */
function teamColumns(m: PanelModel): { roleW: number; spr: number; nameW: number; nowW: number } {
  const U = usable(m);
  const roleW = U >= 50 ? 13 : 0;
  const longest = Math.max(10, ...m.workers.map((x) => cells(nameOf(x)) + 2));
  // G5: a wide pane keeps the longest name whole while 8 cells stay for the NOW column; the ellipsis is only for a name that truly does not fit
  const room = U >= 56 ? Math.max(24, U - 1 - 2 - roleW - TIME_W - 8) : U >= 44 ? 20 : Math.max(8, U - 1 - 2 - TIME_W);
  const needNow = Math.max(0, ...m.workers.map((x) => cells(oneLine(lastText(x.detail))))); // the widest NOW text: the sprite never cuts one
  const nowRoom = U - 1 - 2 - Math.min(longest, room) - roleW - TIME_W; // the NOW column's cells before the sprite
  const spr = spriteCells(room, longest, nowRoom, needNow);
  const named = m.workers.map((x) => ({ name: nameOf(x), role: x.role }));
  const nameW = Math.min(room - spr, Math.max(10, nameColW(named, room - spr - 2) + 2)); // +2: `col` keeps two cells of gap
  return { roleW, spr, nameW, nowW: Math.max(0, U - 1 - 2 - spr - nameW - roleW - TIME_W) };
}
function teamRow(m: PanelModel, wk: PanelWorker): PanelLine {
  const ui = m.ui;
  const role = wk.role && wk.role !== 'unknown' ? wk.role : roleOf(undefined, wk.name);
  const { roleW, spr, nameW, nowW } = teamColumns(m);
  const key = `worker:${wk.name}`;
  const running = wk.state === 'running';
  const time = wk.secs !== undefined && wk.state !== 'queued' ? elapsedClock(wk.secs) : '-';
  const nowTone: Tone = wk.state === 'failed' ? 'bad' : 'muted';
  const mk = markOf(m, wk.state, wk.name);
  const runs: Run[] = [
    r(' '), { ...mk, t: `${mk.t} `, ...(running ? { bold: true } : {}) },
    col(ui, fitName(nameOf(wk), nameW - 2, role), nameW, 'text', running ? { bold: true } : {}),
    ...(spr ? [...teamSprite(m, wk), r(' ')] : []), // after the name: the glyph stays in the third cell and the name in the fifth (the row geometry tests pin both)
    ...(roleW ? [{ ...roleRun(padR(clipUi(ui, role, roleW - 2), roleW), role, ui) }] : []),
    ...(nowW >= 8 ? [col(ui, oneLine(lastText(wk.detail)), nowW, nowTone)] : []),
    col(ui, time, TIME_W, running ? 'text' : 'sub', {}, true),
  ];
  return { runs: [r(' '), ...moving(runs, key, wk.state as MarkState, m)], press: { kind: 'worker', key, name: wk.name } };
}
function teamDetail(m: PanelModel, wk: PanelWorker): PanelLine[] {
  if (m.expanded !== `worker:${wk.name}`) return [];
  const how = [wk.model, wk.tools !== undefined ? `${wk.tools} tool calls` : ''].filter(Boolean).join(' · ');
  const goal = oneLine(wk.goal);
  const last = oneLine(lastText(wk.detail)); // a project-directory slug never reaches the rows (lasttext)
  return [goal ? ['task', goal] : null, how ? ['model', how] : null, last ? ['last', last] : null]
    .filter((x): x is [string, string] => !!x)
    .map(([k, v]) => row(m, [r(padR(k, 6), 'muted'), r(clipUi(m.ui, v, usable(m) - 10), 'sub')], [], undefined, 4));
}
function teamRows(m: PanelModel, cap = Infinity): PanelLine[] {
  const ws = workersByTask(m); // one stable order, by task then dispatch: the SUBAGENTS table's own (a worker keeps its row whatever its state)
  if (!ws.length) return [catHead(m, 'TEAM', 'agent', [r('  idle', 'muted')])];
  const shown = ws.slice(0, Math.max(1, cap));
  const more = ws.length - shown.length;
  return [catHead(m, 'TEAM', 'agent', tallyRuns(m, ws)), ...shown.flatMap((x) => [teamRow(m, x), ...teamDetail(m, x)]), ...(more > 0 ? [row(m, [r(`+${more} more`, 'dim')], [], undefined, 2)] : [])];
}

/** SESSION: what the mod really holds (uptime, branch, last run, release); nothing it does not have. */
function sessionRows(m: PanelModel): PanelLine[] {
  const h = m.health;
  if (!h) return [];
  const ui = m.ui;
  const rows: PanelLine[] = [];
  const up = h.upSecs;
  if (up !== undefined) rows.push(kv(m, '  uptime', [r(upText(up), 'text')], 12)); // R3: seconds under a minute, then `4m 12s`: it ticks each second it is drawn
  // G4 (round 8): the branch and the release are the pane header's, said once; G1: no last run's verdict while the next run works
  if (h.last && m.run?.kind !== 'working') {
    const ok = h.last.failed === 0;
    // R1 (round 5): the todo figure only where the run had todos, named as todos (it read `0/0 done` beside the band's `done 6/6`)
    rows.push(kv(m, '  last run', [{ ...stateRun(ok ? 'done' : 'failed', ui), t: `${stateRun(ok ? 'done' : 'failed', ui).t} ${h.last.secs !== undefined ? elapsedClock(h.last.secs) : ''}`.trimEnd() }, ...(h.last.total > 0 ? [r(`  ${h.last.done}/${h.last.total} todos`, 'muted')] : [])], 12));
  }
  return rows.length ? [catHead(m, 'SESSION', 'time'), ...rows] : [];
}

/** The whole status tab; the PLAN and TEAM lists give up rows (never the sections) when the pane is shorter than they are. */
export function statusRows(m: PanelModel, room: number): PanelLine[] {
  if (compactStatus(m)) return compactStatusRows(m, phaseRows(m), room); // R4 (round 5): no plan and no team: live health up front, the state word once
  // `gfx`: 2 = ACTIVITY and TIMELINE, 1 = ACTIVITY only, 0 = neither; they go first when the pane is short, the lists and SESSION after
  let gfx = 2;
  const build = (np: number, nt: number, session = true): PanelLine[] => {
    const parts = [phaseRows(m), planRows(m, np), teamRows(m, nt), ...(gfx >= 1 ? [activityRows(m)] : []), ...(gfx >= 2 ? [timelineRows(m)] : []), ...(session ? [sessionRows(m)] : [])].filter((p) => p.length);
    return parts.flatMap((p, i) => (i ? [BLANK, ...p] : p));
  };
  let np = Infinity;
  let nt = Infinity;
  let rows = build(np, nt);
  while (room > 0 && rows.length > room && gfx > 0) { gfx--; rows = build(np, nt); }
  if (room > 0) {
    np = m.todos.length;
    nt = m.workers.length;
    while (rows.length > room && (np > 3 || nt > 2)) {
      if (np > 3 && np >= nt) np--; else if (nt > 2) nt--; else np--;
      rows = build(np, nt);
    }
    // still too tall: the lists shrink to one row each, then SESSION goes; PHASE, PLAN and TEAM stay
    while (rows.length > room && (np > 1 || nt > 1)) { if (np > 1) np--; else nt--; rows = build(np, nt); }
    if (rows.length > room) rows = build(np, nt, false);
  }
  return rows;
}
