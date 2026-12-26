// The core model (core.ts) from <root>/.atlas/.run: findings, team records, worker logs, board reports, the plan. Pure:
// the files come from the caller's `RunFiles`, so /atlas-core and the panels of all three harnesses read the same rows.
import { channelMembers, type CoreModel, coreModel, type Dispatch, type ReportNote, type Tally } from './core';
import type { TodoItem } from './plan';
import { asRecord, type RunFiles } from './workers';

export interface CoreOpts {
  /** Only this session's plan rows. */
  session?: string;
  /** Only the teams and workers on this lead's channel; without it every recorded one. */
  lead?: string;
  openGates?: number;
  header?: Tally;
  /** Workers the harness ran itself, beside the tmux teams. */
  dispatches?: readonly Dispatch[];
  /** The run's start (epoch ms): findings and reports before it belong to earlier work. */
  since?: number;
}

const json = (text: string): unknown => {
  try {
    return JSON.parse(text);
  } catch {
    return undefined; // missing, or half written
  }
};
/** `report` notes of one board file. */
const reportsOf = (text: string): ReportNote[] =>
  text.split('\n').flatMap((line): ReportNote[] => {
    if (!line.includes('"report"')) return [];
    const n = asRecord(json(line));
    return n.kind === 'report' && typeof n.owner === 'string' && typeof n.text === 'string' ? [{ owner: n.owner, text: n.text, at: (typeof n.ts === 'number' ? n.ts : 0) * 1000 }] : [];
  });

export function coreOf(files: RunFiles, root: string, plugin: string, opts: CoreOpts = {}): CoreModel {
  const run = `${root.replace(/\/+$/, '')}/.atlas/.run`;
  const named = (dir: string, end: string): string[] => files.names(`${run}/${dir}`).filter((n) => n.endsWith(end));
  const teams = named('teams', '.json').map((name) => ({ name, text: files.text(`${run}/teams/${name}`) }));
  const channels = opts.lead ? [opts.lead] : undefined;
  const mine = channels && channelMembers(teams, channels);
  const workers = named('logs', '.log').map((n) => n.slice(0, -4)).filter((n) => n !== 'atlas_mux' && (!mine || mine.has(n)));
  const items = asRecord(json(files.text(`${run}/todos.json`))).items;
  return coreModel({
    findings: files.text(`${run}/findings.json`),
    teams,
    matrix: files.text(`${plugin.replace(/\/+$/, '')}/contracts/scope-matrix.json`),
    logs: Object.fromEntries(workers.map((n) => [n, files.text(`${run}/logs/${n}.log`)])),
    reports: named('board', '.jsonl').flatMap((n) => reportsOf(files.text(`${run}/board/${n}`))),
    todos: (Array.isArray(items) ? (items as TodoItem[]) : []).filter((i) => !i.archived && i.origin !== 'advisor' && (!opts.session || i.session_id === opts.session)),
    header: opts.header ?? { ok: 0, total: 0 },
    openGates: opts.openGates ?? 0,
    ...(channels ? { channels } : {}),
    ...(opts.dispatches?.length ? { dispatches: opts.dispatches } : {}),
    ...(opts.since !== undefined ? { since: opts.since } : {}),
  });
}
