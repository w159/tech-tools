// idle-health.ts: the health summary shown while Atlas has no run yet (wave 42). One pure model (`Health`) every surface reads: the band's segments, the HUD's expanded card, the side panel's rows.
// It holds only what the mod really has; a figure it does not have is left out, never made up.
import { elapsedClock, stateRun, type Run, type Ui } from '../design/atlas-ui';
import { fitText, textWidth } from '../design/theme';
import type { HookStats } from '../host/hook-log';
import type { HistView } from './history';
import { activityStats, BUCKETS, BUCKET_MS, ctxSeries, ctxText as pulseCtxText, RATE_BUCKETS, rateLabel, type Pulse } from './pulse';
import { ctxInk, gaugeRuns, sparkRuns } from '../design/spark';
import { areaChartRuns, runBars, runsSummary } from '../design/chart';
import { gateCounts, gateLine, gatesTotal } from '../design/vocab';

export type HealthLast = { secs?: number; done: number; total: number; agents: number; failed: number; /** Whole seconds since the run ended (a clock with no zone read as a time of day only to its owner): drawn `ended 3m ago`. */ endedAgo?: number; /** Each worker of the run with how it ended and how long it ran. */ workers?: readonly { name: string; state: string; secs?: number }[] };
/** One gate group: its mark, and (from the gate groups the mod reads) how many of its lines pass and the first line's own words. */
export type HealthCheck = { id: string; ok: boolean; pending?: boolean; /** R1 (round 5): the gate's source could not be read (an error, no lines): not a pass and not a denial. */ unread?: true; title?: string; lines?: number; pass?: number; note?: string; /** Whole seconds since this gate last ran a check; absent when the mod stamps none (the status table then reads the newest hook event's age). */ lastSecs?: number };
export type Health = {
  gates: { total: number; green: number; checks: readonly HealthCheck[]; /** Denied calls over the failing gate lines (vocab.deniedCalls); absent: the band counts failing lines. */ denied?: number };
  /** Context used, 0..100; absent when unknown. Both this and `tokens` are the host's measure of the LAST response (`session.measure` context.percent / context.tokens): the input side now in the window, not a session total. */
  ctxPct?: number;
  /** Input tokens the last response was answered over (the figure `ctxPct` is a share of). */
  tokens?: number;
  /** The model's context window in tokens (`session.measure` context.window), when the host gave it. */
  window?: number;
  /** The events this session's hooks saw (hook-log.ts). */
  hooks?: HookStats;
  upSecs?: number;
  branch?: string;
  version?: string;
  last?: HealthLast;
  /** The card is open (the band's button reads `▾ health`). */
  open?: boolean;
  /** Handlers are wired: the band draws the clickable button. */
  button?: boolean;
  /** Team mode (`off`, `on`) as its own session item; when absent it is read from the tripwire gate's `Team mode: off` note (teamOf), which is then left out of the notes. */
  team?: string;
  /** Z4: whether tmux is on this machine (probed once at boot); absent when the probe never ran. The team tab's slot table says yes or no, `—` when unknown. */
  tmux?: boolean;
  /** The observed-only history (pulse.ts) the events, context and runs rows draw their shapes from; absent: flat baselines and `—`. */
  pulse?: Pulse;
  /** Y1a: what earlier sessions recorded (history.ts): their runs, the per-minute events before this session, the last measured context. Everything drawn from it is labelled `prev`. */
  hist?: HistView;
  /** Seconds since the denied count last rose (pulse.denyAgeSecs); absent when no denial has been seen. The band's gates chip reads red for DENY_RED_SECS after it. */
  denyAgeSecs?: number;
  /** The side panel is drawn beside the transcript: it already says the gates, the uptime, the context, the events and the last run, so the band and the card say only what it does not. */
  panel?: boolean;
  /** G1 (round 8): the turn ended and the gates have not been read since: the run's verdict is not known, so every surface reads `checking` (never the last verdict, never a ✓). */
  checking?: true;
};

