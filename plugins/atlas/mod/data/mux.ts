// atlas_mux.py status -> squad entries, so mux-launched workers reach liveWorkers. Stdout is one JSON object:
// { transport, workers: [{ name, dead, pid, state? }], board: [{ name, exit }] } (board exit = the worker's exit note code).
import type { AgentState, SquadAgent } from '../contract';
import type { TeamTool } from '../orchestra-types';
import { targetOf } from './orchestration';

const BLOCKED = ['waiting', 'input', 'blocked'];

function stateOf(w: { name?: unknown; dead?: unknown; state?: unknown }, exit: number | null | undefined): AgentState {
  if (typeof exit === 'number') return exit === 0 ? 'finished' : 'failed';
  if (w.dead === 1 || w.dead === true) return 'finished';
  return typeof w.state === 'string' && BLOCKED.includes(w.state) ? 'input' : 'running';
}

/** Malformed or non-JSON stdout => []. `members`: a live spawn-team record's workers. A tiled team runs them as panes
 * of one window named after the session, which `status` lists as that window only, so a member without a row of its
 * own is running until its board exit note says otherwise. */
export function parseMuxStatus(stdout: string, members: readonly string[] = []): SquadAgent[] {
  try {
    const data = JSON.parse(stdout) as { transport?: unknown; tmux?: unknown; workers?: unknown; board?: unknown };
    if (!Array.isArray(data.workers)) return [];
    const exits = new Map<string, number | null>();
    for (const b of Array.isArray(data.board) ? (data.board as { name?: unknown; exit?: unknown }[]) : []) {
      if (typeof b?.name === 'string' && typeof b.exit === 'number') exits.set(b.name, b.exit);
    }
    const transport = typeof data.transport === 'string' ? data.transport : 'mux';
    const rows = (data.workers as { name?: unknown; dead?: unknown; state?: unknown }[]).filter((w) => typeof w?.name === 'string' && w.name);
    const listed = new Set(rows.map((w) => w.name));
    // tmux session gone (stopped without a reap): a member with no exit note can never finish, so it must not hold the phase open
    const sessionGone = data.transport === 'tmux' && data.tmux === false;
    return [...rows, ...members.filter((m) => !listed.has(m)).map((name) => ({ name }))].map((w) => {
      const exit = exits.get(w.name as string);
      const state = sessionGone && typeof exit !== 'number' ? 'failed' : stateOf(w, exit);
      return { name: w.name as string, persona: 'unknown', state, source: 'colony' as const, transport };
    });
  } catch {
    return [];
  }
}

type TeamRecord = { channel?: unknown; members?: unknown };

const recordOf = (text: string): TeamRecord => {
  try {
    return (JSON.parse(text) ?? {}) as TeamRecord;
  } catch {
    return {}; // a half-written or foreign record names no channel
  }
};

const lastSegment = (channel: unknown): string => (typeof channel === 'string' ? channel.split('/').pop() ?? '' : '');
const memberNames = (r: TeamRecord): string[] =>
  (Array.isArray(r.members) ? (r.members as { name?: unknown }[]) : []).flatMap((m) => (typeof m?.name === 'string' ? [m.name] : []));

/** spawn-team records (`<id>.json`) whose channel ends in one of `channels`' last segments (a full channel or a bare
 * `lead-<session6>`), with their member names: atlas_mux.py registers a team's workers under its team id, not the lead's run. */
export function teamsOf(records: readonly { name: string; text: string }[], channels: readonly string[]): { id: string; members: string[] }[] {
  const wanted = new Set(channels.map(lastSegment).filter(Boolean));
  return records.flatMap((r) => {
    const rec = recordOf(r.text);
    return wanted.has(lastSegment(rec.channel)) ? [{ id: r.name.replace(/\.json$/, ''), members: memberNames(rec) }] : [];
  });
}

/** The mux rows this session owns, first row per name: `status` under the claude-bg transport also lists
 * every background claude agent of the root, other sessions' included. */
export function ownRows(rows: readonly SquadAgent[], own: ReadonlySet<string>): SquadAgent[] {
  const seen = new Set<string>();
  return rows.filter((a) => own.has(a.name) && !seen.has(a.name) && !!seen.add(a.name));
}

