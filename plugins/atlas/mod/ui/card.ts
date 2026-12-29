// The Atlas card above the prompt. One layout for Pi, omp and Claude Code, from one line to nine, by what the screen
// has room for. It leads with what is happening in words; plan and vitals follow; empty never looks broken. Pure.
import { bar, beside, bold, cells, chip, clip, ends, fit, gap, type Line, link, loadTone, rule, run, type Run, spark, spinner, type Tone, type Ui, wrap } from './line';
import { loopLine, loopOpen } from './loop';
import { M } from './marks';
import { type AgentRow, PHASES, type PlanRow, type RunRecord, type View } from './model';
import { ago, amount, clock } from './words';

export interface CardSize { cols: number; /** Most rows the card may take. */ rows: number; /** The person folded it to one line. */ folded?: boolean }
export const OPEN = 'open:overview';
export const FOLD = 'fold';

export const STATUS_TONE: Record<View['status'], Tone> = { ready: 'accent', between: 'accent', working: 'accent', checking: 'accent', waiting: 'info', blocked: 'warn', failed: 'bad', stopped: 'warn', done: 'ok' };
const STATUS_MARK: Record<View['status'], string> = { ready: M.brand, between: M.next, working: '', checking: '', waiting: M.ask, blocked: M.warn, failed: M.bad, stopped: M.stop, done: M.done };
export const live = (v: Pick<View, 'status'>): boolean => v.status === 'working' || v.status === 'checking';

export const mark = (ui: Ui): Run => (ui.mouse ? { t: ` ${M.brand} ATLAS `, fg: 'ink', bg: 'accent', b: true, act: FOLD } : { t: ` ${M.brand} ATLAS `, fg: 'ink', bg: 'accent', b: true });
export const statusMark = (v: View, ui: Ui): Run => bold(live(v) ? spinner(ui) : STATUS_MARK[v.status], STATUS_TONE[v.status]);

/** The clock and the state word: `⠹ working 1:42`, `✓ done in 4:12`. */
export function statusText(v: View, ui: Ui): Line {
  if (v.status === 'ready') return [];
  const secs = v.secs === undefined ? '' : v.status === 'done' ? ` in ${clock(v.secs)}` : live(v) ? ` ${clock(v.secs)}` : '';
  return [statusMark(v, ui), run(` ${v.word}`, STATUS_TONE[v.status]), ...(secs ? [run(secs, live(v) ? 'text' : 'sub')] : [])];
}

/** The phases as a line of steps; narrow, the current one by name with a dot for each. */
export function phaseLine(v: View, cols: number, ui: Ui): Line {
  if (v.phaseAt < 0) return [];
  const tone = v.status === 'done' ? 'ok' : STATUS_TONE[v.status] === 'accent' ? 'accent' : STATUS_TONE[v.status];
  const allDone = v.status === 'done' && v.phase === 'done';
  const cell = (name: string, i: number): Line => {
    if (allDone || (i < v.phaseAt && v.phaseHeld)) return [run(`${M.done} `, 'ok'), run(name, 'sub')];
    if (i < v.phaseAt) return [run(`${M.past} `, 'faint'), run(name, 'faint')];
    if (i === v.phaseAt) return [bold(`${M.now} `, tone), bold(name, ui.color ? tone : 'text')];
    return [run(`${M.next} `, 'faint'), run(name, 'faint')];
  };
  const parts = PHASES.map(cell);
  const need = parts.reduce((n, p) => n + cells(p), 0);
  const slack = Math.floor((cols - need) / (PHASES.length - 1));
  if (slack >= 2) {
    const room = Math.min(slack, 12);
    return parts.flatMap((p, i) => (i === 0 ? p : [room >= 3 ? run(` ${M.line.repeat(room - 2)} `, i <= v.phaseAt || allDone ? 'faint' : 'line') : gap(room), ...p]));
  }
  const dots = PHASES.map((_, i): Run => (allDone || (i < v.phaseAt && v.phaseHeld) ? run(M.now, 'ok') : i < v.phaseAt ? run(M.now, 'faint') : i === v.phaseAt ? bold(M.now, tone) : run(M.next, 'faint')));
  return [...dots, gap(2), bold(v.phase!, tone), run(`  step ${v.phaseAt + 1} of ${PHASES.length}`, 'sub')];
}