/** The raw inputs register.ts hands the band; band.tsx completes them from the snapshot, the gates and the run clocks. */
export type HealthIn = { panel?: boolean; /** Z4: tmux is on this machine (register.ts probes it at boot). */ tmux?: boolean; /** Seconds since the denied-call count last rose (pulse.denyAgeSecs). */ denyAgeSecs?: number; /** The observed history (pulse.ts pulseOf); absent until register.ts wires it: the band then draws no events spark. */ pulse?: Pulse; /** Y1a: the persisted history (history.ts historyView). */ hist?: HistView; upSecs?: number; version?: string; branch?: string; tokens?: number | null; window?: number | null; hooks?: HookStats; open?: boolean; /** G1 (round 8): the verdict of the run that just ended is not read yet. */ checking?: true };

const r = (t: string, tone: Run['tone'] = 'text', o: Partial<Run> = {}): Run => ({ t, tone, ...o });
const glue = (): Run => r(' · ', 'sub');

/** `42k`, `1.2M`, `850`. */
export const tokenText = (n: number): string => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1).replace(/\.0$/, '')}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : `${Math.round(n)}`);
const grouped = (n: number): string => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');

export const gatesFailed = (h: Pick<Health, 'gates'>): boolean => h.gates.checks.some((c) => !c.ok);
/** The one glyph of the gates figure: `■` when any failed, `◇` when only Stop decides, else `●`. */
export const gatesMark = (h: Pick<Health, 'gates'>, ui: Ui): Run => stateRun(gatesFailed(h) ? 'failed' : h.gates.checks.some((c) => c.pending) ? 'queued' : 'done', ui);

/** F6 (round 7): the uptime is a duration, so it reads like every other duration on the surfaces (a run's clock): `0:41`, `4:12`, `1:04:00` (design/atlas-ui elapsedClock). It ticks every second it is drawn (R3). */
export const upText = (secs: number): string => elapsedClock(secs);

/** `12s`, `3m`, `2h`: a whole-number age. */
export const agoText = (secs: number): string => (secs < 60 ? `${Math.max(0, Math.floor(secs))}s` : secs < 3600 ? `${Math.floor(secs / 60)}m` : `${Math.floor(secs / 3600)}h`);
/** The one wording of the context figure on every surface: `context 6%`. The tokens it is made of and the window are the session row's detail, never beside it. */
export const ctxText = (h: Pick<Health, 'ctxPct'>): string => (h.ctxPct === undefined ? '' : `context ${Math.round(h.ctxPct)}%`);

/** A row's fields in drawing order; `keep` says how long a field survives a narrow pane (the lowest goes first, a field is dropped whole, never cut). */
export type HealthField = { runs: Run[]; keep: number };
/** The same figures as rows for the HUD card and the panel rows. `fields` is the collapsed value; `detail` is what opening the row adds (lines of real data the collapsed value lacks; empty: nothing to expand). */
export type HealthRow = { id: 'events' | 'gates' | 'context' | 'runs' | 'session'; label: string; fields: HealthField[]; detail: string[]; /** The row's collapsed value as runs. */ runs: Run[] };

/** The fields that fit `room` cells joined by ` · `, dropping the lowest `keep` first and never cutting a field; the first field is always kept. */
export function fitFields(fields: readonly HealthField[], room: number): Run[] {
  const live = fields.filter((f) => f.runs.length > 0);
  const width = (fs: readonly HealthField[]): number => fs.reduce((n, f, i) => n + (i ? 3 : 0) + f.runs.reduce((w, x) => w + textWidth(x.t), 0), 0);
  let kept = live;
  while (kept.length > 1 && width(kept) > room) {
    const low = kept.reduce((lo, f, i) => (f.keep < kept[lo]!.keep || (f.keep === kept[lo]!.keep && i > lo) ? i : lo), 0);
    kept = kept.filter((_, i) => i !== low);
  }
  return kept.flatMap((f, i) => [...(i ? [glue()] : []), ...f.runs]);
}

/** A gate note's line in the detail list: indented, so it reads as the note of the check above it. */
export const NOTE_INDENT = '  ';

