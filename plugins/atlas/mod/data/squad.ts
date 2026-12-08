// Squad data plane: merge the squad (channel roster + crew + in-session task agents) into AgentState.
// Pure data layer over injected values, so register.ts just feeds it. Shapes mirror:
//   atlas_dash_colony.py - _state machine and STUCK_S = 15 min.
// Exit notes carry `exit <code>` text (atlas_dash_irc.py EXIT_RE, kind 'exit').
import type { AgentState, ChannelMember, ChannelNote, SquadAgent } from '../contract';

/** Silence past this = stuck (atlas_dash_colony.py STUCK_S). */
export const STUCK_MS = 15 * 60 * 1000;

const EXIT_CODE_RE = /^exit (-?\d+)/;

// Persona catalog = plugins/atlas/agents/*.md. Dispatch names abbreviate personas
// ('impl-auth', 'verifier-ui', 'docs-cur'); longest prefix wins, else 'unknown'.
const PERSONA_NAMES = [
  'completeness-critic', 'db-prober', 'docs-auditor', 'docs-curator', 'explorer', 'implementer',
  'planner', 'runner',
  'ui-runtime-tester', 'verifier',
];
const PERSONA_ALIASES: Record<string, string> = {
  'docs-cur': 'docs-curator', impl: 'implementer', plan: 'planner',
  scout: 'explorer', run: 'runner', ver: 'verifier',
};
const PERSONA_MATCHERS = [
  ...PERSONA_NAMES.map((n): readonly [string, string] => [n, n]),
  ...Object.entries(PERSONA_ALIASES),
].sort((a, b) => b[0].length - a[0].length);

// Each helper below stays at cyclomatic <= 4 so the fallow CRAP gate (estimated coverage 0) passes.
function personaFromLabel(label?: string): string | undefined {
  const s = (label ?? '').replace(/^atlas:/, '').toLowerCase();
  if (s.startsWith('armada-')) return s; // armada-<dept> departments
  return PERSONA_MATCHERS.find(([prefix]) => s.startsWith(prefix))?.[1];
}

function personaOf(name?: string, role?: string): string {
  return personaFromLabel(role) ?? personaFromLabel(name) ?? 'unknown';
}

function str(v: unknown): string | undefined {
  return typeof v === 'string' && v !== '' ? v : undefined;
}

function nameOf(x: { name?: unknown } | null | undefined): string {
  return typeof x?.name === 'string' ? x.name : '';
}

function asArray<T>(v: T[]): T[] {
  return Array.isArray(v) ? v : [];
}

function trimmed(ts: unknown): unknown {
  return typeof ts === 'string' ? ts.trim() : ts;
}

function scaleEpoch(n: number): number {
  return n < 1e12 ? n * 1000 : n;
}

function finiteOrNull(n: number): number | null {
  return Number.isFinite(n) ? n : null;
}

/** Registry timestamps arrive as epoch seconds, epoch ms or ISO. */
function epochMs(ts: unknown): number {
  const s = trimmed(ts);
  if (s == null || s === '') return NaN;
  const n = Number(s);
  if (Number.isFinite(n)) return scaleEpoch(n);
  return Date.parse(String(s)); // NaN when unparseable
}

function exitCodeOf(text: unknown): number | null {
  const m = EXIT_CODE_RE.exec(str(text) ?? '');
  return m ? finiteOrNull(Number.parseInt(m[1] ?? '', 10)) : null;
}

function exitState(code: number): AgentState {
  return code === 0 ? 'finished' : 'failed';
}

function endedState(m: ChannelMember, noteExitCode: number | null): AgentState {
  const code = typeof m.exit_code === 'number' ? m.exit_code : noteExitCode;
  return code === null ? 'dead' : exitState(code);
}

function liveState(now: number, lastAtMs: number | undefined): AgentState {
  // No note: nothing proves it is working, and ChannelMember has no joined
  // timestamp to age from, so it is parked.
  if (lastAtMs === undefined) return 'parked';
  const age = now - lastAtMs;
  // ponytail: no open-todo check - SquadAgent carries no todos; add todo lookups if false-stuck shows up
  return Number.isFinite(age) && age > STUCK_MS ? 'stuck' : 'running';
}

function colonyState(
  m: ChannelMember,
  now: number,
  lastAtMs: number | undefined,
  noteExitCode: number | null,
): AgentState {
  if (m.ended_at) return endedState(m, noteExitCode);
  if (noteExitCode !== null) return exitState(noteExitCode);
  return liveState(now, lastAtMs);
}

interface NoteIndex {
  lastNote: Map<string, { at: number; ts: string }>;
  exitNote: Map<string, { at: number; code: number | null }>;
}

function isExitNote(n: ChannelNote): boolean {
  return n.kind === 'exit' || EXIT_CODE_RE.test(str(n.text) ?? '');
}

function recordLast(index: NoteIndex, owner: string, at: number, ts: string): void {
  if (!Number.isFinite(at)) return;
  const cur = index.lastNote.get(owner);
  if (!cur || at > cur.at) index.lastNote.set(owner, { at, ts });
}