const ROW: Record<PlanRow['state'], { g: string; tone: Tone; text: Tone }> = {
  done: { g: M.done, tone: 'ok', text: 'sub' }, now: { g: M.now, tone: 'accent', text: 'text' }, next: { g: M.next, tone: 'faint', text: 'text' }, failed: { g: M.bad, tone: 'bad', text: 'text' }, held: { g: M.held, tone: 'warn', text: 'text' },
};
export function planLine(row: PlanRow, cols: number, ui: Ui): Line {
  const s = ROW[row.state];
  const right: Line = [...(row.owner ? [run(clip(row.owner, 18), 'faint')] : []), ...(row.secs ? [run(`${row.owner ? '  ' : ''}${clock(row.secs)}`, row.state === 'now' ? 'sub' : 'faint')] : [])];
  const glyph = row.state === 'now' ? spinner(ui) : s.g;
  return ends([bold(glyph, s.tone), gap(1), row.state === 'now' ? bold(row.text) : run(row.text, s.text)], right, cols);
}
const AGENT: Record<AgentRow['state'], { g: string; tone: Tone }> = { running: { g: '', tone: 'accent2' }, queued: { g: M.next, tone: 'faint' }, waiting: { g: M.ask, tone: 'info' }, done: { g: M.done, tone: 'ok' }, failed: { g: M.bad, tone: 'bad' } };
export function agentLine(a: AgentRow, cols: number, ui: Ui): Line {
  const s = AGENT[a.state];
  const name = clip(a.name, Math.min(24, Math.floor(cols * 0.35)));
  const what = a.state === 'running' ? a.doing ?? a.goal ?? 'starting' : a.state === 'queued' ? 'waiting for its turn' : a.state === 'waiting' ? 'needs an answer' : a.goal ?? (a.state === 'done' ? 'finished' : 'failed');
  const right: Line = [...(a.calls ? [run(`${a.calls} calls  `, 'faint')] : []), ...(a.secs !== undefined ? [run(clock(a.secs), a.state === 'running' ? 'sub' : 'faint')] : [])];
  return ends([bold(a.state === 'running' ? spinner(ui) : s.g, s.tone), gap(1), run(name, a.state === 'done' ? 'sub' : 'accent2'), gap(2), run(what, a.state === 'running' ? 'text' : 'sub')], right, cols);
}

/** The rows of the plan that matter in `room` lines: the last finished one, the current one, what comes next. */
export function planWindow(plan: readonly PlanRow[], room: number): { rows: PlanRow[]; hidden: number } {
  if (plan.length <= room) return { rows: [...plan], hidden: 0 };
  const now = plan.findIndex((p) => p.state !== 'done');
  const keep = Math.max(1, room - 1);
  const from = Math.max(0, Math.min(plan.length - keep, (now < 0 ? plan.length : now) - (keep > 2 ? 1 : 0)));
  return { rows: plan.slice(from, from + keep), hidden: plan.length - keep };
}

// ---- vitals: the figures worth a glance, as label and value -------------------------------------------------------------

export interface Vital { label: string; value: Line; act: string }
const LABEL = 9;
/** Scores as columns: the earlier ones quiet, the newest lit. */
export const trend = (q: readonly number[], width: number): Line => {
  const s = spark(q, width, 0, 100);
  return [run(s.slice(0, -1), 'faint'), run(s.slice(-1), scoreTone(q.at(-1)!))];
};
const scoreTone = (n: number): Tone => (n >= 85 ? 'ok' : n >= 60 ? 'text' : 'warn');
const quality = (runs: readonly RunRecord[]): number[] => runs.flatMap((r) => (r.score === undefined ? [] : [r.score]));