/** The team mode as its own item: the Health's `team`, else the value of the tripwire's `Team mode: off` gate note (the gate says it as a note; the surfaces say `team off` in the session row, never as a note). */
export const teamOf = (h: Pick<Health, 'gates' | 'team'>): string | undefined => h.team ?? h.gates.checks.map((c) => /^Team mode:\s*(.+)$/.exec(c.note ?? '')?.[1]?.trim()).find((x) => !!x);
/** A gate's note without the team line (that is the session row's `team off`). */
export const noteOf = (c: HealthCheck): string => (c.note && !/^Team mode:/.test(c.note) ? c.note : '');
/** One gate in the one vocabulary (vocab.gateLine): `● name 8 pass · 0 deny`, red when any line is denied (deny = lines that are not ok); `○ name not fired` in grey when the gate has no lines yet. No pass ratio. */
export function gateOf(c: HealthCheck, ui: Pick<Ui, 'ascii'>): { glyph: string; name: string; count: string; text: string; tone: Run['tone']; pass: number; deny: number; fired: boolean } {
  const n = gateCounts(c);
  const g = gateLine(c.id, n.pass, n.total, ui.ascii);
  return { glyph: g.glyph, name: c.id, count: g.count, text: g.text, tone: g.tone, pass: g.pass, deny: g.deny, fired: g.fired };
}

/** The gates in one figure: denials summed over the gates that fired (`deny`), how many fired and how many have not. Checks that carry no group data fall back to the one-line-each count of the Health's own totals. */
export function gatesSummary(h: Pick<Health, 'gates'>) {
  const cs = h.gates.checks;
  return cs.length > 0 ? gatesTotal(cs.map(gateCounts)) : gatesTotal(h.gates.total > 0 ? [{ pass: h.gates.green, total: h.gates.total }] : []);
}

/** True once a prompt reached the mod or a run ended: before that the gates are armed, not measured (2.5), and the head says no prompt yet. */
export const promptedOf = (kind: string, h: Pick<Health, 'hooks' | 'pulse'>): boolean => kind !== 'idle' || (h.hooks?.byLabel ?? []).some((e) => e.label === 'prompt.submit') || !!h.pulse?.runs.at(-1);

/** A hook's own name in words: `session.measure` -> `context measured`; an unnamed one reads its dotted words (`tool.call Bash` -> `tool call Bash`). */
const EVENT_WORDS: Record<string, string> = { 'session.measure': 'context measured', 'turn.complete': 'turn finished', 'classic.Stop': 'stop check', 'prompt.submit': 'prompt sent', 'session.start': 'session started' };
export const humanEvent = (label: string): string => EVENT_WORDS[label] ?? label.replace(/[._]+/g, ' ');
/** Which of several events in one second names the row (the one that says most). */
const EVENT_RANK = ['turn.complete', 'classic.Stop', 'prompt.submit', 'tool.call', 'session.measure', 'session.start'];
const rankOf = (label: string): number => { const k = EVENT_RANK.indexOf(label.split(' ')[0]!); return k < 0 ? EVENT_RANK.length : k; };
/** How a recent event reads at a glance: `info` (a call, a prompt), `ok` (a turn that finished), `bad` (a label that says a denial, a block or a failure). */
export type Sev = 'info' | 'ok' | 'bad';
export const severityOf = (label: string): Sev => (/\b(block(ed)?|den(y|ied)|fail(ed|ure)?|refus(ed|al)|error)\b/i.test(label) ? 'bad' : label.startsWith('turn.complete') ? 'ok' : 'info');
const SEV_RANK: Record<Sev, number> = { info: 0, ok: 1, bad: 2 };
/** The recent list as rows: events within one second of a row's newest event are one row (`turn finished · 3 events`; the same event twice is `tool call Bash x2`), newest first,
 * at most `max` rows; `sev` is the worst severity of the row's events. F3 (round 7): the grouping reads the events' own clock (`at`), never their age at the render's clock, so a
 * finished turn is one stable row (r6h-110/work-08..11:36-40 flipped each second between `turn finished · 3 events` and `· 2 events` over `stop check`). */
export type RecentRow = { ageSecs: number; n: number; text: string; sev: Sev };
/** Events this close (ms) to a row's newest event join it. */
export const RECENT_JOIN_MS = 1000;
export function recentEvents(recent: readonly { label: string; ageSecs: number; at?: number }[], max: number): RecentRow[] {
  const groups: { ageSecs: number; at?: number; labels: string[] }[] = [];
  for (const e of recent) {
    const g = groups.at(-1);
    const joins = g && (g.at !== undefined && e.at !== undefined ? g.at - e.at < RECENT_JOIN_MS : g.ageSecs === e.ageSecs);
    if (g && joins) g.labels.push(e.label);
    else groups.push({ ageSecs: e.ageSecs, ...(e.at !== undefined ? { at: e.at } : {}), labels: [e.label] });
  }
  return groups.slice(0, Math.max(0, max)).map(({ ageSecs, labels }): RecentRow => {
    const best = [...labels].sort((a, b) => rankOf(a) - rankOf(b))[0]!;
    const n = labels.length;
    const text = n === 1 ? humanEvent(best) : labels.every((l) => l === best) ? `${humanEvent(best)} ×${n}` : `${humanEvent(best)} · ${n} events`;
    const sev = labels.map(severityOf).reduce((w, x) => (SEV_RANK[x] > SEV_RANK[w] ? x : w), 'info' as Sev);
    return { ageSecs, n, text, sev };
  });
}