type Block = { type?: unknown; id?: unknown; name?: unknown; input?: unknown; tool_use_id?: unknown };

const blocksOf = (line: string): Block[] => {
  try {
    const content = (JSON.parse(line) as { message?: { content?: unknown } }).message?.content;
    return Array.isArray(content) ? (content as Block[]) : [];
  } catch {
    return []; // the `$ argv` header and the prompt's continuation lines are not JSON
  }
};

const isUse = (b: Block): boolean => b.type === 'tool_use' && typeof b.name === 'string';

/** How a team worker's `claude -p` ended, from the stream-json `result` event its pane log closes with; null while it
 * runs. A tiled pane hides `pane_dead` from `status`, and the exit note can sit on another root's board (worktrees). */
export const paneExit = (log: string): 'finished' | 'failed' | null => foldPane(newPaneFold(), log).exit;

const eventOf = (line: string): { type?: unknown; is_error?: unknown } | null => {
  if (!line.includes('"result"')) return null; // skip parsing every tool event
  try {
    return JSON.parse(line) as { type?: unknown; is_error?: unknown };
  } catch {
    return null; // a half-flushed last line or the argv header
  }
};

/** A team worker's tool from its pane log (`.atlas/.run/logs/<name>.log`, stream-json): the last tool_use is `tool`
 * while no tool_result answers it, else `lastTool`; `uses` counts every tool_use; {} when the log holds no tool call. */
export const paneTool = (log: string): TeamTool => foldTool(foldPane(newPaneFold(), log));

/** A pane log folded by byte cursor: only the bytes past `offset` are parsed on each poll, never the whole log again. */
export type PaneFold = { offset: number; uses: number; use?: { id: unknown; name: string; target?: string }; answered: boolean; exit: 'finished' | 'failed' | null };
export const newPaneFold = (): PaneFold => ({ offset: 0, uses: 0, answered: false, exit: null });

const isJson = (line: string): boolean => {
  try {
    JSON.parse(line);
    return true;
  } catch {
    return false;
  }
};

/** Byte length of the whole lines in `chunk`, plus a last line with no newline once it parses. */
function wholeLength(chunk: string): number {
  const cut = chunk.lastIndexOf('\n') + 1;
  const tail = chunk.slice(cut);
  return cut + (tail !== '' && isJson(tail) ? tail.length : 0);
}

function foldUse(next: PaneFold, b: Block): void {
  const target = targetOf(b.input);
  next.use = { id: b.id, name: b.name as string, ...(target ? { target } : {}) };
  next.uses += 1;
  next.answered = false;
}

function foldResult(next: PaneFold, b: Block): void {
  if (b.type === 'tool_result' && next.use !== undefined && b.tool_use_id === next.use.id) next.answered = true;
}

const exitOf = (line: string): PaneFold['exit'] => {
  const end = eventOf(line);
  if (end?.type !== 'result') return null;
  return end.is_error === true ? 'failed' : 'finished';
};

function foldLine(next: PaneFold, line: string): void {
  for (const b of blocksOf(line)) {
    if (isUse(b)) foldUse(next, b);
    else foldResult(next, b);
  }
  const exit = exitOf(line);
  if (exit) next.exit = exit;
}

/** Folds `chunk` (the log's text from `fold.offset`) into the tool/exit state. Only whole lines count (a last line with no newline counts once it parses);
 * `offset` advances by the bytes of those lines, so a half-flushed line is read again whole on the next poll. */
export function foldPane(fold: PaneFold, chunk: string): PaneFold {
  const whole = chunk.slice(0, wholeLength(chunk));
  const next: PaneFold = { ...fold, offset: fold.offset + new TextEncoder().encode(whole).length };
  for (const line of whole.split('\n')) foldLine(next, line);
  return next;
}

/** The `paneTool` answer for a folded log. */
export const foldTool = (f: PaneFold): TeamTool =>
  f.use === undefined ? {} : { [f.answered ? 'lastTool' : 'tool']: f.use.name, ...(f.use.target ? { target: f.use.target } : {}), uses: f.uses };