export function testsVital(v: View): Vital {
  const p = v.proof;
  const early = v.phaseAt >= 0 && v.phaseAt < 4; // a failing test before the change is the plan, not a problem
  const value: Line = !p ? [v.code && !live(v) ? run('not run', 'warn') : run(v.files && !live(v) ? 'no code changed' : 'none yet', 'faint')]
    : p.state === 'green' ? [bold(M.done, 'ok'), run(' passing', 'text')]
    : p.state === 'stale' ? [bold(M.ask, live(v) ? 'info' : 'warn'), run(' code changed since', 'text')]
    : early ? [bold(M.done, 'ok'), run(' fails first, as it should', 'text')] : [bold(M.bad, 'bad'), run(live(v) ? ' failing, fix under way' : ' failing', 'text')];
  return { label: 'Tests', value, act: 'open:checks' };
}
export function gatesVital(v: View): Vital {
  // Blocked, the figure is the one in the headline: what the gate itself named.
  const n = v.status === 'blocked' && v.problems.length ? v.problems.length : v.gates.open.length;
  const value: Line = !v.gates.known && v.status !== 'blocked' ? [run('no gate has run', 'faint')]
    : n === 0 ? [bold(M.done, 'ok'), run(' all clear', 'text')]
    : v.status === 'done' && v.gates.accepted ? [bold(M.done, 'ok'), run(' accepted', 'text')]
    : live(v) || ['ready', 'waiting', 'failed'].includes(v.status) ? [run(`${n} to meet`, 'text'), run(' before done', 'faint')] : [bold(M.warn, 'warn'), run(` ${n} open`, 'text')];
  return { label: 'Checks', value, act: 'open:checks' };
}
export function contextVital(v: View, width = 10): Vital | undefined {
  const pct = v.context?.percent;
  if (pct === undefined) return undefined;
  const tone = loadTone(pct);
  return { label: 'Context', value: [...bar(pct / 100, width, tone), run(` ${Math.round(pct)}%`, tone === 'ok' ? 'text' : tone), ...(v.context?.window ? [run(` of ${amount(v.context.window)}`, 'faint')] : [])], act: OPEN };
}
export function limitsVital(v: View): Vital | undefined {
  if (!v.limits.length) return undefined;
  return { label: 'Limits', value: v.limits.flatMap((l, i): Line => [run(`${i ? '  ' : ''}${l.label} `, 'faint'), run(`${Math.round(l.percent)}%`, loadTone(l.percent) === 'ok' ? 'text' : loadTone(l.percent))]), act: OPEN };
}
export function qualityVital(v: View, width = 8): Vital | undefined {
  const q = quality(v.runs);
  // A turn that failed, was stopped or asks something was not judged as finished work: no score belongs to it.
  if (!q.length || ['failed', 'stopped', 'waiting'].includes(v.status)) return undefined;
  const last = q.at(-1)!;
  // The score of this work exists once it is judged; until then the figure is the one before it, and says so.
  const old = live(v) || v.status !== 'ready' && v.startedAt !== undefined && (v.runs.at(-1)?.at ?? 0) < v.startedAt;
  return { label: old ? 'Last run' : 'Quality', value: [bold(`${last}`, old ? 'sub' : scoreTone(last)), run(' of 100', 'faint'), ...(q.length > 1 && !old ? [gap(2), ...trend(q, width)] : [])], act: OPEN };
}
export function lastRunVital(v: View): Vital {
  const r = v.runs.at(-1);
  if (!r) return { label: 'Last run', value: [run('none yet', 'faint')], act: OPEN };
  const word = r.ok ? 'accepted' : 'left open';
  return { label: 'Last run', value: [bold(r.ok ? M.done : M.warn, r.ok ? 'ok' : 'warn'), run(` ${word}`, 'text'), run(` in ${clock(r.secs)}, ${ago(v.now - r.at)}`, 'faint')], act: OPEN };
}
/** What the finished turn took. */
function workVital(v: View): Vital | undefined {
  if (live(v) || !v.toolCount) return undefined;
  return { label: 'Work', value: [run(`${v.toolCount}`, 'text'), run(v.toolCount === 1 ? ' tool call' : ' tool calls', 'faint'), ...(v.files ? [run(`  ${v.files}`, 'text'), run(v.files === 1 ? ' file' : ' files', 'faint')] : [])], act: 'open:activity' };
}
/** What the newest screenshot shows, by its name. */
export const looksName = (v: View): string => (v.looks?.newest ?? '').split('/').pop()!.replace(/\.\w+$/, '').replace(/^\d+[-_ ]*/, '').replace(/[-_]+/g, ' ');
export function looksVital(v: View): Vital | undefined {
  if (!v.looks) return undefined;
  const name = looksName(v);
  return { label: 'Looks', value: [run(`${v.looks.count}`, 'text'), ...(name ? [run(`  ${name}`, 'faint')] : [])], act: OPEN };
}
const costVital = (v: View): Vital | undefined => (v.cost === undefined ? undefined : { label: 'Cost', value: [run(`$${v.cost.toFixed(2)}`, 'text')], act: OPEN });