const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;

/** `recent`: a recent-events list is drawn beside the rows, so the events row's detail leaves out the per-label counts that the list already says. `gauge`: the panel draws the context as its own gauge rows, so the health rows leave the context row (and the branch) out. `sparkW` / `gaugeW`: cells of the events spark (the panel's 20 buckets, the card's 28) and of the gauge's inner bar. */
export type RowOpts = { recent?: boolean; /** Messages on the channel: folded into the session row only when there are some. */ messages?: number; /** The panel's pinned footer says the version, so the session row does not. */ footer?: boolean; gauge?: boolean; sparkW?: number; gaugeW?: number };
/** The events spark's cells in the panel: one per 15 s bucket of the 5 minutes the pulse keeps. */
export const EVENTS_W = 20;
const sum = (xs: readonly number[]): number => xs.reduce((n, x) => n + x, 0);
/** The health rows both the panel and the card read: events, gates, context, runs, session. Every shape is drawn from the pulse (observed this session); an empty one is a flat baseline and `—`, never a made-up figure. The run's own seconds are the band's alone (the runs row holds shapes and counts). */
export function healthRows(h: Health, ui: Ui, o: RowOpts = {}): HealthRow[] {
  const rows: HealthRow[] = [];
  const p = h.pulse;
  const f = (text: string, keep: number, tone: Run['tone'] = 'text'): HealthField => ({ runs: [r(text, tone)], keep });
  const add = (id: HealthRow['id'], label: string, fields: HealthField[]): void => { rows.push({ id, label, fields, runs: fields.flatMap((x) => x.runs), detail: healthDetail(h, id, o) }); };
  if (h.gates.checks.length > 0) {
    const g = gatesSummary(h);
    const mark = g.fired === 0 ? r(ui.ascii ? 'o' : '○', 'sub') : g.deny > 0 ? r(ui.ascii ? 'x' : '✗', 'bad') : r(ui.ascii ? '*' : '●', 'ok');
    add('gates', 'gates', [
      { runs: [mark, r(g.fired === 0 ? ' not fired' : g.deny > 0 ? ` ${g.deny} denied` : ' ok', g.tone)], keep: 9 },
      ...(g.fired > 0 && g.deny === 0 ? [f('0 denied', 8, 'sub')] : []),
      { runs: [r(plural(h.gates.checks.length, 'gate'), 'text')], keep: 6 },
      ...(g.notFired > 0 && g.fired > 0 ? [f(`${g.notFired} not fired`, 5, 'sub')] : []),
    ]);
  }
  const seen = h.hooks?.total ?? 0; // no pulse wired yet: the hooks' own session count is real, and the baseline stays flat
  const rate = p ? rateLabel(p.events) : seen > 0 ? plural(seen, 'event') : '0/5m';
  add('events', 'events', [
    { runs: [...sparkRuns(p?.events ?? [], o.sparkW ?? EVENTS_W, ui), r('  '), r(rate, rate.startsWith('0/') ? 'muted' : 'text')], keep: 9 },
  ]);
  if (!o.gauge) {
    const pct = h.ctxPct;
    const detail = pct === undefined ? (ui.ascii ? '-' : '—') : h.tokens !== undefined ? (h.window !== undefined ? `${Math.round(pct)}% · ${tokenText(h.tokens)} of ${tokenText(h.window)}` : `${Math.round(pct)}% · ${tokenText(h.tokens)} tokens`) : `${Math.round(pct)}%`;
    add('context', 'context', [{ runs: [...gaugeRuns(pct, o.gaugeW ?? 20, ui), r(` ${detail}`, pct === undefined ? 'muted' : 'text')], keep: 9 }]);
  }
  const done = p?.runs ?? [];
  const okGlyph = ui.ascii ? '*' : '●';
  add('runs', 'runs', done.length
    ? [
        { runs: [...done.flatMap((x, i): Run[] => [...(i ? [r(' ')] : []), r(okGlyph, x.ok ? 'ok' : 'bad')]), r('  '), r(plural(done.length, 'run'))], keep: 9 },
        ...(h.last?.endedAgo !== undefined ? [f(`${agoText(h.last.endedAgo)} ago`, 5, 'sub')] : []),
      ]
    : [{ runs: [r(ui.ascii ? 'o' : '○', 'muted'), r(' no runs this session', 'muted')], keep: 9 }]);
  const team = teamOf(h);
  const sessionFields: HealthField[] = [
    ...(h.upSecs !== undefined ? [f(`up ${elapsedClock(h.upSecs)}`, 9)] : []),
    ...(h.branch && !o.gauge ? [f(h.branch, 7)] : []),
    ...(team ? [f(`team ${team}`, 8)] : []),
    ...(h.version && !o.footer && !o.gauge ? [f(`atlas ${h.version}`, 4)] : []),
    ...(p?.cost ? [f(`cost $${p.cost.usd.toFixed(2)}`, 5)] : []), // the host's own measure: absent when the host sent none
    ...(o.messages ? [f(plural(o.messages, 'message'), 2, 'sub')] : []),
  ];
  if (sessionFields.length) add('session', 'session', sessionFields);
  return rows;
}

