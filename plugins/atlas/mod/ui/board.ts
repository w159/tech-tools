// The full Atlas view: five tabs over the same View the card draws. Pi shows it as an overlay, omp full screen, Claude
// Code in its side pane. Pure.
import { agentLine, contextVital, limitsVital, live, mark, planLine, statusText, STATUS_TONE, testsVital, topLine, trend } from './card';
import { bar, bold, cells, chip, clip, ends, fit, gap, type Line, link, run, type Tone, type Ui, wrap } from './line';
import { loopSection } from './loop';
import { M } from './marks';
import { fixOf, gateTitle, PHASES, type View } from './model';
import { ago, amount, clock } from './words';

export const TABS = ['overview', 'plan', 'agents', 'checks', 'activity'] as const;
export type Tab = (typeof TABS)[number];
const NAME: Record<Tab, string> = { overview: 'Overview', plan: 'Plan', agents: 'Agents', checks: 'Checks', activity: 'Activity' };
export interface BoardSize { cols: number; rows: number; tab: Tab; /** First body row shown. */ scroll: number; /** Draw a Close chip. */ close?: boolean; /** Take every row, also the ones the tab does not need (a pane, a full screen). */ fill?: boolean; /** The host draws the title and the way out: tabs and content only. */ bare?: boolean }
export interface Board { lines: Line[]; /** The scroll that was drawn, clamped to the content. */ scroll: number; /** Rows of content below the fold. */ below: number }

const head = (label: string, note: Line, cols: number): Line => ends([bold(label, 'sub')], note, cols);
const empty = (text: string): Line => [run(text, 'faint')];
const pair = (label: string, value: Line): Line => [run(label.padEnd(11), 'faint'), ...value];
const para = (text: string, cols: number, tone: Tone, max = 3, indent = 2): Line[] => wrap(text, cols - indent, max).map((t) => [gap(indent), run(t, tone)]);

