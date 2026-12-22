// chomp-block.ts: the whole TODO + SUBAGENTS block above the prompt as Chomp-bot lanes. One lane per working agent plus a `lead` lane; every open todo is a beetle in its owner's lane,
// a todo that completes is moved to the front of that queue and swallowed, a cancelled one is simply not in the input. A done or failed lane shows its end state for LEAVE_MS, then leaves.
// Pure: every row is a function of (rows, todos, end stamps, now).
import { elapsedClock, type Run, type Ui } from '../../design/atlas-ui';
import { FRAME_MS } from '../band/band-motion';
import { chompLanes, foodsOf, type Eaten } from './chomp-lanes';
import type { AgentRow, TodoRow } from './hud-model';

/** How long a finished or failed lane stays after its agent stopped. */
export const LEAVE_MS = 3_000;

export type BlockIn = {
  agents: readonly AgentRow[];
  /** The plan's rows (todoModel): open ones are food, a done one is swallowed while it is young, a cancelled one is not passed in. */
  todos: readonly TodoRow[];
  /** Epoch ms each done or failed agent stopped, by `id ?? name`. An agent with no stamp is kept. */
  ends: ReadonlyMap<string, number>;
  now: number;
  /** The lead's turn is on: its lane shows even with no todo. */
  working: boolean;
  /** What the lead still waits on once its tool call returned (`waiting: Bash gate.sh full`, `gate open: (i)(t)`): keeps its lane up and is the lane's last beetle. */
  leadNote?: string;
  /** Epoch ms the lead lane started its clock. */
  leadSince?: number;
};

export type Lane = { row: AgentRow; foods: string[]; eaten: Eaten[] };

const idOf = (r: Pick<AgentRow, 'id' | 'name'>): string => r.id ?? r.name;
const isLeadName = (n: string): boolean => /^lead(-[0-9a-f]{6})?$/i.test(n);
const isLeadOwner = (o: string | undefined): boolean => o === undefined || o === '' || o === 'main' || isLeadName(o);
const base = (n: string): string => n.replace(/\s+#\d+$/, '');
const isOver = (r: AgentRow): boolean => r.state === 'done' || r.state === 'failed';

/** Whether a lane is still drawn at `now`: working agents always, a finished one until LEAVE_MS past its end. */
const stays = (r: AgentRow, ends: ReadonlyMap<string, number>, now: number): boolean => {
  if (!isOver(r)) return true;
  const end = ends.get(idOf(r));
  return end === undefined || now < end + LEAVE_MS;
};

const namedBy = (row: AgentRow, owner: string | undefined): boolean => !isLeadName(row.name) && owner !== undefined && ([row.name, row.id].includes(owner) || base(row.name) === base(owner));

/** The lane a todo belongs to: the agent it names, else the lead's own lane, else the synthetic lead lane. */
const ownerLane = (lanes: readonly Lane[], lead: Lane, owner: string | undefined): Lane => lanes.find((l) => namedBy(l.row, owner)) ?? lanes.find((l) => isLeadName(l.row.name) && isLeadOwner(owner)) ?? lead;

/** Frames since a done todo completed, or undefined when it has no usable stamp yet. */
const eatenAge = (t: TodoRow, now: number): number | undefined => {
  const at = t.doneAt ?? (t as { seenAt?: number }).seenAt;
  return at !== undefined && now >= at ? Math.floor((now - at) / FRAME_MS) : undefined;
};

/** An open todo is food; a done one is swallowed while it has a stamp. */
const deal = (lane: Lane, t: TodoRow, now: number): void => {
  if (t.state !== 'done') { lane.foods.push(t.label); return; }
  const age = eatenAge(t, now);
  if (age !== undefined) lane.eaten.push({ label: t.label, age });
};

/** H5 (round 9): the synthetic lead lane shows only with something of its own to show (a todo, a call it waits on, a todo it just finished): a turn that only works is the band head's
 * `◐ research 1/6`, so the band never gains a row under it while working and loses it at idle (the band's height is fixed across idle, working and done). */
const leadShows = (lead: Lane, i: BlockIn): boolean => lead.foods.length > 0 || !!i.leadNote || lead.eaten.some((e) => e.age < 80);

/** The lead's own lane first when it exists; else the synthetic lead lane when it has something to show. */
const arrange = (own: Lane | undefined, lead: Lane, lanes: readonly Lane[], i: BlockIn): Lane[] =>
  own ? [own, ...lanes.filter((l) => l !== own)] : [...(leadShows(lead, i) ? [lead] : []), ...lanes];

export function blockLanes(i: BlockIn): Lane[] {
  const lanes: Lane[] = i.agents.filter((r) => stays(r, i.ends, i.now)).map((row) => ({ row, foods: [], eaten: [] }));
  const lead: Lane = { row: leadRow(i), foods: [], eaten: [] };
  for (const t of i.todos) deal(ownerLane(lanes, lead, t.owner), t, i.now);
  const own = lanes.find((l) => isLeadName(l.row.name));
  if (i.leadNote) (own ?? lead).foods.push(i.leadNote);
  return arrange(own, lead, lanes, i).map(withCalls);
}

/** An agent's own calls follow its todos in the queue. */
const withCalls = (l: Lane): Lane => (isOver(l.row) ? { ...l, foods: [], eaten: [] } : { ...l, foods: [...new Set([...l.foods, ...(isLeadName(l.row.name) && l.row.id === 'lead' ? [] : foodsOf(l.row))])] });

function leadRow(i: BlockIn): AgentRow {
  const since = i.leadSince ?? i.now;
  return { name: 'lead', id: 'lead', state: 'running', model: '-', tasks: [], tool: '', ctx: null, focus: false, elapsed: elapsedClock(Math.max(0, i.now - since) / 1000) };
}

/** The block's rows: one per lane, `maxRows` at most; [] when nothing is open and nothing works. */
export function blockRows(i: BlockIn, o: { cols: number; maxRows: number; ui: Ui }): Run[][] {
  const lanes = blockLanes(i).slice(0, Math.max(0, o.maxRows));
  const by = new Map(lanes.map((l) => [l.row, l]));
  return chompLanes(lanes.map((l) => l.row), { ...o, now: i.now, foods: (r) => by.get(r)!.foods, eaten: (r) => by.get(r)!.eaten });
}

/** The time the earliest finished lane leaves, for the host's one repaint; undefined when none lingers. */
export function blockLeaveEnd(i: BlockIn): number | undefined {
  const ends = i.agents.filter((r) => isOver(r) && stays(r, i.ends, i.now)).map((r) => i.ends.get(idOf(r))).filter((t): t is number => t !== undefined).map((t) => t + LEAVE_MS + 1);
  return ends.length > 0 ? Math.min(...ends) : undefined;
}