/** One summary line for the empty TODO and SUBAGENTS boxes: `● gates ok · ctx 18%` or `✗ 2 denied · ctx 18%`; empty when the mod has neither figure. */
export function healthLine(h: Health, ui: Ui): string {
  const g = gatesSummary(h);
  const gateBit = g.fired + g.notFired === 0 ? [] : g.fired === 0 ? [`${ui.ascii ? 'o' : '○'} gates not fired`] : g.deny > 0 ? [`${ui.ascii ? 'x' : '✗'} ${g.deny} denied`] : [`${ui.ascii ? '*' : '●'} gates ok`];
  const bits = [...gateBit, ...(h.ctxPct !== undefined ? [`ctx ${Math.round(h.ctxPct)}%`] : [])];
  return bits.join(' · ');
}

/** What opening a row adds, from data the mod holds and the collapsed value lacks: no line restates the row. An empty list means the row has nothing more to show (it is not expandable). */
export function healthDetail(h: Health, id: HealthRow['id'], o: RowOpts = {}): string[] {
  if (id === 'gates') {
    // One schema per check, the one vocabulary `● name n/m`; a note the gate gave is its own indented line under it (never glued on).
    return h.gates.checks.flatMap((c) => [gateOf(c, { ascii: false }).text, ...(noteOf(c) ? [`${NOTE_INDENT}${noteOf(c)}`] : [])]);
  }
  if (id === 'session') return o.gauge && h.version && !o.footer ? [`atlas ${h.version}`] : []; // the panel draws the tokens and the branch as rows of their own; the card's session row says everything in its fields
  if (id === 'context') {
    if (h.tokens === undefined) return [];
    return [h.window !== undefined ? `${grouped(h.tokens)} of ${grouped(h.window)} tokens in the window` : `${grouped(h.tokens)} tokens in the window`, 'measured on the last response, not a session total'];
  }
  if (id === 'events') {
    const by = (h.hooks?.byLabel ?? []).filter((e) => !o.recent || e.n > 1); // a label seen once is a line of the recent list: only a count says more than it
    const words = by.map((e) => `${humanEvent(e.label)} ${e.n}`);
    return Array.from({ length: Math.min(3, Math.ceil(words.length / 2)) }, (_, k) => words.slice(k * 2, k * 2 + 2).join('   '));
  }
  // runs: how each worker of the last run ended (its duration is the band's run clock, never repeated here)
  return (h.last?.workers ?? []).map((w) => `${w.name} ${w.state}`);
}

// ---- round 3 sections (E1-E5): the panel and the card draw these, each a list of rows on one grid ----------------------------------------------------------------------------------------

/** The grid every section row follows: a label starts in cell 4, a value in cell 14. */
export const ROW_AT = 4;
export const VALUE_AT = 14;
export type SectionRows = { figure: string; rows: Run[][] };
const dim = (t: string): Run => r(t, 'dim');
const spaces = (n: number): string => ' '.repeat(Math.max(0, n));