function overview(v: View, cols: number, ui: Ui): Line[] {
  const out: Line[] = v.loop ? [...loopSection(v.loop, v.now, cols, ui), []] : [];
  if (v.next) out.push([run(v.next, 'info')], []);
  if (v.problems.length) {
    out.push(head('What is left', [], cols));
    for (const p of v.problems) {
      out.push([bold(`${M.warn} `, 'warn'), run(p.title, 'text')]);
      if (p.fix) out.push(...para(p.fix, cols, 'sub'));
    }
    out.push([]);
  }
  if (v.phaseAt >= 0) {
    const finished = v.status === 'done' && v.phase === 'done';
    out.push(head('Phases', [run(finished ? 'all done' : `step ${v.phaseAt + 1} of ${PHASES.length}`, 'faint')], cols));
    // Four to a row on a wide board, two on a narrow one, always on the same columns.
    const per = cols >= 64 ? 4 : cols >= 34 ? 2 : 1;
    const w = Math.floor(cols / per);
    const cell = (name: string, i: number): Line => fit(finished || (i < v.phaseAt && v.phaseHeld) ? [run(`${M.done} `, 'ok'), run(name, 'sub')] : i < v.phaseAt ? [run(`${M.past} `, 'faint'), run(name, 'faint')] : i === v.phaseAt ? [bold(`${M.now} `, STATUS_TONE[v.status]), bold(name)] : [run(`${M.next} `, 'faint'), run(name, 'faint')], w);
    for (let i = 0; i < PHASES.length; i += per) out.push(PHASES.slice(i, i + per).flatMap((name, k) => cell(name, i + k)));
    out.push([]);
  }
  if (v.plan.length) {
    const now = v.plan.find((p) => p.state === 'now') ?? v.plan.find((p) => p.state !== 'done');
    out.push(head('Plan', [run(`${v.planDone} of ${v.plan.length}`, 'sub')], cols));
    out.push(bar(v.planDone / v.plan.length, cols, v.status === 'done' ? 'ok' : 'accent'));
    if (now) out.push(link(planLine(now, cols, ui), 'open:plan', ui));
    out.push([]);
  }
  out.push(head('Now', [], cols));
  if (live(v)) out.push(pair('Doing', [run(v.doing ?? 'Thinking', 'info')]));
  if (v.toolCount) out.push(pair('Work', [run(`${v.toolCount} tool ${v.toolCount === 1 ? 'call' : 'calls'}`, 'text'), run(v.files ? `, ${v.files} ${v.files === 1 ? 'file' : 'files'} changed` : '', 'sub')]));
  out.push(pair('Tests', [...testsVital(v).value, ...(v.proof?.label ? [run(`  ${v.proof.label}`, 'faint')] : [])]));
  const wide = Math.max(10, Math.min(24, cols - 30));
  const ctx = contextVital(v, wide);
  if (ctx) out.push(pair('Context', ctx.value));
  if (v.looks) out.push(pair('Looks', [run(`${v.looks.count}`, 'text'), run(`  ${v.looks.newest}`, 'sub')]));
  const lim = limitsVital(v);
  if (lim) out.push(pair('Limits', lim.value));
  if (v.cost !== undefined) out.push(pair('Cost', [run(`$${v.cost.toFixed(2)}`, 'text'), run(' this session', 'faint')]));
  if (v.branch) out.push(pair('Branch', [run(v.branch, 'text')]));
  for (const x of v.extra) out.push(pair(x.label, [run(x.value, 'text')]));
  out.push([], head('Recent runs', [run(v.runs.length ? `${v.runs.length} on record` : '', 'faint')], cols));
  if (!v.runs.length) return [...out, empty('Finished runs show here with their time, tests and quality score.')];
  const scores = v.runs.flatMap((r) => (r.score === undefined ? [] : [r.score]));
  if (scores.length > 1) out.push(pair('Quality', [bold(`${scores.at(-1)}`, 'text'), run(' of 100  ', 'faint'), ...trend(scores, Math.max(8, cols - 24))]));
  const top = Math.max(...v.runs.slice(-6).map((r) => r.secs), 1);
  for (const r of v.runs.slice(-6).reverse()) {
    const right: Line = [run(`${clock(r.secs).padStart(7)}`, 'text'), run(r.score === undefined ? '' : `${String(r.score).padStart(5)}`, 'sub'), run(ago(v.now - r.at).padStart(10), 'faint')];
    out.push(ends([bold(r.ok ? `${M.done} ` : `${M.warn} `, r.ok ? 'ok' : 'warn'), run(M.bar.repeat(Math.max(1, Math.round((r.secs / top) * Math.max(4, cols - cells(right) - 5)))), r.ok ? 'accent' : 'warn')], right, cols));
  }
  return out;
}

function planTab(v: View, cols: number, ui: Ui): Line[] {
  if (!v.plan.length) return [empty('No plan yet. It appears when Atlas has split the work into steps.')];
  const out: Line[] = [head(`${v.planDone} of ${v.plan.length} done`, [], cols), bar(v.planDone / v.plan.length, cols, v.status === 'done' ? 'ok' : 'accent'), []];
  for (const p of v.plan) {
    const line = planLine(p, cols, ui);
    const long = p.text.length + (p.owner?.length ?? 0) + 12 > cols;
    if (!long) out.push(line);
    else {
      const [first = '', ...rest] = wrap(p.text, cols - 14, 3);
      out.push(planLine({ ...p, text: first }, cols, ui), ...rest.map((t): Line => [gap(2), run(t, p.state === 'done' ? 'sub' : 'text', p.state === 'now' ? { b: true } : {})]));
    }
    if (p.proof) out.push([gap(2), run(clip(p.proof, cols - 2), 'faint')]);
  }
  return out;
}