const vitalLine = (x: Vital, ui: Ui): Line => link([run(x.label.padEnd(LABEL), 'faint'), ...x.value], x.act, ui);
const some = <T>(xs: (T | undefined)[]): T[] => xs.filter((x): x is T => x !== undefined);

/** Label over value, side by side: the resting card. Tiles that do not fit are left out whole. */
export function tiles(vitals: readonly Vital[], cols: number, ui: Ui): Line[] {
  const kept: { v: Vital; w: number }[] = [];
  let used = 0;
  for (const v of vitals) {
    const w = Math.max(cells(v.value), v.label.length);
    if (used + w > cols) continue;
    kept.push({ v, w });
    used += w + 3;
  }
  if (!kept.length) return [];
  const space = Math.min(8, Math.max(3, Math.floor((cols - kept.reduce((n, k) => n + k.w, 0)) / Math.max(1, kept.length))));
  const row = (f: (x: Vital) => Line): Line => fit(kept.flatMap(({ v, w }) => [...link(fit(f(v), w), v.act, ui), gap(space)]), cols);
  return [row((x) => [run(x.label, 'faint')]), row((x) => x.value)];
}

/** Vitals in one row: the short form of each, and only the ones that fit whole. */
function oneLine(vitals: readonly Vital[], cols: number, ui: Ui): Line {
  let out: Line = [];
  for (const x of vitals) {
    const next: Line = [...out, ...(out.length ? [gap(3)] : []), ...link([run(`${x.label} `, 'faint'), ...x.value.filter((r) => !/^ (?:of|before) /.test(r.t)).map((r) => ({ ...r, t: r.t.replace(/, (?:fix|as) .*$/, '') }))], x.act, ui)];
    if (cells(next) <= cols) out = next;
  }
  return out;
}

// ---- the card -----------------------------------------------------------------------------------------------------------

/** The chips at the right end of the title. */
const actions = (v: View, folded: boolean, cols: number, ui: Ui): Line => (ui.mouse ? [...(cols >= 100 || folded ? [chip(folded ? 'More' : 'Less', FOLD, ui), gap(1)] : []), chip('Details', OPEN, ui)] : v.status === 'ready' ? [run('/atlas for details', 'faint')] : []);