/** `series` as exactly `slots` samples: more samples than slots keep each bin's highest, fewer repeat the nearest. */
export function resample(series: readonly number[], slots: number): number[] {
  const n = series.length;
  const s = Math.max(0, Math.floor(slots));
  if (s === 0) return [];
  if (n === 0) return new Array<number>(s).fill(0);
  return Array.from({ length: s }, (_, i) => {
    const lo = Math.floor((i * n) / s);
    const hi = Math.max(lo + 1, Math.floor(((i + 1) * n) / s));
    return Math.max(0, ...series.slice(lo, hi));
  });
}

/** Chart cells as rows: the y label right-aligned in the cells before the value column, the chart from cell 14. */
function chartRowsOf(series: readonly number[], o: { width: number; rows: number; max?: number; yAxis?: boolean; ink?: Partial<Run> }, ui: Ui): { rows: Run[][]; max: number } {
  const w = Math.max(1, Math.floor(o.width));
  const { rows, max } = areaChartRuns(resample(series, w * 2), { width: w, rows: o.rows, ...(o.max !== undefined ? { max: o.max } : {}) }, ui);
  const label = (i: number): string => (!o.yAxis ? '' : i === 0 ? String(max) : i === rows.length - 1 ? '0' : '');
  return {
    max,
    rows: rows.map((cells, i): Run[] => [dim(spaces(VALUE_AT - 1 - label(i).length) + label(i) + ' '), ...cells.map((x) => (o.ink && x.tone === 'sub' ? { ...x, ...o.ink } : x))]),
  };
}

/** The tool calls the run has made: the run's own count, else the session's `tool.call` events. */
const toolsOf = (h: Pick<Health, 'hooks'>): number => h.hooks?.runTools ?? h.hooks?.byLabel.filter((e) => e.label.startsWith('tool.call')).reduce((n, e) => n + e.n, 0) ?? 0;

/** The ACTIVITY window in buckets: the session's age rounded up to a bucket, clamped to 2 to 7 minutes (an unknown age keeps all 7), so a young session's events fill the chart. */
export function activitySpan(upSecs: number | undefined): { buckets: number; label: string } {
  const secs = upSecs === undefined || !Number.isFinite(upSecs) ? BUCKETS * BUCKET_MS / 1000 : Math.min(BUCKETS * BUCKET_MS / 1000, Math.max(120, Math.ceil(Math.max(0, upSecs) / (BUCKET_MS / 1000)) * (BUCKET_MS / 1000)));
  return { buckets: Math.round((secs * 1000) / BUCKET_MS), label: `-${Math.ceil(secs / 60)}m` };
}

/** ACTIVITY: the hook events of the session's last 2 to 7 minutes (activitySpan) as a braille area chart `chartRows` tall (y max top left, `0` at the baseline, the span and `now` under it), then the stats line. */
export function activitySection(h: Health, ui: Ui, o: { cols: number; chartRows: number }): SectionRows {
  const ev = h.pulse?.events ?? [];
  const full = [...new Array<number>(Math.max(0, BUCKETS - ev.length)).fill(0), ...ev.slice(-BUCKETS)];
  const w = Math.max(4, o.cols - 1 - VALUE_AT);
  const span = activitySpan(h.upSecs);
  const labelled = chartRowsOf(full.slice(-span.buckets), { width: w, rows: Math.max(1, o.chartRows), yAxis: true }, ui).rows;
  const left = span.label;
  const right = 'now';
  const useLeft = left.length + 1 + right.length <= w;
  const axis: Run[] = [dim(spaces(VALUE_AT) + (useLeft ? left : '') + spaces(w - (useLeft ? left.length : 0) - right.length) + right)];
  const parts = activityStats({ events: full }, toolsOf(h)).split(' · ');
  while (parts.length > 1 && parts.join(' · ').length > o.cols - 1 - VALUE_AT) parts.pop();
  const stats: Run[] = [r(spaces(VALUE_AT)), r(parts.join(' · '), 'sub')];
  const fiveMin = full.slice(-RATE_BUCKETS).reduce((n, x) => n + x, 0);
  return { figure: `${fiveMin} in 5m`, rows: [...labelled, axis, stats] };
}