function agentsTab(v: View, cols: number, ui: Ui): Line[] {
  if (!v.agents.length && !v.core?.offload.workers.length) return [empty('No agents in this session.'), [], ...para('Atlas works in one loop and sends an agent when parts can run side by side, when a search would fill this conversation, or for an independent check.', cols, 'faint', 4, 0)];
  const out: Line[] = [];
  const running = v.agents.filter((a) => a.state === 'running').length;
  if (v.agents.length) out.push(head('Agents', [run(running ? `${running} running` : 'none running', 'faint')], cols));
  for (const a of v.agents) {
    out.push(agentLine(a, cols, ui));
    const facts = [a.role && !a.name.startsWith(a.role) ? a.role : undefined, a.model, a.state === 'running' && a.doing ? a.goal : undefined].filter(Boolean).join('  ');
    if (facts) out.push([gap(2), run(clip(facts, cols - 2), 'faint')]);
  }
  const off = v.core?.offload;
  if (off?.workers.length) {
    out.push([], head('Kept out of this conversation', [bold(`${amount(off.kept)} tokens`, 'ok')], cols));
    for (const w of off.workers.slice(-8)) out.push(ends([run(w.name, 'accent2'), run(`  ${w.model ?? w.role}`, 'faint')], [run(`${amount(w.kept)} kept`, 'text'), run(`  ${amount(w.returned)} returned`, 'faint')], cols));
  }
  return out;
}

function checksTab(v: View, cols: number): Line[] {
  const out: Line[] = [];
  const open = v.gates.open;
  const fine = v.status === 'done' && v.gates.accepted;
  out.push(head('Before Atlas calls it done', [fine ? run('accepted', 'ok') : open.length ? bold(`${open.length} open`, live(v) || v.status === 'ready' ? 'text' : 'warn') : run(v.gates.known ? 'all met' : 'not read yet', v.gates.known ? 'ok' : 'faint')], cols));
  if (!v.gates.known) out.push(empty('The gates report after the first turn in a project that uses Atlas.'));
  for (const g of v.gateGroups) {
    const lines = g.lines.filter((l) => l.id !== 'stop-verdict');
    const bad = lines.filter((l) => !l.ok);
    for (const l of bad) {
      if (fine && !l.error) {
        out.push(ends([run(`${M.next} `, 'faint'), run(gateTitle(g, l), 'sub')], [run('not needed this time', 'faint')], cols));
        continue;
      }
      out.push([bold(l.error ? '? ' : `${M.warn} `, l.error ? 'faint' : 'warn'), run(gateTitle(g, l), 'text')]);
      if (l.fix ?? l.detail) out.push(...para(fixOf(l), cols, 'sub'));
    }
    const ok = lines.length - bad.length;
    if (ok) out.push(ends([run(bad.length ? `${M.past} ` : `${M.done} `, bad.length ? 'faint' : 'ok'), run(g.title, bad.length ? 'sub' : 'text')], [run(`${ok} of ${lines.length} met`, 'faint')], cols));
  }
  const l = v.core?.ledger;
  out.push([], head('Independent verdicts', l && l.verified + l.refuted + l.pending ? [run(`${l.verified} verified`, 'ok'), run(`  ${l.refuted} refuted`, l.refuted ? 'bad' : 'faint'), run(`  ${l.pending} to prove`, 'faint')] : [], cols));
  const verdicts = v.core?.verdicts.slice(-8).reverse() ?? [];
  if (!verdicts.length) out.push(empty('A second agent tries to break each claim. Its verdicts show here.'));
  for (const d of verdicts) out.push(ends([bold(d.status === 'verified' ? `${M.done} ` : d.status === 'rejected' ? `${M.bad} ` : `${M.ask} `, d.status === 'verified' ? 'ok' : d.status === 'rejected' ? 'bad' : 'warn'), run(d.title, 'text')], d.at ? [run(ago(v.now - d.at), 'faint')] : [], cols));
  return out;
}