function titleLine(v: View, cols: number, folded: boolean, ui: Ui): Line {
  const place: Line = v.status === 'ready' && v.project ? [run(v.project, 'sub'), ...(v.branch ? [run(` on ${v.branch}`, 'faint')] : [])] : [];
  const state = statusText(v, ui);
  const act = actions(v, folded, cols, ui);
  const count: Line = folded && v.loop && loopOpen(v.loop) ? [run(`loop ${v.loop.round}/${v.loop.max}  `, 'sub')] : folded && v.plan.length ? [run(`${v.planDone}/${v.plan.length}  `, 'sub')] : [];
  const join = (...xs: Line[]): Line => xs.filter((x) => x.length).flatMap((x, i) => (i ? [gap(2), ...x] : x));
  const headline = bold(folded && live(v) && v.step ? v.step : v.headline, v.status === 'failed' ? 'bad' : 'text');
  const head: Line = [mark(ui), gap(2), headline];
  // Narrow, the headline keeps its room: first the place goes, then the chips.
  for (const right of [join(place, [...count, ...state], act), join([...count, ...state], act), join(state, act.slice(-1)), state]) {
    if (cells(right)) right.unshift(gap(2));
    if (cells(right) === 0 || cols - cells(right) - 1 >= Math.min(cells(head), 11 + Math.max(18, Math.floor(cols * 0.32)))) {
      // What it was about follows only where enough of it can be read.
      const spare = cols - cells(right) - cells(head) - 3;
      return ends(v.about && spare >= Math.min(18, v.about.length) ? [...head, run(`  ${v.about}`, 'sub')] : head, right, cols);
    }
  }
  return fit(head, cols);
}

/** The line over the card and the board: the share of the plan that is done. Once the turn is over the whole line takes the
 * colour of how it ended: seen from across the room, it says whose turn it is. */
export function topLine(v: View, cols: number, ui: Ui): Line {
  const over = !live(v) && v.status !== 'ready' && v.status !== 'between';
  return rule(cols, v.status === 'ready' ? undefined : over ? 1 : v.progress ?? 0, ui, over ? STATUS_TONE[v.status] : undefined, live(v));
}

const problemLine = (p: View['problems'][number], cols: number, tone: Tone): Line => {
  // The title is whole wherever it fits; what to do about it takes the rest.
  const head = clip(p.title, p.fix ? Math.max(14, Math.min(p.title.length, Math.floor(cols * 0.7))) : cols - 2);
  return fit([bold(`${M.warn} `, tone), bold(head, 'text'), ...(p.fix ? [gap(2), run(p.fix, 'sub')] : [])], cols);
};

/** What the lead does now, with the running totals. */
function activityLine(v: View, cols: number): Line {
  const facts = [v.toolCount ? `${v.toolCount} tool ${v.toolCount === 1 ? 'call' : 'calls'}` : '', v.files ? `${v.files} ${v.files === 1 ? 'file' : 'files'} changed` : ''].filter(Boolean).join('  ');
  return ends([run(v.doing ?? '', 'info')], facts ? [run(facts, 'faint')] : [], cols);
}
const more = (n: number, what: string, act: string, ui: Ui): Line => link([run(`  ${n} more ${what}`, ui.mouse ? 'accent' : 'faint')], act, ui);