/** CONTEXT: with 2 or more measures a 2-row chart of the context percent over them (first left, now right), under 2 only the gauge row (`—` before the first measure); then the gauge and `6% · 64k of 1M · +12k/turn`. Data ink under 50, amber to 80, red above. */
export function contextSection(h: Health, ui: Ui, o: { cols: number; chartRows?: number }): SectionRows {
  const ctx = h.pulse?.ctx ?? [];
  const series = ctxSeries({ ctx });
  const pct = h.ctxPct ?? ctx.at(-1)?.pct;
  const w = Math.max(4, o.cols - 1 - VALUE_AT);
  const ink = ctxInk(pct ?? 0, ui);
  const rows: Run[][] = o.chartRows === 0 || series.length < 2 ? [] : chartRowsOf(series, { width: w, rows: o.chartRows ?? 2, max: 100, ink }, ui).rows; // under 2 measures there is no trend to draw: the gauge row alone
  const window = h.pulse?.window ?? h.window;
  const text = ctx.length ? (pulseCtxText({ ctx, ...(window !== undefined ? { window } : {}) }) ?? '') : pct === undefined ? '' : h.tokens !== undefined ? `${Math.round(pct)}% · ${tokenText(h.tokens)}${window !== undefined ? ` of ${tokenText(window)}` : ' tokens'}` : `${Math.round(pct)}%`;
  const room = o.cols - 1 - VALUE_AT;
  const parts = text ? text.split(' · ') : [ui.ascii ? '-' : '—'];
  const head = parts[0]!;
  const rest = parts.slice(1).join(' · ');
  if (text && room >= 8 + 1 + text.length) rows.push([r(spaces(VALUE_AT)), ...gaugeRuns(pct, 8, ui), r(` ${text}`, 'text')]);
  else {
    const gw = Math.max(3, Math.min(12, room - 1 - head.length));
    rows.push([r(spaces(VALUE_AT)), ...gaugeRuns(pct, gw, ui), r(` ${head}`, pct === undefined ? 'muted' : 'text')]);
    if (rest) rows.push([r(spaces(VALUE_AT)), r(rest, 'sub')]);
  }
  return { figure: '', rows };
}

/** RUNS: one eighth-block column per run (newest right, scaled to the longest, green ok, red failed) and `2 runs · avg 0:07 · 1 fail`; before any run a dim track and `idle · 4 gates armed`. */
export function runsSection(h: Health, ui: Ui, o: { cols: number }): SectionRows {
  const runs = (h.pulse?.runs ?? []).map((x) => ({ secs: x.secs, ok: x.ok }));
  const room = o.cols - 1 - VALUE_AT;
  const text = runs.length ? runsSummary(runs, ui.ascii) : `idle · ${h.gates.checks.length} gates armed`;
  const bw = Math.min(12, Math.max(0, room - 2 - text.length));
  if (bw >= 4) return { figure: '', rows: [[r(spaces(VALUE_AT)), ...runBars(runs, bw, ui), r('  '), r(text, runs.length ? 'sub' : 'muted')]] };
  return { figure: '', rows: [[r(spaces(VALUE_AT)), ...runBars(runs, Math.min(12, Math.max(3, room)), ui)], [r(spaces(VALUE_AT)), r(text, runs.length ? 'sub' : 'muted')]] };
}

/** GATES: one row per gate, `● completion  1 pass · 0 deny`; the dot is green only with a pass and no deny, red with a deny, grey `○` for a gate that has not fired. The figure is the ribbon's `ok` or `N denied`. */
export function gatesSection(h: Health, ui: Ui, o: { cols: number; notes?: boolean }): SectionRows {
  const checks = h.gates.checks;
  const sum = gatesSummary(h);
  const nameW = Math.max(0, ...checks.map((c) => textWidth(c.id)));
  const rows: Run[][] = [];
  for (const c of checks) {
    const g = gateOf(c, ui);
    rows.push([r(spaces(ROW_AT)), r(g.glyph, g.tone), r(` ${g.name}${spaces(nameW - textWidth(g.name))}  `), r(g.count, g.tone === 'ok' ? 'sub' : g.tone)]);
    if (o.notes && noteOf(c)) rows.push([r(spaces(ROW_AT + 2)), dim(noteOf(c))]);
  }
  return { figure: checks.length && sum.fired ? sum.text : '', rows };
}

