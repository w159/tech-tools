// The plan of a session out of the board's rows (<root>/.atlas/.run/todos.json, written by scripts/atlas_todo.py): which
// rows are this session's own work, who owns them, which phase they are at. Every panel counts this one set. Pure.

/** One board row as the store writes it. */
export interface TodoItem {
  id: string;
  content: string;
  status: 'pending' | 'in_progress' | 'completed' | 'blocked' | string;
  owner?: string;
  session_id?: string;
  phase?: string;
  archived?: boolean;
  evidence?: string;
  /** Epoch seconds, like every time on a row. */
  claimed_at?: number | null;
  completed_at?: number | null;
  updated_at?: number;
  origin?: 'session' | 'carried' | 'manual' | 'advisor' | 'dispatch' | string;
  channel?: string;
  role?: string;
}

/** A stub row carries no work: empty content, or the literal `placeholder` some boards hold. It never counts. */
export const isStubRow = (it: object): boolean => {
  const c = (it as { content?: unknown }).content;
  if (typeof c !== 'string') return false; // no content field at all (a bare status object) is not a stub
  const t = c.trim().toLowerCase();
  return t === '' || t === 'placeholder';
};

/** The lead's own plan: hook-added dispatch rows (one per subagent dispatch) are bookkeeping, advisor notes are not
 * operating-contract work, and stub rows hold no work; none of them is a plan item. */
const isPlanItem = (it: object): boolean => {
  const origin = (it as { origin?: string }).origin;
  return origin !== 'dispatch' && origin !== 'advisor' && !isStubRow(it);
};

/** This session's own rows: carried rows are re-stamped with the session id at boot yet belong to an earlier plan, and
 * another session's rows (a different session id; the open backlog on a shared board) are not this run's work.
 * A carried row completed since boot is this session's finished work and counts (carry_over archives older completed
 * ones, so a completed carried row is always this session's). Without a session id the caller has already scoped the rows. */
const ownRow = (it: object, sessionId?: string): boolean => {
  const r = it as { origin?: string; session_id?: string; status?: string };
  const carriedDone = r.origin === 'carried' && r.status === 'completed';
  // session_id '' is a plan written by `atlas_todo.py set` with no --session: the lead's own rows (carry_over re-stamps stale ones at boot)
  return (r.origin !== 'carried' || carriedDone) && (sessionId === undefined || !r.session_id || r.session_id === sessionId);
};

/** This session's rows as the board lists them (dispatch rows included; open carried and other sessions' rows left out). */
const ownTodos = <T extends object>(items: readonly T[], sessionId?: string): T[] => {
  const own = items.filter((it) => ownRow(it, sessionId));
  // A plan row that names its worker in the title (`T1 read alpha.py (alpha-explorer)`) while the store holds no owner gets that worker as its owner when a
  // dispatch row of this board is the worker's: the panels then match owner to agent. The title is left as written.
  const workers = new Set(own.map((it) => it as { origin?: string; owner?: string }).filter((it) => it.origin === 'dispatch' && it.owner).map((it) => it.owner!));
  if (workers.size === 0) return own;
  return own.map((it) => {
    const r = it as { origin?: string; owner?: string; content?: unknown };
    const m = r.origin !== 'dispatch' && !r.owner && typeof r.content === 'string' ? titleOwner(r.content, workers) : undefined;
    return m ? { ...it, owner: m.name } : it;
  });
};

/** The one count basis: this session's plan items. */
export const planBasis = <T extends object>(items: readonly T[], sessionId?: string): T[] =>
  items.filter((it) => ownRow(it, sessionId) && isPlanItem(it));

/** The plan rows every panel lists: the plan basis with a title-named worker made the owner. */
export const ownPlan = <T extends object>(items: readonly T[], sessionId?: string): T[] => planBasis(ownTodos(items, sessionId), sessionId);

/** The worker named by a title's trailing parenthesis (`T1 read alpha.py (alpha-explorer)`) when it is one of `workers`, and where that parenthesis starts.
 */
function titleOwner(content: string, workers: { has(name: string): boolean }): { name: string; at: number } | undefined {
  const m = /\s*\(([^()\s]+)\)\s*$/.exec(content);
  return m && workers.has(m[1]!) ? { name: m[1]!, at: m.index } : undefined;
}

const PREFIX = /^\s*\[([a-z]+)\]\s/;
/** A row's phase: its field, else the `[test] ` its title opens with. */
const phaseOf = (it: { phase?: string; content?: string }): string | undefined => it.phase || PREFIX.exec(it.content ?? '')?.[1];

/** Phase of the plan itself: the in_progress row's phase; every plan row completed => 'done'; else the earliest open
 * row's phase (the work still to do); else the last completed row's phase. undefined when the plan names no phase.
 * Shared with omp. */
export function planPhase<T extends { status?: string; phase?: string; content?: string }>(items: readonly T[], sessionId?: string): string | undefined {
  const plan = planBasis(items, sessionId);
  const active = plan.find((it) => it.status === 'in_progress');
  if (active) return phaseOf(active);
  if (plan.length > 0 && plan.every((it) => it.status === 'completed')) return 'done';
  const open = plan.filter((it) => it.status !== 'completed').map(phaseOf).find(Boolean);
  return open ?? plan.filter((it) => it.status === 'completed').map(phaseOf).filter(Boolean).at(-1);
}