export function card(v: View, size: CardSize, ui: Ui): Line[] {
  const { cols } = size;
  if (cols < 16 || size.rows < 1) return [];
  const pad = cols >= 40 ? 1 : 0;
  const inner = cols - 2 * pad;
  const at = (line: Line): Line => (pad ? [gap(pad), ...fit(line, inner), gap(pad)] : fit(line, inner));
  const folded = size.folded === true || size.rows < 4;
  const whole = at(titleLine(v, inner, folded, ui));
  // An error or a question is there to be read whole: what the title would cut goes on its own lines, under a title that fits.
  const cut = !folded && size.rows > 3 && (v.status === 'failed' || v.status === 'waiting') && !whole.some((r) => r.t === v.headline);
  const top = cut ? at(titleLine({ ...v, headline: v.status === 'failed' ? 'The run stopped on an error' : 'A question for you' }, inner, folded, ui)) : whole;
  const line = topLine(v, cols, ui);
  if (folded) return size.rows >= 2 ? [line, top] : [top];

  const out: Line[] = [line, top];
  let room = size.rows - 2;
  const phases = v.status === 'ready' ? [] : phaseLine(v, inner, ui);
  const put = (rows: Line[]): void => { for (const r of rows) if (room > 0) { out.push(at(r)); room -= 1; } };

  if (v.loop && room > 1) put([loopLine(v.loop, v.now, inner, ui)]);

  if (v.status === 'ready' || (!v.plan.length && !v.agents.length && !v.problems.length && !live(v))) {
    if (cut && room > 1) put(wrap(v.headline, inner, Math.min(3, room - 1)).map((t): Line => [run(t, 'text')]));
    if (phases.length && v.status !== 'done') put([phases]);
    if (v.next) put([[run(v.next, 'info')]]);
    const shown = v.status === 'ready' && !v.runs.length ? some([gatesVital(v), contextVital(v), limitsVital(v), costVital(v)]) : some([v.status === 'ready' ? lastRunVital(v) : v.code || v.proof ? testsVital(v) : undefined, looksVital(v), workVital(v), qualityVital(v), gatesVital(v), contextVital(v), limitsVital(v), costVital(v)]);
    if (v.status === 'ready' && !v.runs.length) put(wrap('Say what you want built or fixed. Atlas plans it, tests it and shows the proof.', inner, 2).map((t): Line => [run(t, 'sub')]));
    const rows = tiles(shown, inner, ui);
    if (room >= 3 && rows.length) put([[]]);
    if (room >= 2) put(rows);
    return out;
  }

  if (cut && room > 1) put(wrap(v.headline, inner, Math.min(3, room - 1)).map((t): Line => [run(t, 'text')]));
  if (phases.length && room > 1) put([phases]);
  if (room >= 5) put([[]]);

  // Work that is over is judged by its score; while it runs, the room that is left matters more.
  const vit = some([testsVital(v), looksVital(v), gatesVital(v), workVital(v), ...(live(v) ? [contextVital(v), limitsVital(v), qualityVital(v)] : [qualityVital(v), contextVital(v), limitsVital(v)]), costVital(v)]);
  const wide = inner >= 92;
  const side = wide ? Math.min(40, Math.max(30, Math.floor(inner * 0.32))) : 0;
  const main = wide ? inner - side - 4 : inner;
  const showDoing = (live(v) && room >= 2) || (v.next !== undefined && room >= 3);
  const vitalsBelow = !wide && room >= 4;
  let left = room - (showDoing ? 1 : 0) - (vitalsBelow ? 1 : 0);
  const body: Line[] = [];
  const problems = v.problems.slice(0, Math.max(1, Math.min(3, left)));
  for (const p of problems) body.push(problemLine(p, main, v.status === 'failed' ? 'bad' : 'warn'));
  if (v.problems.length > problems.length) body[body.length - 1] = more(v.problems.length - problems.length + 1, 'checks', 'open:checks', ui);
  left -= body.length;
  const busy = v.agents.filter((a) => a.state !== 'done');
  const agents = live(v) ? (busy.length ? busy : v.agents) : busy.filter((a) => a.state === 'failed');
  const agentRoom = agents.length ? Math.min(agents.length, Math.max(1, Math.min(3, left - Math.min(v.plan.length, 2)))) : 0;
  const planRoom = Math.max(0, left - agentRoom);
  if (planRoom > 0 && v.plan.length && !(v.status === 'blocked' && problems.length >= 3)) {
    const w = planWindow(v.plan, planRoom);
    for (const p of w.rows) body.push(link(planLine(p, main, ui), 'open:plan', ui));
    if (w.hidden) body.push(more(w.hidden, w.hidden === 1 ? 'step' : 'steps', 'open:plan', ui));
  }
  if (agentRoom > 0) {
    const kept = agents.length > agentRoom && agentRoom > 1 ? agentRoom - 1 : agentRoom;
    for (const a of agents.slice(0, kept)) body.push(link(agentLine(a, main, ui), 'open:agents', ui));
    if (agents.length > kept && agentRoom > 1) body.push(more(agents.length - kept, 'agents', 'open:agents', ui));
  }
  if (showDoing) body.push(v.next && !live(v) ? [run(v.next, 'info')] : activityLine(v, main));
  if (wide) put(beside(body, vit.slice(0, Math.max(body.length, Math.min(room, 4))).map((x) => vitalLine(x, ui)), main, 4, inner));
  else {
    put(body);
    if (room >= 1) put([oneLine(some([testsVital(v), looksVital(v), gatesVital(v), contextVital(v, 6)]), inner, ui)]);
  }
  return out;
}