/** The session row: `session  up 0:51 · master · team off · cost $0.01` (the version is the panel footer's; the card, which has no footer, passes `version` to say it here). */
export function sessionRow(h: Health, ui: Ui, o: { cols: number; version?: boolean; messages?: number }): Run[] | null {
  const row = healthRows(h, ui, { footer: !o.version, ...(o.messages ? { messages: o.messages } : {}) }).find((x) => x.id === 'session');
  if (!row) return null;
  return [r(`${spaces(ROW_AT)}${'session'.padEnd(VALUE_AT - ROW_AT)}`, 'muted'), ...fitFields(row.fields, o.cols - 1 - VALUE_AT)];
}

/** The hook events newest first as rows: age in cells 4-6, the severity glyph in cell 12, the readable label from cell 14. */
export function recentSection(h: Health, ui: Ui, o: { cols: number; max: number }): Run[][] {
  const SEV = { info: ['·', '.'], ok: ['●', '*'], bad: ['✗', 'x'] } as const;
  const TONE = { info: 'dim', ok: 'ok', bad: 'bad' } as const;
  return recentEvents(h.hooks?.recent ?? [], o.max).map((e): Run[] => {
    const room = Math.max(4, o.cols - 1 - VALUE_AT);
    let t = e.text;
    while (textWidth(t) > room && t.includes(' · ')) t = t.slice(0, t.lastIndexOf(' · '));
    if (textWidth(t) > room) t = fitText(t, room);
    return [r(spaces(ROW_AT) + agoText(e.ageSecs).padStart(3) + spaces(VALUE_AT - 2 - ROW_AT - 3), 'dim'), r(SEV[e.sev][ui.ascii ? 1 : 0], TONE[e.sev]), r(' '), r(t, 'sub')];
  });
}

/** J1 (round 10): THE gates fact every surface says, in one order and one wording: `4 gates · 12 checks · 1 denied` (the gate groups, their lines, the outcome). A narrow surface drops the
 * leading phrases (`12 checks · 1 denied`, then `1 denied`), never rewords one. `state`: what the outcome is (armed: no prompt yet, so nothing ran; ok: every check that ran passed). */
export type GatesFact = { gates: string; checks: string; outcome: string; state: 'denied' | 'unread' | 'checking' | 'armed' | 'ok'; nGates: number; nChecks: number; denied: number };
export function gatesFact(h: Health, kind: string): GatesFact {
  const nGates = h.gates.checks.length || h.gates.total;
  const nChecks = h.gates.checks.reduce((n, c) => n + (c.lines ?? 0), 0);
  const d = h.gates.denied ?? gatesSummary(h).deny;
  const denied = d > 0 ? Math.min(99, d) : 0;
  const unread = h.gates.checks.filter((c) => c.unread).length;
  const base = { gates: `${nGates} ${nGates === 1 ? 'gate' : 'gates'}`, checks: `${nChecks} ${nChecks === 1 ? 'check' : 'checks'}`, nGates, nChecks, denied };
  if (h.checking && kind === 'done') return { ...base, outcome: 'checking', state: 'checking' };
  if (denied > 0) return { ...base, outcome: `${denied} denied`, state: 'denied' };
  if (unread > 0) return { ...base, outcome: `${unread} not read`, state: 'unread' };
  const armed = gatesSummary(h).fired === 0 || !promptedOf(kind === 'blocked' ? 'working' : kind, h);
  return { ...base, outcome: armed ? 'armed' : 'ok', state: armed ? 'armed' : 'ok' };
}
/** The fact's phrases that fit `room` cells, joined by ` · `: the outcome always, then the checks, then the gates, in that order of keeping. */
export function gatesFactText(f: GatesFact, room = Infinity, sep = ' · '): string {
  // with no checks to count, an armed or passing outcome reads with its gates (`4 gates armed`), as the band chip says it
  const all = f.nChecks === 0 && f.nGates > 0 && (f.state === 'armed' || f.state === 'ok') ? [`${f.gates} ${f.outcome}`] : [f.nGates > 0 ? f.gates : '', f.nChecks > 0 ? f.checks : '', f.outcome].filter(Boolean);
  for (let k = 0; k < all.length - 1; k++) { const t = all.slice(k).join(sep); if (textWidth(t) <= room) return t; }
  return all.at(-1)!;
}