function supersedes(cur: { at: number } | undefined, at: number): boolean {
  return !cur || (Number.isFinite(at) && at >= cur.at);
}

function recordExit(index: NoteIndex, owner: string, at: number, n: ChannelNote): void {
  if (!isExitNote(n)) return;
  if (supersedes(index.exitNote.get(owner), at)) index.exitNote.set(owner, { at, code: exitCodeOf(n.text) });
}

function recordNote(index: NoteIndex, n: ChannelNote): void {
  const owner = typeof n.owner === 'string' ? n.owner : '';
  if (!owner) return;
  const at = epochMs(n.ts);
  recordLast(index, owner, at, n.ts);
  recordExit(index, owner, at, n);
}

function indexNotes(notes: ChannelNote[]): NoteIndex {
  const index: NoteIndex = { lastNote: new Map(), exitNote: new Map() };
  for (const n of notes) recordNote(index, n);
  return index;
}

// The lead is the titan in the band (plan §3.1), not a squad sprite. A lead can carry any
// member name (e.g. 'selffix'), so role is the authority; the name prefix covers role-less rows.
function isLeadMember(name: string, m: ChannelMember): boolean {
  return m.role === 'lead' || name === 'lead' || name.startsWith('lead-');
}

function roleOf(m: ChannelMember): string | undefined {
  return typeof m.role === 'string' ? m.role : undefined;
}

function idField(m: ChannelMember): { id?: string } {
  return m.agent_id ? { id: m.agent_id } : {};
}

function colonyRow(m: ChannelMember, name: string, index: NoteIndex, now: number): SquadAgent {
  const last = index.lastNote.get(name);
  const exit = index.exitNote.get(name);
  return {
    name,
    persona: personaOf(name, roleOf(m)),
    state: colonyState(m, now, last?.at, exit ? exit.code : null),
    source: 'colony',
    lastNoteTs: last?.ts,
    paneId: m.pane_id,
    ...idField(m),
  };
}

function colonyAgent(m: ChannelMember, index: NoteIndex, now: number): SquadAgent | undefined {
  const name = nameOf(m);
  if (!name || isLeadMember(name, m)) return undefined;
  return colonyRow(m, name, index, now);
}

function colonyAgents(members: ChannelMember[], index: NoteIndex, now: number): SquadAgent[] {
  return asArray(members).flatMap((m) => {
    const agent = colonyAgent(m, index, now);
    return agent ? [agent] : [];
  });
}

function taskPersona(t: SquadAgent, name: string): string {
  return t.persona && t.persona !== 'unknown' ? t.persona : personaOf(name);
}

function taskAgentsByName(taskAgents: SquadAgent[]): Map<string, SquadAgent> {
  const byName = new Map<string, SquadAgent>();
  for (const t of asArray(taskAgents)) {
    const name = nameOf(t);
    if (name) byName.set(name, { ...t, persona: taskPersona(t, name), source: 'task' });
  }
  return byName;
}

// A colony member and a host row for one in-process subagent share the host agent id but not the name
// (the host row is labelled from the Agent call, the member from the dispatch hook): one agent, one row.
function indexById(byName: Map<string, SquadAgent>): Map<string, SquadAgent> {
  const byId = new Map<string, SquadAgent>();
  for (const t of byName.values()) byId.set(t.id ?? t.name, t);
  return byId;
}

function findTaskMatch(
  c: SquadAgent,
  byName: Map<string, SquadAgent>,
  byId: Map<string, SquadAgent>,
): SquadAgent | undefined {
  return byName.get(c.name) ?? (c.id ? byId.get(c.id) : undefined);
}

// Task source is the native, instant one (plan §2); colony only supplements it.
function supplementTask(t: SquadAgent, c: SquadAgent): SquadAgent {
  return { ...t, paneId: t.paneId ?? c.paneId, lastNoteTs: t.lastNoteTs ?? c.lastNoteTs };
}

function foldColony(byName: Map<string, SquadAgent>, colony: SquadAgent[]): void {
  const byId = indexById(byName);
  for (const c of colony) {
    const t = findTaskMatch(c, byName, byId);
    if (t) byName.set(t.name, supplementTask(t, c));
    else byName.set(c.name, c);
  }
}

/**
 * Merge the sources into one squad:
 * - colony agents from channel `members`, state from note age (STUCK_MS) and
 *   exit notes (`exit <code>` -> finished/failed; ended_at without one -> dead);
 * - `taskAgents` (in-session, from $.agent.list()) win a same-name clash and borrow the
 *   colony pane id and last-note timestamp.
 */
export function mergeSquad(
  members: ChannelMember[],
  notes: ChannelNote[],
  taskAgents: SquadAgent[],
  now: number,
): SquadAgent[] {
  const colony = colonyAgents(members, indexNotes(notes), now);
  const byName = taskAgentsByName(taskAgents);
  foldColony(byName, colony);
  return [...byName.values()];
}