function activityTab(v: View, cols: number, ui: Ui): Line[] {
  const out: Line[] = v.jobs.length ? [head('Running in the background', [run(String(v.jobs.length), 'faint')], cols), ...v.jobs.map((j) => agentLine(j, cols, ui)), []] : [];
  out.push(head('Tool calls', [run(v.toolCount ? `${v.toolCount} this turn` : '', 'faint')], cols));
  if (!v.tools.length) out.push(empty('Each tool call shows here with its target and time.'));
  for (const t of [...v.tools].reverse().slice(0, 30)) {
    const took = t.endedAt === undefined ? 'running' : t.endedAt - t.at >= 1000 ? clock((t.endedAt - t.at) / 1000) : '';
    out.push(ends([bold(t.denied ? `${M.warn} ` : t.error ? `${M.bad} ` : t.endedAt === undefined ? `${M.now} ` : `${M.done} `, t.denied ? 'warn' : t.error ? 'bad' : t.endedAt === undefined ? 'accent' : 'faint'), run(t.tool, 'sub'), gap(1), run(t.target ?? '', 'text')], [run(took, 'sub'), run(ago(v.now - t.at).padStart(10), 'faint')], cols));
    if (t.denied) out.push(...para(t.denied, cols, 'sub', 2));
  }
  if (v.notes.length) {
    out.push([], head('Team channel', [run(`${v.notes.length} messages`, 'faint')], cols));
    for (const n of v.notes.slice(-12).reverse()) {
      out.push(ends([run(n.from, 'accent2'), run(n.to && n.to !== 'all' ? ` to ${n.to}` : '', 'faint')], [run(ago(v.now - n.at), 'faint')], cols));
      out.push(...para(n.text, cols, 'text', 2));
    }
  }
  return out;
}

const BODY: Record<Tab, (v: View, cols: number, ui: Ui) => Line[]> = { overview, plan: planTab, agents: agentsTab, checks: checksTab, activity: activityTab };
export const contentOf = (v: View, tab: Tab, cols: number, ui: Ui): Line[] => BODY[tab](v, cols, ui);
const count = (v: View, tab: Tab): number => (tab === 'plan' ? v.plan.length - v.planDone : tab === 'agents' ? v.agents.filter((a) => a.state === 'running').length : tab === 'checks' && !live(v) && v.status !== 'ready' && !v.gates.accepted ? v.gates.open.length : 0);

function tabLine(v: View, active: Tab, cols: number, ui: Ui): Line {
  for (const short of [false, true]) {
    const line = TABS.flatMap((t, i): Line => {
      const n = count(v, t);
      const label = `${short ? NAME[t].slice(0, 4) : NAME[t]}${n && !short ? ` ${n}` : ''}`;
      return [...(i ? [gap(1)] : []), chip(label, `tab:${t}`, ui, t === active)];
    });
    if (cells(line) <= cols || short) return fit(line, cols);
  }
  return [];
}

export function board(v: View, size: BoardSize, ui: Ui): Board {
  const pad = 1;
  const inner = Math.max(8, size.cols - 2 * pad);
  const at = (l: Line): Line => [gap(pad), ...fit(l, inner), gap(pad)];
  const right: Line = [...statusText(v, ui), ...(size.close && ui.mouse ? [gap(2), chip('Close', 'close', ui)] : [])];
  const top: Line[] = size.bare ? [at(tabLine(v, size.tab, inner, ui)), at([])] : [
    topLine(v, size.cols, ui),
    at(ends([{ ...mark(ui), act: undefined }, gap(2), bold(v.headline)], right, inner)),
    at([]),
    at(tabLine(v, size.tab, inner, ui)),
    at([]),
  ];
  const room = Math.max(1, size.rows - top.length);
  const all = contentOf(v, size.tab, inner, ui);
  const most = Math.max(0, all.length - room);
  const scroll = Math.max(0, Math.min(most, size.scroll));
  const cut = most > scroll;
  const shown = all.slice(scroll, scroll + room);
  if (cut) shown[shown.length - 1] = link([run(`${all.length - scroll - room + 1} more lines below`, ui.mouse ? 'accent' : 'faint')], 'scroll:down', ui);
  const lines = [...top, ...shown.map(at)];
  while (size.fill && lines.length < size.rows) lines.push(at([]));
  return { lines: lines.slice(0, size.rows), scroll, below: most - scroll };
}
